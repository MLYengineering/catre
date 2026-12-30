"""Optional Open CASCADE comparison against closed forms, including a mirror control."""
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from tools.plate_reference import check


@skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
class Reference(TestCase):
    def test_box_and_both_cuts(self):
        for pocket in (None, (15, 10)):
            for hole in (None, (-55, -25, 10)):
                with self.subTest(pocket=pocket, hole=hole):
                    removed = pi*15**2*10 if pocket else 0
                    bore = pi*5**2*25 if hole else 0
                    volume = 450000-removed-bore
                    center = [55*bore/volume, 25*bore/volume, 12.5+7.5*removed/volume]
                    solid = dict(volume_mm3=volume, centroid_mm=center,
                                 bounds_mm=[-90, -50, 0, 90, 50, 25])
                    result = check(dict(solid=solid), width=180, length=100, height=25,
                                   pocket=pocket, hole=hole)
                    self.assertAlmostEqual(result['volume_mm3'], volume)

    def test_mirror_keeps_volume_and_bounds(self):
        bore = pi*5**2*25
        volume = 450000-bore
        solid = dict(volume_mm3=volume, centroid_mm=[55*bore/volume, 25*bore/volume, 12.5],
                     bounds_mm=[-90, -50, 0, 90, 50, 25])
        with self.assertRaisesRegex(ValueError, 'centroid'):
            check(dict(solid=solid), width=180, length=100, height=25, hole=(55, -25, 10))
        solid['bounds_mm'][0] += 1
        with self.assertRaisesRegex(ValueError, 'bounds'):
            check(dict(solid=solid), width=180, length=100, height=25, hole=(-55, -25, 10))
