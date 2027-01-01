"""SDK integration with the pending L from #108. No saved geometry is used as the target."""
from importlib.util import find_spec
from math import asin, pi, sqrt
from unittest import TestCase, skipUnless

from catre import sdk
from catre.check_document import read_regions
from tools import graft172, sketch178, verify_graph174
from tools import test_sketch178 as fixture


def example():
    raw, _ = sketch178.polygon(fixture.HOLED, 'Sketch_Block', fixture.PolygonTests.SHAPES['an L of six'])
    raw, _ = graft172.transplant(raw, fixture.POCKET, 'Pocket_Circle')
    raw, _ = sketch178.resize(raw, 'Sketch_Circle', shift=(35., -20.))
    return graft172.transplant(raw, fixture.RECT, 'Pocket_Rect')[0]


def prediction():
    """Analytic areas for the stated dimensions of the #108 example, in mm."""
    # The L lacks the upper-right quadrant of the rectangular pocket.
    inside = 60*30 - 30*15
    # The complete width of the through Hole lies in the rectangle.
    # Its centre is 2 mm below the upper edge.
    hole = 49*pi/2 + 2*sqrt(45) + 49*asin(2/7)
    # Round Pocket at (35,-20). Integrate sqrt(225-y*y)-5 from
    # y=5 to the intersection with x=-5, in circle coordinates.
    def integral(y):
        return (y*sqrt(225-y*y) + 225*asin(y/15))/2 - 5*y

    overlap = integral(sqrt(200))-integral(5)
    drilled = (140*80-70*40-49*pi)*16
    round_cut = drilled-225*pi*10
    return drilled, round_cut, round_cut-(inside-hole-overlap)*10


def outline(sketch):
    """Follow the oriented edges by endpoint, independent of stored row order."""
    edges = [sketch.end_points(i) for i in sketch.lines]
    chain = dict(edges)
    if len(chain) != len(edges):
        raise ValueError('ambiguous start')
    p = start = min(chain)
    points = []
    while p in chain:
        points.append(p)
        p = chain.pop(p)
    if p != start or chain:
        raise ValueError('broken ring')
    return points


class Joint(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = example()
        cls.graph = sdk.decode(cls.raw)
        cls.doc = graft172.Doc(sdk._specification(cls.raw))

    def follow(self, source, *fields):
        for name in fields:
            ref, = (r for r in self.graph.references if r.source == source and r.field == name)
            self.assertFalse(ref.stored_only or ref.conflict)
            source, = ref.targets
        return source

    def profile(self, name):
        serial = self.follow(self.doc.find(name), 'Profile', 'ProfileList')
        return sketch178.Sketch(self.doc, serial)

    def limits(self, name):
        op = self.doc.find(name)
        return tuple(self.graph.node(self.follow(op, end, 'Length')).scalar
                     for end in ('StartLimit', 'EndLimit'))

    def test_ten_compact_values_and_three_start_limits(self):
        baseline, combined = read_regions(fixture.HOLED), read_regions(self.raw)
        self.assertNotEqual(baseline[16].payload, combined[16].payload)
        for region in (20, 36):
            self.assertEqual(baseline[region].payload, combined[region].payload)
        counts = verify_graph174.check(self.raw, self.graph)
        self.assertEqual((counts['rows_checked'], counts['scalars_checked'],
                          counts['compact_scalars_checked']), (162, 13, 10))
        self.assertFalse(any(v for k, v in counts.items() if k.endswith('_disagreed')))
        for name, length in (('Pad_Block', 16), ('Pocket_Circle', 10), ('Pocket_Rect', 10)):
            start, end = self.limits(name)
            self.assertEqual((start.value, start.offset, end.value), (0, None, length))
            self.assertIsNotNone(end.offset)
        self.assertAlmostEqual(prediction()[-1], 112959.646542, delta=1e-6)

    @skipUnless(find_spec('OCP'), 'optional independent Open CASCADE prediction')
    def test_boolean_cuts_from_the_specification(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
        from OCP.BRepCheck import BRepCheck_Analyzer
        from OCP.BRepGProp import BRepGProp
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
        from OCP.GProp import GProp_GProps
        from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Vec

        def box_profile(name):
            start, end = self.limits(name)
            polygon = BRepBuilderAPI_MakePolygon()
            for xy in outline(self.profile(name)):
                polygon.Add(gp_Pnt(*xy, start.value))
            polygon.Close()
            face = BRepBuilderAPI_MakeFace(polygon.Wire()).Face()
            return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, end.value-start.value)).Shape()

        def drill(xy, radius, depth):
            axis = gp_Ax2(gp_Pnt(*xy, -1), gp_Dir(0, 0, 1))
            return BRepPrimAPI_MakeCylinder(axis, radius, depth+1).Shape()

        op = self.doc.find('Bore_Through')
        position, = sketch178.Sketch(self.doc, self.follow(op, 'Sketch')).points.values()
        diameter = self.graph.node(self.follow(op, 'Diameter')).scalar.value
        through = drill(position, diameter/2, self.limits('Pad_Block')[1].value+1)
        circle, = self.profile('Pocket_Circle').circles.values()
        pocket = drill(circle['center'], circle['radius'], self.limits('Pocket_Circle')[1].value)
        body = box_profile('Pad_Block')
        for cutter, expected in zip((through, pocket, box_profile('Pocket_Rect')), prediction(), strict=True):
            operation = BRepAlgoAPI_Cut(body, cutter)
            self.assertTrue(operation.IsDone())
            body = operation.Shape()
            self.assertTrue(BRepCheck_Analyzer(body).IsValid())
            props = GProp_GProps()
            BRepGProp.VolumeProperties_s(body, props, True, False, False)
            self.assertAlmostEqual(props.Mass(), expected, delta=1e-6)
