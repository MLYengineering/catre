"""Cross-check one generated M5.13 document with cadmpeg 1fed334, offline."""
import argparse
import json
from math import dist, radians
from pathlib import Path
from subprocess import SubprocessError

from catre import mounting_io, polygon_part, polygon_spec
from catre.scope import need
from tools import constraints191, reader141, tangent185


def compare(exe, raw):
    plan, _ = polygon_part.inspect(raw)
    (design, _, _), findings = reader141._read(exe, raw)
    need(not findings, 'cadmpeg findings')
    doc = tangent185.specification(raw)
    base = raw.index(doc.spec)
    part = constraints191.Part(doc.spec)

    def ref(serial):
        return f"catia:outer:entity-record#{base+doc.objects[serial]['at']:010}"

    def index(group, field='id'):
        items = design[group]
        lookup = {item[field]: item for item in items}
        need(len(lookup) == len(items), 'duplicate cadmpeg reference')
        return lookup

    # Compare every parameter exposed by the reader, including unused
    # defaults. Internal rows absent from its report remain untested.
    params = index('parameters')
    distances = sum(c['relation']['kind'] == 'distance' for c in design['sketch_constraints'])
    need(len(index('parameters', 'native_ref')) == 4+6*len(plan.bores)+distances,
         'cadmpeg parameter coverage')
    serials = {ref(s): s for s in doc.objects}
    for p in params.values():
        row = doc.objects[serials[p['native_ref']]]
        value = row['value']
        if value is None:
            value = constraints191.SHORT[doc.spec[row['value_at']]]
        if row['kind'] == 'ANGLE':
            value = radians(value)
        need(p['name'].split('#')[0] == row['role'] and p['value']['value'] == value,
             'cadmpeg parameter role or value')

    def feature_id(key):
        return int(key.rsplit('-', 1)[1])

    sketches = {feature_id(s['id']): s['id'] for s in design['sketches']}
    entities = index('sketch_entities')
    by_ref = index('sketch_entities', 'native_ref')
    max_delta = 0.
    edges = [s for s in doc.links[15]['links']['_FtrList'] if doc.objects[s]['kind'] == '2DLine']
    for s, edge in zip(edges, polygon_spec._path(plan), strict=True):
        line = by_ref[ref(s)]
        need(line['sketch'] == sketches[15] and not line['construction']
             and line['definition']['value']['kind'] == 'line', 'cadmpeg Pad line')
        for side, xy in (('start', edge.start), ('end', edge.end)):
            point = by_ref[ref(doc.links[s]['links'][side.title()+'Point'])]
            need(point['roles'] == [{'of': line['id'], 'role': {'kind': side}}], 'cadmpeg point role')
            for pos in (point['definition']['value']['value'], line['definition']['value']['value'][side]):
                delta = dist((pos['u'], pos['v']), xy)
                need(delta < 1e-8, 'cadmpeg directed endpoint')
                max_delta = max(max_delta, delta)

    constraints = index('sketch_constraints', 'native_ref')
    for owner in part.sketches:
        for serial in part.constraints(owner):
            c = constraints[ref(serial)]
            relation = c['relation']
            kind = constraints191.KINDS[part.rows[serial]['number']]
            need(c['sketch'] == sketches[owner] and
                 relation['kind'] == ('coincident' if kind == 'coincidence' else kind), 'cadmpeg relation')
            # H/V relations encode the axis by kind. All other targets
            # must resolve in stored order, including explicit axes.
            fields = 'a' if kind in ('horizontal', 'vertical') else 'ab'
            for field, ea in zip(fields, part.links(serial, 'elts')):
                operand = relation['value'][field]
                target = part.rows[ea]['kind']
                if target in constraints191.AXES:
                    axis = {'2DAxis_HDirection': 'x_axis', '2DAxis_VDirection': 'y_axis'}[target]
                    need(operand == dict(kind='frame', value=axis), 'cadmpeg axis')
                else:
                    need(operand['kind'] == 'entity' and entities[operand['value']]['native_ref'] == ref(ea),
                         'cadmpeg constraint target')
            if kind == 'distance':
                length, = part.links(serial, 'values')
                p = params[relation['value']['value']['value']]
                need(p['native_ref'] == ref(length), 'cadmpeg distance binding')
    pad_relations = 3*len(edges)
    need(len(constraints) == pad_relations+2*len(plan.bores), 'cadmpeg constraint count')

    ops = [(f['id'], f['definition']['operation']) for f in design['features']]
    pad, = [op['value'] for _, op in ops if op['kind'] == 'extrude']
    pick, = pad['profile']['picks']['value']
    need(pick['target'] == dict(kind='sketch', value=sketches[15]), 'cadmpeg Pad profile')
    for label, serial, mm in (('start', 32, 0.), ('end', 29, plan.length)):
        p = params[pad['span'][label]['value']['value']]
        need(p['native_ref'] == ref(serial) and p['value']['value'] == mm, 'cadmpeg Pad limit')
    holes = [(key, op['value']) for key, op in ops if op['kind'] == 'hole']
    for (key, op), bore in zip(holes, plan.bores, strict=True):
        fields = doc.links[feature_id(key)]['links']
        sketch = sketches[fields['Sketch']]
        point, = [e for e in entities.values() if e['sketch'] == sketch]
        pick, = op['positions']['value']['points']['picks']['value']
        need(pick['target'] == dict(kind='sketch', value=sketch) and
             point['definition']['value'] == dict(kind='point', value=dict(u=bore.center[0], v=bore.center[1])),
             'cadmpeg Hole center')
        shape = op['shape']
        need(op['extent'] == dict(kind='last') and shape['kind'] == 'bore' and shape['head']['kind'] == 'plain'
             and op['direction']['resolved'] == dict(x=0, y=0, z=1), 'cadmpeg through Hole')
        diameter = params[shape['diameter']['value']]
        depth, = [p for p in params.values() if p['name'] == 'Depth' and p['owner']['value'] == key]
        need(diameter['native_ref'] == ref(fields['Diameter']) and diameter['value']['value'] == bore.diameter
             and depth['value']['value'] == plan.length, 'cadmpeg Hole parameters')
    return dict(pad_limits=2, profile_edges=len(edges), max_endpoint_delta_mm=max_delta,
                pad_relations=pad_relations, hole_relations=len(constraints)-pad_relations,
                parameters=len(params), holes=len(holes),
                findings=findings, native_edit_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('part', type=Path)
    parser.add_argument('--cadmpeg', required=True, help='path to the local reader executable')
    args = parser.parse_args()
    try:
        print(json.dumps(compare(args.cadmpeg, mounting_io.load(args.part)), indent=2, allow_nan=False))
    except (ImportError, OSError, ValueError, SubprocessError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
