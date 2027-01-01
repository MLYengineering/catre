"""H-218. A synthetic U-shaped plate with two inward bends."""
from importlib.util import find_spec
from math import pi, sin
from struct import pack
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display
from catre.check_document import read_regions
from catre.machining import Bore, Plan
from catre.scope import count
from catre.section_profile import Corner


def _plate(n=4, radius=5., diameter=5.):
    outline = ((-70, -80, radius), (70, -80, 5), (70, 80, 5), (40, 80, 5),
               (40, -25, 20), (-40, -25, 20), (-40, 80, 5), (-70, 80, 5))
    section = tuple(Corner((x, y), r) for x, y, r in outline)
    centers = ((-55, -50), (55, -50), (-55, 45), (55, 45))
    holes = tuple(Bore(2, p, diameter) for p in centers[:n])
    return Plan(6., section, (), holes, (), ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


@skipUnless(find_spec('scipy'), 'requires SciPy')
class Display(TestCase):
    def render(self, n=4, radius=5., diameter=5.):
        plan = _plate(n, radius, diameter)
        cgm, solid, _ = section_cgm.build(plan)
        data, stats = section_display.build(cgm, solid)
        self.assertEqual(section_display.verify(cgm, solid, data), stats)
        # A quarter approximated by k chords sweeps k equal triangles.
        # Inward turns add material at the base of the 80 x 105 notch.
        area = 140*160 - 80*105 + 2*20**2*(1-5*sin(pi/20))
        area -= (5*5**2+radius**2)*(1-2.5*sin(pi/10))
        area -= n*8*sin(pi/8)*(diameter/2)**2
        self.assertAlmostEqual(stats['volume_mm3'], 6*area, delta=.01)
        self.assertEqual(stats['bores'], sorted([*h.center, diameter] for h in plan.bores))
        self.assertEqual([q for q in stats['signed_quarters'] if q[-1] < 0],
                         [[-20, -5, -20], [20, -5, -20]])
        self.assertEqual(stats['euler_characteristic'], 2-2*n)
        self.assertEqual(stats['samples'], 116+32*n)
        self.assertEqual(stats['normals'], stats['samples'])
        self.assertEqual(stats['triangles'], 228+68*n)
        self.assertEqual(stats['faces'], 18+2*n)
        self.assertLess(stats['max_sag_mm'], 1/16)
        return cgm, solid, data

    def test_signed_material_and_edits(self):
        for n in range(4):
            with self.subTest(holes=n):
                self.render(n)
        _, _, original = self.render()
        for edit in ({'radius': 4.}, {'diameter': 6.}):
            cgm, solid, _ = self.render(**edit)
            with self.assertRaisesRegex(ValueError, 'stale section display'):
                section_display.verify(cgm, solid, original)

    def test_reversed_inside_chart_and_direction(self):
        cgm, solid, data = self.render()
        reps = read_regions(data)[13]
        start = reps.offset+reps.payload.index(pack('>6f', -20, -5, 3, 0, 0, -20))
        bad = bytearray(data)
        bad[start+24+40] = 1  # Direction byte after chart and bounds.
        with self.assertRaisesRegex(ValueError, 'face direction'):
            section_display.verify(cgm, solid, bytes(bad))
        bad[start+20] ^= 128  # Make the radius agree with the bad direction.
        with self.assertRaisesRegex(ValueError, 'inverted wall'):
            section_display.verify(cgm, solid, bytes(bad))

    def test_bad_normals_at_inside_bend_and_straight_wall(self):
        cgm, solid, data = self.render()
        region = read_regions(data)[12]
        scene = region.payload
        points, _, end = section_display._samples(scene)
        i = points.index((-40, -5, 0))
        bad = bytearray(data)
        bad[region.offset+end-(len(points)+1)//2+i//2] ^= 1 << (4*(i%2))
        with self.assertRaisesRegex(ValueError, 'radial normal'):
            section_display.verify(cgm, solid, bytes(bad))
        p = end+9
        for _ in range(scene[end+8]):
            kind, runs = scene[p+1:p+3]
            if kind == 74:
                bad = bytearray(data)
                bad[region.offset+p+8:region.offset+p+20] = bytes(12)
                with self.assertRaisesRegex(ValueError, 'plane normal'):
                    section_display.verify(cgm, solid, bytes(bad))
                return
            p += (8 if kind == 66 else 20)+runs+count(scene, p+4)
        self.fail('expected a straight wall')

    def test_no_coarsening_to_fit_byte_ranks(self):
        cgm, solid, _ = section_cgm.build(_plate(diameter=15.))
        with self.assertRaisesRegex(ValueError, 'display rank limit'):
            section_display.build(cgm, solid)
