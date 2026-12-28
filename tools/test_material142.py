"""H-142. Equal final volumes and even equal transfer sizes can hide a wrong move."""
from importlib.util import find_spec
from math import pi, sqrt
from unittest import TestCase, skipUnless

from tools.audit141 import build, CASES
from tools.material142 import _crescent, compare


@skipUnless(find_spec('cadquery'), 'optional CadQuery')
class Material(TestCase):
    def test_signed_transfer(self):
        for src, dst, h, axis in (('base', 'move', 27, 0), ('move_y', 'base', 25, 1)):
            start, end = CASES[src], CASES[dst]
            row = compare(build(src, h), build(dst, h), start, end, h)
            self.assertEqual(row['inferred_xy_mm'], list(end))
            self.assertAlmostEqual(row['volume_mm3'], 18000*h - 25*pi*(h+90), places=5)
            self.assertLess(row['max_stage_error_mm3'], 1e-6)
            added, removed = row['added'], row['removed']
            volume = added['volume_mm3']
            self.assertAlmostEqual(volume, 25*h*(pi/3 + sqrt(3)/2))
            self.assertAlmostEqual(removed['volume_mm3'], volume)
            # Signed first moment of the complete transfer equals the difference
            # of the untrimmed cylinders because the shared lens cancels.
            shift = added['centroid_mm'][axis] - removed['centroid_mm'][axis]
            expected = 25*pi*h*(start[axis]-end[axis])
            self.assertAlmostEqual(shift*volume, expected, delta=.00002)

    def test_stale_and_wrong_axis(self):
        raw = build('base', 27)
        for bad in (raw, build('move_y', 27)):
            with self.assertRaisesRegex(ValueError, 'signed Hole center'):
                compare(raw, bad, CASES['base'], CASES['move'], 27)

    def test_swapped_crescents_have_equal_volume(self):
        import cadquery as cq

        old = cq.Solid.makeCylinder(5, 25, (-55, -25, 0))
        new = cq.Solid.makeCylinder(5, 25, (-50, -25, 0))
        with self.assertRaisesRegex(ValueError, 'crescent first moment'):
            _crescent(new.cut(old), (-55, -25), (-52.5, -25), 25)

    def test_diagonal_rejected_even_at_five_mm(self):
        with self.assertRaisesRegex(ValueError, '5 mm axis move'):
            compare(b'', b'', (-55, -25), (-52, -21), 27)
