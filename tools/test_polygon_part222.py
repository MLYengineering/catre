"""Whole-document tests for a driven six-line prism. No third-party fixtures."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, machining, polygon_part, step_export, step_import
from catre.machining import Bore
from catre.product import Identity
from catre.section_profile import Corner
from tools import transfer221
from tools.test_backplate218 import substitute
from tools.test_polygon_display222 import _plate


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class PolygonPart(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1600000000, 1000, line_id=5120)
        plan = _plate(4)
        cls.raw, cls.report = polygon_part.build(replace(plan, section=plan.section[::-1]), identity=cls.uid)

    def test_two_blind_holes_are_not_two_more_pad_edges(self):
        from catre.check_document import read_regions
        from catre.spec_stream import parse
        from tools import extent163

        for order in ('BBT', 'BTB', 'TBB'):
            with self.subTest(order=order):
                plan = extent163.build(False, extent163.cuts(order))
                raw = plan._render(extent163.UID)
                stream = parse(read_regions(raw)[16].payload)
                self.assertEqual(sum(r.kind == '2DLine' for r in stream.rows), 9)
                self.assertFalse(polygon_part.matches(stream))
                self.assertNotEqual(editor.inspect(raw)['family'], 'M5.13')

    def test_six_generators_and_all_five_stored_solids(self):
        r = self.report
        self.assertEqual(r['history']['face_counts'], (8, 10, 12, 14, 16))
        self.assertEqual(len(set(r['history']['wall_parents'])), 6)
        self.assertEqual(r['profile']['outline']['rank'], 36)
        self.assertEqual(r['profile']['outline']['free'], 0)
        self.assertEqual(len(r['editable_mm']), 17)
        self.assertEqual(r['display']['triangles'], 420)
        self.assertFalse(r['native_edit_verified'])
        for i, stage in enumerate(r['stages']):
            self.assertAlmostEqual(stage['stored_mm3'], 5*(60*40-6*8-i*pi*2**2))
            self.assertEqual(stage['symmetric_difference_mm3'], 0.)
        self.assertEqual(polygon_part.build(_plate(), identity=self.uid)[0], self.raw)

    def test_bevel_and_bore_together(self):
        # The lower right bevel goes from 6 x 8 to 7 x 8. The upper one is unchanged.
        changes = {'vertex3.offset_x': 23., 'bore2.diameter': 3.6, 'pad.height': 6.}
        raw = editor.edit_many(self.raw, changes)
        plan, report = polygon_part.inspect(raw)
        self.assertEqual(report['editable_mm'], {**self.report['editable_mm'], **changes})
        self.assertEqual(plan.bores[1].center, (-10., 8.))
        self.assertEqual(polygon_part._points(plan)[2], (23., -20.))
        area = 60*40-(6+7)*8/2-pi*(3*4+1.8**2)
        self.assertAlmostEqual(report['stages'][-1]['stored_mm3'], 6*area)
        with self.assertRaisesRegex(ValueError, 'stale section display geometry'):
            polygon_part.inspect(substitute(raw, self.raw, 36))

    def test_reject_inconsistent_history_and_wrong_bevel(self):
        mirrored, _ = polygon_part.build(_plate(mirror=True), identity=self.uid)
        with self.assertRaises(ValueError):
            polygon_part.inspect(substitute(self.raw, mirrored, 16))
        with self.assertRaises(ValueError):
            polygon_part.inspect(substitute(self.raw, mirrored, 20))
        with self.assertRaises(ValueError):
            editor.edit(self.raw, 'vertex3.offset_x', 30.)
        with self.assertRaises(ValueError):
            editor.edit(self.raw, 'bore1.offset_x', 29.)

    def test_sharp_tip_on_axis_recut_and_placement(self):
        plan = replace(_plate(2, pointed=True), bores=(Bore(2, (-12., 0.), 6.), Bore(2, (12., 0.), 6.)),
                       pose=((1., 0., 0., 8.), (0., 0., 1., 15.), (0., -1., 0., -30.)))
        with TemporaryDirectory() as d:
            src, dst = Path(d)/'shape.step', Path(d)/'shape.CATPart'
            src.write_bytes(step_export._write(plan.solid()))
            with self.assertRaises(ValueError):
                step_import.convert(src, dst, rounded=True)
            self.assertFalse(dst.exists())
            r = step_import.convert(src, dst, polygon=True)
            self.assertEqual(r['step']['symmetric_difference_mm3'], 0.)
            self.assertNotIn('bore1.offset_y', r['editable_mm'])
            data, out = step_export._prepare(dst.read_bytes(), src)
            self.assertEqual(out['step']['source_round_trip_mm3'], 0.)
            machining.compare(plan.solid(), step_import._load_step(data))
            result, parts = transfer221.run(src, polygon=True)
            self.assertEqual(list(parts), ['polygon'], result)
            changed = parts['polygon'][1]
            data, _ = step_export._prepare(changed, src)
            machining.compare(plan.edit({'bore1.diameter': 5.4}).solid(), step_import._load_step(data))
            src.write_bytes(step_export._write(_plate(2).solid()))
            with self.assertRaisesRegex(ValueError, 'incompatible placement'):
                step_export._prepare(changed, src)
        self.assertEqual(editor.inspect(changed)['family'], 'M5.13')

    def test_subminimum_offsets_survive_other_edits(self):
        plan = _plate(1, pointed=True)
        corners = list(plan.section)
        corners[2] = Corner((30., .005))
        plan = replace(plan, section=tuple(corners))
        with self.assertRaisesRegex(ValueError, 'both offsets'):
            polygon_part.build(replace(plan, bores=(Bore(2, (10., -.004), 4.),)))
        raw, report = polygon_part.build(plan)
        dims = report['editable_mm']
        self.assertNotIn('vertex5.offset_y', dims)
        self.assertEqual(dims['bore1.offset_y'], 8.)
        changed, _ = polygon_part.inspect(editor.edit(raw, 'pad.height', 6.))
        self.assertIn(Corner((30., .005)), changed.section)
        self.assertEqual(changed.bores, plan.bores)

    def test_same_volume_opposite_corner_and_prism_control(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
        from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
        from OCP.gp import gp_Pnt, gp_Vec
        from catre import rounded_step

        def cut(y):
            triangle = BRepBuilderAPI_MakePolygon()
            for u, v in ((24, 20*y), (23, 20*y), (30, 12*y)):
                triangle.Add(gp_Pnt(u, v, -1))
            triangle.Close()
            tool = BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(triangle.Wire()).Face(), gp_Vec(0, 0, 7))
            return step_import._single(step_import._cut(source, tool.Shape()))

        source = _plate().solid()
        changed = editor.edit(self.raw, 'vertex3.offset_x', 23.)
        _, report = polygon_part.inspect(changed)
        world = rounded_step.stored_solid(changed, report)
        lower, upper = cut(-1), cut(1)
        self.assertEqual(machining.compare(lower, world)['symmetric_difference_mm3'], 0.)
        self.assertAlmostEqual(step_import._volume(upper)[0], step_import._volume(world)[0])
        with self.assertRaisesRegex(ValueError, 'centroid or stock mismatch'):
            machining.compare(upper, world)

    def test_nonconvex_and_mixed_refused(self):
        p = _plate(2)
        for corner in (Corner((10., -4.)), Corner((30., -12.), 1.)):
            with self.assertRaises(ValueError):
                polygon_part.build(replace(p, section=p.section[:2]+(corner,)+p.section[3:]))
