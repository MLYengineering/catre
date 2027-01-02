"""H-232. A second reader of CGMGeom that shares no code with the writers, and what it asks of every body.

    python3 -m tools.judge232 PART         what does not hold in the solid stream and in the frame of the file

    found = judge(cgm)                     found.bad and found.leads, [text]. found.volumes, found.unread
    bad = frame(raw)                       what the tail of the file says and its streams do not

Standard library only, and nothing of this repository: a mistake in tools.brep206 or tools.body232 cannot hide here.
The layout of the records follows cadmpeg docs/formats/catia.md (CC BY 4.0), the signs formats/h206.md.

Every edge of the stream is asked, also those of stored outlines and of planes: its corners, its two stations, the tie
of its chart curves. Then every shell: loops, sides, places, volume. Planes, cylinders, cones, spheres, tori and spline
patches are followed in space, with lines, circles, and the quintics and splines of a chart (H-249). Of other surfaces and
curves only the links and the numbers are asked, and `unread` counts them.
Nothing here says that CATIA takes a part. How many native parts keep each rule stands in formats/h232.md, and
`python3 -m tools.swap232 rules` counts it again. Read are the streams of R21. Later heads and older forms are not.
"""
import argparse
from collections import Counter, defaultdict, namedtuple
import json
from math import comb, cos, dist, hypot, pi, sin, sqrt, tau
from pathlib import Path
import struct

GROUP, SOLID, REGION, SHELL, FACE, LOOP, WIRE, VERTEX, EDGE = 0x5b, 0x65, 0x60, 0x61, 0x5f, 0x62, 0x5c, 0x5d, 0x5e
PLANE, CYLINDER, LINE, CIRCLE, STATION, ROSTER, POINT = 0x27, 0x28, 0x18, 0x19, 6, 5, 0x64
TIE = 0x24
TIES = 0x23, TIE, 0x25
CONE, SPHERE, TORUS, PATCH, QUINTIC, SPLINE = 0x29, 0x2a, 0x2b, 0x34, 0x20, 0x21
COUNTED = {GROUP, SOLID, REGION, SHELL, FACE, LOOP, WIRE, 0x23, TIE, 0x25, ROSTER, STATION, 0x37, 0x38, 0x3b}
FIXED = {PLANE: 0, CYLINDER: 0, 0x29: 0, 0x2a: 0, 0x2b: 0, PATCH: 0, 2: 0, 0xe: 0, LINE: 1, CIRCLE: 1, 0x20: 1, 0x21: 1, 0x2e: 1, 0x30: 1, VERTEX: 1, POINT: 1}
FAR = 1e7                                   # mm. Ten kilometres
CLOSE = 2e-3                                # mm. Twice the length tolerance of CATIA
TOLERANCES = (.001, 1e6, .001, 1e7, .0087266463, .0001), (.001, 1e5, .001, 1e6, .0087266463, .0001)      # one of them stands in every foot
PLAIN = bytes.fromhex('0000010100000080010100000080')        # the end of a foot without attributes of records
# Rules that some native parts leave, so they are no fault. How many stands in formats/h232.md.
LEADS = {'the head shows a body that is not there', 'an edge beyond the range of its only curve', 'the tie states a part that does not hold its edge',
         'a chart curve ends before its edge', 'a wall ends before its face', 'a plane ends before its face',
         'a station with two parameters for one point', 'a corner lists a station that no edge has', 'a corner lists the station of an edge that ends elsewhere'}

Record = namedtuple('Record', 'kind flags refs rest at')     # refs: tags. rest: the bytes behind them. at: their place
Curve = namedtuple('Curve', 'on at span arc knots lead', defaults=((), 0))     # arc: None for a line, or (centre, radius, where the whole turn begins)
Surface = namedtuple('Surface', 'at x y z radius range')     # radius 0 for a plane
Tie = namedtuple('Tie', 'curves factor shift ranges gap named')    # parameter on the first curve = shift + factor * that on the second
Side = namedtuple('Side', 'edge start end')                  # an edge with its parameter on the first curve of its tie
long = lambda b, p=0: int.from_bytes(b[p:p+4], 'little')
big = lambda b: int.from_bytes(b, 'big')
real = lambda n, b, p=0: struct.unpack_from(f'<{n}d', b, p)


class Unread(ValueError):
    """Bytes that do not follow the layout."""


def hold(ok, why):
    if not ok:
        raise Unread(why)


# The file ------------------------------------------------------------------------------------------

def streams(raw):
    """([(name, kind, number of the folder above, payload)], what the catalogue says of their places and does not hold)."""
    at, size = big(raw[8:12]), big(raw[12:16])
    tail, bad, out = raw[at:at+size], [], []
    hold(raw[:7] == b'V5_CFV2' and len(tail) == size > 68, 'no file of CATIA V5')
    p, above = 64+big(tail[64:68])+87, 1
    for _ in range(big(tail[25:27])-1):
        n = int.from_bytes(tail[p:p+2], 'little')
        name, p = tail[p+2:p+n].decode('utf-16le', 'replace').lstrip('\3\5'), p+2+n
        hold(p+85 <= size, 'catalogue of the file')
        q = p+85+20*tail[p+84]
        pieces = [(big(tail[i:i+4]), big(tail[i+4:i+8])) for i in range(p+85, q, 20)]
        data = b''.join(raw[a:a+n] for a, n in pieces)
        if big(tail[p+13:p+17]) != sum(n for _, n in pieces):
            bad.append('a stream of another length than its pieces')
        if any(a+n > at for a, n in pieces):
            bad.append('a stream beyond the catalogue')
        out.append((name, big(tail[p+7:p+9]), above, data))
        above, p = big(tail[q:q+4]), q+79
    return out, bad


def frame(raw):
    """What the tail of the file says of its size and of its streams, against the streams. Empty where it agrees."""
    held, bad = streams(raw)
    tail = raw[big(raw[8:12]):]
    if big(tail[31:35]) != len(raw):
        bad.append('the tail says another size of the file')
    if big(tail[27:31]) != sum(len(data) for _, kind, _, data in held if kind == 2):
        bad.append('the tail says another sum of the streams')
    return bad


def geometry(raw):
    """The one solid stream of a part: the container whose properties say CGMGeom."""
    held, _ = streams(raw)
    homes = {above for name, _, above, data in held if name == 'CATStorageProperty' and b'CGMGeom' in data}
    found = [data for name, _, above, data in held if above in homes and name.startswith('Cont_')]
    hold(len(found) == 1, f'{len(found)} solid streams')
    return found[0]


# The records ----------------------------------------------------------------------------------------

def counter(b, p):
    """A number of up to three bytes: 80 and the number, or a mask of the bytes that follow."""
    lead, p, n = b[p], p+1, 0
    if lead >= 128:
        return lead-128, p
    for k in range(3):
        if lead >> 3+k & 1:
            n, p = n | b[p] << 8*k, p+1
    return n, p


def reference(b, p, tag):
    """A record before or behind this one, by its distance."""
    lead, p = b[p], p+1
    if lead & 1:
        n = lead >> 2
    else:
        n, p = int.from_bytes(b[p:p+(lead >> 2)], 'little'), p+(lead >> 2)
    return tag+1+n if lead & 2 else tag-n, p


def walk(cgm):
    """({tag: Record}, tags that the head shows, {rule for head and foot: does it hold})."""
    p = 5
    hold(len(cgm) > 60 and long(cgm, 1) == len(cgm)-5, 'length of the solid stream')
    for _ in range(2):
        p += 4+long(cgm, p)
    hold(cgm[p:p+2] in (b'\xb5\x75', b'\xb5\x77'), 'another head than that of R21')
    number, p = counter(cgm, p+2)
    many, p = counter(cgm, p)
    shown = []
    for _ in range(many):
        tag, p = counter(cgm, p)
        shown.append(tag)
    p += 5
    foot, size = long(cgm, p), long(cgm, p+4)
    p, end, tag, book = p+8, p+8+size, 0, {}
    hold(end < len(cgm), 'length of the records')
    while p < end:
        lead, flags, kind = cgm[p:p+3]
        if 0xb2 <= lead <= 0xb7:
            wide, n, p = lead-0xb1, cgm[p+3], p+4
        else:
            hold(0xa5 <= lead <= 0xaa, 'a record of another form')
            wide, n, p = lead-0xa4, long(cgm, p+3), p+7
        size = wide-2*(flags & 15 == 11)        # a record of this flag has two more bytes here
        step = cgm[p] >> 2 if size == 1 else int.from_bytes(cgm[p+1:p+size], 'little')
        tag += -step-1 if cgm[p] & 2 else step
        p += wide
        data, at, i, refs = cgm[p:p+n], p, 0, []
        hold(len(data) == n and p+n <= end and tag not in book, 'a record beyond the stream')
        p += n
        if kind == EDGE:
            while i < n-1:
                t, i = reference(data, i, tag)
                refs.append(t)
        elif kind in FIXED or kind in COUNTED and n:
            many, i = (FIXED[kind], 0) if kind in FIXED else counter(data, 0)
            for _ in range(many):
                hold(i < n, 'a record with fewer names than it counts')
                t, i = reference(data, i, tag)
                refs.append(t)
        book[tag] = Record(kind, flags, tuple(refs), data[i:], at+i)
    hold(cgm[end:end+1] == b'\x80' and book, 'foot of the solid stream')
    last, i = counter(cgm, end+1)
    said = {'the head counts other records': len(book) == number, 'a tag above the last one of the foot': last >= max(book),
            'the head shows a body that is not there': all(t in book and book[t].kind == GROUP for t in shown),
            'the foot states other tolerances': any(all(abs(a-b) <= 1e-6*b for a, b in zip(real(6, cgm, i+4), t)) for t in TOLERANCES)}
    if cgm.endswith(PLAIN):                 # where attributes of records follow, the head counts up to them
        said['the head says another length of the foot'] = foot == len(cgm)-end-12
    return book, shown, said


# Shapes ---------------------------------------------------------------------------------------------

def cross(a, b):
    return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


class Wide:
    """A surface that is no plane and no cylinder. `line(v)` gives the function of u for (point, normal times area) at one v.

    turns: what has to be added to u and to v for the same point, 0 where the chart does not close. cuts: knots along u."""
    radius, turns, cuts, net = None, (0., 0.), (), None

    def __init__(self, r):
        d = r.rest
        if r.kind == PATCH:
            self.patch(d)
            return
        v = real(len(d)//8, d)
        self.at, axes, self.kind = v[:3], (v[3:6], v[6:9], v[9:12]), r.kind
        if r.kind == CONE:
            self.turn, self.big, pace, also = v[12], v[13], v[18], 1.
            self.range = v[14]*pace, v[15]*pace, v[16], v[17]
        elif r.kind == SPHERE:
            self.big, self.small, pace, also = 0., v[12], v[17], v[17]
            axes = [[x/v[12] for x in a] for a in axes]
            self.range = tuple(x*pace for x in v[13:17])
        else:
            self.big, self.small, pace, also = v[12], v[13], v[22], v[23]
            self.range = v[14]*pace, v[15]*pace, v[18]*also, v[19]*also
        hold(all(abs(dot(a, b)-(a is b)) < 1e-9 for a in axes for b in axes) and pace > 0 and also > 0, 'axes of a surface')
        self.x, self.y, self.z = axes
        self.pace, self.also = pace, also
        self.turns = tau*pace, tau*also if r.kind == TORUS else 0.

    def line(self, v):
        if self.net:
            return self.lane(v)
        if self.kind == CONE:                   # radius and height at v, and how both change with it
            r, h, dr, dh = self.big+v*cos(self.turn), v*sin(self.turn), cos(self.turn), sin(self.turn)
        else:
            w = v/self.also
            r, h, dr, dh = self.big+self.small*cos(w), self.small*sin(w), -self.small*sin(w)/self.also, self.small*cos(w)/self.also

        def there(u):
            c, s = cos(u/self.pace), sin(u/self.pace)
            out, way = ([a*p+b*q for p, q in zip(self.x, self.y)] for a, b in ((c, s), (-s, c)))
            # Along u the circle turns with r, along v the profile goes on by dr and dh. Their product in closed form.
            k = r/self.pace
            flip = dot(cross(self.x, self.y), self.z)
            return [o+r*e+h*z for o, e, z in zip(self.at, out, self.z)], [k*flip*(dh*e-dr*z) for e, z in zip(out, self.z)]
        return there

    def patch(self, d):
        """Degree, number of knots, 4, the knots, and 1 or how often each counts. For u, then for v. Then the net."""
        p, rows = 0, []
        for _ in range(2):
            n, many = long(d, p), long(d, p+4)
            hold(0 < n < 16 and 1 < many < 4096 and d[p+8] in (0, 4), 'a patch of another form')
            lead = 0 if d[p+8] else long(d, p+9)        # a patch that goes on beyond its knots counts from a later one
            p += 9 if d[p+8] else 13
            knots = real(many, d, p)
            p += 8*many
            times = [n+1, *[max(1, n-2)]*(many-2), n+1]
            if not d[p]:
                times = struct.unpack_from(f'<{many}I', d, p+1)
                p += 4*many
            p += 1
            hold(all(a < b for a, b in zip(knots, knots[1:])), 'knots of a patch')
            rows.append((n, knots, [k for k, t in zip(knots, times) for _ in range(t)], lead))
        kind, p = d[p]+256*d[p+1], p+2
        (n, ku, fu, lu), (m, kv, fv, lv) = rows
        a, b = len(fu)-n-1, len(fv)-m-1
        hold(kind in (0, 1) and len(d) in (p+(24+8*kind)*a*b+152, p+(24+8*kind)*a*b+154), 'net of a patch')
        xyz = real(3*a*b, d, p)
        w = real(a*b, d, p+24*a*b) if kind else [1.]*(a*b)
        hold(all(x > 0 for x in w), 'weights of a patch')
        hold(all(abs(x) < FAR for x in xyz), 'a pole of a patch beyond every part')
        self.net = [[[w[i*b+j]*x for x in xyz[3*(i*b+j):3*(i*b+j)+3]]+[w[i*b+j]] for j in range(b)] for i in range(a)]
        self.rows, self.cuts = rows, ku
        # Behind the net: first and last stretch of both directions, then where the chart begins and ends from the knot of that stretch.
        e = p+(24+8*kind)*a*b
        first, limits = struct.unpack_from('<4H', d, e), real(4, d, e+8)
        self.range = tuple(k[lead+i-1]+x for k, lead, i, x in zip((ku, ku, kv, kv), (lu, lu, lv, lv), first, limits))
        ends = lambda p, q: all(dist([x/a[3] for x in a[:3]], [x/b[3] for x in b[:3]]) < CLOSE for a, b in zip(p, q))
        self.turns = (ku[-1]-ku[0])*ends(self.net[0], self.net[-1]), (kv[-1]-kv[0])*ends([r[0] for r in self.net], [r[-1] for r in self.net])

    @staticmethod
    def boor(n, flat, poles, t):
        """Value and derivative by cutting corners, after de Boor."""
        k = n
        while k < len(flat)-n-2 and t >= flat[k+1]:
            k += 1
        row = [list(poles[k-n+i]) for i in range(n+1)]
        for r in range(1, n+1):
            if r == n:
                slope = [n*(b-a)/(flat[k+1]-flat[k]) for a, b in zip(row[n-1], row[n])]
            for i in range(n, r-1, -1):
                low, high = flat[k-n+i], flat[k+1+i-r]
                w = (t-low)/(high-low)
                row[i] = [(1-w)*a+w*b for a, b in zip(row[i-1], row[i])]
        return row[n], slope

    def lane(self, v):
        (n, _, fu, _), (m, _, fv, _) = self.rows
        both = [self.boor(m, fv, row, v) for row in self.net]
        here, side = [a for a, _ in both], [b for _, b in both]

        def there(u):
            p, du = self.boor(n, fu, here, u)
            dv, _ = self.boor(n, fu, side, u)
            p_ = [x/p[3] for x in p[:3]]
            du, dv = ([(x-y*q[3])/p[3] for x, y in zip(q, p_)] for q in (du, dv))
            return p_, cross(du, dv)
        return there


def surface(r):
    """A plane or a cylinder, or a surface that is `Wide`. A mask says which of the six numbers of the axes are zero."""
    if r.kind not in (PLANE, CYLINDER):
        return Wide(r)
    mask, p, v = r.rest[24], 25, []
    for k in range(6):
        v.append(0. if mask >> k & 1 else real(1, r.rest, p)[0])
        p += 8*(not mask >> k & 1)
    x, y, rest = tuple(v[:3]), tuple(v[3:]), r.rest[p:]
    radius = real(1, rest)[0] if r.kind == CYLINDER else 0.
    rest = rest[8:] if r.kind == CYLINDER else rest
    return Surface(real(3, r.rest), x, y, cross(x, y), radius, real(4, rest) if len(rest) >= 32 else None)


def quintic(r):
    """A curve of class 20: knots, and at each of them place, first and second derivative. Taken as the curve of Bezier of each stretch."""
    d = r.rest
    if long(d) != 5 or d[8] not in (0, 4):
        return None
    n, p, lead = long(d, 4), 9, 0
    if not d[8]:
        lead, p = long(d, 9), 13
    hold(1 < n < 4096 and len(d) == p+8*n+5+32*n+2+16*n+18, 'a quintic of another form')
    knots = real(n, d, p)
    a, b = p+8*n+5, p+8*n+7+32*n
    lanes = [real(n, d, a+8*n*k) for k in range(4)]+[real(n, d, b+8*n*k) for k in range(2)]
    hold(all(x < y for x, y in zip(knots, knots[1:])), 'knots of a quintic')
    hold(all(abs(x) < FAR for lane in lanes[:2] for x in lane), 'a place of a quintic beyond every part')

    def at(t):
        k = 0
        while k < n-2 and t >= knots[k+1]:
            k += 1
        h = knots[k+1]-knots[k]
        x, out = (t-knots[k])/h, []
        for i in (0, 1):
            (p, q), (v, w), (f, g) = (lanes[i+j][k:k+2] for j in (0, 2, 4))
            row = p, p+h*v/5, p+2*h*v/5+h*h*f/20, q-2*h*w/5+h*h*g/20, q-h*w/5, q
            out.append(sum(comb(5, j)*x**j*(1-x)**(5-j)*c for j, c in enumerate(row)))
        return tuple(out)
    return Curve(r.refs[0], at, real(2, d, b+16*n), None, knots, lead)


def spline(r):
    """A curve of class 21 in its long form."""
    d = r.rest
    if d[:2] != b'\0\0' or len(d) < 60 or d[10] not in (0, 4):
        return None
    n, many, p, lead = long(d, 2), long(d, 6), 11, 0
    if not d[10]:
        lead, p = long(d, 11), 15
    knots = real(many, d, p)
    p += 8*many
    times = [n+1, *[max(1, n-2)]*(many-2), n+1]
    if not d[p]:
        times = struct.unpack_from(f'<{many}I', d, p+1)
        p += 4*many
    flat = [k for k, t in zip(knots, times) for _ in range(t)]
    poles = [real(2, d, p+1+16*i) for i in range(len(flat)-n-1)]
    last = p+1+16*len(poles)
    count, = struct.unpack_from('<I', d, last+2)
    return Curve(r.refs[0], lambda t: tuple(Wide.boor(n, flat, poles, t)[0]), (knots[lead], knots[lead+count-1]+real(1, d, last+12)[0]), None, knots, lead)


def straight(on, p, q):
    """The way between two points of a chart, where a surface closes and no record says so."""
    return Curve(on, lambda t: (p[0]+t*(q[0]-p[0]), p[1]+t*(q[1]-p[1])), (0., 1.), None)


def curve(r):
    """A line or a circle of a chart, a quintic or a spline, None for the rest."""
    if r.kind in (QUINTIC, SPLINE):
        return quintic(r) if r.kind == QUINTIC else spline(r)
    if r.kind == LINE:
        form, = struct.unpack_from('<H', r.rest)
        if form == 0 and len(r.rest) == 50:
            a, b, c, d, low, high = real(6, r.rest, 2)
            return Curve(r.refs[0], lambda t: (a+t*c, b+t*d), (low, high), None)
        if form in (1, 2) and len(r.rest) == 26:
            c, low, high = real(3, r.rest, 2)
            return Curve(r.refs[0], (lambda t: (c, t)) if form == 1 else (lambda t: (t, c)), (low, high), None)
    if r.kind == CIRCLE and len(r.rest) == 49 and real(1, r.rest, 16)[0] > 0:
        a, b, q, low, high = real(5, r.rest)
        way = 1 if r.rest[40] == 1 else -1
        return Curve(r.refs[0], lambda t: (a+q*cos(t/q), b+way*q*sin(t/q)), (low, high), ((a, b), way*q, real(1, r.rest, 41)[0]))
    return None


def line(s, v):
    """The same as `Wide.line` for every surface."""
    if isinstance(s, Wide):
        return s.line(v)
    if not s.radius:
        return lambda u: (place(s, (u, v)), s.z)

    def there(u):
        p = place(s, (u, v))
        out = [cos(u/s.radius)*x+sin(u/s.radius)*y for x, y in zip(s.x, s.y)]
        return p, out
    return there


GAUSS = [(0., 128/225)]+[(k*sqrt(5-g*2*sqrt(10/7))/3, (322+g*13*sqrt(70))/900) for g in (1, -1) for k in (1, -1)]


def covered(s, pieces):
    """(integral of u dv, of the point times the normal, and of the normal) over what loops of any curves leave of a face.

    By the theorem of Green. The way along u is cut at the knots of a patch, or at an eighth of a turn."""
    base = pieces[0][0].at(pieces[0][1])[0]
    size, full, sides = 0., 0., [0.]*3
    for c, a, b in pieces:
        inner = [k for k in c.knots if min(a, b) < k < max(a, b)]
        marks = [a, *sorted(inner, reverse=a > b), b]
        parts = 2 if c.knots else 1 if not c.arc and isinstance(s, Surface) and not s.radius else 6
        for lo, hi in zip(marks, marks[1:]):
            for k in range(parts):
                half = (hi-lo)/parts/2
                middle = lo+half*(2*k+1)
                for x, w in GAUSS:
                    t, h = middle+x*half, half*1e-3
                    u, v = c.at(t)
                    dv = (8*(c.at(t+h)[1]-c.at(t-h)[1])-c.at(t+2*h)[1]+c.at(t-2*h)[1])/12/h*half*w
                    if abs(dv) < 1e-15 or u == base:
                        continue
                    size += (u-base)*dv
                    step = s.turns[0]/8 if isinstance(s, Wide) and not s.net else tau*(s.radius or 0.)/8
                    low, high = min(base, u), max(base, u)
                    cuts = [low, *(q for q in getattr(s, 'cuts', ()) if low < q < high)]
                    if step:
                        cuts += [low+i*step for i in range(1, int((high-low)/step)+1)]
                    cuts.append(high)
                    there, way = line(s, v), 1 if u > base else -1
                    for p, q in zip(cuts, cuts[1:]):
                        for y, z in GAUSS:
                            at, n = there((p+q)/2+y*(q-p)/2)
                            g = dv*way*z*(q-p)/2
                            full += g*dot(at, n)
                            sides = [i+g*j for i, j in zip(sides, n)]
    return size, full, sides


def place(s, p):
    """The point of space for a point of the chart."""
    u, v = p
    if isinstance(s, Wide):
        return tuple(s.line(v)(u)[0])
    if not s.radius:
        return tuple(o+u*x+v*y for o, x, y in zip(s.at, s.x, s.y))
    w = u/s.radius
    return tuple(o+s.radius*(cos(w)*x+sin(w)*y)+v*z for o, x, y, z in zip(s.at, s.x, s.y, s.z))


def tie(r):
    """How the chart curves of an edge share one parameter, None for forms that are not read.

    One curve alone, two with one parameter, or two with a factor and a shift. ranges: of the first curve, of the second,
    and of the edge itself on the first."""
    d = r.rest
    if d[:1] == b'\x0f' and len(r.refs) == 1 and len(d) >= 17:
        return Tie(r.refs, 1., 0., (real(2, d, 1), None, None), None, ())
    if d[:1] in (b'\n', b'\x0b') and len(r.refs) == 2:
        if d[1:3] == b'\1\0' and len(d) >= 43:
            a, b, gap, low, high = real(5, d, 3)
            return Tie(r.refs, 1., 0., ((a, b), None, (low, high)), gap, ())
        if d[1:3] == b'\3\0' and len(d) >= 75:
            v = real(9, d, 3)
            return Tie(r.refs, v[5], v[6], (v[:2], v[3:5], v[7:9]), v[2], ()) if v[5] else None
    return None


# What is asked ----------------------------------------------------------------------------------------

class Found:
    """How often each rule was asked and how often it was broken, with the records that break it."""
    def __init__(self):
        self.asked, self.where, self.unread, self.volumes = Counter(), defaultdict(list), Counter(), []

    def ask(self, rule, ok, tag):
        self.asked[rule] += 1
        if not ok:
            self.where[rule].append(tag)
        return ok

    def told(self, leads):
        return [f'{rule}, {len(tags)} times, first in record {tags[0]}' for rule, tags in self.where.items() if (rule in LEADS) == leads]

    bad = property(lambda self: self.told(False))
    leads = property(lambda self: self.told(True))


def judge(cgm):
    """Everything that is asked of one stream. Raises `Unread` where its bytes do not follow the layout."""
    try:
        return _judged(cgm)
    except (IndexError, KeyError, ArithmeticError, struct.error, ValueError) as why:
        raise why if isinstance(why, Unread) else Unread(f'{type(why).__name__}, {why}') from None


def _judged(cgm):
    book, _, said = walk(cgm)
    found = Found()
    for rule, ok in said.items():
        found.ask(rule, ok, 0)
    _Judge(book, found).all()
    return found


class _Judge:
    def __init__(self, book, found):
        self.book, self.found, self.ask = book, found, found.ask
        self.surfaces = {t: surface(r) for t, r in book.items() if r.kind in (PLANE, CYLINDER, CONE, SPHERE, TORUS, PATCH)}
        self.curves = {t: curve(r) for t, r in book.items() if r.kind in (LINE, CIRCLE, QUINTIC, SPLINE)}
        self.done = set()                   # faces of a volume
        self.spots = {}                     # {corner: its place, from the first edge that reaches it}

    def all(self):
        if not self.ask('a record that is named and not there', all(t in self.book for r in self.book.values() for t in r.refs), 0):
            return
        sides = {t: self.edge(t, r) for t, r in self.book.items() if r.kind == EDGE}
        self.rosters()
        for t, r in self.book.items():
            if r.kind == WIRE:
                self.wire(t, r)
            elif r.kind == SOLID:
                self.solid(t, r, sides)
        for t, r in self.book.items():      # the faces of planes and of open surfaces bound no volume
            if r.kind == FACE and t not in self.done:
                self.face(t, r, 1, sides, defaultdict(list), defaultdict(list), [])
        for t, r in self.book.items():
            if r.kind == GROUP and len(r.rest) == 31 and r.rest[4] == 1:
                self.box(t, r)

    # edges ......................................

    def edge(self, tag, r):
        """Its two stations name one tie, and say where on its curves the edge ends."""
        ask, book = self.ask, self.book
        if not ask('an edge without two corners and two stations', [book[t].kind for t in r.refs[-4:]] == [VERTEX]*2+[STATION]*2, tag):
            return None
        *_, start, end, one, two = r.refs
        both = book[one], book[two]
        if any(len(s.rest) not in (9*len(s.refs), 12*len(s.refs)) for s in both):
            self.found.unread['station'] += 1
            return None
        named = [[(t, self.clock(t, s.rest, len(s.rest)//len(s.refs), k)) for k, t in enumerate(s.refs)] for s in both]
        ties = {t for t, _ in named[0] if book[t].kind in TIES} & {t for t, _ in named[1]}
        if len(ties) != 1 or any(book[t].kind in TIES and t not in ties for t, _ in named[0]+named[1]):       # chains of them are not followed
            ask('the stations of an edge have no curve in common', bool({t for t, _ in named[0]} & {t for t, _ in named[1]}), tag)
            self.found.unread['edge with another curve'] += 1
            return None
        top, = ties
        held = self.held(top)
        if held is None or len(r.refs) > 4 and r.refs[0] != top or any(self.curves.get(c) is None for c in held.curves):
            self.found.unread['edge on other curves'] += 1
            return None
        at = [next(x for t, x in row if t == top) for row in named]
        ask('a station names a curve that the tie does not', all(t in held.named for row in named for t, _ in row), tag)
        for x, row in zip(at, named):
            for t, y in row:
                want = (x-held.shift)/held.factor if t in (held.named[2], held.curves[-1]) and len(held.curves) == 2 else x
                ask('a station with two parameters for one point', abs(y-want) < CLOSE, tag)
        side = Side(top, *at)
        ask('the byte of an edge says another way than its curve', bool(r.rest[-1] & 1) == (side.end > side.start), tag)
        self.ranges(tag, held, side)
        self.corners(tag, held, side, (start, end))
        return held, side, (start, end)

    def clock(self, tag, rest, size, k):
        """The parameter in a station. On a curve with knots it counts from the knot that the number behind it names."""
        value, = real(1, rest, size*k)
        for _ in range(9):
            if self.book[tag].kind not in TIES:
                break
            tag = self.book[tag].refs[0]
        c = self.curves.get(tag)
        if c is None or not c.knots:
            return value
        place = c.lead-1+(rest[size*k+8] >> 2 if size == 9 else struct.unpack_from('<i', rest, size*k+8)[0])
        hold(0 <= place < len(c.knots), 'a station beyond the knots of its curve')
        return c.knots[place]+value

    def held(self, tag):
        """The tie. A curve of it can be a tie of one curve itself, that stands for its own."""
        t = tie(self.book[tag])
        if t is None:
            return None
        curves = []
        for c in t.curves:
            inner = tie(self.book[c]) if self.book[c].kind in TIES else None
            curves.append(inner.curves[0] if inner and len(inner.curves) == 1 else c)
        return t._replace(curves=tuple(curves), named=(tag, *t.curves, *curves))

    def ranges(self, tag, held, side):
        """The ranges that the tie states, and those of its curves."""
        low, high = sorted((side.start, side.end))
        inside = lambda lo, hi, r: r[0]-CLOSE <= lo and hi <= r[1]+CLOSE
        first, second, own = held.ranges
        self.ask('the tie states a range that the edge leaves' if own else 'an edge beyond the range of its only curve', inside(low, high, first), tag)
        if own:
            self.ask('the tie states a part that its first range leaves', inside(*own, first), tag)
            self.ask('the tie states a part that does not hold its edge', inside(low, high, own), tag)
        other = sorted((t-held.shift)/held.factor for t in (low, high))
        if second:
            self.ask('the tie states a range of the second curve that the edge leaves', inside(*other, second), tag)
        for t, span in zip(held.curves, ((low, high), other)):
            c = self.curves[t]
            s = c and self.surfaces.get(c.on)
            if s:
                # A circle, or a line around a wall. Native parts give the curve of both halves the range of one.
                whole = s.turns[0]/tau if isinstance(s, Wide) else s.radius
                round_ = abs(c.arc[1]) if c.arc else 0. if c.knots else whole*(c.at(0.)[0] != c.at(1.)[0])
                half = round_ and abs(c.span[1]-c.span[0]-pi*round_) < CLOSE
                self.ask('a chart curve ends before its edge', half or inside(*span, c.span), tag)

    def corners(self, tag, held, side, ends):
        """Both curves pass the corners. Where they can be followed, the gap between them is the one that is stated."""
        ways = []
        for k, t in enumerate(held.curves):
            c = self.curves.get(t)
            s = c and self.surfaces.get(c.on)
            if s:
                ways.append((lambda t, c=c, s=s: place(s, c.at(t))) if not k else
                            (lambda t, c=c, s=s: place(s, c.at((t-held.shift)/held.factor))))
        for way in ways:
            for v, t in zip(ends, (side.start, side.end)):
                p = way(t)
                self.ask('a corner at two places', dist(self.spots.setdefault(v, p), p) < CLOSE, tag)
        if len(ways) == 2:
            low, high = sorted((side.start, side.end))
            knots = [low, *(k for k in self.curves[held.curves[0]].knots if low < k < high), high]
            parts = 8 if len(knots) == 2 else 3
            gap = max(dist(*(way(a+(b-a)*k/parts) for way in ways)) for a, b in zip(knots, knots[1:]) for k in range(parts+1))
            self.ask('the two curves of an edge lie apart', gap < CLOSE, tag)
            self.ask('the tie states another gap than that of its curves', abs(gap-held.gap) < CLOSE, tag)

    def rosters(self):
        """A corner lists the station of each edge that ends there, and no other."""
        want, used = defaultdict(set), set()
        for t, r in self.book.items():
            if r.kind == EDGE and len(r.refs) > 3:
                start, end, one, two = r.refs[-4:]
                want[start].add(one)
                want[end].add(two)
                used |= {one, two}
        for v, stations in want.items():
            r = self.book[v]
            if r.kind != VERTEX or self.book[r.refs[0]].kind != ROSTER:
                self.found.unread['corner'] += 1
                continue
            listed = set(self.book[r.refs[0]].refs)
            self.ask('a corner does not list the station of its edge', stations <= listed, v)
            self.ask('a corner lists a station that no edge has', listed <= used, v)
            self.ask('a corner lists the station of an edge that ends elsewhere', not (listed & used)-stations, v)

    def wire(self, tag, r):
        """A stored outline runs through: where one edge ends the next one begins."""
        ends = [set(self.book[e].refs[-4:-2]) for e in r.refs if self.book[e].kind == EDGE]
        if len(ends) != len(r.refs) or not ends:
            self.found.unread['wire'] += 1
            return
        self.ask('an outline with a gap', all(a & b for a, b in zip(ends, ends[1:])), tag)

    # bodies .....................................

    def box(self, tag, r):
        """The box of a group holds the corners of its faces."""
        box, todo, seen = struct.unpack_from('<6f', r.rest, 5), list(r.refs), set()
        while todo:
            t = todo.pop()
            if t not in seen and self.book[t].kind in (GROUP, SOLID, REGION, SHELL, FACE, LOOP, WIRE, EDGE, VERTEX):
                seen.add(t)
                todo += self.book[t].refs
        slack = CLOSE+1e-6*max(map(abs, box))
        self.ask('a box that does not hold its corners', all(
            box[2*k]-slack <= self.spots[v][k] <= box[2*k+1]+slack for v in seen if v in self.spots for k in range(3)), tag)

    def solid(self, tag, r, sides):
        for region in r.refs:
            for shell in self.book[region].refs:
                if self.book[region].kind != REGION or self.book[shell].kind != SHELL:
                    self.found.unread['solid'] += 1
                    continue
                volume = self.shell(shell, self.book[shell], sides)
                if volume is not None:
                    self.found.volumes.append(volume)
                    self.ask('a shell that is inside out', volume > 0, shell)

    def shell(self, tag, r, sides):
        """Every edge once each way, seen from outside. The volume, or None where a face cannot be followed."""
        ways, middles, holes = defaultdict(list), defaultdict(list), []
        rest = r.rest[1:] if r.rest[:1] == b'\0' else r.rest
        bits, total, base = int.from_bytes(rest[:(len(r.refs)+11)//8], 'little'), 0., None
        for i, f in enumerate(r.refs):
            got = self.face(f, self.book[f], -1 if bits >> i+4 & 1 else 1, sides, ways, middles, holes)
            if got is None or total is None:
                total = None
                continue
            flux, where = got
            base = base or where
            total += flux(base)
        for e, seen in ways.items():
            if not holes:                   # with a loop that is not read its edges would stand alone
                self.ask('an edge that is not run once each way', sorted(seen) == [-1, 1], e)
            if len(middles[e]) == 2:
                self.ask('two faces see one edge at two places', dist(*middles[e]) < CLOSE, e)
        # The first four bits are 8 for a cavity, which has the material outside.
        return total if total is None or bits & 15 != 8 else -total

    def face(self, tag, r, side, sides, ways, middles, holes):
        """`side` is that of the shell. Returns (the part of this face in the volume around a point, a point), or None."""
        self.done.add(tag)
        sign = 1 if r.rest[:1] in (b'\1', b'\5') else -1
        s, areas, moments, whole, where = self.surfaces.get(r.refs[0]), [], [0., 0.], True, None
        known, full, normal = 0., 0., [0.]*3    # what loops of lines and circles leave of a plane or a cylinder, and the sums of the others
        bent, full, sides_ = None, 0., [0.]*3
        bent, rings = isinstance(s, Wide), []
        for n, q in enumerate(r.refs[1:]):
            steps = self.loop(q, self.book[q], r.refs[0], n, sign, sides)
            if steps is None:
                whole = False
                holes.append(q)
                continue
            for e, forward, _, _, _, _ in steps:
                ways[e].append((1 if forward else -1)*sign*side)
            if s is None or any(c is None for _, _, c, _, _, _ in steps):
                whole = False
                continue
            area, bent = 0., isinstance(s, Wide) or any(c.knots for _, _, c, _, _, _ in steps)
            for e, _, c, a, b, middle in steps:
                middles[e].append(place(s, c.at(middle)))
                where = where or place(s, c.at(a))
                if bent:
                    continue
                p, m = self.swept(s, c, a, b)
                area += sign*p
                moments = [x+sign*y for x, y in zip(moments, m)]
            known += area
            if bent:
                area, *more = covered(s, self.pieces(steps))
                area, full, normal = sign*area, full+sign*more[0], [x+sign*y for x, y in zip(normal, more[1])]
            areas.append(area)
            # A sliver that is no wider than the tolerance has an area of either sign.
            thin = abs(area) < CLOSE*sum(dist(c.at(a), c.at(b)) for _, _, c, a, b, _ in steps)
            self.ask('an outer loop that runs the wrong way' if not n else 'a hole that runs the wrong way', thin or (area > 0) == (not n), q)
            if s.range:
                self.ask('a plane ends before its face' if s.radius == 0 else 'a wall ends before its face', all(
                    s.range[2*k]-CLOSE <= c.at(t)[k] <= s.range[2*k+1]+CLOSE for _, _, c, a, b, _ in steps for t in (a, b) for k in (0, 1)), q)
        if not whole or s is None:
            return None
        self.ask('a face without area', sum(areas) > 0 or thin, tag)

        def flux(base):
            more = side*(full-dot(base, normal))/3
            if isinstance(s, Wide):
                return more
            away = [a-b for a, b in zip(s.at, base)]
            if not s.radius:
                return more+side*known*dot(away, s.z)/3
            return more+side*(s.radius*known+dot(away, s.x)*moments[0]+dot(away, s.y)*moments[1])/3
        return flux, where

    @staticmethod
    def pieces(steps):
        """The curves of a loop, and a straight way where its surface closes to a point."""
        out = []
        for (_, _, c, a, b, _), (_, _, d, p, _, _) in zip(steps, steps[1:]+steps[:1]):
            out.append((c, a, b))
            if dist(c.at(b), d.at(p)) > CLOSE:
                out.append((straight(c.on, c.at(b), d.at(p)), 0., 1.))
        return out

    @staticmethod
    def swept(s, c, a, b):
        """(integral of u dv along a curve, the same of the direction of the wall, which is cos and sin of its angle)."""
        (u, v), (x, y) = c.at(a), c.at(b)
        if c.arc:
            (m, _), r, _ = c.arc
            p, q = a/abs(r), b/abs(r)
            return m*r*(sin(q)-sin(p))+r*abs(r)*((q-p)/2+(sin(2*q)-sin(2*p))/4), (0., 0.)
        if not s.radius or v == y:
            return (u+x)/2*(y-v), (0., 0.)
        # A straight line in the chart of a wall. Simpson with a fine step covers the rare slanted one.
        n, r = 2 if abs(x-u) < 1e-9 else 200, s.radius
        weigh = [(1 if k in (0, n) else 4 if k % 2 else 2)*(y-v)/3/n for k in range(n+1)]
        turn = [(u+(x-u)*k/n)/r for k in range(n+1)]
        return (u+x)/2*(y-v), (sum(w*r*sin(t) for w, t in zip(weigh, turn)), -sum(w*r*cos(t) for w, t in zip(weigh, turn)))

    def apart(self, on, p, q):
        """Distance of two points of a chart. On a wall a whole turn apart is the same place."""
        s = self.surfaces[on]
        if isinstance(s, Wide):
            # Where it closes to a point, all places along one side of the chart are this point.
            if min(abs(p[0]-q[0]), abs(p[1]-q[1])) < CLOSE and all(
                    dist(place(s, p), place(s, [a+w*(b-a) for a, b in zip(p, q)])) < CLOSE for w in (.25, .5, 1.)):
                return 0.
            return hypot(*(x-t*round(x/t) if t else x for x, t in zip((p[0]-q[0], p[1]-q[1]), s.turns)))
        turn, u = tau*s.radius, p[0]-q[0]
        return hypot(u-turn*round(u/turn) if turn else u, p[1]-q[1])

    def loop(self, tag, r, on, n, sign, sides):
        """[(edge, forward, curve, parameter where the walk begins and where it ends, and half way)], or None."""
        ask, many = self.ask, len(r.refs)//2
        if len(r.refs) % 2 == 0 or r.refs[-1] != on or not many:
            self.found.unread['loop'] += 1
            return None
        size, p = counter(r.rest, 0)
        control, word = r.rest[p], int.from_bytes(r.rest[p+1:p+1+(3*many+7)//8], 'little')
        ask('a loop counts other edges', size == many, tag)
        ask('a loop marked as outline where it is a hole, or the other way', bool(control & 0x10) == (n > 0), tag)
        steps, chain, good, back = [], [], True, (sign < 0) != bool(control & 0x80)
        for k in range(many):
            c, e = r.refs[2*k:2*k+2]
            got, bits = sides.get(e), word >> 3*k & 7
            if got is None or self.book[c].kind in (EDGE, LOOP, VERTEX):
                good = False
                continue
            held, side, ends = got
            forward = bool(bits & 1)
            chain.append(ends if forward else ends[::-1])
            if not ask('a loop runs on a curve that the tie of its edge does not name', c in held.curves, tag):
                good = False
                continue
            ask('a chart curve on another surface than its loop', self.book[c].refs[:1] == (on,), tag)
            a, b = (t if c == held.curves[0] else (t-held.shift)/held.factor for t in (side.start, side.end))
            ask('bit 1 of a loop', bool(bits & 2) == ((b > a) == (side.end > side.start)), tag)
            ask('bit 2 of a loop', bool(bits & 4) == ((b > a) == forward) ^ back, tag)
            steps.append((e, forward, self.curves.get(c), *((a, b) if forward else (b, a)), (a+b)/2))
        if not good:
            return None
        if back:                            # the edges follow each other against the stored order
            steps, chain = steps[::-1], chain[::-1]
        ask('a loop with a gap', all(a[1] == b[0] for a, b in zip(chain, chain[1:]+chain[:1])), tag)
        if on in self.surfaces and all(c for _, _, c, _, _, _ in steps):
            ask('a loop with a gap in its chart', all(
                self.apart(on, c.at(b), d.at(a)) < CLOSE for (_, _, c, _, b, _), (_, _, d, a, _, _) in zip(steps, steps[1:]+steps[:1])), tag)
        return steps


def part(raw):
    """The same for a whole file, as plain data."""
    found = judge(geometry(raw))
    return dict(frame=frame(raw), bad=found.bad, leads=found.leads, volumes_mm3=[round(v, 6) for v in found.volumes],
                asked=sum(found.asked.values()), unread=dict(found.unread), catia_tested=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('part', type=Path)
    said = part(parser.parse_args(argv).part.read_bytes())
    print(json.dumps(said, indent=1))
    return int(bool(said['frame'] or said['bad']))


if __name__ == '__main__':
    raise SystemExit(main())
