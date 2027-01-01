"""H-231. Separate sharp corners from smooth samples on both display caps."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi, sin
from struct import pack
from unittest import TestCase, skipUnless

from catre import section_cgm, section_display
from catre.check_document import read_regions
from catre.display_check import check
from catre.section_profile import Corner
from tools.test_long_display228 import _external, _plate


def _sharp(sides, holes):
    # Trim one more 8 x 8 right triangle at a time from the 80 x 40 blank.
    corners = ((-40, -20), (40, -20), (40, 20), (-40, 20))
    cuts = (((-40, -12), (-32, -20)), ((32, -20), (40, -12)),
            ((40, 12), (32, 20)), ((-32, 20), (-40, 12)))
    section = tuple(Corner(p) for i, c in enumerate(corners)
                    for p in (cuts[i] if i < sides-4 else (c,)))
    return replace(_plate(holes, False), section=section)


def _render(plan):
    cgm, solid, _ = section_cgm.build(plan)
    data, stats = section_display.build(cgm, solid)
    return solid, data, stats


@skipUnless(find_spec('scipy'), 'requires SciPy')
class SharpDisplay(TestCase):
    def test_corner_counts_and_chord_volume(self):
        for sides in range(5, 9):
            for holes in range(1, 8):
                with self.subTest(sides=sides, holes=holes):
                    plan = _sharp(sides, holes)
                    _, _, stats = _render(plan)
                    self.assertEqual(stats['sharp_corners'], sorted(list(c.xy) for c in plan.section))
                    self.assertEqual(stats['bores'], sorted([*h.center, 4.] for h in plan.bores))
                    self.assertEqual(stats['normals'], 48*holes)
                    self.assertEqual(stats['samples'], 2*sides+48*holes)
                    self.assertEqual(stats['triangles'], 4*sides-4+100*holes)
                    area = 80*40-32*(sides-4)-48*holes*sin(pi/12)
                    self.assertAlmostEqual(stats['volume_mm3'], 5*area, delta=.001)

    def test_equal_topology_does_not_turn_rounds_into_bevels(self):
        _, _, sharp = _render(_sharp(8, 7))
        _, _, rounded = _render(_plate(7, False))
        for key in ('faces', 'edges', 'vertices', 'bores'):
            self.assertEqual(sharp[key], rounded[key])
        self.assertEqual(sharp['signed_quarters'], [])
        self.assertEqual(len(rounded['signed_quarters']), 4)
        self.assertNotIn('sharp_corners', rounded)

    def test_duplicate_bottom_rim_leaves_the_mesh_unchanged(self):
        solid, data, _ = _render(_sharp(8, 7))
        reps = read_regions(data)[13]
        top, bottom = (pack('>4f', -30., -6., z, 2.) for z in (5., 0.))
        self.assertEqual(reps.payload.count(top), 2)
        i = reps.offset+reps.payload.index(top)
        wrong = data[:i]+bottom+data[i+len(top):]
        self.assertEqual(read_regions(data)[12].payload, read_regions(wrong)[12].payload)
        with self.assertRaisesRegex(ValueError, 'section display rims'):
            section_display._measure(wrong, solid, 0)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_one_more_bevel_changes_point_width_only(self):
        # Five equal bores use 240 radial normals in both files.
        for sides, prefix in ((7, b'\xfe\xf0'), (8, b'\xff'+pack('<I', 256)+b'\xf0')):
            _, data, stats = _render(_sharp(sides, 5))
            regions = read_regions(data)
            scene = regions[12].payload
            self.assertTrue(scene.startswith(prefix, 192))
            report = check(scene, regions[13].payload)
            self.assertEqual((report['normal_matches'], report['edges_with_arc']), (240, 20))
            points, triangles, degenerate = _external(scene)
            self.assertEqual((len(points), len(triangles), degenerate),
                             (stats['samples'], stats['triangles'], 0))
