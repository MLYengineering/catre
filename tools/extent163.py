"""H-163. Check all through, blind and vacant positions in a generated R21 plate."""
import argparse
from itertools import product
import json
from math import isclose
from subprocess import SubprocessError

from catre import editor, generator
from catre.scope import need
from tools import blind162, ordered162, plate_reference, repeat158
from tools.reorder159 import bindings


STOCK, POCKET, CENTERS, DIAMETER, _ = ordered162.CASES[0]
OLD, NEW = 8, 13
UID, NEXT = repeat158.UID, repeat158.NEXT


def cuts(pattern, changed=None):
    """Reference dimensions by original Hole number, independent of recovered data."""
    return [(n, (*xy, DIAMETER) + ((NEW if n == changed else OLD,) if kind == 'B' else ()))
            for n, (kind, xy) in enumerate(zip(pattern, CENTERS, strict=True), 1) if kind != '-']


def build(pocket, requested):
    plan = generator.pad(*STOCK)
    if pocket:
        plan = plan.pocket(*POCKET)
    # Insert in reverse order to exercise the stable numbering.
    for number, cut in reversed(requested):
        add = plan.hole if len(cut) == 3 else plan.blind_hole
        plan = add(*cut, number=number)
    return plan


def verify_request(report, pocket, requested):
    dims = dict(width=STOCK[0], length=STOCK[1], height=STOCK[2], pocket=POCKET if pocket else None)
    dims.update(zip(('hole', 'second', 'third'), [v for _, v in requested]))
    need(report['design_mm'] == dims and not report['native_edit_verified'] and
         report['hole_slots'] == [n for n, _ in requested], 'recovered wrong design')
    return dims


def verify_state(raw, report, pocket, requested, kernel, cadmpeg, counts):
    dims = verify_request(report, pocket, requested)
    if kernel:
        counts['ocp'] = plate_reference.check(report, **dims)['version']
        counts['kernel_states'] += 1
    if cadmpeg:
        ordered162.external(cadmpeg, raw, requested, STOCK[2])
        counts['rust_states'] += 1
        counts['rust_holes'] += len(requested)
    counts['states'] += 1


def survey(*, kernel=False, cadmpeg=None):
    counts = dict(selections=0, depth_edits=0, depth_reversals=0, removals=0, reinsertions=0,
                  states=0, kernel_states=0, ocp=None, rust_states=0, rust_holes=0,
                  native_edit_verified=False)
    results = []
    for pocket in (False, True):
        # A reduced selection always precedes its parent in this enumeration.
        previous = {}
        for choice in product('-TB', repeat=3):
            pattern = ''.join(choice)
            if pattern == '---':
                continue
            requested = cuts(pattern)
            raw, report = build(pocket, requested).build(identity=UID)
            verify_state(raw, report, pocket, requested, kernel, cadmpeg, counts)
            opened = generator.inspect(raw)[0]
            ids = {n: b['ids'] for (n, _), b in zip(requested, bindings(raw, count=len(requested)), strict=True)}
            record = dict(pocket=pocket, pattern=pattern, rows=report['specification_objects'],
                          faces=report['solid']['faces'], triangles=report['display']['triangles'],
                          volume_mm3=round(report['solid']['volume_mm3'], 6), edited_depths=[])
            counts['selections'] += 1
            previous[pattern] = raw, opened, ids
            for number, cut in requested:
                if len(requested) > 1:
                    key = pattern[:number-1] + '-' + pattern[number:]
                    reduced, survivor, kept = previous[key]
                    need(opened.without_hole(number)._render(UID) == reduced and
                         kept == {n: v for n, v in ids.items() if n != number}, 'lost a surviving owner')
                    counts['removals'] += 1
                    insert = survivor.hole if len(cut) == 3 else survivor.blind_hole
                    need(insert(*cut, number=number)._render(UID) == raw, 'failed reinsertion')
                    counts['reinsertions'] += 1
                if len(cut) == 3:
                    continue
                field = 'hole.depth' if len(requested) == 1 else f'hole{number}.depth'
                edited, _ = editor._change(raw, field, NEW, uid=NEXT)
                after, check = blind162.verify_depth(raw, edited, NEW, number=number)
                need(check['fixed_rims'] == 2*(len(requested)+int(pocket))-1, 'other rim moved')
                target = cuts(pattern, number)
                need(edited == build(pocket, target)._render(NEXT), 'different fresh build')
                verify_state(edited, after, pocket, target, kernel, cadmpeg, counts)
                counts['depth_edits'] += 1
                need(editor._change(edited, field, OLD, uid=UID)[0] == raw, 'failed depth reversal')
                counts['depth_reversals'] += 1
                record['edited_depths'].append(dict(number=number, **check['driver']))
            results.append(record)
    return dict(summary=counts, selections=results)


def exchange(*, kernel=False, cadmpeg=None):
    """Each individual X move collides. Joint position and depth swaps have the same shape."""
    a, b, c = (-65, 24, 10, 8), (-35, 24, 10, 13), (54, 18, 10)
    initial = [(1, a), (2, b), (3, c)]
    moved = [(1, (b[0], *a[1:])), (2, (a[0], *b[1:])), (3, c)]
    depths = [(1, (*a[:3], b[3])), (2, (*b[:3], a[3])), (3, c)]
    source, before = build(True, initial).build(identity=UID)
    offsets = [('hole1.offset_x', 35), ('hole2.offset_x', 65)]
    floors = [('hole1.depth', 13), ('hole2.depth', 8)]
    refused = 0
    for name, mm in offsets:
        try:
            editor.edit(source, name, mm)
        except ValueError as exc:
            need('intersecting or tangent tools' in str(exc), 'unexpected single-edit refusal')
            refused += 1
        else:
            raise ValueError('accepted overlapping single edit')
    swapped = editor._regenerate(source, offsets, uid=NEXT)[0]
    other = editor._regenerate(source, floors, uid=NEXT)[0]
    need(swapped == editor._regenerate(source, offsets[::-1], uid=NEXT)[0], 'change order matters')
    reverse = [('hole1.offset_x', 65), ('hole2.offset_x', 35)]
    need(editor._regenerate(swapped, reverse, uid=UID)[0] == source, 'failed joint reversal')
    counts = dict(states=0, kernel_states=0, ocp=None, rust_states=0, rust_holes=0)
    reports = []
    for raw, expected in ((source, initial), (swapped, moved), (other, depths)):
        _, report = generator.inspect(raw)
        verify_state(raw, report, True, expected, kernel, cadmpeg, counts)
        need(bindings(raw, count=3) == bindings(source, count=3), 'different local IDs')
        reports.append(report)
    old, intended, wrong = [r['solid'] for r in reports]
    need(isclose(old['volume_mm3'], intended['volume_mm3'], rel_tol=0, abs_tol=1e-6) and
         old['centroid_mm'][0] != intended['centroid_mm'][0], 'expected centroid motion at fixed volume')
    need(intended['rims'] == wrong['rims'] and
         all(isclose(a, b, abs_tol=1e-8, rel_tol=0)
             for a, b in zip(intended['centroid_mm'], wrong['centroid_mm'], strict=True)) and
         swapped != other, 'wrong geometry control')
    try:
        verify_request(reports[-1], True, moved)
    except ValueError as exc:
        need(str(exc) == 'recovered wrong design', 'unexpected ownership refusal')
    else:
        raise ValueError('accepted depth exchange as position exchange')
    return dict(**counts, refused_single_moves=refused, joint_reversal=True,
                volume_mm3=round(before['solid']['volume_mm3'], 6),
                centroid_x_mm=[round(s['centroid_mm'][0], 8) for s in (old, intended, wrong)],
                equal_rims=True, wrong_edit_refused=True, native_edit_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', action='store_true', help='compare separate Open CASCADE cuts')
    parser.add_argument('--cadmpeg', help='optional Rust executable')
    parser.add_argument('--exchange-only', action='store_true', help='run just the joint edit control')
    args = parser.parse_args()
    options = dict(kernel=args.kernel, cadmpeg=args.cadmpeg)
    try:
        data = dict(exchange=exchange(**options))
        if not args.exchange_only:
            data.update(survey(**options))
    except (ValueError, ImportError, OSError, SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
