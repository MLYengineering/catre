"""H-222. Exercise sharp corners and smooth bore rims in the same display."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi, sin
from struct import unpack_from
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display
from catre.check_document import read_regions
from catre.machining import Bore, Plan
from catre.scope import count
from catre.section_profile import Corner


def _plate(n=4, *, mirror=False, pointed=False):
    points = ((-30, -20), (24, -20), (30, -12), (30, 12), (24, 20), (-30, 20))
    if mirror:
        points = tuple((-x, y) for x, y in reversed(points))
    if pointed:
        # The incoming line of length sqrt(6²+16²) evaluates to y≈-1.8e-15
        # at the right tip. Its outgoing neighbor starts at exactly y=0.
        points = ((-24, -16), (24, -16), (30, 0), (24, 16), (-24, 16), (-30, 0))
    section = tuple(Corner(p) for p in points)
    holes = tuple(Bore(2, p, 4.) for p in ((10, 8), (-10, 8), (-10, -8), (10, -8))[:n])
    return Plan(5., section, (), holes, (), ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


@skipUnless(find_spec('scipy'), 'requires SciPy')
class PolygonDisplay(TestCase):
    def render(self, n=4, *, mirror=False, pointed=False):
        plan = _plate(n, mirror=mirror, pointed=pointed)
        cgm, solid, _ = section_cgm.build(plan)
        data, stats = section_display.build(cgm, solid)
        self.assertEqual(section_display.verify(cgm, solid, data), stats)
        self.assertEqual(stats['sharp_corners'], sorted(list(c.xy) for c in plan.section))
        self.assertEqual(stats['bores'], sorted([*h.center, h.diameter] for h in plan.bores))
        self.assertEqual(stats['signed_quarters'], [])
        self.assertEqual(stats['normals'], 48*n)
        self.assertEqual(stats['samples'], 12+48*n)
        self.assertEqual(stats['faces'], 8+2*n)
        self.assertEqual(stats['triangles'], 20+100*n)
        self.assertEqual(stats['euler_characteristic'], 2-2*n)
        # Each round rim has 24 chords. Each bevel removes a right triangle.
        area = 60*32-4*6*16/2 if pointed else 60*40-2*6*8/2
        self.assertAlmostEqual(stats['volume_mm3'], 5*(area-n*48*sin(pi/12)), delta=.001)
        return cgm, solid, data, stats

    def test_corner_and_radial_ranks(self):
        for n in range(1, 5):
            with self.subTest(holes=n):
                self.render(n)
        self.render(2, pointed=True)

    def test_first_bore_sample_on_x_zero(self):
        plan = replace(_plate(), bores=(Bore(2, (2., 1.), 4.),))
        cgm, solid, _ = section_cgm.build(plan)
        data, stats = section_display.build(cgm, solid)
        scene = read_regions(data)[12].payload
        self.assertEqual(scene[198] & 3, 3)  # Only Y and Z stored.
        self.assertEqual(section_display._samples(scene)[0][0], (0., 1., 0.))
        self.assertEqual(stats['bores'], [[2., 1., 4.]])

    def test_mirrored_bevel_with_same_mass_is_stale(self):
        cgm, solid, _, a = self.render()
        _, _, data, b = self.render(mirror=True)
        self.assertAlmostEqual(a['volume_mm3'], b['volume_mm3'])
        self.assertLess(a['centroid_mm'][0], 0)
        self.assertGreater(b['centroid_mm'][0], 0)
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            section_display.verify(cgm, solid, data)

    def test_plane_normal_and_radial_prefix_are_checked(self):
        cgm, solid, data, _ = self.render(1)
        region = read_regions(data)[12]
        scene = region.payload
        _, normals, end = section_display._samples(scene)
        changed = bytearray(data)
        changed[region.offset+end-(len(normals)+1)//2] ^= 1
        with self.assertRaisesRegex(ValueError, 'radial normal'):
            section_display.verify(cgm, solid, bytes(changed))
        p = end+9
        for _ in range(scene[end+8]):
            kind, runs = scene[p+1:p+3]
            if kind == 74:
                x, y, z = unpack_from('<3f', scene, p+8)
                if x and y:
                    self.assertEqual(z, 0.)
                    changed = bytearray(data)
                    changed[region.offset+p+11] ^= 128
                    with self.assertRaisesRegex(ValueError, 'plane normal'):
                        section_display.verify(cgm, solid, bytes(changed))
                    return
            p += (8 if kind == 66 else 20)+runs+count(scene, p+4)
        self.fail('expected a wall with an oblique normal')
