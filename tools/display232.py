"""H-232. Write the display of a stored body, the scene of CATCGRCont with its SurfacicReps, and read it back.

    python3 -m tools.display232 PART      each mesh: read, written again byte for byte, and compared with its body
    python3 -m tools.display232 survey    the same for one save of each public design, needs the index of tools.corpus187

    made = body232.write(body).after(last)          the tags
    shown = mesh(body)                              triangles of each face, points of each edge. Or any mesh made elsewhere
    streams = write([(shown, made, (part, body, feature))])
    data = container(streams, identity, ticks)      the payload of CATCGRCont

A mesh is data without tags: triangles for each face of the body, each corner with its normal on a round face, the
points of each edge with the two faces it parts, the corners. Tags and sides are those of the stored body. All else
is worked out here: which points share a place, their order, the normals as stored, boxes, smooth and sharp edges.
In mm.

Layout after section 3.6 of cadmpeg docs/formats/catia.md (CC BY 4.0), catre/display.py and counts on public parts.
Nothing here was opened in CATIA. CATIA ignored a wrong mesh in the one case it was given (docs/NATIVE-RUN-2.md).
"""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict, namedtuple
from functools import reduce
import json
from math import atan2, ceil, copysign, cos, dist, fsum, pi, sin, sqrt
from pathlib import Path
from struct import error as StructError, pack, unpack, unpack_from

from tools import body232, brep206
from tools.brep206 import Open, add, cross, dot, need

SAG = .1                                                     # mm between a chord and its arc, and what the header states
COLOUR = (210, 210, 255)
PLANE, CYLINDER, CONE, SPHERE, TORUS, OTHER = 0x32, 0x33, 0x34, 0x35, 0x38, 0
VALUES = {PLANE: 0, CYLINDER: 6, CONE: 6, SPHERE: 4, TORUS: 7}
LINE, CIRCLE = 0x36, 0x37
NONE = 0xffffffff                                            # the second face of an edge where a skin ends
MARK = bytes.fromhex('102404ff')                             # before every group of rows but the first
ALLOC = (b'\x04\xfd\xff', b'\x04\xff\xff')
LEADS, CHILDREN = (0, 1, 2, 3, 4, 7), (0x62, 0x95, 0x73, 0x64, 0x78)
REPS = bytes.fromhex('db0f493fa5d4685300')

Patch = namedtuple('Patch', 'code values triangles')
# faces: two places in Mesh.faces, or one where a skin ends. arc: None for a line, (centre, radius), or False for the rest
Line = namedtuple('Line', 'points faces arc smooth')
Mesh = namedtuple('Mesh', 'faces lines corners sag')         # [Patch], {edge: Line}, {corner: point}
Tags = namedtuple('Tags', 'group faces edges points sides')  # what body232.Written holds too. sides: +1, or -1 for a turned chart
View = namedtuple('View', 'path tags mesh block reps')       # the last two as they are stored, for a byte comparison
f32 = lambda p: tuple(v+0. for v in unpack('<3f', pack('<3f', *p)))


# Numbers and points --------------------------------------------------------------------------

def word(n):
    return n.to_bytes(4, 'little')


def count(n):
    return bytes([n]) if n < 255 else b'\xff'+word(n)


def take(b, p):
    need(p < len(b), 'end of the display')
    return (unpack_from('<I', b, p+1)[0], p+5) if b[p] == 255 else (b[p], p+1)


def normal(v):
    """Largest component as a code, the two others as 15 bits. An axis has a code of its own and no numbers."""
    most = max(map(abs, v))
    k = next(i for i in range(3) if abs(v[i]) > most-1e-4)   # the first one where two are as large
    rest = tuple(round(v[i]*32767) for i in range(3) if i != k)
    return (2*k+(v[k] < 0), rest) if any(rest) else (6+2*k+(v[k] < 0), ())


def direction(code, rest):
    k, down = divmod(code % 6, 2)
    a = [q/32767 for q in rest] or [0., 0.]
    a.insert(k, (-1 if down else 1)*sqrt(max(0., 1-a[0]*a[0]-a[1]*a[1])))
    return tuple(a)


def box(points):
    lo, hi = (tuple(f(p[k] for p in points) for k in range(3)) for f in (min, max))
    return tuple((a+b)/2 for a, b in zip(lo, hi)), tuple((b-a)/2 for a, b in zip(lo, hi))


# One body: stored rows <-> bytes ---------------------------------------------------------------

def encode_block(q):
    """The mesh of one body. `q` holds the rows that decode_block returns."""
    n, m = len(q['points']), len(q['codes'])
    out = bytearray(q['head']+b'\0'+pack('<5f', *q['ball'])+word(q['tag'])+b'\xff\xff\2\0\1'+count(n)+count(m)+bytes(3)+bytes([q['mode']]))
    if q['mode'] == 0:                                       # a point leaves out the coordinates it shares with the one before
        table, held, last = bytearray((n+3)//4), [], (0., 0., 0.)
        for i, p in enumerate(q['points']):
            k = next((j for j in range(3) if p[j] != last[j]), 3)
            table[i//4] |= (0, 3, 2, 1)[k] << 2*(i % 4)
            held += p[k:]
            last = p
        out += table+count(len(held))+pack(f'<{len(held)}f', *held)
    else:
        for p in q['points']:
            out += pack('<3f', *p)
    if m:
        out += count(2*len(q['normals']))+b''.join(pack('<2h', *v) for v in q['normals'])
        codes = bytearray((m+1)//2)
        for i, z in enumerate(q['codes']):
            codes[i//2] |= z << 4*(i % 2)
        out += codes
    wide = 1 if n <= 255 else 2 if n <= 65535 else 3
    ranks = lambda row: b''.join(i.to_bytes(wide, 'big') for i in row)
    out += pack('<f', q['sag'])+q['form']+count(len(q['faces']))
    for f in q['faces']:
        out += bytes((1, f['kind']))+b''.join(count(f['how'][bit]) for bit in (1, 2, 4) if f['kind'] & bit)
        out += b'\xff'+word(len(f['ranks']))
        if f['kind'] & 8:
            out += pack('<3f', *f['normal'])
        out += b''.join(count(k) for _, k in f['runs'])+ranks(f['ranks'])
    out += b''.join(q['looks'])
    for g, rows in q['groups']:
        if g != q['groups'][0][0]:
            out += MARK+b'\xff'+bytes(3)
        out += bytes((1, g))+count(len(rows))
        for r in rows:
            if g == 6:
                out += b'\5\x08\1'+pack('<3f', *r)
            elif r and not isinstance(r[0], int):
                out += b'\3'+count(len(r))+b'\1'+b''.join(pack('<3f', *p) for p in r)
            else:
                out += b'\2'+count(len(r))+ranks(r)
    return bytes(out)+MARK+b'\xff'+bytes(3)+count(q['reps'])


def decode_block(b):
    at = next((p for p in range(10) if b[p:p+3] in ALLOC), None)
    need(at is not None and b[at+7:at+8] == b'\0', 'head of a mesh')
    q = dict(head=b[:at+7], ball=unpack_from('<5f', b, at+8), tag=unpack_from('<I', b, at+28)[0])
    p = at+32
    need(b[p:p+5] == b'\xff\xff\2\0\1', 'form of a mesh')
    n, p = take(b, p+5)
    m, p = take(b, p)
    need(b[p:p+3] == bytes(3) and b[p+3] in (0, 1) and m <= n <= len(b), 'points of a mesh')
    q['mode'], p, points = b[p+3], p+4, []
    if q['mode'] == 0:
        table, p = b[p:p+(n+3)//4], p+(n+3)//4
        words, p = take(b, p)
        end, last = p+4*words, (0., 0., 0.)
        need(end < len(b), 'points of a mesh')
        for i in range(n):
            k = (3, 0, 1, 2)[table[i//4] >> 2*(i % 4) & 3]
            last = last[:3-k]+unpack_from(f'<{k}f', b, p)
            p += 4*k
            points.append(last)
        need(p == end, 'points of a mesh')
    else:
        points = [unpack_from('<3f', b, p+12*i) for i in range(n)]
        p += 12*n
    q['points'], q['normals'], q['codes'] = points, [], []
    if m:
        k, p = take(b, p)
        need(k % 2 == 0 and p+2*k < len(b), 'normals')
        q['normals'] = [unpack_from('<2h', b, p+4*i) for i in range(k//2)]
        p += 2*k
        q['codes'] = [b[p+i//2] >> 4*(i % 2) & 15 for i in range(m)]
        need(max(q['codes']) < 12 and sum(z < 6 for z in q['codes']) == k//2 or k//2 <= m, 'normals')
        p += (m+1)//2
    wide = 1 if n <= 255 else 2 if n <= 65535 else 3

    def ranks(p, k):
        need(p+wide*k <= len(b), 'ranks')
        row = [int.from_bytes(b[i:i+wide], 'big') for i in range(p, p+wide*k, wide)]
        need(not row or max(row) < n, 'rank')
        return row, p+wide*k
    q['sag'], q['form'], p = unpack_from('<f', b, p)[0], b[p+4:p+8], p+8
    need(q['form'][:1] == b'\0' and q['form'][2:] == b'\2\n', 'form of the faces')
    many, p = take(b, p)
    q['faces'] = []
    for _ in range(many):
        kind = b[p+1]
        need(b[p] == 1 and kind & 0xf0 == 0x40 and kind & 7, 'kind of a face')
        how, p = {}, p+2
        for bit in (1, 2, 4):
            if kind & bit:
                how[bit], p = take(b, p)
        total, p = take(b, p)
        flat = None
        if kind & 8:
            flat, p = unpack_from('<3f', b, p), p+12
        runs = []
        for bit in (2, 4):
            for _ in range(how.get(bit, 0)):
                k, p = take(b, p)
                runs.append((bit, k))
        need(sum(k for _, k in runs)+3*how.get(1, 0) == total, 'ranks of a face')
        row, p = ranks(p, total)
        q['faces'].append(dict(kind=kind, how=how, normal=flat, runs=runs, ranks=row))
    q['looks'] = [b[p+8*i:p+8*i+8] for i in range(many)]
    need(all(a[1:4] == b'\4\4\xff' and len(a) == 8 for a in q['looks']), 'look of a face')
    p += 8*many
    q['groups'] = []
    while b[p:p+2] in (b'\1\0', b'\1\1', b'\1\2', b'\1\6') or b[p:p+4] == MARK:
        if b[p] != 1:
            p += 8
            continue
        g, rows = b[p+1], []
        k, p = take(b, p+2)
        for _ in range(k):
            if g == 6:
                need(b[p:p+3] == b'\5\x08\1', 'corner')
                rows.append(unpack_from('<3f', b, p+3))
                p += 15
                continue
            own, (size, p) = b[p], take(b, p+1)
            if own == 3:
                need(b[p] == 1, 'edge')
                rows.append([unpack_from('<3f', b, p+1+12*i) for i in range(size)])
                p += 1+12*size
            else:
                need(own == 2, 'edge')
                row, p = ranks(p, size)
                rows.append(row)
        q['groups'].append((g, rows))
    q['reps'], p = take(b, p)
    need(p == len(b), 'end of a mesh')
    return q


def encode_reps(x):
    """One block of SurfacicReps: face, edge and corner tags with their shape in short."""
    out = bytearray(x['head'])
    for tag, code, values, bounds, side in x['faces']:
        out += word(tag)+(bytes((2+4*len(values), 0, 0x33, code))+pack(f'>{len(values)}f', *values) if code in VALUES else bytes((code, code)))
        out += pack('<10f', *bounds)+bytes([side & 255])
    for tag, code, values, pair in x['edges']:
        out += (b'\x60' if pair else b'\x52')+word(tag)
        out += bytes((2+4*len(values), 0, 0x33, code))+pack(f'>{len(values)}f', *values) if code in (LINE, CIRCLE) else bytes((code, code))
        out += b''.join(map(count, pair))
    for tag in x['corners']:
        out += b'\x54'+word(tag)+bytes(2)
    return b'\xff'+word(len(out)+5)+bytes(out)


def _shared(b, p, faces):
    """Edges and corners from p to the end of a block of tags."""
    edges, corners = [], []
    arc = lambda p: b[p:p+4] in (b'\2\0\x33\x36', b'\x12\0\x33\x37')
    while p < len(b) and b[p] in (0x60, 0x52):
        tag, code, values, at = unpack_from('<I', b, p+1)[0], b[p+5], (), p+7
        if arc(p+5):
            code, at = b[p+8], p+9
            if code == CIRCLE:
                values, at = unpack_from('>4f', b, at), at+16
        else:
            need(b[p+5:p+7] in (b'\0\0', b'\xff\xff'), 'edge of the tags')
        pair = []
        for _ in range(2*(b[p] == 0x60)):
            k, at = take(b, at)
            pair.append(k)
        need(all(k < faces or k == NONE for k in pair), 'edge of the tags')
        edges.append((tag, code, values, tuple(pair)))
        p = at
    while b[p:p+1] == b'\x54':
        need(b[p+5:p+7] == b'\0\0', 'corner of the tags')
        corners.append(unpack_from('<I', b, p+1)[0])
        p += 7
    need(p == len(b), 'end of the tags')
    return edges, corners


def decode_reps(b):
    need(len(b) > 14 and b[0] == 255 and unpack_from('<I', b, 1)[0] == len(b), 'block of tags')
    p, faces = 14, []
    while p+47 <= len(b):
        if faces and b[p] in (0x60, 0x52):      # the first edge, or a face whose tag begins so. What runs on to the end is right
            try:
                return dict(head=b[5:14], faces=faces, **dict(zip(('edges', 'corners'), _shared(b, p, len(faces)))))
            except (Open, StructError, IndexError):
                pass
        tag, code, values, at = unpack_from('<I', b, p)[0], b[p+7], (), p+6
        if b[p+5:p+7] == b'\0\x33' and code in VALUES and b[p+4] == 2+4*VALUES[code]:
            values, at = unpack_from(f'>{VALUES[code]}f', b, p+8), p+8+4*VALUES[code]
        elif b[p+4:p+6] in (b'\0\0', b'\xff\xff'):
            code = b[p+4]
        else:
            break
        if at+41 > len(b) or b[at+40] not in (1, 255):
            break
        faces.append((tag, code, values, unpack_from('<10f', b, at), 1 if b[at+40] == 1 else -1))
        p = at+41
    edges, corners = _shared(b, p, len(faces))
    return dict(head=b[5:14], faces=faces, edges=edges, corners=corners)


# Plain mesh <-> stored rows --------------------------------------------------------------------

def rows(mesh, tags, place=0, colour=COLOUR):
    """(row data of the block, row data of the tags). `place` is where the tags begin in SurfacicReps."""
    need(len(tags.faces) == len(mesh.faces) and len(set(tags.faces)) == len(tags.faces), 'not one tag for each face')
    need(len(tags.sides) == len(tags.faces) and set(tags.sides) <= {1, -1}, 'not one side for each face')
    need(set(tags.edges) == set(mesh.lines) and len(set(tags.edges.values())) == len(tags.edges), 'not one tag for each edge')
    need(set(tags.points) == set(mesh.corners) and len(set(tags.points.values())) == len(tags.points), 'not one tag for each corner')
    need(mesh.faces and mesh.lines, 'an empty mesh')
    order = sorted(range(len(mesh.faces)), key=lambda i: tags.faces[i])
    rank_of = {i: k for k, i in enumerate(order)}
    faces = [mesh.faces[i] for i in order]
    found = []
    for f in faces:
        need(f.code in VALUES and len(f.values) == VALUES[f.code] or f.code not in VALUES and not f.values, 'numbers of a surface')
        need(f.triangles, 'a face without triangles')
        need(f.code == PLANE or all(c[1] for t in f.triangles for c in t), 'a round face without normals')
        found.append([tuple((f32(p), None if f.code == PLANE else normal(v)) for p, v in t) for t in f.triangles])
    # First the points of round faces, once for each normal, then those that only planes use.
    bent = sorted({c for t in found for q in t for c in q if c[1]})
    first = {}
    for i, (p, _) in enumerate(bent):
        first.setdefault(p, i)
    flat = sorted({c[0] for t in found for q in t for c in q}-set(first))
    rank = {c: i for i, c in enumerate(bent)}
    first.update({p: len(bent)+i for i, p in enumerate(flat)})
    points, out, own = [p for p, _ in bent]+flat, [], []
    for f, t in zip(faces, found):
        t = [q for q in t if len({p for p, _ in q}) == 3]
        ranks = [rank[c] if c[1] else first[c[0]] for q in t for c in q]
        own.append({points[i]: i for i in ranks})
        up = None
        if f.code == PLANE:
            a, b, c = max(f.triangles, key=lambda t: _size(*(p for p, _ in t)))
            up = _unit(cross(add(b[0], a[0], -1), add(c[0], a[0], -1)))
        out.append(dict(kind=0x49 if up else 0x41, how={1: len(t)}, normal=up, runs=[], ranks=ranks))
    groups, edges = [], []
    for g, smooth in ((1, False), (2, True)):
        some = sorted((e for e, l in mesh.lines.items() if l.smooth == smooth), key=lambda e: tags.edges[e])
        held = []
        for e in some:
            l = mesh.lines[e]
            need(len(l.faces) in (1, 2) and len(l.points) > 1, 'an edge has two faces and two points')
            pair = tuple(sorted((rank_of[i] for i in l.faces), reverse=True))
            line = [f32(p) for p in l.points]
            # Ranks where the triangles have these points. Else the edge keeps its own, as in some native parts.
            have = next((own[i] for i in pair if all(p in own[i] for p in line)), None)
            held.append([have[p] for p in line] if have else line)
            pair = pair if len(pair) == 2 else (*pair, NONE)
            code, values = (LINE, ()) if l.arc is None else (CIRCLE, (*l.arc[0], l.arc[1])) if l.arc else (OTHER, ())
            edges.append((tags.edges[e], code, values, pair))
        if held:
            groups.append((g, held))
    corners = sorted(mesh.corners, key=lambda v: tags.points[v])
    groups.append((6, [f32(mesh.corners[v]) for v in corners]))
    block = dict(head=bytes.fromhex('00300404fdff00000001'), ball=sphere(points, mesh.sag), tag=tags.group, mode=0, points=points,
                 codes=[z for _, (z, _) in bent], normals=[v for _, (_, v) in bent if v], sag=mesh.sag,
                 form=bytes((0, 4 if len(groups) > 2 or groups[0][0] == 2 else 3, 2, 10)), faces=out,
                 looks=[b'\x30\4\4\xff\xff'+bytes(colour[::-1])]*len(out), groups=groups, reps=place)
    shapes = []
    for i, f, t in zip(order, faces, own):
        middle, half = box(list(t))
        shapes.append((tags.faces[i], f.code, f.values, (*middle, *half, *middle, max(dist(middle, p) for p in t)), tags.sides[i]))
    return block, dict(head=REPS, faces=shapes, edges=edges, corners=[tags.points[v] for v in corners])


def sphere(points, sag):
    """Radius, zero and centre of a mesh: around its box, half a sag wider."""
    middle, half = box(points)
    return (sqrt(sum((h+sag/2)**2 for h in half)), 0., *middle)


def around(a, b):
    """The least sphere around two. A node over one mesh has the sphere of the mesh, 147 of 147 public parts of R21 whose
    planes are hidden. Over several it goes on from one to the next, 16 of 21."""
    far = dist(a[2:], b[2:])
    for one, other in ((a, b), (b, a)):
        if far+other[0] <= one[0]:
            return one
    r = (a[0]+b[0]+far)/2
    return (r, 0., *(p+(r-a[0])/far*(q-p) for p, q in zip(a[2:], b[2:])))


def _size(a, b, c):
    n = cross(add(b, a, -1), add(c, a, -1))
    return dot(n, n)


def _unit(v):
    size = sqrt(dot(v, v))
    need(size > 0, 'a face without area')
    return tuple(q/size for q in v)


def triangles(f):
    """Ranks of each triangle of a stored face. Single triangles, then strips, then fans."""
    row, out, p = f['ranks'], [], 3*f['how'].get(1, 0)
    out += [tuple(row[i:i+3]) for i in range(0, p, 3)]
    for bit, k in f['runs']:
        s = row[p:p+k]
        p += k
        for j in range(2, k):
            out.append((s[0], s[j-1], s[j]) if bit == 4 else (s[j-1], s[j-2], s[j]) if j % 2 else (s[j-2], s[j-1], s[j]))
    return [t for t in out if len(set(t)) == 3]


def plain(q, x):
    """Tags and mesh of one stored body. The names of edges and corners are their tags."""
    need(len(q['faces']) == len(x['faces']), 'the mesh and its tags have other faces')
    normals, used = [], iter(q['normals'])
    spare = sum(z < 6 for z in q['codes']) != len(q['normals'])
    need(not spare, 'normals that several points share')
    for z in q['codes']:
        normals.append(direction(z, next(used) if z < 6 else ()))
    faces = []
    for f, (_, code, values, _, _) in zip(q['faces'], x['faces']):
        bent = 0 if code == PLANE else len(normals)
        faces.append(Patch(code, values, [tuple((q['points'][i], normals[i] if i < bent else None) for i in t) for t in triangles(f)]))
    held, lines = {g: r for g, r in q['groups']}, {}
    drawn = [(r, g == 2) for g in (0, 1, 2) for r in held.get(g, [])]
    need(len(drawn) == len(x['edges']) and len(held.get(6, [])) == len(x['corners']), 'the mesh and its tags have other edges or corners')
    for (r, smooth), (tag, code, values, pair) in zip(drawn, x['edges']):
        need(tag not in lines, 'one edge twice')
        line = [p if not isinstance(p, int) else q['points'][p] for p in r]
        bow = None if code == LINE else (values[:3], values[3]) if code == CIRCLE else False
        lines[tag] = Line(line, tuple(k for k in pair if k != NONE), bow, smooth)
    corners = dict(zip(x['corners'], held.get(6, [])))
    return Tags(q['tag'], tuple(f[0] for f in x['faces']), {t: t for t in lines}, {t: t for t in corners},
                tuple(f[4] for f in x['faces'])), Mesh(faces, lines, corners, q['sag'])


def tags_of(h, group):
    """Tags of a body that brep206 placed, for a mesh of body232.neutral(h), whose names are the same tags."""
    faces = [f for fs in h.solid.shells.values() for f in fs]
    return Tags(group, tuple(f.tag for f in faces), {e: e for e in h.solid.edges}, {v: v for v in h.solid.points}, tuple(f.member for f in faces))


# The scene -------------------------------------------------------------------------------------

def write(bodies):
    """dict(box, scene, reps) for [(mesh, tags, path)]. The path names the rows a mesh hangs under:
    the part, the body and the feature whose solid is shown."""
    need(bodies and len({path[0] for _, _, path in bodies}) == 1, 'bodies of one part')
    need(all(mesh.sag == bodies[0][0].sag for mesh, _, _ in bodies), 'one sag for all bodies')
    reps, tree, every = b'', {}, []
    for mesh, tags, path in bodies:
        block, shapes = rows(mesh, tags, len(reps))
        reps += encode_reps(shapes)
        at = tree
        for s in path:
            at = at.setdefault(s, {})
        need(not at, 'two meshes on one feature')
        at[None] = encode_block(block), block['ball']
        every += block['points']

    def ball(below):
        return reduce(around, (more[1] if s is None else ball(more) for s, more in below.items()))

    def node(path, below):
        out = bytes([48*(len(path) > 1)])+bytes.fromhex('0404fdff0000000100')+pack('<5f', *ball(below))+word(path[-1])
        out += bytes.fromhex('ff03010000ff')+word(len(below))
        for s, more in below.items():
            if s is None:
                more = more[0]
                size = len(more)+4-4*(more[-5] == 255 and _wide(more))
                out += b'\0\x95\xff'+word(size)+more
            else:
                out += b'\0\x62\0'+node((*path, s), more)
        return out
    (root, below), = tree.items()
    inner = b'\0'+node((root,), below)+pack('<f', 1.)
    lo, hi = (tuple(f(p[k] for p in every) for k in range(3)) for f in (min, max))
    return dict(box=(lo, hi), scene=b'\xa3\xff'+word(len(inner)+4)+inner, reps=reps, sag=bodies[0][0].sag)


def _wide(block):
    """A place of 255 and more takes five bytes. Then the length of the block ends with the first of them."""
    return block[-13:-9] == MARK


def container(streams, identity, ticks):
    """Payload of CATCGRCont, framed as in catre/display.py, whose header states a sag of 0.1 mm."""
    from catre.display import SAG as stated, pack_components
    need(streams['sag'] == stated, 'the header states another sag')
    return pack_components((streams['box'], streams['scene'], streams['reps']), identity, ticks)


def spans(b, nodes=None):
    """[(path, place, end)] of every mesh in a scene. A list `nodes` gets (path, sphere) of every node above them."""
    out = []

    def lead(p):
        return p+2 < len(b) and b[p] in LEADS and (b[p+1] in CHILDREN or b[p] == 1 and b[p+2] in CHILDREN)

    def node(p, path):
        at = next((q for q in range(p, p+6) if b[q:q+3] in ALLOC), None)
        need(at is not None and at+42 <= len(b), 'node of the scene')
        many, path, p = unpack_from('<I', b, at+38)[0], (*path, unpack_from('<I', b, at+28)[0]), at+42
        if nodes is not None:
            nodes.append((path, unpack_from('<5f', b, at+8)))
        if b[at+35] == 1:
            q = at+38
            while True:
                q = b.find(b'\0\xff', q+2)
                need(0 < q < len(b)-6, 'node of the scene')
                if b[q-1] in (1, 2):
                    many, p = unpack_from('<I', b, q+2)[0], q+6
                    if many <= 5000 and (many == 0 or lead(p)):
                        break
        need(many <= 5000, 'node of the scene')
        for _ in range(many):
            need(lead(p), 'child of the scene')
            p += b[p] == 1 and b[p+1] in LEADS and b[p+2] in CHILDREN
            if b[p+1] == 0x62:
                p = node(p+2, path)
                continue
            start = p
            if b[p+1] in (0x95, 0x73):
                if b[p+2] == 255:
                    p += 3+unpack_from('<I', b, p+3)[0]
                    p += 4*(b[p-1] == 255)
                else:
                    p += 3+b[p+2]
                if b[start+1] == 0x95 and b[start+2] == 255:
                    out.append((path, start+7, p))
            else:
                p += 1+abs(unpack_from('<i', b, p+3)[0])
            need(start < p <= len(b), 'child of the scene')
        return p
    need(b[:2] == b'\xa3\xff', 'scene')
    node(6, ())
    return out


def balls(scene):
    """What the nodes above a single mesh say that the mesh does not. Nothing is asked where symbols of planes hang beside it."""
    nodes = []
    found = spans(scene, nodes)
    if len(found) != 1 or any(path != found[0][0][:len(path)] for path, _ in nodes):
        return []
    want = decode_block(scene[slice(*found[0][1:])])['ball']
    off = sum(max(abs(a-b) for a, b in zip(ball, want)) > 1e-3*want[0] for _, ball in nodes)
    return [f'{off} nodes with another sphere than the mesh below them']*(off > 0)


def unpacked(payload):
    """Scene and tags from the payload of CATCGRCont."""
    from tools import profile98
    try:
        found = profile98.entries(payload)
    except (ValueError, IndexError, StructError) as why:
        raise Open(f'display: {why}') from None
    name = {number: text for text, kind, _, number, _ in found if kind == 1}
    scene = [d for text, kind, d, _, up in found if kind == 2 and text == 'MainDataStream' and name.get(up) == 'SceneGraph']
    reps = [d for text, kind, d, _, _ in found if kind == 2 and text == 'SurfacicReps']
    need(len(scene) == 1 and len(reps) < 2, 'streams of the display')
    return dict(scene=scene[0], reps=reps[0] if reps else b'')


def read(streams):
    """[View] of the meshes, and what was not read: [(path, reason)]."""
    reps, places, p = streams['reps'], {}, 0
    while p < len(reps):
        need(reps[p] == 255 and p+5 <= len(reps), 'block of tags')
        end = p+unpack_from('<I', reps, p+1)[0]
        need(p+14 < end <= len(reps), 'block of tags')
        places[p] = reps[p:end]
        p = end
    out, shut = [], []
    try:
        held = spans(streams['scene'])
    except (StructError, IndexError, RecursionError):
        raise Open('scene') from None
    for path, a, b in held:
        try:
            q = decode_block(streams['scene'][a:b])
            need(q['reps'] in places, 'a mesh without tags')
            out.append(View(path, *plain(q, decode_reps(places[q['reps']])), streams['scene'][a:b], places[q['reps']]))
        except (Open, StructError, IndexError) as why:
            shut.append((path, str(why)))
    return out, shut


# Triangles of a plain body -----------------------------------------------------------------------

def mesh(body, sag=SAG, flat=True):
    """Triangles for a body of tools.body232. Arcs that bound one wall get their points at the same angles.

    flat=False leaves the plane faces empty, for a caller with triangles of its own. Cutting a large one is slow."""
    charts = body232.charted(body)
    from tools import free249
    # Edges that are no arc, and arcs whose curves run in another pace, are cut by parts of their way. So is every face with one.
    bent = {e: charts.along[e] for e, edge in body.edges.items() if e in charts.along and (edge.arc or not charts.regular(e))}
    whole = {e: 1. if e in bent else body232.sweep(body, edge) for e, edge in body.edges.items() if edge.arc or e in bent}
    cuts = {e: free249.parts(bent[e], sag, charts.places[e]) if e in bent else _angles(body, body.edges[e], w, sag) for e, w in whole.items()}
    _agree([q for i, q in enumerate(charts) if i not in charts.free], cuts, whole)
    way = lambda e, edge: bent.get(e) or (lambda x: body232.along(body, edge, x))
    true = {e: [body.points[edge.start], *(way(e, edge)(t/whole[e]) for t in cuts.get(e, ())), body.points[edge.end]]
            for e, edge in body.edges.items()}
    line = {e: [f32(p) for p in row] for e, row in true.items()}
    faces, where = [], defaultdict(list)
    for i, (chart, loops) in enumerate(charts):
        for e in (u[0] for row in loops for u in row):
            where[e].append(i)
        s = chart.s
        if chart.kind == brep206.PLANE and not flat:
            found = []
        elif chart.kind == brep206.PLANE:
            # Parted in double precision. Far from the origin two points can be one in the 32 bits that are stored.
            rings = [[p for e, w, *_ in row for p in (true[e] if w else true[e][::-1])[:-1]] for row in loops]
            points = [f32(p) for ring in rings for p in ring]
            found = [tuple((points[k], None) for k in t) for t in
                     ears([[tuple(round(q, 7) for q in chart.to(p)) for p in ring] for ring in rings])]
            found = [t for t in found if len(set(t)) == 3]
        elif i in charts.free:
            found = _laid(chart, free249.fill(chart, _rims(loops, line, cuts, whole), sag, _normal))
        elif chart.kind == brep206.TORUS and not _square(chart, loops, line, cuts, whole):
            found = _laid(chart, free249.fill(chart, _rims(loops, line, cuts, whole), sag, _normal))
        else:
            work = _tube if chart.kind == brep206.TORUS else _wall
            found = work(chart, loops, line, cuts, whole)
        faces.append(Patch(*_shape(chart), found))
    lines = {}
    for e, edge in body.edges.items():
        p = way(e, edge)(.5)
        a, b = (_out(charts[i][0], p) for i in where[e])
        lines[e] = Line(line[e], tuple(where[e]), edge.arc and (isinstance(edge.arc, body232.Arc) and (edge.arc.centre, edge.arc.radius)), dot(a, b) > cos(pi/360))
    return Mesh(faces, lines, {v: f32(p) for v, p in body.points.items()}, sag)


def _shape(chart):
    """Code and numbers of a surface in SurfacicReps. Of its axis x and y are stored, and the sign of z at the radius."""
    s = chart.s
    if chart.kind == brep206.PLANE:
        return PLANE, ()
    if chart.kind == body232.CODES['patch']:
        return OTHER, ()
    if chart.kind == brep206.SPHERE:
        return SPHERE, (*s.origin, s.minor)
    up = copysign(1., s.z[2])
    if chart.kind == brep206.CYLINDER:
        return CYLINDER, (*s.origin, *s.z[:2], up*s.radius)
    if chart.kind == brep206.CONE:
        half = pi/2-s.angle
        return CONE, (*add(s.origin, s.z, -s.radius/sin(half)*cos(half)), *s.z[:2], up*half)
    return TORUS, (*s.origin, *s.z[:2], up*s.radius, s.minor)


def _normal(chart, u, v):
    """Out of the material."""
    s = chart.s
    if chart.kind == body232.CODES['patch']:
        (lo, hi), (low, top) = s.domain[:2], s.domain[2:]
        for t in (0., 1e-6, 1e-3):              # where the patch closes to a point, the one beside it counts
            n = s.jacobian(u+t*((lo+hi)/2-u), v+t*((low+top)/2-v))
            size = sqrt(dot(n, n))
            if size > 1e-9:
                break
        need(size > 0, 'a patch without a normal')
        return tuple((-q if chart.flip else q)/size for q in n)
    a = u/s.scale[0]
    e = tuple(cos(a)*p+sin(a)*q for p, q in zip(s.x, s.y))
    if chart.kind == brep206.CONE:
        n = tuple(sin(s.angle)*p-cos(s.angle)*q for p, q in zip(e, s.z))
    elif chart.kind in (brep206.TORUS, brep206.SPHERE):
        b = v/s.scale[1]
        n = tuple(cos(b)*p+sin(b)*q for p, q in zip(e, s.z))
    else:
        n = e
    return tuple(-q for q in n) if chart.flip else n


def _out(chart, p):
    return chart.s.z if chart.kind == brep206.PLANE else _normal(chart, *chart.to(p))


def _angles(body, e, whole, sag):
    """Where an arc is cut, as angles from its start. Coaxial arcs are cut in the same planes, a finer one between them too."""
    step = pi/8
    while e.arc.radius*(1-cos(step/2)) > sag and step > pi/2000:
        step /= 2
    z = e.arc.axis
    x = body232.across(z if next(q for q in z if abs(q) > 1e-9) > 0 else tuple(-q for q in z))
    a = body232.turn(body.points[e.start], e.arc, x)
    least = .02*step                            # no cut right beside a corner
    return [t for t in (k*step-a for k in range(ceil(a/step), ceil((a+whole)/step)+1)) if least < t < whole-least]


def _agree(charts, cuts, whole):
    """Give each arc of a wall the cuts of the others, until nothing is added."""
    for _ in range(40):
        more = False
        for chart, loops in charts:
            if chart.kind == brep206.PLANE:
                continue
            for k in (0, 1):
                arcs = [(e, a, b) for row in loops for e, _, c, a, b in row if e in cuts and c.b[k]]
                if not arcs:
                    continue
                close = _close(chart, k)
                ends = [c.at(t)[k] for row in loops for _, _, c, a, b in row for t in (a, b)]
                values = _sorted(ends+[a+(b-a)*t/whole[e] for e, a, b in arcs for t in cuts[e]], close)
                for e, a, b in arcs:
                    held = _sorted([a, b]+[a+(b-a)*t/whole[e] for t in cuts[e]], close)
                    new = [v for v in values if min(a, b)+close < v < max(a, b)-close and abs(held[_next(held, v)]-v) > 2*close]
                    if new:
                        cuts[e] = sorted(cuts[e]+[(v-a)/(b-a)*whole[e] for v in new])
                        more = True
        if not more:
            return
    raise Open('arcs around one wall that cannot be cut alike')


def _close(chart, k):
    """Chart distance below which two values are one. Corners of native bodies are some 1e-6 mm apart."""
    return max(1e-6*chart.s.scale[k], 2e-5)


def _sorted(values, close):
    out = []
    for v in sorted(values):
        if not out or v-out[-1] > close:
            out.append(v)
    return out


def _next(row, v):
    """Place of the nearest value in a sorted row."""
    k = bisect_left(row, v)
    return min((i for i in (k-1, k) if 0 <= i < len(row)), key=lambda i: abs(row[i]-v))


def _rim(loops, line, cuts, whole):
    """Every point of the edges with its place in the chart: [(edge, runs along u, [(u, v, point)])]."""
    for row in loops:
        for e, _, c, a, b in row:
            at = [0., *cuts[e], whole[e]] if e in cuts else [0., 1.]
            yield e, bool(c.b and c.b[0]), [(*c.at(a+(b-a)*t/at[-1]), p) for t, p in zip(at, line[e])]


def _rims(loops, line, cuts, whole):
    """The same as one row of places for each loop, in its direction and without its last place."""
    return [[q for w, (_, _, c) in zip((u[1] for u in row), _rim([row], line, cuts, whole)) for q in (c if w else c[::-1])[:-1]] for row in loops]


def _square(chart, loops, line, cuts, whole):
    """Is a face of a tube a rectangle between four circles, each with the same cuts as the one across?"""
    rim = list(_rim(loops, line, cuts, whole))
    us, vs = (_sorted([q[k] for _, _, row in rim for q in row], _close(chart, k)) for k in (0, 1))
    return len(loops) == 1 and {(_next(us, u), _next(vs, v)) for _, _, row in rim for u, v, _ in row} == \
        {(i, j) for i in range(len(us)) for j in range(len(vs)) if i in (0, len(us)-1) or j in (0, len(vs)-1)}


def _wall(chart, loops, line, cuts, whole):
    """A cylinder or cone in strips between two cuts. Strips are straight one way, so the sides are true."""
    rim = list(_rim(loops, line, cuts, whole))
    close = _close(chart, 0)
    grid = _sorted([u for _, _, row in rim for u, _, _ in row], close)
    column, bows = defaultdict(dict), []
    for _, bow, row in rim:
        for u, v, p in row:
            column[_next(grid, u)][v] = p
        if bow:
            bows.append({_next(grid, u): (v, p) for u, v, p in row})
    tip = [p for _, _, row in rim for _, v, p in row if chart.tip and abs(v) < 2*body232.TOLERANCE]
    if tip:
        bows.append({k: (0., tip[0]) for k in range(len(grid))})
        for k in range(len(grid)):
            column[k] = {v: p for v, p in column[k].items() if p != tip[0]} | {0.: tip[0]}
    out = []
    for k in range(len(grid)-1):
        cross_ = sorted((here[k][0], here[k+1][0]) for here in bows if k in here and k+1 in here)
        need(len(cross_) % 2 == 0, 'a wall that does not close')
        for (a, b), (c, d) in zip(cross_[::2], cross_[1::2]):
            left = [(grid[k], v, column[k][v]) for v in sorted(column[k]) if a-1e-6 <= v <= c+1e-6]
            right = [(grid[k+1], v, column[k+1][v]) for v in sorted(column[k+1]) if b-1e-6 <= v <= d+1e-6]
            left, right = (_apart(q) for q in (left, right))
            i = j = 0
            while i+1 < len(left) or j+1 < len(right):
                up = j+1 == len(right) or i+1 < len(left) and left[i+1][1]-left[0][1] <= right[j+1][1]-right[0][1]
                out.append((left[i], right[j], left[i+1] if up else right[j+1]))
                i, j = i+up, j+(not up)
    return _laid(chart, out)


def _apart(column):
    """One entry for two corners that two edges state with the last digit off."""
    out = column[:1]
    for q in column[1:]:
        if q[2] != out[-1][2]:
            out.append(q)
    return out


def _tube(chart, loops, line, cuts, whole):
    rim = list(_rim(loops, line, cuts, whole))
    us, vs = (_sorted([q[k] for _, _, row in rim for q in row], _close(chart, k)) for k in (0, 1))
    known = {(_next(us, u), _next(vs, v)): p for _, _, row in rim for u, v, p in row}
    edge = {(i, j) for i in range(len(us)) for j in range(len(vs)) if i in (0, len(us)-1) or j in (0, len(vs)-1)}
    need(len(loops) == 1 and set(known) == edge, 'a face of a tube that is no rectangle between four circles')
    at = lambda i, j: (us[i], vs[j], known.get((i, j)) or f32(chart.s.at(us[i], vs[j])))
    out = []
    for i in range(len(us)-1):
        for j in range(len(vs)-1):
            a, b, c, d = at(i, j), at(i+1, j), at(i+1, j+1), at(i, j+1)
            out += [(a, b, c), (a, c, d)]
    return _laid(chart, out)


def _laid(chart, found):
    """Chart triangles against the clock, as corners with normals. In a bore they turn round."""
    out = []
    for t in found:
        if len({p for _, _, p in t}) == 3:
            t = tuple((p, _normal(chart, u, v)) for u, v, p in t)
            out.append(t[::-1] if chart.flip else t)
    return out


def ears(rings):
    """Triangles of a flat region, as places in the joined rings. The first ring is the outer one, the others are holes."""
    points = [p for ring in rings for p in ring]
    side = lambda a, b, c: (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    area = lambda ring: fsum(p[0]*q[1]-p[1]*q[0] for p, q in zip(ring, ring[1:]+ring[:1]))/2
    start, loops = 0, []
    for ring in rings:
        loops.append(list(range(start, start+len(ring))))
        start += len(ring)
    way = loops[0]

    def meets(a, b, c, d):
        """Two segments with no common end."""
        if {points[a], points[b]} & {points[c], points[d]}:
            return False
        a, b, c, d = (points[i] for i in (a, b, c, d))
        return side(a, b, c)*side(a, b, d) <= 0 and side(c, d, a)*side(c, d, b) <= 0 and \
            all(min(a[k], b[k]) <= max(c[k], d[k]) and min(c[k], d[k]) <= max(a[k], b[k]) for k in (0, 1))
    left = sorted(loops[1:], key=lambda q: max(points[i] for i in q), reverse=True)
    while left:
        hole = left.pop(0)
        touch = next(((m, k) for m, i in enumerate(way) for k, j in enumerate(hole) if points[i] == points[j]), None)
        if touch:                               # both outlines meet in a corner, as in some native parts
            m, k = touch
            way = way[:m+1]+hole[k+1:]+hole[:k+1]+way[m+1:]
            continue
        k = max(range(len(hole)), key=lambda i: points[hole[i]])
        walls = [(a, b) for q in (way, hole, *left) for a, b in zip(q, q[1:]+q[:1])]
        for m in sorted(range(len(way)), key=lambda i: dist(points[way[i]], points[hole[k]])):
            a, b, c, h = way[m-1], way[m], way[(m+1) % len(way)], hole[k]
            pa, pb, pc, ph = (points[i] for i in (a, b, c, h))
            inside = side(pa, pb, ph) > 0 and side(pb, pc, ph) > 0 if side(pa, pb, pc) > 0 else side(pa, pb, ph) > 0 or side(pb, pc, ph) > 0
            if inside and not any(meets(b, h, p, q) for p, q in walls):
                way = way[:m+1]+hole[k:]+hole[:k+1]+way[m:]
                break
        else:
            raise Open('a hole that no line joins to its outline')
    want, out, k = fsum(area(r) for r in rings), [], 0
    small = 1e-12*max(abs(want), 1e-12)
    while len(way) > 3:
        n = len(way)
        for shift in range(n):
            i = (k+shift) % n
            a, b, c = way[i-1], way[i], way[(i+1) % n]
            pa, pb, pc = points[a], points[b], points[c]
            if side(pa, pb, pc) <= small:
                continue
            if any(side(pa, pb, q) >= 0 and side(pb, pc, q) >= 0 and side(pc, pa, q) >= 0
                   for q in (points[j] for j in way) if q not in (pa, pb, pc)):
                continue
            out.append((a, b, c))
            del way[i]
            k = i+1                             # go on behind it, so that no fan of slivers grows at one corner
            break
        else:
            raise Open('a flat face that does not part into triangles')
    out.append(tuple(way))
    got = fsum(side(*(points[i] for i in t))/2 for t in out)
    need(abs(got-want) < 1e-6*abs(want) and all(side(*(points[i] for i in t)) > 0 for t in out), 'triangles of a flat face')
    return out


# Comparison ------------------------------------------------------------------------------------

def volume(m):
    """Volume inside the triangles, and how many of their sides have no partner that runs the other way."""
    ways, parts = Counter(), []
    for a, b, c in (tuple(p for p, _ in t) for f in m.faces for t in f.triangles):
        parts.append(dot(a, cross(b, c))/6)
        ways.update(((a, b), (b, c), (c, a)))
    return fsum(parts), sum(1 for (a, b), n in ways.items() if ways.get((b, a), 0) != n)


def check(view, h, group):
    """What a mesh says that its stored body does not. `h` is the volume as brep206 placed it, `group` its group.

    Names first: a mesh with the tags of another body ends here. Then the shape: each corner of a triangle on the
    surface of its face, each triangle turned outwards, a closed skin, and the volume. Last what the rows say besides."""
    tags, m, bad = view.tags, view.mesh, []
    members = {f.tag: f for fs in h.solid.shells.values() for f in fs}
    if tags.group != group:
        bad.append('the mesh names another body')
    for what, mine, theirs in (('faces', set(tags.faces), set(members)), ('edges', set(tags.edges.values()), set(h.solid.edges)),
                               ('corners', set(tags.points.values()), set(h.solid.points))):
        if mine != theirs:
            bad.append(f'{what} of another body, {len(mine & theirs)} of {len(theirs)} are its own')
    if bad:
        return bad
    sides = defaultdict(list)
    for f in members.values():
        for u in (u for q in f.loops for u in q.uses):
            sides[u.edge].append(f.tag)
    close = .001+2e-6*max(abs(v) for p in h.places.values() for v in p)
    if any(sorted(tags.faces[i] for i in l.faces) != sorted(sides[tags.edges[e]]) for e, l in m.lines.items()):
        bad.append('an edge between two other faces')
    elif any(_far(h.surfaces[tags.faces[i]], p) > close for l in m.lines.values() for i in l.faces for p in l.points
             if h.surfaces[tags.faces[i]].kind not in brep206.FREE):
        bad.append('an edge beside its faces')
    if any(dist(p, h.places[tags.points[v]]) > close for v, p in m.corners.items()):
        bad.append('a corner at another place')
    off = turned = wrong = 0
    for tag, side, f in zip(tags.faces, tags.sides, m.faces):
        s, member = h.surfaces[tag], members[tag].member
        wrong += side != member
        if s.kind in brep206.FREE:
            continue
        for t in f.triangles:
            a, b, c = (p for p, _ in t)
            off += max(_far(s, p) for p in (a, b, c)) > close
            n = cross(add(b, a, -1), add(c, a, -1))
            if sqrt(dot(n, n)) < .001*max(dist(a, b), dist(b, c), dist(c, a)):
                continue                                     # a sliver of less than a micrometre has no side
            turned += dot(n, _up(s, tuple(sum(q)/3 for q in zip(a, b, c))))*member <= 0
    if off:
        bad.append(f'{off} triangles beside the surface of their face')
    if turned:
        bad.append(f'{turned} triangles turned round')
    if wrong:
        bad.append(f'{wrong} faces with the other side')
    inside, torn = volume(m)
    size = h.integrate()
    if torn:
        bad.append(f'{torn} sides of triangles without a partner')
    elif abs(inside-size['volume']) > 1.5*m.sag*size['area']+1e-6*size['volume']:
        bad.append('another volume')
    return bad+besides(view, h)


def besides(view, h):
    """Numbers that a mesh repeats: spheres, boxes, normals, axes and radii. Native parts never leave these rules (h232.md).

    Spheres and boxes are only asked to hold their points. Most native ones are wider than they have to be."""
    q, x, bad = decode_block(view.block), decode_reps(view.reps), []
    far = max(map(abs, (v for p in q['points'] for v in p)), default=0.)
    close = .001+2e-5*max(1., far)
    if any(dist(p, q['ball'][2:]) > q['ball'][0]+close for p in q['points']):
        bad.append('the sphere of the mesh does not hold it')
    boxed = inward = round_ = 0
    for f, row, (tag, code, values, held, _) in zip(view.mesh.faces, q['faces'], x['faces']):
        points, s = [q['points'][i] for i in row['ranks']], h.surfaces.get(tag)
        boxed += any(abs(p[k]-held[k]) > held[3+k]+close for p in points for k in range(3)) or any(dist(p, held[6:9]) > held[9]+close for p in points)
        wall = code == CYLINDER and s and s.kind == brep206.CYLINDER
        wide = wall and s.radius > 20*close                     # the places are float32, and say no direction on a smaller one
        if code != PLANE:
            ways = []
            for t in f.triangles:
                a, b, c = (p for p, _ in t)
                n = cross(add(b, a, -1), add(c, a, -1))
                if sqrt(dot(n, n)) > .001*max(dist(a, b), dist(b, c), dist(c, a)) and all(v for _, v in t):
                    ways += [dot(n, v) >= 0 and (not wide or abs(dot(v, _unit(_up(s, p)))) > .99) for p, v in t]
            # One in 78 leans the other way on a small native cylinder, half of them near the tip of a cone.
            inward += len(ways)-sum(ways) > len(ways)/4 if code == CYLINDER else bool(ways) and not any(ways)
        if wall:
            w = add(values[:3], s.origin, -1)
            up = dot(w, s.z)
            round_ += abs(abs(values[5])-s.radius) > close or sqrt(max(0., dot(w, w)-up*up)) > 3*close
    for n, what in ((boxed, 'outside of their stated box or sphere'), (inward, 'with normals that do not point outwards'),
                    (round_, 'on a cylinder with another stated radius or axis')):
        bad += [f'{n} faces {what}']*(n > 0)
    off = sum(code == CIRCLE and any(abs(dist(p, values[:3])-values[3]) > 2*close for p in line.points)
              for line, (_, code, values, _) in zip(view.mesh.lines.values(), x['edges']))
    return bad+[f'{off} edges beside their stated circle']*(off > 0)


def _far(s, p):
    """Distance of a point from a plane, cylinder, cone, sphere or torus."""
    w = add(p, s.origin, -1)
    h = dot(w, s.z)
    r = sqrt(max(0., dot(w, w)-h*h))
    if s.kind == brep206.PLANE:
        return abs(dot(w, cross(s.x, s.y)))
    if s.kind == brep206.CYLINDER:
        return abs(r-s.radius)
    if s.kind == brep206.CONE:
        return abs((r-s.radius)*sin(s.angle)-h*cos(s.angle))
    return abs(sqrt((r-s.radius)**2+h*h)-s.minor)


def _up(s, p):
    """Chart normal where the surface passes a point."""
    w = add(p, s.origin, -1)
    a, b, h = dot(w, s.x), dot(w, s.y), dot(w, s.z)
    u = s.scale[0]*atan2(b, a)
    v = 0. if s.kind == brep206.CYLINDER else h/sin(s.angle) if s.kind == brep206.CONE else s.scale[1]*atan2(h, sqrt(a*a+b*b)-s.radius)
    return s.jacobian(u, v)


def alike(a, b):
    """Two views say the same: tags, triangles at the same points, normals within a hundredth of a degree, edges, corners."""
    if (a.tags, a.path) != (b.tags, b.path) or a.mesh.corners != b.mesh.corners or a.mesh.lines.keys() != b.mesh.lines.keys():
        return False
    for e, l in a.mesh.lines.items():
        k = b.mesh.lines[e]
        if sorted(l.faces) != sorted(k.faces) or (l.points, l.arc, l.smooth) != (k.points, k.arc, k.smooth):
            return False
    for f, g in zip(a.mesh.faces, b.mesh.faces):
        if f[:2] != g[:2] or len(f.triangles) != len(g.triangles):
            return False
        for s, t in zip(f.triangles, g.triangles):
            if any(p != q or (n is None) != (m is None) or n and dot(n, m) < 1-2e-8 for (p, n), (q, m) in zip(s, t)):
                return False
    return True


def again(view):
    """(the stored bytes follow from the rows, the plain mesh written anew says the same, or why not)."""
    q, x = decode_block(view.block), decode_reps(view.reps)
    exact = encode_block(q) == view.block and encode_reps(x) == view.reps
    clean = view.mesh._replace(faces=[f._replace(triangles=[t for t in f.triangles if len({p for p, _ in t}) == 3]) for f in view.mesh.faces])
    view = view._replace(mesh=clean)
    try:
        back, shut = read(write([(view.mesh, view.tags, view.path)]))
        return exact, True if not shut and len(back) == 1 and alike(view, back[0]) else 'differs'
    except Open as why:
        return exact, str(why)


def part(raw):
    """dict(views, not read, [exact], [carried], compared, fresh).

    compared: the findings on each stored mesh of a shown volume that brep206 places. fresh: the same on a new mesh
    made from the stored body alone, where tools.body232 takes that body."""
    from tools import profile98
    held = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATCGRCont']
    need(len(held) == 1, f'{len(held)} displays')
    views, shut = read(unpacked(held[0]))
    done = [again(v) for v in views]
    out = dict(views=len(views), shut=[w for _, w in shut], exact=[a for a, _ in done], carried=[b for _, b in done], compared=[], fresh=[])
    try:
        cgm, _, history = brep206.extents(raw)
        book = brep206.walk(cgm)
        visible = set(brep206.current(book, history))
    except Open as why:
        return dict(out, body=str(why))
    for v in views:
        r = book.records.get(v.tags.group)
        if r is None or r.kind != brep206.BODY:
            continue
        inside = brep206.refs(r)[0]
        if len(inside) == 1 and inside[0] in visible:
            try:
                h = brep206.shape(book, brep206.solid(book, inside[0]))
                out['compared'].append(check(v, h, r.tag))
                body = body232.neutral(h)
            except Open:
                continue
            try:
                (new,), _ = read(write([(mesh(body), tags_of(h, r.tag), v.path)]))
                out['fresh'].append(check(new, h, r.tag))
            except Open as why:
                out['fresh'].append([str(why)])
    return out


def _survey(row):
    from tools import corpus187
    try:
        return row, part((corpus187.WORK/row['file']).read_bytes())
    except (Open, ValueError, IndexError, KeyError, StructError) as why:
        return row, str(why)


def survey(every=1, workers=2):
    from multiprocessing import Pool
    with Pool(workers) as pool:
        got = pool.map(_survey, body232.last()[::every], chunksize=4)
    good = [(r, x) for r, x in got if not isinstance(x, str)]
    meshed = [(r, x) for r, x in good if x['views']]
    plainly = lambda s: ' '.join(w for w in s.split() if not w.isdigit())
    return dict(designs=len(got), displays_read=len(good), designs_with_a_mesh=len(meshed), producers=len({r['producer'] for r, _ in meshed}),
                meshes=sum(x['views'] for _, x in good), not_read=dict(Counter(plainly(w) for _, x in good for w in x['shut'])),
                written_again_byte_for_byte=sum(sum(x['exact']) for _, x in good),
                carried_as_plain_mesh=sum(c is True for _, x in good for c in x['carried']),
                not_carried=dict(Counter(plainly(c) for _, x in good for c in x['carried'] if c is not True)),
                compared_with_the_body=sum(len(x['compared']) for _, x in good),
                without_a_finding=sum(not c for _, x in good for c in x['compared']),
                findings=dict(Counter(plainly(w.split(',')[0]) for _, x in good for c in x['compared'] for w in c)),
                new_meshes=sum(len(x['fresh']) for _, x in good), new_without_a_finding=sum(not c for _, x in good for c in x['fresh']),
                new_findings=dict(Counter(plainly(w.split(',')[0]) for _, x in good for c in x['fresh'] for w in c)), catia_tested=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('part', help='a CATPart, or survey')
    parser.add_argument('--every', type=int, default=1, help='survey: only each n-th design. All take about ten minutes')
    args = parser.parse_args(argv)
    print(json.dumps(survey(args.every) if args.part == 'survey' else part(Path(args.part).read_bytes()), indent=1))


if __name__ == '__main__':
    from tools.display232 import main as run
    run()
