"""H-166. Check the predeclared mounting plate before and after a joint edit."""
import argparse
from collections import Counter
from itertools import product
import json
from math import isclose

from catre import editor, generator, plate_measure
from catre.check_document import read_regions
from catre.scope import need
from tools import k24, ordered162, plate_reference, repeat158
from tools.reorder159 import bindings


# Independent requests and Open CASCADE targets frozen in the roadmap at 7f13cc3.
BEFORE = dict(width=180, length=110, height=20, pocket=(50, 30, 6),
              hole=(-65, 24, 10, 8), second=(-35, 24, 10, 13), third=(54, 18, 10))
AFTER = dict(BEFORE, height=24, pocket=(50, 30, 9), hole=(-65, 24, 10, 12))
TARGETS = ((383779.867530, (-0.02148805, -0.17681595, 10.18329120)),
           (457851.548999, (-0.01046393, -0.17702919, 12.24575753)))
CHANGES = [('pad.height', 24), ('pocket.depth', 9), ('hole1.depth', 12)]


def plate(d):
    plan = generator.pad(d['width'], d['length'], d['height']).rectangular_pocket(*d['pocket'])
    return plan.blind_hole(*d['hole'], number=1).blind_hole(*d['second'], number=2).hole(*d['third'])


def rectangle(design, pocket):
    """Follow the Rust reader's profile and parameter picks without using catre serials."""
    width, length, depth = pocket
    operation, = [f for f in design['features'] if f.get('name') == 'Pocket_Rect']
    sketch, = [f for f in design['features'] if f.get('name') == 'Sketch_Rect']
    cut = operation['definition']['operation']
    profile = sketch['definition']['operation']
    sid = profile['value']
    selected, = [s for s in design['sketches'] if s['id'] == sid]
    need(selected['solve']['status'] == 'current', 'Rust rectangular sketch status')
    need(cut['kind'] == 'extrude' and profile['kind'] == 'sketch' and
         cut['value']['output']['boolean'] == {'kind': 'apply', 'op': {'kind': 'cut'}} and
         cut['value']['profile']['picks']['value'] == [{'target': profile}], 'Rust Pocket profile')

    def driver(owner, name, mm):
        p, = [p for p in design['parameters'] if p['name'] == name and
              p['owner'] == {'kind': 'feature', 'value': owner['id']}]
        need(p['value'] == {'kind': 'number', 'value': mm}, 'Rust rectangular driver')
        return {'kind': 'parameter', 'value': p['id']}

    need(cut['value']['span']['end'] == {'kind': 'amount', 'value': driver(operation, 'Depth', depth)},
         'Rust Pocket depth')
    entities = {e['id']: e['definition']['value'] for e in design['sketch_entities'] if e['sketch'] == sid}
    points = {k: (v['value']['u'], v['value']['v']) for k, v in entities.items() if v['kind'] == 'point'}
    x, y = width/2, length/2
    corners = [(-x, -y), (x, -y), (x, y), (-x, y)]
    edges = {k: tuple((v['value'][end]['u'], v['value'][end]['v']) for end in ('start', 'end'))
             for k, v in entities.items() if v['kind'] == 'line'}
    need(len(entities) == 8 and sorted(points.values()) == sorted(corners) and
         sorted(edges.values()) == sorted(zip(corners, corners[1:]+corners[:1])), 'Rust rectangle edges')
    relations = [c['relation'] for c in design['sketch_constraints'] if c['sketch'] == sid]
    need(Counter(r['kind'] for r in relations) ==
         dict(horizontal=2, vertical=2, equal_distance=2, distance=2), 'Rust rectangle constraints')
    centered = []
    for r in relations:
        if r['kind'] == 'equal_distance':
            pair = []
            for side in ('first', 'second'):
                entity, ref = r['value'][side]
                need(ref == {'kind': 'frame', 'value': 'origin'}, 'Rust centering reference')
                pair.append(entity['value'])
            centered.append(set(pair))
    for axis, (key, mm) in enumerate((('Length', width), ('Length#1', length))):
        direction = ('horizontal', 'vertical')[axis]
        lines = {k for k, (a, b) in edges.items() if a[axis] != b[axis]}
        need(lines in centered and lines == {r['value']['a']['value'] for r in relations
                                             if r['kind'] == direction}, 'Rust opposite line constraints')
        param = driver(sketch, key, mm)
        link, = [r['value'] for r in relations if r['kind'] == 'distance' and r['value']['value'] == param]
        a, b = [points[link[k]['value']] for k in ('a', 'b')]
        need(abs(a[axis]-b[axis]) == mm and a[1-axis] == b[1-axis], 'Rust dimension endpoints')


def measure(raw, request, prediction, *, kernel, cadmpeg):
    _, report = generator.inspect(raw)
    need(report['design_mm'] == request and report['hole_slots'] == [1, 2, 3]
         and report['operations'] == ['Pad', 'Pocket', 'Hole', 'Hole', 'Hole']
         and not report['native_edit_verified'], 'recovered wrong plate')
    solid, mesh = report['solid'], report['display']
    volume, center = prediction
    need(isclose(solid['volume_mm3'], volume, abs_tol=1e-6, rel_tol=0) and
         all(isclose(a, b, abs_tol=1e-8, rel_tol=0) for a, b in zip(solid['centroid_mm'], center, strict=True))
         and solid['window_corners'] == mesh['window_corners'], 'frozen geometry target')
    version = plate_reference.check(report, **request)['version'] if kernel else None
    if cadmpeg:
        holes = list(enumerate((request['hole'], request['second'], request['third']), 1))
        design = ordered162.external(cadmpeg, raw, holes, request['height'])
        rectangle(design, request['pocket'])
    return dict(design_mm=request, volume_mm3=round(solid['volume_mm3'], 6),
                centroid_mm=[round(v, 8) for v in solid['centroid_mm']], rims=solid['rims'],
                corners=solid['window_corners'], faces=solid['faces'], triangles=mesh['triangles'],
                display_mm3=round(mesh['volume_mm3'], 6), objects=report['specification_objects'],
                ocp=version, rust_bindings_checked=bool(cadmpeg))


def controls(target):
    """Transplant just one saved representation, keeping the final specification."""
    results = {}
    regions = read_regions(target)
    for name, request in [('old_pocket_floor', dict(AFTER, pocket=BEFORE['pocket'])),
                          ('old_pad_and_exit', dict(AFTER, height=BEFORE['height'])),
                          ('rotated_pocket', dict(AFTER, pocket=(30, 50, 9)))]:
        other = read_regions(plate(request)._render(repeat158.NEXT))
        reasons = {}
        for slot, layer in ((20, 'CGM'), (36, 'display')):
            crossed = k24.assemble(regions, {slot: other[slot].payload})
            try:
                plate_measure.check(crossed, **AFTER)
            except ValueError as exc:
                need(str(exc).startswith(layer+' '), 'unexpected rejection')
                reasons[layer] = str(exc)
            else:
                raise ValueError('accepted stale '+layer)
        results[name] = reasons
    return results


def selections(*, kernel=False, cadmpeg=None):
    """Keep the original three centers. Try each nonempty set of operations."""
    cuts = (BEFORE['hole'], BEFORE['second'], (*BEFORE['third'], 11))
    stock = {k: BEFORE[k] for k in ('width', 'length', 'height', 'pocket')}
    base = generator.pad(180, 110, 20).rectangular_pocket(50, 30, 6)
    rows = []
    for pattern in product('-BT', repeat=3):
        requests = [(n, cut if kind == 'B' else cut[:3])
                    for n, (kind, cut) in enumerate(zip(pattern, cuts, strict=True), 1) if kind != '-']
        if not requests:
            continue
        plan = base
        for n, cut in reversed(requests):
            add = plan.hole if len(cut) == 3 else plan.blind_hole
            plan = add(*cut, number=n)
        raw, report = plan.build(identity=repeat158.UID)
        expected = dict(stock, **dict(zip(('hole', 'second', 'third'), [v for _, v in requests])))
        need(report['design_mm'] == expected and report['hole_slots'] == [n for n, _ in requests],
             'recovered wrong selection')
        if kernel:
            plate_reference.check(report, **expected)
        if cadmpeg:
            rectangle(ordered162.external(cadmpeg, raw, requests, 20), expected['pocket'])
        rows.append(dict(pattern=''.join(pattern), faces=report['solid']['faces'],
                         volume_mm3=round(report['solid']['volume_mm3'], 6)))
    return dict(cases=rows, kernel_checked=kernel, rust_bindings_checked=bool(cadmpeg))


def run(*, kernel=False, cadmpeg=None):
    first, last = repeat158.UID, repeat158.NEXT
    source = plate(BEFORE)._render(first)
    before = measure(source, BEFORE, TARGETS[0], kernel=kernel, cadmpeg=cadmpeg)
    original = editor.inspect(source)
    target, model = editor._regenerate(source, CHANGES, expected_sha256=original['sha256'], uid=last)
    need(target == plate(AFTER)._render(last) and model.family == 'M5.8', 'different fresh build')
    after = measure(target, AFTER, TARGETS[1], kernel=kernel, cadmpeg=cadmpeg)
    drivers = original['editable_mm']
    need(len(drivers) == 15 and model.values == {**drivers, **dict(CHANGES)}, 'other driver changed')
    undo = [(k, drivers[k]) for k, _ in CHANGES]
    need(editor._regenerate(target, undo, uid=first)[0] == source, 'joint edit reversal')
    owners = bindings(source, count=3, include_limit=True)
    need(bindings(target, count=3, include_limit=True) == owners, 'changed Hole owners')
    bare = plate(AFTER).without_pocket()._render(last)
    reopened, _ = generator.inspect(bare)
    need([b['ids'] for b in bindings(bare, count=3, include_limit=True)] == [b['ids'] for b in owners] and
         reopened.rectangular_pocket(*AFTER['pocket'])._render(last) == target, 'reinsertion failed')
    return dict(before=before, after=after, changed_mm=dict(CHANGES), fixed_drivers=len(drivers)-3,
                stable_hole_ids=sum(len(b['ids']) for b in owners), byte_reversal=True,
                byte_reinsertion=True, rejected=controls(target), native_edit_verified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', action='store_true', help='compare independent Open CASCADE cuts')
    parser.add_argument('--cadmpeg', help='optional Rust executable')
    parser.add_argument('--selections', action='store_true', help='also check all 26 Hole selections')
    args = parser.parse_args()
    result = run(kernel=args.kernel, cadmpeg=args.cadmpeg)
    if args.selections:
        result['selections'] = selections(kernel=args.kernel, cadmpeg=args.cadmpeg)
    print(json.dumps(result, indent=2))
