"""H-224: planes as features of the part, and sketches that follow the plane or the flat face they stand on.

The rows hold what H-198 measured and the field states come from H-188. A face is named as in H-190.
A plan says {kind: plane, name, of, offset} or {kind: plane, name, of, axis, angle}, and a sketch then
says plane: NAME, or on: {feature, face, at} for a flat face of an earlier pad or pocket.

    python3 -m tools.plane224 learn         cut the rows out of the record of H-188

Nothing here ran in CATIA.
"""
import json
from math import cos, hypot, pi, radians, sin
from pathlib import Path
import sys

from catre import studio as S
from tools import native212 as N

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h224.json'
ROLES = dict(GSMTool='Open_body', LENGTH='Offset', ANGLE='Angle')
KINDS = ('GSMTool|Open_body', 'GSMPlane', 'GSMPlaneOffset', 'GSMPlaneAngle', 'GSMAxisExplicit', 'GSMInternal')
SKETCHED = ('pad', 'pocket', 'hole', 'shaft', 'groove', 'rib', 'slot')
LEVEL = 1e-6                                        # a normal this close to z takes h along x (H-198)
NEAR = 1e-6


# ---------------------------------------------------------------- where things lie

dot = lambda a, b: sum(x*y for x, y in zip(a, b))
cross = S._cross
along = lambda p, d, t: [x+t*y for x, y in zip(p, d)]
back = lambda a: [-x for x in a]
far = lambda a, b: max(abs(x-y) for x, y in zip(a, b))


def natural(p, n):
    """Origin, horizontal and vertical of a new sketch on the plane through p with the normal n, as CATIA lays them."""
    unit = lambda a: [x/hypot(*a) for x in a]
    n = unit(n)
    o = [dot(p, n)*x for x in n]
    if hypot(n[0], n[1]) < LEVEL:
        h = unit(along((1, 0, 0), n, -n[0]))
        v = cross(n, h)
    else:
        v = unit(along((0, 0, 1), n, -n[2]))
        h = cross(v, n)
    return [[0.0+x if abs(x) > 1e-15 else 0.0 for x in w] for w in (o, h, v)]


def normal(f):
    return cross(f[1], f[2])


def _turned(n, k, degrees):
    c, s, x = cos(radians(degrees)), sin(radians(degrees)), cross(k, n)
    return [c*n[i]+s*x[i]+(1-c)*dot(k, n)*k[i] for i in range(3)]


def plane(name, ops):
    """(point, normal) of a plane of the origin or of the plan. An offset keeps the normal, whatever its sign."""
    if name in S.FRAMES:
        return [0.0]*3, cross(*S.FRAMES[name])
    op = ops[name]
    p, n = plane(op['of'], ops)
    return (along(p, n, op['offset']), n) if 'offset' in op else ([0.0]*3, _turned(n, _axis(op['axis']), op['angle']))


def _axis(letter):
    return [float(c == letter) for c in 'XYZ']


def frame(op, ops):
    """Origin, horizontal and vertical of the sketch of an operation."""
    if 'frame' in op:
        return op['frame']
    where = op.get('plane', 'XY')
    if where in S.FRAMES:
        return [[0.0]*3, *map(list, S.FRAMES[where])]
    return natural(*(face(op['on'], ops) if where == 'face' else plane(where, ops)))


def _sides(profile):
    """Which way round an outline runs: 1 against the clock. By its corners and points on its arcs."""
    points = S.traced(profile)
    return 1 if sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(points, points[1:]+points[:1])) > 0 else -1


def faces(op, ops):
    """The flat faces a pad or pocket makes: (face, ends of the side, point, normal out of the material, corners). Those of an
    imported solid have their number in the place of the ends."""
    if op['kind'] == 'solid':
        from tools import solid256
        return [('stored', tag, *rest) for tag, *rest in solid256.flat(op)] if 'solid' in op else []
    o, h, v = frame(op, ops)
    n, cut = cross(h, v), 1 if op['kind'] == 'pad' else -1
    put = lambda q, z: along(along(along(o, h, q[0]), v, q[1]), n, z)
    a, b, c, d = S.bounds(op['profile'])
    out = [(word, None, along(o, n, op[key]), [way*cut*x for x in n], [put(q, op[key]) for q in ((a, b), (c, b), (c, d), (a, d))])
           for word, key, way in (('end', 'to', 1), ('start', 'from', -1))]
    points = op['profile'].get('points', [])
    turn = _sides(op['profile']) if points else 0
    for i, e in enumerate(op['profile'].get('edges', [])):
        p, q = points[i], points[(i+1) % len(points)]
        if e[0] == 'line':
            size = hypot(q[0]-p[0], q[1]-p[1])/turn/cut
            out.append(('side', [p, q], put(p, 0), [((q[1]-p[1])*h[k]-(q[0]-p[0])*v[k])/size for k in range(3)], [put(r, op[z]) for r in (p, q) for z in ('from', 'to')]))
    return out


def _meant(ref, ops):
    same = lambda t: t is not None and min(far(t[0]+t[1], ref['at'][0]+ref['at'][1]), far(t[1]+t[0], ref['at'][0]+ref['at'][1])) < S.CLOSE
    found = [f for f in faces(ops[ref['feature']], ops) if f[0] == ref['face'] and (f[1] == ref['tag'] if f[0] == 'stored' else 'at' not in ref or same(f[1]))]
    S.demand(len(found) == 1 and (ref['face'] != 'side' or 'at' in ref), 'a sketch stands on a flat face')
    return found[0]


def face(ref, ops):
    """Point and normal of a flat face. The normal points out of the material."""
    return _meant(ref, ops)[2:4]


def alone(ref, ops):
    """Refuses a face that may have become one with a face of another feature: CATIA then gives both another name (H-190)."""
    _, _, p, n, corners = _meant(ref, ops)
    box = lambda pts: [(min(q[k] for q in pts)-NEAR, max(q[k] for q in pts)+NEAR) for k in range(3)]
    for name, op in ops.items():
        if name == ref['feature'] or op['kind'] not in ('pad', 'pocket', 'solid'):
            continue
        for _, _, q, m, others in faces(op, ops):
            touch = all(a[0] <= b[1] and b[0] <= a[1] for a, b in zip(box(corners), box(others)))
            S.demand(not (touch and far(n, m) < NEAR and abs(dot(along(p, q, -1), n)) < NEAR),
                     f'a face of {name} lies in the same plane, so the face of {ref["feature"]} may have another name')


# ---------------------------------------------------------------- the plan

def checked(op, name, called):
    """A plane of a plan in its plain form."""
    S.demand(str(op.get('name') or name) not in (*S.FRAMES, 'frame', 'face'), f'{name}: a plane cannot have this name')
    how = [k for k in ('offset', 'angle') if k in op]
    S.demand(len(how) == 1, f'{name}: a plane has an offset, or an axis and an angle')
    more = set(op)-{'kind', 'name', 'of', *how, *(['axis'] if 'angle' in op else [])}
    S.demand(not more, f'{name}: {", ".join(sorted(map(str, more)))} cannot be written for a plane')
    of = op.get('of')
    if of not in S.FRAMES:
        made = called.get(of) if isinstance(of, str) else None
        S.demand(made and made['kind'] == 'plane', f'{name}: it refers to XY, YZ, ZX or an earlier plane')
        of = made['name']
    new = dict(kind='plane', name=name, of=of)
    if 'offset' in op:
        return dict(new, offset=S._number(op['offset'], f'{name}, offset'))
    S.demand(op.get('axis') in ('X', 'Y', 'Z'), f'{name}: the axis is X, Y or Z')
    new.update(axis=op['axis'], angle=S._number(op['angle'], f'{name}, angle', -360, 360))
    S.demand(abs(dot(plane(of, _by_name(called))[1], _axis(op['axis']))) < 1e-9, f'{name}: its axis has to run along {of}')
    return new


def _by_name(called):
    return {op['name']: op for op in called.values() if op}


def stands(op, name, called):
    """(the operation as if on XY, what its sketch stands on). The second is empty for the planes and frames the writer had."""
    where = op.get('plane', 'XY')
    if op.get('kind') not in SKETCHED or 'on' not in op and (where in S.FRAMES or where == 'frame'):
        S.demand('down' not in op, f'{name}: here a hole goes along the normal of its sketch')
        return op, {}
    plain = {k: v for k, v in op.items() if k not in ('plane', 'frame', 'on', 'down')}
    down = op.get('down', 'on' in op)
    S.demand('down' not in op or op['kind'] == 'hole' and type(down) is bool, f'{name}: only a hole is told to go down')
    if 'on' in op:
        S.demand(where in ('XY', 'face') and 'frame' not in op, f'{name}: a sketch stands on one thing')
        S.demand(down, f'{name}: a hole on a face goes into the material')
        ref = S._wall(op['on'], called, name)
        try:
            alone(ref, _by_name(called))
        except S.Refused as exc:
            raise S.Refused(f'{name}: {exc}') from exc
        stand = dict(plane='face', on=ref)
    else:
        made = called.get(where) if isinstance(where, str) else None
        S.demand(made and made['kind'] == 'plane', f'{name}: a sketch lies on XY, YZ, ZX, in a frame or on an earlier plane')
        S.demand('frame' not in op, f'{name}: a sketch stands on one thing')
        stand = dict(plane=made['name'])
    return plain, dict(stand, **({'down': True} if op['kind'] == 'hole' and down else {}))


def split(ops):
    """(operations as the older writers take them, with their sketches on XY; the same with the frame they have)."""
    named, flat, placed = {op['name']: op for op in ops}, [], []
    for op in ops:
        if op['kind'] == 'plane':
            continue
        led = op['kind'] in SKETCHED and op.get('plane', 'XY') not in (*S.FRAMES, 'frame')
        rest = {k: v for k, v in op.items() if k not in ('on', 'down')}
        flat.append(dict(rest, plane='XY') if led else op)
        placed.append(dict(rest, plane='frame', frame=frame(op, named)) if led else op)
    return flat, placed


def differences(mine, theirs):
    """Planes that two plans do not share. The part does not say when a plane was made, so their order does not count."""
    a, b = ({op['name']: op for op in ops if op['kind'] == 'plane'} for ops in (mine, theirs))
    same = lambda p, q: p.keys() == q.keys() and all(abs(p[k]-q[k]) < S.CLOSE if isinstance(p[k], float) else p[k] == q[k] for k in p)
    return [f'{n}: plane' for n in sorted(a.keys() | b.keys()) if n not in a or n not in b or not same(a[n], b[n])]


def level(a, b):
    """Both sketches stand on the same thing, and a hole goes the same way from it."""
    return a.get('down', False) == b.get('down', False) and ('on' in a) == ('on' in b) and ('on' not in a or S._faces([a['on']]) == S._faces([b['on']]))


# ---------------------------------------------------------------- rows

def learn():
    """The R21 rows of a set, a plane, its definitions and an axis: what most public designs hold in each field."""
    table = json.loads((ROOT/'state/h188.json').read_text())['table']['R21']
    most = lambda d: max((k for k in d if k != 'rare'), key=lambda k: d[k][0]) if isinstance(d, dict) else d
    out, types, left = {}, {}, {}
    for key in KINDS:
        row, kind = table[key], key.split('|')[0]
        fields = []
        for name, f in row['fields'].items():
            if name == 'MMAlias' or most(f.get('present', 'yes')) != 'yes':
                continue
            value = f.get('value')
            value = most(value) if isinstance(value, str) or value and set(value) != {'rare'} else None
            state = most(f['state'])
            if state.startswith('value') and value is None and name not in ('Type', 'Orientation', 'AxisReferenceNumber'):
                left.setdefault(kind, []).append(name)
                continue
            fields.append([name, int(f['type'], 16), int(most(f['marker']), 16), f.get('tag', ''), state, None if value is None else int(value)])
        out[kind] = dict(flag=int(row['flag'], 16), position=most(row['position']) == 'yes', support=row['support'], fields=fields)
        types[kind] = most(row['record'])
    return dict(schema='catre.h224/1', hypothesis='H-224', status='candidate', catia_tested=False, source=['H-188', 'H-198'], release='R21', rows=out, types=types,
                left_out_without_a_known_value=left)


_data = None
def data():
    global _data
    if _data is None:
        _data = json.loads(RECORD.read_text())
        for kind, record in _data['types'].items():
            N.data()['types'].setdefault(kind, record)
    return _data


def _row(rows, kind, owner):
    r = data()['rows'][kind]
    return rows.add(kind, owner, ROLES.get(kind), r['flag'], N.CONTAINER if r['position'] else None)


def _fill(rows, s, **values):
    for name, type_, marker, tag, state, value in data()['rows'][rows.kind(s)]['fields']:
        value = values.get(name, value)
        rows.put(s, name, type_, marker, tag, 'link E8' if isinstance(value, (tuple, list)) else state if value is not None or not state.startswith('link') else 'empty E8', value)


def _renewed(rows, serials):
    """New identifiers, in this order, and every reference that held the old one. What CATIA changes gets one."""
    for s in serials:
        old, new = rows.ident(s), rows.number()
        rows.rows[s]['ident'] = new
        for o in rows.rows.values():
            led = {n: t for n, t in o['link']['links']}
            for f in o['fields']:
                if f['name'] in led and f['seen'] == old:
                    f['seen'] = new
            for t in led.values():
                for e in t.get('entries', ()) if isinstance(t, dict) else ():
                    if e['seen'] == old:
                        e['seen'] = new


def _list(rows, s, serials):
    f = next(f for f in rows.rows[s]['fields'] if f['name'] == '_FtrList')
    rows.put(s, '_FtrList', N.LIST, f['marker'] & ~N.SYNCED, f['tag'], 'link E8', [('to', k) for k in serials])


def _plane_rows(rows, home, op, made):
    """One plane. The size comes before the definition, that before the plane, as in every public part."""
    s = _row(rows, 'GSMPlane', home)
    offset = 'offset' in op
    d = _row(rows, 'GSMPlaneOffset' if offset else 'GSMPlaneAngle', s)
    size = rows.size('LENGTH' if offset else 'ANGLE', d, 'Offset' if offset else 'Angle', abs(op['offset']) if offset else op['angle'])
    if offset and not rows.rows[size]['parameter']['value']:
        rows.rows[size]['parameter']['value'] = 0
    of = ('to', made[op['of']] if op['of'] in made else N._plane(rows, op['of']))
    _renewed(rows, [d, s])
    if offset:
        _fill(rows, d, RefPlane=of, Component=[('to', size)], Distance=('to', size), Orientation=int(op['offset'] < 0))
    else:
        _fill(rows, d, RefPlane=of, Component=[('to', size)], Angle=('to', size), Direction=('to', made['axis', op['axis']]), Orientation=0)
    drive = N.driven(rows, s, size)
    _fill(rows, s, Type=7 if offset else 9, TypeObject=('to', d), _FtrList=[('to', drive)])
    if op['name'] != f'Plane.{rows.rows[s]["extra"]}':
        rows.put(s, 'MMAlias', 18, 0xc0, '', 'value E8', op['name'])
    return s


def _axis_rows(rows, home, letter):
    s = _row(rows, 'GSMAxisExplicit', home)
    d = _row(rows, 'GSMInternal', s)
    _renewed(rows, [s])
    _fill(rows, d)
    _fill(rows, s, AxisReferenceNumber='XYZ'.index(letter)+1, TypeObject=('to', d))
    return s


def add(rows, ops):
    """The planes of a plan, and its sketches led onto them and onto faces. `rows` holds each sketch on the xy plane."""
    planes = [op for op in ops if op['kind'] == 'plane']
    named, made, listed = {op['name']: op for op in ops}, {}, []
    data()
    if planes:
        home = _row(rows, 'GSMTool', 2)
        for op in planes:
            if 'axis' in op and ('axis', op['axis']) not in made:
                made['axis', op['axis']] = _axis_rows(rows, home, op['axis'])
                listed.append(made['axis', op['axis']])
            made[op['name']] = _plane_rows(rows, home, op, made)
            listed.append(made[op['name']])
        _renewed(rows, [home])
        _fill(rows, home, _FtrList=[('to', s) for s in listed])
        _list(rows, 2, rows.link(2, '_FtrList')+[home])
    for op in ops:
        if op['kind'] in SKETCHED and op.get('plane', 'XY') not in (*S.FRAMES, 'frame'):
            _stand(rows, op, named, made)
        if op['kind'] in ('pad', 'pocket', 'hole'):
            from tools import limits224
            limits224.write(rows, op, {**{w: N._plane(rows, w) for w in S.FRAMES}, **made})
        if op['kind'] == 'mirror' and op['plane'] not in S.FRAMES:
            s = rows.find(op['name'])
            f = rows.field(s, 'SymPlane')
            rows.put(s, 'SymPlane', f['type'], f['marker'], '', 'link E8', ('to', made[op['plane']]))


def _stand(rows, op, named, made):
    """The sketch of an operation slides on its plane or face: the link, the sense and the nine numbers."""
    feature = rows.find(op['name'])
    sketch = rows.link(feature, 'Sketch') if op['kind'] == 'hole' else rows.uses(feature)[0]
    support = rows.link(sketch, 'AbsoluteAxis')
    S.demand(rows.field(support, 'SupportMode')['value'] == 4, 'the sketch does not slide on a plane')
    sense = 1
    if 'on' in op:
        to = N._named(rows, 'sketch', sketch, [op['on']], None)[0]
        listed = [s for s in rows.link(sketch, '_FtrList') if s != to]
        _list(rows, sketch, listed[:2]+[to]+listed[2:])
        sense = 1 if named[op['on']['feature']]['kind'] in ('pad', 'solid') else 0xffffffff
    else:
        to = made[op['plane']]
    o, h, v = frame(op, named)
    _numbers(rows, support, [*h, *v, *o])
    rows.field(support, 'GenerSense')['value'] = sense
    rows.put(support, 'GenerElts', N.LINK, 0xc4, '', 'link E8', ('to', to))
    # CATIA names the plane first, so what stands on it has later identifiers.
    axes = [s for s in rows.link(support, '_FtrList') if rows.kind(s).startswith('2DAxis')]
    _renewed(rows, [support, rows.link(sketch, 'SolveManager'), *axes, sketch])
    if op['kind'] == 'hole':
        n = back(cross(h, v)) if op.get('down') else cross(h, v)
        section = rows.link(rows.link(feature, 'Profile'), 'AbsoluteAxis')
        _numbers(rows, section, [*n, *h, *along(along(o, h, op['x']), v, op['y'])])
        rows.field(feature, 'Rev')['value'] = 1 if op.get('down') else 0xffffffff


def _numbers(rows, support, values):
    rows.field(support, 'DataBloc')['value'] = [int(x) if x in (-1, 0, 1) else float(x) for x in values]


# ---------------------------------------------------------------- reading

def _planes(doc, taken):
    """{serial: operation} of the planes that stand on a plane of the origin or on another one of these."""
    out, links = {}, lambda s: doc.links[s]['links']
    base = {s: p for s, o in doc.objects.items() if o['kind'] == 'GSMPlane' for p, role in S.ROLES.items() if o['role'] == role}
    value = lambda s, name: next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == name), None)
    todo = [s for s, o in doc.objects.items() if o['kind'] == 'GSMPlane' and s not in base]
    while todo:
        later = []
        for s in todo:
            d = (doc.serials(links(s).get('TypeObject')) or [None])[0]
            kind = doc.objects[d]['kind'] if d in doc.objects else None
            if kind not in ('GSMPlaneOffset', 'GSMPlaneAngle') or value(s, 'NewActivity') == 0:
                continue
            of, way = links(d).get('RefPlane'), -1 if value(d, 'Orientation') == 1 else 1
            if of not in base and of not in out:
                later.append(s)
                continue
            new = dict(kind='plane', of=base.get(of) or out[of]['name'])
            if kind == 'GSMPlaneOffset':
                size = S._length(doc, links(d).get('Distance'))
                new['offset'] = None if size is None else way*float(size)
            else:
                size, axis = S._length(doc, links(d).get('Angle')), links(d).get('Direction')
                number = value(axis, 'AxisReferenceNumber') if doc.objects.get(axis, {}).get('kind') == 'GSMAxisExplicit' else None
                new.update(axis=' XYZ'[number] if number in (1, 2, 3) else None, angle=None if size is None else way*float(size))
            name = doc.alias(s) or f'Plane.{doc.objects[s].get("extra") or 1}'
            n, k = name, 2
            while n in taken or n in (*S.FRAMES, 'frame', 'face'):
                n, k = f'{name}_{k}', k+1
            try:
                out[s] = checked(dict(new, name=n), n, {op['name']: op for op in out.values()})
                taken.add(n)
            except S.Refused:
                continue
        if len(later) == len(todo):
            break
        todo = later
    return out


def _support(doc, s, field):
    """What the sketch of a feature slides on. Nothing where its outline is no sketch, or a surface makes the solid.
    A MultiPad names its sketch itself, the others through a row of their own."""
    links = lambda q: doc.links[q]['links'] if q in doc.links else {}
    found = doc.serials(links(s).get(field))
    found = [q for t in found for q in ([t] if doc.objects[t]['kind'] in ('PRTSketch', 'Sketch') else doc.serials(links(t).get('ProfileList')))]
    return links(links(found[0]).get('AbsoluteAxis')).get('GenerElts') if found else None


def standing(raw, doc, ops, homes, owner, turned=()):
    """A plan that was read, with the planes of the part, and each sketch on the plane or face it follows.

    Only where the nine numbers are those of the plane. A sketch that was moved or turned keeps its frame: it
    cannot be said otherwise. A hole needs its point and direction alone, so it is put into the frame of the plane.
    homes: id of an operation -> its feature. owner: id of an operation -> the name of that feature.
    """
    from tools import body224
    planes = _planes(doc, {op['name'] for op in ops})
    named, out, placed, rows = {op['name']: op for op in planes.values()}, [], set(), None

    def need(name):
        if name in named and named[name]['kind'] == 'plane' and name not in placed:
            need(named[name]['of'])
            placed.add(name)
            out.append(named[name])
    for op in ops:
        new = op
        if op['kind'] == 'mirror' and op.get('at') in planes:
            new = {k: v for k, v in op.items() if k not in ('at', 'frame')}
            new['plane'] = planes[op['at']]['name']
        elif 'at' in op and op['kind'] == 'mirror':
            new = {k: v for k, v in op.items() if k != 'at'}
        if op['kind'] in SKETCHED and id(op) in homes:
            to = _support(doc, homes[id(op)], dict(hole='Sketch', rib='ExtendedProfile', slot='ExtendedProfile').get(op['kind'], 'Profile'))
            kind = doc.objects.get(to, {}).get('kind') if isinstance(to, int) else None
            if to in planes:
                new = _led(op, [dict(plane=planes[to]['name'])], named)
            elif kind == 'FeatureFSUR':
                try:
                    rows = rows or N.Rows(raw, doc.spec)
                    rows.places = doc.places
                    ref = N._face(rows, to, doc.called)
                    tries = []
                    for other in out:
                        # A face that is off is not there, and one that was moved with the solid lies elsewhere now.
                        if not body224.sure(other) and not op.get('off') or any(map(body224.shifts, out[out.index(other)+1:])):
                            continue
                        if other['kind'] == 'solid' and ref['face'] == 'stored' and owner.get(id(other), other['name']) == ref['feature']:
                            tries.append(dict(plane='face', on=dict(feature=other['name'], face='stored', tag=ref['tag'])))
                        if other['kind'] in ('pad', 'pocket') and not ('thin' in other and ref['face'] == 'side') and owner.get(id(other), other['name']) == ref['feature']:
                            try:
                                to = {'start': 'end', 'end': 'start'}.get(ref['face'], ref['face']) if other['name'] in turned else ref['face']
                                tries.append(dict(plane='face', on=S._wall(dict(ref, feature=other['name'], face=to), {other['name']: other}, op['name'])))
                            except S.Refused:
                                pass
                    new = _led(op, tries, named)
                except (ValueError, KeyError, StopIteration, TypeError, IndexError):
                    new = op
        need(new.get('plane'))
        out.append(new)
        owner[id(new)] = owner.get(id(op), op['name'])
        named[new['name']] = new
    for name in [op['name'] for op in planes.values()]:
        need(name)
    return out


def _led(op, tries, named):
    """The operation on the first of these supports that gives the place it has, or as it was."""
    f = frame(op, {})
    for stand in tries:
        try:
            if 'on' in stand:
                alone(stand['on'], named)
            g = frame(stand, named)
        except S.Refused:
            continue
        rest = {k: v for k, v in op.items() if k not in ('plane', 'frame')}
        if op['kind'] == 'hole':
            p, n = along(along(f[0], f[1], op['x']), f[2], op['y']), normal(f)
            d, way = along(p, g[0], -1), dot(n, normal(g))
            if abs(dot(d, normal(g))) < S.CLOSE and abs(abs(way)-1) < 1e-9 and ('on' not in stand or way < 0):
                x, y = (0.0+round(dot(d, g[k]), 9) for k in (1, 2))
                return dict(rest, x=x, y=y, **stand, **({'down': True} if way < 0 else {}))
        elif max(far(a, b) for a, b in zip(f, g)) < S.CLOSE:
            return dict(rest, **stand)
    return op


if __name__ == '__main__':
    if sys.argv[1:] == ['learn']:
        RECORD.write_text(json.dumps(learn(), separators=(',', ':'))+'\n')
        print(RECORD.relative_to(ROOT), RECORD.stat().st_size, 'bytes')
    else:
        print(__doc__)
