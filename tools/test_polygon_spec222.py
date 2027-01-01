"""Sharp Pad controls for H-222. Synthetic only, without STEP or a CAD kernel."""
from dataclasses import replace
from unittest import TestCase

from catre import polygon_spec, section_profile
from catre.construct import Block
from catre.links import vector
from catre.machining import Bore, Plan
from catre.product import Identity
from catre.section_profile import Corner
from catre.spec_stream import parse
from tools import constraints191, graft172, solver77


def _part(points):
    section = tuple(Corner(p) for p in points)
    holes = (Bore(2, (8., -3.), 4.), Bore(2, (-8., 3.), 4.))
    return Plan(5., section, (), holes, (), ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.)))


def _spec(plan):
    uid = Identity(1600000000, 2048, line_id=5120)
    return polygon_spec.compose(Block(64, 40, plan.length), identity=uid.sketch, plan=plan)


class PolygonSpec(TestCase):
    def test_six_sharp_edges_with_independent_bevels(self):
        plan = _part(((-32, -20), (23, -20), (32, -15), (32, 12), (21, 20), (-32, 20)))
        data = _spec(plan)
        report = polygon_spec._verify(data, plan)
        self.assertEqual(report['outline']['rank'], 36)
        self.assertEqual(report['constraints'], dict(coincidence=6, distance=8, horizontal=2, vertical=2))
        self.assertEqual(report['geometric_fits'], 22)
        other = solver77.Sketches(data, 0).inspect(15)
        self.assertTrue(other['indexed'])
        self.assertCountEqual([row['mm'] for row in other['dimensions']], [32, 32, 20, 20, 23, 15, 12, 21])
        # Rotating the STEP seam cannot change row identity at a fixed clock.
        self.assertEqual(data, _spec(replace(plan, section=plan.section[2:]+plan.section[:2])))
        # In a line-only profile the Pad keeps type index 17.
        stream = parse(data)
        self.assertFalse(any(row.kind == '2DCircle' for row in stream.rows))
        self.assertEqual(graft172.Doc(data).objects[25]['tag'], 17)

    def test_zero_on_axis_and_submicron_asymmetry(self):
        plan = _part(((-32, 0), (-22, -20), (22, -20), (32, 0), (22, 20), (-22.0000002, 20)))
        data = _spec(plan)
        report = polygon_spec._verify(data, plan)
        self.assertEqual(report['constraints'], dict(coincidence=8, distance=8, horizontal=2))
        solver = solver77.Sketches(data, 0).inspect(15)
        distances = [d['mm'] for d in solver['dimensions']]
        self.assertEqual(len(distances), 8)
        self.assertIn(22.0000002, distances)
        self.assertNotIn(0., distances)
        points = section_profile.indexed_ring(plan.section)['points']
        self.assertEqual(points[0], (-22.0000002, 20))

    def test_missing_driver_can_still_fit_every_equation(self):
        plan = _part(((-32, 0), (-22, -20), (22, -20), (32, 0), (22, 20), (-22, 20)))
        data = _spec(plan)
        doc = graft172.Doc(data)
        dims = solver77.Sketches(data, 0).inspect(15)['dimensions']
        first, second = [d for d in dims if d['mm'] == 32]
        repeated = bytearray(data)
        for key in ('elts', 'blocs'):
            start, end = doc.links[second['constraint']]['spans'][key]
            self.assertEqual(data[start:end], vector(*second['targets']))
            repeated[start:end] = vector(*first['targets'])
        rules, ranks = constraints191.check(constraints191.Part(bytes(repeated)))
        self.assertEqual(rules['the geometry fits the constraint'][:2], [22, 22])
        self.assertEqual(ranks[15]['free'], 1)
        with self.assertRaisesRegex(ValueError, 'underconstrained polygon'):
            polygon_spec._verify(bytes(repeated), plan)
