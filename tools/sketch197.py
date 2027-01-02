"""H-197: a whole sketch of a native part as neutral data, for docs/cad/js/sketcher.js and solver.js.

    python3 -m tools.sketch197 show PART [SKETCH]      every sketch, or one by serial or name, as JSON
    python3 -m tools.sketch197 check PART              outlines, gaps and what could not be said, per sketch
    python3 -m tools.sketch197 spline X,Y X,Y X,Y ...  the curve CATIA draws through these points
    python3 -m tools.sketch197 measure [--write]       the census over the local corpus -> state/h197.json

    sketch(part, serial) -> dict(entities, constraints, plane, cannot, changed, complete, ...)

Entities are those of sketcher.js: point, line, circle, arc, spline, with `construction`, `axis` and `hole`.
Nothing is dropped in silence. `cannot` names each element or constraint the CAD program has no word for,
`changed` what it can hold only with a loss: the link of a projected element to its source, the formula behind
a value, the exact curve of a spline. It reads only, and nothing here ran in CATIA.
"""
import argparse
from collections import Counter, defaultdict, namedtuple
import json
import math
from multiprocessing import Pool
from pathlib import Path
import shutil
import struct
import subprocess
import sys

from tools import rows187
from tools.constraints191 import KINDS, kind_number

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h197.json'
SHORT = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
ERRORS = (rows187.Stop, struct.error, IndexError, KeyError, ValueError)
CLOSE = 1e-3                                    # mm
TAU = 2*math.pi
AXIS, CONSTRUCTION, ROUND, AUTOMATIC, FROM_3D, POSITION = 1, 2, 8, 0x10, 0x40, 0x80        # first byte of MngFlgs
# An early sketch is a row of kind Sketch and names its elements without 2D.
SKETCHES = ('PRTSketch', 'Sketch')
EARLY = {n: '2D'+n for n in ('Point', 'Line', 'Circle', 'Ellipse')}
EARLY.update(Origin='2DAxis_Origin', HDirection='2DAxis_HDirection', VDirection='2DAxis_VDirection')
FIXED = {'2DAxis_Origin': 'O', '2DAxis_HDirection': 'H', '2DAxis_VDirection': 'V'}
DATA_TYPES = {1: 'point', 2: 'line', 20: 'circle', 21: 'ellipse'}
SHAPES = {'2DPoint': 'point', '2DCstPoint': 'point', '2DLine': 'line', '2DCircle': 'circle', '2DEllipse': 'ellipse',
          '2DSplineCurve': 'spline', '2DPolyline': 'polyline'}
FAR = 1e5                                       # a line longer than this has no ends of its own
Row = namedtuple('Row', 'serial kind owner flag model value fields marks links number')
Curve = namedtuple('Curve', 'kind start end numbers')


def many(found):
    return found if isinstance(found, list) else [] if found is None else [found]


# ---------------------------------------------------------------- rows

class Part:
    """The rows of a specification. What a copy does not hold, field or link, is that of its model."""
    def __init__(self, spec):
        self.given = {}                     # curves the specification does not hold, from the stored sketch (tools.drawn248)
        doc = rows187.Spec(spec)
        found, self.unread = [], 0
        for i in range(len(doc.spans)):
            try:
                o, link = doc.row(i)[:2]
            except ERRORS:
                self.unread += 1
                continue
            if not o.get('opaque'):
                found.append((o, link))
        self.take(doc.data, found)

    @classmethod
    def read(cls, raw):
        from tools import profile98
        raw = raw if isinstance(raw, (bytes, bytearray)) else Path(raw).read_bytes()
        specs = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont']
        if len(specs) != 1:
            raise ValueError('not one specification')
        return cls(specs[0])

    @classmethod
    def made(cls, rows):
        """A part from Row tuples, for tests."""
        self = cls.__new__(cls)
        self.unread, self.rows, self.owned, self.given = 0, {r.serial: r for r in rows}, {}, {}
        for r in rows:
            self.owned.setdefault(r.owner, []).append(r.serial)
        return self

    def take(self, b, found):
        self.rows, self.owned = {}, {}
        real = lambda at: struct.unpack_from('<d', b, at+1)[0] if b[at] == 0xe6 else SHORT.get(b[at])
        for o, link in found:
            fields, marks = {}, {}
            for f in o['fields']:
                v = f['value']
                if f['type'] == 7 and f['places'] and f['mode'] != 1:
                    v = [real(at) for at in f['places']]
                    v = v if isinstance(f['value'], list) else v[0]
                fields[f['name']], marks[f['name']] = v, f['marker']
            value = o.get('value')
            if value is None and 'value_at' in o:
                value = SHORT.get(b[o['value_at']])
            number = None
            if 'ftype' in link['spans']:
                number = kind_number(b[slice(*link['spans']['ftype'])])[0]
            self.rows[o['serial']] = Row(o['serial'], o['kind'], link['owner'], o['flag'], link.get('model'), value, fields,
                                         marks, link['links'], number)
            self.owned.setdefault(link['owner'], []).append(o['serial'])

    def kind(self, s):
        """The kind, an early name put the way later releases write it."""
        if not isinstance(s, int) or s not in self.rows:
            return None
        k = self.rows[s].kind
        return EARLY.get(k, k)

    def line_of(self, s):
        """The object and the ones it is a copy of."""
        for _ in range(9):
            if not isinstance(s, int) or s not in self.rows:
                return
            yield self.rows[s]
            s = self.rows[s].model

    def field(self, s, name):
        return next((r.fields[name] for r in self.line_of(s) if r.fields.get(name) is not None), None)

    def link(self, s, name):
        return next((r.links[name] for r in self.line_of(s) if name in r.links), None)

    def number(self, s):
        return next((r.number for r in self.line_of(s) if r.number is not None), None)

    def value(self, s):
        return next((r.value for r in self.line_of(s) if r.value is not None), None)

    def numbers(self, s):
        v = self.field(s, 'DataBloc')
        return v if isinstance(v, list) and None not in v and all(math.isfinite(x) for x in v) else None

    def flags(self, s):
        v = self.field(s, 'MngFlgs')
        return v[0] if v else 0

    def report(self, s):
        v = self.field(s, 'ReportName')
        return v[-1] if isinstance(v, list) and v else None

    def sketches(self):
        return [s for s, r in self.rows.items() if r.kind in SKETCHES and 'AbsoluteAxis' in r.links]

    def find(self, name):
        if isinstance(name, int) or str(name).isdigit():
            return int(name)
        found = [s for s in self.sketches() if self.field(s, 'MMAlias') == name]
        if len(found) != 1:
            raise ValueError(f'{len(found)} sketches of that name')
        return found[0]

    def plane(self, s):
        """(H, V, O) of a sketch in the part, or None."""
        v = self.numbers(self.link(s, 'AbsoluteAxis'))
        return (v[:3], v[3:6], v[6:]) if v and len(v) == 9 else None

    def sets(self, s):
        """What the sketch takes from 3D: each set of projected or cut elements with the elements in it."""
        out = []
        for t in self.owned.get(s, ()):
            if self.rows[t].kind.endswith(('GeometrySet', 'GeomSet')):
                out.append((t, [u for u in many(self.link(t, '_FtrList')) if self.imported(u)]))
        return out

    def imported(self, s):
        k = self.kind(s) or ''
        return 'mported3D' in k or k == 'ImportedGeometry'

    def outside(self, s):
        """A curve of the sketch that holds bounds only: a spline cut loose from its points, and the like."""
        k = self.kind(s) or ''
        return k.startswith('2D') and k not in SHAPES and k not in FIXED and self.field(s, 'DataBloc') is not None

    def shape(self, s):
        k = self.kind(s)
        return DATA_TYPES.get(self.field(s, 'DataType')) if self.imported(s) else SHAPES.get(k)

    def curve(self, s):
        """Kind, start, end and numbers of a curve, as its own row says, or None."""
        if s in self.given:
            return self.given[s]
        kind, v = self.shape(s), self.numbers(s)
        if v is None or kind in (None, 'point'):
            return None
        if kind == 'spline':
            pts = [self.numbers(t) for t in many(self.link(s, '_FtrList')) if self.kind(t) == '2DCstPoint']
            if len(pts) < 2 or any(p is None or len(p) != 2 for p in pts):
                return None
            pts = [tuple(p) for p in pts]
            return Curve(kind, pts[0], pts[-1], pts)
        if kind == 'polyline':
            n = int(v[0])
            if len(v) != 2*n+5 or n < 2:
                return None
            pts = [tuple(v[2+2*i:4+2*i]) for i in range(n)]
            return Curve(kind, pts[0], pts[0] if v[1] else pts[-1], pts)
        if len(v) != {'line': 7, 'circle': 7, 'ellipse': 8}[kind]:
            return None
        return Curve(kind, place(kind, v, v[-3]), place(kind, v, v[-2]), v)


def place(kind, v, t):
    """The point of a line, circle or ellipse at parameter t."""
    if kind == 'line':
        return v[0]+t*v[2], v[1]+t*v[3]
    if kind == 'circle':
        return v[0]+v[3]*math.cos(t+v[2]), v[1]+v[3]*math.sin(t+v[2])
    x, y, c, s = v[3]*math.cos(t), v[4]*math.sin(t), math.cos(v[2]), math.sin(v[2])
    return v[0]+x*c-y*s, v[1]+x*s+y*c


def whole(v):
    """Is a circle or ellipse drawn all the way round?"""
    a = abs(v[-2]-v[-3])
    return a < 1e-9 or abs(a-TAU) < 1e-9


def sweep(v):
    """The angle an arc runs from its start, against the clock where positive."""
    s = v[-1]
    if whole(v):
        return s*TAU
    return s*(((v[-2]-v[-3])*s) % TAU)


# ---------------------------------------------------------------- the spline

def lengths(points):
    """The parameter at each point: the chords added up."""
    u = [0.0]
    for a, b in zip(points, points[1:]):
        u.append(u[-1]+math.dist(a, b))
    return u


def solved(rows, right):
    """Gauss with row choice, two right sides."""
    n = len(rows)
    m = [list(r)+list(q) for r, q in zip(rows, right)]
    for i in range(n):
        p = max(range(i, n), key=lambda j: abs(m[j][i]))
        if abs(m[p][i]) < 1e-14:
            raise ValueError('no single answer')
        m[i], m[p] = m[p], m[i]
        for j in range(i+1, n):
            c = m[j][i]/m[i][i]
            if c:
                m[j] = [x-c*y for x, y in zip(m[j], m[i])]
    out = [None]*n
    for i in reversed(range(n)):
        out[i] = [(m[i][n+k]-sum(m[i][j]*out[j][k] for j in range(i+1, n)))/m[i][i] for k in range(len(right[0]))]
    return out


def jets(points):
    """(parameters, first derivatives, second derivatives) of the curve through the points.

    Degree 5, all derivatives up to the fourth continuous, the third and the fourth zero at both ends: the
    natural spline of degree 5 over the chord lengths. Needs three points or more, two give a line.
    """
    u, n = lengths(points), len(points)
    if n < 2 or any(b-a < 1e-12 for a, b in zip(u, u[1:])):
        raise ValueError('two points of the spline are one')
    size = u[-1]/(n-1)
    if n == 2:
        d = [(b-a)/u[-1] for a, b in zip(*points)]
        return u, [tuple(d)]*2, [(0.0, 0.0)]*2
    h = [(b-a)/size for a, b in zip(u, u[1:])]
    # With unknowns d and s at each point, a piece of length h has as third and fourth derivative at its ends:
    #   f''' (0) = 60 D/h3 - (36 d0 + 24 d1)/h2 - (9 s0 - 3 s1)/h      D = p1 - p0
    #   f''''(0) = -360 D/h4 + (192 d0 + 168 d1)/h3 + (36 s0 - 24 s1)/h2, and mirrored at the far end.
    def third(i, far):
        g, row = h[i], [0.0]*(2*n)
        a, b = (i+1, i) if far else (i, i+1)
        row[2*a], row[2*b] = -36/g**2, -24/g**2
        row[2*a+1], row[2*b+1] = (9/g, -3/g) if far else (-9/g, 3/g)
        return row, [60*(y-x)/g**3 for x, y in zip(points[i], points[i+1])]

    def fourth(i, far):
        g, row, k = h[i], [0.0]*(2*n), -1 if far else 1
        a, b = (i+1, i) if far else (i, i+1)
        row[2*a], row[2*b] = k*192/g**3, k*168/g**3
        row[2*a+1], row[2*b+1] = 36/g**2, -24/g**2
        return row, [-k*360*(y-x)/g**4 for x, y in zip(points[i], points[i+1])]
    rows, right = [], []
    for end in ((0, False), (n-2, True)):
        for make in (third, fourth):
            row, q = make(*end)
            rows.append(row)
            right.append([-x for x in q])
    for i in range(1, n-1):
        for make in (third, fourth):
            (a, q), (b, w) = make(i-1, True), make(i, False)
            rows.append([x-y for x, y in zip(a, b)])
            right.append([y-x for x, y in zip(q, w)])
    found = solved(rows, right)
    return u, [tuple(x/size for x in r) for r in found[::2]], [tuple(x/size**2 for x in r) for r in found[1::2]]


def beziers(points):
    """Six control points for each piece of the spline: what any kernel takes."""
    u, d, s = jets(points)
    out = []
    for i, (p, q) in enumerate(zip(points, points[1:])):
        h = u[i+1]-u[i]
        out.append([tuple(p), tuple(x+h*a/5 for x, a in zip(p, d[i])), tuple(x+2*h*a/5+h*h*c/20 for x, a, c in zip(p, d[i], s[i])),
                    tuple(x-2*h*a/5+h*h*c/20 for x, a, c in zip(q, d[i+1], s[i+1])), tuple(x-h*a/5 for x, a in zip(q, d[i+1])),
                    tuple(q)])
    return out


def along(bezier, t):
    """The point of a piece at t from 0 to 1."""
    while len(bezier) > 1:
        bezier = [tuple(x+(y-x)*t for x, y in zip(a, b)) for a, b in zip(bezier, bezier[1:])]
    return bezier[0]


def drawn(kind, v, n=24):
    """Points along a curve from its start to its end."""
    if kind == 'line':
        return [place(kind, v, v[4]), place(kind, v, v[5])]
    if kind == 'polyline':
        return list(v)
    if kind == 'spline':
        return [along(b, i/8) for b in beziers(v) for i in range(8)]+[v[-1]]
    w = sweep(v)
    return [place(kind, v, v[-3]+w*i/n) for i in range(n+1)]


# ---------------------------------------------------------------- outlines

def chains(ends, tolerance=CLOSE):
    """{curve: (start, end)} -> closed loops, open chains, places where more than two meet, widest gap.

    A chain is [(curve, 1 or -1)], -1 where it is run through from its end to its start."""
    nodes, gap = [], 0.0

    def node(q):
        nonlocal gap
        for i, w in enumerate(nodes):
            d = math.dist(q, w)
            if d < tolerance:
                gap = max(gap, d)
                return i
        nodes.append(q)
        return len(nodes)-1
    at = {t: (node(a), node(b)) for t, (a, b) in ends.items()}
    meet = defaultdict(list)
    for t, (a, b) in at.items():
        meet[a].append((t, 0))
        meet[b].append((t, 1))
    left, loops, open_ = dict.fromkeys(at), [], []
    while left:
        t, z = next(((t, z) for w in meet.values() if len(w) != 2 for t, z in w if t in left), (next(iter(left)), 0))
        chain = []
        while True:
            left.pop(t)
            chain.append((t, -1 if z else 1))
            n = at[t][1-z]
            on = [w for w in meet[n] if w[0] in left]
            if len(meet[n]) != 2 or not on:
                break
            t, z = on[0]
        t, way = chain[0]
        (loops if n == at[t][0 if way == 1 else 1] else open_).append(chain)
    return loops, open_, [nodes[n] for n, w in meet.items() if len(w) > 2], gap


def area(p):
    return sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(p, p[1:]+p[:1]))/2


def inside(q, p):
    c = False
    for (a, b), (u, v) in zip(p, p[1:]+p[:1]):
        if (b > q[1]) != (v > q[1]) and q[0] < (u-a)*(q[1]-b)/(v-b)+a:
            c = not c
    return c


def crossing(p, q):
    """Do two polygons cut each other? A touch does not count."""
    side = lambda a, b, c: (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    box = lambda w: (min(x for x, _ in w), max(x for x, _ in w), min(y for _, y in w), max(y for _, y in w))
    (a, b, c, d), (e, f, g, h) = box(p), box(q)
    if b < e or f < a or d < g or h < c:
        return False
    for i in range(len(p)):
        for j in range(len(q)):
            a, b, c, d = p[i-1], p[i], q[j-1], q[j]
            lim = 1e-4*(math.dist(a, b)+math.dist(c, d))
            w = [side(a, b, c), side(a, b, d), side(c, d, a), side(c, d, b)]
            if w[0]*w[1] < 0 and w[2]*w[3] < 0 and min(map(abs, w)) > lim:
                return True
    return False


def outlines(part, s, leave=()):
    """What the sketch offers a feature: its closed outlines, and how each lies in the others.

    dict(loops=[dict(elements=[(serial, way)], points, area, depth, within, sense)], open, branch, gap, unread).
    `sense` is 1 where the elements say the loop runs against the clock, 0 where they say nothing.
    `leave` holds elements that are passed over."""
    ends, curves, loops, unread = {}, {}, [], []
    for t in profile(part, s):
        if t in leave:
            continue
        c = part.curve(t)
        if c is None:
            unread.append(t)
            continue
        curves[t] = c
        if math.dist(c.start, c.end) < 1e-6 or c.kind in ('circle', 'ellipse') and whole(c.numbers):
            loops.append([(t, 1)])
        else:
            ends[t] = c.start, c.end
    found, open_, branch, gap = chains(ends)
    out = []
    for ring in loops+found:
        points = []
        for t, way in ring:
            p = drawn(curves[t].kind, curves[t].numbers)
            points += (p if way == 1 else p[::-1])[:-1]
        size, said = area(points), set()
        for t, way in ring:
            own, v = part.field(t, 'Sense'), part.numbers(t)
            said.add(0 if own is None else (-1 if own > 9 else own)*(v[-1] if curves[t].kind != 'polyline' else v[-1])*way)
        sense = said.pop() if len(said) == 1 else None
        out.append(dict(elements=ring, points=points, area=abs(size), sense=None if sense is None else int(math.copysign(sense, size*sense)
                   if sense else 0)))
    for o in out:
        above = [i for i, q in enumerate(out) if q is not o and q['area'] > o['area'] and inside(o['points'][0], q['points'])]
        o['depth'], o['within'] = len(above), min(above, key=lambda i: out[i]['area'], default=None)
    return dict(loops=out, open=open_, branch=branch, gap=gap, unread=unread)


def profile(part, s):
    """The elements that take part in an outline: every curve that is neither construction nor axis."""
    out = [t for t in part.owned.get(s, ()) if part.kind(t) in SHAPES and SHAPES[part.kind(t)] != 'point'
           or part.outside(t)]
    out += [u for _, held in part.sets(s) for u in held if part.field(u, 'DataType') != 1]
    return [t for t in out if not part.flags(t) & (AXIS | CONSTRUCTION)]


def taken(part, domain):
    """The sketch elements a domain of a MultiPad names: the one that was picked and all it grew to."""
    out = []
    for w in many(part.link(part.link(domain, 'Profile'), 'ProfileList')):
        if part.kind(w) != 'FeatureWIREREDGE':
            return None
        for b in [part.link(w, 'Label')]+many(part.link(part.link(w, 'SuperBRep'), 'Inits')):
            at = part.link(b, '_Support')
            label, makers = part.field(at, '_Label'), many(part.link(at, '_SpecList'))
            label = label.decode('latin1') if isinstance(label, bytes) else label
            if not label or not label.startswith('2(E,') or not label.endswith(')') or len(makers) != 1:
                return None
            out.append((makers[0], label[4:-1]))
    return out


# ---------------------------------------------------------------- the neutral sketch

class Reading:
    def __init__(self, part, s):
        self.part, self.s = part, s
        self.entities, self.constraints, self.cannot, self.changed = [], [], [], []
        self.id, self.at, self.native, self.taken = {}, {}, {}, set()

    def leave(self, s, why, **more):
        self.cannot.append(dict(serial=s, kind=self.part.rows[s].kind, why=why, **more))

    def lose(self, s, why, **more):
        self.changed.append(dict(serial=s, kind=self.part.rows[s].kind, why=why, **more))

    def add(self, s, kind, suffix='', **more):
        e = dict(id=f'{kind[0] if kind != "circle" else "c"}{s}{suffix}', type=kind, **more)
        self.entities.append(e)
        if not suffix:
            self.id[s], self.native[e['id']] = e['id'], s
        self.at[e['id']] = e
        return e

    def tie(self, kind, refs, s=None, value=None, **more):
        c = dict(id=f'k{s}' if s else f'x{len(self.constraints)}', type=kind, refs=refs)
        if value is not None:
            c['value'] = value
        while c['id'] in self.taken:
            c['id'] += 'b'
        self.taken.add(c['id'])
        if s:
            self.native[c['id']] = s
        self.constraints.append({**c, **more})

    def marks(self, s):
        f, out = self.part.flags(s), {}
        point = self.part.shape(s) == 'point'
        if f & AXIS and self.part.shape(s) == 'line':
            out['axis'] = True
        elif f & CONSTRUCTION:
            out['construction'] = True
        if point and f & POSITION:
            out['hole'] = True
        if self.part.report(s) is not None:
            out['report'] = self.part.report(s)
        return out

    def point(self, s):
        """The id of a point row. The origin gets a point of its own, tied to it: an outline cannot use O."""
        part = self.part
        if part.kind(s) in FIXED:
            return self.minted(s, (0.0, 0.0), 'o', 'O') if part.kind(s) == '2DAxis_Origin' else None
        if s in self.id:
            return self.id[s]
        v = part.numbers(s)
        if part.shape(s) != 'point' or not v or len(v) != 2:
            return None
        return self.add(s, 'point', x=v[0], y=v[1], **self.marks(s))['id']

    def minted(self, s, q, suffix, tied=None):
        i = f'p{s}{suffix}'
        if i not in self.at:
            self.add(s, 'point', suffix, x=q[0], y=q[1], minted=True)
            if tied:
                self.tie('coincident', [i, tied], minted=True)
        return i

    def end(self, s, name, q, suffix):
        """The point a curve names at one of its ends, or one made for it. The two have to lie together."""
        t = self.part.link(s, name)
        i = self.point(t) if isinstance(t, int) else None
        if i is None:
            return self.minted(s, q, suffix)
        d = math.dist(q, (self.at[i]['x'], self.at[i]['y']))
        if d > CLOSE:
            self.lose(s, f'{name} is {d:.3g} mm off the curve')
        return i

    def element(self, s, **more):
        part, kind = self.part, self.part.shape(s)
        if kind == 'point':
            if self.point(s) is None:
                self.leave(s, 'a point without numbers')
            return
        if part.outside(s) or kind is None:
            self.leave(s, 'a curve whose shape is not in the specification', element='curve', report=part.report(s),
                       data_type=part.field(s, 'DataType'), ends=[part.numbers(part.link(s, n)) if isinstance(part.link(s, n), int)
                                                                 else None for n in ('StartPoint', 'EndPoint')])
            return
        c = part.curve(s)
        if c is None:
            self.leave(s, 'an element without numbers', element=kind)
            return
        v = c.numbers
        more.update(self.marks(s))
        if kind == 'ellipse':
            self.leave(s, 'the CAD program has no ellipse', element='ellipse', c=[v[0], v[1]], r1=v[3], r2=v[4], turn=v[2], start=v[5],
                       sweep=sweep(v), **more)
        elif kind == 'polyline':
            self.leave(s, 'the CAD program has no polyline', element='polyline', points=c.numbers, **more)
        elif kind == 'line':
            if abs(v[5]-v[4]) > FAR:            # the trace of a plane: give it ends near the drawing
                half = self.reach()
                mid = -(v[0]*v[2]+v[1]*v[3])
                v = v[:4]+[mid-half, mid+half, 1.0]
                more['unbounded'] = True
                a, b = (self.minted(s, place('line', v, v[i]), w) for i, w in ((4, 'a'), (5, 'b')))
            else:
                a, b = self.end(s, 'StartPoint', c.start, 'a'), self.end(s, 'EndPoint', c.end, 'b')
            self.add(s, 'line', p1=a, p2=b, **more)
        elif kind == 'circle':
            t = part.link(s, 'Center')
            m = self.point(t) if isinstance(t, int) else None
            if m is not None and math.dist((self.at[m]['x'], self.at[m]['y']), v[:2]) > CLOSE:
                self.lose(s, 'the point named as the centre is not there')
                m = None
            m = m or self.minted(s, v[:2], 'm')
            if whole(v):
                self.add(s, 'circle', c=m, r=v[3], **more)
            else:
                a, b = self.end(s, 'StartPoint', c.start, 'a'), self.end(s, 'EndPoint', c.end, 'b')
                if sweep(v) < 0:                # the CAD program runs every arc against the clock
                    a, b = b, a
                self.add(s, 'arc', c=m, p1=a, p2=b, **more)
        elif kind == 'spline':
            held = [self.point(t) for t in many(part.link(s, '_FtrList'))]
            self.add(s, 'spline', pts=held, degree=5, beziers=beziers(v), **more)
            self.lose(s, 'the CAD program draws another curve through these points', element='spline')

    def reach(self):
        if not hasattr(self, '_reach'):
            size = [10.0]
            for t in self.part.owned.get(self.s, ()):
                v = self.part.numbers(t)
                if v and self.part.shape(t) in ('point', 'circle'):
                    size += [abs(v[0]), abs(v[1])]
            self._reach = 1.2*max(size)
        return self._reach

    # constraints

    def refs(self, s):
        """[(id, sort, serial)] of the operands, sort P, L, C, E, S or ?, or None."""
        out = []
        for t in many(self.part.link(s, 'elts')):
            k = self.part.kind(t)
            if k in FIXED:
                out.append((FIXED[k], 'P' if k == '2DAxis_Origin' else 'L', t))
                continue
            sort = {'point': 'P', 'line': 'L', 'circle': 'C', 'ellipse': 'E', 'spline': 'S'}.get(self.part.shape(t), '?')
            if sort == 'P' and t not in self.id:
                self.point(t)
            out.append((self.id.get(t), sort, t))
        return out

    def dimension(self, s):
        """(value, reference, formula)"""
        part = self.part
        mode = part.field(s, 'mode_integer')
        if mode is None:
            mode = part.value(part.link(s, 'mode'))
        held = many(part.link(s, 'values'))
        value = part.value(held[0]) if held else None
        by = part.link(held[0], 'Valby') if held else None
        return value, mode == 2, by is not None and mode != 2

    def constraint(self, s):
        part, e = self.part, self.refs(s)
        name = KINDS.get(part.number(s))
        sorts = ''.join(k for _, k, _ in e)
        if part.field(s, 'activity_boolean') == 0:
            return self.leave(s, 'a constraint that is switched off', constraint=name)
        if name is None:
            return self.leave(s, 'a constraint of a kind not read')
        if not e or any(i is None for i, _, _ in e):
            lost = sorted({self.part.rows[t].kind if t in self.part.rows else 'nothing' for i, _, t in e if i is None})
            return self.leave(s, 'it names an element that could not be given', constraint=name, names=lost)
        r = [i for i, _, _ in e]
        value, reference, formula = self.dimension(s)
        more = dict(s=s, **({'reference': True} if reference else {}))
        no = lambda why=None: self.leave(s, why or f'the CAD program has no {name} of these elements', constraint=name, operands=sorts,
                                         refs=r, **({'value': value} if value is not None else {}))
        dim = lambda kind, refs, v: self.tie(kind, refs, value=v, **more) if v > 1e-9 or kind == 'angle' else (
            self.tie('coincident', refs, **more) if sorts in ('PP', 'PL', 'LP') else no('a dimension of zero'))

        def one_line():
            '''Two lines on one another: both ends of a drawn one lie on the other.'''
            a, b = r if r[0] not in ('H', 'V') else r[::-1]
            return [self.tie('coincident', [self.at[a][p], b], **more) for p in ('p1', 'p2')]
        if name in ('distance', 'length', 'radius', 'angle'):
            if value is None:
                return no('a dimension without its value')
            if formula:
                self.lose(s, 'the value comes from a relation of the part', constraint=name)
        if name == 'coincidence':
            if sorts in ('PP', 'PL', 'LP', 'PC', 'CP'):
                return self.tie('coincident', r, **more)
            if sorts == 'CC':
                self.tie('concentric', r, **more)
                return self.tie('equal', r, **more)
            if sorts == 'LL' and not set(r) <= {'H', 'V'}:
                return one_line()
        elif name in ('horizontal', 'vertical') and sorts[:1] == 'L':
            return self.tie(name, r[:1], **more)
        elif name in ('parallel', 'perpendicular') and sorts == 'LL':
            return self.tie(name, r, **more)
        elif name == 'tangency' and sorts in ('CL', 'LC', 'CC'):
            return self.tie('tangent', r, **more)
        elif name == 'concentricity' and sorts in ('PC', 'CP', 'CC'):
            return self.tie('concentric', r, **more)
        elif name == 'midpoint' and sorts in ('PL', 'LP') and not {'H', 'V'} & set(r):
            return self.tie('midpoint', r if sorts == 'PL' else r[::-1], **more)
        elif name == 'symmetry' and sorts == 'PPL':
            return self.tie('symmetric', r, **more)
        elif name == 'symmetry' and sorts == 'CCL':
            self.tie('symmetric', [self.at[r[0]]['c'], self.at[r[1]]['c'], r[2]], **more)
            return self.tie('equal', r[:2], **more)
        elif name == 'fixed' and len(r) == 1:
            return self.tie('fix', r, **more)
        elif name == 'equality' and sorts in ('LL', 'CC'):
            return self.tie('equal', r, **more)
        elif name == 'length' and sorts == 'L':
            return dim('length', r, abs(value))
        elif name == 'radius' and sorts == 'C':
            wide = part.value(part.link(s, 'CstAttr_Dimension')) == 1
            return dim('diameter' if wide else 'radius', r, value*(2 if wide else 1))
        elif name == 'angle' and sorts == 'LL':
            a = value % 360
            return dim('angle', r, 360-a if a > 180 else a)
        elif name == 'distance' and sorts in ('PP', 'PL', 'LP'):
            return dim('distance', r, abs(value))
        elif name == 'distance' and sorts == 'LL':
            if abs(value) < 1e-9 and not set(r) <= {'H', 'V'}:
                return one_line()
            self.tie('parallel', r, **more)
            return dim('distance', r, abs(value))
        elif name == 'distance' and sorts == 'PPL' and r[2] in 'HV':
            if abs(value) < 1e-9:               # no distance along H: one above the other
                return self.tie('vertical' if r[2] == 'H' else 'horizontal', r[:2], **more)
            return dim('distanceX' if r[2] == 'H' else 'distanceY', r[:2], abs(value))
        elif name == 'distance' and len(sorts) == 2 and 'C' in sorts:
            p = [part.numbers(t) for _, _, t in e]
            i = sorts.index('L') if 'L' in sorts else None
            p = [v or [0.0, 0.0] if k != 'L' else v for v, (_, k, _) in zip(p, e)]
            if i is None:
                d = math.dist(p[0][:2], p[1][:2])
            else:
                l, c = p[i] or [0, 0, *((1, 0) if r[i] == 'H' else (0, 1))], p[1-i]
                d = abs((c[0]-l[0])*l[3]-(c[1]-l[1])*l[2])
            if abs(d-abs(value)) < CLOSE:
                return dim('distance', r, abs(value))
            return no('a distance to the edge of a circle')
        return no()


def sketch(part, serial):
    """A sketch as entities and constraints of the CAD program, and a list of everything it has no word for."""
    part = part if isinstance(part, Part) else Part.read(part)
    s = part.find(serial)
    if s not in part.sketches():
        raise ValueError('not a sketch')
    r, drawn_from = Reading(part, s), []
    own = part.owned.get(s, ())
    for t in own:                                   # points first: curves name them
        if part.kind(t) in ('2DPoint', '2DCstPoint'):
            r.element(t)
    for t, held in part.sets(s):
        source = part.link(t, 'ImportedGeometry')
        source = source[0] if isinstance(source, tuple) else source
        kind, k = part.rows[t].kind, part.rows[source].kind if source in part.rows else None
        how = 'intersect' if 'ntersect' in kind else 'silhouette' if 'ilhouette' in kind else 'offset' if 'Offset' in kind else 'project'
        before = len(r.entities)
        for u in held:
            r.element(u, source=source)
        made = r.entities[before:]
        if not held:
            r.leave(t, 'a set from 3D without an element', operation=how)
            continue
        drawn_from.append(dict(set=t, operation=how, source=source, source_kind=k, elements=held))
        r.lose(t, f'the link to 3D: {how}', source=source, source_kind=k)
        for e in made:                              # 3D holds these: nothing in the sketch may move them
            if e['type'] == 'point' or e['type'] == 'circle':
                r.tie('fix', [e['id']], minted=True)
    for t in own:
        if part.kind(t) in SHAPES and part.kind(t) not in ('2DPoint', '2DCstPoint') or part.outside(t):
            r.element(t)
    for t in own:
        if part.kind(t) == 'ConstraintDYS':
            r.constraint(t)
        elif part.kind(t) in ('2DOutput', '2DOutputProfile'):
            r.leave(t, 'an output of the sketch', names=many(part.link(t, 'OutputGeometry') or part.link(t, 'InputGeoms')),
                    label=part.field(t, 'MMAlias'))
        elif part.kind(t) == '2DFixTogether':
            r.leave(t, 'a group of elements held together', names=many(part.link(t, 'elts')))
        elif part.kind(t) == '2DDatum':
            r.leave(t, 'the sketch comes from another document')
        elif part.kind(t) not in ('SolveManager', 'SketchSupport', 'MFiconsPlug', 'OutputManager', 'FeatureFSUR', 'FeatureRSUR',
                                  'LENGTH', *SHAPES) and not part.outside(t) and not part.rows[t].kind.endswith(('GeometrySet', 'GeomSet')):
            r.leave(t, 'a row of a kind not met in a sketch')
    line = part.link(s, 'CurrentCenterLine')
    if line in r.id:
        r.at[r.id[line]]['axis'] = True
    plane = part.plane(s)
    held = {x['serial'] for x in r.cannot}
    curves = [x for x in r.cannot if 'element' in x or x['kind'] in SHAPES]
    return dict(
        serial=s, name=part.field(s, 'MMAlias'), plane=dict(zip('hvo', plane)) if plane else None,
        entities=r.entities, constraints=r.constraints, cannot=r.cannot, changed=r.changed, native=r.native, from3d=drawn_from,
        complete=dict(elements=not curves and not any(x['why'].startswith('a set from') for x in r.cannot),
                      constraints=not any(part.kind(t) == 'ConstraintDYS' for t in held),
                      everything=not r.cannot, without_loss=not r.cannot and not r.changed))


# ---------------------------------------------------------------- projected elements against what they come from

def minus(a, b):
    return [x-y for x, y in zip(a, b)]


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


def lift(plane, q):
    return [plane[2][i]+q[0]*plane[0][i]+q[1]*plane[1][i] for i in range(3)]


def spread(part, s, t):
    """The surface a line or circle of a sketch sweeps along the normal of the sketch."""
    plane, v = part.plane(s), part.numbers(t)
    if not plane or not v:
        return None
    n = cross(plane[0], plane[1])
    if part.shape(t) == 'line':
        return 'plane', cross([v[2]*plane[0][i]+v[3]*plane[1][i] for i in range(3)], n), lift(plane, v[:2])
    return ('round', lift(plane, v[:2]), n, v[3]) if part.shape(t) == 'circle' else None


def numbered(part, s, key):
    """The element of a sketch with this report number, one from 3D included."""
    for t in list(part.owned.get(s, ()))+[u for _, held in part.sets(s) for u in held]:
        if str(part.report(t)) == str(key) and part.shape(t) != 'point':
            return t


def surfaces(part, selection):
    """The surfaces a selection row names, as far as sketches and lengths give them: sides and ends of a Pad or
    Pocket, an element of a sketch. None where one is anything else."""
    from tools import names190

    def tree(at):
        return names190.parse(part.field(at, '_Label'), many(part.link(at, '_SpecList')))

    def face(t):
        if t[0] != 'E' or part.kind(t[1]) not in ('Pad', 'Pocket'):
            return None
        f, held = t[1], many(part.link(part.link(t[1], 'Profile'), 'ProfileList'))
        if len(held) != 1 or part.kind(held[0]) not in SKETCHES or part.plane(held[0]) is None:
            return None
        if t[2] == '0' and len(t) == 4 and t[3][1] == held[0]:
            return spread(part, held[0], numbered(part, held[0], t[3][2]))
        if t[2] not in ('1', '2') or len(t) != 3:
            return None
        limit = part.link(f, 'StartLimit' if t[2] == '1' else 'EndLimit')
        size = part.value(part.link(limit, 'Length'))
        if part.value(part.link(limit, 'Type')) != 0 or size is None:
            return None
        plane = part.plane(held[0])
        n = cross(plane[0], plane[1])
        size *= (-1 if part.field(part.link(f, 'Direction'), 'Rev') else 1)*(1 if t[2] == '2' else -1)
        return 'plane', n, [o+size*x for o, x in zip(plane[2], n)]
    label = part.link(selection, 'Label')
    try:
        if part.kind(label) == 'BrpRsur':
            found = [face(tree(part.link(label, '_Support')))]
        elif part.kind(label) == 'BrpIRedge':
            sides = many(part.link(label, '_Supports')) or [part.link(label, n) for n in ('_LeftSupport', '_RightSupport')]
            found = [face(tree(part.link(x, '_Support'))) for x in sides]
        elif part.kind(label) == 'BrpWire':
            t = tree(part.link(label, '_Support'))
            plane = part.plane(t[1]) if part.kind(t[1]) in SKETCHES else None
            found = [('plane', cross(plane[0], plane[1]), plane[2]), spread(part, t[1], numbered(part, t[1], t[2]))] if plane else [None]
        else:
            return None
    except (ValueError, TypeError, AttributeError, IndexError, KeyError):
        return None
    return found if found and None not in found else None


def hits(surface, q, n):
    """Every t for which q + t n lies on the surface. None: all of them."""
    if surface[0] == 'plane':
        a, b = dot(surface[1], n), dot(surface[1], minus(surface[2], q))
        return [b/a] if abs(a) > 1e-9 else None if abs(b) < CLOSE else []
    _, c, d, r = surface
    w, m = minus(q, c), n
    w, m = minus(w, [dot(w, d)*x for x in d]), minus(m, [dot(m, d)*x for x in d])
    a, b, k = dot(m, m), 2*dot(w, m), dot(w, w)-r*r
    if a < 1e-12:
        return None if abs(math.sqrt(dot(w, w))-r) < CLOSE else []
    e = b*b-4*a*k
    if e < -1e-3*max(1, b*b):
        return []
    e = math.sqrt(max(e, 0))
    return [(-b+e)/2/a, (-b-e)/2/a]


def on_source(part, s, element, found, cut=False):
    """Does an element taken from 3D lie on the surfaces its source has, seen along the normal of the sketch?"""
    plane, v, kind = part.plane(s), part.numbers(element), part.shape(element)
    if not plane or v is None or kind is None:
        return None
    n = cross(plane[0], plane[1])
    for q in [v] if kind == 'point' else drawn(kind, v, 8):
        at = [hits(w, lift(plane, q), n) for w in found]
        if [] in at:
            return False
        at = [w for w in at if w is not None]
        if cut and any(min(map(abs, w)) > CLOSE for w in at):
            return False
        if len(at) > 1 and not any(all(any(abs(x-y) < 2*CLOSE for y in w) for w in at[1:]) for x in at[0]):
            return False
    return True


# ---------------------------------------------------------------- a second program: the one that has to use it

CAD = """
import { Solver } from '%(js)s/solver.js';
import { table, curve, chains } from '%(js)s/profile.js';
let text = ''; for await (const x of process.stdin) text += x;
const out = JSON.parse(text).map(s => {
  const r = { bad: [], off: [], loops: 0, open: 0, branch: 0, error: null };
  try {
    const t = table(s), c = s.entities.filter(e => e.type !== 'point' && !e.construction && !e.axis).map(e => curve(e, t)).filter(Boolean);
    const q = chains(c); r.loops = q.loops.length; r.open = q.open.length; r.branch = q.branch.length;
    const v = new Solver(s, x => x);
    for (const [id, why] of Object.entries(v.bad)) r.bad.push([id, why]);
    r.rows = v.rows.length;
    for (const w of v.rows) if (w.id) { const m = Math.max(...w.f(v.x).map(Math.abs)); if (!(m < %(close)g)) r.off.push([w.id, m]); }
  } catch (e) { r.error = String(e.message); }
  return r;
});
process.stdout.write(JSON.stringify(out));
"""


def cad(sketches, close=CLOSE):
    """What docs/cad/js itself makes of neutral sketches: outlines it finds, constraints it refuses, constraints
    the drawing misses. None without node."""
    node = shutil.which('node')
    if node is None:
        return None
    script = CAD % dict(js=(ROOT/'docs/cad/js').as_uri(), close=close)
    run = subprocess.run([node, '--input-type=module', '-e', script], input=json.dumps(sketches), capture_output=True, text=True)
    if run.returncode:
        raise RuntimeError(run.stderr[-400:])
    return json.loads(run.stdout)


# ---------------------------------------------------------------- the census

def leaving(kind, v, far):
    """The direction a line or arc leaves its start, or its end, along itself."""
    if kind == 'line':
        g = 1 if v[5] > v[4] else -1
        return tuple((-g if far else g)*x for x in v[2:4])
    t, g = (v[5] if far else v[4])+v[2], -v[6] if far else v[6]
    return -math.sin(t)*g, math.cos(t)*g


def facts(part):
    """[(question, answer)] of one part, and its neutral sketches."""
    out, made = [], []
    say = lambda *q: out.append(q)
    use = defaultdict(set)
    for s, r in part.rows.items():
        if r.kind == 'Profile':
            held = many(r.links.get('ProfileList'))
            for t in held:
                if part.kind(t) in SKETCHES:
                    use[t].add((part.kind(r.owner), r.owner))
            if part.kind(r.owner) in ('Pad', 'Pocket', 'Shaft', 'Groove', 'Rib', 'Slot'):
                say('a feature takes', part.kind(r.owner), 'a whole sketch' if len(held) == 1 and part.kind(held[0]) in SKETCHES else
                    'one other object' if len(held) == 1 else 'several')
        if r.kind == 'Hole':
            at, form = part.link(s, 'Sketch'), part.link(s, 'Profile')
            if part.kind(at) in SKETCHES:
                p = [t for t in part.owned.get(at, ()) if part.kind(t) == '2DPoint']
                marked = [t for t in p if part.flags(t) & POSITION]
                say('hole: points marked 80 in its sketch', len(marked))
                plane, own = part.plane(at), part.plane(form) if part.kind(form) in SKETCHES else None
                if len(marked) == 1 and plane and own and part.numbers(marked[0]):
                    d = math.dist(lift(plane, part.numbers(marked[0])), own[2])
                    say('hole: the marked point is the origin of the hole section', d < CLOSE)
        if r.kind == 'MultiPad' and part.kind(part.link(s, 'Profile')) in SKETCHES:
            sk = part.link(s, 'Profile')
            o = outlines(part, sk)
            if o['branch'] or o['unread']:
                say('MultiPad', 'outlines not read')
                continue
            regions = [{t for t, _ in l['elements']} | {t for q in o['loops'] if q['within'] == i for t, _ in q['elements']}
                       for i, l in enumerate(o['loops'])]
            domains = many(part.link(s, 'DomainList'))
            say('MultiPad: as many domains as outlines', len(domains) == len(regions))
            for d in domains:
                names = taken(part, d)
                e = {numbered(part, sk, n) for m, n in names or ()}
                say('MultiPad: a domain is one outline and those next inside', e in regions if names and None not in e else 'not read')
    for s, r in part.rows.items():
        kind = SHAPES.get(part.kind(s)) or part.imported(s) and 'from 3D'
        if not kind:
            continue
        if r.fields.get('DataBloc') is None:
            say('no numbers of its own', 'it is a copy, and its model has them' if r.model is not None and part.numbers(s) else
                'a shape outside the specification' if part.field(s, 'DataType') not in DATA_TYPES else 'none')
        c, v = part.curve(s), part.numbers(s)
        if c is None or c.kind in ('spline', 'polyline'):
            if c and c.kind == 'spline':
                say('spline: last bound is the sum of the chords', abs(lengths(c.numbers)[-1]-v[1]) < 1e-9*max(1, v[1]) and v[0] == 0)
            if c is None:
                continue
        ends = [part.numbers(part.link(s, n)) if part.kind(part.link(s, n)) != '2DAxis_Origin' else [0, 0] for n in ('StartPoint', 'EndPoint')]
        if None not in ends:
            say('start and end points', part.kind(s), all(math.dist(p, q) < CLOSE for p, q in zip(ends, (c.start, c.end))))
        m = part.link(s, 'Center')
        m = [0, 0] if part.kind(m) == '2DAxis_Origin' else part.numbers(m)
        if m and c.kind in ('circle', 'ellipse'):
            say('centre point', part.kind(s), math.dist(m, v[:2]) < CLOSE)
        if c.kind in ('circle', 'ellipse', 'line'):
            say('bounds', part.kind(s) if kind != 'from 3D' else 'from 3D', 'whole' if c.kind != 'line' and whole(v) else 'part',
                'sense %d, %s' % (v[-1], 'rising' if v[-2] > v[-3] else 'falling'))
    for s in part.sketches():
        for t in part.owned.get(s, ()):
            if part.number(t) != 0x24 or part.kind(t) != 'ConstraintDYS':
                continue
            e = [x for x in many(part.link(t, 'elts')) if part.shape(x) in ('line', 'circle') and part.numbers(x)]
            if len(e) != 2 or Counter(map(part.shape, e))['circle'] != 1:
                continue
            c = [part.curve(x) for x in e]
            for i, j in ((0, 0), (0, 1), (1, 0), (1, 1)):
                if math.dist(c[0][1+i], c[1][1+j]) < 1e-4:
                    a, b = leaving(c[0].kind, c[0].numbers, i), leaving(c[1].kind, c[1].numbers, j)
                    w = a[0]*b[0]+a[1]*b[1]
                    say('a tangent arc runs on smoothly', c[[x.kind for x in c].index('circle')].numbers[-1],
                        w < -.99 if abs(w) > .99 else 'neither')
                    break
        for t in part.owned.get(s, ()):
            say('a row in a sketch', part.rows[t].kind)
        taken_in = part.sets(s)
        from_3d = [u for _, held in taken_in for u in held]
        marks_ = [x for t in list(part.owned.get(s, ()))+from_3d+[c for t in part.owned.get(s, ()) if part.kind(t) == '2DSplineCurve'
                                                               for c in many(part.link(t, '_FtrList'))]
                  for x in part.field(t, 'ReportName') or ()]
        if marks_:
            say('no report number twice in a sketch', len(marks_) == len(set(marks_)))
            say('LastReportName is the highest report number', part.field(s, 'LastReportName') == max(marks_))
        for t in profile(part, s):
            say('an element of an outline has a report number', part.report(t) is not None)
        if taken_in:
            say('ImportedGeometries of the solver are the sets', set(many(part.link(part.link(s, 'SolveManager'), 'ImportedGeometries')))
                == {t for t, _ in taken_in})
        o = outlines(part, s)
        for l in o['loops']:
            say('a loop by Sense', 'outer' if l['depth'] % 2 == 0 else 'inner', {1: 'against the clock', -1: 'with the clock', 0: 'not said',
                                                                                 None: 'its elements disagree'}[l['sense']])
        if o['loops'] or o['open']:
            say('widest gap where curves meet', '0' if o['gap'] == 0 else '<1e-9' if o['gap'] < 1e-9 else '<1e-6' if o['gap'] < 1e-6 else
                '<1e-5' if o['gap'] < 1e-5 else '<1e-3')
        loops = o['loops']
        for f, k in use.get(s, ()):
            if f not in ('Pad', 'Pocket', 'Shaft', 'Groove'):
                continue
            state = 'a curve not read' if o['unread'] else 'more than two meet' if o['branch'] else 'open' if o['open'] else \
                'closed' if loops else 'empty'
            say('the outlines of a feature', f, state)
            everything = [t for t in part.owned.get(s, ()) if part.shape(t) not in (None, 'point')]+[
                u for _, held in part.sets(s) for u in held if part.shape(u) != 'point']
            c = {t: part.curve(t) for t in everything}
            if None not in c.values() and state == 'closed':
                _, q, b, _ = chains({t: (w.start, w.end) for t, w in c.items() if math.dist(w.start, w.end) > 1e-6})
                say('the same with construction and axis taken in', f, 'open or branched' if q or b else 'closed')
            if state == 'closed':
                say('outlines in the sketch of a feature', f, min(len(loops), 5), 'deepest %d' % max(l['depth'] for l in loops))
                if 1 < len(loops) < 60 and sum(len(l['points']) for l in loops) < 4000:
                    say('two outlines cross', f, any(crossing(a['points'], b['points']) for i, a in enumerate(loops) for b in loops[:i]))
            if state == 'open' and f in ('Shaft', 'Groove'):
                axis = next((t for t in everything if part.flags(t) & AXIS), None)
                v = part.numbers(axis) if axis else None
                if v and not o['loops']:
                    off = lambda q: abs((q[0]-v[0])*v[3]-(q[1]-v[1])*v[2])
                    tips = [(part.curve(ch[0][0])[1 if ch[0][1] == 1 else 2], part.curve(ch[-1][0])[2 if ch[-1][1] == 1 else 1]) for ch in o['open']]
                    say('an open outline of a turned feature ends on its axis', all(off(q) < CLOSE for w in tips for q in w))
        for t in part.owned.get(s, ()):
            f = part.field(t, 'MngFlgs')
            if part.kind(t) in SHAPES and f:
                say('first byte of MngFlgs', SHAPES[part.kind(t)], f[:1].hex())
            if part.kind(t) == '2DCircle' and not whole(part.numbers(t) or [0, 0, 0]):
                n = sum(1 for c in part.owned[s] if part.number(c) == 0x24 and t in many(part.link(c, 'elts')))
                say('arc', 'flag 08' if part.flags(t) & ROUND else 'without', 'tangent at two places' if n == 2 else 'else')
        line = part.link(s, 'CurrentCenterLine')
        if part.shape(line) == 'line':
            say('CurrentCenterLine has flag 01', bool(part.flags(line) & AXIS))
        for t, held in part.sets(s):
            k = part.rows[t].kind
            source = part.link(t, 'ImportedGeometry')
            say('taken from 3D', k, part.kind(source) or 'nothing named')
            found = surfaces(part, source) if 'ffset' not in k and 'ilhou' not in k else None
            for u in held:
                say('DataType', part.field(u, 'DataType'), len(part.field(u, 'DataBloc') or ()), part.kind(source))
                f = part.flags(u)
                say('flags from 3D', 'in the outline' if not f & CONSTRUCTION else 'helps only', '%02x' % f,
                    'has a report number' if part.report(u) is not None else 'has none')
            if found and not (part.kind(source) in ('FeatureFSUR', 'FeatureRSUR') and 'ntersect' not in k):
                for u in held:
                    say('lies on its source', part.kind(source), on_source(part, s, u, found, 'ntersect' in k))
                    for w, other in part.sets(s):       # a control: another element against this source
                        if w != t and other:
                            say('another element lies on this source', part.kind(source), on_source(part, s, other[0], found, 'ntersect' in k))
                            break
        made.append(sketch(part, s))
    return out, made


def _facts(key):
    from tools import corpus187
    try:
        part = Part(corpus187.spec(key))
    except ERRORS:
        return key, None, [], []
    out, made = facts(part)
    short = []
    for r in made:
        p = {'why': sorted({(c['why'], c.get('constraint') or c.get('element') or c['kind'], c.get('operands', '')) for c in r['cannot']}),
             'loss': sorted({c['why'].split(':')[0] if 'off the curve' not in c['why'] else 'an end point off its curve' for c in r['changed']}),
             'complete': r['complete'], 'empty': not r['entities']}
        short.append(p)
    return key, part.unread, Counter(out), list(zip(short, made))


class Table:
    def __init__(self):
        self.rows = defaultdict(lambda: [0, set(), set(), 0])

    def add(self, name, who, n=1):
        r = self.rows[name]
        r[0] += n
        r[1].add(who['design_number'])
        r[2].add(who['producer'])
        r[3] += n*(who['producer'] % 2 == 0)

    def plain(self):
        """A kind, field or form that fewer than three producers have is counted without its name."""
        names = {'taken from 3D', 'DataType', 'first byte of MngFlgs', 'bounds', 'start and end points', 'centre point', 'no word for',
                 'the only thing missing', 'flags from 3D', 'a row in a sketch', 'a sketch field', 'lies on its source', 'another element lies on this source', 'a feature takes'}
        out = defaultdict(dict)
        for name, (n, d, p, even) in sorted(self.rows.items(), key=lambda kv: -kv[1][0]):
            words = [str(x) for x in name]
            rare = len(p) < 3 and words[0] in names
            if rare:
                words = [words[0], 'rare, fewer than three producers'+(', '+words[-1] if words[-1] in ('True', 'False') else '')]
            at = out[words[0]].setdefault(' | '.join(words[1:]), dict(rows=0, designs=0, producers=0, rows_even_producers=0))
            if rare:
                at['rows'] += n
                at['designs'], at['producers'] = max(at['designs'], len(d)), max(at['producers'], len(p))
            else:
                at.update(rows=n, designs=len(d), producers=len(p), rows_even_producers=even)
        return dict(out)


def measure(processes=2):
    """Rules: one save per design. Completeness: that, and every save."""
    from tools import corpus187
    from tools.recipes194 import last_saves
    held = corpus187.parts()
    last = last_saves(held)
    rules, whole_, every = Table(), Table(), Counter()
    size, unread, neutral = Counter(), 0, []
    with Pool(processes) as pool:
        for key, bad, found, made in pool.imap_unordered(_facts, sorted(held), chunksize=8):
            who = held[key]
            if bad is None:
                size['parts not read'] += 1
                continue
            size['parts'] += 1
            for p, _ in made:
                every['sketches'] += 1
                for name, ok in p['complete'].items():
                    every[name] += ok
            if key not in last:
                continue
            size['designs'] += 1
            unread += bad
            for name, n in found.items():
                rules.add(name, who, n)
            for p, r in made:
                whole_.add(('sketches', 'all'), who)
                for name, ok in p['complete'].items():
                    whole_.add(('sketches', name if ok else 'not '+name), who)
                for w in p['why']:
                    whole_.add(('no word for', *w), who)
                for w in p['loss']:
                    whole_.add(('held with a loss', w), who)
                if len({w[:2] for w in p['why']}) == 1:
                    whole_.add(('the only thing missing', *p['why'][0][:2]), who)
                neutral.append((who, r))
    solver = Table()
    asked = [r for _, r in neutral]
    answers = cad(asked)
    for (who, r), a in zip(neutral, answers or ()):
        solver.add(('sketch', 'evaluated' if a['error'] is None else 'refused'), who)
        kind = {c['id']: c['type'] for c in r['constraints'] if not c.get('minted')}
        off = {i for i, _ in a['off']} | {i for i, _ in a['bad']}
        for c in r['constraints']:
            if a['error'] is None and not c.get('minted') and not c.get('reference'):
                solver.add((kind[c['id']], 'off' if c['id'] in off else 'holds'), who)
        if r['complete']['elements'] and a['error'] is None:
            solver.add(('outlines', 'open' if a['open'] else 'branched' if a['branch'] else 'closed' if a['loops'] else 'none'), who)
    return dict(note='Public parts, R19 and later. One save per design, except where every save is said. Offline, no CATIA.',
                base=dict(size), rows_not_read=unread, rules=rules.plain(), completeness=whole_.plain(), every_save=dict(every),
                cad_program=solver.plain())


def against_solid(raw, slack=1e-9):
    """Derivatives of each spline, as `jets` gives them, looked for in the geometry of the solid beside it.

    [(points, found, of)]. Three numbers in four are not enough to call it found by chance: each has to agree
    within `slack`."""
    from array import array
    from bisect import bisect_left
    from tools import profile98
    part, pool, out = Part.read(raw), None, []
    for s in part.rows:
        c = part.curve(s) if part.kind(s) == '2DSplineCurve' else None
        if c is None:
            continue
        if pool is None:
            pool = []
            for e in profile98.catalog(raw)[0]:
                if e['type'] == 'CGMGeom':
                    for i in range(8):
                        b = e['payload'][i:]
                        a = array('d', b[:len(b)//8*8])
                        if sys.byteorder == 'big':
                            a.byteswap()
                        pool += [abs(x) for x in a if 1e-6 < abs(x) < 1e6]
            pool.sort()
        _, d, _ = jets(c.numbers)
        want = [abs(x) for p in d for x in p if abs(x) > 1e-3]
        hit = lambda x: (i := bisect_left(pool, x-slack)) < len(pool) and pool[i] <= x+slack
        out.append((c.numbers, sum(map(hit, want)), len(want)))
    return out


def sides(raw):
    """Pads and Pockets on a sketch with several outlines: does every element of every outline have its side face?

    [(kind, outlines, elements with a face, elements)], from the names in the history of the solid."""
    from tools import names190
    named, part, out = names190.Part.read(raw), Part.read(raw), []
    for f in part.rows:
        held = many(part.link(part.link(f, 'Profile'), 'ProfileList')) if part.kind(f) in ('Pad', 'Pocket') else []
        if len(held) != 1 or part.kind(held[0]) not in SKETCHES or f not in named.result_of or not named.past:
            continue
        o = outlines(part, held[0])
        if len(o['loops']) < 2 or o['open'] or o['branch'] or o['unread'] or named.limit_types(f) != (0, 0):
            continue
        numbers = {str(part.report(t)) for l in o['loops'] for t, _ in l['elements']}
        made = {t[3][2] for t in named.made_by(f) if len(t) == 4 and t[2] == '0' and t[3][1] == held[0]}
        out.append((part.kind(f), len(o['loops']), len(numbers & made), len(numbers)))
    return out


def _sides(job):
    try:
        return job[0], sides((ROOT/'work'/job[1]).read_bytes())
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, struct.error):
        return job[0], None


def all_outlines(processes=2):
    """`sides` over one save per design."""
    from tools import corpus187
    from tools.recipes194 import last_saves
    held, table = corpus187.parts(), Table()
    with Pool(processes) as pool:
        for key, found in pool.imap_unordered(_sides, [(k, held[k]['file']) for k in sorted(last_saves(held))], chunksize=8):
            for kind, _, n, of in found or ():
                table.add(('every outline has its side faces', kind, 'all' if n == of else 'some' if n else 'none'), held[key])
    return table.plain()


def splines():
    """`against_solid` over the last saves with a spline: each distinct curve once."""
    from tools import corpus187
    from tools.recipes194 import last_saves
    held = corpus187.parts()
    table, seen = Table(), set()
    for key in sorted(last_saves(held)):
        if b'2DSplineCurve' not in corpus187.spec(key):
            continue
        for points, n, of in against_solid((ROOT/'work'/held[key]['file']).read_bytes()):
            mark = held[key]['producer'], tuple(points)
            if mark not in seen:
                seen.add(mark)
                table.add(('spline derivatives in the solid', 'all' if n == of else 'some' if n else 'none'), held[key])
    return {k: dict(curves=n, designs=len(d), producers=len(p)) for (_, k), (n, d, p, _) in table.rows.items()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    q = sub.add_parser('show')
    q.add_argument('part')
    q.add_argument('sketch', nargs='?')
    sub.add_parser('check').add_argument('part')
    sub.add_parser('spline').add_argument('points', nargs='+')
    sub.add_parser('measure').add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'spline':
        points = [tuple(float(x) for x in p.split(',')) for p in args.points]
        u, d, s = jets(points)
        print(json.dumps(dict(parameters=u, first=d, second=s, beziers=beziers(points)), indent=1))
    elif args.command == 'measure':
        out = measure()
        out['splines'] = splines()
        out['several_outlines'] = all_outlines()
        text = json.dumps(out, indent=1, ensure_ascii=False)
        if args.write:
            RECORD.write_text(text+'\n', encoding='utf8')
        else:
            print(text)
    else:
        part = Part.read(args.part)
        names = [part.find(args.sketch)] if getattr(args, 'sketch', None) else part.sketches()
        if args.command == 'show':
            print(json.dumps([sketch(part, s) for s in names], indent=1))
            return
        for s in names:
            r, o = sketch(part, s), outlines(part, s)
            print(f"sketch {s}: {len(r['entities'])} entities, {len(r['constraints'])} constraints, {len(o['loops'])} closed outlines, "
                  f"{len(o['open'])} open, {len(o['branch'])} places with more than two curves, widest gap {o['gap']:.2g} mm")
            for c in r['cannot']+r['changed']:
                print('   ', c['kind'], c['serial'], c['why'], c.get('constraint', ''), c.get('operands', ''))


if __name__ == '__main__':
    main()
