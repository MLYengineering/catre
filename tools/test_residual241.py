"""Small non-corpus controls for H-241."""
from math import cos, pi, sin
from types import SimpleNamespace as NS
import struct
import unittest

from tools import boxes241 as b, residual241 as r
from tools.test_owners239 import PLATE


class References(unittest.TestCase):
    def example(self, data=b'\x81\x85\x89'):
        return NS(records={5: NS(end=1, kind=0x5b)}, listed=[5, 9], family='AB',
                  cgm=b'!'+data, past={'results': {1: {}}}, tags={1: [(0, 5)]})

    def test_count_precedes_upper_bound(self):
        x = self.example()
        self.assertEqual(r.trailer(x), ([5], 9))
        stats, missing, upper = r.identifiers(x, [b'\x89'])
        self.assertEqual((stats['resolved'], missing, upper), (1, {9}, 9))
        x.tags[1].append((0, 9))
        with self.assertRaisesRegex(ValueError, 'listing'):
            r.identifiers(x, [])

    def test_broken_bound_and_reference(self):
        for data in (b'\x80\x88', b'\x81\x86\x89', b'\x82\x85', b'\x80'):
            with self.assertRaises(ValueError):
                r.trailer(self.example(data))

    def test_unchanged_example(self):
        x = r.o.Document(PLATE)
        self.assertEqual(r.identifiers(x, [x.cgm])[1], set())
        for stage in r.o.inspect(x)['shown']:
            for v in stage['volumes']:
                self.assertEqual(r.trace(x, stage, v), [])

    def test_same_size_wrong_wall_split(self):
        holes = [{1, 2}, {3, 4}]
        r.check_edges(holes, [{1, 3, 5, 6}, {2, 4, 5, 6}])
        with self.assertRaisesRegex(ValueError, 'incidence'):
            r.check_edges(holes, [{1, 2, 5, 6}, {3, 4, 5, 6}])

    def test_shared_id_alone(self):
        first = ({2, 3}, {3}, {7: [(1, 3)]}, {(7, 'Solid')})
        unrelated = ({2}, {2}, {7: [(2, 2)]}, {(7, 'Plane')})
        self.assertEqual(r.parallels([first, unrelated]), {'overlap_pairs': 1})


class Bounds(unittest.TestCase):
    def test_polynomial_range_and_monotonicity(self):
        c = NS(at=lambda t: (t-t**3/4, t*t), slope=lambda t: (1-3*t*t/4, 2*t))
        # The monotone cubic has a negative T3 coefficient. Summing absolute
        # coefficients alone overstates both extrema.
        raw = list(b.jet(c, -1, 1, False))
        self.assertAlmostEqual(raw[0][1], .875)
        u, v = b.jet(c, -1, 1)
        self.assertEqual(u, [-.75, .75])
        self.assertAlmostEqual(v[0], 0)
        self.assertAlmostEqual(v[1], 1)

    def test_quintic_interior(self):
        c = NS(at=lambda t: (16*t**5-20*t**3+5*t, 1.))
        u, v = b.chebyshev(c.at, 1, -1, 6)
        self.assertAlmostEqual(u[0], -1)
        self.assertAlmostEqual(u[1], 1)
        self.assertAlmostEqual(v[0], 1)

    def test_trimmed_circle(self):
        c = NS(radius=1, at=lambda t: (cos(t), -sin(t)))
        u, v = b.circle(c, 3*pi/4, pi/4)
        self.assertAlmostEqual(u[1], 2**-.5)
        self.assertAlmostEqual(v[0], -1)
        self.assertAlmostEqual(v[1], -2**-.5)
        self.assertAlmostEqual(next(b.circle(c, -.06, .06))[1], 1.05)
        self.assertAlmostEqual(next(b.circle(c, -.06, .06, False))[1], 1.)

    def test_ab_loop_trailer(self):
        values = (0, 3, -1, 1, 2, 4)
        head = b'\x89'+bytes(range(129, 138))
        data = head+b'\x84\x03\x05\x03'+bytes(62)+struct.pack('<6f', *values)
        x = NS(family='AB', cgm=data, records={3: NS(kind=0x62, payload=0, end=len(data))})
        self.assertEqual(b.patch_box(x, 3), values)
        x.cgm = data[:-1]
        with self.assertRaisesRegex(ValueError, 'ab_box'):
            b.patch_box(x, 3)

    def test_box_shape(self):
        a = (0, 5, 1, 2, -4, 0)
        self.assertEqual(b.union([a, (1, 6, 0, 1, -5, -1)]), (0, 6, 0, 2, -5, 0))
        for bad in ((), (3, 2, *a[2:]), (float('nan'), *a[1:])):
            with self.assertRaises(ValueError):
                b.union([bad])


if __name__ == '__main__':
    unittest.main()
