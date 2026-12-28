"""H-141. A direct, reversible thickness edit on generated K20 controls only."""
from math import copysign
from struct import pack

from catre.check_document import read_regions
from catre.height75 import encode, geometry_slots
from catre.position import distance
from catre.position68 import solve
from catre.radius import verify_radius
from catre.scope import first_pad, need
from catre.sketch_dimension import verify_dimensions
from catre.spec_stream import parse, ref
from catre.synchro import State
from tools import bore56, display141, key80, motion115, pocket73, solver77, table61
from tools.mixed55 import Experiment


def _limits(e, cut, height):
    """Separate the Pad, active limit and the generated detached copy from offsets."""
    pad, _, hole = (step.operation for step in e.chain)
    end = e.link(pad, 'EndLimit', 'Limit')
    start = e.link(hole, 'StartLimit', 'HoleLimit')
    detached, = e.group('HoleLimit') - {start}
    tags = table61.evidence(e, hole)
    mode = e.link(start, 'Type', 'HoleLimitType')
    need(tags['thread']['state'] == 'smooth' and tags['limit']['ea'] == mode
         and bytes.fromhex(tags['limit']['tail']) ==
         b'\x81\x92\x82'+ref(e.w, 'HoleLimitType')+b'\x84\x81I', 'Up To Last signature')
    need(e.owners.get(detached) is None and e.fields(detached)['_FtrList'] == [90, 91, 92]
         and e.fields(detached)['Type'] == 90, 'unknown detached group')
    need(cut['length']['evidence'] == 'roster only' and
         [p['xy'] for p in cut['section_points']] == [[12, 5], [0, 5]], 'through section')
    state = State(e.s, e.rows, e.w)
    synced = [i for step in e.chain for i in (step.operation, step.result)]
    synced.extend([end, start, cut['position']['ea'], cut['offsets']['solver'],
                   *cut['offsets']['constraints']])
    need(all(not state.stale(i) and state.role(i) == 'synced' for i in synced), 'pending input')
    bindings = {r['ea']: r['target'] for r in key80.bindings(e.s) if r['kind'] == 'MFparameter'}
    need(bindings.keys() == e.group('MFparameter'), 'parameter coverage')
    slots = []
    for group, owner, role, tag in ((end, pad, 'Length', 0x84), (start, hole, 'Depth', 0x96),
                                    (detached, None, 'Depth', 0x84)):
        target = e.fields(group)['Length']
        n = e.node(target, 'LENGTH')
        need(e.owners[target] == group and n.role == role and n.value == height
             and n.payload is not None, 'inconsistent length')
        parents = [e.owners[i] for i, t in bindings.items() if t == target]
        need(parents == ([] if owner is None else [owner]), 'length binding')
        tail = bytes((tag, 0x96, 0x82))+ref(e.w, 'LENGTH')+b'\xe6'+pack('<d', height)+b'\x81I'
        stop = e.rows[target].end
        need(n.payload == stop-10 and e.s[stop-len(tail):stop] == tail, 'length encoding')
        slots.append(e.base+n.payload)
    need(slots[:2] == [e.length(end, 'Length', 'Length')['offset'], cut['length']['offset']],
         'length span')
    return slots


def _position(e, cut):
    """Recover signs from the point. An Offset expresses a magnitude to a named axis."""
    sketch = cut['offsets']
    point = cut['point']
    equations, values = [], {}
    for d, datum, kind, coord in zip(sketch['dimensions'], ('vertical', 'horizontal'),
                                     ('2DAxis_VDirection', '2DAxis_HDirection'),
                                     point['xy'], strict=True):
        relation = distance(e.s, e.rows, e.w, e.nodes, d['constraint'])
        need(relation['reference_kind'] == kind and relation['matches']
             and relation['sketch'] == sketch['sketch'] and relation['point'] == point['ea']
             and relation['length'] == d['length'] and relation['stored_mm'] == abs(coord),
             'offset reference')
        values[datum] = copysign(relation['stored_mm'], coord)
        equations.append({'from': datum, 'distance': datum})
    solution, _ = solve(equations, values, dict(width=180, depth=100))
    return solution['x'], solution['y']


def _model(raw, height):
    """Plan just the 58 model fields. Do not call a document or display generator."""
    e = Experiment(raw)
    need(e.s[83:94] == b'V5R21SP0HF0' and len(e.rows) == 120 and
         [(s.kind, s.operation) for s in e.chain] == [('Pad', 25), ('Pocket', 62), ('Hole', 93)],
         'expected generated K20')
    cut = e.run()['records'][-1]
    need([o[1] for o in solver77.ordinals(e)] == list(range(1, 12)), 'constraint ordinals')
    slots = _limits(e, cut, height)
    xy = _position(e, cut)
    regions = read_regions(raw)
    spec, cgm, history = (regions[i] for i in (16, 20, 23))
    dims = first_pad(cgm.payload, history.payload, {i: r.kind for i, r in e.rows.items()})
    axes = verify_dimensions(e.s, e.rows, e.w, 15, centered=True)
    need(dims['stored_mm'] == [180, 100, height] and
         [e.node(i-1, 'LENGTH').value for i in axes] == [180, 100], 'stock')
    pocket = pocket73.trace(raw)
    radius = verify_radius(e.s, parse(e.s), e.nodes, sk=55)
    need(pocket['center_mm'] == [0, 0] and pocket['depth_mm'] == 10
         and pocket['radius_mm'] == radius['stored'] == 15, 'fixed Pocket')
    info, plans = motion115.locate(raw)
    need(info['xy'] == xy and info['radius'] == 5 and
         {k: v[0] for k, v in plans.items()} == {118: 0, 120: 1}, 'signed position')
    walls = bore56.trims(raw)
    need(len(walls) == 2 and bore56.inspect_hole(e, cut, walls)['lines'] == 1, 'Hole trims')

    fields = {p: 'height' for p in slots}
    need(len(fields) == 3 and all(spec.offset <= p <= spec.offset+len(spec.payload)-8
                                  for p in fields), 'specification ranges')
    for pos, (_, _, rule) in geometry_slots(cgm.payload, history.payload).items():
        fields[cgm.offset+pos] = rule
    end = 0
    for p, rule in sorted(fields.items()):
        value = encode(rule, height)
        need(end <= p and raw[p:p+len(value)] == value, 'stale model field')
        end = p+len(value)
    need(len(fields) == 58 and end <= cgm.offset+len(cgm.payload), 'model ranges')
    return fields, (xy, cut['offsets'], info, pocket)


def _project(raw, old, new):
    need((old, new) in ((25, 27), (27, 25)), 'unsupported height')
    fields, fixed = _model(raw, old)
    out = bytearray(display141.rebuild(raw, old, new))
    for p, rule in fields.items():
        value = encode(rule, new)
        out[p:p+len(value)] = value
    trial = bytes(out)
    need(_model(trial, new) == (fields, fixed), 'field, position or sibling drift')
    return trial


def verify(raw, raised):
    """Refuse any missing, misplaced or unrelated edit by rediscovering the inverse."""
    need(_project(raised, 27, 25) == raw, 'height inverse mismatch')
