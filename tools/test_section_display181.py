"""H-181. Decode the nested display independently of the STEP source."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi, sin
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display, section_reader
from catre.check_document import read_regions
from catre.scope import count
from tools import riser180


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires OCCT and SciPy')
class Display(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan, _ = section_reader.recognize(riser180.control(2.))

    def render(self, plan, radius):
        cgm, solid, _ = section_cgm.build(plan)
        data, metrics = section_display.build(cgm, solid)
        self.assertEqual(section_display.verify(cgm, solid, data), metrics)
        n = len(plan.bores)
        # A quarter spans six chords. Four holes each have 24 segments.
        area = 36.3*29 - (1-3*sin(pi/12))*(12+radius**2) - n*12*sin(pi/12)*1.6**2
        self.assertAlmostEqual(metrics['volume_mm3'], 6*area, delta=.001)
        self.assertEqual(metrics['samples'], 56+48*n)
        self.assertEqual(metrics['normals'], metrics['samples'])
        self.assertEqual(metrics['triangles'], 108+100*n)
        self.assertEqual(metrics['faces'], 10+2*n)
        self.assertLess(metrics['max_sag_mm'], .022)
        return cgm, solid, data, metrics

    def test_from_undrilled_stock_to_four_through_holes(self):
        for n in range(5):
            with self.subTest(holes=n):
                self.render(replace(self.plan, bores=self.plan.bores[:n]), 2.)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_external_pool_decoder_and_edge_adjacency(self):
        from catre.display_check import check
        for edit in (None, 'round1.radius', 'round3.radius'):
            plan = self.plan.edit({edit: 2.5}) if edit else self.plan
            cgm, solid, _ = section_cgm.build(plan)
            data, stats = section_display.build(cgm, solid)
            regions = read_regions(data)
            report = check(regions[12].payload, regions[13].payload)
            self.assertEqual(report['normal_matches'], stats['normals'])
            self.assertEqual(report['edges_with_arc'], 24)
            self.assertEqual(report['vertex_count'], stats['vertices'])

    def test_equal_volumes_do_not_identify_the_edited_corner(self):
        cgm, solid, data, a = self.render(self.plan.edit({'round1.radius': 2.5}), 2.5)
        _, _, wrong, b = self.render(self.plan.edit({'round3.radius': 2.5}), 2.5)
        self.assertAlmostEqual(a['volume_mm3'], b['volume_mm3'], delta=1e-6)
        self.assertLess(b['centroid_mm'][0], 0)
        self.assertGreater(a['centroid_mm'][0], 0)
        self.assertNotEqual(data, wrong)
        with self.assertRaisesRegex(ValueError, 'stale section display'):
            section_display.verify(cgm, solid, wrong)

    def test_normal_sign_and_triangle_order_are_checked_on_readback(self):
        cgm, solid, data, _ = self.render(self.plan, 2.)
        region = read_regions(data)[12]
        scene = region.payload
        points, _, end = section_display._samples(scene)
        # Toggle the sign bit of the omitted normal component on one rim.
        bad = bytearray(data)
        bad[region.offset+end-(len(points)+1)//2] ^= 1
        with self.assertRaisesRegex(ValueError, 'radial normal'):
            section_display.verify(cgm, solid, bytes(bad))
        p = end+9
        for _ in range(scene[end+8]):
            kind, runs = scene[p+1:p+3]
            start = p+(8 if kind == 66 else 20)+runs
            if kind == 76:  # Reverse the first triangle of a cap fan.
                bad = bytearray(data)
                i = region.offset+start
                bad[i], bad[i+1] = bad[i+1], bad[i]
                with self.assertRaisesRegex(ValueError, 'inverted cap'):
                    section_display.verify(cgm, solid, bytes(bad))
                return
            p = start+count(scene, p+4)
        self.fail('expected a triangulated cap')
