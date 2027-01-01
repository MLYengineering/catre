"""Reopen and edit a complete five- or seven-Hole part, using synthetic geometry."""
from dataclasses import replace
from importlib.util import find_spec
from math import pi
from unittest import TestCase, skipUnless

from catre import editor, polygon_part, rounded_part, step_export, step_import
from tools import series228
from tools.test_backplate218 import substitute
from tools.test_long_spec228 import _plan


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class Series(TestCase):
    def test_world_recut_and_wrong_center_at_equal_volume(self):
        plan = _plan(7, False)
        bores = tuple(replace(b, diameter=4.) for b in plan.bores)
        source = replace(plan, bores=bores, pose=((1., 0., 0., 6.), (0., 0., 1., 12.),
                                                (0., -1., 0., -2.))).solid()
        result = series228.measure(step_import._load_step(step_export._write(source)))
        self.assertEqual((result['driver'], result['after_mm']), ('bore7.diameter', 3.6))
        self.assertEqual(result['route'], 'rounded')
        for s in ('original', 'edited'):
            row = result[s]
            self.assertEqual(row['stage_differences_mm3'], [0.]*8)
            self.assertEqual(row['step_difference_mm3'], 0.)
            self.assertEqual(row['samples'], 392)
            self.assertEqual(row['normals'], 392)
        gain = result['edited']['volume_mm3']-result['original']['volume_mm3']
        self.assertAlmostEqual(gain, pi*plan.length*(4**2-3.6**2)/4)
        self.assertGreater(result['unchanged_cgm_records'], 0)
        self.assertAlmostEqual(result['wrong_hole']['volume_delta_mm3'], 0.)
        self.assertGreater(result['wrong_hole']['centroid_delta_mm'], .001)
        self.assertFalse(result['native_edit_verified'])

    def test_polygon_edit_rejects_stale_display_and_earlier_change(self):
        raw, report = polygon_part.build(_plan(5, True))
        self.assertEqual(report['display']['samples'], 252)
        self.assertEqual(len(report['stages']), 6)
        made = editor.edit(raw, 'bore5.diameter', 3.)
        tags = report['history']['result_bodies']
        self.assertGreater(series228._prefix(raw, made, tags), 0)
        with self.assertRaisesRegex(ValueError, 'stale section display geometry'):
            polygon_part.inspect(substitute(made, raw, 36))
        other = editor.edit(raw, 'bore1.diameter', 2.8)
        with self.assertRaisesRegex(ValueError, 'earlier stored result'):
            series228._prefix(raw, other, tags)

    def test_axis_coincidence_survives_without_step(self):
        p = _plan(5, False)
        bores = tuple(replace(b, center=(-0., b.center[1])) if b.center[0] == 0 else b
                      for b in p.bores)
        raw, report = rounded_part.build(replace(p, bores=bores), constrain_outline=True)
        self.assertNotIn('bore5.offset_x', report['editable_mm'])
        self.assertEqual(report['display']['samples'], 296)
        changed = editor.edit_many(raw, {'pad.height': 6., 'bore5.offset_y': 11.})
        result, check = rounded_part.inspect(changed)
        self.assertEqual(result.bores[-1].center, (0., 11.))
        self.assertEqual(result.bores[:-1], p.bores[:-1])
        self.assertEqual(check['history']['face_counts'], (10, 12, 14, 16, 18, 20))
        self.assertEqual(result.length, 6.)
