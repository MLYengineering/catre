"""Inspect, compare or simulate selected R21 sketches. Never edit a file."""
import argparse
import json
from pathlib import Path

from catre.scope import need
from tools import sketch_links94 as links
from tools.native94 import geometry, matches
from tools.sketch_math95 import analyze, resize


def dependencies(s):
    """Use ordered local roles, independent of global serials, OIDs and aliases."""
    need(not any('formula' in d for d in s['dimensions']), 'formula comparison unsupported')
    names = {s['solver']: 'solver', s['axis']: 'support',
             **dict(zip(s['axes'], ('origin', 'horizontal', 'vertical'), strict=True))}
    for group in ('points', 'lines', 'circles', 'constraints'):
        for i, item in enumerate(s[group]):
            names[item['ea']] = group[:-1]+str(i)
    return dict(
        roster=[names[k] for k in s['roster']], indexed=s['indexed'],
        children=[names[k] for k in s['children']],
        endpoints=[[names[r['start']], names[r['end']]] for r in s['lines']],
        centers=[names[r['center']] if r['center'] is not None else None for r in s['circles']],
        constraints=[[r['type'], [names[k] for k in r['targets']]] for r in s['constraints']],
        dimensions=[[names[d['constraint']], d['kind'], d['mm']]
                    for d in s['dimensions']])


def compare(left, right):
    """Compare two selected profiles. Call order, orientation and membership matter."""
    a, b = dependencies(left), dependencies(right)
    ga, gb = geometry(left), geometry(right)
    delta = {key: [a[key], b[key]] for key in a if a[key] != b[key]}
    same = matches(ga, gb)
    return dict(sketches=[left['ea'], right['ea']], same_ordered_geometry=same,
                geometry_delta=None if same else [ga, gb], dependency_delta=delta)


def _wire(raw, sketch):
    try:
        return links.wire_support(raw, sketch)
    except links.UNSUPPORTED as exc:
        return dict(matched=None, unsupported=links._reason(exc))


def inspect(raw, *, sketch=None, outline=None, radius=None, hold_center=False,
            length=None, mm=None, against=None, other_sketch=None):
    """All geometric comparisons use the caller's common local XY frame."""
    need((length is None) == (mm is None), 'use --length and --mm together')
    need(radius is None or length is None, 'choose one edit')
    need(not hold_center or radius is not None, '--hold-center requires --radius')
    need((against is None) == (other_sketch is None), 'use --against and --other-sketch together')
    need(against is None or (radius is None and length is None), 'compare the stored sketches before editing')
    if sketch is None:
        need(all(v is None for v in (outline, radius, length, against)), 'select --sketch first')
        return links.scan(raw)
    s = links.extract_one(raw, sketch)
    result = dict(sketch=s)
    if against is not None:
        other = links.extract_one(against, other_sketch)
        result['comparison'] = compare(s, other)
        if other['closed']:
            result['comparison']['other_wire'] = _wire(against, other)
    if not s['closed']:
        need(outline is None and radius is None and length is None, 'a closed profile is required')
        result['analysis'] = None
        return result
    result['wire'] = _wire(raw, s)
    outer = links.extract_one(raw, outline) if outline is not None else None
    stats = analyze(s, outline=outer, radius=radius, fix_center=hold_center)
    if length is not None:
        stats['edit'] = resize(s, length_ea=length, mm=mm, outline=outer)
    result['analysis'] = stats
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file', type=Path)
    cli.add_argument('--sketch', type=int, help='local PRTSketch serial, omit for inventory')
    cli.add_argument('--outline', type=int, help='polygon in the same XY frame')
    cli.add_argument('--radius', type=float, help='new radius in mm')
    cli.add_argument('--hold-center', action='store_true', help='assume the stored center stays fixed')
    cli.add_argument('--length', type=int, help='rectangle LENGTH serial')
    cli.add_argument('--mm', type=float)
    cli.add_argument('--against', type=Path)
    cli.add_argument('--other-sketch', type=int)
    args = vars(cli.parse_args())
    try:
        raw = args.pop('file').read_bytes()
        if args['against'] is not None:
            args['against'] = args['against'].read_bytes()
        report = inspect(raw, **args)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        cli.error(str(exc))


if __name__ == '__main__':
    main()
