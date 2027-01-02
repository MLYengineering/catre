"""H-240. The short records of the compact stream, written out in the long form that tools.brep206 reads.

Many parts after R21 and some that say R17 leave out every number that follows from another record: a line that ends where
its surface ends, an end of an edge that is the end of its curve, an axis that is 0 or 1. `widen` puts them back. What is
not understood stays as it is, and brep206 then refuses it."""
from dataclasses import replace
from math import cos, pi
from struct import error as StructError, pack, unpack, unpack_from

from tools import brep206 as b

need = b.need
REACH = (-1e7, 1e7, -1e7, 1e7)         # the domain of a plane that states none


def doubles(d):
    need(len(d) % 8 == 0, 'short form')
    return list(unpack(f'<{len(d)//8}d', d))


# Planes ---------------------------------------------------------------------------------------

def plane(d):
    """One byte for the domain and the zeros of the second axis, one for those of the origin and of the first.

    1nnn 0100 and four numbers at the end, or 0000 1000 and behind the other byte 0001 1nnn. A set bit says zero. An axis
    with one number leaves it out where it is 1."""
    need(len(d) > 1, 'short plane')
    if d[0] == 8:
        need(len(d) > 2 and d[2] >> 3 == 3, 'short plane')
        second, rest, size = d[2] & 7, d[3:], 0
    else:
        need(d[0] & 0x8f == 0x84, 'short plane')
        second, rest, size = d[0] >> 4 & 7, d[2:], 4
    code, v = d[1], doubles(rest)
    need(len(v) >= size, 'short plane')
    v, domain = (v[:-size], v[-size:]) if size else (v, [])

    def part(mask, given):
        out = []
        for k in range(3):
            if mask >> k & 1:
                out.append(0.)
            elif given:
                need(v, 'short plane')
                out.append(v.pop(0))
            else:
                out.append(1.)
        need(given or sum(out) == 1, 'short plane')
        return out
    origin = part(code & 7, True)
    x, y = part(code >> 4 & 7, not code & 8), part(second, not code & 0x80)
    need(not v, 'short plane')
    return pack('<3d', *origin)+bytes([0x40 if size else 0xc0])+pack('<6d', *x, *y)+pack(f'<{size}d', *domain)


# Lines ----------------------------------------------------------------------------------------

def line(d, domain):
    """Two bits for the direction. What is left out lies on the edge of the domain (u from, u to, v from, v to)."""
    code, v = d[0], doubles(d[1:])
    u0, u1, v0, v1 = domain
    take = lambda: v.pop(0) if v else need(False, 'short line')
    if code & 3:
        need(code & 3 != 3 and not code & 0xe0, 'short line')
        up = code & 3 == 1                                    # along v at a fixed u, or along u at a fixed v
        (low, high), start = ((v0, v1), u0) if up else ((u0, u1), v0)
        fixed = start if code & 16 else take()
        lo = low if code & 4 else take()
        hi = high if code & 8 else take()
        need(not v, 'short line')
        return bytes([5 if up else 9])+pack('<3d', fixed, lo, hi)
    # Against the axis, or askew: told from the middle, and as long to both sides.
    way, at = code >> 6, code >> 4 & 3
    need(way < 3 and at < 3, 'short line')
    if code & 12 == 4:                                        # all of the domain
        need(way, 'short line')
        (low, high), ends = ((v0, v1), (u0, u1)) if way == 1 else ((u0, u1), (v0, v1))
        middle, half = (low+high)/2, (high-low)/2
        fixed = take() if not at else ends[at-1]
        lo, hi = -half, half
        u, w = (fixed, middle) if way == 1 else (middle, fixed)
    else:
        need(code & 12 in (0, 8) and not at, 'short line')
        lo = take()
        hi = -lo if code & 8 else take()
        u, w = take(), take()
    du, dv = (take(), take()) if not way else (0., -1.) if way == 1 else (-1., 0.)
    need(not v, 'short line')
    return b'\1'+pack('<6d', u, w, du, dv, lo, hi)


def carried(s, ends):
    """The two ends of v as a line leaves them out. No line lies on the pole of a ball, the tip of a cone or at the end of an endless
    wall, which can be stated at 5e6 mm too. What is left out there is 0: the equator, the circle a cone is stated with, the height of the profile."""
    def bare(v):
        if s.kind == b.PLANE:
            return False
        return (abs(v) >= 1e6 or s.kind == b.SPHERE and abs(abs(v)-pi/2*s.scale[1]) < 1e-9*s.scale[1]
                or s.kind == b.CONE and abs(s.radius+v*cos(s.angle)) < 1e-9*(1+s.radius))
    return tuple(0. if bare(v) else v for v in ends)


# Records that need others ---------------------------------------------------------------------

class Widen:
    def __init__(self, book):
        self.book, self.kept = book, {}

    def limits(self, tag, depth=0):
        """Both ends of a curve in its own parameter."""
        if tag not in self.kept:
            need(depth < 16, 'chain of curves')
            r = self.book.get(tag)
            if r.kind not in b.WRAPPER:
                self.kept[tag] = tuple(b.pcurve(self.book, tag).span)
            else:
                names, i = b.refs(r)
                d = r.data[i:]
                if d[:1] == b'\x0f' and len(names) == 1 and len(d) > 1 and d[1] & 0xfc == 0x84:
                    v = doubles(d[2:])
                    low, high = self.limits(names[0], depth+1)
                    low = low if d[1] & 1 else v.pop(0)
                    high = high if d[1] & 2 else v.pop(0)
                    need(not v, 'short curve')
                else:
                    d = self.wrapper(names, d) or d
                    need(len(names) == 2 and d[:1] in (b'\x0a', b'\x0b') and d[2:3] == b'\0', 'limits of a curve in space')
                    low, high = unpack_from('<2d', d, len(d)-16-8*(d[0] == 10))
                self.kept[tag] = low, high
        return self.kept[tag]

    def wrapper(self, names, d):
        """Relation of two curves. Its own two limits are left out where they are those of its first curve.

        The two numbers at the start are no such limits. They say how far the relation would hold."""
        if len(names) != 2 or len(d) < 3 or d[0] not in (10, 11) or d[1] & 0xfc != 0x84 or d[2] & 3 != 1:
            return None
        form, end = d[2] >> 2, len(d)-8*(d[0] == 10)
        given = 2-(d[1] & 1)-(d[1] >> 1 & 1)
        own = doubles(d[end-8*given:end])
        low, high = self.limits(names[0]) if given < 2 else (0., 0.)
        low = low if d[1] & 1 else own.pop(0)
        high = high if d[1] & 2 else own.pop(0)
        return bytes([d[0], form, 0])+d[3:end-8*given]+pack('<2d', low, high)+d[end:]

    def station(self, names, d):
        """Two bits for each curve, the last one lowest: 1 its end, 2 its start, 0 a value. Bit 7: the first is as the second."""
        n, code = len(names), d[0]
        if n > 3:
            # A chain of ties: the first byte is that of its first three, and one more stands for each further curve, 1 its start and 2 its
            # end. Seen only without a value, in R30.
            need(len(d) == n-2 and code in (0x85, 0x8a) and all(x in (1, 2) for x in d[1:]), 'short station')
            return self.station(names[:3], d[:1])+b''.join(pack('<dB', self.limits(name)[x-1], 5) for name, x in zip(names[3:], d[1:]))
        need(n in (2, 3), 'short station')
        ways = [code >> 2*(2-k) & 3 for k in range(n)]
        need(3 not in ways and not (n == 2 and code & 3) and not code & 0x40, 'short station')
        same = code >> 7
        need(not same or not ways[0], 'short station')
        told = [k for k in range(same, n) if not ways[k]]
        rest = len(d)-1-8*len(told)
        need(0 <= rest <= len(told), 'short station')
        at, values = 1, {}
        for m, k in enumerate(told):
            value, = unpack_from('<d', d, at)
            at, arc = at+8, 1
            if m < rest:                                      # the arc number stands where the curve has arcs
                need(d[at] & 3 == 1, 'short station')
                arc, at = d[at] >> 2, at+1
            values[k] = value, arc
        for k, way in enumerate(ways):
            if way:
                values[k] = self.limits(names[k])[2-way], 1
        if same:
            values[0] = values[1]
        return b''.join(pack('<dB', value, 4*(arc & 63)+1) for value, arc in (values[k] for k in range(n)))

    def record(self, r):
        """The long payload, or None where the record is long already."""
        d = r.data
        if r.kind == b.PLANE:
            if self.long_plane(d) or not (d[:1] == b'\x08' or d and d[0] & 0x8f == 0x84):
                return None
            return plane(d)
        if r.kind == b.LINE:
            (support,), i = b.refs(r, 1)
            rest = d[i:]
            if len(rest) in (26, 50) or len(rest) == 49 and rest[0] == 1 or len(rest) == 25 and rest[0] in (5, 9):
                return None
            need(rest, 'short line')
            if self.book.get(support).kind == 0x38:           # seen twice, in one part: the fixed number is 0, not the domain's
                need(rest[0] & 12 == (0 if rest[0] & 3 else rest[0] & 8), 'short line')
                return d[:i]+line(rest, (0.,)*4)
            own = b.surface(self.book, support)
            domain = own.domain or REACH
            if rest[0] & 3:
                domain = *domain[:2], *carried(own, domain[2:])
            return d[:i]+line(rest, domain)
        if r.kind == b.CIRCLE:
            _, i = b.refs(r, 1)
            rest = d[i:]
            return d[:i]+rest[:16]+pack('<2I', 1, 1)+rest[18:] if len(rest) == 51 and rest[16:18] == b'\5\5' else None
        names, i = b.refs(r)
        rest = d[i:]
        if r.kind in b.WRAPPER:
            made = self.wrapper(names, rest)
            return made and d[:i]+made
        # A short one of two curves can be as long as the long one. Its arc numbers stand elsewhere.
        if not rest or len(rest) == 12*len(names) or len(rest) == 9*len(names) and all(x & 3 == 1 for x in rest[8::9]):
            return None
        return d[:i]+self.station(names, rest)

    @staticmethod
    def long_plane(d):
        try:
            _, mask, _, _, at = b.masked(d)
        except b.Open:
            return False
        return mask >> 6 in (1, 3) and len(d) == at+32*(mask >> 6 == 1)


def widen(book):
    """Write the short records of a Book out. The bytes they were read from stay named by `start` and `end`."""
    work = Widen(book)
    for kinds in ((b.PLANE,), (b.LINE, b.CIRCLE), b.WRAPPER, (b.STATION,)):
        for tag, r in book.records.items():
            if r.kind in kinds:
                try:
                    data = work.record(r)
                except (b.Open, StructError, IndexError, OverflowError):
                    continue
                if data:
                    book.records[tag] = replace(r, data=data)
    return book
