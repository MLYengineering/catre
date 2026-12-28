"""H-140. File-free display controls and the optional SHA-checked R21 plate."""
from importlib.util import find_spec
from math import cos, sin, tau
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from tools import combine139, display136, display140 as d, shift135, thread138

DEV = os.getenv('CATRE_DEV48')


class Controls(TestCase):
    def setUp(self):
        angles = [.5+k*tau/12 for k in range(12)]
        xy = [(-30+5*cos(t), -25+5*sin(t)) for t in angles] + sorted(d.CORNERS)
        self.points = [(x, y, z) for z in (0, 25) for x, y in xy]

    def test_only_top_corners_and_exit(self):
        points = self.points + [(25, 25, 15)]
        self.assertEqual(d._top(points, 25)[0], set(range(16, 32)))

    def test_reject_stale_duplicate_or_shifted_sample(self):
        for i, replacement in ((0, self.points[1]), (16, self.points[0]),
                               (16, (-30, -20, 25)), (29, (90, 50, 24))):
            points = self.points.copy()
            points[i] = replacement
            with self.subTest(i=i), self.assertRaises(ValueError):
                d._top(points, 25)

    def test_second_center_and_mixed_rims(self):
        points = [(x+5 if (x, y) not in d.CORNERS else x, y, z) for x, y, z in self.points]
        self.assertEqual(d._top(points, 25)[1], (-25, -25))
        with self.assertRaises(ValueError):
            d._top(self.points[:16]+points[16:], 25)

    def test_unsupported_height(self):
        with self.assertRaisesRegex(ValueError, 'unsupported height'):
            d.rebuild(b'', 25, 31)


@skipUnless(DEV and find_spec('catpart'), 'local H-048 plate and pinned reader')
class Development(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = next(shift135.inputs(Path(DEV)))
        cls.raised = d.rebuild(cls.raw, 25, 27)

    def test_scope_and_mesh(self):
        region = d.read_regions(self.raw)[36]
        diff = {i for i, (a, b) in enumerate(zip(self.raw, self.raised, strict=True)) if a != b}
        self.assertEqual(len(diff), 75)
        self.assertTrue(all(region.offset <= p < region.offset+len(region.payload) for p in diff))
        self.assertTrue(d.rebuild(self.raised, 27, 25) == self.raw)
        report = d.verify(self.raw, self.raised, 25, 27)
        self.assertEqual((report['vertices'], report['triangles'], report['moved']), (192, 384, 16))
        self.assertAlmostEqual(report['gain_mm3'], 35850, places=3)
        self.assertAlmostEqual(report['volume_mm3'], 477423.808265, places=4)

    def test_combined_height_and_stale_centers(self):
        both = thread138._edit(combine139._move(self.raw), 12)
        lifted = d.rebuild(both, 25, 27)
        self.assertEqual(d.verify(both, lifted, 25, 27), d.verify(self.raw, self.raised, 25, 27))
        self.assertTrue(d.rebuild(lifted, 27, 25) == both)
        with self.assertRaisesRegex(ValueError, 'display mismatch'):
            d.verify(self.raw, lifted, 25, 27)
        with self.assertRaisesRegex(ValueError, 'through chart'):
            d.rebuild(shift135._move(self.raw, combine139.TARGET), 25, 27)
        slots = display136._slots(both, shift135._inspect(both))
        for kind, sites in slots.items():
            p = sites[0]
            broken = both[:p]+self.raw[p:p+8]+both[p+8:]
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                d.rebuild(broken, 25, 27)

    def _omit(self, p):
        return self.raised[:p]+self.raw[p:p+4]+self.raised[p+4:]

    def test_all_59_omissions_rejected(self):
        sites = d._plan(self.raw, 25, 27)
        self.assertEqual(len(sites), 59)
        for p in sites:
            with self.subTest(at=p), self.assertRaises(ValueError):
                d.verify(self.raw, self._omit(p), 25, 27)

    def test_stale_arc_invisible_to_mesh_reader(self):
        from catpart.geometry.export import export_mesh_with_faces

        arcs = [p for p, word in d._plan(self.raw, 25, 27).items() if word == pack('>f', 27)]
        self.assertEqual(len(arcs), 2)
        broken = self._omit(arcs[0])
        self.assertTrue(export_mesh_with_faces(broken)[1:3] == export_mesh_with_faces(self.raised)[1:3])
        with self.assertRaisesRegex(ValueError, 'display mismatch'):
            d.verify(self.raw, broken, 25, 27)
