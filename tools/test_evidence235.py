"""Offline geometry and reference controls. No part is rewritten."""
from importlib.util import find_spec
from math import cos, pi, sin
from types import SimpleNamespace
import unittest

from tools import evidence235 as ev, envelope235 as env, faces215, test_solid219


class Envelopes(unittest.TestCase):
    def test_quadratic_peak_between_corners(self):
        # z = 2t - 3t², maximum at 1/3, control polygon reaches 1.
        row = ((0, 0, 0, 1), (.5, 0, 1, 1), (1, 0, -1, 1))
        box = env.envelope([(row,)])
        self.assertAlmostEqual(box[5], 1/3, delta=env.EPS)
        self.assertEqual(box[:5], (0, 1, 0, 0, -1))

    def test_rational_interior(self):
        # The central pole has weight 3, z = 2. At the center z = 1.
        grid = tuple(tuple((0, 0, 6, 3) if j == i == 1 else (0, 0, 0, 1)
                           for i in range(3)) for j in range(3))
        patch = SimpleNamespace(domain=(0, 1, 0, 1), degree=(2, 2), poles=grid,
                                flat=((0, 0, 0, 1, 1, 1),)*2, at=lambda u, v: (0, 0, 1))
        blocks, sides = env.split_patch(patch)
        self.assertEqual(env.envelope(blocks)[5], 1)
        self.assertEqual(env.envelope(sides)[5], 0)
        patch.at = lambda u, v: (0, 0, 0)
        with self.assertRaisesRegex(faces215.Open, 'crosscheck'):
            env.split_patch(patch)

    def test_nonuniform_knot_insertion(self):
        grid = [((x, 0, 0, 1),) for x in (0, 1, 5, 10)]
        left, right = list(env.spans((0, 0, 0, .25, 1, 1, 1), 2, grid))
        self.assertEqual(left[2][-1], right[2][0])
        self.assertEqual(right[2][0][0][0], 2)
        self.assertEqual(right[2][-1], grid[-1])

    def test_reject_bad_weight_and_break(self):
        with self.assertRaisesRegex(faces215.Open, 'weight'):
            env.envelope([(((0, 0, 0, -1),),)])
        with self.assertRaisesRegex(faces215.Open, 'discontinuity'):
            list(env.spans((0, 0, .4, .4, 1, 1), 1, [()] * 4))

    def test_seam_reversal_and_disagreement(self):
        row = [(0, 0, 0), (0, 0, .4), (0, 0, 1)]
        self.assertEqual(ev.seam_count({1: [row, row[::-1]], 2: [row]}), 1)
        with self.assertRaisesRegex(faces215.Open, 'seam'):
            ev.seam_count({1: [row, [row[0], row[2], row[2]]]})

    def test_partial_chart_is_not_full_domain(self):
        f = SimpleNamespace(loops=[SimpleNamespace(outer=True, tag=1, uses=[
            SimpleNamespace(curve=j, edge=j) for j in range(4)])])
        h = SimpleNamespace(curves={0: SimpleNamespace(kind=24, b=(1, 0), at=lambda t: (t, 0))},
                            limits={(1, 0): (0, .75, 0)})
        with self.assertRaisesRegex(faces215.Open, 'corner'):
            env.patch_edges(h, f, SimpleNamespace(domain=(0, 1, 0, 1)), 24)


class Cap(unittest.TestCase):
    def setUp(self):
        s = SimpleNamespace(scale=(1, 1), origin=(0, 0, 0), minor=1, x=(1, 0, 0),
                            y=(0, 1, 0), z=(0, 0, 1),
                            at=lambda u, v: (cos(u)*cos(v), sin(u)*cos(v), sin(v)))
        self.edges = [(7, 0, 0, 1, 0, 0, pi), (7, pi, 0, 0, 1, 0, pi/2),
                      (7, 2*pi, 0, 0, 1, 0, pi/2)]
        self.reader = SimpleNamespace(surface=lambda _: s, line=self.edges.__getitem__,
                                      refs=lambda _: ([0, 3, 1, 4, 2, 5, 7], b''))

    def test_second_half_uses_meridians(self):
        points, _, _ = ev.sphere_limits(self.reader, 7, 10)
        box = ev.m.bounds(points)
        self.assertAlmostEqual(box[2], -1)
        self.assertAlmostEqual(box[3], 0)
        self.assertAlmostEqual(box[5], 1)

    def test_wrong_half_width(self):
        self.edges[0] = (7, 0, 0, 1, 0, 0, .9*pi)
        with self.assertRaisesRegex(faces215.Open, 'parallel'):
            ev.sphere_limits(self.reader, 7, 10)


class Evidence(unittest.TestCase):
    def setUp(self):
        self.c = test_solid219.FirstPad()
        self.c.setUp()
        self.c.hide(True)
        self.x, self.history = self.c.x, self.c.history

    def read(self):
        return ev.evidence(self.x, 25, self.history)

    def test_consumer_and_still_absent(self):
        result = self.read()
        self.assertEqual((result['reused'], result['via_sources'], result['stopped']), (5, 1, 0))
        self.assertFalse(result['terminal'])
        self.assertEqual(self.x.trace(25)['output'], {'open': 'no_result'})

    def test_no_fallback_for_present_result(self):
        with self.assertRaisesRegex(faces215.Open, 'solid_index'):
            ev.inspect(test_solid219.RAW, 25)

    def test_cannot_hide_consumed_stage_by_changing_scope(self):
        self.history[25][0]['shown'] = True
        with self.assertRaisesRegex(faces215.Open, 'visibility'):
            self.read()

    def test_owner_output_without_consumer(self):
        p = self.x.part
        p.rows[p.rows[25][1]['owner']][1]['links']['ResultOUT'] = (25, 'ResultOUT')
        self.history[25][0]['shown'] = True
        with self.assertRaisesRegex(faces215.Open, 'also_consumed'):
            self.read()
        del p.rows[60][1]['links']['ResultIN']
        self.assertTrue(self.read()['terminal'])

    def test_boolean_switch(self):
        row = {'fields': [{'name': 'NewActivity', 'value': None}]}
        flag = {'value': 1}
        part = SimpleNamespace(rows={1: (row,), 2: (flag,)}, link=lambda *_: 2, kind=lambda _: 'Boolean')
        with self.assertRaisesRegex(faces215.Open, 'activity'):
            ev.active(part, 1)
        flag['value'] = 0
        self.assertEqual(ev.active(part, 1), 'boolean')

    @unittest.skipUnless(find_spec('tools.older233'), 'requires staged H-233')
    def test_real_feature_volume(self):
        from tools import older233
        row = ev.placed(self.x, self.x.stage(25), older233)
        self.assertTrue(row['positive'] and row['checked'])
        stage = self.x.stage(25)
        stage['faces'].pop()
        with self.assertRaisesRegex(faces215.Open, 'placed_faces'):
            ev.placed(self.x, stage, older233)


if __name__ == '__main__':
    unittest.main()
