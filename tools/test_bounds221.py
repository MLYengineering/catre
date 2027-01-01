"""Synthetic controls for H-221. No partner checkout or model files required."""
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from tools import bounds221 as probe


@skipUnless(find_spec('OCP'), 'requires cadquery-ocp')
class Bounds(TestCase):
    def test_same_straight_segment_from_two_carriers(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
        from OCP.BRepLib import BRepLib
        from OCP.Geom import Geom_CylindricalSurface, Geom_Plane
        from OCP.Geom2d import Geom2d_Line
        from OCP.Precision import Precision
        from OCP.gp import gp_Ax3, gp_Dir, gp_Dir2d, gp_Pnt, gp_Pnt2d

        def segment(surface):
            c = Geom2d_Line(gp_Pnt2d(0, 0), gp_Dir2d(0, 1))
            edge = BRepBuilderAPI_MakeEdge(c, surface, -3., 3.).Edge()
            self.assertTrue(BRepLib.BuildCurves3d_s(edge))
            return probe.curve(edge)

        frame = gp_Ax3(gp_Pnt(12, 0, 0), gp_Dir(1, 0, 0), gp_Dir(0, 1, 0))
        line = segment(Geom_Plane(frame))
        spline = segment(Geom_CylindricalSurface(gp_Ax3(), 12.))
        self.assertEqual(line['limits_3d'], spline['limits_3d'])
        self.assertEqual(line['xyz_mm'], spline['xyz_mm'])
        self.assertEqual(spline['poles_mm'], line['xyz_mm'])
        self.assertEqual((spline['degree'], spline['rational']), (1, False))
        self.assertEqual(line['curve_gap_mm'], 0.)
        self.assertEqual(spline['curve_gap_mm'], Precision.Confusion_s())
        self.assertEqual(spline['curve_box_mm'], spline['edge_box_mm'])
        self.assertEqual(line['edge_box_mm'], (12., 0., -3., 12., 0., 3.))
        self.assertEqual(spline['edge_box_mm'][1], -Precision.Confusion_s())

    def test_moved_trim_and_shifted_carrier(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
        from OCP.Geom import Geom_CylindricalSurface
        from OCP.gp import gp_Ax3

        def wall(radius=12., end=pi/2):
            surface = Geom_CylindricalSurface(gp_Ax3(), radius)
            return probe.snapshot(BRepBuilderAPI_MakeFace(surface, 0., end, -3., 3., 1e-7).Face())

        original = wall()
        self.assertEqual(probe.check_trims(original, wall()), 0.)
        with self.assertRaisesRegex(ValueError, 'wall limits moved'):
            probe.check_trims(original, wall(end=pi/2-1e-9))
        with self.assertRaisesRegex(ValueError, 'trim endpoint moved'):
            probe.check_trims(original, wall(radius=12.001))

    def test_strict_verdict_survives_empty_differences(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_NurbsConvert
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox

        # The same nominal margin rounds below the threshold at x=10 and above at x=16.
        for width, verdict in ((10., 'passed'), (16., 'centroid or stock mismatch')):
            box = BRepPrimAPI_MakeBox(width, 10., 3.).Shape()
            splines = BRepBuilderAPI_NurbsConvert(box, True).Shape()
            result = probe.solids(splines, box)
            self.assertEqual(result['strict'], verdict)
            self.assertEqual(result['h206']['vertices_mm'], result['step']['vertices_mm'])
            self.assertEqual(result['h206_minus_step_mm3'], 0.)
            self.assertEqual(result['step_minus_h206_mm3'], 0.)

    def test_same_mass_centroid_and_box_but_different_cut(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.gp import gp_Pnt
        from catre import step_import as step

        def cut(x, y):
            stock = BRepPrimAPI_MakeBox(10., 10., 3.).Shape()
            tool = BRepPrimAPI_MakeBox(gp_Pnt(5-x/2, 5-y/2, -1), x, y, 5.).Shape()
            return step._single(step._cut(stock, tool))

        a = cut(2., 4.)
        self.assertEqual(probe.solids(a, cut(2., 4.))['strict'], 'passed')
        with self.assertRaisesRegex(ValueError, 'retains a boundary'):
            probe.solids(a, cut(4., 2.))
