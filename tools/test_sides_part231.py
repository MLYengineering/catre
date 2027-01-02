"""Variable sharp profiles from STEP to editable documents. Synthetic inputs only."""
from dataclasses import replace
from importlib.util import find_spec
from unittest import TestCase, skipUnless

from catre import editor, machining, polygon_part, rounded_part, step_export, step_import
from catre.section_profile import Corner
from tools import series228, sides231
from tools.test_backplate218 import substitute
from tools.test_long_display228 import _plate
from tools.test_sides_display231 import _sharp


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class Sides(TestCase):
    def test_pentagon_last_cut_from_rotated_step(self):
        plan = replace(_sharp(5, 5), pose=((1., 0., 0., 6.), (0., 0., 1., 12.),
                                          (0., -1., 0., -23.)))
        result = series228.measure(step_import._load_step(step_export._write(plan.solid())))
        self.assertEqual((result['route'], result['driver']), ('polygon', 'bore5.diameter'))
        self.assertGreater(result['unchanged_cgm_records'], 0)
        self.assertGreater(result['wrong_hole']['centroid_delta_mm'], .001)
        for state in ('original', 'edited'):
            row = result[state]
            self.assertEqual(row['stage_differences_mm3'], [0.]*6)
            self.assertEqual(row['step_difference_mm3'], 0.)
            self.assertEqual(row['face_counts'], (7, 9, 11, 13, 15, 17))

    def test_flat_on_one_side_of_origin_increases_unsigned_offset(self):
        points = ((-40, -20), (40, -20), (40, 20), (8, 20), (-40, 0))
        plate = replace(_sharp(5, 1), section=tuple(Corner(xy) for xy in points))
        result = sides231.measure(plate.solid(), [5])
        self.assertEqual(result['trim']['target_mm'], {'vertex5.offset_x': 9.})
        self.assertAlmostEqual(result['trim']['removed_mm3'], 50.)

    def test_diagonals_with_identical_volume_center_and_bounds(self):
        result = sides231.measure(_sharp(8, 2).solid(), [3, 7], [4, 8])
        for state in ('trim', 'control'):
            row = result[state]
            self.assertAlmostEqual(row['removed_mm3'], 2*8*5/2)
            self.assertEqual(row['stage_differences_mm3'], [0.]*3)
            self.assertEqual(row['step_difference_mm3'], 0.)
        for delta in result['directed_differences_mm3']:
            self.assertAlmostEqual(delta, 40.)
        self.assertFalse(result['native_edit_verified'])

    def test_heptagon_reopen_joint_edit_and_reversed_input(self):
        p = _sharp(7, 2)
        raw, _ = polygon_part.build(replace(p, section=p.section[::-1]))
        self.assertEqual(editor.inspect(raw)['family'], 'M5.13')
        changed = editor.edit_many(raw, {'pad.height': 6., 'bore2.diameter': 3.6})
        plan, report = polygon_part.inspect(changed)
        self.assertEqual((len(plan.section), plan.length, plan.bores[1].diameter), (7, 6., 3.6))
        self.assertEqual(len(report['display']['sharp_corners']), 7)
        data, _ = step_export._prepare(changed, None)
        machining.compare(replace(p.edit({'bore2.diameter': 3.6}), length=6.).solid(),
                          step_import._load_step(data))

    def test_display_with_equal_face_count_does_not_authorize_an_edit(self):
        sharp, _ = polygon_part.build(_sharp(8, 1))
        curved, _ = rounded_part.build(_plate(1, False), constrain_outline=True)
        for a, b in ((sharp, curved), (curved, sharp)):
            with self.assertRaises(ValueError):
                editor.edit(substitute(a, b, 36), 'bore1.diameter', 3.6)
