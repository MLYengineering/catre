"""Optional independent check of on-axis through Holes with cadmpeg 1fed334."""
from math import isclose
from pathlib import Path

from catre import generator
from catre.mounting_io import load
from catre.scope import need
from tools.reader141 import _read


def compare(exe, raw):
    plan, _ = generator.inspect(raw)
    need(plan.positioned and not plan.recess and not plan.has_blind, 'expected a plate with through Holes')
    (design, _, _), issues = _read(exe, raw)
    need(not issues, 'cadmpeg finding')
    return check_holes(design, plan.holes)


def check_holes(design, expected_holes):
    """Compare the Rust neutral design with an ordered list of through Holes."""
    params = {p['id']: p for p in design['parameters']}
    picks, counts = set(), dict(holes=0, distances=0, coincidences=0)

    def verify(link, expected):
        p = params[link['value']]
        need(link['kind'] == 'parameter' and p['value']['kind'] == 'number'
             and isclose(p['value']['value'], expected, rel_tol=0, abs_tol=1e-8), 'wrong parameter')
        return p

    features = [(f['id'], f['definition']['operation']) for f in design['features']]
    holes = [(i, f['value']) for i, f in features if f['kind'] == 'hole']
    need(len(holes) == len(expected_holes), 'Hole count')
    for (owner, op), bore in zip(holes, expected_holes, strict=True):
        need(op['extent']['kind'] == 'last', 'through limit')
        p = verify(op['shape']['diameter'], bore.diameter)
        need(p['owner'] == {'kind': 'feature', 'value': owner}, 'wrong diameter owner')
        pick, = op['positions']['value']['points']['picks']['value']
        sketch = pick['target']['value']
        need(sketch not in picks and pick['target']['kind'] == 'sketch', 'duplicate or invalid sketch')
        picks.add(sketch)
        pt, = [e for e in design['sketch_entities'] if e['sketch'] == sketch]
        need(pt['definition']['value'] == {'kind': 'point', 'value': {'u': bore.x, 'v': bore.y}},
             'wrong signed point')
        entity = {'kind': 'entity', 'value': pt['id']}
        relations = [c['relation'] for c in design['sketch_constraints'] if c['sketch'] == sketch]
        need(len(relations) == 2, 'constraint count')
        for axis, coord in (('y_axis', bore.x), ('x_axis', bore.y)):
            frame = {'kind': 'frame', 'value': axis}
            if coord:
                distance, = [c['value'] for c in relations if c['kind'] == 'distance'
                             and c['value']['a'] == frame and c['value']['b'] == entity]
                verify(distance['value'], abs(coord))
                counts['distances'] += 1
            else:
                need({'kind': 'coincident', 'value': {'a': entity, 'b': frame}} in relations,
                     'missing axis coincidence')
                counts['coincidences'] += 1
        counts['holes'] += 1
    return counts


if __name__ == '__main__':
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cadmpeg')
    parser.add_argument('part', type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.cadmpeg, load(args.part))))
