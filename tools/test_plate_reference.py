"""Optional Open CASCADE comparison against closed forms, including a mirror control."""
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from tools.plate_reference import check


@skipUnless(find_spec('OCP'), 'optional Open CASCADE bindings')
class Reference(TestCase):
    @skipUnless(find_spec('scipy'), 'optional triangulator')
    def test_asymmetric_bores_on_thicker_plate(self):
        from catre.plate_measure import check as measure
        from tools.test_plate_measure import TWO, paired
        params = dict(TWO, height=19, second=(34, -16, 14))
        observed = measure(paired(params), **params)
        reference = check(observed, **params)
        self.assertAlmostEqual(reference['volume_mm3'], 140*80*19-pi*(2250+74*19))
        self.assertEqual(reference['rims'], observed['solid']['rims'])
        self.assertEqual(len(reference['rims']), 6)
        wrong = dict(params, hole=(-44, 21, 14), second=(34, -16, 10))
        with self.assertRaisesRegex(ValueError, 'centroid'):
            check(observed, **wrong)
        # A stale exit radius still fails even if the global moments were right.
        observed['solid']['rims'][-1][2] = 5
        with self.assertRaisesRegex(ValueError, 'rim mismatch'):
            check(observed, **params)

    def test_second_cut_requires_clearance(self):
        options = dict(width=140, length=80, height=16, pocket=(15, 10), hole=(-44, 21, 10))
        for bad in ((-34, 21, 10), (15, 0, 10)):
            with self.assertRaisesRegex(ValueError, 'overlapping'):
                check({}, **options, second=bad)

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
