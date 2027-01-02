"""H-240. The body of K5.13 with every number left out that the short records leave out, and read back."""
from dataclasses import replace
from math import pi
from pathlib import Path
from struct import pack, unpack_from
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import brep206 as b, short240 as s

K5 = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
FAR = (-1e7, 1e7, -1e7, 1e7)


def doubles(*v):
    return pack(f'<{len(v)}d', *v)


def short_plane(p):
    """Written from formats/h240.md, without tools.short240."""
    zero = lambda v: sum(1 << k for k in range(3) if v[k] == 0)
    one = lambda v: sorted(v) == [0, 0, 1]
    out = [x for x in p.origin if x]
    code = zero(p.origin) | zero(p.x) << 4
    for v, bit in ((p.x, 8), (p.y, 128)):
        if one(v):
            code |= bit
        else:
            out += [x for x in v if x]
    if p.domain:
        return bytes([0x84 | zero(p.y) << 4, code])+doubles(*out, *p.domain)
    return bytes([8, code, 0x18 | zero(p.y)])+doubles(*out)


def short_line(c, domain):
    (u, v), (du, dv), (lo, hi) = c.a, c.b, c.span
    u0, u1, v0, v1 = domain
    if (du, dv) == (0, 1) and v == 0 or (du, dv) == (1, 0) and u == 0:
        up = dv == 1
        fixed, (low, high, start) = (u, (v0, v1, u0)) if up else (v, (u0, u1, v0))
        code = (1 if up else 2) | 4*(lo == low) | 8*(hi == high) | 16*(fixed == start)
        return bytes([code])+doubles(*[x for x, gone in ((fixed, code & 16), (lo, code & 4), (hi, code & 8)) if not gone])
    way = {(0, -1): 0x40, (-1, 0): 0x80}.get((du, dv), 0)
    half = lo == -hi
    return bytes([way | 8*half])+doubles(lo, *(() if half else (hi,)), u, v, *(() if way else (du, dv)))


class Lines(unittest.TestCase):
    def both(self, a, d, span, domain=FAR, size=None):
        c = b.Pcurve(0, b.LINE, 0, a, d, span=span)
        made = short_line(c, domain)
        self.assertIn(size, (None, len(made)))
        long = s.line(made, domain)
        v = unpack_from('<6d', long, 1) if long[0] == 1 else None
        if v is None:
            fixed, lo, hi = unpack_from('<3d', long, 1)
            v = (fixed, 0, 0, 1, lo, hi) if long[0] == 5 else (0, fixed, 1, 0, lo, hi)
        self.assertEqual(v, (*a, *d, *span))

    def test_each_direction_and_each_end(self):
        box = (1., 9., -2., 6.)
        for size, a, d, span in (
                (1, (1., 0.), (0., 1.), (-2., 6.)), (1, (0., -2.), (1., 0.), (1., 9.)), (9, (9., 0.), (0., 1.), (-2., 6.)),
                (17, (9., 0.), (0., 1.), (-2., 3.)), (17, (9., 0.), (0., 1.), (3., 6.)), (25, (9., 0.), (0., 1.), (3., 4.)),
                (9, (0., -2.), (1., 0.), (1., 4.)), (17, (0., -2.), (1., 0.), (2., 4.)),
                (25, (3., 4.), (0., -1.), (-5., 5.)), (25, (3., 4.), (-1., 0.), (-5., 5.)), (33, (3., 4.), (-1., 0.), (-5., 7.)),
                (41, (3., 4.), (.6, -.8), (-5., 5.)), (49, (3., 4.), (.6, -.8), (0., 5.))):
            with self.subTest(size=size, a=a, d=d, span=span):
                self.both(a, d, span, box, size)

    def test_the_four_sides_of_a_plane(self):
        """As one part writes them: 1E, 0D with a number, A4, 54. They close and run to the left."""
        box = (-4., 4., -3., 3.)
        ends = []
        for d in (b'\x1e', b'\x0d'+doubles(4.), b'\xa4', b'\x54'):
            long = s.line(d, box)
            if long[0] == 1:
                u, v, du, dv, lo, hi = unpack_from('<6d', long, 1)
            else:
                fixed, lo, hi = unpack_from('<3d', long, 1)
                u, v, du, dv = (fixed, 0, 0, 1) if long[0] == 5 else (0, fixed, 1, 0)
            ends.append(((u+lo*du, v+lo*dv), (u+hi*du, v+hi*dv)))
        self.assertEqual(ends, [((-4, -3), (4, -3)), ((4, -3), (4, 3)), ((4, 3), (-4, 3)), ((-4, 3), (-4, -3))])

    def test_unknown_codes_are_refused(self):
        for d in (b'\x03', b'\x1f', b'\x2d'+doubles(1.), b'\xc4', b'\x34'+doubles(1.), b'\x0c', b'\x1e'+doubles(1.), b'\x0d', b'\x0d'+doubles(1., 2.), b'\x48'+doubles(1., 2.)):
            with self.subTest(d=d.hex()), self.assertRaises(b.Open):
                s.line(d, FAR)


class Planes(unittest.TestCase):
    def test_round_trip(self):
        for x, y in (((1., 0., 0.), (0., 1., 0.)), ((0., -1., 0.), (0., 0., 1.)), ((0., 0., 1.), (-1., 0., 0.)), ((.6, .8, 0.), (-.8, .6, 0.)),
                     ((0., 1., 0.), (.6, 0., -.8)), ((2/3, 2/3, 1/3), (-2/3, 1/3, 2/3))):
            for origin in ((0., 0., 0.), (7., 0., 0.), (1., 2., 3.)):
                for domain in (None, (0., 1., 2., 3.)):
                    p = b.Surface(1, b.PLANE, origin, x, y, b.cross(x, y), domain=domain)
                    d = s.plane(short_plane(p))
                    found, mask, x_, y_, at = b.masked(d)
                    self.assertEqual((found, x_, y_, mask >> 6), (origin, x, y, 1 if domain else 3))
                    self.assertEqual(d[at:], doubles(*(domain or ())))

    def test_others_are_refused(self):
        for d in (b'', b'\x08', b'\x08\xef', b'\x08\xef\x3d', b'\x08\xef\x1d'+doubles(1.), b'\x08\xee\x1d', b'\x08\xff\x1d', b'\x64\xef'+doubles(0., 1., 0., 1.), b'\xd4\xef'):
            with self.subTest(d=d.hex()), self.assertRaises(b.Open):
                s.plane(d)


class Newer(unittest.TestCase):
    """What R30 writes shorter still."""
    def test_the_end_of_an_edge_in_a_chain_of_ties(self):
        work = s.Widen(None)
        work.kept = {1: (0., 5.), 2: (1., 6.), 3: (-2., 2.), 4: (7., 9.), 5: (3., 4.)}
        for code, more, want in ((0x85, (1,), (6., 6., 2., 7.)), (0x8a, (2, 1), (1., 1., -2., 9., 3.))):
            made = work.station([1, 2, 3, 4, 5][:3+len(more)], bytes([code, *more]))
            self.assertEqual([unpack_from('<dB', made, 9*k) for k in range(len(want))], [(x, 5) for x in want])
        for d in (b'\x85', b'\x85\3', b'\x15\1', b'\x85\1\1'):
            with self.assertRaises(b.Open):
                work.station([1, 2, 3, 4], d)

    def test_where_no_line_can_lie_on_the_edge(self):
        """A pole, a tip and the end of an endless wall: what is left out is 0. A plane and a wall with a start keep theirs."""
        record = SimpleNamespace(kind=b.LINE, tag=9, data=b'\5\x12'+doubles(1, 2))
        for kind, domain, want in ((b.SPHERE, (0, 7, -pi/2, pi/2), 0), (b.CYLINDER, FAR, 0), (b.CYLINDER, (0, 7, 3, 4), 3), (b.PLANE, None, -1e7),
                                   (b.CONE, (0, 7, -4, 5e6), 0), (b.CONE, (0, 7, -3, 5e6), -3)):
            own = SimpleNamespace(kind=kind, domain=domain, scale=(1., 1.), radius=2., angle=pi/3)
            with patch.object(s.b, 'surface', lambda *_: own):
                made = s.Widen(SimpleNamespace(get=lambda tag: own)).record(record)
            self.assertEqual(unpack_from('<3d', made, 2), (want, 1, 2))


class Whole(unittest.TestCase):
    def short(self, turn=False):
        """K5.13 with short planes, lines, relations and stations. turn: the two codes of an end exchanged."""
        book, body = b.shown(K5)
        records, count = dict(book.records), {}
        where = lambda value, span: 0x84 if value == span[1] else 0x88 if value == span[0] else 0
        for tag, r in book.records.items():
            made = None
            if r.kind == b.PLANE:
                made = short_plane(b.surface(book, tag))
            elif r.kind == b.LINE:
                i = b.refs(r, 1)[1]
                made = r.data[:i]+short_line(b.pcurve(book, tag), b.surface(book, b.refs(r, 1)[0][0]).domain or FAR)
            elif r.kind in b.WRAPPER:
                names, i = b.refs(r)
                d = r.data[i:]
                if len(names) == 2 and d[1] in (1, 2, 3) and book.get(names[0]).kind in (b.LINE, b.CIRCLE):
                    own = unpack_from('<2d', d, len(d)-16-8*(d[0] == 10))
                    if own == b.pcurve(book, names[0]).span:
                        made = r.data[:i]+bytes([d[0], 0x87, 4*d[1]+1])+d[3:len(d)-16-8*(d[0] == 10)]+d[len(d)-8*(d[0] == 10):]
            elif r.kind == b.STATION:
                names, i = b.refs(r)
                at = b.stations(book, tag)
                if len(names) == 2 and len(at) == 2 and book.get(names[0]).kind in b.WRAPPER and book.get(names[1]).kind in (b.LINE, b.CIRCLE) and at[names[0]] == at[names[1]]:
                    code = where(at[names[1]][0], b.pcurve(book, names[1]).span)
                    value, arc = at[names[1]]
                    made = r.data[:i]+(bytes([code ^ (0x0c*turn)]) if code else b'\x80'+pack('<dB', value, 4*arc+1))
            if made is not None and made != r.data:
                self.assertLess(len(made), len(r.data))
                records[tag] = replace(r, data=made)
                count[r.kind] = count.get(r.kind, 0)+1
        return b.Book(records, book.begin, book.end, book.size, book.listed), count, body

    def test_the_same_body_comes_back(self):
        book, count, body = self.short()
        self.assertTrue({b.PLANE, b.LINE, b.STATION} <= set(count), count)
        with self.assertRaises(b.Open):
            b.shape(book, b.solid(book, body.solid.tag))
        h = b.shape(s.widen(book), b.solid(book, body.solid.tag))
        self.assertEqual(b.check(h, book), [])
        self.assertAlmostEqual(h.integrate()['volume'], body.integrate()['volume'], 7)
        for tag, place in body.places.items():
            self.assertLess(b.dist(place, h.places[tag]), 1e-9)

    def test_start_and_end_exchanged_is_found(self):
        book, _, body = self.short(turn=True)
        self.assertTrue(b.check(b.shape(s.widen(book), b.solid(book, body.solid.tag)), book))

    def test_long_records_stay(self):
        book, _ = b.shown(K5)
        before = {t: r.data for t, r in book.records.items()}
        self.assertEqual({t: r.data for t, r in s.widen(book).records.items()}, before)


if __name__ == '__main__':
    unittest.main()
