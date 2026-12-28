"""H-141. Synthetic solids with equal, mirrored and exchanged offsets."""
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from catre.construct import Block
from catre.k19 import create
from catre.pocket import Plate
from catre.product import Identity
from catre.through63 import Through
from tools.solid141 import compare


def _build(height, xy, depth=10):
    stock = Plate(Block(180, 100, height), 15, depth)
    return create(stock, Through(*xy, 10), Identity(1797811200, 19001), positioned=True)


@skipUnless(find_spec('cadquery'), 'optional CadQuery')
class StoredSolids(TestCase):
    def test_equal_and_mirrored(self):
        for xy in ((-35, -35), (55, -25)):
            with self.subTest(xy=xy):
                report = compare(_build(25, xy), _build(27, xy), xy)
                self.assertEqual(report['inferred_xy_mm'], list(xy))
                rows = report['stages']
                self.assertEqual([r['faces'] for r in rows], [6, 9, 11])
                expected = (36000, 36000, 36000-50*pi)
                for row, gain in zip(rows, expected, strict=True):
                    self.assertAlmostEqual(row['gain_mm3'], gain)
                    self.assertAlmostEqual(row['symmetric_difference_mm3'], gain)
                    self.assertLess(row['reference_error_mm3'], 1e-6)
                    self.assertLess(row['layer_error_mm3'], 1e-6)

    def test_same_volume_wrong_sign_or_axis(self):
        xy = (-35, -25)
        before, after = _build(25, xy), _build(27, xy)
        for a, b in ((_build(25, (35, -25)), after), (before, _build(27, (-25, -35)))):
            with self.subTest(), self.assertRaisesRegex(ValueError, 'signed Hole center'):
                compare(a, b, xy)

    def test_right_gain_wrong_pocket_depth(self):
        # The same wrong floor in both saves cancels in the layer comparison.
        xy = (-55, -25)
        with self.assertRaisesRegex(ValueError, 'stored stage difference'):
            compare(_build(25, xy, 11), _build(27, xy, 11), xy)
