"""Planar controls in mm. No CATPart input is needed."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from tools.sketch_math95 import analyze, resize


def polygon(*vertices):
    edges = [dict(ea=i+10, start=i+100, end=100+(i+1) % len(vertices), a=p, b=q)
             for i, (p, q) in enumerate(zip(vertices, vertices[1:]+vertices[:1]))]
    return dict(axes=[1, 2, 3], lines=edges, circles=[], constraints=[], dimensions=[])


def stock():
    return polygon((-70, -40), (70, -40), (70, 40), (-70, 40))


def bind(sketch, code, targets, value=None):
    key = 200+len(sketch['constraints'])
    sketch['constraints'].append(dict(type=code, ea=key, targets=targets))
    if value is not None:
        kind = {33: 'distance', 37: 'length', 44: 'radius'}[code]
        sketch['dimensions'].append(dict(type=code, constraint=key, kind=kind, length=key+100,
                                         targets=targets, mm=value))


def circle():
    cut = dict(axes=[1, 2, 3], lines=[], circles=[dict(ea=50, center=1, xy=[0, 0], radius=15)],
               constraints=[], dimensions=[])
    bind(cut, 44, [50], 15)
    return cut


class ProfileTests(TestCase):
    def test_degree_two_can_still_cross(self):
        for vertices, issue in [
            (((0, 0), (3, 3), (0, 3), (3, 0)), 'self_intersection'),
            (((0, 0), (4, 0), (2, 0), (1, 2)), 'collinear_overlap'),
            (((0, 0), (0, 0), (1, 0), (0, 1)), 'zero_segment'),
            (((0, 0), (3, 0), (3, 3), (1, 0), (0, 3)), 'self_intersection'),
        ]:
            with self.subTest(issue=issue):
                result = analyze(polygon(*vertices))
                self.assertFalse(result['valid'])
                self.assertIn(issue, result['errors'])
                self.assertIsNone(result['area_mm2'])

    def test_endpoint_order_and_coincidence(self):
        s = stock()
        s['lines'].reverse()
        line = s['lines'][0]
        line['start'], line['end'] = line['end'], line['start']
        line['a'], line['b'] = line['b'], line['a']
        self.assertEqual(analyze(s)['area_mm2'], 11200)
        old, line['start'] = line['start'], 150
        self.assertFalse(analyze(s)['closed'])
        bind(s, 34, [old, 150])
        self.assertTrue(analyze(s)['valid'])
        line['a'] = (-70.01, -40)
        report = analyze(s)
        self.assertFalse(report['closed'])
        self.assertIn('endpoint_gap', report['errors'])
        self.assertAlmostEqual(report['max_residual_mm'], .01)

    def test_branches_and_false_membership(self):
        s = stock()
        s['lines'].append(dict(ea=70, start=100, end=102, a=(-70, -40), b=(70, 40)))
        self.assertIn('branched_endpoint', analyze(s)['errors'])
        s = stock()
        s['coincidences'] = [[100, 103]]
        self.assertIn('coincidence_links', analyze(s)['errors'])

    def test_polygon_inside_concave_outline(self):
        outline = polygon((0, 0), (10, 0), (10, 10), (6, 10), (6, 4), (4, 4), (4, 10), (0, 10))
        crossed = polygon((1, 1), (9, 1), (9, 9), (1, 9))
        # All four vertices fit, the upper edge crosses the notch twice.
        self.assertIn('outline_contact', analyze(crossed, outline=outline)['errors'])
        smaller = polygon((1, 1), (9, 1), (9, 3), (1, 3))
        self.assertEqual(analyze(smaller, outline=outline)['clearance_mm'], 1)

    def test_nested_and_separate_circles(self):
        s = circle()
        q = dict(ea=51, center=None, xy=[0, 0], radius=5)
        s['circles'].append(q)
        self.assertAlmostEqual(analyze(s)['area_mm2'], pi*(15**2-5**2))
        q['xy'] = [21, 0]
        self.assertAlmostEqual(analyze(s)['area_mm2'], pi*(15**2+5**2))
        for x in (10, 15, 20):
            q['xy'] = [x, 0]
            self.assertIn('circle_contact', analyze(s)['errors'])

    def test_nonfinite_and_stale_line(self):
        s = stock()
        s['lines'][0]['coefficients'] = [0, -40, 1, 0, -70, 71]
        self.assertIn('line_packet', analyze(s)['errors'])
        s['lines'][0]['b'] = [float('nan'), 0]
        with self.assertRaises(ValueError):
            analyze(s)


class SolverTests(TestCase):
    def test_rectangle_rank_requires_actual_constraints(self):
        s = stock()
        free = analyze(s)
        self.assertEqual((free['variables'], free['rank'], free['dof']), (8, 0, 8))
        for i in range(4):
            bind(s, 49+i%2, [10+i, 2+i%2])
        for i in range(2):
            bind(s, 46, [10+i, 12+i, 1])
        self.assertEqual(analyze(s)['dof'], 2)
        bind(s, 37, [10], 140)
        bind(s, 37, [11], 80)
        full = analyze(s)
        self.assertTrue(full['valid'])
        self.assertEqual((full['equations'], full['rank'], full['dof']), (8, 8, 0))

    def test_four_pairs_close_without_fixing_the_rectangle(self):
        s = stock()
        for i, row in enumerate(s['lines']):
            row['end'] = 150+i
            bind(s, 34, [150+i, 100+(i+1)%4])
        result = analyze(s)
        self.assertTrue(result['valid'])
        self.assertEqual((result['variables'], result['rank'], result['dof']), (16, 8, 8))

    def test_conditional_radius(self):
        s = circle()
        original = deepcopy(s)
        free = analyze(s, outline=stock(), radius=18)
        self.assertEqual((free['center_link'], free['rank'], free['dof']), ('origin', 1, 2))
        self.assertIsNone(free['edit']['center_mm'])
        self.assertIsNone(free['edit']['valid'])
        held = analyze(s, outline=stock(), radius=18, fix_center=True)
        edit = held['edit']
        self.assertTrue(held['valid'] and edit['valid'])
        self.assertEqual((edit['rank'], edit['dof'], edit['initial_residual_mm'],
                          edit['max_residual_mm']), (3, 0, 3, 0))
        self.assertEqual((edit['center_mm'], edit['diameter_mm'], edit['clearance_mm']),
                         ([0, 0], 36, 22))
        self.assertEqual(s, original)

    def test_real_axis_offsets_determine_center_locally(self):
        s = circle()
        s['circles'][0].update(center=80, xy=[-6, 8])
        bind(s, 33, [3, 80], 6)
        bind(s, 33, [2, 80], 8)
        edit = analyze(s, outline=stock(), radius=18)['edit']
        self.assertEqual((edit['center_mm'], edit['dof'], edit['clearance_mm']), ([-6, 8], 0, 14))
        self.assertFalse(edit['conditional'])

    def test_missing_and_inconsistent_constraints(self):
        s = circle()
        bind(s, 44, [50], 15)
        result = analyze(s)
        self.assertEqual((result['equations'], result['rank']), (2, 1))
        self.assertTrue(result['valid'])
        s['dimensions'][-1]['mm'] = 17
        self.assertIn('inconsistent_linearization', analyze(s)['errors'])
        s.update(constraints=[], dimensions=[])
        self.assertEqual(analyze(s)['dof'], 3)
        with self.assertRaisesRegex(ValueError, 'bound radius'):
            analyze(s, radius=18, fix_center=True)

    def test_origin_contradiction_and_contact(self):
        s = circle()
        s['circles'][0]['xy'] = [1, 0]
        self.assertIn('origin_link', analyze(s)['errors'])
        for r in (40, 41):
            edit = analyze(circle(), outline=stock(), radius=r, fix_center=True)['edit']
            self.assertFalse(edit['valid'])
            self.assertIn('outline_contact', edit['errors'])
        for r in (0, -1, float('inf')):
            with self.assertRaises(ValueError):
                analyze(circle(), radius=r, fix_center=True)


def centered_cut():
    s = polygon((-30, -15), (30, -15), (30, 15), (-30, 15))
    for i in range(4):
        bind(s, 49+i%2, [10+i, 2+i%2])
    bind(s, 46, [10, 12, 1])
    bind(s, 46, [11, 13, 1])
    bind(s, 37, [10], 60)
    bind(s, 37, [11], 30)
    return s


class RectangleTests(TestCase):
    def test_solve_width_and_height(self):
        cut = centered_cut()
        cut['lines'].reverse()
        original = deepcopy(cut)
        wider = resize(cut, length_ea=306, mm=66, outline=stock())
        self.assertTrue(wider['valid'])
        self.assertEqual((wider['rank'], wider['dof']), (8, 0))
        self.assertEqual(wider['winding'], 'ccw')
        self.assertAlmostEqual(wider['area_mm2'], 1980)
        self.assertAlmostEqual(wider['initial_residual_mm'], 6)
        self.assertLess(wider['max_residual_mm'], 1e-8)
        self.assertAlmostEqual(wider['clearance_mm'], 25)
        expected = [(-33, -15), (33, -15), (33, 15), (-33, 15)]
        for p, xy in zip(wider['points'], expected, strict=True):
            for value, ideal in zip(p['xy'], xy, strict=True):
                self.assertAlmostEqual(value, ideal)
        taller = resize(cut, length_ea=307, mm=36, outline=stock())
        self.assertTrue(taller['valid'])
        self.assertAlmostEqual(taller['area_mm2'], 2160)
        self.assertAlmostEqual(taller['clearance_mm'], 22)
        self.assertEqual(cut, original)

    def test_clockwise_and_contact(self):
        cut = centered_cut()
        for edge in cut['lines']:
            edge['start'], edge['end'] = edge['end'], edge['start']
            edge['a'], edge['b'] = edge['b'], edge['a']
        result = resize(cut, length_ea=306, mm=54, outline=stock())
        self.assertTrue(result['valid'])
        self.assertEqual(result['winding'], 'cw')
        for length, value in ((306, 140), (307, 80), (306, 141)):
            outside = resize(cut, length_ea=length, mm=value, outline=stock())
            self.assertFalse(outside['valid'])
            self.assertIn('outline_contact', outside['errors'])

    def test_reject_free_redundant_or_inconsistent(self):
        with self.assertRaises(ValueError):
            resize(stock(), length_ea=306, mm=66)
        with self.assertRaisesRegex(ValueError, 'matching LENGTH'):
            resize(centered_cut(), length_ea=206, mm=66)
        cut = centered_cut()
        cut['dimensions'][1].update(targets=[10], mm=60)
        cut['constraints'][-1]['targets'] = [10]
        self.assertTrue(analyze(cut)['valid'])
        self.assertEqual(analyze(cut)['dof'], 1)
        with self.assertRaisesRegex(ValueError, 'fully constrained'):
            resize(cut, length_ea=306, mm=66)
        cut['dimensions'][1]['mm'] = 30
        with self.assertRaisesRegex(ValueError, 'fully constrained'):
            resize(cut, length_ea=306, mm=66)
        for mm in (0, -2, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                resize(centered_cut(), length_ea=306, mm=mm)
