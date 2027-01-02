"""H-256. An imported solid among features: one row `Solid` with its stored solid, and behind it features that wait for an Update.

    python3 -m tools.solid256 write OUT --demo hole|pad|fillet|body     a made part
    python3 -m tools.solid256 check PART                                what the readers here find in such a part
    python3 -m tools.solid256 natives                                   what public parts hold, needs the index of tools.corpus187

In a plan of catre.studio:

    {"kind": "solid", "name": "Solid.1", "solid": {"points": ..., "edges": ..., "faces": ..., "volume": ..., "area": ..., "centre": ...}}

`solid` is what docs/cad/js/neutral.js gives and tools.body232.given takes. It stands first in its body, the PartBody or a further
one. A face of it is {"feature": "Solid.1", "face": "stored", "tag": 3}: the third of `faces`, counted from 1. Such is its name in
CATIA too, because the history numbers them in this order.

The features are written by the specification route as ever, behind a small block. Then the block gives way to the row `Solid`, and
the streams get the solid where the block was. So everything that a feature can do there it can do behind a solid as well.

How the row looks, who leads to it, and what the other streams hold is in formats/h256.md. Nothing here was opened in CATIA.
"""
import argparse
from collections import defaultdict
import json
from math import cos, dist, sin
from pathlib import Path
import struct

from catre.studio import demand

LINK, LIST, NUMBER, WORD = 0x17, 0x1a, 8, 0x12
# The three switches of a solid without a feature, none of them set, and the number in front of each. So in 54 of 54 such rows of R21 that hold them
# and a name, and in every solid of a MechanicalTool behind which a feature stands.
SWITCHES = (('Activity', 972, LINK), ('NewActivity', 1019, NUMBER), ('FromExternalSpecification', 970, LIST))
MARK = ['FromArtToShape', 2, 1]
HALF = 5.0                                          # mm, half a side of the block that stands in


# ---------------------------------------------------------------- the plan

def made(op):
    """Is this the form that is written, and not the stored faces that a part was read with?"""
    return type(op.get('solid')) is dict and 'points' in op['solid']


def checked(op, name, before):
    """A solid of a plan in its plain form."""
    demand(made(op), f'{name}: this solid comes with the faces of the file it was read from. To be written it needs the plain data of neutral.js')
    more = set(op)-{'kind', 'name', 'solid'}
    demand(not more, f'{name}: {", ".join(sorted(map(str, more)))} cannot be written for a solid')
    demand(not before, f'{name}: an imported solid stands first in its body, in 189 of 189 public designs of R21. Give it a body of its own and add that')
    data = op['solid']
    lack = [k for k in ('edges', 'faces', 'volume', 'area', 'centre') if k not in data]
    demand(not lack, f'{name}: its data lack {", ".join(lack)}')
    demand(type(data['faces']) is list and data['faces'], f'{name}: it has no face')
    body_of(op, name)
    return dict(kind='solid', name=name, solid=data)


def body_of(op, name=None):
    """The solid of an operation as tools.body232 takes it."""
    from tools import body232
    name = name or op['name']
    try:
        body = body232.given(op['solid'])
        demand(all(e in body.edges and {body.edges[e].start, body.edges[e].end} <= set(body.points) for _, rings in body.faces for ring in rings for e, _ in ring), f'{name}: a face names an edge or a corner that is not there')
    except (KeyError, TypeError, AttributeError, IndexError, ZeroDivisionError, OverflowError) as exc:
        demand(False, f'{name}: its data do not read: {type(exc).__name__} {exc}')
    return body


def face_of(ref, op, what):
    """A face of a solid by its number, as it is asked for."""
    n = ref.get('tag')
    demand(ref.get('face') == 'stored' and type(n) is int and 1 <= n <= len(op['solid']['faces']),
           f'{what}: a face of {op["name"]} is `stored` and has a number from 1 to {len(op["solid"]["faces"])}')
    demand(not ref.get('more') and 'copy' not in ref, f'{what}: a face of an imported solid that goes by further names is read, not written')
    return dict(feature=op['name'], face='stored', tag=n)


def loops(op, tag):
    return op['solid']['faces'][tag-1][1]


def common(op, a, b):
    """The edges two faces share."""
    first, second = ({e for ring in loops(op, t) for e, _ in ring} for t in (a, b))
    return first & second


def _edge(op, e):
    held = op['solid']['edges']
    return held[str(e)] if str(e) in held else held[e]


def _outward(s, p):
    """The normal of a surface out of the material at a point on it."""
    demand(s['kind'] != 'patch', 'a piece of an edge beside a free surface is read, not written')
    if s['kind'] == 'plane':
        return _unit(s['axis'])
    axis, w = _unit(s['axis']), [x-y for x, y in zip(p, s['at'])]
    high = sum(x*y for x, y in zip(w, axis))
    flat = [x-high*z for x, z in zip(w, axis)]
    if s['kind'] == 'sphere':
        n = _unit(w)
    elif s['kind'] == 'torus':
        n = _unit([x-s['radius']*y for x, y in zip(w, _unit(flat))])
    else:
        n = [cos(s['angle'])*x-sin(s['angle'])*z for x, z in zip(_unit(flat), axis)]      # the angle of a cylinder is 0
    return n if s['outside'] else [-x for x in n]


def _runs(op, e, a, b):
    """Does the edge go from its start to its end as CATIA counts, with face a on the left?"""
    from tools import body232
    from tools.brep206 import cross, dot
    start, end, way = _edge(op, e)
    data = op['solid']['points']
    p, q = (data[str(v)] if str(v) in data else data[v] for v in (start, end))
    demand(not way or 'poles' not in way, 'a piece of an edge that is no line and no arc is read, not written')
    edge = body232.Edge(0, 1, way and body232.Arc(tuple(way['centre']), tuple(_unit(way['axis'])), way['radius']))
    near, middle, far = (body232.along(body232.Body({0: tuple(p), 1: tuple(q)}, {}, []), edge, t) for t in (.499, .5, .501))
    n, m = (_outward(op['solid']['faces'][t-1][0], middle) for t in (b, a))
    size = dot(cross(n, m), [y-x for x, y in zip(near, far)])
    demand(abs(size) > 1e-6*dist(near, far), 'which way an edge runs where its faces meet smoothly is not known')
    return size > 0


def _told(op, a, b, piece=None):
    """The edges that two faces share and that end at the faces of `piece`: those at the begin and those at the end. The edge runs along the normal
    of the second face times that of the first, as CATIA has it with the first on the left (H-190). Faces of other features are not asked."""
    def around(corner):
        return {n for n in range(1, len(op['solid']['faces'])+1) if any(corner in _edge(op, e)[:2] for ring in loops(op, n) for e, _ in ring)}-{a, b}
    out, both = [], common(op, a, b)
    for e in sorted(both):
        ends = _edge(op, e)[:2] if piece is None or _runs(op, e, a, b) else _edge(op, e)[1::-1]
        if all(t['tag'] in around(v) for v, refs in zip(ends, piece or ()) for t in refs if t.get('face') == 'stored' and t['feature'] == op['name']):
            out.append(e)
    return out


def meant(op, a, b, piece, what):
    """Refuses two faces, with those the piece ends at, that do not tell one edge."""
    demand(common(op, a, b), f'{what}: faces {a} and {b} of {op["name"]} do not meet')
    n = len(_told(op, a, b, piece))
    demand(n, f'{what}: faces {a} and {b} of {op["name"]} have no such piece')
    demand(n == 1, f'{what}: faces {a} and {b} of {op["name"]} share {n} edges. `pieces` has to say by the faces at its ends which one is meant')


def left(op, a, b, piece=None):
    """Does the first of both faces stand on the left of their edge? It is the face that runs along the edge against the way the edge is
    stored: 147 of 149 edges in 10 public designs of 3 producers, and the other two share two edges."""
    edge, = _told(op, a, b, piece)
    return not next(way for ring in loops(op, a) for e, way in ring if e == edge)


def spots(op, tag):
    """Points that hold the face within their box: its corners, the circles of its arcs, the poles of its splines."""
    data, out = op['solid'], []
    surface = data['faces'][tag-1][0]
    for e in {e for ring in loops(op, tag) for e, _ in ring}:
        a, b, way = _edge(op, e)
        out += [data['points'][str(v)] if str(v) in data['points'] else data['points'][v] for v in (a, b)]
        if way and 'poles' in way:
            out += way['poles']
        elif way:
            out += [[c+s*way['radius']*(1-z*z)**.5 for c, z in zip(way['centre'], _unit(way['axis']))] for s in (-1, 1)]
    if surface['kind'] == 'patch':
        out += [p for row in surface['poles'] for p in row]
    elif surface['kind'] in ('sphere', 'torus'):
        r = surface['radius']+surface.get('minor', 0)
        out += [[c+s*r for c in surface['at']] for s in (-1, 1)]
    return out


def _unit(v):
    size = sum(x*x for x in v)**.5
    return [x/size for x in v]


def room(op, tag):
    """The box around a face: lowest and highest x, y and z."""
    return [(min(c), max(c)) for c in zip(*spots(op, tag))]


def flat(op):
    """The flat faces of a solid: (number, a point, the normal out of the material, points around it). Also of one that was read."""
    if made(op):
        for n, (s, _) in enumerate(op['solid']['faces'], 1):
            if s['kind'] == 'plane':
                yield n, list(s['at']), _unit(s['axis']), spots(op, n)
        return
    for f in (f for shell in op['solid']['shells'] for f in shell):
        if f['kind'] == 'plane':
            put = lambda p: [o+p[0]*x+p[1]*y for o, x, y in zip(f['origin'], f['x'], f['y'])]
            way = f['sign']*f['member']
            out = []
            for c in (c for ring in f['loops'] for c in ring):
                if c['kind'] == 'circle':
                    out += [put([c['a'][0]+i*c['radius'], c['a'][1]+j*c['radius']]) for i in (-1, 1) for j in (-1, 1)]
                elif c['kind'] == 'spline':
                    out += map(put, c['poles'])
                else:
                    out += [put([a+t*b for a, b in zip(c['a'], c['b'])]) for t in (c['from'], c['to'])]
            yield f['tag'], list(f['origin']), [way*z for z in f['z']], out


def same(a, b):
    """Are both the same solid? One can be plain data and the other the faces of the file."""
    size = lambda op: (op['solid'].get('centre') or op['solid'].get('centroid'), op['solid']['volume'], op['solid']['area'])
    (p, v, s), (q, w, t) = size(a), size(b)
    # The area of a wall along a spline is added up coarsely by the modeller, see studio.one_solid.
    free = any(s_['kind'] == 'patch' for op in (a, b) if made(op) for s_, _ in op['solid']['faces']) or \
        any(way and 'poles' in way for op in (a, b) if made(op) for *_, way in op['solid']['edges'].values())
    count = lambda op: len(op['solid']['faces']) if made(op) else sum(map(len, op['solid']['shells']))
    return count(a) == count(b) and abs(v-w) < max(1., abs(v))*1e-6 and abs(s-t) < max(1., s)*(2e-5 if free else 1e-6) and max(abs(x-y) for x, y in zip(p, q)) < 1e-3


def counted(plan):
    """A plan as it was read, with every face of a solid called by its number, as in a plan that is written."""
    ops = plan['operations']
    number = {op['name']: {f['tag']: n for n, f in enumerate((f for shell in op['solid']['shells'] for f in shell), 1)}
              for op in ops if op['kind'] == 'solid' and 'shells' in op.get('solid', {})}

    def led(x):
        if isinstance(x, dict):
            if x.get('face') == 'stored' and x.get('feature') in number:
                x = dict(x, tag=number[x['feature']].get(x['tag']))
            return {k: v if k == 'solid' else led(v) for k, v in x.items()}
        return [led(v) for v in x] if isinstance(x, (list, tuple)) else x
    return dict(plan, operations=[led(op) for op in ops], **({'places': led(plan['places'])} if 'places' in plan else {})) if number else plan


# ---------------------------------------------------------------- the rows

def stand(op):
    """The block that holds the place of a solid while the features are written."""
    return {'kind': 'pad', 'name': op['name'], 'plane': 'XY', 'from': 0.0, 'to': 1.0, 'profile': dict(points=[[-HALF, -HALF], [HALF, -HALF], [HALF, HALF], [-HALF, HALF]], edges=[['line']]*4)}


def row(rows, op):
    """The pad that stands in becomes a `Solid` without a feature, and its sketch goes. Returns its serial, which stays."""
    from tools import native212
    s = rows.find(op['name'])
    sketch, = rows.uses(s)
    old, features = rows.rows[s], rows.features()
    for q in rows.group(s):
        rows.past.append(rows.rows.pop(q))      # what a field of its kind looks like is still asked of them
    todo = [sketch]
    while todo:
        q = todo.pop()
        todo += [k for k, o in rows.rows.items() if o['link'].get('owner') == q]
        rows.past.append(rows.rows.pop(q))
    tag = rows.type('Solid')
    new = dict(lead=0, first=0, flag=0, kind='Solid', role='Solid', serial=s, stamp=old['stamp'], ident=old['ident'], changed=old['changed'], made=old['changed'], mark=3, tag=tag,
               fields=[dict(name=n, seen=seen, marker=0xd4, type=t, tag='', mode=4) for n, seen, t in SWITCHES]+[dict(name='MMAlias', seen=1, marker=0xc0, type=WORD, tag='')],
               closing=old['closing'], link=dict(head=20, tag=tag, owner=rows.body, links=[]), display=[list(MARK)])
    new['role'] = op['name']                        # its name stands in the row itself, and `MMAlias` has none
    rows.rows = {k: v for k, v in sorted({**rows.rows, s: new}.items())}
    body = rows.rows[rows.body]
    for l in body['link']['links']:
        if l[0] == '_FtrList':
            l[1]['entries'] = [e for e in l[1]['entries'] if e['to'] != sketch]
    rows.order(features)
    return s


def numbered(raw, made, solids):
    """The part before its streams were made to agree, with the number of its result where a face of a solid is named. None where nothing
    names one. In public parts it stands there in 264 of 265 such rows, and only the history that is written says it."""
    from tools import built226, native212
    number = {s: v[-1]['key'] for s, v in built226.results(built226.streams(made)['CATMFBRP'][0])[0].items() if s in solids}
    rows, hit = native212.Rows(raw), False
    for s, o in rows.rows.items():
        f = rows.field(s, 'CurrentResolveScopeInfo')
        if not f:
            continue
        to, n = next((t for n, t in o['link']['links'] if n == 'Support'), None), 0
        while isinstance(to, list) and n < 50:
            to, n = next((t for name, t in rows.rows[to[0]]['link']['links'] if name == to[1]), None), n+1
        want = number.get(to, 0 if to in rows.rows else f.get('value')) if isinstance(to, int) else f.get('value')
        if f.get('value') != want:
            f['value'], hit = want, True
    return rows.raw() if hit else None


def seen(rows):
    """The properties of the part have seen the solid that it has now."""
    solid = rows.link(rows.link(2, 'MainTool'), 'ResultOUT')
    for s in [s for s in rows.rows if rows.kind(s) == 'MechanicalPartProperties' and isinstance(solid, int)]:
        rows.field(s, 'ResultIN')['seen'] = rows.ident(solid)


def calm(raw):
    """A part of imported solids alone: nothing in it waits for an Update. Every mark of the block it was begun with goes."""
    from catre.synchro import STALE, flag_at
    from tools import pending149
    from tools.unbuilt193 import INPUT, MANY, ONE, OUTPUT, SYNCED
    part, out = pending149.Part(raw), bytearray(raw)
    for i, fields in part.state.fields.items():
        for f in fields:
            # Volume, area and mass of the part have not been asked for, and stay so.
            if f.type in (ONE, MANY) and not f.empty and (f.marker & INPUT or f.marker & OUTPUT and part.rows[i].kind == 'MechanicalTool'):
                out[part.spec_at+f.offset] |= SYNCED
        if part.rows[i].kind != 'DefaultValuesBag':     # it carries the mark in parts that are up to date too
            out[part.spec_at+flag_at(part.rows[i])] &= ~STALE & 0xff
    demand(part.product_flag_at is not None, 'the product node is not read')
    out[part.product_at+part.product_flag_at] &= ~STALE & 0xff
    return bytes(out)


# ---------------------------------------------------------------- what the other streams get

def pieces(body):
    """A body in the pieces that share no edge. Each has its faces one behind the other, so that their numbers run on."""
    from tools import body232
    from tools.brep206 import need
    home, out = {}, []
    for n, (_, rings) in enumerate(body.faces):
        mine = {e for ring in rings for e, _ in ring}
        met = {home[e] for e in mine if e in home}
        k = min(met, default=len(out))
        if k == len(out):
            out.append([])
        for other in met-{k}:
            out[k] += out[other]
            out[other] = []
            home.update({e: k for e, q in home.items() if q == other})
        out[k].append(n)
        home.update(dict.fromkeys(mine, k))
    out = [sorted(p) for p in out if p]
    need([n for p in out for n in p] == list(range(len(body.faces))), 'the faces of its pieces stand in between each other')
    if len(out) == 1:
        return [body]
    made = []
    for p in out:
        faces = [body.faces[n] for n in p]
        edges = {e: body.edges[e] for _, rings in faces for ring in rings for e, _ in ring}
        made.append(body232.Body({v: body.points[v] for e in edges.values() for v in (e.start, e.end)}, edges, faces))
    return made


def joined(solid, body):
    """The records of a body go into the geometry. Returns its tags. Several pieces are so many volumes of one group, as in 20 public designs of R21."""
    from tools import body232, brep206, unbuilt229
    made = [body232.write(b) for b in pieces(body)]

    def put(written):
        top = max(next(reversed(solid.frames), 0), solid.limit)
        for tag, frame in unbuilt229.Solid(body232.stream(written), True).frames.items():
            if tag > 1:                             # the first is a plane that nothing names
                solid.frames[top+tag-1] = frame
        return written.after(top)
    if len(made) == 1:
        return put(made[0])
    tags, boxes = [put(w) for w in made], []
    for t in tags:
        boxes.append(struct.unpack_from('<6f', solid.frames[t.group][2][-26:-2]))
        del solid.frames[t.group]
    group = next(reversed(solid.frames))+1
    data = body232.count(len(tags))+b''.join(body232.number(group-t.solid) for t in tags)+struct.pack('<IB', 1, 1)
    data += struct.pack('<6f', *(f(b[k] for b in boxes) for k in range(6) for f in [min if k % 2 == 0 else max]))+body232.TERMINAL
    solid.frames[group] = brep206.BODY, 0x13, data, True
    whole = lambda name: {k: v for t in tags for k, v in getattr(t, name).items()}
    return tags[0].__class__(b'', 0, group, tags[0].solid, tags[0].shell, tuple(f for t in tags for f in t.faces), whole('edges'), whole('points'),
                             tuple(q for t in tags for q in t.loops), tuple(s for t in tags for s in t.sides))


def store(solid, history, rows, bodies, key, stamp):
    """Each body goes into the geometry and the history: (next number, last time, [(serial, tag, body, tags)]). tools.unbuilt229 calls this.

    bodies: {serial of its row: body232.Body}. One result for each, made from nothing, shown, with its faces called 1, 2, 3 and on. They come
    in the order of the rows, before anything of a sketch, as in all public parts."""
    from tools import brep206, unbuilt229
    out = []
    for serial, body in sorted(bodies.items()):
        try:
            tags = joined(solid, body)
        except brep206.Open as exc:
            raise unbuilt229.Refused(str(exc)) from exc
        second = rows.objects[serial]['second']
        stamp = (second, 10000*(len(out)+4)) if second > stamp[0] else (stamp[0], stamp[1]+1000)
        key = history.add(key, serial, tags.group, [(n, t) for n, t in enumerate(tags.faces, 1)], stamp, shown=True)
        out.append((serial, tags.group, body, tags))
    main = next((s for s in rows.listed(rows.link(rows.part, 'MainTool')) if s in bodies), None)
    history.head = history.of(main)['key'] if main else 0
    return key, stamp, out


def drawn(blob, rows, planes, kernel, stored):
    """The display: the planes that are shown, and the mesh of each solid on its row."""
    from catre.archive import Entry, pack
    from catre.check_document import read_regions
    from tools import brep206, display232, import247, unbuilt229
    reps, meshes, points = b'', {}, []
    for serial, _, body, tags in stored:
        try:
            mesh = import247.meshed(body)
        except brep206.Open as exc:
            raise unbuilt229.Refused(f'its display: {exc}') from exc
        size, bare = display232.volume(mesh)
        demand(not bare and size > 0 and not import247.turned(mesh, body), 'the solid is too fine for the numbers of the display at this place')
        block, shapes = display232.rows(mesh, tags, len(reps))
        reps += display232.encode_reps(shapes)
        plain = display232.decode_block(display232.encode_block(block))
        new = display232.encode_block(dict(plain, faces=[import247.strips(f) for f in plain['faces']]))
        meshes[serial] = b'\0\x95\xff'+struct.pack('<I', len(new)+4-4*(new[-5] == 255 and display232._wide(new)))+new, block['ball']
        points += block['points']
    r = read_regions(blob)
    demand(list(r) == list(range(2, len(r)+2)), 'order of the display')
    box = [f(p[k] for p in points) for f in (min, max) for k in range(3)]
    edits = {}
    for i in r:
        above = r[r[i].parent].name if i > 2 else None
        if r[i].name == 'MainDataStream' and above == 'Header':
            demand(len(r[i].payload) == 63, 'header of the display')
            edits[i] = r[i].payload[:27]+struct.pack('<6f', *box)+r[i].payload[51:]
        elif r[i].name == 'MainDataStream' and above == 'SceneGraph':
            edits[i] = unbuilt229.empty_scene(rows, planes, kernel, meshes)
        elif r[i].name == 'SurfacicReps':
            edits[i] = reps
    demand(len(edits) == 3, 'streams of the display')
    entries = [Entry(e.name, e.parent, edits.get(i, e.payload) if e.kind == 2 else None, e.marker) for i, e in r.items()]
    return pack(entries, r[2].name, 0, nested=True, region_stamps={i: e.times for i, e in r.items()})


# ---------------------------------------------------------------- what a file says

def rows_of(doc):
    """The rows of solids that no feature made, by serial. `doc`: what tools.empty192 reads."""
    by = {o['serial']: o for o in doc['rows']}
    return {s: o for s, o in by.items() if o['kind'] == 'Solid' and by.get(o['link'].get('owner'), {}).get('kind') in ('MechanicalTool', 'HybridBody')}


def check(raw):
    """{reader: [findings]} for a part with imported solids among features. Empty lists: nothing found. Under `leads` stand rules that
    native parts leave as well, and what this project leaves in every part it writes."""
    from catre.check_document import read_regions
    from tools import body232, brep206, built226, combine196, display232, empty192, judge232, recipes194, ring232, seen187, table188, unbuilt193, unbuilt229
    from tools.import247 import ERRORS
    out, leads = {}, []
    held = {k: v[0] for k, v in built226.streams(raw).items() if v}
    doc, part = empty192.read(held['CATPrtCont']), built226.Part(built226.streams(raw))
    found, book = rows_of(doc), brep206.walk(held['CGMGeom'])
    waits = {s: part.history.get(s, []) for s in found}

    def ask(name, work):
        try:
            out[name] = [str(x) for x in work()]
        except ERRORS as why:
            out[name] = [f'not read: {type(why).__name__} {why}']

    def structure():
        by = {o['serial']: o for o in doc['rows']}
        listed = lambda s: [e['to'] for e in empty192.links_of(by[s])['_FtrList']['entries'] if e]
        for s, o in found.items():
            body = o['link']['owner']
            if [q for q in listed(body) if by[q]['kind'] not in ('PRTSketch', 'GSMTool')][0] != s:
                yield f'{o["role"]} is not the first in its body'
            after = [q for q in listed(body) if by[q]['kind'] != 'PRTSketch'][1:2]
            for q in after:
                f = next((f for f in by[q]['fields'] if f['name'] == 'ResultIN'), None)
                if f is None or empty192.single(by[q], 'ResultIN') != s or f['seen'] != o['ident']:
                    yield f'what stands behind {o["role"]} does not take it in'
            if by[body]['kind'] == 'MechanicalTool' and not after and empty192.single(by[body], 'ResultOUT') != s:
                yield f'the result of the body is not {o["role"]}'
            r = waits[s]
            if len(r) != 1:
                yield f'{o["role"]} has {len(r)} results'
                continue
            r = r[0]
            if r['inputs'] or any(part.made_from[n][1] for n in r['nodes']):
                yield f'{o["role"]} was made from something'
            if r['second'] != o['changed']:
                yield f'{o["role"]} and its result are of two seconds'
            if [part.cells[n][0] for n in r['nodes']] != _faces(book.records, r['body']):
                yield f'the history lists the faces of {o["role"]} in another order than the shell'
            names = _names(held['CATMFBRP'], r['key'])
            if names != [str(i+1) for i in range(len(names))]:
                yield f'the faces of {o["role"]} are not called 1, 2, 3 and on'
        keys = [waits[s][0]['key'] for s in sorted(found) if waits[s]]
        if keys != sorted(keys):
            yield 'the results do not stand in the order of the rows'

    def solids():
        for s, o in found.items():
            for tag in brep206.refs(book.records[waits[s][0]['body']])[0]:
                h = brep206.shape(book, brep206.solid(book, tag))
                yield from (f'{o["role"]}: {x}' for x in brep206.check(h, book))
                if h.integrate()['volume'] <= 0:
                    yield f'{o["role"]}: no volume'

    def meshes():
        streams = display232.unpacked(held['CATCGRCont'])
        views, shut = display232.read(streams)
        yield from (f'not read: {why}' for _, why in shut)
        shown = {v.path[-1]: v for v in views}
        if set(shown) != {s for s in found if waits[s] and waits[s][0]['shown']}:
            yield 'the meshes hang on other rows than those of the solids'
        for s, v in shown.items():
            tags = brep206.refs(book.records[waits[s][0]['body']])[0] if s in found else ()
            if len(tags) > 1:                       # that reader takes one volume
                want = sum(brep206.shape(book, brep206.solid(book, t)).integrate()['volume'] for t in tags)
                if abs(display232.volume(v.mesh)[0]-want) > .02*want:
                    yield f'{found[s]["role"]}: the mesh holds another volume than its pieces'
            elif tags:
                tag, = tags
                yield from (f'{found[s]["role"]}: {x}' for x in display232.check(v, brep206.shape(book, brep206.solid(book, tag)), waits[s][0]['body']))

    def built():
        for stream, why in part.unread.items():
            yield f'{stream} is not read: {why}'
        for s in found:
            missing, unknown = part.judge(s, s)
            yield from (f'{stream}: {why}' for stream, why in (*missing.items(), *unknown.items()) if why)

    def program():
        from catre import studio
        plan, notes = studio.read(raw)
        yield from notes
        names = [op['name'] for op in plan['operations'] if op['kind'] == 'solid']
        if sorted(names) != sorted(o['role'] for o in found.values()):
            yield 'the program reads other solids'
    ask('regions', lambda: [] if read_regions(raw) else ['no streams'])
    ask('structure', lambda: list(structure()))
    ask('brep206', lambda: list(solids()))
    ask('display232', lambda: list(meshes()))
    ask('built226', lambda: list(built()))
    ask('unbuilt229', lambda: [f'{k}: {n}' for k, n in unbuilt229.check(raw)[0].items()])
    ask('frame', lambda: body232.frame(held['CGMGeom'], book))
    ask('judge232', lambda: (lambda own: leads.extend(own.leads) or own.bad)(judge232.judge(held['CGMGeom'])))
    ask('file', lambda: judge232.frame(raw))
    ask('links', lambda: ring232.links(raw))
    ask('modes', lambda: ring232.paired(held['CATBRepModeContainer'], doc))
    ask('catalogue', lambda: (lambda got: leads.extend(got[1]) or got[0])(ring232.catalogued(held['CATDocumentProperty'], held['CATProdCont'])))
    # Our recipes come from features behind features. Behind an imported solid `ResultIN` holds that solid in all public parts.
    ask('recipes194', lambda: [x for *_, bad in recipes194.check(raw) for x in bad if x[2:] != ('ResultIN', 'holds <Solid>')])

    def table():
        found = table188.judge(held['CATPrtCont'], table188.recorded()['table'])[0]
        leads.extend(f'table188: {x}' for x in found if x[0] in ('weak', 'unknown'))        # so in every part of public tools
        return [x for x in found if x[0] not in ('weak', 'unknown')]
    ask('table188', table)
    ask('seen187', lambda: [f"{o['kind']} {o['serial']} {name}" for o, name, number, idents, _ in seen187.inputs(seen187.read(held['CATPrtCont']))
                            if seen187.verdict(number, idents) in ('later', 'earlier')])
    ask('combine196', lambda: combine196.check_part(raw))
    ask('studio', lambda: list(program()))
    try:
        leads += [f'unbuilt193: {k}' for k in unbuilt193.compare(raw)['never_seen']]
    except ERRORS as why:
        out['unbuilt193'] = [f'not read: {type(why).__name__} {why}']
    return dict(out, leads=leads)


def _faces(book, group):
    from tools import import247
    return import247.faces_of(book, group)


def _names(blob, key):
    from tools import import247
    return [n for n, _ in import247.cells(blob, key)]


# ---------------------------------------------------------------- what public parts hold

def _one(job):
    """[(rule, what one public part says to it)] where a solid without a feature stands before features, or several such solids."""
    from tools import brep206, built226, corpus187, empty192, names190, place198, solid224, unbuilt229
    from tools.import247 import ERRORS
    key, file = job
    out = []
    try:
        spec = corpus187.spec(key)
        doc = empty192.read(spec, True) if b'Solid' in spec else dict(rows=[])
    except ERRORS:
        return key, out
    by, found = {o['serial']: o for o in doc['rows']}, rows_of(doc)
    link = lambda s, name: next((t for n, t in by[s]['link']['links'] if n == name), None)
    listed = lambda s: [e['to'] for e in (link(s, '_FtrList') or dict(entries=[]))['entries'] if e and e['to'] in by]
    plain = lambda q: by[q]['kind'] in ('PRTSketch', 'Sketch', 'GSMTool', 'String', 'AxisSystem') or by[q]['kind'].startswith('GSM')
    behind = {s: [q for q in listed(o['link']['owner']) if q != s and not plain(q)] for s, o in found.items()}
    if not found or not any(behind.values()) and len(found) < 2:
        return key, out
    for s, o in found.items():
        body, field = o['link']['owner'], lambda q, n: next((f for f in by[q]['fields'] if f['name'] == n), {})
        box, names = by[body]['kind'], {f['name'] for f in o['fields']}
        out.append((f'{box}: the solid is the first solid in its list', 'yes' if [q for q in listed(body) if not plain(q)][0] == s else 'no'))
        out.append((f'{box}: its row', 'flag 0, no place, name and the three switches' if names == {'Activity', 'NewActivity', 'FromExternalSpecification', 'MMAlias'} and not o['flag'] else
                    'flag 0, the name alone' if names == {'MMAlias'} and not o['flag'] else 'that of a feature, with its algorithm' if '_AlgorithmConfiguration' in names else 'another'))
        if behind[s] and field(behind[s][0], 'ResultIN'):
            out.append((f'{box}: ResultIN of the first feature', 'the solid itself' if link(behind[s][0], 'ResultIN') == s and field(behind[s][0], 'ResultIN')['seen'] == o['ident'] else 'another'))
        if box == 'MechanicalTool':
            want = [behind[s][-1], 'ResultOUT'] if behind[s] else s
            out.append((f'{box}: ResultOUT of the body, '+('features behind' if behind[s] else 'the solid alone'), 'the last result' if link(body, 'ResultOUT') == want else 'another'))
    raw = (corpus187.WORK/file).read_bytes()
    try:
        held = unbuilt229.containers(raw)
        rows, history = unbuilt229.Rows(held['CATPrtCont']), unbuilt229.History(held['CATMFBRP'])
        boxes = '/'.join(sorted({by[o['link']['owner']]['kind'] for o in found.values()}))
        results = {s: history.of(s) for s in found}
        out.append(('every solid has a result', 'yes' if all(results.values()) else 'no'))
        for s, r in results.items():
            if r:
                out.append(('is it shown, '+('a feature stands behind it' if behind[s] else 'its body was taken' if rows.host(found[s]['link']['owner']) else 'alone in its body'), 'yes' if r['shown'] else 'no'))
        keys = [results[s]['key'] for s in sorted(results) if results[s]]
        out.append(('the results stand in the order of the rows', 'yes' if keys == sorted(keys) else 'no'))
        main = next((s for s in listed(link(2, 'MainTool')) if s in found), None)
        if boxes == 'MechanicalTool' and not any(behind.values()):
            out.append(('MechanicalTool: head of the history', '0' if not history.head else 'the solid of the PartBody' if main and results[main] and history.head == results[main]['key'] else 'another'))
        out.append((f'{boxes}: modes as tools.unbuilt229 writes them', 'yes' if unbuilt229.encode(*unbuilt229.modes(rows)) == held['CATBRepModeContainer'] else 'no'))
    except ERRORS:
        pass
    try:
        part, stored, place, orders = names190.Part.read(raw), solid224.Stored(raw), None, {}
        for s in part.rows:
            if part.kind(s) not in names190.FACE+names190.EDGE:
                continue
            at = part.link(s, 'Support')
            to = part.solid(at) if at is not None else None
            if to in found:
                out.append(('a face or edge picked on it names the number of its result', 'yes' if part.value(s, 'CurrentResolveScopeInfo') == part.result_of.get(to) else 'no'))
            label = names190.listed(part.link(s, 'Label'))
            label = label[0] if label else None
            sides = names190.listed(part.link(label, '_Supports')) or [part.link(label, n) for n in ('_LeftSupport', '_RightSupport')] if part.kind(label) == 'BrpIRedge' else []
            if len(sides) != 2 or None in sides:
                continue
            trees = [part.stored(names190.listed(part.link(q, '_Support'))[0]) for q in sides]
            if not all(t[0] == 'E' and t[1] in found and len(t) == 3 and (t[2] or '').isdigit() for t in trees) or trees[0][1] != trees[1][1] or tuple(trees) in orders:
                continue
            orders[tuple(trees)] = True
            place = place or place198.Part.read(raw)
            book, home = stored.read()[0].book, trees[0][1]
            uses = []
            for t in trees:
                tag = stored.face(place, t, home)
                face = next(f for v in stored.of(home)['tags'] for shell in brep206.solid(book, v).shells.values() for f in shell if f.tag == tag)
                uses.append({u.edge: u.forward for q in face.loops for u in q.uses})
            for e in uses[0].keys() & uses[1].keys():
                out.append(('the left face of an edge runs it', 'against its stored way' if not uses[0][e] and uses[1][e] else 'along it'+(', and both faces share more edges' if len(uses[0].keys() & uses[1].keys()) > 1 else '')))
        for s in found:
            form, past = stored.read()
            tags, whole, _ = form.volumes(past[s][-1]['body'])
            out.append(('volumes in the group of a solid', 'one' if len(tags) == 1 else 'several'))
    except ERRORS:
        pass
    return key, out


def natives():
    """{releases: {rule: {what it says: [rows, designs, producers]}}}, one save of each design, the one with most rows."""
    from multiprocessing import Pool
    from tools import corpus187
    held = corpus187.parts(most=300_000, releases=['R19', 'R20', 'R21'])
    table = {name: defaultdict(lambda: defaultdict(lambda: [0, set(), set()])) for name in ('R21', 'R19 and R20')}
    with Pool(2) as pool:
        got = {k: v for k, v in pool.imap_unordered(_one, [(k, held[k]['file']) for k in sorted(held)], chunksize=16) if v}
    best = {}
    for k in sorted(got, key=lambda k: held[k]['bytes']):
        best[held[k]['design_number']] = k
    for design, k in best.items():
        where = table['R21' if held[k]['release'] == 'R21' else 'R19 and R20']
        for rule, said in [('designs', 'all'), *got[k]]:
            row = where[rule][said]
            row[0] += 1
            row[1].add(design)
            row[2].add(held[k]['producer'])
    return {name: {rule: {said: [n, len(a), len(b)] for said, (n, a, b) in sorted(rows.items(), key=lambda x: -x[1][0])} for rule, rows in sorted(found.items())} for name, found in table.items()}


# ---------------------------------------------------------------- parts to try it with

def plain(body):
    """A body of tools.body232 as the plain data of neutral.js. For made bodies with lines and arcs."""
    from tools import body232
    at, of = ({k: i for i, k in enumerate(held, 1)} for held in (body.points, body.edges))
    _, h = body232.read(body232.write(body))
    size = h.integrate()
    return json.loads(json.dumps(dict(
        points={at[k]: v for k, v in body.points.items()}, edges={of[k]: [at[e.start], at[e.end], e.arc and e.arc._asdict()] for k, e in body.edges.items()},
        faces=[[{k: _unit(v) if k == 'axis' else v for k, v in s._asdict().items() if k != 'net'}, [[[of[e], way] for e, way in ring] for ring in rings]] for s, rings in body.faces],
        volume=size['volume'], area=size['area'], centre=size['centroid'])))


def demo(name):
    """A plan with a block of 40 x 30 x 20 mm as the imported solid."""
    from catre import studio
    from tools import import247
    block = dict(kind='solid', name='Import', solid=plain(import247.box(40, 30, 20)))
    face = {tuple(round(x) for x in s['axis']): dict(feature='Import', face='stored', tag=n) for n, (s, _) in enumerate(block['solid']['faces'], 1)}
    outline = lambda a, b, c, d: dict(points=[[a, b], [c, b], [c, d], [a, d]])
    hole = dict(kind='hole', name='Hole.1', x=12, y=11, diameter=6, depth=None, plane='XY')
    pad = {'kind': 'pad', 'name': 'Pad.1', 'on': face[0, 0, 1], 'from': 0, 'to': 5, 'profile': outline(5, 5, 15, 15)}
    ops = dict(hole=[block, hole], pad=[block, pad], fillet=[block, dict(kind='fillet', name='EdgeFillet.1', radius=2, edges=[[face[0, 0, 1], face[0, -1, 0]]])],
               body=[block, dict(kind='body', name='Body.2'), dict(block, name='Import.2', solid=plain(import247.prism([import247.circle(50, 15, 12)], 0, 30))), dict(kind='add', name='Add.1', body='Body.2')])
    return dict(schema=studio.SCHEMA, name=f'Solid_{name}', operations=ops[name])


def main(argv=None):
    from catre import studio
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    w = sub.add_parser('write', help='a made part')
    w.add_argument('out', type=Path)
    w.add_argument('--demo', choices=('hole', 'pad', 'fillet', 'body'), default='hole')
    sub.add_parser('check', help='what each reader finds').add_argument('part', type=Path)
    sub.add_parser('natives', help='what public parts hold')
    args = parser.parse_args(argv)
    if args.command == 'write':
        raw, report = studio.write(demo(args.demo))
        with args.out.open('xb') as f:
            f.write(raw)
        print(json.dumps({k: report[k] for k in ('route', 'features', 'bytes', 'catia_tested')}))
    elif args.command == 'check':
        found = check(args.part.read_bytes())
        print(json.dumps(dict(found, catia_tested=False), indent=1))
        return int(any(v for k, v in found.items() if k != 'leads'))
    else:
        print(json.dumps(natives(), indent=1))


if __name__ == '__main__':
    raise SystemExit(main())
