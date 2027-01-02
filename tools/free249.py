"""H-249. Spheres, spline patches and edges of any shape for tools.body232: what an edge is in the chart of a face.

    python3 -m tools.free249 survey        every shown solid of R21 with such faces or edges, written anew and compared. Needs the
                                           index of tools.corpus187. In parts with --every 4 --first 0

A caller gives an edge as it lies in space. Here it is laid into the chart of both faces. Where it runs straight there, as on the
rim of a patch or around a sphere, it is a line of class 18. Else it is a curve of class 20: knots, and at each of them the place
with two derivatives, one quintic between two knots. That is what CATIA puts there. Both curves of an edge have one parameter.

`Way` is an edge in space, `Trace` the same edge in one chart, `face` lays the loops of a face, `settle` gives each edge its
parameter and its two curves, `fill` cuts a face into triangles for the display. All in mm. Nothing of this was opened in CATIA.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict, namedtuple
from dataclasses import replace
from functools import lru_cache
import json
from math import atan2, ceil, cos, dist, fsum, hypot, pi, sin, sqrt
import struct

from tools import body232, brep206, freeform216
from tools.brep206 import CIRCLE, JET, LINE, PLANE, SPHERE, Open, Pcurve, add, cross, dot, need

PATCH = freeform216.PATCH
TRACE = 0                          # in place of the class of a curve, until `settle` has chosen one
CROSSING, TIE = 0x23, 0x25         # two curves of class 20 with one parameter, and one of them beside a line
FIT = 1e-6                         # mm between an edge and its curve in a chart. Native edges state some 4e-6
FLAT = 1e-6                        # mm by which a straight curve of a chart may be off
MOST = 1500                        # knots of one curve. Native ones have up to some hundred
SMOOTH = 1e-3                      # radians. Above it an edge has a corner
TOLERANCE = body232.TOLERANCE
GAUSS = brep206.GAUSS[8]

Spline = namedtuple('Spline', 'degree knots many poles weights', defaults=(None,))      # a curve, or a net with two of each of the first three


def spline(degree, knots, many, poles, weights=None):
    """The shape of an edge, in the place of an arc. It runs from the start of the edge to its end. Poles are points in mm."""
    return Spline(degree, tuple(knots), tuple(many), tuple(map(tuple, poles)), weights and tuple(weights))


def flat(degree, knots, many, n, what):
    """Each knot as often as it counts."""
    need(isinstance(degree, int) and 1 <= degree <= 25, f'degree of {what}')
    need(len(knots) == len(many) >= 2 and all(a < b for a, b in zip(knots, knots[1:])), f'knots of {what}')
    brep206.sound(*knots)
    need(all(isinstance(m, int) and 1 <= m <= degree+(i in (0, len(many)-1)) for i, m in enumerate(many)), f'multiplicities of {what}')
    need(sum(many) == n+degree+1, f'{what}: {n} poles, and the knots ask for {sum(many)-degree-1}')
    return tuple(float(k) for k, m in zip(knots, many) for _ in range(m))


def homogeneous(poles, weights, what):
    need(weights is None or len(weights) == len(poles), f'weights of {what}')
    out = []
    for p, w in zip(poles, weights or [1.]*len(poles)):
        need(len(p) == 3 and 0 < w < 1e6, f'poles of {what}')
        brep206.sound(*p)
        out.append((*(float(w*x) for x in p), float(w)))
    return tuple(out)


@lru_cache(maxsize=1024)
def patch(net):
    """The surface of class 34 from plain data, as tools.freeform216 evaluates it.

    Its chart is in mm as in native parts: knots that run much faster or slower than the surface are stretched."""
    need(net is not None and all(len(q) == 2 for q in net[:3]), 'a patch has degree, knots and multiplicities for u and for v')
    rows, weights = net.poles, net.weights
    need(rows and len({len(r) for r in rows}) == 1 and (weights is None or [len(r) for r in weights] == [len(r) for r in rows]), 'poles of a patch')
    knots = [tuple(map(float, k)) for k in net.knots]
    flats = [flat(p, k, m, n, 'a patch') for p, k, m, n in zip(net.degree, knots, net.many, (len(rows), len(rows[0])))]
    need(all(m[0] == m[-1] == p+1 for p, m in zip(net.degree, net.many)), 'a patch whose knots are not full at its ends')
    poles = tuple(homogeneous(r, w, 'a patch') for r, w in zip(rows, weights or [None]*len(rows)))
    s = freeform216.Patch(0, tuple(net.degree), tuple(flats), poles, (knots[0][0], knots[0][-1], knots[1][0], knots[1][-1]), tuple(knots))
    # 13,619 native patches: degree up to 5, and two derivatives at every knot. Another one is replaced by one of this kind.
    rough = [p > 5 or any(p-q < 2 for q in m[1:-1]) for p, m in zip(net.degree, net.many)]
    if any(rough):
        try:
            s = smooth(s, rough)
        except Open as why:
            raise Open(f'a patch of degree {net.degree[0]} and {net.degree[1]} that no smooth one of degree 5 follows, cut it at its inner knots: {why}') from None
        knots, flats = list(s.knots), list(s.flat)
    (lo, hi), (low, top) = s.domain[:2], s.domain[2:]
    seen = [s.partials(lo+(hi-lo)*i/8, low+(top-low)*j/8) for i in (1, 3, 5, 7) for j in (1, 3, 5, 7)]
    for k in (0, 1):
        pace = sum(sqrt(dot(d[k], d[k])) for d in seen)/len(seen)
        need(pace > 0, 'a patch without extent')
        if not .5 < pace < 2:
            first = knots[k][0]
            move = lambda t, first=first, pace=pace: (t-first)*pace
            knots[k], flats[k] = tuple(map(move, knots[k])), tuple(map(move, flats[k]))
            need(all(a < b for a, b in zip(knots[k], knots[k][1:])), 'knots of a patch')
    return replace(s, flat=tuple(flats), knots=tuple(knots), domain=(knots[0][0], knots[0][-1], knots[1][0], knots[1][-1]))


def turned(s):
    """u and v exchanged."""
    return replace(s, degree=s.degree[::-1], flat=s.flat[::-1], poles=tuple(zip(*s.poles)), domain=s.domain[2:]+s.domain[:2], knots=s.knots[::-1])


def paced(knots, pace):
    """The place of each knot by the way that is gone, and the parameter for such a place."""
    gone, pieces = [0.], []
    for a, b in zip(knots, knots[1:]):
        h = (b-a)/8
        for k in range(8):
            p, q = a+h*k, b if k == 7 else a+h*(k+1)
            size = fsum(w*pace((p+q)/2+x*h/2)*h/2 for x, w in GAUSS)
            rows = []
            for t, way in ((p, 1e-4*h), (q, -1e-4*h)):      # both ends from within, because the pace can jump in its slope at a knot
                x, y, z = (pace(min(b-1e-12*h, t+way*n)) for n in range(3))
                need(x > 0, 'it stands still')
                rows.append((t, 0., 1/x, 0., -(-3*x+4*y-z)/(2*way)/x**3, 0.))
            pieces.append(Pcurve(0, JET, 0, tuple(rows), knots=(gone[-1], gone[-1]+size)))
            gone.append(gone[-1]+size)
    return gone[::8], lambda x: min(knots[-1], max(knots[0], pieces[min(max(bisect_right(gone, x)-1, 0), len(pieces)-1)].at(x)[0]))


def smooth(s, rough):
    """A patch of degree 5 with two derivatives everywhere within FIT of s, by the length along it. Only the directions `rough` change.

    Where the weights are a product of one row and one column, each direction goes alone. So a spline that was turned keeps
    its own poles along the spline. Else both directions are taken anew."""
    for k in (0, 1):
        (lo, hi), (low, top), near = s.domain[2*k:2*k+2], s.domain[2-2*k:4-2*k], 1e-9*(s.domain[2*k+1]-s.domain[2*k])
        for t in s.knots[k][1:-1]:
            for x in (low+(top-low)*i/7 for i in range(8)):
                a, b = (s.partials(*((q, x) if k == 0 else (x, q)))[k] for q in (t-near, t))
                sizes = sqrt(dot(a, a)), sqrt(dot(b, b))
                need(min(sizes) < 1e-9 or dist([x/sizes[0] for x in a], [x/sizes[1] for x in b]) < SMOOTH, 'it has a crease')
    w = [[p[3] for p in row] for row in s.poles]
    if all(abs(w[i][j]*w[0][0]-w[i][0]*w[0][j]) < 1e-12*w[i][j]*w[0][0] for i in range(len(w)) for j in range(len(w[0]))):
        for k in (0, 1):
            if rough[k]:
                s = s if k == 0 else turned(s)
                s = _lanes(s)
                s = s if k == 0 else turned(s)
        return s
    return woven(s, s.knots)


def woven(s, knots, even=False):
    """The same for any surface with `at` and `partials`, between the first and the last of its knots in both directions.

    `even`: its chart is in mm already and stays. Lanes first for one direction at some places of the other, which gives the new knots. Then the net of all."""
    (lo, *_, hi), (low, *_, top) = knots
    at = lambda k, t, x: s.at(t, x) if k == 0 else s.at(x, t)
    cuts, backs = [], []
    for k in (0, 1):
        a, b = ((low, top), (lo, hi))[k]
        beside = [a+(b-a)*x for x in (0., .04, .13, .25, .37, .5, .63, .75, .87, .96, 1.)]
        pace = lambda t: fsum(sqrt(dot(d, d)) for d in (s.partials(*((t, x) if k == 0 else (x, t)))[k] for x in beside[1:-1]))/9
        places, back = (knots[k], lambda t: t) if even else paced(knots[k], pace)
        found, _ = quintic(lambda t: [x for y in beside for x in at(k, back(t), y)], places, FIT/3, 200)
        cuts.append(found)
        backs.append(back)
    grid = [a+(b-a)*x for a, b in zip(cuts[1], cuts[1][1:]) for x in NODES]
    _, lanes = quintic(lambda t: [x for y in grid for x in s.at(backs[0](t), backs[1](y))], cuts[0], None)
    rows = []
    for lane in lanes:
        held = {y: lane[3*n:3*n+3] for n, y in enumerate(grid)}
        rows.append(quintic(lambda t: held[t], cuts[1], None)[1])
    out = _made(cuts, [[(*p, 1.) for p in row] for row in rows])
    for x in (.11, .29, .5, .71, .89):
        for y in (.17, .5, .83):
            a, b = (q[0]+(q[-1]-q[0])*z for q, z in zip(cuts, (x, y)))
            need(dist(out.at(a, b), s.at(backs[0](a), backs[1](b))) < FIT, 'both directions at once miss it')
    return out


def _made(knots, poles, s=None):
    each = lambda row: tuple(k for i, k in enumerate(row) for _ in range(6 if i in (0, len(row)-1) else 3))
    return freeform216.Patch(0, (5, s.degree[1] if s else 5), (each(knots[0]), s.flat[1] if s else each(knots[1])), tuple(map(tuple, poles)),
                             (knots[0][0], knots[0][-1], knots[1][0], knots[1][-1]), tuple(map(tuple, knots)))


def _lanes(s):
    """The same for u alone: every column of poles is a curve."""
    n, c = len(s.poles[0]), [p[3]/s.poles[0][0][3] for p in s.poles[0]]

    def both(t):
        i, row, slope = s.basis(s.flat[0], s.degree[0], t)
        out = []
        for j in range(n):
            p, d = ([fsum(w*s.poles[i+k][j][x] for k, w in enumerate(q)) for x in range(4)] for q in (row, slope))
            here = [x/p[3] for x in p[:3]]
            out.append((here, [(x-y*d[3])/p[3] for x, y in zip(d, here)]))
        return out
    places, back = paced(s.knots[0], lambda t: fsum(sqrt(dot(d, d)) for _, d in both(t))/n)
    knots, lanes = quintic(lambda t: [x for p, _ in both(back(t)) for x in p], places, FIT/3, 200)
    return _made((knots, s.knots[1]), [[(*(w*x for x in lane[3*j:3*j+3]), w) for j, w in enumerate(c)] for lane in lanes], s)


def taken(s, loops):
    """A patch for a face on another free surface that is read, such as a rolling ball or a sweep: the part of it that the face needs.

    `loops`: (chart curve, from, to) of every edge."""
    knots = []
    for k, (lo, hi) in enumerate(reach([[(None, True, c, a, b) for c, a, b in loops]])):
        need(hi-lo > TOLERANCE, 'a face without width')
        knots.append((lo, *(x for x in sorted({*s.breaks[k]}) if lo+1e-6 < x < hi-1e-6), hi))
    try:
        return woven(s, knots, True)
    except Open as why:
        raise Open(f'surface {brep206.NAMES[s.kind]}, and no patch follows it: {why}') from None


def plain(s, outside):
    """A patch as tools.freeform216 reads it, back as plain data."""
    weights = [[p[3] for p in row] for row in s.poles]
    return body232.patch(s.degree, s.knots, [[row.count(k) for k in knots] for knots, row in zip(s.knots, s.flat)],
                         [[tuple(x/p[3] for x in p[:3]) for p in row] for row in s.poles], weights if any(w != 1 for row in weights for w in row) else None, outside)


# Splines from any curve ------------------------------------------------------------------------

NODES = 0., .1, .35, .65, .9, 1.


def _lagrange():
    """Weights of six values for the value and two derivatives at 0 and at 1 of the quintic through them, and for its values between."""
    def poly(i):
        out = [1.]
        for j, x in enumerate(NODES):
            if j != i:
                out = [(a-x*b)/(NODES[i]-x) for a, b in zip([0., *out], [*out, 0.])]
        return out                                          # from the constant up
    rows = [poly(i) for i in range(6)]
    derive = lambda q: [k*a for k, a in enumerate(q)][1:]
    value = lambda q, x: fsum(a*x**k for k, a in enumerate(q))
    return [[[value(q, x) for q in step] for x in (0., 1.)] for step in (list(map(derive, rows)), [derive(derive(q)) for q in rows])]


FIRST, SECOND = _lagrange()


def quintic(f, cuts, close, most=MOST):
    """Knots and poles of a curve of degree 5 with two derivatives everywhere that runs within `close` of f, a row of numbers by t.

    Each inner knot counts three times, as in native parts. With close None the knots stay as they are."""
    held, cuts = {}, list(cuts)
    dim = len(f(cuts[0]))

    def six(a, b):
        if (a, b) not in held:
            row = [f(a+(b-a)*x) for x in NODES]
            turn = lambda w, h: [fsum(k*p[i] for k, p in zip(w, row))/h for i in range(dim)]
            held[a, b] = row[0], row[-1], *(tuple(turn(FIRST[k], b-a) for k in (0, 1))), *(tuple(turn(SECOND[k], (b-a)**2) for k in (0, 1)))
        return held[a, b]
    done = set()
    while True:
        need(len(cuts) < most, 'a curve that bends too sharply')
        pieces = [six(a, b) for a, b in zip(cuts, cuts[1:])]
        mean = lambda p, q: p if q is None else q if p is None else [(x+y)/2 for x, y in zip(p, q)]
        ends = [None, *pieces], [*pieces, None]
        jets = [((right or left)[0 if right else 1], mean(left and left[3], right and right[2]), mean(left and left[5], right and right[4])) for left, right in zip(*ends)]
        poles, bad = [], []
        for n, (a, b) in enumerate(zip(cuts, cuts[1:])):
            h, (p, d, e), (q, g, k) = b-a, jets[n], jets[n+1]
            lane = [p, [x+h*y/5 for x, y in zip(p, d)], [x+2*h*y/5+h*h*z/20 for x, y, z in zip(p, d, e)],
                    [x-2*h*y/5+h*h*z/20 for x, y, z in zip(q, g, k)], [x-h*y/5 for x, y in zip(q, g)], q]
            poles.append(lane)
            if close is None or (a, b, *map(tuple, (d, e, g, k))) in done:
                continue
            for x in (.2, .5, .8):
                w = [_binom*x**i*(1-x)**(5-i) for i, _binom in enumerate((1, 5, 10, 10, 5, 1))]
                there = f(a+h*x)
                if max(abs(fsum(c*r[i] for c, r in zip(w, lane))-there[i]) for i in range(dim)) > close:
                    bad.append(n)
                    break
            else:
                done.add((a, b, *map(tuple, (d, e, g, k))))
        if not bad:
            break
        for n in reversed(bad):
            need(cuts[n+1]-cuts[n] > 1e-7*(cuts[-1]-cuts[0]), 'a curve that bends too sharply')
            cuts.insert(n+1, (cuts[n]+cuts[n+1])/2)
    out = poles[0][:3]
    for a, b, c, old, new in zip(cuts, cuts[1:], cuts[2:], poles, poles[1:]):
        out += [old[3], [((c-a)*x-(c-b)*y)/(b-a) for x, y in zip(old[4], old[3])], new[2]]
    return tuple(cuts), [tuple(p) for p in out+poles[-1][3:]]


def along(s, c, a, b):
    """The spline of an edge that lies on a surface s as the chart curve c from a to b."""
    cuts = [0., *((t-a)/(b-a) for _, t in brep206.crossed(c, a, b, s.breaks)[:-1]), 1.]
    size = max(1e-3, fsum(dist(s.at(*c.at(a+(b-a)*k/16)), s.at(*c.at(a+(b-a)*(k+1)/16))) for k in range(16)))
    kept = [0.]
    for t in cuts[1:-1]:
        if t-kept[-1] > 1e-6 and 1-t > 1e-6:
            kept.append(t)
    knots, poles = quintic(lambda t: s.at(*c.at(a+(b-a)*min(1., max(0., t/size)))), [t*size for t in (*kept, 1.)], FIT/10)
    return spline(5, knots, [6, *[3]*(len(knots)-2), 6], poles)


# Edges in space --------------------------------------------------------------------------------

class Way:
    """An edge with a parameter that grows from its start to its end."""
    def __init__(self, body, name):
        self.name, e = name, body.edges[name]
        self.ends, self.poles, shape = (body.points[e.start], body.points[e.end]), None, e.arc
        if isinstance(shape, Spline):
            what = f'edge {name}'
            self.flat, self.degree = flat(shape.degree, shape.knots, shape.many, len(shape.poles), what), shape.degree
            self.poles = homogeneous(shape.poles, shape.weights, what)
            lo, hi = self.flat[self.degree], self.flat[-self.degree-1]
            need(lo < hi, f'knots of {what}')
            self.breaks = (lo, *(float(k) for k in shape.knots if lo < k < hi), hi)
            need(all(dist(self.at(t), p) < TOLERANCE for t, p in zip((lo, hi), self.ends)), f'{what} misses its corners')
            self.count = max(2, ceil(12/(len(self.breaks)-1)))
            self._smooth()
            return
        self.breaks = 0., 1.
        self.x = None
        if shape is None:
            self.step, self.count = add(self.ends[1], self.ends[0], -1), 8
        else:
            self.turn, self.centre = body232.sweep(body, e), shape.centre
            self.x = add(self.ends[0], shape.centre, -1)
            self.y, self.count = cross(shape.axis, self.x), max(8, ceil(self.turn*8/pi))

    def _smooth(self):
        for t in self.breaks[1:-1]:
            near = 1e-9*(self.breaks[-1]-self.breaks[0])
            a, b = self.both(t-near)[1], self.both(t)[1]
            a, b = (body232.unit(v, f'edge {self.name} stands still') for v in (a, b))
            need(dist(a, b) < SMOOTH, f'edge {self.name} has a corner, cut it there')

    def both(self, t):
        """The point and its derivative."""
        if self.poles:
            i, row, slope = freeform216.Patch.basis(self.flat, self.degree, t)
            p, d = ([fsum(w*self.poles[i+k][c] for k, w in enumerate(q)) for c in range(4)] for q in (row, slope))
            here = tuple(x/p[3] for x in p[:3])
            return here, tuple((x-y*d[3])/p[3] for x, y in zip(d, here))
        if self.x is None:
            return add(self.ends[0], self.step, t), self.step
        c, s, w = cos(t*self.turn), sin(t*self.turn), self.turn
        return tuple(o+c*a+s*b for o, a, b in zip(self.centre, self.x, self.y)), tuple(w*(c*b-s*a) for a, b in zip(self.x, self.y))

    def at(self, t):
        return self.both(t)[0]

    def marks(self):
        return [a+(b-a)*k/self.count for a, b in zip(self.breaks, self.breaks[1:]) for k in range(self.count)]+[self.breaks[-1]]


# An edge in a chart ------------------------------------------------------------------------------

def room(chart):
    """Where an edge may run in the chart of a patch: the tolerance beyond its rim, but not where that is one point."""
    shut = {(k, way) for k, _, way, _ in chart.tips}
    return tuple(x if (i//2, way) in shut else x+way*TOLERANCE for i, (x, way) in enumerate(zip(chart.s.domain, (-1, 1, -1, 1))))


def seek(s, p, at, bounds):
    """The point of a patch next to p, from a guess. Gauss and Newton, held inside of the bounds."""
    (lo, hi), (low, top) = bounds[:2], bounds[2:]
    u, v = min(hi, max(lo, at[0])), min(top, max(low, at[1]))
    for _ in range(50):
        here, du, dv = s.derive(u, v)
        w = add(p, here, -1)
        a, b, c, d, e = dot(du, du), dot(du, dv), dot(dv, dv), dot(w, du), dot(w, dv)
        size = a*c-b*b
        if size <= 1e-16*max(a*c, 1e-300):      # a side that is one point
            x, y = (d/a if a > 1e-20 else 0.), (e/c if c > 1e-20 else 0.)
        else:
            x, y = (d*c-e*b)/size, (e*a-d*b)/size
        q, r = min(hi, max(lo, u+x)), min(top, max(low, v+y))
        if q != u+x and c > 1e-20:              # on the rim the other number has to follow it alone
            r = min(top, max(low, v+(e-b*(q-u))/c))
        elif r != v+y and a > 1e-20:
            q = min(hi, max(lo, u+(d-b*(r-v))/a))
        moved = abs(q-u)+abs(r-v)
        u, v = q, r
        if moved < 1e-13*max(hi-lo, top-low, abs(u), abs(v)):
            break
    return u, v


def nearest(s, p, grid, bounds):
    """The same without a guess. `grid` keeps the points that are tried first."""
    if not grid:
        (lo, hi), (low, top) = s.domain[:2], s.domain[2:]
        n, m = (min(24, max(6, 2*(len(k)-1)+1)) for k in s.knots)
        grid += [(s.at(u, v), (u, v)) for u in (lo+(hi-lo)*i/(n-1) for i in range(n)) for v in (low+(top-low)*j/(m-1) for j in range(m))]
    best = None
    for _, at in sorted(grid, key=lambda q: dist(q[0], p))[:5]:
        found = seek(s, p, at, bounds)
        far = dist(s.at(*found), p)
        if best is None or far < best[0]:
            best = far, found
        if far < 1e-7:
            break
    return best[1]


def tips(chart):
    """Where a chart closes to a point: [(0 for a fixed u or 1 for a fixed v, its value, +1 at the upper end of the chart, the point)]."""
    s = chart.s
    if chart.kind == SPHERE:
        return [(1, k*s.minor*pi/2, k, add(s.origin, s.z, k*s.minor)) for k in (1, -1)]
    if chart.kind == brep206.CONE:
        return [(1, 0., -1, s.origin)] if chart.tip else []
    if chart.kind != PATCH:
        return []
    point, lanes = lambda p: tuple(x/p[3] for x in p[:3]), (s.poles, list(zip(*s.poles)))
    return [(k, s.domain[2*k+(way > 0)], way, point(rows[i][0])) for k, rows in enumerate(lanes) for i, way in ((0, -1), (-1, 1))
            if all(dist(point(p), point(rows[i][0])) < 1e-6 for p in rows[i])]


class Trace:
    """An edge in the chart of a face, with the parameter of the edge in space."""
    kind, pace = TRACE, None

    def __init__(self, chart, way):
        self.chart, self.way, self.shift, self.marks = chart, way, (0., 0.), way.marks()
        self.tips = [next((t for t in chart.tips if dist(t[3], p) < TOLERANCE), None) for p in way.ends]
        rows = self.marks[bool(self.tips[0]):len(self.marks)-bool(self.tips[1])]
        m = len(rows)//2
        out = {rows[m]: chart.to(way.at(rows[m]))}
        for part in (rows[m+1:], rows[:m][::-1]):
            last = rows[m]
            for t in part:
                self._next(out, last, t)
                last = t
        self.rows = [(t, *out[t]) for t in sorted(out)]
        self._straight(FLAT)
        if any(self.tips) and self.pace is None:    # natives say so up to some 1e-5 mm beside it
            self._straight(TOLERANCE/2)
        for end, t, k in ((self.tips[0], self.marks[0], 0), (self.tips[1], self.marks[-1], -1)):
            if end:
                # There one point has every place along the closed side. Only a curve that runs straight into it says which.
                need(self.pace == 'line' and self.still == 1-end[0], f'edge {way.name} runs askew into a point where its surface closes')
                q = (t, self.rows[0][1], end[1]) if end[0] else (t, end[1], self.rows[0][2])
                self.rows.insert(0, q) if k == 0 else self.rows.append(q)
        self.far = max(dist(chart.s.at(u, v), way.at(t)) for t, u, v in self.rows)
        need(self.far < TOLERANCE, f'edge {way.name} does not lie on both its faces')

    def _next(self, out, last, t, depth=0):
        """The place of t, that runs on from the one before it."""
        found = self.chart.near(self.way.at(t), out[last])
        step = abs(found[0]-out[last][0])
        limit = self.chart.s.turns[0]
        if limit and step > limit/6:
            need(depth < 9, f'edge {self.way.name} runs through a point where its surface closes')
            self._next(out, last, (last+t)/2, depth+1)
            self._next(out, (last+t)/2, t, depth+1)
        else:
            out[t] = found

    def _straight(self, close):
        """Is it a line of the chart? Then `still` is the coordinate that stays, or None for a line askew."""
        rows = self.rows
        for k in (1, 0):
            held = [q[1+k] for q in rows]
            if max(held)-min(held) < close and abs(rows[-1][2-k]-rows[0][2-k]) > FLAT:
                value = (max(held)+min(held))/2
                value = next((x for x in self.chart.lines[k] if abs(x-value) < close), value)
                ends = [q[2-k] for q in rows]
                if all((b-a)*(ends[-1]-ends[0]) > 0 for a, b in zip(ends, ends[1:])):
                    self.pace, self.still = 'line', k
                    self.rows = [(t, u, value) if k else (t, value, v) for t, u, v in rows]
                    return
        (_, *p), (_, *q) = rows[0], rows[-1]
        size = dist(p, q)
        if size > 1e-3 and not any(self.tips):
            d = (q[0]-p[0])/size, (q[1]-p[1])/size
            along = [(u-p[0])*d[0]+(v-p[1])*d[1] for _, u, v in rows]
            if all(abs((u-p[0])*d[1]-(v-p[1])*d[0]) < FLAT for _, u, v in rows) and all(a < b for a, b in zip(along, along[1:])):
                self.pace, self.still, self.way_, self.first = 'line', None, d, tuple(p)

    def raw(self, t):
        """The place without the turns that the loop adds."""
        rows = self.rows
        i = min(max(bisect_right(rows, t, key=lambda q: q[0])-1, 0), len(rows)-2)
        (a, *p), (b, *q) = rows[i], rows[i+1]
        for row in (rows[i], rows[i+1]):
            if row[0] == t:
                return tuple(row[1:])
        w = (t-a)/(b-a)
        guess = tuple(x+w*(y-x) for x, y in zip(p, q))
        found = self.chart.near(self.way.at(t), guess)
        if self.pace == 'line' and self.still is not None:
            found = (guess[0], found[1]) if self.still == 0 else (found[0], guess[1])
        return found

    def at(self, t):
        u, v = self.raw(t)
        return u+self.shift[0], v+self.shift[1]

    def rate(self, t):
        """Derivative of the place by the parameter of the edge: what of its direction lies in the surface."""
        _, d = self.way.both(t)
        x, y = self.chart.s.partials(*self.raw(t))
        a, b, c, p, q = dot(x, x), dot(x, y), dot(y, y), dot(d, x), dot(d, y)
        if self.pace == 'line' and self.still is not None:
            return (0., q/c) if self.still == 0 else (p/a, 0.)
        size = a*c-b*b
        need(size > 1e-12*a*c, f'edge {self.way.name} runs through a point where its surface closes')
        return (p*c-q*b)/size, (q*a-p*b)/size

    def path(self):
        """The curve as points, with chords that lie within a quarter of the tolerance."""
        if self.pace == 'line':
            return [self.at(self.rows[0][0]), self.at(self.rows[-1][0])]
        out = []

        def between(s, p, t, q, depth):
            m = (s+t)/2
            r = self.at(m)
            if depth < 7 and dist(r, tuple((x+y)/2 for x, y in zip(p, q))) > TOLERANCE/4:
                between(s, p, m, r, depth+1)
                between(m, r, t, q, depth+1)
            else:
                out.append(q)
        row = [(t, self.at(t)) for t, *_ in self.rows]
        out.append(row[0][1])
        for (s, p), (t, q) in zip(row, row[1:]):
            between(s, p, t, q, 0)
        return out


# Loops of a face ---------------------------------------------------------------------------------

class Laid:
    """One edge of a loop in the chart: a curve that body232 knows, or a trace. It can be moved by whole turns."""
    def __init__(self, body, chart, name, forward):
        self.name, self.forward, self.edge, self.body, self.chart = name, forward, body.edges[name], body, chart
        self.trace = None
        try:
            need(chart.kind not in (SPHERE, PATCH) and not isinstance(self.edge.arc, Spline), 'laid here')
            self.start = chart.to(body.points[self.edge.start])
            if chart.tip and abs(self.start[1]) < TOLERANCE:    # the tip of a cone has the angle from which it is reached
                self.start = chart.to(body.points[self.edge.end])[0], self.start[1]
            self.place()
        except Open:
            self.trace = Trace(chart, Way(body, name))         # raises for an edge that is not on the surface

    def place(self):
        self.held = body232.flat(self.chart, self.body, self.edge) if self.chart.kind == PLANE else body232.round_(self.chart, self.body, self.edge, self.start)

    def move(self, d):
        if self.trace:
            self.trace.shift = add(self.trace.shift, d)
        elif any(d):
            self.start = add(self.start, d)
            self.place()

    @property
    def row(self):
        """(curve, parameter at the start of the edge, and at its end)."""
        return (self.trace, self.trace.marks[0], self.trace.marks[-1]) if self.trace else self.held

    def ends(self):
        """Where the loop comes to it and leaves it."""
        c, a, b = self.row
        return (c.at(a), c.at(b))[::1 if self.forward else -1]

    def path(self):
        c, a, b = self.row
        if self.trace:
            out = c.path()
        elif c.kind == LINE:
            out = [c.at(a), c.at(b)]
        else:
            n = max(2, ceil(abs(b-a)/sqrt(2*TOLERANCE*c.radius)))
            out = [c.at(a+(b-a)*k/n) for k in range(n+1)]
        return out[::1 if self.forward else -1]


def chain(chart, ring, i):
    """Move the edges of a loop by whole turns until each begins where the one before it ends."""
    turns, at = chart.s.turns, None
    for q in [*ring, ring[0]]:
        first, last = q.ends()
        if at is not None:
            d = tuple(t*round((a-b)/t) if t else 0. for a, b, t in zip(at, first, turns))
            off = dist(at, add(first, d))
            if off >= TOLERANCE:
                tip = next((t for t in chart.tips if abs(at[t[0]]-t[1]) < TOLERANCE > abs(first[t[0]]-t[1])), None)
                need(tip, f'a loop of face {i} jumps in its chart by {off:.3g} mm')
                # The material lies on the left. So the way along the closed side is known, and with it the turn.
                k, way = 1-tip[0], tip[2]*(-1 if tip[0] else 1)
                if turns[k]:
                    d = tuple(way*((first[j]-at[j])*way % turns[j])-(first[j]-at[j]) if j == k else 0. for j in (0, 1))
            if q is ring[0]:
                need(hypot(*d) < TOLERANCE, f'a loop of face {i} goes once around its axis, cut the wall in two')
                break
            q.move(d)
            first, last = q.ends()
        at = last


def signed(path):
    return fsum(p[0]*q[1]-p[1]*q[0] for p, q in zip(path, path[1:]+path[:1]))/2


def _in(path, p):
    """Does a closed row of points go around p?"""
    return sum((b > p[1]) != (d > p[1]) and a+(p[1]-b)*(c-a)/(d-b) > p[0] for (a, b), (c, d) in zip(path, path[1:]+path[:1])) % 2 == 1


def lay(body, chart, loops, i):
    """The loops of a face as body232.face gives them, the outer one first, and the points of each loop."""
    rings = []
    for ring in loops:
        ring = [Laid(body, chart, e, w) for e, w in ([(e, not w) for e, w in ring[::-1]] if chart.flip else ring)]
        if chart.kind != PLANE:
            chain(chart, ring, i)
        rings.append(ring)
    paths = [[p for q in ring for p in q.path()] for ring in rings]
    if chart.kind == PATCH:                     # its chart ends at the rim. A loop beyond it lies one turn aside
        for ring, path in zip(rings, paths):
            for k, t in enumerate(chart.s.turns):
                lo, hi = chart.s.domain[2*k:2*k+2]
                d = t and next((d for d in (0., t, -t) if all(lo-TOLERANCE < p[k]+d < hi+TOLERANCE for p in path)), None)
                need(not t or d is not None, f'face {i} crosses the seam of its patch, cut it there')
                if d:
                    for q in ring:
                        q.move((d, 0.) if k == 0 else (0., d))
                    path[:] = [(p[0]+d, p[1]) if k == 0 else (p[0], p[1]+d) for p in path]
    sizes = [signed(path) for path in paths]
    outer = [k for k, a in enumerate(sizes) if a > 0]
    need(len(outer) == 1 and fsum(sizes) > 0, f'the loops of face {i} do not run as its side says')
    first = outer[0]
    for k, (ring, path) in enumerate(zip(rings, paths)):
        if k != first and chart.kind != PLANE:          # a hole stands in the turn of its outline
            for d in ((a, b) for a in _turns(chart, 0) for b in _turns(chart, 1)):
                if _in(paths[first], add(path[0], d)):
                    for q in ring if any(d) else ():
                        q.move(d)
                    path[:] = [add(p, d) for p in path]
                    break
    order = [first, *(k for k in range(len(rings)) if k != first)]
    return [rings[k] for k in order], [paths[k] for k in order]


def done(chart, rings, paths, i):
    wrong = crossing(rings, paths)
    need(not wrong, f'face {i}: {wrong}')
    return chart, [[(q.name, q.forward, *q.row) for q in ring] for ring in rings]


def _turns(chart, k):
    t = chart.s.turns[k]
    return (0., t, -t) if t else (0.,)


def axes(body, surface, loops):
    """Directions for the axis of a sphere: none may run through the face, and natives have their edges along its circles."""
    edges = [body.edges[e] for ring in loops for e, _ in ring]
    c = surface.at
    out = [surface.axis]+[e.arc.axis for e in edges if isinstance(e.arc, body232.Arc)]
    corners = [add(body.points[v], c, -1) for e in edges for v in e[:2]]
    out += corners+[cross(p, q) for p, q in zip(corners[::2], corners[1::2])]
    middle = tuple(map(fsum, zip(*corners)))
    for a in (middle, *out[1:4]):
        if dot(a, a) > 1e-12:
            a = body232.unit(a, 'direction')
            b = body232.across(a)
            d = cross(a, b)
            out += [b, d, add(b, d), add(b, d, -1)]
    seen = []
    for v in out:
        if dot(v, v) > 1e-12:
            v = body232.unit(v, 'direction')
            if all(abs(dot(v, w)) < 1-1e-12 for w in seen):
                seen.append(v)
    return seen


def face(body, i):
    """(chart, loops) of a face that body232 leaves to this module."""
    surface, loops = body.faces[i]
    points = [body.points[v] for ring in loops for e, _ in ring for v in body.edges[e][:2]]
    if surface.kind != 'sphere':
        chart = body232.Chart(surface, points)
        return done(chart, *lay(body, chart, loops, i), i)
    best, why = None, []
    for z in axes(body, surface, loops):
        try:
            chart = body232.Chart(surface._replace(axis=z), points)
            rings, paths = lay(body, chart, loops, i)
        except Open as stop:
            why.append(str(stop))
            continue
        askew = sum(q.trace.pace is None for ring in rings for q in ring)
        if best is None or askew < best[0]:
            best = askew, chart, rings, paths
        if not askew:
            break
    if best is None:
        off = [w for w in why if 'does not lie on' in w]
        need(not off, off and off[0])
        if any('do not run' in w for w in why):
            raise Open(f'the loops of face {i} do not run as its side says, or it is more than half of its sphere. Cut it in two then')
        raise Open(f'{why[0]}, and about every other axis of the sphere too' if len(set(why)) > 1 else why[0])
    return done(*best[1:], i)


class Row:
    """An edge as points in the chart from its start to its end, with the box of each dozen of them."""
    def __init__(self, laid):
        self.edge, self.points = laid.edge, laid.path()[::1 if laid.forward else -1]
        p = self.points
        box = lambda q: tuple(f(x[j] for x in q) for f in (min, max) for j in (0, 1))
        self.blocks = [(k, min(k+12, len(p)-1), box(p[k:k+13])) for k in range(0, len(p)-1, 12)]
        self.box = box(p)

    def hits(self, other):
        """(stretch here, stretch there) for all that cross. With itself: without neighbours."""
        for a, b, p in self.blocks:
            for c, d, q in other.blocks:
                if p[0] <= q[2] and q[0] <= p[2] and p[1] <= q[3] and q[1] <= p[3]:
                    for i in range(a, b):
                        for j in range(c, d) if other is not self else range(max(c, i+2), d):
                            if _meet(self.points[i], self.points[i+1], other.points[j], other.points[j+1]):
                                yield i, j

    def far(self, p):
        """Distance of a point."""
        best = float('inf')
        for a, b, q in self.blocks:
            if hypot(max(q[0]-p[0], p[0]-q[2], 0.), max(q[1]-p[1], p[1]-q[3], 0.)) >= best:
                continue
            for (u, v), (x, y) in zip(self.points[a:b], self.points[a+1:b+1]):
                x, y = x-u, y-v
                size = x*x+y*y
                t = min(1., max(0., ((p[0]-u)*x+(p[1]-v)*y)/size)) if size else 0.
                best = min(best, hypot(p[0]-u-t*x, p[1]-v-t*y))
        return best

    def leaves(self, i, other, shared):
        """Does it go away from the other edge to both sides of the stretch i, before it comes to a corner that both have?"""
        return all(end not in shared or any(other.far(p) > 2*TOLERANCE for p in part) for part, end in
                   ((self.points[i::-1], self.edge.start), (self.points[i+1:], self.edge.end)))


def _meet(a, b, c, d):
    """Do two stretches cross?"""
    n = (b[0]-a[0])*(d[1]-c[1])-(b[1]-a[1])*(d[0]-c[0])
    return n != 0 and 0 <= ((c[0]-a[0])*(d[1]-c[1])-(c[1]-a[1])*(d[0]-c[0]))/n <= 1 and 0 <= ((c[0]-a[0])*(b[1]-a[1])-(c[1]-a[1])*(b[0]-a[0]))/n <= 1


def crossing(rings, paths):
    """What is wrong with the loops of a face among themselves, or None. The first one is the outer one.

    Two edges cross where each goes on to both sides of the other by more than the tolerance. Two without a common corner may
    not come nearer than that."""
    rows = [(k, Row(q)) for k, ring in enumerate(rings) for q in ring]
    for n, (k, x) in enumerate(rows):
        if any(True for _ in x.hits(x)):
            return 'an edge crosses itself'
        for j, y in rows[n+1:]:
            p, q = x.box, y.box
            if p[0] > q[2]+TOLERANCE or q[0] > p[2]+TOLERANCE or p[1] > q[3]+TOLERANCE or q[1] > p[3]+TOLERANCE:
                continue
            shared = {*x.edge[:2]} & {*y.edge[:2]}
            if not shared and any(a.far(r) < TOLERANCE for a, b in ((x, y), (y, x)) for r in b.points) or \
                    any(x.leaves(i, y, shared) and y.leaves(m, x, shared) for i, m in x.hits(y)):
                return 'a loop crosses or touches itself' if k == j else 'two loops cross or touch'
    holds = lambda path, other: _in(path, other[0]) and _in(path, other[len(other)//2])
    for k, path in enumerate(paths[1:], 1):
        if not _in(paths[0], path[0]) and not _in(paths[0], path[len(path)//2]):
            return 'a hole lies outside the outline'
        if any(holds(paths[j], path) for j in range(1, len(paths)) if j != k):
            return 'two holes lie in each other'
    return None


# One parameter for both curves -----------------------------------------------------------------------

class Charts(list):
    """(chart, loops) of each face, with every trace replaced by a curve. `along`: {edge: its points by the part of the way}, for
    those that do not run as their plain data say, in equal steps of a line or an arc. `places`: the same in both charts.
    `free`: faces that need `fill`."""
    def __init__(self, rows):
        super().__init__(rows)
        self.along, self.free, self.even, self.places = {}, frozenset(), set(), {}

    def regular(self, e):
        """Does it run in equal steps, so that a line has no points between its ends?"""
        return e in self.even


def settle(body, charts):
    """Give every edge that was traced its two curves."""
    uses = defaultdict(list)
    for i, (chart, loops) in enumerate(charts):
        for k, row in enumerate(loops):
            for m, (e, _, c, *_) in enumerate(row):
                uses[e].append((i, k, m))
    for i, (chart, loops) in enumerate(charts):     # `done` has asked the others
        if all(c.kind != TRACE for row in loops for _, _, c, _, _ in row):
            wrong = body232.crossing(body, chart, loops)
            need(not wrong, f'face {i}: {wrong}')
    out = Charts((chart, [list(row) for row in loops]) for chart, loops in charts)
    for e, places in uses.items():
        sides, here = [out[i][1][k][m][2:] for i, k, m in places], [out[i][0] for i, _, _ in places]
        if all(c.kind != TRACE for c, _, _ in sides):
            continue
        made = pair(Way(body, e), here, sides)
        for (i, k, m), row in zip(places, made):
            out[i][1][k][m] = (*out[i][1][k][m][:2], *row)
        s, (c, a, b) = here[0].s, made[0]
        if body.edges[e].arc is None and all(c.kind == LINE for c, _, _ in made):
            out.even.add(e)
        out.places[e] = [lambda x, c=c, a=a, b=b: c.at(a+(b-a)*x) for c, a, b in made]
        out.along[e] = lambda x, s=s, c=c, a=a, b=b: s.at(*c.at(a+(b-a)*x))
    out.free = frozenset(i for i, (chart, loops) in enumerate(out) if chart.kind in (SPHERE, PATCH) or any(c.kind == JET or isinstance(body.edges[e].arc, Spline) for row in loops for e, _, c, _, _ in row))
    return out


def straight(side, way):
    """(curve, its parameter at the start and at the end, and by the parameter of the edge) where a side needs no curve of class 20."""
    c, a, b = side
    if c.kind != TRACE:
        lo, hi = way.breaks[0], way.breaks[-1]
        return c, a, b, lambda t: a+(b-a)*(t-lo)/(hi-lo)
    if c.pace != 'line':
        return None
    if c.still is None:
        (x, y), (p, q) = c.way_, add(c.first, c.shift)
        place = lambda t: (c.at(t)[0]-p)*x+(c.at(t)[1]-q)*y
        line = Pcurve(0, LINE, 0, (p, q), (x, y))
    else:
        k = c.still
        value = c.at(a)[k]
        place = lambda t: c.at(t)[1-k]
        line = Pcurve(0, LINE, 0, (value, 0.) if k == 0 else (0., value), (0., 1.) if k == 0 else (1., 0.))
    return line, place(a), place(b), place


def pair(way, charts, sides):
    """Both curves of an edge, [(curve, from, to)]. The parameter at the same part of the way is the same place.

    Two lines or circles are kept if they run in one proportion. Beside a line the other one becomes a curve with the
    parameter of the line. Else both become curves, and their parameter is the length of both together."""
    lo, hi = way.breaks[0], way.breaks[-1]
    plain, surfaces = [straight(q, way) for q in sides], [chart.s for chart in charts]
    marks = way.marks()
    if all(plain):
        (_, a, b, f), (_, p, q, g) = plain
        # An edge that lies beside a face has no better parameter there than it is far from it.
        close = max([FIT]+[3*c.far for c, _, _ in sides if c.kind == TRACE])
        if all(abs((f(t)-a)/(b-a)-(g(t)-p)/(q-p))*max(abs(b-a), abs(q-p)) < close for t in marks[1:-1]):
            return near(way, surfaces, [x[:3] for x in plain])
    lead = next((k for k, x in enumerate(plain) if x and x[0].kind == LINE), None)
    traces = [c if c.kind == TRACE else None for c, _, _ in sides]
    for k, t in enumerate(traces):
        if t is None and k != lead:                 # an arc or a line of body232 beside something that has another pace
            traces[k] = Trace(charts[k], way)
            a, b = (sides[k][0].at(x) for x in sides[k][1:])
            d = add(a, traces[k].at(lo), -1)
            need(dist(add(traces[k].at(hi), d), b) < TOLERANCE, f'edge {way.name} turns otherwise in its two charts')
            traces[k].shift = d if hypot(*d) > TOLERANCE else (0., 0.)
    if lead is not None:
        line, a, b, place = plain[lead]
        own = sides[lead][0]
        other = traces[1-lead]
        if own.kind == TRACE and own.still is not None:
            pace = lambda t: own.rate(t)[1-own.still]
        elif own.kind == TRACE:
            pace = lambda t: dot(own.rate(t), own.way_)
        else:
            pace = lambda t: (b-a)/(hi-lo)
        knots, rows = fit(way, [other], pace, [(line, place)], [surfaces[1-lead], surfaces[lead]])
        times = [place(t) for t in knots]
        made = curves(times, rows)
        out = [None, None]
        out[lead], out[1-lead] = (line, a, b), (made[0], times[0], times[-1])
        return near(way, surfaces, out)
    pace = lambda t: sqrt(2)*hypot(*way.both(t)[1])
    knots, rows = fit(way, traces, pace, [], surfaces)
    times = [0.]
    for a, b in zip(knots, knots[1:]):
        times.append(times[-1]+length(way, pace, a, b))
    return near(way, surfaces, [(c, times[0], times[-1]) for c in curves(times, rows)])


def length(way, pace, a, b):
    """The parameter that an edge gains from a to b."""
    return fsum(w*pace((a+b)/2+x*(b-a)/2)*(b-a)/2 for x, w in GAUSS)


def fit(way, traces, pace, beside, surfaces):
    """Knots on the edge, and for each trace its place with two derivatives by the new parameter there.

    Halved until the curves run within FIT of the edge. At a knot of the edge the second derivative may jump. Then the mean
    is taken, and the curve ends up with short pieces beside it."""
    whole = way.breaks[-1]-way.breaks[0]

    def rates(t):
        p = pace(t)
        need(p != 0, f'edge {way.name} stands still in a chart')
        return p, [tuple(x/p for x in c.rate(t)) for c in traces]
    sides = {}

    def jet(t, a, b):
        """At an end t of the smooth stretch from a to b."""
        h = 1e-4*(b-a)*(1 if t == a else -1)
        if not t == a and t != way.breaks[-1]:
            t_ = t-1e-9*whole
        else:
            t_ = t
        p, first = rates(t_)
        (_, near_), (_, far_) = rates(t_+h), rates(t_+2*h)
        return first, [tuple((-3*x+4*y-z)/(2*h)/p for x, y, z in zip(*q)) for q in zip(first, near_, far_)]
    knots = list(way.breaks)
    for a, b in zip(knots, knots[1:]):
        for t in (a, b):
            sides.setdefault(t, []).append(jet(t, a, b))
    found = {}

    def row(t):
        """One row for each trace: u, v, u', v', u'', v''."""
        if t not in found:
            held = sides[t]
            mean = lambda k, n, j: fsum(q[k][n][j] for q in held)/len(held)
            found[t] = [(*c.at(t), *(mean(k, n, j) for k in (0, 1) for j in (0, 1))) for n, c in enumerate(traces)]
        return found[t]
    todo, out = list(zip(knots, knots[1:]))[::-1], [knots[0]]
    least = 1e-7*whole
    while todo:
        a, b = todo.pop()
        # Time at the quarters, and how far each curve lies there from the edge.
        size = length(way, pace, a, b) if not beside else None
        good = True
        for x in (.25, .5, .75):
            m = a+(b-a)*x
            if beside:
                t0, t1, t = (beside[0][1](q) for q in (a, b, m))
                need(t0 != t1, f'edge {way.name} stands still in a chart')
            else:
                t0, t1, t = 0., size, length(way, pace, a, m)
            for c, s, p, q in zip(traces, surfaces, row(a), row(b)):
                at = Pcurve(0, JET, 0, (p, q) if t0 < t1 else (q, p), knots=(t0, t1) if t0 < t1 else (t1, t0)).at(t)
                true = c.at(m)
                if dist(at, true) > FIT and (dist(at, true) > 1e3*FIT or dist(s.at(*at), s.at(*true)) > FIT):
                    good = False
        if good or b-a < least:
            need(good, f'edge {way.name} bends too sharply for its chart')
            out.append(b)
            continue
        need(len(out)+len(todo) < MOST, f'edge {way.name} needs more than {MOST} knots')
        m = (a+b)/2
        sides[m] = [jet(m, m, b)]
        todo += [(m, b), (a, m)]
    return out, [[row(t)[n] for t in out] for n in range(len(traces))]


def curves(times, rows):
    """Curves of class 20. Knots grow, so the rows turn round where the parameter falls."""
    way = 1 if times[0] < times[-1] else -1
    times = tuple(times[::way])
    need(all(a < b for a, b in zip(times, times[1:])), 'an edge that turns back in a chart')
    return [Pcurve(0, JET, 0, tuple(row[::way]), span=(times[0], times[-1]), knots=times) for row in rows]


def near(way, surfaces, made):
    """The same, once both curves are found to meet each other and the edge."""
    knots = next((c.knots for c, _, _ in made if c.kind == JET), None)
    parts = [k/32 for k in range(33)]
    if knots:
        (_, a, b), = [x for x in made if x[0].kind == JET][:1]
        parts = [((p+(q-p)*x)-a)/(b-a) for p, q in zip(knots, knots[1:]) for x in (0., .3, .7)]+[0., 1.]
    far = max(dist(*(s.at(*c.at(a+(b-a)*x)) for s, (c, a, b) in zip(surfaces, made))) for x in parts)
    need(far < TOLERANCE, f'edge {way.name} does not lie on both its faces')
    return made


def slack(surfaces, sides):
    """How far both curves of an edge lie apart, at three places between two knots."""
    knots = next((c.knots for c, _, _ in sides if c.kind == JET))
    a, b = next((a, b) for c, a, b in sides if c.kind == JET)
    parts = [((p+(q-p)*x)-a)/(b-a) for p, q in zip(knots, knots[1:]) for x in (0., .25, .5, .75)]+[1.]
    return max(dist(*(s.at(*c.at(a+(b-a)*x)) for s, (c, a, b) in zip(surfaces, sides))) for x in parts)


# Records ---------------------------------------------------------------------------------------------

def station(c, t):
    """A parameter on a curve of class 20 counts from a knot, and names the stretch behind it."""
    k = min(max(bisect_right(c.knots, t)-1, 0), len(c.knots)-2)
    if t == c.knots[-1]:
        k = len(c.knots)-2
    return struct.pack('<dI', t-c.knots[k], k+1)


def jet(c):
    """Class 20 behind its surface."""
    n = len(c.knots)
    lane = lambda k: body232.doubles(*(row[k] for row in c.a))
    return struct.pack('<2IB', 5, n, 4)+body232.doubles(*c.knots)+b'\1'+struct.pack('<I', n)+b''.join(map(lane, range(4)))+b'\1\0' + \
        lane(4)+lane(5)+body232.doubles(*c.span)+b'\xfe\xff'


def surface(s, loops):
    """Class 2A or 34: the numbers of a sphere with the range of its face, or degree, knots, poles, weights and limits of a patch."""
    if s.kind == SPHERE:
        (u0, u1), (v0, v1) = reach(loops)
        r, scale = s.minor, lambda v: tuple(s.minor*q for q in v)
        return body232.doubles(*s.origin, *scale(s.x), *scale(s.y), *scale(s.z), r, u0/r, u1/r, v0/r, v1/r, r, (u0+u1)/2-pi*r)
    out = b''
    for p, knots, row in zip(s.degree, s.knots, s.flat):
        many = [row.count(k) for k in knots]
        usual = {1: 1, 2: 1, 3: 1, 4: 2, 5: 3}[p]
        same = all(m == usual for m in many[1:-1])
        out += struct.pack('<2IB', p, len(knots), 4)+body232.doubles(*knots)+bytes([same])+(b'' if same else struct.pack(f'<{len(many)}I', *many))
    weights = [p[3] for row in s.poles for p in row]
    plain = all(w == 1 for w in weights)
    out += struct.pack('<H', not plain)+b''.join(body232.doubles(*(x/p[3] for x in p[:3])) for row in s.poles for p in row)
    out += b'' if plain else body232.doubles(*weights)
    # First and last stretch of u and of v, where the chart begins and ends, counted from the knot of that stretch, 1 and 0
    # for each direction. Behind that stand numbers for a patch that goes on beyond its first or last knot. Ours does not.
    (a, b), (c, d) = s.knots[0][-2:], s.knots[1][-2:]
    return out+struct.pack('<4H', 1, len(s.knots[0])-1, 1, len(s.knots[1])-1)+body232.doubles(0., b-a, 0., d-c, 1., 0., 1., 0.)+bytes(76)+b'\xfe\xff\xfe\xff'


def reach(loops):
    """The range of a face in its chart. Curves are asked between their ends too."""
    seen = []
    for c, a, b in ((c, a, b) for row in loops for _, _, c, a, b in row):
        seen += [c.at(a), c.at(b)]
        if c.kind != LINE:
            seen += [c.at(p+(q-p)*k/8) for p, q in c.pieces(a, b) for k in range(8)]
    return tuple((min(p[k] for p in seen), max(p[k] for p in seen)) for k in (0, 1))


def outline(row):
    """Points of a loop in its chart."""
    out = []
    for _, w, c, a, b in row:
        if c.kind == LINE:
            here = [c.at(a)]
        elif c.kind == JET:
            here = [c.at(p+(q-p)*k/4) for p, q in zip(c.knots, c.knots[1:]) for k in range(4)]
            here = here if a < b else [c.at(c.knots[-1]), *here[:0:-1]]
        else:
            n = max(4, ceil(abs(b-a)/c.radius*16))
            here = [c.at(a+(b-a)*k/n) for k in range(n)]
        out += here if w else [c.at(b), *here[:0:-1]]
    return out


def furthest(body, name):
    """Points of an edge between which it reaches no further along x, y and z."""
    way, out = Way(body, name), []
    marks = way.marks()
    seen = [way.at(t) for t in marks]
    for k in range(3):
        for sign in (1, -1):
            i = max(range(len(seen)), key=lambda i: sign*seen[i][k])
            a, b = marks[max(i-1, 0)], marks[min(i+1, len(marks)-1)]
            for _ in range(60):
                p, q = a+(b-a)/3, b-(b-a)/3
                a, b = (p, b) if sign*way.at(p)[k] < sign*way.at(q)[k] else (a, q)
            out.append(way.at((a+b)/2))
    return out


def widest(chart, loops):
    """Points where a doubly curved face reaches furthest along x, y and z, inside of its loops."""
    s, rings = chart.s, [outline(row) for row in loops]
    (u0, u1), (v0, v1) = reach(loops)
    holds = lambda p: sum(_in(ring, p) for ring in rings) % 2 == 1
    n = 24
    grid = [p for p in ((u0+(u1-u0)*(i+.5)/n, v0+(v1-v0)*(j+.5)/n) for i in range(n) for j in range(n)) if holds(p)]
    seen, out = [(s.at(*p), p) for p in grid], []
    for k in range(3):
        for way in (1, -1) if seen else ():
            (x, p), step = max(seen, key=lambda q: way*q[0][k]), ((u1-u0)/n, (v1-v0)/n)
            best = way*x[k]
            while max(step) > 1e-5*max(u1-u0, v1-v0) and min(step) > 1e-9:
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                    q = p[0]+d[0]*step[0], p[1]+d[1]*step[1]
                    if holds(q) and (chart.kind != PATCH or all(s.domain[2*j] <= q[j] <= s.domain[2*j+1] for j in (0, 1))):
                        y = s.at(*q)
                        if way*y[k] > best:
                            best, x, p = way*y[k], y, q
                            break
                else:
                    step = step[0]/2, step[1]/2
            out.append(x)
    return out


# Triangles ----------------------------------------------------------------------------------------------

def parts(at, sag, charts=()):
    """Where an edge is cut for the display, as parts of its way. `charts`: its places in the charts of its faces, which have to
    follow their chords too. An edge can be straight in space and bent there."""
    out = []

    def between(a, p, b, q, depth):
        m = (a+b)/2
        r, chord = at(m), add(q, p, -1)
        size = sqrt(dot(chord, chord))
        off = max(_beside(at(a+(b-a)*x), p, q) for x in (.25, .75))
        off = max(off, _beside(r, p, q))
        # A chord may lie off by the sag, and by no more than a turn of pi/8 gives.
        if depth < 12 and size > 1e-4 and (off > sag or off > .05*size or any(_beside(c(a+(b-a)*x), c(a), c(b)) > sag/2 for c in charts for x in (.25, .5, .75))):
            between(a, p, m, r, depth+1)
            out.append(m)
            between(m, r, b, q, depth+1)
    between(0., at(0.), 1., at(1.), 0)
    return out


def _beside(p, a, b):
    d, w = add(b, a, -1), add(p, a, -1)
    size = dot(d, d)
    t = min(1., max(0., dot(w, d)/size)) if size else 0.
    return dist(p, add(a, d, t))


def globe(chart, rim):
    """(from chart to a flat map, and back to the chart) for a face of a sphere. The map of stereographic projection has the same
    angles everywhere and no poles. The point that it cannot show lies outside of the face."""
    s = chart.s
    seen = [body232.unit(add(p, s.origin, -1), 'direction') for ring in rim for _, _, p in ring]
    rows = [[q[:2] for q in ring] for ring in rim]
    mean = tuple(map(fsum, zip(*seen)))
    best = None
    for m in ((mean, tuple(-x for x in mean)) if dot(mean, mean) > 1e-6 else ())+tuple(tuple(k*x for x in v) for v in (s.x, s.y, s.z) for k in (1, -1)):
        m = body232.unit(m, 'direction')
        u, v = chart.to(add(s.origin, m, -s.minor))
        if sum(_in(ring, (u+t, v)) for ring in rows for t in _turns(chart, 0)) % 2 == 0:
            far = min(1+dot(m, n) for n in seen)
            if best is None or far > best[0]:
                best = far, m
        if best and best[0] > .5:
            break
    need(best and best[0] > 1e-4, 'a face of a sphere that no map shows')
    m = best[1]
    x = body232.across(m)
    y, size = cross(m, x), 2*s.minor

    def to(q):
        n = body232.unit(add(q[2], s.origin, -1), 'direction')
        k = size/(1+dot(n, m))
        return k*dot(n, x), k*dot(n, y)

    def back(a, b):
        a, b = a/size, b/size
        q = a*a+b*b
        n = tuple(((1-q)*c+2*a*d+2*b*e)/(1+q) for c, d, e in zip(m, x, y))
        return chart.to(add(s.origin, n, s.minor))
    return to, back


def fan(chart):
    """The same for a wall that closes to a point at one side of its chart or at two: there the map is as narrow as the wall is."""
    s, k = chart.s, chart.tips[0][0]
    if any(t[0] != k for t in chart.tips):
        return lambda q: q[:2], lambda a, b: (a, b)
    shut = {t[1] for t in chart.tips}
    if chart.kind == PATCH:
        (lo, hi), (low, top) = s.domain[2*k:2*k+2], s.domain[2-2*k:4-2*k]
    else:
        lo, hi, low, top = 0., 1e7, 0., 0.
    marks = [lo+(hi-lo)*i/48 for i in range(49)] if chart.kind == PATCH else [lo, hi]
    wide = []
    for t in marks:
        beside = [low+(top-low)*x for x in (.1, .3, .5, .7, .9)]
        size = fsum(sqrt(dot(d, d)) for d in (s.partials(*((t, x) if k == 0 else (x, t)))[1-k] for x in beside))/5
        wide.append(0. if t in shut else max(size, 1e-6))
    middle = (low+top)/2

    def width(t):
        i = min(max(bisect_right(marks, t)-1, 0), len(marks)-2)
        return max(0., wide[i]+(wide[i+1]-wide[i])*(t-marks[i])/(marks[i+1]-marks[i]))

    def to(q):
        t, x = q[k], q[1-k]
        x = (x-middle)*width(t)
        return (t, x) if k == 0 else (x, t)

    def back(a, b):
        t, x = (a, b) if k == 0 else (b, a)
        w = width(t)
        x = middle+x/w if w > 1e-12 else middle
        return (t, x) if k == 0 else (x, t)
    return to, back


def fill(chart, rim, sag, normal):
    """Triangles of a curved face, as corners (u, v, point). `rim`: [[(u, v, point)]] of each loop, without its last point.

    The outline is cut into triangles, and these are parted at the middle of a side until the surface lies within the sag."""
    from tools.display232 import ears, f32
    s, points, rings, back = chart.s, [], [], lambda u, v: (u, v)
    if chart.kind == SPHERE or chart.tips:
        to, back = globe(chart, rim) if chart.kind == SPHERE else fan(chart)
        rim = [[(*to(q), q[2]) for q in ring] for ring in rim]
    place = lambda m: s.at(*back(*m))
    for ring in rim:
        # A side of the chart that is one point gets more places, each with that point.
        for i in range(len(ring)-1, -1, -1):
            (u, v, p), (x, y, q) = ring[i-1], ring[i]
            if p == q and dist((u, v), (x, y)) > 1e-3:
                ring = ring[:i]+[(u+(x-u)*k/12, v+(y-v)*k/12, p) for k in range(1, 12)]+ring[i:]
        row = []
        for q in ring:
            if not row or dist(q[:2], row[-1][:2]) > 1e-9:
                row.append(q)
        while len(row) > 1 and dist(row[0][:2], row[-1][:2]) <= 1e-9:
            row.pop()
        rings.append([(round(u, 7), round(v, 7)) for u, v, _ in row])
        points += row
    across = {}                                 # {(a, b): the third corner on the left}
    for a, b, c in ears(rings):
        across.update({(a, b): c, (b, c): a, (c, a): b})
    fixed = {e for e in across if e[::-1] not in across}
    ways, seen = {}, {}

    def side(a, b, c):
        (p, q, _), (r, t, _), (x, y, _) = points[a], points[b], points[c]
        return (r-p)*(y-q)-(t-q)*(x-p)

    def angle(c, a, b):
        (x, y, _), (p, q, _), (u, v, _) = points[c], points[a], points[b]
        return atan2(abs((p-x)*(v-y)-(q-y)*(u-x)), (p-x)*(u-x)+(q-y)*(v-y))

    def turn(edges):
        """Turn the common side of two triangles where the other one is shorter, by the rule of Delaunay."""
        todo, left = list(edges), 60*len(edges)+2000
        while todo and left:
            left -= 1
            a, b = todo.pop()
            if (a, b) in fixed or (b, a) in fixed or (a, b) not in across or (b, a) not in across:
                continue
            c, d = across[a, b], across[b, a]
            if min(side(c, d, b), side(d, c, a)) <= 1e-5*dist(points[c][:2], points[d][:2]):     # never into a triangle without height
                continue
            if angle(c, a, b)+angle(d, a, b) < pi+1e-9:
                continue
            for e in ((a, b), (b, a)):
                del across[e]
            across.update({(c, d): b, (d, b): c, (b, c): d, (d, c): a, (c, a): d, (a, d): c})
            todo += [(a, d), (d, b), (b, c), (c, a)]
    turn([e for e in across if e[0] < e[1]])

    def way(i):
        if i not in ways:
            ways[i] = normal(chart, *back(*points[i][:2]))
        return ways[i]

    def middle(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in seen:
            (u, v, p), (x, y, q) = points[a], points[b]
            m = (u+x)/2, (v+y)/2
            here = place(m)
            seen[key] = here, m, _beside(here, p, q)
        return seen[key]

    def coarse(t):
        p = [points[i][2] for i in t]
        sizes = [dist(p[i], p[i-1]) for i in range(3)]
        if max(sizes) < 4e-3*max(sag, .01) or min(sizes) == 0:
            return False
        if any(middle(t[i], t[i-1])[2] > sag for i in range(3) if (t[i], t[i-1]) not in fixed and (t[i-1], t[i]) not in fixed):
            return True
        m = tuple(fsum(points[i][k] for i in t)/3 for k in (0, 1))
        n = cross(add(p[1], p[0], -1), add(p[2], p[0], -1))
        size = sqrt(dot(n, n))
        if size < 1e-3*max(sizes):              # no higher than a micrometre: points of one straight rim, which lean as they like
            return False
        if abs(dot(add(place(m), p[0], -1), n))/size > sag:
            return True
        sign = -1 if chart.flip else 1
        if size/max(sizes) < 3*sag:
            # Beside a chord of the rim, which lies off by as much, a low one may lean. But three points of a rim that is
            # hardly bent in the surface lie in a plane across it. There a point between the two outer ones helps.
            return sum(e in fixed for e in zip(t, (*t[1:], t[0]))) == 2 and any(sign*dot(n, way(i)) < .3*size for i in t)
        return max(sizes) > 4*sag and any(sign*dot(n, way(i)) < .85*size for i in t)

    def split(t):
        a, b, c = t
        need(len(points) < 12000, 'a face with too many triangles')
        sides = [e for e in ((a, b), (b, c), (c, a)) if e not in fixed and e[::-1] in across]
        n = len(points)
        if sides:
            x, y = max(sides, key=lambda e: dist(points[e[0]][2], points[e[1]][2]))
            here, m, _ = middle(x, y)
            z, w = across.pop((x, y)), across.pop((y, x))
            new = [(x, n, z), (n, y, z), (y, n, w), (n, x, w)]
        else:
            m = tuple(fsum(points[i][k] for i in t)/3 for k in (0, 1))
            here, new = place(m), [(a, b, n), (b, c, n), (c, a, n)]
        points.append((*m, f32(here)))
        for x, y, z in new:
            across.update({(x, y): z, (y, z): x, (z, x): y})
        turn([e for q in new for e in ((q[0], q[1]), (q[1], q[2]), (q[2], q[0])) if n not in e])
        return [(n, x, across[n, x]) for x in {i for q in new for i in q}-{n} if (n, x) in across]
    while True:
        todo, more = [(a, b, c) for (a, b), c in across.items() if a < b and a < c], False
        while todo:
            t = todo.pop()
            if across.get(t[:2]) == t[2] and coarse(t):
                todo += split(t)
                more = True
        if not more:
            break
    return [tuple((*back(*points[i][:2]), points[i][2]) for i in (a, b, c)) for (a, b), c in across.items() if a < b and a < c]


# Against public parts --------------------------------------------------------------------------------------

def beside(book, h, made):
    """The records of a native body against those that were written from its plain data, as counts.

    Of each sphere and patch whether the bytes are the same, and of each edge the classes of its curves and of what ties them."""
    again, _ = body232.read(made)
    out = Counter()
    faces = [f for fs in h.solid.shells.values() for f in fs]
    for f, tag in zip(faces, made.faces):
        s = h.surfaces[f.tag]
        if s.kind in (SPHERE, PATCH):
            mine, theirs = again.get(brep206.refs(again.get(tag+1))[0][0]), book.get(s.tag)
            name = brep206.NAMES[s.kind]
            out[name] += 1
            if s.kind == PATCH:
                out['patch, the same bytes'] += mine.data == theirs.data
                out['patch that goes on beyond its knots'] += any(freeform216.axis(theirs.data, 0)[5:]) or theirs.data[-76:-4].count(0) != 72
            else:
                out['sphere, the same axis'] += mine.data[:104] == theirs.data[:104]
    word = {LINE: 'line', CIRCLE: 'circle', JET: 'quintic', 0x21: 'spline', 0x1d: 'great circle', 0x1a: 'ellipse'}

    def classes(b, e):
        tag, names = brep206.in_space(b, e)
        d = b.get(tag).data[brep206.refs(b.get(tag))[1]:]
        return ' and '.join(sorted(word.get(b.get(n).kind, 'other') for n in names))+f', tied by {b.get(tag).kind:02X} form {d[1] if len(d) > 1 else 0}'
    for name, e in h.solid.edges.items():
        try:
            out['edge: '+classes(book, e)+' -> '+classes(again, brep206.edge(again, made.edges[name]+1))] += 1
        except Open:
            out['edge that no record states in space'] += 1
    return out


def _again(row, most=3):
    """Each solid that a public part shows, taken as plain data and written anew."""
    from tools import corpus187
    out = []
    try:
        cgm, _, past = brep206.extents((corpus187.WORK/row['file']).read_bytes())
        book = brep206.walk(cgm)
        tags = brep206.current(book, past)
    except (ValueError, LookupError, struct.error):
        return row['design_number'], row['producer'], out
    for tag in tags[:most]:
        try:
            h = brep206.shape(book, brep206.solid(book, tag))
        except Open as why:
            out.append(dict(state='not read', why=str(why)))
            continue
        said = dict(faces=len(h.surfaces), kinds=sorted({brep206.NAMES[s.kind] for s in h.surfaces.values()}),
                    plain=all(c.kind in (LINE, CIRCLE) for c in h.curves.values()))
        try:
            made = body232.write(body232.neutral(h))
            off, own = body232.same(h, body232.read(made)[1]), h.integrate()
            out.append(dict(said, state='written', off=off, unsure=own['spread']/own['volume'], stated=max(brep206._slack(book, e) for e in h.solid.edges.values()),
                            records=dict(beside(book, h, made))))
        except Open as why:
            out.append(dict(said, state='refused', why=str(why)))
    return row['design_number'], row['producer'], out


def survey(every=1, first=0, most=200_000, workers=2):
    """Solids of public designs of R21, one save of each, written anew: how many come out, how far off, and why the others do not."""
    from multiprocessing import Pool
    rows = [r for r in body232.last() if r['bytes'] <= most and r['release'] == 'R21'][first::every]
    with Pool(workers) as pool:
        return summary(pool.map(_again, rows, chunksize=1))


def summary(got):
    import re
    count, why, records, who = defaultdict(Counter), Counter(), Counter(), defaultdict(set)
    for design, producer, solids in got:
        for x in solids:
            kinds = set(x.get('kinds', ()))
            group = 'not read' if x['state'] == 'not read' else 'planes, cylinders, cones and tori with lines and circles' if x['plain'] and kinds <= {'plane', 'cylinder', 'cone', 'torus'} else \
                'with other surfaces that became patches' if kinds-set(body232.CODES) else 'with spheres or patches' if kinds & {'sphere', 'patch'} else 'with other curves only'
            count[group]['solids'] += 1
            if x['state'] != 'written':
                why[group+': '+re.sub(r'-?\d[\d.e+-]*', '#', x['why'])] += x['state'] == 'refused'
                continue
            who[group].add((design, producer))
            off = x['off']
            count[group]['written'] += 1
            count[group]['faces'] += x['faces']
            count[group]['equal within 1e-7 and 0.00001 mm'] += off['volume'] < 1e-7 and off['area'] < 1e-7 and off['centroid_mm'] < 1e-5
            count[group]['off by less than the native faces leave open'] += off['volume'] < max(1e-7, x['unsure'])
            records.update(x['records'])
    return dict(designs=len(got), solids={k: dict(v, designs=len(who[k]), producers=len({p for _, p in who[k]})) for k, v in sorted(count.items())},
                why_not={k: v for k, v in why.most_common() if v}, records=dict(records.most_common()), catia_tested=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('survey',))
    parser.add_argument('--every', type=int, default=1, help='only each n-th design. All take about an hour')
    parser.add_argument('--first', type=int, default=0, help='the design to begin with')
    args = parser.parse_args(argv)
    print(json.dumps(survey(args.every, args.first), indent=1))


if __name__ == '__main__':
    from tools.free249 import main as run
    run()
