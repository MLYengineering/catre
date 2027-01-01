"""Analytic controls for geometry-only spline bounds and trial pole moves."""
from dataclasses import dataclass, replace
from fractions import Fraction as F
import math
import struct
from types import SimpleNamespace as NS
import unittest

from tools import limits243 as l, rebound243 as r


@dataclass(frozen=True)
class Surface:
    poles: tuple
    degree: tuple = (2, 2)
    flat: tuple = ((0, 0, 0, 1, 1, 1),)*2
    domain: tuple = (0, 1, 0, 1)


def dome(weight=1):
    return Surface(tuple(tuple((weight, weight, weight, weight) if (i, j) == (1, 1)
                               else (i, j, 0, 1) for j in range(3)) for i in range(3)))


class Geometry(unittest.TestCase):
    def test_interior_rational_maximum(self):
        s = dome(2)
        extent = l.measure(s, s.domain)
        # 2*f/(1+f), where f=4*u*(1-u)*v*(1-v) reaches 1/4 at the center.
        self.assertEqual(extent.outer, (0, 2, 0, 2, 0, F(2, 5)))
        self.assertEqual(extent.outer, extent.inner)
        self.assertGreater(l.estimate(s, s.domain)[5], 1)
        self.assertGreaterEqual(F(struct.unpack('<6f', extent.packed())[5]), F(2, 5))

    def test_changed_interior_keeps_boundary(self):
        s = dome(2)
        moved = r.move(s, 1, 1, (0, 0, 2))
        old, fresh = (l.measure(p, p.domain) for p in (s, moved))
        self.assertEqual(old.outer[5], F(2, 5))
        self.assertEqual(fresh.outer[5], F(6, 5))
        self.assertNotEqual(old.packed(.1), fresh.packed(.1))
        self.assertEqual(s.poles[1][1], (2, 2, 2, 2))
        self.assertEqual(s.poles[0], moved.poles[0])

    def test_cut_in_both_directions(self):
        s = dome()
        d = (0, F(1, 4), F(2, 3), 1)
        self.assertEqual(l.measure(s, d).outer, (0, F(1, 2), F(4, 3), 2, 0, F(1, 6)))

    def test_unused_support_and_nonuniform_knots(self):
        s = Surface(tuple(((i, 0, 0, 1), (i, 1, 0, 1)) for i in range(4)),
                    (2, 1), ((0, 0, 0, F(1, 3), 1, 1, 1), (0, 0, 1, 1)))
        moved = r.move(s, 3, 0, (0, 0, 300))
        d = (0, F(1, 3), 0, 1)
        for fn in (l.estimate, l.measure):
            self.assertEqual(fn(s, d), fn(moved, d))
        self.assertEqual(l.measure(s, d).outer[1], F(4, 3))
        self.assertEqual(l.measure(moved, moved.domain).outer[5], 300)

    def test_nondyadic_stationary_point(self):
        # z=2u-3u². No dyadic midpoint evaluates the true maximum.
        s = Surface(tuple(tuple((i, j, z, 1) for j in range(2))
                          for i, z in enumerate((0, 1, -1))),
                    (2, 1), ((0, 0, 0, 1, 1, 1), (0, 0, 1, 1)))
        e = l.measure(s, s.domain, 1e-10)
        self.assertLess(e.inner[5], F(1, 3))
        self.assertGreaterEqual(e.outer[5], F(1, 3))
        self.assertLessEqual(e.outer[5]-e.inner[5], 1e-10)

    def test_outward_binary32(self):
        for v in [F(1, 3), F(-1, 3), F(1, 2**160), F(-1, 2**160), F(0), F(1)]:
            self.assertLessEqual(l.outward(v, False, True), v)
            self.assertGreaterEqual(l.outward(v, True, True), v)

    def test_reject_bad_domains_weights_and_budget(self):
        s = dome()
        for d in [(1, 0, 0, 1), (0, 1, -1, 1), (0, 1, .2, .2)]:
            with self.assertRaises(ValueError):
                l.measure(s, d)
        for w in [0, -1, math.nan]:
            with self.assertRaises(ValueError):
                l.measure(dome(w), s.domain)
        with self.assertRaisesRegex(ValueError, 'budget'):
            l.measure(s, s.domain, budget=1)
        with self.assertRaisesRegex(ValueError, 'multiplicity'):
            l.measure(replace(s, flat=((0, 0, 0, 0, 1, 1),)*2), s.domain)
        with self.assertRaisesRegex(ValueError, 'move'):
            r.move(s, -1, 0, (0, 1, 2))

    def test_jet_trim(self):
        # u=t, v=t² in a translated plane. z is u-v.
        plane = NS(origin=(1, 0, 0), x=(1, 0, 1), y=(0, 1, -1))
        c = NS(knots=(0, 1), a=((0, 0, 1, 0, 0, 2), (1, 1, 1, 2, 0, 2)))
        blocks = list(r.jet_segments(plane, c, .75, .25))
        extent = l.enclose(blocks, F(1, 10**8), 500)
        self.assertEqual(extent.outer, (F(5, 4), F(7, 4), F(1, 16), F(9, 16), F(3, 16), F(1, 4)))

    def test_projected_arc(self):
        c = NS(radius=1, turn=-1, at=lambda t: (math.cos(t), -math.sin(t)))
        s = NS(x=(1, 1, 0), y=(1, -1, 0), at=lambda u, v: (u+v, u-v, 0))
        points = list(r.arc_points(s, c, 0, -math.pi/2))
        self.assertAlmostEqual(max(p[0] for p in points), math.sqrt(2))


if __name__ == '__main__':
    unittest.main()
