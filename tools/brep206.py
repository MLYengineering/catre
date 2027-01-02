"""H-206. Read one stored solid of CGMGeom as an oriented boundary graph. Read-only.

    python3 -S -m tools.brep206 PART            the visible volumes, one summary each
    python3 -S -m tools.brep206 PART --all      every volume of the stream, with tools and earlier results
    python3 -S -m tools.brep206 PART --full     adds byte ranges and references of every link

The history is asked for one thing, which volumes the part shows. The specification, the
display and STEP are not consulted. Positions are zero-based and half-open in the logical
CGMGeom stream. Lengths are in mm. A carrier (surface, curve) is mostly wider than the
face, a face is what its loops leave of it. Unsupported records raise `Open`, nothing is
guessed from coordinates.

Record framing and the compact references follow cadmpeg docs/formats/catia.md
sections 5.9 to 5.14 and 6.7 (CC BY 4.0). The orientation rules are measured
here, see formats/h206.md. Freeform surfaces are in tools/freeform216.py.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import wraps
import json
from math import acos, asin, atan2, cos, dist, fsum, hypot, isfinite, pi, sin, sqrt, tau
from pathlib import Path
from struct import error as StructError, unpack_from

PLANE, CYLINDER, CONE, SPHERE, TORUS = 0x27, 0x28, 0x29, 0x2a, 0x2b
NAMES = {PLANE: 'plane', CYLINDER: 'cylinder', CONE: 'cone', SPHERE: 'sphere', TORUS: 'torus'}
# A fillet, chamfer, offset or alias names the surface it results in first.
CONSTRUCTION = {0x2e: 'alias', 0x30: 'offset', 0x37: 'fillet', 0x38: 'chart alias', 0x3b: 'chamfer'}
LINE, CIRCLE, JET = 0x18, 0x19, 0x20
FREE = {0x2c: 'extrusion', 0x2d: 'revolution', 0x32: 'rolling ball', 0x34: 'patch',
        0x31: 'offset', 0x39: 'ruled', 0x40: 'ruled'}    # tools.freeform216
NAMES |= FREE
SOLID, REGION, SHELL, FACE, LOOP, EDGE, VERTEX = 0x65, 0x60, 0x61, 0x5f, 0x62, 0x5e, 0x5d
POINT, STATION, BODY = 5, 6, 0x5b


class Open(ValueError):
    """A record this reader does not claim to understand."""


def need(ok, why):
    if not ok:
        raise Open(why)


def sound(*values):
    """Numbers a part can hold: finite and below ten kilometres."""
    need(all(abs(v) < 1e7+1 for v in values), 'number out of range')      # false for NaN too


def once(memo, key, work, *args):
    """Only with a memo from the caller. It is stale once a record changes in memory."""
    if memo is None:
        return work(*args)
    if key not in memo:
        memo[key] = work(*args)
    return memo[key]


def guarded(work):
    """Broken numbers end in Open like every other record this reader does not take."""
    @wraps(work)
    def run(*args, **more):
        try:
            return work(*args, **more)
        except (ValueError, OverflowError, ZeroDivisionError, StructError, IndexError, RecursionError) as error:
            if isinstance(error, Open):
                raise
            raise Open(f'numbers: {error}') from None
    return run


@dataclass(frozen=True)
class Record:
    tag: int
    kind: int
    flags: int
    start: int            # of the framed record
    body: int             # of the payload
    end: int
    data: bytes


@dataclass
class Book:
    records: dict
    begin: int            # first record
    end: int              # first byte that is not a record
    size: int
    listed: tuple = ()    # groups the preface names, which the file shows

    def get(self, tag, *kinds):
        need(tag in self.records, 'reference to no record')
        r = self.records[tag]
        need(not kinds or r.kind in kinds, f'class {r.kind:02x} where {"/".join("%02x" % k for k in kinds)} is expected')
        return r


def preface(cgm, pos):
    """Number of records, listed groups and the place behind them. Later releases put marks before the same numbers."""
    def read(at, gap):
        count, at = counter(cgm, at)
        need(cgm[at:at+gap] == bytes(gap), 'preface')
        groups, at = counter(cgm, at+gap)
        need(groups <= len(cgm)-at, 'preface')
        listed = []
        for _ in range(groups):
            tag, at = counter(cgm, at)
            listed.append(tag)
        at += cgm[at:at+2] == b'\0\x17'                       # R28 and later
        need(cgm[at:at+2] in (b'\x17\0', b'\x17\1') and cgm[at+2:at+5] == b'\xa8\x06\x7a' and at+13 <= len(cgm), 'preface')
        return count, tuple(listed), at+13
    if cgm[pos:pos+2] in (b'\xb5\x75', b'\xb5\x77', b'\xbf\x77'):
        return read(pos+2, 0)
    if cgm[pos:pos+4] == b'\6\xb5\x75\1':
        return read(pos+4, 0)
    need(cgm[pos:pos+4] == b'\x08\xb5\x75\xc1' and cgm[pos+4:pos+5] in (b'\7', b'\x0f'), 'no allocation run, an older object stream')
    found = []
    # Nothing, 8 or 18 bytes that differ from file to file, and a number that is 3 or 4.
    for skip in (0, 8) if cgm[pos+4] == 7 else (18,):
        if cgm[pos+5+skip:pos+9+skip] in (b'\3\0\0\0', b'\4\0\0\0'):
            try:
                found.append(read(pos+9+skip, 1))
            except (Open, StructError):
                pass
    need(len(found) == 1, 'preface')
    return found[0]


def walk(cgm):
    """Every allocation of the stream, with the groups that its preface lists.

    The preface states the number of records and their size, and both must hold at the end. This count and the two
    points below are those of H-239. A step with its second bit set goes back. A record of flag 0B has two more bytes
    behind its step."""
    need(len(cgm) > 9 and cgm[0] == 1 and unpack_from('<I', cgm, 1)[0] == len(cgm)-5, 'not a CGM allocation stream')
    pos = 5
    for _ in range(2):
        need(pos+4 <= len(cgm), 'stream header')
        pos += 4+unpack_from('<I', cgm, pos)[0]
    count, listed, pos = preface(cgm, pos)
    begin = pos
    end = pos+unpack_from('<I', cgm, pos-4)[0]
    need(end <= len(cgm), 'size of the allocation run')
    tag, out = 0, {}
    for _ in range(count):
        need(pos+5 <= end, 'number of allocations')
        lead, flags, kind = cgm[pos:pos+3]
        need(flags & 15 in (3, 11), 'allocation')
        if 0xb2 <= lead <= 0xb7:
            width, base, size = lead-0xb1, pos+4, cgm[pos+3]
        else:
            need(0xa5 <= lead <= 0xaa and pos+7 <= end, 'allocation')
            width, base, size = lead-0xa4, pos+7, unpack_from('<I', cgm, pos+3)[0]
        body, width = base+width, width-2*(flags & 15 == 11)
        need(1 <= width <= 4 and body+size <= end, 'allocation')
        mark = cgm[base]
        if width == 1:
            need(mark & 1, 'allocation step')
            step = mark >> 2
        else:
            need(mark & 0xfd == 4*(width-1), 'allocation step')
            step = int.from_bytes(cgm[base+1:base+width], 'little')
        tag += -step-1 if mark & 2 else step
        need(tag > 0 and tag not in out, 'allocation step')
        out[tag] = Record(tag, kind, flags, pos, body, body+size, cgm[body:body+size])
        pos = body+size
    need(pos == end, 'number of allocations')
    from tools import short240
    return short240.widen(Book(out, begin, pos, len(cgm), listed))


def token(tag, data, i):
    """One reference, a distance back or forward from the record that holds it."""
    need(i < len(data), 'reference outside record')
    f = data[i]
    i += 1
    if f & 1:
        n = f >> 2
    else:
        width = f >> 2
        need(1 <= width <= 3 and i+width <= len(data), 'reference width')
        n = int.from_bytes(data[i:i+width], 'little')
        i += width
    return (tag+1+n if f & 2 else tag-n), i


def counter(data, i):
    """A list length: 80+n in one byte, else a mask of the bytes that follow."""
    need(i < len(data), 'empty record')
    lead = data[i]
    i += 1
    if lead >= 0x80:
        return lead-0x80, i
    need(lead & 7 == 0 and 1 <= lead >> 3 <= 7, 'count')
    n = 0
    for k in range(3):
        if lead >> 3+k & 1:
            need(i < len(data), 'count')
            n |= data[i] << 8*k
            i += 1
    return n, i


def refs(r, n=None):
    """The references at the head of a record and the position behind them. n=None reads a counted list."""
    i = 0
    if n is None:
        n, i = counter(r.data, 0)
    out = []
    for _ in range(n):
        target, i = token(r.tag, r.data, i)
        out.append(target)
    return out, i


def sign(data, i):
    """A stored plus or minus one, as i16 or in one byte. Returns value and end."""
    if data[i:i+2] in (b'\x01\0', b'\xff\xff'):
        return (1 if data[i] == 1 else -1), i+2
    if data[i:i+1] in (b'\x05', b'\x03'):
        return (1 if data[i] == 5 else -1), i+1
    raise Open('sign')


# Carriers ------------------------------------------------------------------------------------

def add(a, b, k=1.):
    return tuple(x+k*y for x, y in zip(a, b))


def dot(a, b):
    return fsum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


@dataclass(frozen=True)
class Surface:
    """S(u, v) in mm. u and v are lengths, for the curved kinds an arc length on `scale`."""
    tag: int
    kind: int
    origin: tuple
    x: tuple
    y: tuple
    z: tuple                       # chart normal of a plane, axis of the others
    radius: float = 0.
    minor: float = 0.
    angle: float = 0.
    scale: tuple = (1., 1.)
    domain: tuple = None           # stored chart rectangle, mostly wider than the face
    via: tuple = ()                # construction records between face and carrier

    def at(self, u, v):
        o, x, y, z = self.origin, self.x, self.y, self.z
        if self.kind == PLANE:
            return tuple(o[i]+u*x[i]+v*y[i] for i in range(3))
        a = u/self.scale[0]
        c, s = cos(a), sin(a)
        e = tuple(c*x[i]+s*y[i] for i in range(3))
        if self.kind == CYLINDER:
            return tuple(o[i]+self.radius*e[i]+v*z[i] for i in range(3))
        if self.kind == CONE:
            r, h = self.radius+v*cos(self.angle), v*sin(self.angle)
        else:
            b = v/self.scale[1]
            r, h = self.radius+self.minor*cos(b), self.minor*sin(b)
        return tuple(o[i]+r*e[i]+h*z[i] for i in range(3))

    def partials(self, u, v):
        """dS/du and dS/dv."""
        x, y, z = self.x, self.y, self.z
        if self.kind == PLANE:
            return x, y
        k = 1/self.scale[0]
        c, s = cos(u*k), sin(u*k)
        e = tuple(c*x[i]+s*y[i] for i in range(3))
        t = tuple(k*(c*y[i]-s*x[i]) for i in range(3))
        if self.kind == CYLINDER:
            return tuple(self.radius*q for q in t), z
        if self.kind == CONE:
            ca, sa = cos(self.angle), sin(self.angle)
            return tuple((self.radius+v*ca)*q for q in t), tuple(ca*e[i]+sa*z[i] for i in range(3))
        b = v/self.scale[1]
        w = self.minor/self.scale[1]
        return (tuple((self.radius+self.minor*cos(b))*q for q in t),
                tuple(w*(cos(b)*z[i]-sin(b)*e[i]) for i in range(3)))

    def jacobian(self, u, v):
        """dS/du x dS/dv, the chart normal times the area it covers."""
        return cross(*self.partials(u, v))

    breaks = (), ()                # where the surface is not smooth, in u and in v

    def both(self, u, v):
        return self.at(u, v), self.jacobian(u, v)

    def strip(self, v, held):
        """Point and normal along u at one v, where integrals ask for many. `held` keeps what hangs on u alone."""
        o, x, y, z = self.origin, self.x, self.y, self.z
        if self.kind == PLANE:
            n, (a, b, c), (d, e, f) = cross(x, y), x, (o[i]+v*y[i] for i in range(3))
            return lambda u: ((d+u*a, e+u*b, f+u*c), n)
        if self.kind == CYLINDER:
            r, h, dr, dh = self.radius, v, 0., 1.
        elif self.kind == CONE:
            dr, dh = cos(self.angle), sin(self.angle)
            r, h = self.radius+v*dr, v*dh
        else:
            b, w = v/self.scale[1], self.minor/self.scale[1]
            r, h, dr, dh = self.radius+self.minor*cos(b), self.minor*sin(b), -w*sin(b), w*cos(b)
        k = 1/self.scale[0]
        a, b, c = (o[i]+h*z[i] for i in range(3))
        dr, dh = r*dr, r*dh

        def both(u):
            if u not in held:
                p, q = cos(u*k), sin(u*k)
                e = tuple(p*x[i]+q*y[i] for i in range(3))
                t = tuple(k*(p*y[i]-q*x[i]) for i in range(3))
                held[u] = *e, *cross(t, e), *cross(t, z)
            d, e, f, g, h, i, l, m, n = held[u]
            return (a+r*d, b+r*e, c+r*f), (dr*g+dh*l, dr*h+dh*m, dr*i+dh*n)
        return both

    @property
    def turns(self):
        """Chart length after which the same points return, in u and in v."""
        if self.kind == PLANE:
            return None, None
        return tau*self.scale[0], tau*self.scale[1] if self.kind == TORUS else None


def masked(data):
    """Origin and two directions. A set bit of the low six says that component is zero and absent."""
    need(len(data) >= 25, 'carrier size')
    origin, mask = unpack_from('<3d', data), data[24]
    at, parts = 25, []
    for bit in range(6):
        if mask >> bit & 1:
            parts.append(0.)
        else:
            need(at+8 <= len(data), 'direction outside record')
            parts.append(unpack_from('<d', data, at)[0])
            at += 8
    x, y = tuple(parts[:3]), tuple(parts[3:])
    sound(*origin, *x, *y)
    need(abs(dot(x, x)-1) < 1e-9 and abs(dot(y, y)-1) < 1e-9
         and abs(dot(x, y)) < 1e-9, 'directions')
    return origin, mask, x, y, at


def frame(x, y, z):
    need(all(abs(dot(a, a)-1) < 1e-9 for a in (x, y, z)) and
         max(abs(dot(x, y)), abs(dot(y, z)), abs(dot(x, z))) < 1e-9, 'frame')


@guarded
def surface(book, tag):
    """Follow a face to the surface that carries it."""
    via = []
    while True:
        r = book.get(tag)
        if r.kind not in CONSTRUCTION:
            break
        need(len(via) < 8 and r.data, 'construction chain')
        via.append((tag, r.kind))
        # An alias and an offset write their references without a count.
        names, _ = refs(r, {0x2e: 1, 0x30: 2}.get(r.kind))
        need(names, 'construction without a surface')
        tag = names[0]
    d, via = r.data, tuple(via)
    if r.kind in FREE:
        from tools import freeform216
        return freeform216.carrier(book, r, via)
    if r.kind == PLANE:
        origin, mask, x, y, at = masked(d)
        need(mask >> 6 in (1, 3) and len(d) == at+(32 if mask >> 6 == 1 else 0), 'plane form')
        domain = unpack_from('<4d', d, at) if mask >> 6 == 1 else None
        return Surface(tag, r.kind, origin, x, y, cross(x, y), domain=domain, via=via)
    if r.kind == CYLINDER:
        origin, mask, x, y, at = masked(d)
        need(mask >> 6 == 0 and len(d) >= at+41, 'cylinder form')
        radius, *domain = unpack_from('<5d', d, at)
        sound(radius, *domain)
        tail = d[at+40:]
        need(radius > 0 and (tail == b'\x07' or len(tail) == 9 and tail[0] in (3, 6)), 'cylinder form')
        # An offset cylinder keeps the chart of its source: 06 and the quotient of the two radii.
        factor = unpack_from('<d', tail, 1)[0] if tail[0] == 6 else 1.
        need(1e-6 < factor < 1e6, 'cylinder form')
        return Surface(tag, r.kind, origin, x, y, cross(x, y), radius, scale=(radius/factor, 1.), domain=tuple(domain), via=via)
    if r.kind == CONE:
        need(len(d) == 184, 'cone form')
        v = unpack_from('<23d', d)
        sound(*v)
        x, y, z = v[3:6], v[6:9], v[9:12]
        frame(x, y, z)
        need(0 < v[12] < pi/2 and v[18] > 0 and v[19:21] == (1., 0.), 'cone form')
        return Surface(tag, r.kind, v[:3], x, y, z, v[13], angle=v[12], scale=(v[18], 1.),
                       domain=(v[14]*v[18], v[15]*v[18], v[16], v[17]), via=via)
    if r.kind == SPHERE:
        need(len(d) == 152, 'sphere form')
        v = unpack_from('<19d', d)
        sound(*v)
        rad, k = v[12], v[17]
        need(rad > 0 and k > 0, 'sphere form')
        x, y, z = (tuple(q/rad for q in v[i:i+3]) for i in (3, 6, 9))
        frame(x, y, z)
        return Surface(tag, r.kind, v[:3], x, y, z, 0., rad, scale=(k, k), domain=tuple(k*q for q in v[13:17]), via=via)
    if r.kind == TORUS:
        need(len(d) == 200, 'torus form')
        v = unpack_from('<25d', d)
        sound(*v)
        x, y, z = v[3:6], v[6:9], v[9:12]
        frame(x, y, z)
        need(v[13] > 0 and v[22] > 0 and v[23] > 0, 'torus form')
        return Surface(tag, r.kind, v[:3], x, y, z, v[12], v[13], scale=(v[22], v[23]),
                       domain=(v[14]*v[22], v[15]*v[22], v[18]*v[23], v[19]*v[23]), via=via)
    raise Open(f'surface class {r.kind:02x}')


@dataclass(frozen=True)
class Pcurve:
    """A curve in the chart of its surface, parameter in mm. Full for a circle, endless for a line."""
    tag: int
    kind: int
    support: int
    a: tuple                       # line: point, direction. circle: centre. jet: (u, v, u', v', u'', v'') per knot
    b: tuple = ()
    radius: float = 0.
    turn: int = 1
    span: tuple = ()
    knots: tuple = ()              # jet: one quintic between two knots
    lead: int = 0                  # knots before arc number 1

    def _arc(self, t):
        """Value, first derivative of the quintic that has the stored position and two derivatives at both knots."""
        k = min(max(bisect_right(self.knots, t)-1, 0), len(self.knots)-2)
        h = self.knots[k+1]-self.knots[k]
        x = (t-self.knots[k])/h
        p, q = self.a[k], self.a[k+1]
        out = []
        for i in (0, 1):
            c0, c1, c2 = p[i], p[2+i]*h, p[4+i]*h*h/2
            d0, d1, d2 = q[i]-c0-c1-c2, q[2+i]*h-c1-2*c2, q[4+i]*h*h-2*c2
            c3, c4, c5 = 10*d0-4*d1+d2/2, -15*d0+7*d1-d2, 6*d0-3*d1+d2/2
            out.append((c0+x*(c1+x*(c2+x*(c3+x*(c4+x*c5)))), (c1+x*(2*c2+x*(3*c3+x*(4*c4+x*5*c5))))/h))
        return out

    def at(self, t):
        if self.kind == LINE:
            return self.a[0]+t*self.b[0], self.a[1]+t*self.b[1]
        if self.kind == JET:
            (u, _), (v, _) = self._arc(t)
            return u, v
        q = self.turn*t/self.radius
        return self.a[0]+self.radius*cos(q), self.a[1]+self.radius*sin(q)

    def slope(self, t):
        if self.kind == LINE:
            return self.b
        if self.kind == JET:
            (_, u), (_, v) = self._arc(t)
            return u, v
        q = self.turn*t/self.radius
        return -self.turn*sin(q), self.turn*cos(q)

    def pieces(self, a, b):
        """The way from a to b, cut where the curve is not smooth."""
        lo, hi = min(a, b), max(a, b)
        cuts = [lo, *(k for k in self.knots if lo < k < hi), hi]
        if a > b:
            cuts.reverse()
        return list(zip(cuts, cuts[1:]))

    def parameter(self, value, arc):
        """A station counts from the knot that its arc number names."""
        if self.kind != JET:
            need(arc == 1, 'arc number of a curve without knots')
            return value
        k = self.lead+arc-1
        need(0 <= k < len(self.knots), 'arc number')
        return self.knots[k]+value


def jet(r, support, d):
    """Class 20: knots, position and first derivative, the second derivative, then the used range."""
    head = d[:1] == b'\x15'
    if head:
        need(len(d) > 3 and d[1] & 3 == 1 and d[2] in (4, 8, 12), 'jet form')
        n, at, lead = d[1] >> 2, 3, 0
        if d[2] == 8:
            need(d[3] & 3 == 1, 'jet form')
            lead, at = d[3] >> 2, 4
    else:
        need(len(d) > 13 and unpack_from('<I', d)[0] == 5 and d[8] in (0, 4), 'jet form')
        n, at, lead = unpack_from('<I', d, 4)[0], 9, 0
        if d[8] == 0:
            lead, at = unpack_from('<I', d, 9)[0], 13
    need(2 <= n < 4096 and len(d) > at+56*n and lead < n-1, 'jet size')
    knots = unpack_from(f'<{n}d', d, at)
    at += 8*n
    if head:
        at += d[2] == 4
        need(d[at] == 4*n+1 and d[at+1] == 1, 'jet form')
        first, second = at+2, at+2+32*n+1
        end = second+16*n
        need(d[end+16:] in (b'\x07', b'\x07\0'), 'jet form')
    else:
        need(d[at:at+1] == b'\1' and unpack_from('<H', d, at+1)[0] == n and d[at+5+32*n:at+7+32*n] == b'\1\0', 'jet form')
        first, second = at+5, at+7+32*n
        end = second+16*n
        need(d[end+16:] == b'\xfe\xff', 'jet form')
    span = unpack_from('<2d', d, end)
    # Six lanes of n numbers: u, v, u', v', then u'', v''.
    jets = tuple(zip(*(unpack_from(f'<{n}d', d, first+8*n*i) for i in range(4)),
                     *(unpack_from(f'<{n}d', d, second+8*n*i) for i in range(2))))
    need(all(a < b for a, b in zip(knots, knots[1:])) and span[0] < span[1]
         and all(map(isfinite, (x for j in jets for x in j))), 'jet')
    return Pcurve(r.tag, JET, support, jets, span=span, knots=knots, lead=lead)


@guarded
def pcurve(book, tag):
    r = book.get(tag)
    need(r.kind in (LINE, CIRCLE, JET, 0x1a, 0x1d, 0x21), f'curve class {r.kind:02x}')
    (support,), i = refs(r, 1)
    d = r.data[i:]
    if r.kind == CIRCLE and len(d) == 57 and d[16:24] == b'\1\0\0\0\1\0\0\0':
        d = d[:16]+d[24:]          # first and last arc, one and one
    if r.kind in (0x1a, 0x1d, 0x21) or r.kind == CIRCLE and len(d) == 57:
        from tools import freeform216
        return freeform216.curve(r, support, d)
    if r.kind == JET:
        return jet(r, support, d)
    if r.kind == LINE:
        # The mode is a 16-bit number, or the same number as a compact one: 01, 05, 09.
        wide = len(d) in (26, 50)
        need(wide or len(d) in (25, 49) and d[0] in (1, 5, 9), 'line form')
        mode = unpack_from('<H', d)[0] if wide else d[0] >> 2
        need(mode in (0, 1, 2) and len(d) == (48 if mode == 0 else 24)+1+wide, 'line form')
        d = d[1+wide:]
        if mode == 0:
            u, v, du, dv, lo, hi = unpack_from('<6d', d)
        else:
            c, lo, hi = unpack_from('<3d', d)
            u, v, du, dv = (c, 0., 0., 1.) if mode == 1 else (0., c, 1., 0.)
        sound(u, v, du, dv, lo, hi)
        # In the chart of an offset surface a line keeps the speed of the curve it came from.
        need(1e-6 < hypot(du, dv) < 1e6 and lo < hi, 'line')
        return Pcurve(tag, LINE, support, (u, v), (du, dv), span=(lo, hi))
    need(len(d) == 49 and d[40] in (1, 0xff), 'circle form')
    u, v, rad, lo, hi = unpack_from('<5d', d)
    sound(u, v, rad, lo, hi)
    need(rad > 1e-9 and lo < hi, 'circle')
    return Pcurve(tag, CIRCLE, support, (u, v), radius=rad, turn=1 if d[40] == 1 else -1, span=(lo, hi))


# Boundary graph ------------------------------------------------------------------------------

@dataclass(frozen=True)
class Edge:
    tag: int
    curve: int                     # record of the shared 3D curve, None when the edge names none
    start: int                     # vertex tags
    end: int
    stations: tuple                # {curve tag: parameter} at start and at end


@dataclass(frozen=True)
class Use:
    """One member of one loop."""
    edge: int
    curve: int
    bits: int                      # the three stored bits
    forward: bool                  # from the start to the end of the edge


@dataclass(frozen=True)
class Loop:
    tag: int
    control: int
    uses: tuple                    # in the order in which they follow each other
    reverse: bool                  # that order is the stored one backwards

    @property
    def outer(self):
        return not self.control & 0x10

    @property
    def turned(self):
        return bool(self.control & 0x80)


@dataclass(frozen=True)
class Face:
    tag: int
    surface: int
    sign: int                      # the sign at the end of the face record
    member: int                    # the sign its shell gives it, +1 when the bit is clear
    loops: tuple


@dataclass
class Solid:
    tag: int                       # class 65
    shells: dict                   # shell tag: [Face]
    edges: dict
    points: dict                   # vertex tag: roster tag
    inner: tuple = ()              # shells that bound a cavity, by their stored mark


def stations(book, tag):
    r = book.get(tag, STATION)
    names, i = refs(r)
    # The arc number takes four bytes or one, 4n+1. It is signed: -1 occurs where knots stand before the first arc.
    step = next((w for w in (12, 9) if names and len(r.data) == i+w*len(names)), None)
    need(step, 'station form')
    out = {}
    for k, name in enumerate(names):
        value, arc = unpack_from('<di' if step == 12 else '<dB', r.data, i+step*k)
        if step == 9:
            need(arc & 3 == 1, 'station form')
            arc >>= 2
        sound(value)
        need(out.setdefault(name, (value, arc)) == (value, arc), 'station')
    return out


def edge(book, tag):
    r = book.get(tag, EDGE)
    ends, i = [], 0
    while i < len(r.data)-1:
        target, i = token(tag, r.data, i)
        ends.append(target)
    need(i == len(r.data)-1 and len(ends) in (4, 5), 'edge form')
    curve = ends.pop(0) if len(ends) == 5 else None
    a, b, low, high = ends
    for v, s in ((a, low), (b, high)):
        vertex = book.get(v, VERTEX)
        (point,), _ = refs(vertex, 1)
        uses, _ = refs(book.get(point, POINT))
        need(s in uses, 'vertex does not list the station of its edge')
    return Edge(tag, curve, a, b, (stations(book, low), stations(book, high)))


def loop(book, tag, carrier, face_sign):
    r = book.get(tag, LOOP)
    names, i = refs(r)
    n, odd = divmod(len(names), 2)
    need(odd and n and names[-1] == carrier, 'loop names another surface than its face')
    again, i = counter(r.data, i)
    width = (3*n+7)//8
    need(again == n and i+1+width <= len(r.data), 'loop count')
    control = r.data[i]
    need(control in (0x41, 0x50, 0xc1, 0xd0), 'loop control')
    word = int.from_bytes(r.data[i+1:i+1+width], 'little')
    need(not word >> 3*n, 'loop bits')
    uses = []
    for k in range(n):
        bits = word >> 3*k & 7
        uses.append(Use(names[2*k+1], names[2*k], bits, bool(bits & 1)))
    # Measured: the senses run with the stored order exactly when these two signs agree.
    reverse = (face_sign < 0) != bool(control & 0x80)
    return Loop(tag, control, tuple(uses[::-1] if reverse else uses), reverse)


@guarded
def solid(book, tag):
    r = book.get(tag, SOLID)
    regions, _ = refs(r)
    shells, edges, points, inner = {}, {}, {}, []
    for region in regions:
        for shell in refs(book.get(region, REGION))[0]:
            s = book.get(shell, SHELL)
            names, i = refs(s)
            n, width = len(names), (len(names)+11)//8
            need(n and len(set(names)) == n and shell not in shells, 'shell roster')
            # A zero byte can stand before the bits. Their first four are 1 for an outer shell and 8 for a cavity.
            i += s.data[i:i+1] == b'\0'
            word = int.from_bytes(s.data[i:i+width], 'little')
            need(len(s.data) > i+width and word & 15 in (1, 8) and not word >> n+4, 'shell bits')
            if word & 15 == 8:
                inner.append(shell)
            sign(s.data, i+width)
            faces = []
            for k, name in enumerate(names):
                f = book.get(name, FACE)
                links, j = refs(f)
                need(links, 'face form')
                carrier, *loops = links
                value, end = sign(f.data, j)
                need(loops and len(set(loops)) == len(loops) and end == len(f.data), 'face form')
                ring = tuple(loop(book, t, carrier, value) for t in loops)
                for use in (u for q in ring for u in q.uses):
                    if use.edge not in edges:
                        e = edges[use.edge] = edge(book, use.edge)
                        for v in (e.start, e.end):
                            points[v] = refs(book.get(v, VERTEX), 1)[0][0]
                faces.append(Face(name, carrier, value, -1 if word >> k+4 & 1 else 1, ring))
            shells[shell] = faces
    return Solid(tag, shells, edges, points, tuple(inner))


def solids(book):
    """Tags of the volumes in stored order. An R21 stream keeps the results of every step."""
    return [t for t, r in book.records.items() if r.kind == SOLID]


# Measurement ---------------------------------------------------------------------------------

WRAPPER = (0x23, 0x24, 0x25)       # an edge in space, given by its curves on the two faces


@dataclass(frozen=True)
class Relation:
    """How the two chart curves of an edge share its parameter, class 23 to 25."""
    first: int
    second: int
    form: int                      # 1, 2 the same parameter. 3 first = shift + k * second. 5 pairs of samples
    slack: float                   # the distance between both curves in mm that the file allows itself
    k: float = 1.
    shift: float = 0.
    samples: tuple = ()

    def other(self, curve, t):
        """Parameter on the other curve, or None between two samples."""
        if self.form < 3:
            return t
        if self.form == 3:
            return (t-self.shift)/self.k if curve == self.first else self.k*t+self.shift
        i = 0 if curve == self.first else 1
        row = min(self.samples, key=lambda p: abs(p[i]-t))
        return row[1-i] if abs(row[i]-t) < 1e-9*max(1., abs(t)) else None

    def bracket(self, t):
        """The two samples on the second curve between which a parameter of the first one lies."""
        exact = self.other(self.first, t)
        if exact is not None:
            return exact, exact
        ends = [p[0] for p in self.samples]
        # An end of the edge can pass the last sample by rounding, at most 0.0003 mm in the development parts.
        need(ends[0]-.001 < t < ends[-1]+.001, 'station outside of the samples')
        k = min(max(bisect_right(ends, t), 1), len(ends)-1)
        return tuple(sorted((self.samples[k-1][1], self.samples[k][1])))


def relation(book, tag):
    """None for the forms that are not read: one curve, three curves, abbreviated numbers."""
    r = book.get(tag, *WRAPPER)
    names, i = refs(r)
    d = r.data[i:]
    if len(names) == 2:
        names = [through(book, n) if n in book.records else n for n in names]
    if len(names) != 2 or d[:1] not in (b'\x0a', b'\x0b') or d[2:3] != b'\0':
        return None
    form, closing = d[1], 8*(d[0] == 10)
    if form in (1, 2, 3) and len(d) == 3+{1: 40, 2: 56, 3: 72}[form]+closing:
        v = unpack_from('<7d', d, 3) if form == 3 else (*unpack_from('<3d', d, 3), 0., 0., 1., 0.)
        need(v[5], 'map')
        return Relation(*names, form, abs(v[2]), v[5], v[6])      # rounding can leave -1e-15
    if form == 5 and d[0] == 10 and len(d) > 50:
        slack = unpack_from('<d', d, 19)[0]
        n, at = counter(d, 43)
        need(n > 1 and len(d) == at+16*n+24, 'sampled map')
        a, b = unpack_from(f'<{n}d', d, at), unpack_from(f'<{n}d', d, at+8*n)
        need(all(x < y for x, y in zip(a, a[1:])) and len({x < y for x, y in zip(b, b[1:])}) == 1, 'sampled map')
        return Relation(*names, form, abs(slack), samples=tuple(zip(a, b)))     # 26 of 623 store it negative here
    return None


def in_space(book, edge_):
    """The record of the curve in space that carries both ends of an edge, and its chart curves, the leading one first.

    A curve of class 24 names one chart curve with its limits. It can stand inside a relation of two."""
    a, b = edge_.stations
    wraps = {w: refs(book.get(w))[0] for w in a if w in b and book.get(w).kind in WRAPPER}
    inner, todo = set(), [n for names in wraps.values() for n in names]
    while todo:
        n = todo.pop()
        if n not in inner and book.get(n).kind in WRAPPER:
            inner.add(n)
            todo += refs(book.get(n))[0]
    outer = [w for w in wraps if w not in inner]
    need(len(outer) == 1, 'edge without one curve in space')
    return outer[0], [through(book, n) for n in wraps[outer[0]]]


def through(book, tag):
    """The chart curve behind a curve in space that stands in the place of one. It is the first again, whose parameter it has."""
    for _ in range(16):
        if book.get(tag).kind not in WRAPPER:
            return tag
        tag = refs(book.get(tag))[0][0]
    raise Open('chain of curves')


def on_charts(book, tag, ends, how='space', depth=0):
    """{chart curve: (both ends, how)} for a curve in space with the parameters of its ends.

    The first curve of a relation has the same parameter, the second one follows through the relation. Each of them can
    be a relation again. An end between two samples is the pair of both. None where a form is not read."""
    need(depth < 16, 'chain of curves')
    out = {}
    for place, name in enumerate(refs(book.get(tag))[0]):
        there, way = ends, how
        if place:
            link = relation(book, tag)
            if link:
                there = [link.other(link.first, t) for t in ends]
                way = 'samples' if link.form == 5 else 'map'
                if None in there:
                    there, way = [link.bracket(t) for t in ends], 'between samples'
            else:
                there, way = None, 'corner'
        if book.get(name).kind not in WRAPPER:
            found = {name: (there, way)}
        elif there is None or way == 'between samples':
            found = {n: (None, 'corner') for n in below(book, name)}
        else:
            found = on_charts(book, name, there, way, depth+1)
        for n, row in found.items():
            if out.get(n, (None,))[0] is None:
                out[n] = row
    return out


def below(book, tag, depth=0):
    """Every chart curve under a curve in space."""
    need(depth < 16, 'chain of curves')
    if book.get(tag).kind not in WRAPPER:
        return [tag]
    return [n for name in refs(book.get(tag))[0] for n in below(book, name, depth+1)]


def located(book, edge_, curve):
    a, b = edge_.stations
    w, names = in_space(book, edge_)
    need(curve in below(book, w), 'curve is not one of the edge')
    first = pcurve(book, names[0])
    at = names[0] if names[0] in a and names[0] in b and names[0] != curve else w
    return on_charts(book, w, [first.parameter(*x[at]) for x in (a, b)])[curve]


def mapped(book, edge_, chart):
    """Start and end parameter on a chart curve, and how they are stored."""
    a, b = edge_.stations
    curve = chart.tag
    if curve in a and curve in b:
        return chart.parameter(*a[curve]), chart.parameter(*b[curve]), 'station'
    # The curve in space has the parameter of its first chart curve, in every form of the relation.
    ends, how = located(book, edge_, curve)
    return (*ends, how) if ends and how != 'between samples' else None


def leading(book, edge_, place=0):
    """Does the curve in space have the parameter of its first chart curve? None where the stations do not state both.

    Within 0.001 mm. On splines both numbers differ by rounding, at most 0.0006 mm in the development parts."""
    try:
        w, names = in_space(book, edge_)
    except Open:
        return None
    if len(names) <= place or any(names[place] not in x for x in edge_.stations):
        return None
    c = pcurve(book, names[place])
    try:
        return all(abs(c.parameter(*x[w])-c.parameter(*x[names[place]])) < .001 for x in edge_.stations)
    except Open:
        return False


def brackets(book, edge_, curve):
    """For a curve behind a sampled relation: between which samples both ends of the edge lie."""
    ends, how = located(book, edge_, curve)
    return ends if how == 'between samples' else None


def growth(book, edge_, use):
    """+1 when the chart curve runs from the start of the edge to its end. Bit 1 compares it with the curve in space."""
    a, b = edge_.stations
    w, _ = in_space(book, edge_)
    return (1 if b[w][::-1] > a[w][::-1] else -1)*(1 if use.bits & 2 else -1)


def unwind(face, curve, a, b, direction):
    """Points repeat after a full turn. Take the pair that runs in the stored direction and stays on the chart."""
    if curve.kind == CIRCLE:
        turn = tau*curve.radius
        return a, a+direction*((b-a)*direction % turn or turn)
    along = next((k for k in (0, 1) if curve.kind == LINE and abs(curve.b[1-k]) < 1e-6*abs(curve.b[k])), None)
    turn = face.turns[along] if along is not None else None
    if not turn:
        return a, b
    turn /= abs(curve.b[along])
    pairs = {(round(x, 7), round(y, 7)): (x, y) for x in (a, a-turn, a+turn) for y in (b, b-turn, b+turn)
             if (y-x)*direction > 0}
    # The stored span of the curve decides. Where the edge lies outside of it, the chart of the surface does.
    for lo, hi, place in ((*curve.span, lambda t: t), (*face.domain[2*along:2*along+2], lambda t: curve.at(t)[along])):
        fits = [p for p in pairs.values() if all(lo-1e-6 <= place(t) <= hi+1e-6 for t in p)]
        if len(fits) == 1:
            return fits[0]
    raise Open('turn of a chart curve')


def nearest(face, curve, point, span=None):
    """Parameter inside a span, if none is given the stored one, where the chart curve passes closest to a point."""
    lo, hi = span or curve.span
    if lo == hi:
        return lo
    reach = lambda t: dist(face.at(*curve.at(t)), point)
    n = 32+8*len(curve.knots)
    t = min((lo+(hi-lo)*k/n for k in range(n+1)), key=reach)
    for _ in range(40):
        h = (hi-lo)*1e-5
        p, q = face.at(*curve.at(t-h)), face.at(*curve.at(t+h))
        d = tuple((b-a)/(2*h) for a, b in zip(p, q))
        size = dot(d, d)
        need(size > 0, 'chart curve stands still')
        step = dot(add(point, face.at(*curve.at(t)), -1), d)/size
        t += step
        if abs(step) < 1e-12*max(1., abs(t)):
            break
    need(not span or lo-.002 <= t <= hi+.002, 'corner outside of its samples')
    return t


def _gauss(n):
    nodes = []
    for k in range(n):
        x = cos(pi*(k+.75)/(n+.5))
        for _ in range(50):
            p, q = 1., 0.
            for j in range(n):
                p, q = ((2*j+1)*x*p-j*q)/(j+1), p
            slope = n*(x*p-q)/(x*x-1)
            x -= p/slope
            if abs(p/slope) < 1e-16:
                break
        nodes.append((x, 2/((1-x*x)*slope*slope)))
    return nodes


GAUSS = {n: _gauss(n) for n in (3, 8, 16)}


def crossings(c, lo, hi, breaks):
    """Parameters between two limits of one smooth piece where a chart curve meets a knot line of its surface."""
    out = set()
    for k in (0, 1):
        lines = breaks[k]
        if not lines:
            continue
        if c.kind == LINE:
            if abs(c.b[k]) > 1e-9:
                out |= {t for t in ((x-c.a[k])/c.b[k] for x in lines) if min(lo, hi) < t < max(lo, hi)}
            continue
        steps = [lo+(hi-lo)*i/8 for i in range(9)]
        seen = [c.at(t)[k] for t in steps]
        for a, b, x, y in zip(steps, steps[1:], seen, seen[1:]):
            for line in lines[bisect_right(lines, min(x, y)):bisect_right(lines, max(x, y))]:
                p, q = a, b
                for _ in range(44):
                    m = (p+q)/2
                    p, q = (m, q) if (c.at(m)[k] < line) == (x < y) else (p, m)
                out.add((p+q)/2)
    return out


def crossed(c, a, b, breaks):
    """Pieces of the way from a to b, cut also where the chart curve meets a knot line of the surface."""
    out = []
    for lo, hi in c.pieces(a, b):
        row = sorted({lo, hi} | crossings(c, lo, hi, breaks), reverse=lo > hi)
        out += zip(row, row[1:])
    return out


@dataclass
class Shape:
    """A solid with its carriers and chart curves, everything in mm."""
    solid: Solid
    surfaces: dict                 # face tag: Surface
    curves: dict                   # curve tag: Pcurve
    limits: dict                   # (loop, place): (from, to, how), in the direction of the senses
    places: dict                   # vertex tag: point
    gap: float                     # largest distance between two statements of one vertex, pair by pair
    slack: float                   # largest step between two members of a loop in the chart, poles aside
    poles: int = 0                 # loop corners where the chart jumps and the point does not
    how: Counter = field(default_factory=Counter)
    jumps: dict = field(default_factory=lambda: defaultdict(list))     # loop: the way in the chart at a pole
    total: dict = None
    memo: dict = None              # given by a caller that reads several volumes of one unchanged stream

    def way(self, q):
        """(curve, from, to) around a loop in the chart, closed also where a pole has no record."""
        return [(self.curves[u.curve], *self.limits[q.tag, k][:2]) for k, u in enumerate(q.uses)]+self.jumps[q.tag]

    def integrate(self):
        """Volume, centroid and area by integrals along the loops. No sign is chosen."""
        if self.total is None:
            self.total = self._integrate()
        return self.total

    @guarded
    def _integrate(self):
        origin = once(self.memo, 'origin', lambda: next(iter(self.places.values())))
        lanes, per_face, per_shell = [[] for _ in range(9)], {}, {}
        for shell, faces in self.solid.shells.items():
            per_shell[shell] = 0.
            for f in faces:
                v, a, *m = once(self.memo, ('face', f.tag, self._trim(f.loops)), self._face, f, origin)
                per_face[f.tag] = a*f.sign
                per_shell[shell] += v*f.sign*f.member
                for lane, x in zip(lanes, m):
                    lane.append(x*f.sign*f.member)
        sums = [fsum(x) for x in lanes]
        # The volume along x, y and z, equal for a closed boundary. Faces that do not quite close have a sum of normals,
        # and then the values depend on the point they are taken about. So it is the middle of the corners of this body.
        middle = [fsum(p[i] for p in self.places.values())/len(self.places)-origin[i] for i in range(3)]
        flux = [sums[3+i]-middle[i]*sums[6+i] for i in range(3)]
        volume = fsum(flux)/3
        centroid = None
        if volume:
            # Moments about the middle: (p-m)^2 n/2 = p^2 n/2 - m p n + m^2 n/2.
            centroid = tuple(origin[i]+middle[i]+(sums[i]-middle[i]*sums[3+i]+middle[i]**2*sums[6+i]/2)/volume for i in range(3))
        return dict(volume=volume, area=fsum(per_face.values()), faces=per_face, shells=per_shell, spread=max(flux)-min(flux), centroid=centroid)

    def _trim(self, loops):
        return tuple((q.tag, tuple(self.limits[q.tag, k][:2] for k in range(len(q.uses)))) for q in loops)

    def _face(self, f, origin):
        """Integrals over one face along its chart normal: p.n/3, area, p_i^2 n_i/2, p_i n_i and n_i, by Green's theorem in the chart."""
        s = self.surfaces[f.tag]
        rings = [self.way(q) for q in f.loops]
        base = rings[0][0][0].at(rings[0][0][1])[0]
        flat, free = s.kind == PLANE, s.kind in FREE
        sums = [[] for _ in range(11)]
        inner, strip, held = GAUSS[3 if flat else 8 if free else 16], getattr(s, 'strip', None), {}
        for c, a, b in ((c, *piece) for ring in rings for c, a, b in ring for piece in crossed(c, a, b, s.breaks)):
            for x, w in GAUSS[3 if flat and c.kind == LINE else 8 if free else 16]:
                t, half = (a+b)/2+x*(b-a)/2, (b-a)/2
                u, v = c.at(t)
                dv = c.slope(t)[1]*half*w
                if not dv or u == base:
                    continue
                lo, hi = min(base, u), max(base, u)
                cuts = [lo, *(k for k in s.breaks[0] if lo < k < hi), hi]
                both, total = strip(v, held) if strip else lambda u, v=v: s.both(u, v), [0.]*11
                for lo, hi in zip(cuts, cuts[1:]):
                    mid, reach = (lo+hi)/2, (hi-lo)/2*(1 if u > base else -1)
                    for y, z in inner:
                        (px, py, pz), (nx, ny, nz) = both(mid+y*reach)
                        px, py, pz = px-origin[0], py-origin[1], pz-origin[2]
                        k = dv*reach*z
                        a_, b_, c_ = k*nx, k*ny, k*nz
                        q = px*a_, py*b_, pz*c_
                        for i, value in enumerate((sum(q)/3, k*sqrt(nx*nx+ny*ny+nz*nz), px*q[0]/2, py*q[1]/2, pz*q[2]/2, *q, a_, b_, c_)):
                            total[i] += value
                for lane, value in zip(sums, total):
                    lane.append(value)
        return tuple(map(fsum, sums))


@guarded
def shape(book, s, tolerance=.01, memo=None):
    """Place a solid in space. Every face states its corners again, so every vertex is stated several times."""
    surfaces, curves, stated, where, late = {}, {}, {}, defaultdict(list), []
    rings = [(f, q) for faces in s.shells.values() for f in faces for q in f.loops]
    for f, q in rings:
        face = surfaces[f.tag] = once(memo, ('surface', f.surface), surface, book, f.surface)
        for k, u in enumerate(q.uses):
            c = curves[u.curve] = once(memo, ('curve', u.curve), pcurve, book, u.curve)
            need(c.support in (f.surface, face.tag), 'chart curve on another surface')
            e = s.edges[u.edge]
            found = mapped(book, e, c)
            if found:
                stated[q.tag, k] = found
                for v, t in zip((e.start, e.end), found):
                    where[v].append(face.at(*c.at(t)))
            else:
                late.append((f, q, k, u, c, e))
    # Where no record states the parameter on the second curve, the corner comes from the other
    # faces, and the distance that remains is a check of this curve, not of its limits.
    anchor = {v: tuple(fsum(p[i] for p in w)/len(w) for i in range(3)) for v, w in where.items()}
    for f, q, k, u, c, e in late:
        need(e.start in anchor and e.end in anchor, 'corner that no station places')
        face = surfaces[f.tag]
        spans = brackets(book, e, u.curve)
        a, b = (nearest(face, c, anchor[v], x) for v, x in zip((e.start, e.end), spans or (None, None)))
        if not spans:
            a, b = unwind(face, c, a, b, growth(book, e, u))
        stated[q.tag, k] = a, b, 'between samples' if spans else 'corner'
        where[e.start].append(face.at(*c.at(a)))
        where[e.end].append(face.at(*c.at(b)))
    limits, slack, poles, jumps = {}, 0., 0, defaultdict(list)
    for f, q in rings:
        face, trail = surfaces[f.tag], []
        for k, u in enumerate(q.uses):
            a, b, source = stated[q.tag, k]
            limits[q.tag, k] = (a, b, source) if u.forward else (b, a, source)
            c = curves[u.curve]
            trail.append((c.at(limits[q.tag, k][0]), c.at(limits[q.tag, k][1])))
        for (_, x), (y, _) in zip(trail, trail[1:]+trail[:1]):
            step = dist(x, y)
            # Where a sphere or cone closes, one point has every u. Where a fillet runs out, one has every v.
            if step > tolerance and min(abs(x[0]-y[0]), abs(x[1]-y[1])) < tolerance and all(
                    dist(face.at(*x), face.at(*(p+w*(q_-p) for p, q_ in zip(x, y)))) < tolerance for w in (.25, .5, 1)):
                poles += 1
                jumps[q.tag].append((Pcurve(0, LINE, face.tag, x, tuple((q_-p)/step for p, q_ in zip(x, y)), span=(0., step)),
                                     0., step))
            else:
                slack = max(slack, step)
    gap = max(dist(p, q) for w in where.values() for i, p in enumerate(w) for q in w[:i+1])
    return Shape(s, surfaces, curves, limits, anchor, gap, slack, poles, Counter(x[2] for x in stated.values()), jumps,
                 memo=memo)


# One part ------------------------------------------------------------------------------------

@guarded
def extents(raw):
    """The logical CGMGeom stream, its physical pieces as half-open file ranges, and the history stream."""
    from catre.scope import named_stream
    from tools import profile98
    try:
        rows = profile98.entries(raw)
    except (ValueError, IndexError, StructError) as error:
        raise Open(f'catalog: {error}') from None
    found = defaultdict(list)
    for name, kind, payload, _, parent in rows:
        if name == 'CATStorageProperty':
            found[profile98.storage_type(payload)].append(parent)
    out = {}
    for kind in ('CGMGeom', 'CATMFBRP'):
        need(len(found[kind]) == 1, f'{len(found[kind])} {kind} containers')
        body = [(n, p) for n, _, p, _, parent in rows if parent == found[kind][0] and n.startswith('Cont_')]
        need(len(body) == 1, 'container without one stream')
        out[kind] = body[0]
    name, stream = out['CGMGeom']
    try:
        uid = b''.join(int(x, 16).to_bytes(4, 'big') for x in name[5:].split('_'))
        again, pieces = named_stream(raw, uid)
        need(again == stream, 'stream extents')
    except (ValueError, OverflowError):
        pieces = None
    return stream, pieces, out['CATMFBRP'][1]


def current(book, history):
    """Volumes under the results that the history marks as shown. The only use of the history here."""
    from catre.scope import read_graph
    try:
        scopes, _, _ = read_graph(history)
    except (ValueError, StructError) as error:
        raise Open(f'history: {error}') from None
    out = []
    for s in scopes.values():
        if s.flag == 1 and s.body in book.records and book.records[s.body].kind == BODY:
            out += [t for t in refs(book.records[s.body])[0] if book.get(t).kind == SOLID]
    return out


def read(cgm):
    """The Book of a CGMGeom stream in any form that is known: R21 and later here, R6 to R20 by tools.older233."""
    try:
        return walk(cgm)
    except Open as first:
        from tools import older233
        try:
            return older233.book(cgm)[0]
        except Open as second:
            raise Open(f'{first}, {second}') from None


def visible(book):
    """Volumes of every group that the preface lists. These are the results the history marks as shown (H-239).

    Before R12 the list can be empty although the history shows a volume, so an empty one is no answer (H-240)."""
    need(book.listed or not solids(book), 'the preface lists no group, only the history says what is shown')
    out = []
    for tag in book.listed:
        if tag in book.records and book.records[tag].kind == BODY:
            out += [t for t in refs(book.records[tag])[0] if t in book.records and book.records[t].kind == SOLID and t not in out]
    return out


def shown(raw):
    """Book and shape of the one volume the part shows."""
    stream, _, _ = extents(raw)
    book = read(stream)
    found = visible(book)
    need(len(found) == 1, f'{len(found)} shown volumes')
    return book, shape(book, solid(book, found[0]))


def circulation(s):
    """(shell, edge): the ways it is run there, as bit 0 x face sign x shell member, and the face of each use.

    Count per shell. A wall between two cells stands in both shells, with opposite shell members.
    """
    out = defaultdict(list)
    for shell, faces in s.shells.items():
        for f in faces:
            for q in f.loops:
                for u in q.uses:
                    out[shell, u.edge].append(((1 if u.forward else -1)*f.sign*f.member, f.tag))
    return dict(out)


GOLDEN = (sqrt(5)-1)/2


def reach(face, curve, lo, hi):
    """Gives the distance of a point from the part of a chart curve between two limits, lifted to space."""
    lo, hi = min(lo, hi), max(lo, hi)
    n = 24+4*len(curve.knots)
    step = (hi-lo)/n
    at = lambda t: face.at(*curve.at(t))
    grid = [at(lo+k*step) for k in range(n+1)]

    def far(point):
        k = min(range(n+1), key=lambda k: dist(grid[k], point))
        a, b = lo+max(k-1, 0)*step, lo+min(k+1, n)*step
        # Golden section, the distance has one minimum here. Of the two places asked one is among the next two again.
        p, q = b-(b-a)*GOLDEN, a+(b-a)*GOLDEN
        near, next_ = dist(at(p), point), dist(at(q), point)
        for _ in range(32):
            if near < next_:
                b, q, next_ = q, p, near
                p = b-(b-a)*GOLDEN
                near = dist(at(p), point)
            else:
                a, p, near = p, q, next_
                q = a+(b-a)*GOLDEN
                next_ = dist(at(q), point)
        return min(dist(at((a+b)/2), point), dist(grid[0], point), dist(grid[n], point))
    return far


def between(face, curve, lo, hi, point):
    """Distance of one point from the part of a chart curve between two limits. For several points keep `reach`."""
    return reach(face, curve, lo, hi)(point)


@guarded
def apart(h, edge_, loops=None):
    """Largest distance between the statements of one edge. End points alone are not enough: both halves of a circle
    share them. A spline can be wrong in one knot interval only, so each of them is looked at, from both sides.
    `loops` are the pairs (face, loop) that use the edge, for a caller that knows them."""
    uses = []
    for f, q in loops or [(f, q) for faces in h.solid.shells.values() for f in faces for q in f.loops]:
        uses += [(h.surfaces[f.tag], h.curves[u.curve], *h.limits[q.tag, k][:2]) for k, u in enumerate(q.uses)
                 if u.edge == edge_]
    far = 0.
    for other in uses[1:]:
        for (s, c, a, b), (t, d, lo, hi) in ((uses[0], other), (other, uses[0])):
            pieces = c.pieces(a, b)
            marks = (1/3, 2/3) if len(pieces) > 1 else (.25, .5, .75)
            test = reach(t, d, lo, hi)
            far = max(far, *(test(s.at(*c.at(p+(q-p)*x))) for p, q in pieces for x in marks))
    return far


@guarded
def check(h, book=None, close=.001):
    """The relations of the note on one placed solid. Returns what fails.

    With the book also the two remaining bits of every use and the stored distance of every edge. `close` is how far apart,
    in mm, two statements of one place may be. Many parts before R20 need 0.01.
    """
    s, bad = h.solid, []
    runs = circulation(s)
    for (shell, e), uses in runs.items():
        if sorted(way for way, _ in uses) != [-1, 1]:
            bad.append(f'edge {e} is not run once each way in shell {shell}')
    sides = defaultdict(list)
    for shell, faces in s.shells.items():
        for f in faces:
            sides[f.tag].append(f.member)
            for q in f.loops:
                ring = [(s.edges[u.edge].start, s.edges[u.edge].end)[::1 if u.forward else -1] for u in q.uses]
                if any(a[1] != b[0] for a, b in zip(ring, ring[1:]+ring[:1])):
                    bad.append(f'loop {q.tag} is open')
                size = _ring_area(h, q)
                # A sliver no wider than 0.001 mm has an area of either sign. Then the loop says nothing.
                if not size*f.sign*(1 if q.outer else -1) > 0 and not abs(size) <= close*_ring_length(h, q):
                    bad.append(f'loop {q.tag} runs against its face sign')
                for k, u in enumerate(q.uses):
                    lo, hi, _ = h.limits[q.tag, k]
                    if (hi > lo) != bool(u.bits & 4) ^ q.reverse:
                        bad.append(f'edge {u.edge} runs against bit 2 in loop {q.tag}')
                    if book and not _first_bit(book, s.edges[u.edge], u, lo, hi):
                        bad.append(f'edge {u.edge} runs against bit 1 in loop {q.tag}')
            if sum(q.outer for q in f.loops) != 1 and h.surfaces[f.tag].kind == PLANE:
                bad.append(f'face {f.tag} has not one outer loop')
    bad += [f'face {t} stands in {len(v)} shells with the same side' for t, v in sides.items()
            if len(v) > 1 and sorted(v) != [-1, 1]]
    if not (h.gap <= close and h.slack <= close):
        bad.append(f'corners apart by {h.gap:.6g} mm, in the chart by {h.slack:.6g} mm')
        return bad
    loops_of = defaultdict(list)
    for f, q in ((f, q) for faces in s.shells.values() for f in faces for q in f.loops):
        for e in {u.edge for u in q.uses}:
            loops_of[e].append((f, q))
    for e in s.edges.values():
        if book and leading(book, e) is False:
            bad.append(f'edge {e.tag} has another parameter in space than on its first curve')
        allowed = max(close, _slack(book, e)) if book else close
        far = once(h.memo, ('edge', e.tag, tuple(sorted(h._trim([q for _, q in loops_of[e.tag]])))), apart, h, e.tag, loops_of[e.tag])
        if not far <= 1.05*allowed:
            bad.append(f'edge {e.tag} is stated {far:.6g} mm apart')
    size = h.integrate()
    # A closed boundary has one volume along x, y and z. Faces that are off by 0.001 mm change it by that times the area.
    if not size['spread'] <= close*size['area']:
        bad.append(f'the faces do not close: the volumes along the three axes differ by {size["spread"]:.6g} mm3')
    if not size['volume'] > 0:
        bad.append('the body encloses no positive volume')
    elif len(s.shells) > 1:
        bad += [f'shell {t} is marked as {"a cavity" if t in s.inner else "an outer one"} and encloses {v:.6g} mm3'
                for t, v in size['shells'].items() if not (v < 0 if t in s.inner else v > 0)]
    return bad


def _first_bit(book, e, u, lo, hi):
    try:
        in_space(book, e)
    except Open:
        return True                # nothing to compare it with
    return ((hi > lo) == u.forward) == (growth(book, e, u) > 0)


def _slack(book, e):
    """The distance an edge allows itself. A relation that is not read allows nothing more."""
    a, b = e.stations
    allowed = [0.]
    for w in a:
        if w in b and book.get(w).kind in WRAPPER:
            try:
                link = relation(book, w)
            except Open:
                continue
            allowed.append(link.slack if link else 0.)
    return max(allowed)


def _ring_area(h, q):
    """Signed chart area of a loop, integral of u dv in the direction of the senses."""
    total, way = [], h.way(q)
    first = way[0][0].at(way[0][1])[0]
    for c, lo, hi in way:
        for a, b in c.pieces(lo, hi):
            for x, w in GAUSS[16]:
                t = (a+b)/2+x*(b-a)/2
                total.append((c.at(t)[0]-first)*c.slope(t)[1]*(b-a)/2*w)
    return fsum(total)


def _ring_length(h, q):
    """Length of a loop in the chart, from nine points per piece."""
    total = 0.
    for c, lo, hi in h.way(q):
        for a, b in c.pieces(lo, hi):
            points = [c.at(a+(b-a)*k/8) for k in range(9)]
            total += sum(dist(x, y) for x, y in zip(points, points[1:]))
    return total


def summary(h, book=None):
    m = h.integrate()
    runs = circulation(h.solid)
    faces = [f for fs in h.solid.shells.values() for f in fs]
    degree = Counter(len(v) for v in runs.values())
    shared = Counter(f.tag for f in faces)
    return dict(solid=h.solid.tag, shells=len(h.solid.shells), faces=len(faces),
                kinds=dict(sorted(Counter(NAMES[h.surfaces[f.tag].kind] for f in faces).items())),
                loops=sum(len(f.loops) for f in faces), edges=len(h.solid.edges), vertices=len(h.places),
                uses_per_edge_and_shell={str(k): v for k, v in sorted(degree.items())},
                walls_between_shells=sum(n > 1 for n in shared.values()),
                seams=sum(len({t for _, t in v}) < len(v) for v in runs.values()), poles=h.poles,
                volume_mm3=m['volume'], centroid_mm=list(m['centroid']), area_mm2=m['area'],
                corner_gap_mm=h.gap, chart_gap_mm=h.slack, limits_from=dict(h.how), findings=check(h, book))


def table(book, h):
    """The links of one solid with their bytes: [record start, payload start, record end), references, signs."""
    def span(tag):
        r = book.get(tag)
        return [r.start, r.body, r.end]
    faces_out, edges_out = [], {}
    for shell, faces in h.solid.shells.items():
        for f in faces:
            s = h.surfaces[f.tag]
            faces_out.append(dict(
                shell=shell, face=f.tag, face_bytes=span(f.tag), face_sign=f.sign, shell_member=f.member,
                named_surface=f.surface, carrier=s.tag, carrier_bytes=span(s.tag), kind=NAMES[s.kind],
                carrier_chart_mm=list(s.domain or ()),
                loops=[dict(loop=q.tag, bytes=span(q.tag), control=f'{q.control:02x}', outer=q.outer,
                            runs_backwards=q.reverse,
                            uses=[dict(edge=u.edge, chart_curve=u.curve, curve_bytes=span(u.curve), bits=u.bits,
                                       from_to=[h.solid.edges[u.edge].start, h.solid.edges[u.edge].end][::1 if u.forward else -1],
                                       limits_mm=list(h.limits[q.tag, k][:2]), limits_from=h.limits[q.tag, k][2])
                                  for k, u in enumerate(q.uses)]) for q in f.loops]))
    for e in h.solid.edges.values():
        row = dict(bytes=span(e.tag), start=e.start, end=e.end, curve_in_space=e.curve, stations=[])
        names, i = [], 0
        while i < len(book.get(e.tag).data)-1:
            t, i = token(e.tag, book.get(e.tag).data, i)
            names.append(t)
        for t, held in zip(names[-2:], e.stations):
            row['stations'].append(dict(station=t, bytes=span(t), parameters={str(k): list(v) for k, v in held.items()}))
        shared = [w for w in e.stations[0] if w in e.stations[1] and book.get(w).kind in WRAPPER]
        row['relation'] = [dict(tag=w, bytes=span(w)) for w in shared]
        edges_out[str(e.tag)] = row
    owners = [(t, r) for t, r in book.records.items() if r.kind == REGION and set(refs(r)[0]) & set(h.solid.shells)]
    return dict(solid_bytes=span(h.solid.tag), regions={str(t): span(t) for t, _ in owners},
                shells={str(t): span(t) for t in h.solid.shells}, faces=faces_out, edges=edges_out,
                vertices={str(v): dict(bytes=span(v), roster=h.solid.points[v], roster_bytes=span(h.solid.points[v]),
                                       at_mm=list(p)) for v, p in h.places.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('part', type=Path)
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--all', action='store_true', help='also tools and earlier results')
    args = parser.parse_args()
    stream, pieces, history = extents(args.part.read_bytes())
    book = walk(stream)
    out = dict(stream_bytes=len(stream), file_ranges=pieces, records=len(book.records),
               record_bytes=[book.begin, book.end], solids=[])
    for tag in solids(book) if args.all else current(book, history):
        try:
            h = shape(book, solid(book, tag))
            out['solids'].append(dict(summary(h, book), **table(book, h)) if args.full else summary(h, book))
        except Open as why:
            out['solids'].append(dict(solid=tag, open=str(why)))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    from tools.brep206 import main as run      # one copy of Open for tools.freeform216
    run()
