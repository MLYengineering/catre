"""A second driver picked from reopened bytes, with stale-document controls."""
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from catre import editor, rounded_part
from catre.check_document import read_regions
from catre.construct import integer
from catre.product import Identity
from tools import series228
from tools.test_backplate218 import substitute
from tools.test_gantry_cgm252 import gantry


@skipUnless(find_spec('scipy'), 'requires SciPy')
class Gantry(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1600000000, 2048)
        cls.raw, cls.report = rounded_part.build(gantry(), identity=cls.uid, constrain_outline=True)

    def test_studio_plan_keeps_a_complete_body_and_editable_holes(self):
        from catre import studio
        from tools.test_plates import PLATE, hole, outline, pad, plan
        centers = [(x, y) for x in range(-30, 31, 10) for y in (-7, 7)]
        drills = [hole(x, y, 3.2, i) for i, (x, y) in enumerate(centers[:13], 1)]
        raw, report = studio.write(plan([pad(outline(PLATE)), *drills]), 'complete')
        self.assertEqual(report['route'], 'complete')
        self.assertEqual(editor.inspect(raw)['hole_slots'], list(range(1, 14)))
        self.assertEqual(len(studio.read(raw)[0]['operations']), 14)

    def test_middle_then_last_from_reopened_bytes(self):
        middle = editor.edit(self.raw, 'bore7.diameter', 2.8)
        last = editor.edit(middle, 'bore13.diameter', 2.6)
        plan, final = rounded_part.inspect(last)
        expected = {**self.report['editable_mm'], 'bore7.diameter': 2.8, 'bore13.diameter': 2.6}
        self.assertEqual(final['editable_mm'], expected)
        self.assertEqual(final['history'], self.report['history'])
        tags = final['history']['result_bodies']
        self.assertEqual(len(tags), 14)
        self.assertGreater(series228._prefix(middle, last, tags),
                           series228._prefix(self.raw, middle, tags[:8]))
        # Restore both original dimensions, including the original identity.
        restored = rounded_part._with_values(plan, self.report['editable_mm'])
        self.assertEqual(rounded_part._render(restored, self.uid, constrain_outline=True,
                                              tangencies=True), self.raw)
        for stream in (16, 20, 36):
            with self.subTest(stale=stream), self.assertRaises(ValueError):
                editor.inspect(substitute(last, middle, stream))

    def test_reused_product_id_outside_the_specification(self):
        streams = read_regions(self.raw)
        product = streams[12]
        # Product sits six IDs above the last Hole in this family.
        hole = self.uid.line_id + 140 + 60*12
        old, reused = integer(hole+6), integer(hole)
        self.assertEqual(product.payload.count(old), 1)
        self.assertEqual(len(old), len(reused))
        bad = self.raw.replace(product.payload, product.payload.replace(old, reused))
        self.assertNotEqual(bad, self.raw)
        self.assertEqual(read_regions(bad)[16].payload, streams[16].payload)
        with self.assertRaises(ValueError):
            editor.inspect(bad)

    @skipUnless(find_spec('catpart'), 'optional pinned catpart-parser 231d154')
    def test_independent_display(self):
        from catpart.geometry.export import export_mesh_with_faces
        from examples.interop.mesh_centroid import measure
        _, points, triangles, groups = export_mesh_with_faces(self.raw)
        report = self.report['display']
        self.assertEqual((len(points), len(triangles), len(groups)),
                         (report['samples'], report['triangles'], 36))
        self.assertAlmostEqual(measure(points, triangles)['volume_mm3'], report['volume_mm3'])
