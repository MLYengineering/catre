"""Verify a depth-only change to a positioned R21 blind Hole across saved revisions."""
import argparse
import json
from math import isclose, pi, ulp
from pathlib import Path
from subprocess import SubprocessError

from catre import editor, generator
from catre.bore56 import Blind
from catre.cli_args import Once
from catre.mounting_io import load
from catre.scope import need
from tools import ordered162, plate_reference, repeat158
from tools.mixed55 import Experiment
from tools.reorder159 import bindings


# Reuse H-162's three independent sets of dimensions, including the fractional stock.
# Add the blind floor levels in mm. The second case deliberately moves toward the entry.
DEPTHS = ((8, 13), (15, 9), (6.25, 12.5))


def driver(raw, number=2):
    """Use the active StartLimit and its linked LENGTH, never the equal detached default."""
    need(type(number) is int and number in (1, 2, 3), 'expected a Hole number')
    alias = 'Bore_Blind' if number == 1 else f'Bore_Blind_{number}'
    e = Experiment(raw)
    op, = [s.operation for s in e.chain if s.kind == 'Hole'
           and e.node(s.operation, 'Hole').alias == alias]
    limit = e.link(op, 'StartLimit', 'HoleLimit')
    serial = e.link(limit, 'Length', 'LENGTH')
    return dict(row=serial, local_id=e.key(serial)['oid'], depth_mm=e.length(limit, 'Length', 'Depth')['mm'])


def verify_depth(source, result, depth, *, number=2):
    """Check two canonical revisions without calling the editor or using its parameter map."""
    before, initial = generator.inspect(source)
    after, report = generator.inspect(result)
    need(type(number) is int and number in (1, 2, 3), 'expected a Hole number')
    bore = dict(before.groups).get(number)
    need(type(bore) is Blind and type(depth) in (float, int)
         and 0 < depth < before.stock.height and depth != bore.depth, 'expected a changed blind depth')
    expected = tuple((n, Blind(h.x, h.y, h.diameter, depth) if n == number else h) for n, h in before.groups)
    need(before.stock == after.stock and before.recess == after.recess and after.groups == expected,
         'wrong depth, extent or unrelated edit')
    count = len(expected)
    need(bindings(source, count=count) == bindings(result, count=count), 'Hole ownership changed')
    old, new = driver(source, number), driver(result, number)
    need(old['depth_mm'] == bore.depth and new == dict(old, depth_mm=depth), 'wrong active depth driver')
    first, last = initial['solid'], report['solid']
    x, y, radius = bore.x, bore.y, bore.diameter/2
    left, right = (set(map(tuple, s['rims'])) for s in (first, last))
    need(left-right == {(x, y, radius, bore.depth)} and right-left == {(x, y, radius, depth)},
         'unexpected rim change')
    delta = first['volume_mm3']-last['volume_mm3']
    tolerance = max(1e-6, 2*ulp(first['volume_mm3']), 2*ulp(last['volume_mm3']))
    need(isclose(delta, pi*radius**2*(depth-bore.depth), abs_tol=tolerance, rel_tol=0),
         'wrong volume change')
    return report, dict(hole_slots=list(before.hole_slots), driver=new, original_depth_mm=bore.depth,
                        fixed_rims=len(left & right), volume_removed_mm3=round(delta, 6),
                        native_edit_verified=False)


def survey(*, kernel=False, cadmpeg=None, case=None):
    """Build from dimensions, insert, edit, remove and compare to the starting sparse pair."""
    records = []
    summary = dict(states=0, kernel_states=0, rust_states=0, rust_holes=0, ocp=None,
                   depth_reversals=0, restored_pairs=0, native_edit_verified=False)
    first, last = repeat158.UID, repeat158.NEXT
    for i, (inputs, levels) in enumerate(zip(ordered162.CASES, DEPTHS, strict=True), 1):
        if case is not None and case != i:
            continue
        stock, pocket, centers, d, _ = inputs
        old, target = levels
        a, b, c = [(*xy, d) for xy in centers]
        for cut in (None, pocket):
            base = generator.pad(*stock)
            if cut:
                base = base.pocket(*cut)
            sparse = base.hole(*a, number=1).hole(*c, number=3)
            pair, pair_report = sparse.build(identity=first)
            opened = generator.inspect(pair)[0]
            raw, before = opened.blind_hole(*b, old).build(identity=first)
            changed = editor._change(raw, 'hole2.depth', target, uid=last)[0]
            after, check = verify_depth(raw, changed, target)
            need(editor._change(changed, 'hole2.depth', old, uid=first)[0] == raw, 'depth reversal')
            summary['depth_reversals'] += 1
            reopened = generator.inspect(changed)[0]
            restored = reopened.without_hole(2)._render(first)
            ordered162.verify_removal(changed, restored, 2)
            need(restored == pair and opened.blind_hole(*b, target)._render(last) == changed,
                 'restoration or independent construction')
            summary['restored_pairs'] += 1
            row = dict(case=i, pocket=bool(cut), depth_check=check, states=[])
            for payload, report, depth in ((pair, pair_report, None), (raw, before, old),
                                           (changed, after, target)):
                cuts = [(1, a), (3, c)]
                if depth is not None:
                    cuts.insert(1, (2, (*b, depth)))
                dims = dict(width=stock[0], length=stock[1], height=stock[2], pocket=cut)
                dims.update(zip(('hole', 'second', 'third'), [v for _, v in cuts]))
                need(report['design_mm'] == dims and report['hole_slots'] == [n for n, _ in cuts]
                     and not report['native_edit_verified'], 'recovered dimensions')
                if kernel:
                    summary['ocp'] = plate_reference.check(report, **dims)['version']
                    summary['kernel_states'] += 1
                if cadmpeg:
                    ordered162.external(cadmpeg, payload, cuts, stock[2])
                    summary['rust_states'] += 1
                    summary['rust_holes'] += len(cuts)
                summary['states'] += 1
                solid = report['solid']
                row['states'].append(dict(depth_mm=depth, rows=report['specification_objects'],
                    volume_mm3=round(solid['volume_mm3'], 6),
                    centroid_mm=[round(v, 7) for v in solid['centroid_mm']],
                    faces=solid['faces'], triangles=report['display']['triangles']))
            records.append(row)
    need(records, 'no such case')
    return dict(summary=summary, cases=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compare', type=Path, nargs=2, action=Once, metavar=('BEFORE', 'AFTER'))
    parser.add_argument('--depth', type=float, action=Once, help='requested depth after the edit, in mm')
    parser.add_argument('--number', type=int, action=Once, choices=(1, 2, 3),
                        help='original Hole number for --compare (default 2)')
    parser.add_argument('--case', type=int, choices=range(1, len(DEPTHS)+1), action=Once)
    parser.add_argument('--kernel', action='store_true', help='check separate Open CASCADE solids')
    parser.add_argument('--cadmpeg', action=Once, help='path to the optional Rust reader')
    args = parser.parse_args()
    if args.number is not None and not args.compare:
        parser.error('use --number with --compare')
    if bool(args.compare) != (args.depth is not None) or (args.compare and args.case):
        parser.error('use --compare with --depth, separately from --case')
    try:
        if not args.compare:
            data = survey(kernel=args.kernel, cadmpeg=args.cadmpeg, case=args.case)
        else:
            need(not any(p.is_symlink() for p in args.compare), 'use regular inputs')
            source, result = map(load, args.compare)
            report, data = verify_depth(source, result, args.depth, number=args.number or 2)
            dims = report['design_mm']
            if args.kernel:
                data['ocp'] = plate_reference.check(report, **dims)['version']
            if args.cadmpeg:
                ordered162.external(args.cadmpeg, result, ordered162.expected_holes(report), dims['height'])
                data['rust_checked'] = True
    except (ValueError, OSError, ImportError, SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
