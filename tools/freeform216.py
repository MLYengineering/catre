"""H-216. Two freeform carriers of the allocation stream, for tools.brep206. Read-only.

Class 32 is the surface a rolling ball leaves: two rails and the centre of the ball along the
fillet, with the angle between them. Class 34 is a spline patch. Both are evaluated exactly
as stored, with their chart normal dS/du x dS/dv. Lengths are in mm.

Record framing follows cadmpeg docs/formats/catia.md sections 6.1 and 6.2 (CC BY 4.0).
"""
from bisect import bisect_right
from dataclasses import dataclass
from functools import cached_property
from math import atan, cos, dist, hypot, isfinite, sin, sqrt, tau
from struct import unpack_from

from tools import brep206 as api
from tools.brep206 import need

BALL, PATCH = 0x32, 0x34


add, cross = api.add, api.cross


class Derived:
    """What follows from the point and its two derivatives. Every carrier here gives `derive`."""
    def at(self, u, v):
        return self.derive(u, v)[0]

    def partials(self, u, v):
        return self.derive(u, v)[1:]

    def both(self, u, v):
        here, du, dv = self.derive(u, v)
        return here, cross(du, dv)

    def jacobian(self, u, v):
        return self.both(u, v)[1]


def hermite(knots, rows, u):
    """Values and derivatives at u. One quintic between two knots, which hold value, first and second derivative."""
    k = min(max(bisect_right(knots, u)-1, 0), len(knots)-2)
    h = knots[k+1]-knots[k]
    x = (u-knots[k])/h
    a, b = rows[k], rows[k+1]
    value, slope = [], []
    for i in range(len(a[0])):
        c0, c1, c2 = a[0][i], a[1][i]*h, a[2][i]*h*h/2
        d0, d1, d2 = b[0][i]-c0-c1-c2, b[1][i]*h-c1-2*c2, b[2][i]*h*h-2*c2
        c3, c4, c5 = 10*d0-4*d1+d2/2, -15*d0+7*d1-d2, 6*d0-3*d1+d2/2
        value.append(c0+x*(c1+x*(c2+x*(c3+x*(c4+x*c5)))))
        slope.append((c1+x*(2*c2+x*(3*c3+x*(4*c4+x*5*c5))))/h)
    return value, slope


@dataclass(frozen=True)
class Ball(Derived):
    """S(u, v): u along the fillet, v across it from the first rail to the second."""
    tag: int
    knots: tuple
    rows: tuple                    # per knot: value, first, second derivative of (rail 1, rail 2, centre, angle)
    width: float                   # v at the second rail
    domain: tuple
    via: tuple = ()
    kind: int = BALL
    turns = None, None

    @property
    def breaks(self):
        return self.knots, ()

    def section(self, u):
        """The ten stored numbers and their derivatives at u."""
        return hermite(self.knots, self.rows, u)

    def frame(self, u, v):
        p, q = self.section(u)
        t, w = p[9], v/self.width
        c, a, b = p[6:9], add(p[:3], p[6:9], -1), add(p[3:6], p[6:9], -1)
        s = sin(t)
        # A fillet can run out to nothing. There both rails meet and the angle is zero.
        f, g = (sin((1-w)*t)/s, sin(w*t)/s) if t > 1e-7 else (1-w, w)
        return p, q, t, w, c, a, b, s, f, g

    def at(self, u, v):
        *_, c, a, b, _, f, g = self.frame(u, v)
        return tuple(c[i]+f*a[i]+g*b[i] for i in range(3))

    def derive(self, u, v):
        p, q, t, w, c, a, b, s, f, g = self.frame(u, v)
        here = tuple(c[i]+f*a[i]+g*b[i] for i in range(3))
        dc, da, db = q[6:9], add(q[:3], q[6:9], -1), add(q[3:6], q[6:9], -1)
        if t <= 1e-7:
            return (here, add(dc, add(tuple((1-w)*x for x in da), db, w)),
                    tuple((y-x)/self.width for x, y in zip(a, b)))
        ft = ((1-w)*cos((1-w)*t)*s-sin((1-w)*t)*cos(t))/(s*s)*q[9]
        gt = (w*cos(w*t)*s-sin(w*t)*cos(t))/(s*s)*q[9]
        du = tuple(dc[i]+f*da[i]+g*db[i]+ft*a[i]+gt*b[i] for i in range(3))
        dv = tuple((-cos((1-w)*t)*a[i]+cos(w*t)*b[i])*t/(s*self.width) for i in range(3))
        return here, du, dv


@dataclass(frozen=True)
class Ruled(Derived):
    """Straight lines between two guides, class 39, directly or under a class 40. A chamfer on a curved rim is one."""
    tag: int
    knots: tuple
    rows: tuple                    # per knot: value, first, second derivative of (guide 1, guide 2)
    at_guides: tuple               # v on guide 1 and on guide 2
    domain: tuple
    via: tuple = ()
    kind: int = 0x39
    turns = None, None

    @property
    def breaks(self):
        return self.knots, ()

    def derive(self, u, v):
        value, slope = hermite(self.knots, self.rows, u)
        lo, hi = self.at_guides
        w = (v-lo)/(hi-lo)
        return (tuple((1-w)*value[i]+w*value[3+i] for i in range(3)), tuple((1-w)*slope[i]+w*slope[3+i] for i in range(3)),
                tuple((value[3+i]-value[i])/(hi-lo) for i in range(3)))


def guide(tag, d, via):
    """Framing after cadmpeg, section 6.4."""
    need(len(d) > 13 and unpack_from('<I', d, 4)[0] == 5 and d[:4] == d[8:12] and d[12] in (0, 4), 'ruled form')
    n, at = unpack_from('<I', d)[0], 13+4*(d[12] == 0)
    need(2 <= n < 4096 and len(d) > at+8*n, 'ruled size')
    knots = unpack_from(f'<{n}d', d, at)
    at += 8*n
    need(d[at] in (0, 1), 'ruled form')
    at += 1+4*n*(d[at] == 0)
    need(len(d) == at+144*n+48, 'ruled size')
    lanes = [[unpack_from('<6d', d, at+48*(n*k+i)) for i in range(n)] for k in range(3)]
    u0, u1, v0, v1, p, q = unpack_from('<6d', d, at+144*n)
    need(all(a < b for a, b in zip(knots, knots[1:])) and u0 < u1 and v0 < v1 and q > p, 'ruled limits')
    need(all(isfinite(x) for k in lanes for row in k for x in row), 'ruled numbers')
    return Ruled(tag, knots, tuple(zip(*lanes)), (p, q), (u0, u1, v0, v1), via)


@dataclass(frozen=True)
class Offset(Derived):
    """Class 31, another carrier moved along its chart normal. The chart stays."""
    tag: int
    base: object
    far: float
    domain: tuple
    via: tuple = ()
    kind: int = 0x31

    @property
    def turns(self):
        return self.base.turns

    @property
    def breaks(self):
        return self.base.breaks

    def normal(self, u, v):
        n = self.base.jacobian(u, v)
        size = dist(n, (0., 0., 0.))
        need(size > 0, 'offset of a point without a normal')
        return tuple(x/size for x in n)

    def at(self, u, v):
        return add(self.base.at(u, v), self.normal(u, v), self.far)

    def derive(self, u, v):
        """The change of the normal by differences of fourth order. Everything else is exact."""
        du, dv = self.base.partials(u, v)
        lo, hi, bottom, top = self.domain
        out = []
        for d, h, step in ((du, (hi-lo)*1e-3, lambda k: self.normal(u+k, v)), (dv, (top-bottom)*1e-3, lambda k: self.normal(u, v+k))):
            a, b, c, e = step(-2*h), step(-h), step(h), step(2*h)
            out.append(tuple(d[i]+self.far*(a[i]-8*b[i]+8*c[i]-e[i])/(12*h) for i in range(3)))
        return self.at(u, v), *out


@dataclass(frozen=True)
class Patch(Derived):
    """A tensor spline, rational if it has weights."""
    tag: int
    degree: tuple                  # u, v
    flat: tuple                    # knots with their multiplicity, u and v
    poles: tuple                   # rows of u, each a row of v: (x, y, z, weight), x to z times weight
    domain: tuple
    knots: tuple = ()
    via: tuple = ()
    kind: int = PATCH

    @property
    def breaks(self):
        return self.knots

    @property
    def turns(self):
        """Length of the chart after which the same points return, per direction. None where the patch is open."""
        def meet(a, b):
            return all(dist(tuple(x/p[3] for x in p[:3]), tuple(x/q[3] for x in q[:3])) < 1e-6 for p, q in zip(a, b))
        u = meet(self.poles[0], self.poles[-1])
        v = meet([r[0] for r in self.poles], [r[-1] for r in self.poles])
        lo, hi, bottom, top = self.domain
        return hi-lo if u else None, top-bottom if v else None

    @staticmethod
    def basis(flat, p, t):
        """First active pole, the basis there and its derivative."""
        n = len(flat)-p-1
        k = min(max(bisect_right(flat, t)-1, p), n-1)
        row = [1.]
        for d in range(1, p+1):
            last, row = row, [0.]*(d+1)
            for i in range(d):
                lo, hi = flat[k-d+1+i], flat[k+1+i]
                r = last[i]/(hi-lo)
                row[i] += (hi-t)*r
                row[i+1] += (t-lo)*r
            if d == p-1:
                lower = row
        if p == 1:
            lower = [1.]
        slope = [0.]*(p+1)
        for i in range(p):
            r = p*lower[i]/(flat[k+1+i]-flat[k-p+1+i])
            slope[i] -= r
            slope[i+1] += r
        return k-p, row, slope

    @staticmethod
    def first(flat, p, t):
        """The same without the derivative."""
        k = min(max(bisect_right(flat, t)-1, p), len(flat)-p-2)
        row = [1.]
        for d in range(1, p+1):
            last, row = row, [0.]*(d+1)
            for i in range(d):
                lo, hi = flat[k-d+1+i], flat[k+1+i]
                r = last[i]/(hi-lo)
                row[i] += (hi-t)*r
                row[i+1] += (t-lo)*r
        return k-p, row

    def at(self, u, v):
        i, bu = self.first(self.flat[0], self.degree[0], u)
        j, bv = self.first(self.flat[1], self.degree[1], v)
        x = y = z = w = 0.
        for f, row in zip(bu, self.poles[i:i+len(bu)]):
            for m, (px, py, pz, pw) in zip(bv, row[j:j+len(bv)]):
                g = f*m
                x += g*px
                y += g*py
                z += g*pz
                w += g*pw
        return x/w, y/w, z/w

    def strip(self, v, held):
        """Point and normal along u at one v. The poles are added up along v once, and `held` keeps what each u asks for."""
        j, bv, dv = self.basis(self.flat[1], self.degree[1], v)
        lanes = {}

        def lane(i):
            x = y = z = w = a = b = c = d = 0.
            for m, n, (px, py, pz, pw) in zip(bv, dv, self.poles[i][j:j+len(bv)]):
                x += m*px
                y += m*py
                z += m*pz
                w += m*pw
                a += n*px
                b += n*py
                c += n*pz
                d += n*pw
            lanes[i] = x, y, z, w, a, b, c, d
            return lanes[i]

        def both(u):
            if u not in held:
                held[u] = self.basis(self.flat[0], self.degree[0], u)
            i, bu, du = held[u]
            x = y = z = w = a = b = c = d = e = f = g = h = 0.
            for m, n in zip(bu, du):
                px, py, pz, pw, qx, qy, qz, qw = lanes.get(i) or lane(i)
                i += 1
                x += m*px
                y += m*py
                z += m*pz
                w += m*pw
                a += n*px
                b += n*py
                c += n*pz
                d += n*pw
                e += m*qx
                f += m*qy
                g += m*qz
                h += m*qw
            x, y, z = x/w, y/w, z/w
            a, b, c, e, f, g = (a-x*d)/w, (b-y*d)/w, (c-z*d)/w, (e-x*h)/w, (f-y*h)/w, (g-z*h)/w
            return (x, y, z), (b*g-c*f, c*e-a*g, a*f-b*e)
        return both

    def derive(self, u, v):
        i, bu, du = self.basis(self.flat[0], self.degree[0], u)
        j, bv, dv = self.basis(self.flat[1], self.degree[1], v)
        # Row by row along v first, then across. Large solids ask for this a million times.
        p, pu, pv = [0.]*4, [0.]*4, [0.]*4
        for f, g, row in zip(bu, du, self.poles[i:i+len(bu)]):
            x = y = z = w = a = b = c = d = 0.
            for m, n, (px, py, pz, pw) in zip(bv, dv, row[j:j+len(bv)]):
                x += m*px
                y += m*py
                z += m*pz
                w += m*pw
                a += n*px
                b += n*py
                c += n*pz
                d += n*pw
            for k, q, r in ((0, x, a), (1, y, b), (2, z, c), (3, w, d)):
                p[k] += f*q
                pu[k] += g*q
                pv[k] += f*r
        w = p[3]
        s = tuple(x/w for x in p[:3])
        return s, tuple((x-s[c]*pu[3])/w for c, x in enumerate(pu[:3])), tuple((x-s[c]*pv[3])/w for c, x in enumerate(pv[:3]))


def ball(tag, d, via):
    need(len(d) > 13 and unpack_from('<I', d, 4)[0] == 5 and d[:4] == d[8:12] and d[12] in (0, 4), 'rolling ball form')
    n, at = unpack_from('<I', d)[0], 13+4*(d[12] == 0)
    need(2 <= n < 4096 and len(d) >= at+8*n+1+240*n+63, 'rolling ball size')
    knots = unpack_from(f'<{n}d', d, at)
    at += 8*n
    need(d[at] in (0, 1), 'rolling ball form')
    at += 1+4*n*(d[at] == 0)
    lanes = [[unpack_from('<10d', d, at+80*(n*k+i)) for i in range(n)] for k in range(3)]
    u0, u1, v0, v1, size = unpack_from('<5d', d, at+240*n)
    rows = tuple(zip(*lanes))
    need(all(a < b for a, b in zip(knots, knots[1:])) and u0 < u1 and v0 == 0 < v1 and size > 0, 'rolling ball limits')
    need(all(isfinite(x) for r in rows for q in r for x in q), 'rolling ball numbers')
    for value, *_ in rows:
        r, q = dist(value[:3], value[6:9]), dist(value[3:6], value[6:9])
        need(abs(r-q) < 1e-3*max(1., r) and -1e-9 < value[9] < 3.14, 'ball does not touch both rails')
    # The angle is stored beside the rails. Its second derivative is off in native files too and is not compared.
    for row in rows:
        angle, slope, _ = angle_error(row)
        need(angle < 1e-7 and slope*(knots[-1]-knots[0]) < 1e-3, 'angle that is not between the rails')
    return Ball(tag, knots, rows, size, (u0, u1, v0, v1), via)


def angle_error(row):
    """How far the stored angle of one knot and its two derivatives are from those of the rails about the centre."""
    a = [add(k[:3], k[6:9], -1) for k in row]
    b = [add(k[3:6], k[6:9], -1) for k in row]
    dot = lambda p, q: sum(x*y for x, y in zip(p, q))
    times = lambda p, q: (dot(p[0], q[0]), dot(p[1], q[0])+dot(p[0], q[1]), dot(p[2], q[0])+2*dot(p[1], q[1])+dot(p[0], q[2]))
    c, q, w = times(a, b), times(a, a), times(b, b)
    n = q[0]*w[0], q[1]*w[0]+q[0]*w[1], q[2]*w[0]+2*q[1]*w[1]+q[0]*w[2]
    if not n[0] > 0:
        return 0., 0., 0.
    s0 = sqrt(n[0])
    s1 = n[1]/(2*s0)
    s2 = (n[2]-2*s1*s1)/(2*s0)
    g0 = c[0]/s0
    g1 = (c[1]-g0*s1)/s0
    g2 = (c[2]-2*g1*s1-g0*s2)/s0
    t, t1, t2 = (k[9] for k in row)
    return abs(g0-cos(t)), abs(g1+sin(t)*t1), abs(g2+cos(t)*t1*t1+sin(t)*t2)


def axis(d, at):
    """One direction: degree, distinct knots, multiplicities. Integers in four bytes, or 4n+1 in one."""
    if d[at+1:at+4] == b'\0\0\0':
        degree, n = unpack_from('<2I', d, at)
        at += 8
        need(d[at] in (0, 4), 'patch form')
        lead = unpack_from('<I', d, at+1)[0] if d[at] == 0 else 0
        at += 1+4*(d[at] == 0)
        wide = True
    else:
        need(d[at] & 3 == 1 and d[at+1] & 3 == 1 and d[at+2] in (8, 12), 'patch form')
        degree, n = d[at] >> 2, d[at+1] >> 2
        lead = d[at+3] >> 2 if d[at+2] == 8 else 0
        at += 3+(d[at+2] == 8)
        wide = False
    need(1 <= degree <= 15 and 2 <= n < 4096 and len(d) > at+8*n and lead < n-1, 'patch size')
    knots = unpack_from(f'<{n}d', d, at)
    at += 8*n
    inner = {1: 1, 2: 1, 3: 1, 4: 2, 5: 3}.get(degree, degree-2)
    many = [degree+1, *[inner]*(n-2), degree+1]
    if wide:
        mode = d[at]
        need(mode in (0, 1), 'patch form')
        at += 1
        if not mode:
            many = list(unpack_from(f'<{n}I', d, at))
            at += 4*n
    need(all(a < b for a, b in zip(knots, knots[1:])) and all(1 <= m <= degree+1 for m in many), 'patch knots')
    return degree, knots, tuple(k for k, m in zip(knots, many) for _ in range(m)), at, wide, lead


def patch(tag, d, via):
    need(len(d) > 40, 'patch size')
    p, ku, fu, at, wide, _ = axis(d, 0)
    q, kv, fv, at, again, _ = axis(d, at)
    need(wide == again, 'patch form')
    nu, nv = len(fu)-p-1, len(fv)-q-1
    if wide:
        mode = unpack_from('<H', d, at)[0]
        at += 2
    else:
        mode = {1: 0, 5: 1}.get(d[at], 9)
        at += 1
    need(mode in (0, 1) and nu > p and nv > q and len(d) >= at+24*nu*nv, 'patch form')
    grid = [[unpack_from('<3d', d, at+24*(nv*i+j)) for j in range(nv)] for i in range(nu)]
    at += 24*nu*nv
    weight = [[1.]*nv for _ in range(nu)]
    if mode:
        need(len(d) >= at+8*nu*nv, 'packed weights')
        weight = [list(unpack_from(f'<{nv}d', d, at+8*nv*i)) for i in range(nu)]
        at += 8*nu*nv
    need(len(d)-at in (152, 154) or not wide and len(d)-at == 141, 'patch size')                # limits and their knots, not read here
    need(all(0 < w < 1e6 for r in weight for w in r), 'patch weights')
    need(all(isfinite(x) for r in grid for p_ in r for x in p_), 'patch poles')
    poles = tuple(tuple((*(w*x for x in xyz), w) for xyz, w in zip(a, b)) for a, b in zip(grid, weight))
    return Patch(tag, (p, q), (fu, fv), poles, (ku[0], ku[-1], kv[0], kv[-1]), (ku, kv), via)


# Curves in a chart ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Chart:
    """What tools.brep206 asks of a chart curve."""
    tag: int
    support: int
    span: tuple
    knots: tuple = ()
    lead: int = 0
    b = ()

    def pieces(self, a, b):
        lo, hi = min(a, b), max(a, b)
        cuts = [lo, *(k for k in self.knots if lo < k < hi), hi]
        if a > b:
            cuts.reverse()
        return list(zip(cuts, cuts[1:]))

    def parameter(self, value, arc):
        """A station counts from the knot that its arc number names."""
        if not self.knots:
            if arc != 1:
                raise api.Open('arc number of a curve without knots')
            return value
        k = self.lead+arc-1
        if not 0 <= k < len(self.knots):
            raise api.Open('arc number')
        return self.knots[k]+value


@dataclass(frozen=True)
class Spline(Chart):
    """Class 21, a polynomial spline."""
    degree: int = 1
    flat: tuple = ()
    poles: tuple = ()
    kind: int = 0x21

    def _sum(self, t, which):
        i, *rows = Patch.basis(self.flat, self.degree, t)
        return tuple(sum(x*self.poles[i+k][c] for k, x in enumerate(rows[which])) for c in (0, 1))

    def at(self, t):
        return self._sum(t, 0)

    def slope(self, t):
        return self._sum(t, 1)


@dataclass(frozen=True)
class GreatCircle(Chart):
    """Class 1D on a sphere: U runs with the parameter, V is the latitude of a plane through the centre."""
    shift: float = 0.
    way: float = 1.
    scale: float = 1.
    tilt: float = 0.
    rate: float = 1.
    phase: float = 0.
    kind: int = 0x1d

    def at(self, t):
        return self.shift+self.way*t, self.scale*atan(self.tilt*cos(self.rate*t+self.phase))

    def slope(self, t):
        q = self.rate*t+self.phase
        k = self.tilt*cos(q)
        return self.way, -self.scale*self.tilt*sin(q)*self.rate/(1+k*k)


@dataclass(frozen=True)
class Ellipse(Chart):
    """Class 1A. The parameter is the angle on the half axes times the root of the sum of their squares."""
    centre: tuple = (0., 0.)
    axes: tuple = (1., 1.)
    tilt: float = 0.
    turn: float = 1.
    kind: int = 0x1a

    def _place(self, x, y):
        c, s = cos(self.tilt), sin(self.tilt)
        return c*x-s*y, s*x+c*y

    def at(self, t):
        q = self.turn*t/hypot(*self.axes)
        x, y = self._place(self.axes[0]*cos(q), self.axes[1]*sin(q))
        return self.centre[0]+x, self.centre[1]+y

    def slope(self, t):
        k = self.turn/hypot(*self.axes)
        return self._place(-k*self.axes[0]*sin(k*t), k*self.axes[1]*cos(k*t))


def short(tag, support, d):
    """A spline with its integers as 4n+1 in one byte. Two forms, both found on the edges of sketches (H-248).

    1e, 1a or 3a: the last parameter, behind an arc number where bit 4 of the first byte is clear, one direction as `axis` reads
    it, the poles. 01: degree, 0, 0, knots and 0, the knots, their multiplicities, the poles, then first and last arc, first and
    last parameter, 1, 0."""
    if d[0] in (0x1e, 0x1a, 0x3a):
        at = 1+(d[0] & 4 == 0)
        need(len(d) > 40 and (at == 1 or d[1] & 3 == 1), 'spline form')
        arc, (last,) = d[1] >> 2 if at == 2 else 1, unpack_from('<d', d, at)
        degree, knots, flat, at, wide, lead = axis(d, at+8)
        n, first, begin = len(flat)-degree-1, 0., 1
        # One more byte, 4n+1, behind the poles of one spline that carries an extrusion. What it says is not known.
        need(not wide and n > degree and (len(d) == at+16*n or len(d) == at+16*n+1 and d[0] == 0x3a and d[-1] & 3 == 1), 'spline form')
    else:
        need(d[0] == 1 and d[2:4] == b'\1\1' and d[5] == 1 and d[1] & 3 == d[4] & 3 == 1 and d[1] > 1 and d[4] > 5, 'spline form')
        degree, k, lead = d[1] >> 2, d[4] >> 2, 0
        need(degree <= 15 and len(d) > 6+9*k, 'spline form')
        knots, many = unpack_from(f'<{k}d', d, 6), [x >> 2 for x in d[6+8*k:6+9*k]]
        need(all(x & 3 == 1 for x in d[6+8*k:6+9*k]) and all(1 <= m <= degree+1 for m in many), 'spline form')
        flat, at = tuple(x for x, m in zip(knots, many) for _ in range(m)), 6+9*k
        n = len(flat)-degree-1
        need(n > degree and len(d) == at+16*n+36 and d[-2:] == b'\0\7', 'spline form')
        begin, arc = d[at+16*n] >> 2, d[at+16*n+1] >> 2
        first, last, one, zero = unpack_from('<4d', d, at+16*n+2)
        need(one == 1 and zero == 0, 'spline limits')
    poles = tuple(unpack_from('<2d', d, at+16*i) for i in range(n))
    need(all(a < b for a, b in zip(knots, knots[1:])) and begin >= 1 and arc >= 1 and lead+max(begin, arc) < len(knots), 'spline limits')
    span = knots[lead+begin-1]+first, knots[lead+arc-1]+last
    need(knots[0]-1e-6 <= span[0] < span[1] <= knots[-1]+1e-6 and all(map(isfinite, (x for p in poles for x in p))), 'spline limits')
    return Spline(tag, support, span, knots, lead, degree, flat, poles)


def curve(record, support, d):
    """The hook of brep206.pcurve, for the forms it leaves open."""
    tag = record.tag
    if record.kind == 0x21 and d[:2] != b'\0\0':
        return short(tag, support, d)
    if record.kind == 0x21:
        need(d[:2] == b'\0\0' and len(d) > 60, 'spline form')
        degree, knots, flat, at, wide, lead = axis(d, 2)
        n = len(flat)-degree-1
        # Behind the limits: nothing, or how the curve goes on beyond its first and last knot.
        need(wide and n > degree and 39 <= len(d)-at-16*n <= 45 and d[at+16*n:at+16*n+2] == b'\1\0'
             and d[-2:] == b'\xfe\xff', 'spline form')
        poles = tuple(unpack_from('<2d', d, at+16*i) for i in range(n))
        at += 16*n+2
        count, more = unpack_from('<2I', d, at)
        last, one, zero = unpack_from('<3d', d, at+10)
        need(one == 1 and zero == 0 and count >= 1 and lead+count < len(knots) and last > 0, 'spline limits')
        span = knots[lead], knots[lead+count-1]+last
        return Spline(tag, support, span, knots, lead, degree, flat, poles)
    if record.kind == 0x1d:
        need(len(d) == 103 and d[32:36] == b'\x41\1\0\x81' and d[60:63] == b'\x41\7\0', 'great circle form')
        u0, u1, v0, v1 = unpack_from('<4d', d)
        shift, way, zero = unpack_from('<3d', d, 36)
        scale, tilt, rate, phase, none = unpack_from('<5d', d, 63)
        need(way in (1, -1) and zero == none == 0 and scale > 0 and abs(rate*scale+way) < 1e-9, 'great circle')
        return GreatCircle(tag, support, tuple(sorted((way*(u0-shift), way*(u1-shift)))), (), 0, shift, way, scale, tilt, rate, phase)
    if record.kind == 0x1a:
        need(len(d) == 74 and d[16:18] == b'\5\5', 'ellipse form')
        u, v, p, q, tilt, lo, hi, turn, _ = unpack_from('<2d', d)+unpack_from('<7d', d, 18)
        need(p > 0 and q > 0 and lo < hi and turn in (1, -1), 'ellipse')
        return Ellipse(tag, support, (lo, hi), (), 0, (u, v), (p, q), tilt, turn)
    if record.kind == 0x19:
        need(len(d) == 57 and d[40] == 0, 'circle form')
        u, v, r, lo, hi, turn, _ = unpack_from('<5d', d)+unpack_from('<2d', d, 41)
        need(r > 0 and lo < hi and abs(abs(turn)-1) < 1e-9, 'circle')
        return api.Pcurve(tag, api.CIRCLE, support, (u, v), radius=r, turn=1 if turn > 0 else -1, span=(lo, hi))
    raise api.Open(f'curve class {record.kind:02x}')


# Swept carriers ------------------------------------------------------------------------------

RAIL = 0x16


@dataclass(frozen=True)
class Rail(Spline):
    """Class 16, a polynomial spline in space that an extrusion takes as its profile. Seen in R30."""
    kind: int = RAIL

    def _sum(self, t, which):
        i, *rows = Patch.basis(self.flat, self.degree, t)
        return tuple(sum(x*self.poles[i+k][c] for k, x in enumerate(rows[which])) for c in (0, 1, 2))


class Space:
    """Stands for the surface of a profile that lies in space and on no surface."""
    kind, breaks = api.PLANE, ((), ())


def rail(record):
    """The axis of a patch, its poles, then the range it is used in, 1 and 0."""
    d = record.data
    degree, knots, flat, at, wide, lead = axis(d, 0)
    n = len(flat)-degree-1
    # The long form is the one that tools.older233 gives the curves of R19 and before.
    need(d[at:at+1+wide] == (b'\0\0' if wide else b'\1') and n > degree and len(d) == at+1+24*n+(37 if wide else 36), 'form of a curve in space')
    at += 1+wide
    poles = tuple(unpack_from('<3d', d, at+24*i) for i in range(n))
    at += 24*n
    first, last = unpack_from('<2H', d, at) if wide else (d[at] >> 2, d[at+1] >> 2)
    lo, hi, one, zero = unpack_from('<4d', d, at+2+2*wide)
    need(one == 1 and zero == 0 and 1 <= first <= last < len(knots) and all(isfinite(x) for p in poles for x in p), 'form of a curve in space')
    return Rail(record.tag, 0, (knots[lead+first-1]+lo, knots[lead+last-1]+hi), knots, lead, degree, flat, poles)


@dataclass(frozen=True)
class Swept(Derived):
    """A profile along u, moved along a direction (2C) or turned about an axis (2D) along v.

    The profile is a chart curve of a plane, or of another surface."""
    tag: int
    kind: int
    plane: object
    profile: object
    domain: tuple
    origin: tuple = (0., 0., 0.)   # of the axis
    way: tuple = (0., 0., 1.)      # direction or axis
    scale: float = 1.
    via: tuple = ()

    @property
    def turns(self):
        """A round profile repeats along u, a revolution along v."""
        p = self.profile
        size = p.radius if p.kind == 0x19 else hypot(*p.axes) if p.kind == 0x1a else None
        return tau*size if size else None, tau*self.scale if self.kind == 0x2d else None

    @cached_property
    def breaks(self):
        """Knots of the profile, and where it crosses a knot line of the surface it is drawn on."""
        p, lines = self.profile, self.plane.breaks
        if not any(lines):
            return p.knots, ()
        # A face can leave the stored limits. A line is cut everywhere, other profiles end at their knots or repeat.
        lo, hi = (-1e9, 1e9) if p.kind == api.LINE else (min(p.span[0], self.domain[0]), max(p.span[1], self.domain[1]))
        cuts = {t for a, b in p.pieces(lo, hi) for t in api.crossings(p, a, b, lines)}
        return tuple(sorted({*p.knots, *cuts})), ()

    def line(self, t):
        a, b = self.profile.at(t), self.profile.slope(t)
        if self.profile.kind == RAIL:
            return a, b
        x, y = self.plane.partials(*a)
        return self.plane.at(*a), tuple(b[0]*x[i]+b[1]*y[i] for i in range(3))

    def turned(self, p, q):
        """Rodrigues, about the axis direction."""
        c, s, n = cos(q), sin(q), self.way
        w, d = cross(n, p), sum(x*y for x, y in zip(n, p))*(1-c)
        return tuple(c*p[i]+s*w[i]+d*n[i] for i in range(3))

    def derive(self, u, v):
        p, d = self.line(u)
        if self.kind == 0x2c:
            return add(p, self.way, v), d, self.way
        q = self.turned(add(p, self.origin, -1), v/self.scale)
        return add(self.origin, q), self.turned(d, v/self.scale), tuple(x/self.scale for x in cross(self.way, q))


def swept(book, record, via):
    """Needs the readers of tools.brep206 for the profile: a chart curve of a surface, direct or in a wrapper."""
    tag = record.tag
    (name,), i = api.refs(record, 1)
    d = record.data[i:]
    inner = book.get(name)
    if inner.kind in api.WRAPPER:
        names, _ = api.refs(inner)
        name = names[0]
    if inner.kind == RAIL and record.kind == 0x2c:
        profile, plane = rail(inner), Space()
    else:
        profile = api.pcurve(book, name)
        plane = api.surface(book, profile.support)
    if record.kind == 0x2c:
        need(len(d) in (74, 80), 'extrusion form')
        *way, v0, v1, one, zero, u0, u1 = unpack_from('<9d', d)
        first, last = unpack_from('<2I', d, 72) if len(d) == 80 else (d[72] >> 2, d[73] >> 2)
        need(abs(sum(x*x for x in way)-1) < 1e-9 and v0 < v1 and one == 1 and zero == 0, 'extrusion')
        domain = profile.parameter(u0, first), profile.parameter(u1, last), v0, v1
        return Swept(tag, 0x2c, plane, profile, domain, way=tuple(way), via=via)
    need(len(d) in (171, 180), 'revolution form')
    v = unpack_from('<16d', d)
    first, last, at = (*unpack_from('<2I', d, 128), 136) if len(d) == 180 else (d[128] >> 2, d[129] >> 2, 130)
    scale, one, also, zero = unpack_from('<4d', d, at)
    need(abs(sum(x*x for x in v[9:12])-1) < 1e-9 and scale > 0 and one == also == 1 and zero == 0, 'revolution')
    return Swept(tag, 0x2d, plane, profile, (profile.parameter(v[14], first), profile.parameter(v[15], last), v[12], v[13]),
                 tuple(v[:3]), tuple(v[9:12]), scale, via)


def carrier(book, record, via):
    """The hook of brep206.surface."""
    if record.kind == BALL:
        return ball(record.tag, record.data, via)
    if record.kind == PATCH:
        return patch(record.tag, record.data, via)
    if record.kind == 0x40:  # a profile curve, four limits and rulings follow, not used and not compared
        names, _ = api.refs(record)
        need(len(names) == 2, 'ruled form')
        return guide(record.tag, book.get(names[0], 0x39).data, via)
    if record.kind == 0x39:
        return guide(record.tag, record.data, via)
    if record.kind == 0x31:
        (name,), i = api.refs(record, 1)
        need(len(record.data) == i+40, 'offset form')
        far, u0, v0, u1, v1 = unpack_from('<5d', record.data, i)
        need(all(map(isfinite, (far, u0, v0, u1, v1))) and u0 < u1 and v0 < v1, 'offset form')
        return Offset(record.tag, api.surface(book, name), far, (u0, u1, v0, v1), via)
    return swept(book, record, via)
