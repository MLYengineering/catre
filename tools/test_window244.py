"""Public analytic and byte-level controls for H-244."""
from dataclasses import replace
from math import comb, nan, sqrt
from types import SimpleNamespace as NS
import unittest

from tools import roots227, survey244, window244 as w, writer244 as writer
from tools.test_limits243 import Surface


class Bezier(Surface):
    def at(self, u, v):
        points = [tuple(x*comb(5, i)*u**i*(1-u)**(5-i)*comb(2, j)*v**j*(1-v)**(2-j)
                        for x in p) for i, row in enumerate(self.poles) for j, p in enumerate(row)]
        return w.z.env.xyz(tuple(map(sum, zip(*points))))


def patch(weight=1.):
    # Linear U and a quadratic rational arch in V.
    return Bezier(tuple(tuple((i*q/5, j*q/2, (j == 1)*q, q)
                               for j, q in enumerate((1., weight, 1.))) for i in range(6)),
                   (5, 2), ((0,)*6+(1,)*6, (0,)*3+(1,)*3))


class Spectral(unittest.TestCase):
    def test_quadratic(self):
        s = patch()
        for v, target in zip(w.estimate(s, s.domain), (0, 1, 0, 1, 0, .5), strict=True):
            self.assertAlmostEqual(v, target, places=12)
        self.assertAlmostEqual(w.lim.estimate(s, s.domain)[5], 1, places=4)

    def test_rational_and_tail(self):
        s = patch(sqrt(.5))
        bounds = w.estimate(s, s.domain)
        writer.checked(bounds, w.lim.measure(s, s.domain).outer)
        self.assertGreater(bounds[5], w.estimate(s, s.domain, double_tail=False)[5])
        self.assertLess(bounds[5], 0.5)

    def test_unequal_u_weights(self):
        s = patch()
        rows = list(s.poles)
        rows[1] = patch(.9).poles[1]
        with self.assertRaisesRegex(ValueError, 'u_weights'):
            w.estimate(replace(s, poles=tuple(rows)), s.domain)

    def test_unsupported_trim_and_degree(self):
        s = patch()
        with self.assertRaisesRegex(ValueError, 'trim_type'):
            w.estimate(s, (.25, .75, 0, 1))
        with self.assertRaisesRegex(ValueError, 'degree'):
            w.estimate(replace(s, degree=(4, 2)), s.domain)

    def test_invert_elevation(self):
        row = [(i, i*i, 1, i+1) for i in range(5)]
        elevated = [row[0]] + [tuple((i*x+(5-i)*y)/5 for x, y in zip(row[i-1], row[i]))
                               for i in range(1, 5)] + [row[-1]]
        for a, b in zip(row, w.reduce_v(elevated), strict=True):
            for x, y in zip(a, b):
                self.assertAlmostEqual(x, y)
        elevated[-1] = row[0]
        with self.assertRaisesRegex(ValueError, 'elevation'):
            w.reduce_v(elevated)

    def test_empty_and_malformed(self):
        with self.assertRaisesRegex(ValueError, 'empty_bound'):
            w.intersect((0, 1), (2, 3))
        for bad in [(0, 1), (1, 0)*3, (0, nan)*3]:
            with self.assertRaisesRegex(ValueError, 'box'):
                w.pack(bad)

    def test_packed_enclosure(self):
        writer.checked((0, 1)*3, (-.09, 1.09)*3)
        with self.assertRaisesRegex(ValueError, 'underbound'):
            writer.checked((0, 1)*3, (0, 1.11)*3)

    def test_missing_side(self):
        lines = [NS(b=(1, 0), span=(0, 1), at=lambda t, y=y: (t, y)) for y in (0, 1)]
        lines += [NS(b=(0, 1), span=(0, 1), at=lambda t, x=x: (x, t)) for x in (0, 1)]
        self.assertTrue(survey244.rectangle(patch(), lines))
        self.assertFalse(survey244.rectangle(patch(), lines[:3]+[lines[0]]))


def fixture(volumes=(1,)):
    x = NS(cgm=b'prefix', family='AB', records={})
    def add(tag, kind, data):
        x.records[tag] = NS(kind=kind, payload=len(x.cgm), end=len(x.cgm)+len(data))
        x.cgm += data
    add(2, 0x62, bytes([137])+bytes(range(129, 138))+b'\x84\x03\x05\x03'+bytes(86))
    for tag, short, box in [(3, True, (0,)*6), (4, False, (0,)*6), (5, False, None)]:
        add(tag, 0x5b, roots227.group_payload('AB', tag, volumes, short, box, b'xy'))
    x.cgm += b'suffix'
    return x


class Writer(unittest.TestCase):
    def test_repeated_and_absent(self):
        x = fixture()
        raw, loop, group = x.cgm, w.pack((0, 1)*3), w.pack((-1, 2)*3)
        out, tags = writer.render(x, 1, {2: loop}, group)
        self.assertEqual(tags, [3, 4])
        expected = bytearray(raw)
        for tag, tail, data in [(2, 0, loop), (3, 2, group), (4, 2, group)]:
            end = x.records[tag].end-tail
            expected[end-24:end] = data
        self.assertEqual(out.cgm, expected)
        self.assertEqual(x.cgm, raw)

    def test_shared_owners(self):
        # The same face may appear in two solids. Two different faces may
        # also reach one carrier, even if only one face belongs to a solid.
        x = NS(cgm=b'', family='AB', records={})
        for tag, kind, child in [(1, 0x65, 2), (2, 0x60, 3), (3, 0x61, 4), (4, 0x5f, 5),
                                 (5, 0x34, 0), (6, 0x65, 2), (7, 0x5f, 5)]:
            x.records[tag] = NS(kind=kind, payload=len(x.cgm), end=len(x.cgm)+2)
            x.cgm += bytes([129, 128+child])
        adapter = NS(book=lambda data: (None,), b=None)
        owners = writer.direct_owners(x, adapter)
        self.assertEqual(writer.sharing(owners, 1, 4, 5), (True, True))
        with self.assertRaisesRegex(ValueError, 'owner'):
            writer.sharing(owners, 1, 7, 5)
        del x.records[7]
        self.assertEqual(writer.sharing(writer.direct_owners(x, adapter), 1, 4, 5), (False, True))
        del x.records[6]
        self.assertEqual(writer.sharing(writer.direct_owners(x, adapter), 1, 4, 5), (False, False))

    def test_refuse_shared_group(self):
        with self.assertRaisesRegex(ValueError, 'shared_group'):
            writer.render(fixture((1, 6)), 1, {2: bytes(24)}, bytes(24))


if __name__ == '__main__':
    unittest.main()
