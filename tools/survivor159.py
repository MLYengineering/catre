"""H-159 companion. Which Hole survived? Compare the source and result before any further edit."""
import argparse
import json
from math import copysign, dist, isclose
from pathlib import Path

from catre import editor, generator
from catre.cli_args import Once
from catre.mounting_io import load
from catre.scope import need
from tools import plate_reference, reader141, repeat158
from tools.reorder159 import bindings

MEMBERS = ('operation', 'solid', 'position_sketch', 'section_sketch', 'diameter',
           'x_constraint', 'y_constraint', 'x_distance', 'y_distance')


def verify_survivor(source, result, keep):
    """Check a removal across two canonical revisions, without the writer's selection method."""
    before, _ = generator.inspect(source)
    need(type(keep) is int and keep in (1, 2) and before.hole_slots == (1, 2),
         'expected source pair and surviving Hole number')
    after, report = generator.inspect(result)
    need(after.stock == before.stock and after.recess == before.recess
         and after.holes == (before.holes[keep-1],), 'wrong surviving geometry')
    wanted = bindings(source)[keep-1]
    actual, = bindings(result, count=1)
    need(actual['ids'] == wanted['ids'] and after.hole_slots == (keep,), 'wrong surviving owner')
    return after, report, actual


def rust(exe, raw, slot, dims):
    (design, _, _), findings = reader141._read(exe, raw)
    x, y, d = dims['hole']
    need(not findings and repeat158.hole_picks(design) == [[x, y, d, True]],
         'Rust diameter, position or owner')
    feature, = [f for f in design['features'] if f['definition']['operation']['kind'] == 'hole']
    need(feature['name'] == ('Bore_Through' if slot == 1 else 'Bore_Through_2'), 'Rust Hole alias')
    # Resolve each offset by the sketch picked by the Hole and its target axis.
    reader141._normalize(design, (x, y), dims['height'], abs(y))
    return feature['id']


def edits(x, y, d, larger):
    yield 'hole.diameter', larger, (x, y, larger)
    yield 'hole.offset_x', abs(x)+1, (copysign(abs(x)+1, x), y, d)
    yield 'hole.offset_y', abs(y)+1, (x, copysign(abs(y)+1, y), d)


def survey(*, kernel=False, cadmpeg=None, case=None):
    """Start from the independent H-158 design inputs, never the surviving file's values."""
    controls = []
    summary = dict(states=0, kernel_states=0, rust_states=0, reversed_edits=0,
                   restored_pairs=0, equal_volume_controls=0, same_rust_feature_id=0,
                   ocp=None, native_edit_verified=False)

    def check(raw, report, slot, dims):
        solid = report['solid']
        need(report['design_mm'] == dims and not report['native_edit_verified']
             and report['hole_slots'] == [slot], 'wrong design or owner')
        x, y, diameter = dims['hole']
        rims = [[x, y, diameter/2, z] for z in (0, dims['height'])]
        need(len(solid['rims']) == (4 if dims['pocket'] else 2) and
             all(r in solid['rims'] for r in rims), 'wrong surviving rims')
        summary['states'] += 1
        if kernel:
            summary['ocp'] = plate_reference.check(report, **dims)['version']
            summary['kernel_states'] += 1
        if cadmpeg:
            summary['rust_states'] += 1
            return rust(cadmpeg, raw, slot, dims)

    for number, design in enumerate(repeat158.CASES, 1):
        if case is not None and number != case:
            continue
        (w, length, h), pocket, a, b, d, larger = design
        full = repeat158.design(design)
        for pair in (full, full.without_pocket()):
            source = pair._render(repeat158.UID)
            cut = pocket if pair.recess else None
            samples, feature_ids = [], []
            for slot, (point, other) in enumerate(((a, b), (b, a)), 1):
                dims = dict(width=w, length=length, height=h, pocket=cut, hole=(*point, d))
                left = generator.inspect(source)[0].without_hole(3-slot)
                raw = left._render(repeat158.UID)
                reopened, report, binding = verify_survivor(source, raw, slot)
                feature_ids.append(check(raw, report, slot, dims))
                solid = report['solid']
                samples.append(dict(slot=slot, operation=binding['serials'][0],
                                    local_id=binding['ids'][0], diameter_id=binding['ids'][4],
                                    volume_mm3=round(solid['volume_mm3'], 6),
                                    centroid_mm=[round(v, 9) for v in solid['centroid_mm']]))
                need(reopened.hole(*other, d)._render(repeat158.UID) == source,
                     'pair restoration changed the source')
                summary['restored_pairs'] += 1
                if cut is None:
                    alternate = full.without_hole(3-slot).without_pocket()
                    need(alternate._render(repeat158.UID) == raw, 'removal order')
                old = editor.inspect(raw)['editable_mm']
                for field, value, target in edits(*point, d, larger):
                    changed = editor._change(raw, field, value, uid=repeat158.NEXT)[0]
                    updated, report = generator.inspect(changed)
                    check(changed, report, slot, dict(dims, hole=target))
                    need(bindings(changed, count=1) == [binding], 'driver changed')
                    need(editor._change(changed, field, old[field], uid=repeat158.UID)[0] == raw,
                         'reverse edit changed survivor')
                    expected = [(*a, d), (*b, d)]
                    expected[slot-1] = target
                    prior = generator.pad(w, length, h)
                    if cut:
                        prior = prior.pocket(*cut)
                    need(updated.hole(*other, d)._render(repeat158.NEXT) ==
                         prior.hole_pair(*expected)._render(repeat158.NEXT), 'wrong reinserted pair')
                    summary['reversed_edits'] += 1
            first, second = samples
            need(isclose(first['volume_mm3'], second['volume_mm3'], rel_tol=0, abs_tol=1e-6)
                 and dist(first['centroid_mm'], second['centroid_mm']) > 1e-5,
                 'equal-volume control')
            summary['equal_volume_controls'] += 1
            if cadmpeg and feature_ids[0] == feature_ids[1]:
                summary['same_rust_feature_id'] += 1
            controls.append(dict(case=number, pocket=bool(cut), survivors=samples))
    need(controls, 'no such case')
    return dict(summary=summary, controls=controls)


def main(argv=None):
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--compare', type=Path, nargs=2, action=Once, metavar=('PAIR', 'SINGLE'),
                      help='check a generated pair and its immediate removal result')
    args.add_argument('--keep', type=int, choices=(1, 2), action=Once, help='surviving Hole number')
    args.add_argument('--kernel', action='store_true', help='compare separate Open CASCADE solids')
    args.add_argument('--cadmpeg', action=Once, help='cadmpeg executable for the external reader check')
    args.add_argument('--case', type=int, action=Once, choices=range(1, len(repeat158.CASES)+1))
    a = args.parse_args(argv)
    if bool(a.compare) != bool(a.keep) or (a.compare and a.case is not None):
        args.error('use --compare with --keep, separately from --case')
    if a.compare:
        try:
            need(not any(p.is_symlink() for p in a.compare), 'use regular inputs')
            pair, single = map(load, a.compare)
            plan, report, binding = verify_survivor(pair, single, a.keep)
            dims = plan.geometry()
            result = dict(kept=a.keep, local_ids=dict(zip(MEMBERS, binding['ids'], strict=True)),
                          serials=dict(zip(MEMBERS, binding['serials'], strict=True)), design_mm=dims,
                          volume_mm3=report['solid']['volume_mm3'], native_edit_verified=False)
            if a.kernel:
                result['ocp'] = plate_reference.check(report, **dims)['version']
            if a.cadmpeg:
                rust(a.cadmpeg, single, a.keep, dims)
                result['rust_checked'] = True
        except (ValueError, OSError, ImportError) as exc:
            args.error(str(exc))
    else:
        result = survey(kernel=a.kernel, cadmpeg=a.cadmpeg, case=a.case)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
