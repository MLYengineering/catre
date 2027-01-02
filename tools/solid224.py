"""H-224: the solids a part stores, each with the row of the specification it belongs to, as faces a modeller can build.

A `Solid` without a feature, such as an import, is a row that a body lists. CATMFBRP holds the result of this row and
names a body of CGMGeom (H-193), and this body holds the volumes. No other body is taken, so an earlier result or the
solid after the features that follow is never mistaken for it.

    stored = Stored(raw)
    stored.of(serial)                   the solid of one row
    stored.shown()                      what the part shows
    stored.face(part, tree, serial)     the face of an imported solid that a name means (H-190)

The boundary is that of tools.brep206 (H-206), also where a newer version of it reads more curves and surfaces. Planes,
cylinders, cones, spheres, tori and spline patches are handed over as they are. Every other surface and curve becomes a
spline over the same chart, exact where it is one, else within TIGHT of what is stored, measured between the places
where it was fitted. The forms of R20 and before are translated into the compact one by tools.older233 (H-233). Where that
does not read the stream, bodies with flat faces are read without any sign. Refuses what does not close, or what no record
states. Lengths are in mm.
"""
from functools import lru_cache
from math import isfinite
from struct import error

from tools import brep206, freeform216
from tools.brep206 import (BODY, CIRCLE, CONE, CYLINDER, EDGE, FACE, JET, LINE, LOOP, PLANE, REGION, SHELL, SOLID, SPHERE, TORUS, VERTEX,
                           Open, dot, need, refs)

KINDS = {PLANE: 'plane', CYLINDER: 'cylinder', CONE: 'cone', SPHERE: 'sphere', TORUS: 'torus'}
CURVES = {LINE: 'line', CIRCLE: 'circle', JET: 'jet'}
PATCH, TIGHT, MOST = 0x34, 1e-6, 60000       # MOST: poles of one fitted surface
LOOSE = .01                                  # mm. Corners further apart are refused
THIN = 1e-5             # mm3. Not more than that can a solid of such layers be off
ERRORS = (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError, OverflowError, AttributeError, error)
CAVITY = 'encloses no positive volume'


def _history(past):
    """Serial of an object -> its results, or None. The first reader stops at a result without a body, such as that of an
    imported curve. The second knows those and fewer releases (Geometry, 36 of 813 public parts more)."""
    from tools import built226, unbuilt193
    found = unbuilt193.history(past)
    if found is None:
        try:
            found = {k: [s for s in v if s['body'] is not None] for k, v in built226.results(past)[0].items()}
        except (built226.Open, *ERRORS):
            pass
    return found


class Stored:
    """The geometry of one part. Read where something asks for it, and then once."""
    def __init__(self, raw):
        self.raw, self._read, self._faces, self._ones, self._names = raw, None, {}, {}, {}

    def read(self):
        if self._read is None:
            try:
                self._read = self._open()
            except ERRORS as exc:
                self._read = exc
        if isinstance(self._read, Exception):
            raise Open(str(self._read)) from self._read
        return self._read

    def _open(self):
        from tools import profile98
        held = {}
        for e in profile98.catalog(self.raw)[0]:
            held.setdefault(e['type'], []).append(bytes(e['payload']))
        need(all(len(held.get(k, ())) == 1 for k in ('CGMGeom', 'CATMFBRP')), 'it stores no geometry, or more than one')
        geometry, past = held['CGMGeom'][0], held['CATMFBRP'][0]
        history = _history(past)
        need(history is not None, 'the history of its results does not read')
        try:
            return Compact(brep206.walk(geometry)), history
        except Open as exc:
            first = exc
        try:
            from tools import older233
            # Which results are shown is said by the history. The groups of the preface are not asked.
            return Compact(older233.book(geometry)[0]), history
        except ERRORS:
            from tools import place198
            kernel = place198.Kernel(geometry)
            if kernel.form == 'B2':
                raise first
            need(kernel.book, str(first))
            return Flat(kernel), history

    def of(self, serial):
        form, history = self.read()
        scopes = history.get(serial)
        need(scopes, 'no stored result belongs to it')
        tags, all_, box = form.volumes(next((s for s in scopes if s['shown']), scopes[-1])['body'])
        need(tags and all_, 'its result is no volume')
        return self.faces(tuple(tags), box)

    def holds(self):
        """Does the part show a volume, whether its faces read or not? False too where the geometry does not read at all."""
        try:
            form, history = self.read()
            return any(form.volumes(s['body'])[0] for scopes in history.values() for s in scopes if s['shown'])
        except ERRORS:
            return False

    def rows_shown(self):
        """The rows whose results are shown and hold a volume, the last result first."""
        try:
            form, history = self.read()
            return [n for n, scopes in reversed(list(history.items())) if any(s['shown'] and form.volumes(s['body'])[0] for s in scopes)]
        except ERRORS:
            return []

    def shown(self):
        """All volumes among the results that are marked as shown, as one: `bodies` says of how many results. Two rows can have
        one result, such as a body and its last solid."""
        form, history = self.read()
        found = list({tuple(f[0]): f for scopes in history.values() for s in scopes if s['shown'] for f in [form.volumes(s['body'])] if f[0]}.values())
        need(found, 'it shows no volume')
        tags = [t for f in found for t in f[0]]
        need(len(set(tags)) == len(tags), 'a volume is shown in two results')
        return dict(self.faces(tuple(tags), found[0][2] if len(found) == 1 else None), bodies=len(found))

    def _one(self, tag):
        """One volume. It is asked for alone and with all that is shown, and worked out once."""
        if tag not in self._ones:
            self._ones[tag] = self.read()[0].volume(tag)
        return self._ones[tag]

    def faces(self, tags, box=None):
        if tags not in self._faces:
            try:
                self._faces[tags] = together([self._one(t) for t in tags])
            except ERRORS as exc:
                self._faces[tags] = Open(str(exc))
        if isinstance(self._faces[tags], Exception):
            raise self._faces[tags]
        return dict(self._faces[tags], tags=list(tags), box=box)

    # ---- names

    def face(self, part, tree, serial):
        """Tag of the face that a name means, in the solid of this row. `part` is tools.place198.Part."""
        found = self.named(part, tree, serial)
        need(len(found) == 1, 'a name of several faces of an imported solid')
        return found[0]

    def named(self, part, tree, serial):
        """Tags of all faces with this name. A surface of several pieces can hold one name for a face of each."""
        need(part.past, 'the history of its faces does not read')
        here = {f['tag'] for shell in self.of(serial)['shells'] for f in shell}
        # A solid that came in a set of its own can stand around the name its maker gave the face. The history leaves it away.
        bare = tree[3] if tree[0] == 'E' and tree[1] == serial and tree[2] is None and len(tree) == 4 else None
        for names in self.names(part, serial):
            found = names.get(tree, set()) | names.get(bare, set())
            if found:
                need(found <= here, 'a name of several faces of an imported solid')
                return sorted(found)
        raise Open('a face that the imported solid does not have')

    def names(self, part, serial):
        """{name: tags of faces} of each result of this row, the newest first. A name is worked out once."""
        if serial not in self._names:
            out = self._names[serial] = []
            for n in sorted((n for n, v in part.past['results'].items() if v['entity'] == serial), reverse=True):
                found = {}
                for c in part.past['results'][n]['cells']:
                    if name := _named(part, c):
                        found.setdefault(name, set()).update(part.cell_tags.get(c, ()))
                out.append({k: v for k, v in found.items() if v})
        return self._names[serial]

    def between(self, serial, a, b):
        """How many edges two faces of this solid share."""
        rings = {f['tag']: {c['edge'] for loop in f['loops'] for c in loop if 'edge' in c} for shell in self.of(serial)['shells'] for f in shell}
        return len(rings[a] & rings[b])


def _named(part, cell):
    from tools import names190
    try:
        return part.cell_name(cell)
    except (names190.Refused, KeyError, TypeError):
        return None


_kept = lru_cache(maxsize=2)(Stored)


def stored(raw):
    """One reading for the tree and for the solid that is compared with it."""
    return _kept(bytes(raw))


# ---------------------------------------------------------------- one volume

def together(found):
    shells = [s for v in found for s in v['shells']]
    lumps, n = [], 0
    for v in found:
        lumps += [[k+n for k in lump] for lump in v['lumps']]
        n += len(v['shells'])
    size = sum(v['volume'] for v in found)
    return dict(shells=shells, lumps=lumps, volume=size, area=sum(v['area'] for v in found),
                centroid=[sum(v['volume']*v['centroid'][i] for v in found)/size for i in range(3)], faces=sum(map(len, shells)),
                width=max(v.get('width', 0.) for v in found), **({'reach': LOOSE} if any('reach' in v for v in found) else {}))


class Compact:
    """The form of R21 and later, and of some earlier parts, as tools.brep206 reads it. Older ones translated into it."""
    def __init__(self, book):
        self.book = book

    def volumes(self, body):
        """Tags of the volumes of a result, is there nothing else in it, and the box that stands behind them, low and high along
        x, y, z. In our parts it is 0.1 mm wider on every side."""
        from struct import unpack_from
        r = self.book.records.get(body)
        if r is None or r.kind != BODY:
            return [], False, None
        tags, at = refs(r)
        found = [t for t in tags if self.book.get(t).kind == SOLID]
        box = unpack_from('<6f', r.data, at+5) if len(r.data) == at+31 and r.data[at+4] == 1 else None
        good = box and all(map(isfinite, box)) and all(a < b for a, b in zip(box[::2], box[1::2]))
        return found, len(found) == len(tags), [list(box[::2]), list(box[1::2])] if good else None

    def volume(self, tag):
        return volume(self.book, tag)


def volume(book, tag):
    """The faces of one volume. Shells are grouped: first the outer one, then the walls of its cavities."""
    s = brep206.solid(book, tag)
    h = brep206.shape(book, s)
    asked = lambda *close: [w for w in brep206.check(h, book, *close) if CAVITY not in w]
    wrong, total, width, reach = asked(), h.integrate(), max(h.gap, h.slack), None
    # One place can be stated up to 0.01 mm apart, in one volume of ten of R19 (H-233). Then everything is asked with that
    # distance, and the faces are sewn with it. `width` says how far the corners stand apart.
    if wrong and width <= LOOSE:
        wrong, reach = asked(LOOSE), LOOSE
    need(not wrong, f'it does not hold together: {wrong[0] if wrong else ""}')
    need(width <= LOOSE, 'its corners are stated at different places')
    need(total['volume'] > 0, 'it has no volume')
    tags = [f.tag for faces in s.shells.values() for f in faces]
    need(len(set(tags)) == len(tags), 'it has a wall between two cells')
    order, lumps = list(s.shells), []
    for region in refs(book.get(tag, SOLID))[0]:
        mine = sorted(refs(book.get(region, REGION))[0], key=lambda t: -total['shells'][t])
        # A layer 0.001 mm thick can come out below zero by less than its corners are stated apart. Alone it is no cavity.
        need((total['shells'][mine[0]] > 0 or len(mine) == 1 and total['shells'][mine[0]] > -THIN) and all(total['shells'][t] < 0 for t in mine[1:]), 'it has a shell that is turned inside out')
        lumps.append([order.index(t) for t in mine])
    shells = [[face(h, f) for f in faces] for faces in s.shells.values()]
    return dict(shells=shells, lumps=lumps, volume=total['volume'], area=total['area'], centroid=list(total['centroid']), width=width, **({'reach': reach} if reach else {}))


def face(h, f):
    s, rings = h.surfaces[f.tag], []
    for q in sorted(f.loops, key=lambda q: not q.outer):
        ring, jumps = [], list(h.jumps.get(q.tag, ()))
        for k, u in enumerate(q.uses):
            c, (a, b, _) = h.curves[u.curve], h.limits[q.tag, k]
            ring.append(dict(curve(c, s.kind not in KINDS or s.kind == PLANE, min(a, b), max(a, b)), edge=u.edge, **{'from': a, 'to': b}))
            # Where the chart closes to a point the way goes on without an edge.
            for j in jumps:
                if max(abs(x-y) for x, y in zip(j[0].a, c.at(b))) < 1e-9:
                    ring.append(dict(curve(j[0], True, j[1], j[2]), pole=True, **{'from': j[1], 'to': j[2]}))
                    jumps.remove(j)
                    break
        need(not jumps, 'a pole in the middle of an edge')
        rings.append(ring)
    return dict(surface(s, lambda: reach(h, f)), tag=f.tag, sign=f.sign, member=f.member, loops=rings)


def reach(h, f):
    """The part of the chart that the loops of a face enclose."""
    spots = [c.at(a+(b-a)*k/24) for q in f.loops for c, lo, hi in h.way(q) for a, b in c.pieces(lo, hi) for k in range(25)]
    return [g(p[i] for p in spots) for i in (0, 1) for g in (min, max)]


# ---------------------------------------------------------------- R20 and before

class Flat:
    """The older forms, as tools.place198 reads them (H-198): which face lies on which plane, and which loops, edges and
    vertices belong together. No sign and no curve of a chart is known there. A body with flat faces alone needs none: a
    corner is where its planes meet, an edge between two planes is straight, and a closed shell has one way to face
    outwards. Everything else is refused. Only tested on bodies led to these forms, not on a part of those releases."""
    def __init__(self, kernel):
        self.k = kernel

    def volumes(self, body):
        if self.k.kind(body) != BODY:
            return [], False, None
        tags = self.k.refs(body)
        found = [t for t in tags if self.regions(t)]
        return found, len(found) == len(tags), None

    def regions(self, tag, depth=0):
        """The shells of a volume by what holds them. A shell that hangs on the result itself is a surface."""
        if depth > 2 or self.k.kind(tag) in (None, SHELL, FACE, 0x5c, EDGE, VERTEX, 0x64):
            return []
        inside = self.k.refs(tag)
        if inside and all(self.k.kind(t) == SHELL for t in inside):
            return [inside]
        return [lump for t in inside for lump in self.regions(t, depth+1)]

    def ends(self, edge):
        for count in (5, 4) if self.k.form == 'B2' else (None,):
            found = [t for t in self.k.refs(edge, count) if self.k.kind(t) == VERTEX]
            if len(found) == 2:
                break
        need(len(found) == 2 and found[0] != found[1], 'an edge without two corners')
        return found

    def volume(self, tag):
        shells, lumps = [], []
        for region in self.regions(tag):
            made = sorted((self.shell(t) for t in region), key=lambda m: -m[1][0])
            lumps.append(list(range(len(shells), len(shells)+len(made))))
            for n, (faces, sums) in enumerate(made):
                way = -1 if n else 1                # the largest shell is outside, the others are cavities
                shells.append(([dict(f, member=f['member']*way) for f in faces], [sums[0]*way, sums[1], *(x*way for x in sums[2:])]))
        # No sign says which shell is a cavity, only what holds it. One lump inside another could be one that is held alone.
        spread = [[g(p[i] for f in shells[lump[0]][0] for p in corners(f)) for g in (min, max) for i in range(3)] for lump in lumps]
        need(not any(a is not b and all(x < y for x, y in zip(a[:3], b[:3])) and all(x > y for x, y in zip(a[3:], b[3:])) for a in spread for b in spread), 'a volume inside another one')
        total = [sum(s[1][k] for s in shells) for k in range(5)]
        need(total[0] > 0, 'it has no volume')
        return dict(shells=[s[0] for s in shells], lumps=lumps, volume=total[0], area=total[1], centroid=[x/total[0] for x in total[2:]])

    def shell(self, tag):
        """Its faces, all turned outwards, and (volume, area, three first moments)."""
        k, planes, rings, sides, at = self.k, {}, {}, {}, {}
        for f in k.refs(tag):
            need(k.kind(f) == FACE and f not in planes, 'a shell that is not read')
            carrier, *loops = k.refs(f)
            need(k.kind(carrier) == PLANE, 'round or curved faces in the form of R20 and before')
            need(loops and all(k.kind(q) == LOOP for q in loops), 'a face that is not read')
            planes[f] = k.plane(carrier)
            rings[f] = [chained({e: self.ends(e) for e in k.refs(q) if k.kind(e) == EDGE}) for q in loops]
            for e, a, b in (u for ring in rings[f] for u in ring):
                sides.setdefault(e, []).append((f, a, b))
                at.setdefault(a, set()).add(f)
        for e, uses in sides.items():
            need(len(uses) == 2 and uses[0][0] != uses[1][0], 'an edge that is not between two faces')
            need(length(brep206.cross(*(planes[u[0]].n for u in uses))) > 1e-6, 'an edge between two faces of one plane')
        spots = {v: self.corner(v, [planes[f] for f in faces]) for v, faces in at.items()}
        # Around the outline to the left of the normal, around an opening to the right.
        flat = {}
        for f, p in planes.items():
            chart = [[[dot(brep206.add(spots[a], p.p, -1), w) for w in (p.u, p.v)] for _, a, _ in ring] for ring in rings[f]]
            sizes = [sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(c, c[1:]+c[:1]))/2 for c in chart]
            outer = max(range(len(sizes)), key=lambda i: abs(sizes[i]))
            need(all(abs(x) > 1e-9 for x in sizes), 'a loop without an area')
            turned = [(x > 0) != (i == outer) for i, x in enumerate(sizes)]
            rings[f] = [[(e, b, a) for e, a, b in reversed(ring)] if t else ring for ring, t in zip(rings[f], turned)]
            flat[f] = [[(e, [dot(brep206.add(spots[v], p.p, -1), w) for w in (p.u, p.v)]) for e, v, _ in ring] for i in [outer, *(i for i in range(len(sizes)) if i != outer)] for ring in [rings[f][i]]]
        # Two faces beside an edge run it in opposite ways, seen from outside.
        runs, face_of = {(f, e): a for f, rs in rings.items() for ring in rs for e, a, _ in ring}, {e: [u[0] for u in uses] for e, uses in sides.items()}
        side, todo = {next(iter(planes)): 1}, [next(iter(planes))]
        while todo:
            f = todo.pop()
            for ring in rings[f]:
                for e, a, _ in ring:
                    g, = (x for x in face_of[e] if x != f)
                    want = -side[f] if runs[g, e] == a else side[f]
                    if g not in side:
                        todo.append(g)
                    need(side.setdefault(g, want) == want, 'faces that do not turn the same way')
        need(len(side) == len(planes), 'a shell in several pieces')
        sums = [0.]*5
        for f, p in planes.items():
            first = next(iter(spots.values()))
            for ring in rings[f]:
                points = [brep206.add(spots[a], first, -1) for _, a, _ in ring]
                for a, b in zip(points[1:], points[2:]):
                    n = brep206.cross(brep206.add(a, points[0], -1), brep206.add(b, points[0], -1))
                    v = dot(points[0], n)/6*side[f]
                    sums[0] += v
                    sums[1] += dot(n, p.n)/2
                    for i in range(3):
                        sums[2+i] += v*((points[0][i]+a[i]+b[i])/4+first[i])
        if sums[0] < 0:
            side, sums = {f: -w for f, w in side.items()}, [-sums[0], sums[1], *(-x for x in sums[2:])]
        return [dict(kind='plane', origin=p.p, x=p.u, y=p.v, z=p.n, radius=0., minor=0., angle=0., scale=(1., 1.), tag=f, sign=1, member=side[f],
                     loops=[[dict(straight(a, b), edge=e) for (e, a), (_, b) in zip(ring, ring[1:]+ring[:1])] for ring in flat[f]]) for f, p in planes.items()], sums

    def corner(self, vertex, planes):
        """Where the planes around a vertex meet. Each of them says so, and the stored point where it reads."""
        from itertools import combinations
        from tools import names190
        best = max(combinations(planes, 3), key=lambda t: abs(dot(t[0].n, brep206.cross(t[1].n, t[2].n))), default=None)
        need(best, 'a corner of less than three faces')
        a, b, c = (p.n for p in best)
        size = dot(a, brep206.cross(b, c))
        need(abs(size) > 1e-4, 'a corner that its planes do not fix')
        d = [dot(p.p, p.n) for p in best]
        q = tuple((d[0]*x+d[1]*y+d[2]*z)/size for x, y, z in zip(brep206.cross(b, c), brep206.cross(c, a), brep206.cross(a, b)))
        need(all(abs(dot(q, p.n)-dot(p.p, p.n)) < 1e-4 for p in planes), 'planes that do not meet in one corner')
        try:
            stored = self.k.point(vertex)
        except (names190.Refused, *ERRORS):
            return q
        need(length(brep206.add(q, stored, -1)) < 1e-3, 'a corner that is stored at another place')
        return q


def length(a):
    return dot(a, a)**.5


def corners(f):
    """The corners of a flat face in space."""
    return [[o+c['a'][0]*x+c['a'][1]*y for o, x, y in zip(f['origin'], f['x'], f['y'])] for loop in f['loops'] for c in loop]


def straight(a, b):
    size = length([y-x for x, y in zip(a, b)])
    need(size > 1e-7, 'an edge without a length')
    return dict(kind='line', a=a, b=[(y-x)/size for x, y in zip(a, b)], radius=0., turn=1, knots=(), **{'from': 0., 'to': size})


def chained(edges):
    """{edge: its two corners} as one way around: [(edge, from, to)]."""
    need(len(edges) > 2, 'a loop of less than three edges')
    e, (start, here) = next(iter(edges.items()))
    out, rest = [(e, start, here)], {k: v for k, v in edges.items() if k != e}
    while rest:
        found = [k for k, v in rest.items() if here in v]
        need(len(found) == 1 and here != start, 'a loop that is not one way around')
        a, b = rest.pop(found[0])
        out.append((found[0], here, b if a == here else a))
        here = out[-1][2]
    need(here == start, 'a loop that does not close')
    return out


# ---------------------------------------------------------------- surfaces and curves

def knotted(flat):
    out = []
    for k in flat:
        if out and out[-1][0] == k:
            out[-1][1] += 1
        else:
            out.append([k, 1])
    return dict(knots=[k for k, _ in out], times=[n for _, n in out])


def surface(s, box):
    if s.kind in KINDS:
        return dict(kind=KINDS[s.kind], origin=s.origin, x=s.x, y=s.y, z=s.z, radius=s.radius, minor=s.minor, angle=s.angle, scale=s.scale)
    if s.kind == PATCH:
        u, v = map(knotted, s.flat)
        poles = [[[x/p[3] for x in p[:3]] for p in row] for row in s.poles]
        plain = all(p[3] == 1 for row in s.poles for p in row)
        return dict(kind='spline', degree=list(s.degree), u=u, v=v, poles=poles, **({} if plain else dict(weights=[[p[3] for p in row] for row in s.poles])))
    used, own = box(), s.domain
    span = []
    for i in (0, 2):
        lo, hi = used[i], used[i+1]
        need(hi-lo > 1e-9, 'a face without width in its chart')
        edge = (hi-lo)/100
        # A little more than the face, but not beyond what is stated where the face stays inside of it.
        span.append((lo-edge if lo < own[i]-1e-6 else max(lo-edge, own[i]), hi+edge if hi > own[i+1]+1e-6 else min(hi+edge, own[i+1])))
    return fitted(s.at, *(smooth(s, i, *span[i]) for i in (0, 1)))


def smooth(s, way, lo, hi):
    """Degree, knots and how often each stands, for a spline that is as smooth as the surface along u (0) or v (1)."""
    degree, held = 7, []
    if way == 0:
        degree, held = bends(s)
    elif s.kind in (0x2c, 0x39, 0x40):
        degree = 1                                  # straight along v
    elif s.kind == 0x31:
        degree, held = bends(s, 1)
    inner = [(k, degree-c) for k, c in held if lo+1e-9 < k < hi-1e-9]
    return degree, [lo, *(k for k, _ in inner), hi], [degree+1, *(m for _, m in inner), degree+1]


def bends(s, way=0):
    """The degree along u, and [(knot, derivatives that go through it)]."""
    if s.kind in (0x32, 0x39, 0x40):
        return 5, [(k, 2) for k in s.knots]
    if s.kind == PATCH:
        flat, degree = s.flat[way], max(5, s.degree[way])
        return degree, [(k, max(0, min(degree-1, s.degree[way]-flat.count(k)))) for k in s.knots[way]]
    if s.kind == 0x31:                              # an offset has one derivative less than what it is taken from
        if s.base.kind in KINDS:
            return 7, []
        degree, held = bends(s.base, way) if way == 0 or s.base.kind in (PATCH, 0x31) else (7, [])
        return max(5, degree), [(k, max(0, c-1)) for k, c in held]
    if s.kind in (0x2c, 0x2d):
        p, straight = s.profile, s.plane.kind == PLANE
        if p.kind == LINE and straight:
            return 1, []
        if p.kind == JET:
            return 5 if straight else 7, [(k, 2) for k in p.knots]
        if p.kind in (0x21, freeform216.RAIL):
            return max(p.degree, 1 if straight else 7), [(k, max(0, p.degree-p.flat.count(k))) for k in p.knots]
        return 7, []
    raise Open(f'surface class {s.kind:02x}')


def curve(c, flat, lo, hi):
    """A chart curve. `flat`: the chart keeps its scale, so that a circle stays one."""
    if c.kind in (LINE, JET):
        return dict(kind=CURVES[c.kind], a=c.a, b=c.b, radius=c.radius, turn=c.turn, knots=c.knots)
    if c.kind == CIRCLE and flat:
        return dict(kind='circle', a=getattr(c, 'centre', c.a if hasattr(c, 'a') else None), b=(), radius=c.radius, turn=1 if c.turn > 0 else -1, knots=())
    if c.kind == 0x21:
        return dict(kind='spline', degree=c.degree, **knotted(c.flat), poles=[list(p) for p in c.poles])
    made = fitted(lambda t, _: c.at(t), (7, [lo, hi], [8, 8]), None)
    return dict(kind='spline', degree=made['degree'][0], **made['u'], poles=[row[0] for row in made['poles']])


def fitted(at, u, v):
    """A spline through at(u, v) at as many places as it has poles. It is made finer where it is off in between."""
    import numpy as np
    sides = [[p, list(k), list(m)] for p, k, m in ([u] if v is None else [u, v])]
    values = {}

    def value(a, b):
        if (a, b) not in values:
            values[a, b] = at(a, b)
        return values[a, b]

    def matrix(side, flat, places):
        p, n = side[0], len(flat)-side[0]-1
        out = np.zeros((len(places), n))
        for i, t in enumerate(places):
            first, row, _ = freeform216.Patch.basis(flat, p, t)
            out[i, first:first+p+1] = row
        return out
    for _ in range(12):
        flats = [[k for k, n in zip(side[1], side[2]) for _ in range(n)] for side in sides]
        grids = [[sum(f[i+1:i+side[0]+1])/side[0] for i in range(len(f)-side[0]-1)] for side, f in zip(sides, flats)]
        # The mean of equal knots can lie a rounding outside.
        grids = [[min(max(t, f[0]), f[-1]) for t in g] for g, f in zip(grids, flats)]
        lines = grids if v is not None else [grids[0], [0.]]
        need(len(lines[0])*len(lines[1]) <= MOST, 'a surface that takes too many poles')
        net = np.array([[value(a, b) for b in lines[1]] for a in lines[0]])
        net = np.linalg.solve(matrix(sides[0], flats[0], lines[0]), net.reshape(len(lines[0]), -1)).reshape(net.shape)
        if v is not None:
            net = np.linalg.solve(matrix(sides[1], flats[1], lines[1]), net.transpose(1, 0, 2).reshape(len(lines[1]), -1)).reshape(len(lines[1]), len(lines[0]), -1).transpose(1, 0, 2)
        bad = worst = 0
        for i, side in enumerate(sides):
            between = [x+(y-x)*w for x, y in zip(side[1], side[1][1:]) for w in (.03, .13, .37, .5, .71, .9, .97)]
            if i == 0:
                other = matrix(sides[1], flats[1], lines[1]) if v is not None else np.eye(1)
                off = np.abs(np.einsum('ij,jkc,lk->ilc', matrix(side, flats[0], between), net, other)-np.array([[value(a, b) for b in lines[1]] for a in between])).max(axis=(1, 2))
            else:
                off = np.abs(np.einsum('ij,jkc,lk->ilc', matrix(sides[0], flats[0], lines[0]), net, matrix(side, flats[1], between))-np.array([[value(a, b) for b in between] for a in lines[0]])).max(axis=(0, 2))
            need(np.isfinite(off).all(), 'a surface with numbers that are none')
            finer = [k for k in range(len(side[1])-1) if off[7*k:7*k+7].max() > TIGHT]
            worst = max(worst, off.max())
            for k in reversed(finer):
                side[1].insert(k+1, (side[1][k]+side[1][k+1])/2)
                side[2].insert(k+1, 1)
                bad += 1
        if not bad:
            row = [dict(knots=s[1], times=s[2]) for s in sides]
            return dict(kind='spline', degree=[s[0] for s in sides], u=row[0], **({'v': row[1]} if v is not None else {}), poles=net.tolist())
    raise Open(f'a surface that is {worst:.3g} mm from its spline')
