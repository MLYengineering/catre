"""Synthetic controls for propagation and swapped Hole picks."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from tools import gantry252
from tools.test_long_spec228 import _plan


class GantryMeasurement(TestCase):
    def test_correct_end_volume_cannot_hide_a_stale_stage(self):
        before = [148., 133., 118., 103.]
        after = [148., 133., 120., 105.]
        self.assertEqual(gantry252._propagation(before, after, {2: 2.}), 2.)
        with self.assertRaisesRegex(ValueError, 'misdirected'):
            gantry252._propagation(before, after, {1: 2.})
        after[2] = before[2]
        with self.assertRaisesRegex(ValueError, 'stale'):
            gantry252._propagation(before, after, {2: 2.})

    @skipUnless(find_spec('OCP'), 'requires cadquery-ocp')
    def test_swapping_diameters_moves_one_annulus_each_way(self):
        plan = _plan(2, False)
        a = plan.local()
        b = replace(plan, bores=tuple(replace(p, diameter=q.diameter)
                                      for p, q in zip(plan.bores, reversed(plan.bores)))).local()
        check = gantry252._swapped(a, b, plan.length, 3., 3.1)
        for value in check['one_way_mm3']:
            self.assertAlmostEqual(value, pi*plan.length*(3.1**2-3**2)/4)
        with self.assertRaisesRegex(ValueError, 'wrong annulus'):
            gantry252._swapped(a, a, plan.length, 3., 3.1)
