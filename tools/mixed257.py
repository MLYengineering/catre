"""H-257. Reopen mixed Hole pairs and reject the other pair with the same solid.

python3 -m tools.mixed257     uses the H-223 SDK object, SciPy and cadquery-ocp
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from catre import plate_measure, studio
from tools import bridge223, constraints191, free255, kernel206, read223
from tools.read223 import require

SIZE = (60, 60, 20)


def matches(records, positions, holes, free):
    """Match both axes to the requested point. Equal distances alone cannot select a Hole."""
    if len(records) != len(positions) or len(positions) != len(holes):
        return False
    by_id = {p['hole']: p for p in positions}
    for i, (row, (x, y, diameter, *_)) in enumerate(zip(records, holes, strict=True)):
        point = by_id.get(row['hole'])
        if not point or point['xy'] != [x, y] or row['sketch'] != point['sketch'] or row['mm'] != diameter:
            return False
        if i and row['previous'] != records[i-1]['solid']:
            return False
        distances = row['offsets']
        want = [] if i == free else list(zip(bridge223.AXES, (abs(x), abs(y))))
        if [(d['axis'], d['mm']) for d in distances] != want:
            return False
        if len(distances) != len(point['offsets']):
            return False
        for d, peer in zip(distances, point['offsets'], strict=True):
            if d['targets'][1] != point['point'] or any(d[k] != peer[k] for k in ('targets', 'length', 'mm')):
                return False
    return True


def trial(folder, blind, free):
    plan = dict(schema=studio.SCHEMA, name='Pair', operations=[
        dict(kind='pad', name='Plate', plane='XY', profile=dict(
            points=[[-30, -30], [30, -30], [30, 30], [-30, 30]], edges=[['line']]*4),
             to=20, **{'from': 0}),
        *[dict(kind='hole', name=name, x=x, y=5, diameter=4,
               depth=7 if i == blind else None, free=i == free)
          for i, (name, x) in enumerate([('Left', -12), ('Right', 12)])]])
    states, points, bodies = {}, {}, {}
    for step in ('initial', 'move', 'resize'):
        if step == 'move':
            plan['operations'][1]['x'] += 1
        if step == 'resize':
            plan['operations'][2]['diameter'] += 1
        holes = [(-12 if step == 'initial' else -11, 5, 4), (12, 5, 5 if step == 'resize' else 4)]
        holes[blind] += (7,)
        raw, report = studio.write(plan)
        require(report['route'] == 'complete' and not {'dimensioned', 'not_dimensioned'} & report.keys(), 'binding changed')
        plan, notes = studio.read(raw)
        require(not notes and [op.get('depth') for op in plan['operations'][1:]] ==
                [7 if i == blind else None for i in range(2)], 'wrong limit')
        plate_measure.check(raw, width=60, length=60, height=20, hole=holes[0], second=holes[1])
        bodies[step] = free255.solid(raw)
        delta = kernel206.difference(bodies[step], free255.nominal(SIZE, None, holes))
        require(max(map(abs, delta)) < 1e-6, 'saved material differs from construction')
        points[step] = read223.positions(raw)
        ranks = constraints191.check(constraints191.Part(constraints191.specification(raw)))[1]
        left = [ranks[p['sketch']]['free'] for p in points[step]]
        require(left == [2 if i == free else 0 for i in range(2)], 'wrong freedom')
        states[step] = dict(holes_mm=holes, free_coordinates=left, vs_nominal_mm3=[round(x, 6) for x in delta])
        (folder/step).write_bytes(raw)
    readings = bridge223.worker('sdk', folder, *states)
    require(readings.keys() == states.keys(), 'missing SDK reading')
    for step, records in readings.items():
        state = states[step]
        require(matches(records, points[step], state['holes_mm'], free), 'wrong axis target or history')
        require(not matches(records, points[step], state['holes_mm'], 1-free), 'accepted opposite binding')
        state['held_offsets_mm'] = [d['mm'] for d in records[1-free]['offsets']]
    return states, bodies


def run():
    result = dict(sdk=bridge223.PINS['sdk'], native_edit_verified=False)
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        bridge223.unpack(root, ('sdk',))
        folder = root/'parts'
        folder.mkdir()
        for blind, order in enumerate(('blind_then_through', 'through_then_blind')):
            left, a = trial(folder, blind, 0)
            right, b = trial(folder, blind, 1)
            for step in a:
                require(max(map(abs, kernel206.difference(a[step], b[step]))) < 1e-6, 'swap altered material')
            result[order] = dict(left_free=left, right_free=right)
    return result


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, allow_nan=False))
