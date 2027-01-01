"""H-162-holes. Verify a Hole removal across two complete generated R21 documents."""
import argparse
from copy import deepcopy
import json
from math import isclose, pi
from pathlib import Path

from catre import editor, generator
from catre.check_document import read_regions
from catre.cli_args import Once
from catre.mounting_io import load
from catre.scope import need
from catre.spec_stream import parse, ref
from tools import plate_reference, reader141, repeat158
from tools.reorder159 import bindings

# Requested stock, blind cut, three centers, equal starting diameters, final diameter.
CASES = (
    ((180, 110, 20), (15, 10), ((-55, 24), (12, -32), (54, 18)), 10, 14),
    ((160, 92, 22), (12, 8), ((41, -21), (-51, 26), (-51, -21)), 8, 16),
    ((132.5, 85, 17.5), (10.5, 5), ((36.25, 16.5), (36.25, -13.5), (-36.25, 16.5)), 9, 11),
)


def verify_removal(source, result, removed):
    """Match the actual before/after owners. Do not call Design.without_hole here."""
    before, _ = generator.inspect(source)
    after, report = generator.inspect(result)
    slots = before.hole_slots
    need(type(removed) is int and len(slots) > 1 and removed in slots, 'expected a present Hole')
    keep = [i for i, n in enumerate(slots) if n != removed]
    need(after.stock == before.stock and after.recess == before.recess
         and after.holes == tuple(before.holes[i] for i in keep), 'wrong remaining geometry')
    old = bindings(source, count=len(slots))
    new = bindings(result, count=len(keep))
    need(after.hole_slots == tuple(slots[i] for i in keep) and
         [h['ids'] for h in new] == [old[i]['ids'] for i in keep], 'wrong remaining owners')
    return after, report, old, new


def expected_holes(report):
    """Pair the physical cut sequence with its stable Hole numbers."""
    dims = report['design_mm']
    return list(zip(report['hole_slots'], [dims[k] for k in ('hole', 'second', 'third') if k in dims],
                    strict=True))


def external(exe, raw, expected, height):
    """Resolve each Hole in the same Rust design, including its two axis constraints."""
    (design, _, _), findings = reader141._read(exe, raw)
    features = design['features']
    holes = [f for f in features if f['definition']['operation']['kind'] == 'hole']
    need(not findings and repeat158.hole_picks(design) == [[*cut[:3], True] for _, cut in expected],
         'Rust signed position or diameter owner')
    for f, (n, cut) in zip(holes, expected, strict=True):
        x, y, _ = cut[:3]
        depth = cut[3] if len(cut) == 4 else None
        alias = 'Bore_Blind' if depth is not None else 'Bore_Through'
        need(f['name'] == (alias if n == 1 else f'{alias}_{n}'), 'Rust Hole alias')
        # H-141 accepts a single operation. Retain all sketches, constraints and parameters.
        selected = [v for v in features if v not in holes or v == f]
        reader141._normalize(deepcopy(dict(design, features=selected)), (x, y), height, abs(y),
                             blind_depth=depth)
    return design


def survey(*, kernel=False, cadmpeg=None, case=None):
    rows = []
    summary = dict(states=0, kernel_states=0, rust_states=0, rust_holes=0, ocp=None,
                   order_and_reversal_checks=0, renumbered_controls=0, native_edit_verified=False)
    first, last = repeat158.UID, repeat158.NEXT
    for index, (stock, pocket, centers, d, new_d) in enumerate(CASES, 1):
        if case is not None and case != index:
            continue
        w, length, height = stock
        a, b, c = [(*xy, d) for xy in centers]
        for cut in (None, pocket):
            base = generator.pad(*stock)
            if cut:
                base = base.pocket(*cut)
            source, original = base.hole_pair(a, b).hole(*c).build(identity=first)
            sparse = generator.inspect(source)[0].without_hole(2)._render(first)
            pair, reduced, old, new = verify_removal(source, sparse, 2)
            need(pair.hole(*b)._render(first) == source, 'reinsertion failed')
            field = 'hole3.diameter'
            edited = editor._change(sparse, field, new_d, uid=last)[0]
            other = editor._change(source, field, new_d, uid=last)[0]
            changed, result = generator.inspect(edited)
            wide, full = generator.inspect(other)
            need(wide.without_hole(2)._render(last) == edited and changed.hole(*b)._render(last) == other,
                 'edit and removal do not commute')
            need(bindings(edited) == new and bindings(other, count=3) == old,
                 'editing changed a driver')
            need(editor._change(other, field, d, uid=first)[0] == source and
                 editor._change(edited, field, d, uid=first)[0] == sparse, 'failed reversal')
            summary['order_and_reversal_checks'] += 1

            # Same geometry in the same order, but assigns Hole 3 to the deleted number.
            dense = base.hole_pair(a, c)._render(first)
            left, right = read_regions(sparse), read_regions(dense)
            need(all(left[i].payload == right[i].payload for i in (20, 23, 36)) and
                 all(left[i].payload != right[i].payload for i in (16, 30)), 'dense control')
            try:
                verify_removal(source, dense, 2)
            except ValueError as exc:
                need(str(exc) == 'wrong remaining owners', 'unexpected rejection')
            else:
                raise ValueError('accepted renumbered survivors')
            summary['renumbered_controls'] += 1

            row = dict(case=index, pocket=bool(cut), states=[])
            for raw, report, middle, diameter in ((source, original, True, d), (sparse, reduced, False, d),
                                                   (edited, result, False, new_d), (other, full, True, new_d)):
                cuts = [(1, a)] + ([(2, b)] if middle else []) + [(3, (*centers[2], diameter))]
                dims = dict(width=w, length=length, height=height, pocket=cut)
                dims.update(zip(('hole', 'second', 'third'), [v for _, v in cuts]))
                need(report['design_mm'] == dims and not report['native_edit_verified']
                     and report['hole_slots'] == [n for n, _ in cuts], 'wrong recovered design')
                if kernel:
                    summary['ocp'] = plate_reference.check(report, **dims)['version']
                    summary['kernel_states'] += 1
                if cadmpeg:
                    external(cadmpeg, raw, cuts, height)
                    summary['rust_states'] += 1
                    summary['rust_holes'] += len(cuts)
                summary['states'] += 1
                spec = parse(read_regions(raw)[16].payload)
                solid = report['solid']
                row['states'].append(dict(slots=report['hole_slots'], diameter3=diameter,
                    rows=len(spec.rows), vpglobal=ref(spec.words, 'VPGlobal').hex(),
                    volume_mm3=round(solid['volume_mm3'], 6),
                    centroid_mm=[round(v, 7) for v in solid['centroid_mm']],
                    triangles=report['display']['triangles']))
            need(isclose(reduced['solid']['volume_mm3']-result['solid']['volume_mm3'],
                         pi*(new_d**2-d**2)*height/4, abs_tol=1e-6, rel_tol=0), 'diameter delta')
            rows.append(row)
    need(rows, 'no such case')
    return dict(summary=summary, cases=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, nargs=2, action=Once, metavar=('BEFORE', 'AFTER'))
    parser.add_argument('--removed', type=int, choices=(1, 2, 3), action=Once)
    parser.add_argument('--case', type=int, choices=range(1, len(CASES)+1), action=Once)
    parser.add_argument('--kernel', action='store_true', help='check separate Open CASCADE solids')
    parser.add_argument('--cadmpeg', action=Once, help='path to the optional Rust reader')
    args = parser.parse_args()
    if bool(args.compare) != bool(args.removed) or (args.compare and args.case):
        parser.error('use --compare with --removed, separately from --case')
    if not args.compare:
        data = survey(kernel=args.kernel, cadmpeg=args.cadmpeg, case=args.case)
    else:
        try:
            need(not any(p.is_symlink() for p in args.compare), 'use regular inputs')
            source, target = map(load, args.compare)
            plan, report, _, active = verify_removal(source, target, args.removed)
            data = dict(hole_slots=plan.hole_slots, bindings=active,
                        volume_mm3=report['solid']['volume_mm3'], native_edit_verified=False)
            if args.kernel:
                data['ocp'] = plate_reference.check(report, **plan.geometry())['version']
            if args.cadmpeg:
                external(args.cadmpeg, target, expected_holes(report), plan.stock.height)
                data['rust_checked'] = True
        except (ValueError, OSError, ImportError) as exc:
            parser.error(str(exc))
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
