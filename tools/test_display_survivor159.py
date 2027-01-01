"""H-159 companion · Equal volume, wrong opening and identical geometry, wrong Hole owner."""
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from catre import generator, plate_measure
from catre.check_document import read_regions
from tools import k24, repeat158


@skipUnless(find_spec('scipy'), 'optional triangulator')
class SurvivorDisplay(TestCase):
    def cases(self):
        for i, case in enumerate(repeat158.CASES, 1):
            size, pocket, first, second, diameter, _ = case
            for cut in (None, pocket):
                stock = generator.pad(*size)
                if cut:
                    stock = stock.pocket(*cut)
                a, b = (*first, diameter), (*second, diameter)
                yield i, stock, a, b, stock.hole_pair(a, b)

    def test_equal_volume_survivors_expose_a_swapped_solid_or_display(self):
        for i, stock, a, b, pair in self.cases():
            with self.subTest(case=i, pocket=bool(stock.recess)):
                first, second = [pair.without_hole(n)._render(repeat158.UID) for n in (2, 1)]
                dims = stock.geometry()
                left = plate_measure.check(first, **dict(dims, hole=a))
                expected = dict(dims, hole=b)
                right = plate_measure.check(second, **expected)
                self.assertEqual(left['solid']['volume_mm3'], right['solid']['volume_mm3'])
                for layer in ('solid', 'display'):
                    self.assertNotEqual(left[layer]['centroid_mm'][:2], right[layer]['centroid_mm'][:2])
                self.assertEqual(right['display']['triangles'], 400 if stock.recess else 208)
                old, current = read_regions(first), read_regions(second)
                self.assertEqual(old[23].payload, current[23].payload)
                for region, reason in ((20, 'CGM cut center'), (36, 'display wall chart')):
                    stale = k24.assemble(current, {region: old[region].payload})
                    with self.assertRaisesRegex(ValueError, reason):
                        plate_measure.check(stale, **expected)

    def test_same_position_and_display_do_not_identify_a_survivor(self):
        for i, stock, _, second, pair in self.cases():
            with self.subTest(case=i, pocket=bool(stock.recess)):
                survivor = pair.without_hole(1)
                fresh = stock.hole(*second, positioned=True)
                a, b = [read_regions(p._render(repeat158.UID)) for p in (survivor, fresh)]
                for region in (20, 23, 36):  # CGM, history and display
                    self.assertEqual(a[region].payload, b[region].payload)
                for region in (16, 30):  # Specification and body modes
                    self.assertNotEqual(a[region].payload, b[region].payload)
