"""H-232. Write one volume of CGMGeom and its group from plain boundary data, and take such data from a body.

    python3 -m tools.body232 PART      each visible volume: taken as plain data, written anew, read and compared
    python3 -m tools.body232 survey    the same for one save of each public design, needs the index of tools.corpus187

    body = Body(points, edges, faces)
    made = write(body)                 records of the stream, and the tag of every face, edge and corner
    body = neutral(shape)              from a body that tools.brep206 placed, or from a solid of Open CASCADE

Plain data are what any kernel holds: corners, edges that are lines, arcs or splines, faces on planes, cylinders,
cones, tori, spheres and spline patches, and loops. What is no line and no arc is laid by tools.free249. Loops run with the material on the left when seen from outside. What follows from that is
worked out here and is no input: charts, chart curves, parameters, stations, which loop is the outer one, the
signs of H-206, the box. What a caller says twice has to agree, or `Open` says what does not. All in mm.

The records hold distances only, never a place. So they can stand behind the records of any compact stream, and
a tag there is the last tag before them plus the one given here. Nothing of this was opened in CATIA.
Record framing follows cadmpeg docs/formats/catia.md (CC BY 4.0), the signs formats/h206.md.
"""
import argparse
from collections import Counter, defaultdict, namedtuple
from dataclasses import dataclass
import json
from math import atan2, ceil, cos, dist, floor, fsum, hypot, isfinite, pi, sin, sqrt, tau
from pathlib import Path
import struct

from tools import brep206
from tools.brep206 import CIRCLE, LINE, Open, Pcurve, add, cross, dot, need

TOLERANCE = 1e-3                   # mm. The length tolerance CATIA writes at the end of the stream
CODES = dict(plane=brep206.PLANE, cylinder=brep206.CYLINDER, cone=brep206.CONE, torus=brep206.TORUS, sphere=brep206.SPHERE, patch=0x34)
TERMINAL = b'\xea\x0f'             # 4074. In our files the same number stands in the foot of the stream
MARGIN = .1                        # of the stored box, as in native groups

Surface = namedtuple('Surface', 'kind at axis radius minor angle outside net', defaults=(None,))      # net: a free249.Spline, of a patch
Edge = namedtuple('Edge', 'start end arc')                # arc: None for a line, an Arc, or a free249.Spline
Arc = namedtuple('Arc', 'centre axis radius')             # from start to end against the clock about its axis
Body = namedtuple('Body', 'points edges faces')           # {id: xyz}, {id: Edge}, [(Surface, [[(edge id, forward), ...], ...])]


def plane(at, normal):
    """The normal points out of the material."""
    return Surface('plane', at, normal, 0., 0., 0., True)


def cylinder(at, axis, radius, outside):
    """outside: the material lies on the side of the axis, as in a boss. A bore is False."""
    return Surface('cylinder', at, axis, radius, 0., 0., outside)


def cone(at, axis, radius, angle, outside):
    """Radius at the point `at`. The angle between axis and wall is positive where the cone widens along the axis."""
    return Surface('cone', at, axis, radius, 0., angle, outside)


def torus(at, axis, radius, minor, outside):
    """Radius of the circle on which the tube runs, and of the tube. outside: the material lies in the tube."""
    return Surface('torus', at, axis, radius, minor, 0., outside)


def sphere(at, axis, radius, outside):
    """Any axis will do. Another one is taken where this one runs through the face, or leaves its edges askew."""
    return Surface('sphere', at, axis, radius, 0., 0., outside)


def patch(degree, knots, many, poles, weights=None, outside=True):
    """A spline surface. Degree, knots and how often each counts are pairs, for u and for v. Poles are rows of u, each a row of v.

    outside: dS/du x dS/dv points out of the material."""
    from tools.free249 import Spline
    return Surface('patch', (0., 0., 0.), (0., 0., 1.), 0., 0., 0., outside,
                   Spline(tuple(degree), tuple(map(tuple, knots)), tuple(map(tuple, many)),
                          tuple(tuple(map(tuple, row)) for row in poles), weights and tuple(map(tuple, weights))))


def given(data):
    """A body from what docs/cad/js/neutral.js gives, which JSON can hold.

    data: points {id: xyz}, edges {id: [start, end, None or {centre, axis, radius} or {degree, knots, many, poles}]}, and faces
    [[surface, [[[edge, forward], ...], ...]]]. A surface has kind, at, axis, radius, minor, angle and outside. That of a sphere
    has its radius there. A patch has kind, degree, knots, many, poles, weights where one is not 1, and outside."""
    spot = lambda v: tuple(float(x) for x in v)

    def shape(q):
        if not q:
            return None
        if 'poles' in q:
            return free249().spline(q['degree'], spot(q['knots']), q['many'], [spot(p) for p in q['poles']], q.get('weights'))
        return Arc(spot(q['centre']), unit(spot(q['axis']), 'a direction'), float(q['radius']))

    def surface(q):
        if q['kind'] == 'patch':
            return patch(q['degree'], [spot(k) for k in q['knots']], q['many'], [[spot(p) for p in row] for row in q['poles']],
                         q.get('weights') and [spot(row) for row in q['weights']], bool(q['outside']))
        return Surface(q['kind'], spot(q['at']), unit(spot(q['axis']), 'a direction'), *(float(q[k]) for k in ('radius', 'minor', 'angle')), bool(q['outside']))
    return Body({int(k): spot(v) for k, v in data['points'].items()}, {int(k): Edge(a, b, shape(q)) for k, (a, b, q) in data['edges'].items()},
                [(surface(q), [[(e, bool(forward)) for e, forward in ring] for ring in loops]) for q, loops in data['faces']])


# Records -------------------------------------------------------------------------------------

def number(n, forward=False):
    """One distance. Short up to 63, else the width before the bytes."""
    if n < 64:
        return bytes([4*n+1+2*forward])
    width = (n.bit_length()+7)//8
    need(width < 4, 'distance between two records')
    return bytes([4*width+2*forward])+n.to_bytes(width, 'little')


def count(n):
    """80 + n, or a mask of the bytes that follow. A zero byte is left out."""
    if n < 128:
        return bytes([128+n])
    held = [(k, n >> 8*k & 255) for k in range(3)]
    need(n < 1 << 24, 'length of a list')
    return bytes([sum(8 << k for k, x in held if x)])+bytes(x for _, x in held if x)


def doubles(*v):
    return struct.pack(f'<{len(v)}d', *v)


class Journal:
    """Records by name. References are resolved at the end, so they may point forward."""
    def __init__(self):
        self.rows, self.tags = [], {}

    def add(self, name, kind, refs=(), data=b'', counted=True, flags=3):
        need(name not in self.tags, 'one name for two records')
        self.tags[name] = len(self.rows)+1
        self.rows.append((kind, refs, data, counted, flags))

    def encode(self):
        out = []
        for tag, (kind, refs, data, counted, flags) in enumerate(self.rows, 1):
            body = [count(len(refs))] if counted else []
            for name in refs:
                far = self.tags[name]-tag
                body.append(number(far-1, True) if far > 0 else number(-far))
            body = b''.join(body)+data
            size = bytes([0xb2, flags, kind, len(body)]) if len(body) < 256 else \
                bytes([0xa5, flags, kind])+struct.pack('<I', len(body))
            out.append(size+number(1)+body)
        return b''.join(out)


@dataclass(frozen=True)
class Written:
    """Tags count from 1 at the first record. Add the last tag of what stands before."""
    records: bytes
    count: int
    group: int
    solid: int
    shell: int
    faces: tuple                   # in the order of the body
    edges: dict
    points: dict
    loops: tuple                   # of each face, the outer one first
    sides: tuple                   # of each face: -1 where the shell says that the chart normal points into the material

    def after(self, last):
        """The same with the tags they have behind a stream whose last tag is `last`."""
        up = lambda d: {k: v+last for k, v in d.items()}
        return Written(self.records, self.count, self.group+last, self.solid+last, self.shell+last,
                       tuple(t+last for t in self.faces), up(self.edges), up(self.points),
                       tuple(tuple(t+last for t in q) for q in self.loops), self.sides)


def stream(written):
    """A stream with this body alone, for brep206. It has no foot and is no stream for a part.

    The first record is a plane that nothing names, because a stream begins with one. So the tags are after(1)."""
    first = Journal()
    first.add('plane', brep206.PLANE, (), doubles(0, 0, 0)+b'\xee'+doubles(1, 1), False)
    records = first.encode()+written.records
    # The number of records, and no group that is shown (H-239).
    head = (struct.pack('<I', 4)+b'H232')*2+b'\xb5\x75'+count(written.count+1)+b'\x80\x17\0\xa8\x06\x7a'+bytes(4)+struct.pack('<I', len(records))
    return b'\1'+struct.pack('<I', len(head)+len(records))+head+records


def read(written):
    """The body as brep206 places it, with the tags of `stream`, and the book it stands in."""
    book = brep206.walk(stream(written))
    need(book.end == book.size and len(book.records) == written.count+1, 'the written records do not read to their end')
    return book, brep206.shape(book, brep206.solid(book, written.solid+1))


def findings(h, book):
    """brep206.check, which looks at every edge in one pass over the loops."""
    return brep206.check(h, book)


# Charts --------------------------------------------------------------------------------------

def free249():
    """Spheres, patches and edges of other shapes. That module builds on this one."""
    from tools import free249 as free
    return free


def unit(v, what):
    size = sqrt(dot(v, v))
    need(isfinite(size) and size > 1e-9, what)
    v = tuple(0. if abs(q/size) < 1e-15 else q/size for q in v)
    size = sqrt(dot(v, v))
    return tuple(q/size for q in v)


def across(z):
    """A direction square to z, an axis of the part where there is one."""
    k = min(range(3), key=lambda i: abs(z[i]))
    return unit(add(tuple(float(i == k) for i in range(3)), z, -z[k]), 'direction')


def turn(p, arc, x=None):
    """Angle of a point about the axis of an arc, counted from x."""
    away = add(p, arc.centre, -1)
    return atan2(dot(cross(x, away), arc.axis), dot(x, away))


def sweep(body, e):
    """The angle an arc covers, above 0 and below a full turn."""
    a, b, arc = e
    return turn(body.points[b], arc, unit(add(body.points[a], arc.centre, -1), 'arc without a radius')) % tau


def along(body, e, t):
    """The point at the part t of a line or an arc, from its start."""
    p, q = body.points[e.start], body.points[e.end]
    if e.arc is None:
        return tuple(a+t*(b-a) for a, b in zip(p, q))
    w = t*sweep(body, e)
    x = add(p, e.arc.centre, -1)
    y = cross(e.arc.axis, x)
    return tuple(c+cos(w)*a+sin(w)*b for c, a, b in zip(e.arc.centre, x, y))


class Chart:
    """The surface of a face with a chart whose normal is the one of the body, or runs against it in a bore."""
    def __init__(self, s, points):
        need(s.kind in CODES, f'surface {s.kind}')
        self.tips, self.lines, self.grid = (), ((), ()), []
        if s.kind == 'patch':
            self._free(s)
            return
        z, at, angle, self.tip = unit(s.axis, 'direction of a surface'), tuple(map(float, s.at)), s.angle, False
        brep206.sound(*at, s.radius, s.minor)
        self.kind, self.flip = CODES[s.kind], not s.outside and s.kind != 'plane'
        radius, minor, scale, tilt = s.radius, 0., (1., 1.), 0.
        if s.kind == 'cylinder':
            need(radius > 0, 'radius')
            scale = radius, 1.
        elif s.kind == 'cone':
            need(0 < abs(angle) < pi/2, 'angle of a cone')
            if angle < 0:
                z, angle = tuple(-q for q in z), -angle
            tilt = pi/2-angle
            # Native cones count v from the narrow end of the face and u on the mean circle.
            high = [dot(add(p, at, -1), z) for p in points]
            low, top = min(high), max(high)
            at, radius = add(at, z, low), radius+low*cos(tilt)/sin(tilt)
            radius = 0. if abs(radius) < 1e-9 else radius          # the tip itself, where a rest of the sum would be a radius below nothing
            wide = radius+(top-low)*cos(tilt)/sin(tilt)
            need(radius > -TOLERANCE and wide > TOLERANCE, 'a cone across its tip')
            self.tip = radius < TOLERANCE       # then v = 0 is one point with every u
            scale = (radius+wide)/2, 1.
        elif s.kind == 'torus':
            minor = s.minor
            need(radius > 0 and minor > 0, 'radius')
            scale = radius, minor
        elif s.kind == 'sphere':
            need(radius > TOLERANCE, 'radius')
            radius, minor, scale = 0., radius, (radius, radius)
        x = across(z)
        self.s = brep206.Surface(0, self.kind, at, x, unit(cross(z, x), 'direction'), z, radius, minor, tilt, scale)
        if s.kind in ('sphere', 'cone'):
            self.tips = free249().tips(self)
            self.lines = ((), (0.,)) if s.kind == 'sphere' else self.lines

    def _free(self, s):
        self.s = free249().patch(s.net)
        self.kind, self.flip, self.tip = CODES['patch'], not s.outside, False
        self.lines = self.s.domain[:2], self.s.domain[2:]
        self.tips = free249().tips(self)
        self.room = free249().room(self)

    def to(self, p):
        """Chart coordinates of a point, the angles within half a turn of 0."""
        if self.kind == CODES['patch']:
            return free249().nearest(self.s, p, self.grid, self.room)
        s, w = self.s, add(p, self.s.origin, -1)
        a, b, h = dot(w, s.x), dot(w, s.y), dot(w, s.z)
        if self.kind == brep206.PLANE:
            return a, b
        u = s.scale[0]*atan2(b, a)
        if self.kind == brep206.CYLINDER:
            return u, h
        if self.kind == brep206.CONE:
            return u, h/sin(s.angle)
        return u, s.scale[1]*atan2(h, hypot(a, b)-s.radius)

    def near(self, p, at):
        """The same, in the turn that lies next to `at`. The tip of a cone has the u from which it is reached."""
        if self.kind == CODES['patch']:
            return free249().seek(self.s, p, at, self.room)
        if self.tip and abs(self.to(p)[1]) < TOLERANCE:
            return at[0], self.to(p)[1]
        return tuple(c if t is None else c+t*round((a-c)/t) for c, a, t in zip(self.to(p), at, self.s.turns))

    def step(self, body, e):
        """How far an edge runs in the chart of a round surface, from its start to its end."""
        s, a, b = self.s, self.to(body.points[e.start]), self.to(body.points[e.end])
        if e.arc is None:
            if self.kind == brep206.TORUS:
                raise Askew('a line on a torus')
            return 0., b[1]-a[1]
        way, same = sweep(body, e), dot(e.arc.axis, s.z)
        if abs(same) > 1-1e-9:
            return (way if same > 0 else -way)*s.scale[0], 0.
        if self.kind != brep206.TORUS or abs(same) > 1e-9:
            raise Askew('an arc that is no circle around the axis of its surface')
        up = dot(e.arc.axis, cross(add(e.arc.centre, s.origin, -1), s.z))
        if abs(up) < 1e-9:
            raise Askew('an arc that is no circle around the tube')
        return 0., (way if up > 0 else -way)*s.scale[1]


def flat(chart, body, e):
    """Chart curve of an edge on a plane, with its parameter at the start and at the end."""
    p, q = chart.to(body.points[e.start]), chart.to(body.points[e.end])
    if e.arc is None:
        size = dist(p, q)
        d = tuple(0. if abs(b-a) < 1e-14*size else (b-a)/size for a, b in zip(p, q))
        for k in (0, 1):                    # a line along u or v is stored by one number and grows
            if d[k] == 0.:
                return Pcurve(0, LINE, 0, (p[0], 0.) if k == 0 else (0., p[1]), (0., 1.) if k == 0 else (1., 0.)), p[1-k], q[1-k]
        return Pcurve(0, LINE, 0, p, d), 0., size
    c, r = chart.to(e.arc.centre), e.arc.radius
    need(abs(abs(dot(e.arc.axis, chart.s.z))-1) < 1e-9, 'an arc that leaves its plane')
    first, last = (p, q) if dot(e.arc.axis, chart.s.z) > 0 else (q, p)
    a = atan2(first[1]-c[1], first[0]-c[0]) % tau
    b = a+sweep(body, e)
    ends = (a*r, b*r) if first is p else (b*r, a*r)
    return Pcurve(0, CIRCLE, 0, c, radius=r), *ends


def round_(chart, body, e, start):
    """The same on a wall, where the start of the edge lies at a known place of the chart."""
    step = chart.step(body, e)
    k = 0 if step[0] == 0. else 1           # the coordinate that stays
    return Pcurve(0, LINE, 0, (start[0], 0.) if k == 0 else (0., start[1]), (0., 1.) if k == 0 else (1., 0.)), \
        start[1-k], start[1-k]+step[1-k]


def face(body, i):
    """Chart of a face and its loops as they are stored, the outer one first: [(edge, sense, chart curve, from, to)].

    Around the chart normal the outer loop runs against the clock. In a bore that normal points into the material,
    so there every loop is turned round."""
    surface, loops = body.faces[i]
    need(loops and all(loops), f'face {i} has no loop')
    corner = lambda e, forward: body.edges[e].start if forward else body.edges[e].end
    for ring in loops:
        for (e, w), (f, v) in zip(ring, ring[1:]+ring[:1]):
            need(corner(e, not w) == corner(f, v), f'a loop of face {i} is open')
    if surface.kind in ('sphere', 'patch') or any(isinstance(body.edges[e].arc, free249().Spline) for ring in loops for e, _ in ring):
        return free249().face(body, i)
    try:
        return _laid(body, i)
    except Askew:                           # an arc or a line that is no line of this chart
        return free249().face(body, i)


class Askew(Open):
    """An edge that runs askew over its wall."""


def _laid(body, i):
    surface, loops = body.faces[i]
    corner = lambda e, forward: body.edges[e].start if forward else body.edges[e].end
    chart = Chart(surface, [body.points[corner(*u)] for ring in loops for u in ring])
    out, home = [], None
    for ring in loops:
        if chart.flip:
            ring = [(e, not w) for e, w in ring[::-1]]
        if chart.kind == brep206.PLANE:
            row = [(e, w, *flat(chart, body, body.edges[e])) for e, w in ring]
        else:
            # Begin behind the tip of a cone. There the chart jumps and the point does not, and no record says so.
            tip = [chart.tip and abs(chart.to(body.points[corner(*u)])[1]) < TOLERANCE for u in ring]
            need(sum(tip) < 2, f'face {i} comes twice to the tip of its cone')
            k = tip.index(True) if any(tip) else 0
            ring = ring[k:]+ring[:k]
            at = chart.to(body.points[corner(*ring[0])])
            if any(tip):
                at = chart.to(body.points[corner(ring[0][0], not ring[0][1])])[0], at[1]
            at = first = chart.near(body.points[corner(*ring[0])], home) if home else at
            row = []
            for e, w in ring:
                step = chart.step(body, body.edges[e])
                behind = chart.near(body.points[corner(e, not w)], tuple(a+(b if w else -b) for a, b in zip(at, step)))
                row.append((e, w, *round_(chart, body, body.edges[e], at if w else behind)))
                at = behind
            need(any(tip) or dist(at, first) < TOLERANCE, f'a loop of face {i} goes once around its axis, cut the wall in two')
            home = home or first
        out.append((area(row), row))
    outer = [q for q in out if q[0] > 0]
    need(len(outer) == 1 and sum(q[0] for q in out) > 0, f'the loops of face {i} do not run as its side says')
    return chart, [row for _, row in sorted(out, key=lambda q: q[0] < 0)]


def charted(body):
    """`face` of every face, as a free249.Charts. Edges of other shapes have their curves only once both faces are known."""
    free, rows = free249(), [face(body, i) for i in range(len(body.faces))]
    if any(c.kind == free.TRACE for _, loops in rows for row in loops for _, _, c, _, _ in row):
        return free.settle(body, rows)
    return free.Charts(rows)


def area(row):
    """Signed area inside a loop of the chart, the integral of u dv. Lines and circles in closed form."""
    base, parts = row[0][2].at(row[0][3])[0], []
    for _, w, c, a, b in row:
        a, b = (a, b) if w else (b, a)
        if c.kind == LINE:
            (u, v), (x, y) = c.at(a), c.at(b)
            parts.append(((u+x)/2-base)*(y-v))
        else:
            r, p, q = c.radius, a/c.radius, b/c.radius
            parts.append((c.a[0]-base)*r*(sin(q)-sin(p))+r*r*((q-p)/2+(sin(2*q)-sin(2*p))/4))
    return fsum(parts)


# Loops against each other --------------------------------------------------------------------

Piece = namedtuple('Piece', 'start end p q arc')           # the corners by name and by place, and (centre, radius, from, to) or None


def _piece(edge, place, c, a, b):
    """`place` gives each corner of a flat face one place. Two edges would else disagree on it in the last digits.

    On a wall a corner can stand at both ends of a whole turn, and there the curve says where."""
    lo, hi = sorted((a, b))
    return Piece(edge.start, edge.end, place.get(edge.start, c.at(a)), place.get(edge.end, c.at(b)), (c.a, c.radius, lo/c.radius, hi/c.radius) if c.kind == CIRCLE else None)


def _holds(arc, w):
    """Is the angle w on the arc? A billionth beyond its ends counts."""
    return (w-arc[2]+1e-9) % tau <= arc[3]-arc[2]+2e-9


def _on(arc, w):
    return arc[0][0]+arc[1]*cos(w), arc[0][1]+arc[1]*sin(w)


def _middle(x):
    return _on(x.arc, (x.arc[2]+x.arc[3])/2) if x.arc else ((x.p[0]+x.q[0])/2, (x.p[1]+x.q[1])/2)


def _between(x, s, t):
    """A point on x half way between two of its points."""
    if not x.arc:
        return (s[0]+t[0])/2, (s[1]+t[1])/2
    a, b = ((atan2(p[1]-x.arc[0][1], p[0]-x.arc[0][0])-x.arc[2]+1e-9) % tau for p in (s, t))
    return _on(x.arc, x.arc[2]+(a+b)/2)


def _near(x, p):
    """Distance of a point from a line or an arc of a chart."""
    if x.arc:
        (a, b), r = x.arc[:2]
        if (p[0], p[1]) != (a, b) and _holds(x.arc, atan2(p[1]-b, p[0]-a)):
            return abs(hypot(p[0]-a, p[1]-b)-r)
        return min(dist(p, x.p), dist(p, x.q))
    a, b = x.q[0]-x.p[0], x.q[1]-x.p[1]
    t = min(1., max(0., ((p[0]-x.p[0])*a+(p[1]-x.p[1])*b)/(a*a+b*b)))
    return hypot(p[0]-x.p[0]-t*a, p[1]-x.p[1]-t*b)


def _hits(x, y):
    """Where two of them cross. Parts that lie on each other give nothing here."""
    if x.arc and not y.arc:
        return _hits(y, x)
    if not x.arc:
        (a, b), (c, d) = x.p, (x.q[0]-x.p[0], x.q[1]-x.p[1])
        if not y.arc:
            e, f = y.q[0]-y.p[0], y.q[1]-y.p[1]
            n = c*f-d*e
            if abs(n) < 1e-12*hypot(c, d)*hypot(e, f):
                return []
            s, t = ((y.p[0]-a)*f-(y.p[1]-b)*e)/n, ((y.p[0]-a)*d-(y.p[1]-b)*c)/n
            return [(a+s*c, b+s*d)] if 0 <= s <= 1 and 0 <= t <= 1 else []
        (u, v), r = y.arc[:2]
        size = hypot(c, d)
        c, d = c/size, d/size
        foot, away = (u-a)*c+(v-b)*d, (u-a)*d-(v-b)*c
        if abs(away) > r:
            return []
        half = sqrt(r*r-away*away)
        found = [(a+t*c, b+t*d) for t in (foot-half, foot+half) if 0 <= t <= size]
        return [p for p in found if _holds(y.arc, atan2(p[1]-v, p[0]-u))]
    (a, b), r = x.arc[:2]
    (c, d), s = y.arc[:2]
    far = hypot(c-a, d-b)
    if far < 1e-9 or far > r+s or far < abs(r-s):
        return []
    t = (far*far+r*r-s*s)/(2*far)
    half, c_, d_ = sqrt(max(0., r*r-t*t)), (c-a)/far, (d-b)/far
    found = [(a+t*c_-k*d_, b+t*d_+k*c_) for k in (half, -half)]
    return [p for p in found if _holds(x.arc, atan2(p[1]-b, p[0]-a)) and _holds(y.arc, atan2(p[1]-d, p[0]-c))]


def _gap(x, y):
    """The least distance of two of them."""
    if _hits(x, y):
        return 0.
    spots = [(y, x.p), (y, x.q), (x, y.p), (x, y.q)]
    for one, other in ((x, y), (y, x)):
        if one.arc:                         # the two points of a circle next to a line or to another circle
            (a, b), _, lo, _ = one.arc
            w = atan2(other.arc[0][1]-b, other.arc[0][0]-a) if other.arc else atan2(other.p[0]-other.q[0], other.q[1]-other.p[1])
            spots += [(other, _on(one.arc, v)) for v in (w, w+pi) if _holds(one.arc, v)]
    return min(_near(z, p) for z, p in spots)


def _meet(x, y):
    """Do two edges of a face cross, touch or lie on each other, apart from the corners that they share?"""
    common = {x.start, x.end} & {y.start, y.end}
    if not common:
        return _gap(x, y) < TOLERANCE
    at = [p for v, p in ((x.start, x.p), (x.end, x.q)) if v in common]
    for p in _hits(x, y):
        c = min(at, key=lambda q: dist(p, q))
        # Behind a corner where both run on in one direction a second crossing can follow at once. Less than the
        # tolerance lies between them there, so it says nothing.
        if dist(p, c) > TOLERANCE and _near(y, _between(x, c, p)) > TOLERANCE:
            return True
    ends = [(y, p, x) for v, p in ((x.start, x.p), (x.end, x.q)) if v not in common]
    ends += [(x, p, y) for v, p in ((y.start, y.p), (y.end, y.q)) if v not in common]
    ends = ends or [(y, _middle(x), x), (x, _middle(y), y)]
    return any(_near(z, p) < min(TOLERANCE, .01*dist(own.p, own.q)) for z, p, own in ends)


def _inside(ring, p):
    """Is p inside a loop? Lines and arcs are met by the ray to +u."""
    n = 0
    for x in ring:
        if not x.arc:
            (a, b), (c, d) = x.p, x.q
            n += (b > p[1]) != (d > p[1]) and a+(p[1]-b)*(c-a)/(d-b) > p[0]
            continue
        (a, b), r, lo, hi = x.arc
        k, cuts = ceil((lo-pi/2)/pi), [lo]
        while pi/2+k*pi < hi:
            cuts += [pi/2+k*pi]*(pi/2+k*pi > lo)
            k += 1
        cuts.append(hi)
        first, last = (x.p, x.q) if dist(x.p, _on(x.arc, lo)) < dist(x.q, _on(x.arc, lo)) else (x.q, x.p)
        high = [first[1], *(_on(x.arc, w)[1] for w in cuts[1:-1]), last[1]]
        for s, t, c, d in zip(cuts, cuts[1:], high, high[1:]):
            if (c > p[1]) != (d > p[1]):
                half = sqrt(max(0., r*r-(p[1]-b)**2))
                n += a+(half if cos((s+t)/2) > 0 else -half) > p[0]
    return n % 2 == 1


def crossing(body, chart, loops):
    """What is wrong with the loops of one face among themselves, or None.

    Two loops may share a corner, as in some native parts. Nothing else may touch. Each hole lies in the outline and in
    no other hole. Asked in the chart of the face, a wall unrolled. Two walls that cut each other away from their edges
    are not looked for."""
    place = {v: chart.to(body.points[v]) for row in loops for e, *_ in row for v in body.edges[e][:2]} if chart.kind == brep206.PLANE else {}
    rings = [[_piece(body.edges[e], place, c, a, b) for e, _, c, a, b in row] for row in loops]
    flat_ = [(k, x, tuple(f(p[i] for p in (x.p, x.q, *((x.arc[0][0]+s*x.arc[1], x.arc[0][1]+s*x.arc[1]) for s in (1, -1) if x.arc)))
                          for f in (min, max) for i in (0, 1))) for k, ring in enumerate(rings) for x in ring]
    flat_.sort(key=lambda q: q[2][0])
    for n, (k, x, a) in enumerate(flat_):
        for m in range(n+1, len(flat_)):
            j, y, b = flat_[m]
            if b[0] > a[2]+TOLERANCE:
                break
            if b[1] <= a[3]+TOLERANCE and a[1] <= b[3]+TOLERANCE and _meet(x, y):
                return 'a loop crosses or touches itself' if k == j else 'two loops cross or touch'
    spot = [_middle(ring[0]) for ring in rings]
    for k in range(1, len(rings)):
        if not _inside(rings[0], spot[k]):
            return 'a hole lies outside the outline'
        if any(_inside(rings[j], spot[k]) for j in range(1, len(rings)) if j != k):
            return 'two holes lie in each other'
    return None


# Writer --------------------------------------------------------------------------------------

def check(body):
    """The graph alone: corners apart, edges open, each edge once each way, all faces in one shell."""
    points, edges, faces = body
    need(faces and edges and points, 'an empty body')
    for p in points.values():
        need(len(p) == 3, 'corner')
        brep206.sound(*p)
    for name, e in edges.items():
        need(e.start in points and e.end in points, f'edge {name} ends in no corner')
        need(e.start != e.end, f'edge {name} is closed, cut it in two')
        need(dist(points[e.start], points[e.end]) > TOLERANCE, f'edge {name} is too short')
        if isinstance(e.arc, free249().Spline):
            free249().Way(body, name)
        elif e.arc:
            c, z, r = e.arc
            need(r > TOLERANCE and abs(dot(z, z)-1) < 1e-9, f'arc {name}')
            for p in (points[e.start], points[e.end]):
                w = add(p, c, -1)
                need(abs(dot(w, z)) < TOLERANCE and abs(sqrt(dot(w, w))-r) < TOLERANCE, f'arc {name} misses its corners')
    uses, above = defaultdict(list), list(range(len(faces)))

    def top(i):
        while above[i] != i:
            i = above[i]
        return i
    for i, (_, loops) in enumerate(faces):
        for e, w in (u for ring in loops for u in ring):
            need(e in edges, f'face {i} names no edge')
            uses[e].append((bool(w), i))
    for name in edges:
        ways = sorted(w for w, _ in uses[name])
        need(ways == [False, True], f'edge {name} is not run once each way, but {ways.count(True)} and {ways.count(False)} times')
        (_, i), (_, j) = uses[name]
        need(i != j, f'edge {name} is a seam of face {i}, cut the wall in two')
        above[top(i)] = top(j)
    parts = len({top(i) for i in range(len(faces))})
    need(parts == 1, f'{parts} shells. A cavity or a second lump was never seen in one native volume')
    need({v for e in edges.values() for v in e[:2]} == set(points), 'a corner without an edge')


def extent(body, charts):
    """The box of the body itself. Round edges and the back of a tube reach beyond the corners."""
    held, free = list(body.points.values()), free249()
    for name, e in body.edges.items():
        if e.arc is None:
            continue
        if isinstance(e.arc, free.Spline):
            held += free.furthest(body, name)
            continue
        x, whole = unit(add(body.points[e.start], e.arc.centre, -1), 'arc'), sweep(body, e)
        for k in range(3):
            way = add(tuple(float(i == k) for i in range(3)), e.arc.axis, -e.arc.axis[k])
            if dot(way, way) > 1e-18:
                way = unit(way, 'direction')
                for s in (1, -1):
                    p = add(e.arc.centre, way, s*e.arc.radius)
                    if turn(p, e.arc, x) % tau < whole:
                        held.append(p)
    for i, (chart, loops) in enumerate(charts):
        if i in getattr(charts, 'free', ()):
            if chart.kind in (brep206.SPHERE, brep206.TORUS, CODES['patch']):
                held += free.widest(chart, loops)
            continue
        if chart.kind != brep206.TORUS:
            continue                        # the other walls are straight one way and reach no further than their edges
        s, ends = chart.s, [c.at(t) for row in loops for _, _, c, a, b in row for t in (a, b)]
        lo, hi = (tuple(f(p[i] for p in ends) for i in (0, 1)) for f in (min, max))
        for k in range(3):
            for g in (1, -1):
                way = tuple(g*float(i == k) for i in range(3))
                u = s.scale[0]*atan2(dot(way, s.y), dot(way, s.x))
                rise = dot(way, s.z)
                v = s.scale[1]*atan2(rise, sqrt(max(0., 1-rise*rise)))
                at = [[q+t*n for n in range(floor((a-q)/t), ceil((b-q)/t)+1) if a <= q+t*n <= b]
                      for q, t, a, b in zip((u, v), s.turns, lo, hi)]
                if abs(rise) > 1-1e-9:
                    at[0] = [lo[0]]
                held += [s.at(p, q) for p in at[0] for q in at[1]]
    return tuple((min(p[k] for p in held), max(p[k] for p in held)) for k in range(3))


def _curve(j, name, surface, c, a, b):
    lo, hi = sorted((a, b))
    if c.kind == brep206.JET:
        j.add(name, c.kind, [surface], free249().jet(c), False)
    elif c.kind == CIRCLE:
        j.add(name, CIRCLE, [surface], doubles(*c.a, c.radius, lo, hi)+b'\1'+doubles((lo+hi)/2-pi*c.radius), False)
    elif c.b == (0., 1.) and not c.a[1]:            # the short forms have no room for a parameter that starts elsewhere
        j.add(name, LINE, [surface], struct.pack('<H', 1)+doubles(c.a[0], lo, hi), False)
    elif c.b == (1., 0.) and not c.a[0]:
        j.add(name, LINE, [surface], struct.pack('<H', 2)+doubles(c.a[1], lo, hi), False)
    else:
        j.add(name, LINE, [surface], struct.pack('<H', 0)+doubles(*c.a, *c.b, lo, hi), False)


def _surface(j, name, chart, loops):
    s = chart.s
    if s.kind in (brep206.SPHERE, CODES['patch']):
        j.add(name, s.kind, (), free249().surface(s, loops), False)
        return
    zero = sum(1 << i for i, q in enumerate((*s.x, *s.y)) if q == 0)
    way = doubles(*(q for q in (*s.x, *s.y) if q))
    if s.kind == brep206.PLANE:
        j.add(name, s.kind, (), doubles(*s.origin)+bytes([0xc0 | zero])+way, False)
        return
    (u0, u1), (v0, v1) = free249().reach(loops)
    if s.kind == brep206.CYLINDER:
        data = doubles(*s.origin)+bytes([zero])+way+doubles(s.radius, u0, u1, v0, v1)+b'\3'+doubles((u0+u1)/2-pi*s.radius)
    else:
        p, q = s.scale
        data = doubles(*s.origin, *s.x, *s.y, *s.z)
        if s.kind == brep206.CONE:
            data += doubles(s.angle, s.radius, u0/p, u1/p, v0, v1, p, 1., 0., u0/p, u1/p)
        else:
            u, v = (u0+u1)/2/p, (v0+v1)/2/q
            data += doubles(s.radius, s.minor, u0/p, u1/p, u-pi, u+pi, v0/q, v1/q, v-pi, v+pi, p, q, 0.)
    j.add(name, s.kind, (), data, False)


def write(body, terminal=TERMINAL):
    """Records of the group, its volume and all below it. Raises `Open` with the reason where the data do not agree."""
    points, edges, faces = body
    need(len(terminal) == 2, 'terminal')
    check(body)
    charts = charted(body)
    for i, (chart, loops) in enumerate(charts):
        wrong = None if charts.along else crossing(body, chart, loops)      # free249 asks before it gives an edge its curves
        need(not wrong, f'face {i}: {wrong}')
    uses = defaultdict(list)
    for i, (chart, loops) in enumerate(charts):
        for k, row in enumerate(loops):
            for m, (e, _, c, a, b) in enumerate(row):
                uses[e].append((f'curve {i} {k} {m}', chart.s, c, a, b))
    j = Journal()
    j.add('group', brep206.BODY, ['solid'], struct.pack('<IB', 1, 1) +
          struct.pack('<6f', *(q for lo, hi in extent(body, charts) for q in (lo-MARGIN, hi+MARGIN)))+terminal, flags=0x13)
    j.add('solid', brep206.SOLID, ['region'], struct.pack('<IH', 1, 3))
    j.add('region', brep206.REGION, ['shell'])
    n = len(faces)
    bits = 1 | sum(1 << 4+i for i, (chart, _) in enumerate(charts) if chart.flip)
    j.add('shell', brep206.SHELL, [f'face {i}' for i in range(n)], bits.to_bytes((n+11)//8, 'little')+b'\xff\xff')
    for i, (_, loops) in enumerate(charts):
        j.add(f'face {i}', brep206.FACE, [f'surface {i}']+[f'loop {i} {k}' for k in range(len(loops))], b'\1\0')
    # Two chart curves of one edge: first = shift + k * second. The first one is also the parameter in space.
    maps, roster = {}, defaultdict(list)
    for e, ((one, s, c, a, b), (two, t, d, p, q)) in uses.items():
        roster[edges[e].start].append(f'station {e} a')
        roster[edges[e].end].append(f'station {e} b')
        if brep206.JET in (c.kind, d.kind):     # one parameter, and the curve of class 20 comes first
            first, other = ((one, c), (two, d)) if c.kind == brep206.JET else ((two, d), (one, c))
            slack = free249().slack((s, t), ((c, a, b), (d, p, q)))
            lo, hi = sorted((a, b))
            maps[e] = [first[0], other[0]], struct.pack('<BH', 10, 3)+doubles(lo, hi, slack, lo, hi, 1., 0., lo, hi, slack), a, b, \
                free249().CROSSING if other[1].kind == brep206.JET else free249().TIE, [free249().station(first[1], x) for x in (a, b)]
            continue
        k = (b-a)/(q-p)
        if abs(abs(k)-1)*abs(q-p) < 1e-9:
            k = float(round(k))
        shift = a-k*p
        way = charts.along.get(e, lambda x: along(body, edges[e], x))
        want = [way(x) for x in (0., .25, .5, .75, 1.)]
        back = [(s.at(*c.at(r)), t.at(*d.at((r-shift)/k))) for r in (a+(b-a)*x for x in (0., .25, .5, .75, 1.))]
        need(max(dist(w, x) for w, pair in zip(want, back) for x in pair) < TOLERANCE, f'edge {e} does not lie on both its faces')
        slack = max(dist(*pair) for pair in back)
        lo, hi = sorted((a, b))
        # Form 1 where both curves have one parameter, form 3 with factor and shift where they do not.
        form, row = (1, doubles(lo, hi, slack, lo, hi)) if k == 1 and shift == 0 else (3, doubles(lo, hi, slack, *sorted((p, q)), k, shift, lo, hi))
        maps[e] = [one, two], struct.pack('<BH', 10 if slack else 11, form)+row+(doubles(slack) if slack else b''), a, b, 0x24, \
            [struct.pack('<dI', x, 1) for x in (a, b)]
    for i, (_, loops) in enumerate(charts):
        for k, row in enumerate(loops):
            refs, word = [], 0
            for m, (e, w, c, a, b) in enumerate(row):
                refs += [f'curve {i} {k} {m}', f'edge {e}']
                grows = b > a
                word |= (w | (grows == (maps[e][3] > maps[e][2])) << 1 | (grows == w) << 2) << 3*m
            j.add(f'loop {i} {k}', brep206.LOOP, refs+[f'surface {i}'],
                  count(len(row))+bytes([0x50 if k else 0x41])+word.to_bytes((3*len(row)+7)//8, 'little')+b'\0\0')
    for e, (start, end, _) in edges.items():
        j.add(f'edge {e}', brep206.EDGE, [f'corner {start}', f'corner {end}', f'station {e} a', f'station {e} b'],
              b'\x21' if maps[e][3] > maps[e][2] else b'\x22', False)
    for v in points:
        j.add(f'corner {v}', brep206.VERTEX, [f'roster {v}'], b'\0', False)
    for i, (chart, loops) in enumerate(charts):
        _surface(j, f'surface {i}', chart, loops)
        for k, row in enumerate(loops):
            for m, (_, _, c, a, b) in enumerate(row):
                _curve(j, f'curve {i} {k} {m}', f'surface {i}', c, a, b)
    for e, (pair, data, _, _, kind, places) in maps.items():
        j.add(f'map {e}', kind, pair, data)
        for end, place in zip('ab', places):
            j.add(f'station {e} {end}', brep206.STATION, [f'map {e}', pair[0]], place*2)
    for v in points:
        j.add(f'roster {v}', brep206.POINT, roster[v])
    t = j.tags
    made = Written(j.encode(), len(j.rows), t['group'], t['solid'], t['shell'], tuple(t[f'face {i}'] for i in range(n)),
                   {e: t[f'edge {e}'] for e in edges}, {v: t[f'corner {v}'] for v in points},
                   tuple(tuple(t[f'loop {i} {k}'] for k in range(len(loops))) for i, (_, loops) in enumerate(charts)),
                   tuple(-1 if chart.flip else 1 for chart, _ in charts))
    book, h = read(made)
    bad = findings(h, book)
    need(not bad, 'the written body does not hold: '+'; '.join(bad[:2]))
    return made


# Plain data from a body ----------------------------------------------------------------------

def arc(start, near, end, centre, axis, radius):
    """An arc with its axis on the side from which the way over `near` runs against the clock."""
    z = unit(axis, 'axis of an arc')
    a = Arc(tuple(centre), z, radius)
    x = unit(add(start, centre, -1), 'arc without a radius')
    if turn(near, a, x) % tau > turn(end, a, x) % tau:
        a = a._replace(axis=tuple(-q for q in z))
    return a


def bend(way, close=1e-6):
    """None where points follow a line, the arc they follow, or `Open`."""
    a, b, m = way[0], way[-1], way[len(way)//2]
    p, q = add(b, a, -1), add(m, a, -1)
    n = cross(p, q)
    need(a != b, 'a closed edge')
    if all(dot(w, w) <= close**2*dot(p, p) for w in (cross(p, add(x, a, -1)) for x in way)):
        return None
    need(dot(n, n) > 1e-18, 'an edge that is neither a line nor an arc')
    u, v = cross(q, n), cross(n, p)
    centre = tuple(c+(dot(p, p)*x+dot(q, q)*y)/(2*dot(n, n)) for c, x, y in zip(a, u, v))
    r, z = dist(centre, a), unit(n, 'arc')
    need(all(abs(dist(centre, x)-r) < close and abs(dot(add(x, centre, -1), z)) < close for x in way),
         'an edge that is neither a line nor an arc')
    return arc(a, m, b, centre, z, r)


def _from_shape(h):
    """Charts, parameters, signs and tags of brep206.Shape are dropped. Corners and edges keep their tag as name."""
    stored, edges, faces = h.solid, {}, []
    need(len(stored.shells) == 1, f'{len(stored.shells)} shells')
    members = [f for fs in stored.shells.values() for f in fs]
    used = defaultdict(list)
    for f in members:
        s, flip = h.surfaces[f.tag], f.sign*f.member < 0
        need(s.kind in CODES.values() or s.kind in brep206.FREE, f'surface {brep206.NAMES[s.kind]}')
        loops = []
        for q in f.loops:
            ring = [(u.edge, u.forward) for u in q.uses]
            loops.append([(e, not w) for e, w in ring[::-1]] if flip else ring)
            for k, u in enumerate(q.uses):
                a, b, _ = h.limits[q.tag, k]
                used[u.edge].append((s, h.curves[u.curve], *((a, b) if u.forward else (b, a))))
        out = f.member > 0 if s.kind in brep206.FREE else (f.member > 0) == (dot(cross(s.x, s.y), s.z) > 0)
        if s.kind == brep206.SPHERE:
            made = sphere(s.origin, s.z, s.minor, out)
        elif s.kind == CODES['patch']:
            made = free249().plain(s, out)
        elif s.kind in brep206.FREE:            # within 0.000001 mm of it
            made = free249().plain(free249().taken(s, [(h.curves[u.curve], *h.limits[q.tag, k][:2]) for q in f.loops for k, u in enumerate(q.uses)]), out)
        elif s.kind == brep206.PLANE:
            made = plane(s.origin, tuple(f.member*q for q in cross(s.x, s.y)))
        elif s.kind == brep206.CYLINDER:
            made = cylinder(s.origin, s.z, s.radius, out)
        elif s.kind == brep206.CONE:
            made = cone(s.origin, s.z, s.radius, pi/2-s.angle, out)
        else:
            made = torus(s.origin, s.z, s.radius, s.minor, out)
        faces.append((made, loops))
    for name, e in stored.edges.items():
        start, end = h.places[e.start], h.places[e.end]
        found = next((x for x in (_plain(*use, start, end) for use in used[name]) if x is not False), False)
        if found is False:
            try:
                found = free249().along(*used[name][0])
            except Open as why:
                raise Open(f'edge {name}: {why}') from None
        edges[name] = Edge(e.start, e.end, found)
    return Body(dict(h.places), edges, faces)


def _plain(s, c, a, b, start, end):
    """What a chart curve is in space: None for a line, an arc, or False."""
    if s.kind in brep206.FREE:
        return False
    near = s.at(*c.at((a+b)/2))
    if s.kind == brep206.PLANE:
        if c.kind == LINE:
            return None
        return arc(start, near, end, s.at(*c.a), s.z, c.radius) if c.kind == CIRCLE else False
    if c.kind != LINE or min(map(abs, c.b)) > 1e-9:
        return False
    u, v = c.at(a)
    if abs(c.b[0]) > abs(c.b[1]):           # around the axis
        foot = dot(add(s.at(u, v), s.origin, -1), s.z)
        centre = add(s.origin, s.z, foot)
        return arc(start, near, end, centre, s.z, dist(centre, s.at(u, v)))
    if s.kind not in (brep206.TORUS, brep206.SPHERE):
        return None
    out = tuple(cos(u/s.scale[0])*p+sin(u/s.scale[0])*q for p, q in zip(s.x, s.y))
    return arc(start, near, end, add(s.origin, out, s.radius), cross(s.z, out), s.minor)


def _from_kernel(shape):
    """A solid of Open CASCADE. Closed walls and closed edges are cut first, as a native body has neither."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Line, GeomAbs_Plane, GeomAbs_Torus
    from OCP.ShapeUpgrade import ShapeUpgrade_ShapeDivideClosed, ShapeUpgrade_ShapeDivideClosedEdges
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_FORWARD, TopAbs_REVERSED, TopAbs_SOLID, TopAbs_VERTEX, TopAbs_WIRE
    from OCP.TopExp import TopExp, TopExp_Explorer
    from OCP.TopTools import TopTools_IndexedMapOfShape
    from OCP.TopoDS import TopoDS

    def below(s, kind):
        seen, held = TopExp_Explorer(s, kind), []
        while seen.More():
            held.append(seen.Current())
            seen.Next()
        return held
    for tool in (ShapeUpgrade_ShapeDivideClosed, ShapeUpgrade_ShapeDivideClosedEdges):
        cut = tool(shape)
        cut.Perform()
        shape = cut.Result()
    solids = below(shape, TopAbs_SOLID)
    need(len(solids) == 1, f'{len(solids)} solids')
    at = lambda p: (p.X(), p.Y(), p.Z())
    corners, names = TopTools_IndexedMapOfShape(), TopTools_IndexedMapOfShape()
    TopExp.MapShapes_s(solids[0], TopAbs_VERTEX, corners)
    TopExp.MapShapes_s(solids[0], TopAbs_EDGE, names)
    points = {i: at(BRep_Tool.Pnt_s(TopoDS.Vertex_s(corners.FindKey(i)))) for i in range(1, corners.Extent()+1)}
    edges, faces = {}, []
    for i in range(1, names.Extent()+1):
        e = TopoDS.Edge_s(names.FindKey(i).Oriented(TopAbs_FORWARD))
        if BRep_Tool.Degenerated_s(e):      # the tip of a cone
            continue
        a, b = (corners.FindIndex(f(e)) for f in (TopExp.FirstVertex_s, TopExp.LastVertex_s))
        c, bow = BRepAdaptor_Curve(e), None
        lo, hi = c.FirstParameter(), c.LastParameter()
        way = [at(c.Value(lo+(hi-lo)*k/8)) for k in range(9)]
        if c.GetType() == GeomAbs_Circle:
            bow = arc(points[a], way[4], points[b], at(c.Circle().Location()), at(c.Circle().Axis().Direction()), c.Circle().Radius())
        elif c.GetType() != GeomAbs_Line:
            bow = bend(way)                 # cutting a wall leaves a line or an arc as a spline
        edges[i] = Edge(a, b, bow)
    for f in below(solids[0], TopAbs_FACE):
        back = f.Orientation() == TopAbs_REVERSED
        f = TopoDS.Face_s(f.Oriented(TopAbs_FORWARD))
        s = BRepAdaptor_Surface(f)
        own, hold = s.GetType(), lambda q, sign=1: (at(q.Location()), tuple(sign*x for x in at(q.Axis().Direction())))
        # The normal of Open CASCADE is dS/du x dS/dv. Its frames may be left-handed, then it points to the axis.
        if own == GeomAbs_Plane:
            q = s.Plane()
            made = plane(*hold(q, (1 if q.Direct() else -1)*(-1 if back else 1)))
        elif own == GeomAbs_Cylinder:
            q = s.Cylinder()
            made = cylinder(*hold(q), q.Radius(), q.Direct() != back)
        elif own == GeomAbs_Cone:
            q = s.Cone()
            made = cone(*hold(q), q.RefRadius(), q.SemiAngle(), q.Direct() != back)
        elif own == GeomAbs_Torus:
            q = s.Torus()
            made = torus(*hold(q), q.MajorRadius(), q.MinorRadius(), q.Direct() != back)
        else:
            raise Open('a surface that is no plane, cylinder, cone or torus')
        loops = []
        for wire in below(f, TopAbs_WIRE):
            walk, ring = BRepTools_WireExplorer(TopoDS.Wire_s(wire), f), []
            while walk.More():
                e = walk.Current()
                ring.append((names.FindIndex(e), e.Orientation() == TopAbs_FORWARD))
                walk.Next()
            need(len(ring) == len(below(wire, TopAbs_EDGE)), 'a wire that does not run through')
            ring = [u for u in ring if u[0] in edges]
            loops.append([(e, not w) for e, w in ring[::-1]] if back else ring)
        faces.append((made, loops))
    return Body(points, edges, faces)


def neutral(volume):
    """Plain data of a body read by tools.brep206, or of a TopoDS solid where Open CASCADE is installed."""
    return _from_shape(volume) if isinstance(volume, brep206.Shape) else _from_kernel(volume)


# Comparison ----------------------------------------------------------------------------------

def same(h, k):
    """Volume and area by their ratio, the centroid in mm."""
    a, b = h.integrate(), k.integrate()
    return dict(volume=abs(b['volume']/a['volume']-1), area=abs(b['area']/a['area']-1), centroid_mm=dist(a['centroid'], b['centroid']))


def again(h):
    """Write a placed body anew. Returns the comparison, or the reason in `open`."""
    try:
        made = write(neutral(h))
        out = same(h, read(made)[1])
    except Open as why:
        return dict(open=str(why))
    return dict(out, faces=len(made.faces), bytes=len(made.records), equal=out['volume'] < 1e-7 and out['area'] < 1e-7
                and out['centroid_mm'] < 1e-5)


def part(raw):
    """[(kinds of surface, only lines and circles in the charts, comparison, box)] for each visible volume.

    The second is None for a body that the reader does not place."""
    cgm, _, history = brep206.extents(raw)
    book, out = brep206.walk(cgm), []
    for tag in brep206.current(book, history):
        kinds = None
        try:
            s = brep206.solid(book, tag)
            kinds = {brep206.surface(book, f.surface).kind for fs in s.shells.values() for f in fs}
            kinds = {brep206.NAMES[k] for k in kinds}
            need(kinds <= set(CODES), 'surfaces beyond this writer')
            h = brep206.shape(book, s)
            plain = all(c.kind in (LINE, CIRCLE) for c in h.curves.values())
            out.append((kinds, plain, again(h), _box(book, h)))
        except Open as why:
            out.append((kinds, None, dict(open=str(why)), None))
    return out


def counted(blob, at):
    """What `count` wrote, and the place behind it."""
    lead, at, n = blob[at], at+1, 0
    if lead >= 128:
        return lead-128, at
    need(lead and lead & 7 == 0 and lead <= 0x38, 'count')
    for k in range(3):
        if lead >> 3+k & 1:
            n, at = n | blob[at] << 8*k, at+1
    return n, at


def frame(cgm, book=None):
    """What stands around the records of any compact stream, against the records. Empty where nothing is found.

    Asked: does the head count them, are the shown bodies groups that are there, and is the last tag of the foot not
    below the last record. It may be above: a deleted record leaves its tag behind."""
    book = book or brep206.walk(cgm)
    need(cgm[book.end:book.end+1] == b'\x80', 'the records do not read to their end')
    at, bad = 5, []
    for _ in range(2):                          # one or two texts of the version
        at += 4+struct.unpack_from('<I', cgm, at)[0]
        try:
            n, p = counted(cgm, at+2)
            many, p = counted(cgm, p)
            need(many <= len(cgm)-p, 'list of shown bodies')
            shown = []
            for _ in range(many):
                tag, p = counted(cgm, p)
                shown.append(tag)
        except (Open, IndexError):
            continue
        if cgm[p:p+1] == b'\x17' and cgm[p+1] in (0, 1):
            break
    else:
        raise Open('head of the stream')
    if n != len(book.records):
        bad.append(f'the head counts {n} records, there are {len(book.records)}')
    if any(t not in book.records or book.records[t].kind != brep206.BODY for t in shown):
        bad.append('the head shows a body that is not there')
    last, _ = counted(cgm, book.end+1)
    if last < max(book.records):
        bad.append(f'the foot says {last} is the last tag, and {max(book.records)} is there')
    return bad


def held_box(r):
    """The six numbers of the box of a group, or None."""
    d = r.data[brep206.refs(r)[1]:]
    return struct.unpack_from('<6f', d, 5) if r.kind == brep206.BODY and len(d) == 31 and d[4] == 1 else None


def boxes(book, h, close=False):
    """Groups of a placed volume whose box does not hold all its corners. That holds for any part. `close`: the box has to
    be that of the faces and a margin, as in six of seven public bodies of lines and arcs. The others are wider."""
    bad, body = [], neutral(h) if close else None
    want = body and extent(body, charted(body))
    for r in book.records.values():
        box = held_box(r) if r.kind == brep206.BODY and brep206.refs(r)[0] == [h.solid.tag] else None
        slack = .002+1e-6*max(map(abs, box)) if box else 0.
        if box and any(not box[2*k]-slack <= p[k] <= box[2*k+1]+slack for p in h.places.values() for k in range(3)):
            bad.append(f'the box of body {r.tag} lies elsewhere')
        elif box and close and any(abs(x-y) > slack for k, (lo, hi) in enumerate(want) for x, y in zip(box[2*k:], (lo-MARGIN, hi+MARGIN))):
            bad.append(f'the box of body {r.tag} is not that of its faces')
    return bad


def _box(book, h):
    """Does the box of the native group follow from the plain body? None where there is none to compare."""
    groups = [r for r in book.records.values() if r.kind == brep206.BODY and brep206.refs(r)[0] == [h.solid.tag]]
    for r in groups:
        d = r.data[brep206.refs(r)[1]:]
        if len(d) == 31 and d[4] == 1:
            try:
                body = neutral(h)
                want = extent(body, charted(body))
            except Open:
                return None
            held = struct.unpack_from('<6f', d, 5)
            off = [lo-MARGIN-held[2*k] for k, (lo, _) in enumerate(want)]+[held[2*k+1]-hi-MARGIN for k, (_, hi) in enumerate(want)]
            return 'equal' if max(map(abs, off)) < .002 else 'native wider' if min(off) > -.002 else 'native narrower'
    return None


def _survey(row):
    from tools import corpus187
    try:
        return row['design_number'], row['producer'], part((corpus187.WORK/row['file']).read_bytes())
    except (Open, ValueError, IndexError, KeyError, struct.error) as why:
        return row['design_number'], row['producer'], str(why)


def last():
    """One save of each public design, the last of a chain where there is one."""
    from tools import corpus187
    index = corpus187._index()
    before, of = {a for a, _ in index['pairs']}, {}
    for key, r in sorted(index['parts'].items()):
        held = of.get(r['design_number'])
        if held is None or held in before and key not in before:
            of[r['design_number']] = key
    return [index['parts'][of[n]] for n in sorted(of)]


def survey(every=1, workers=2):
    from multiprocessing import Pool
    with Pool(workers) as pool:
        got = pool.map(_survey, last()[::every], chunksize=4)
    table, why, box = {}, Counter(), Counter()
    read_ = [q for q in got if not isinstance(q[2], str)]
    for design, producer, found in read_:
        for kinds, plain, r, held in found:
            if kinds is None or not kinds <= set(CODES):
                continue
            name = ('planes and cylinders' if kinds <= {'plane', 'cylinder'} else 'with spheres or patches' if kinds & {'sphere', 'patch'} else 'with cones or tori')+', ' + \
                {None: 'not placed by the reader', True: 'lines and circles', False: 'other curves too'}[plain]
            row = table.setdefault(name, [0, 0, set(), set(), dict(volume=0., area=0., centroid_mm=0.), 0])
            row[0] += 1
            row[1] += bool(r.get('equal'))
            row[2].add(design)
            row[3].add(producer)
            if 'open' in r:
                why[name, ' '.join(w for w in r['open'].split() if not w.strip('.,').isdigit())] += 1
            else:
                row[5] += 1
                row[4] = {k: max(v, r[k]) for k, v in row[4].items()}
            if held:
                box[held] += 1
    return dict(designs=len(got), designs_with_a_compact_stream=len(read_), visible_volumes=sum(len(f) for _, _, f in read_),
                bodies={n: dict(volumes=r[0], written=r[5], equal=r[1], off_by_at_most=r[4], designs=len(r[2]), producers=len(r[3]))
                        for n, r in sorted(table.items())},
                why_not={' | '.join(k): v for k, v in why.most_common()}, box_of_the_group=dict(box), catia_tested=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('part', help='a CATPart, or survey')
    parser.add_argument('--every', type=int, default=1, help='survey: only each n-th design. All take about five minutes')
    args = parser.parse_args(argv)
    if args.part == 'survey':
        out = survey(args.every)
    else:
        out = [dict(r, kinds=sorted(kinds or ())) for kinds, _, r, _ in part(Path(args.part).read_bytes())]
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    from tools.body232 import main as run
    run()
