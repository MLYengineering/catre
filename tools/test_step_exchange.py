"""H-178-step. No downloads, native installations or private models."""
from importlib.util import find_spec
import json
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import drill_plan, editor, generator, step_export, step_frame, step_import
from catre.check_document import read_regions
from tools import exchange178
from tools.mixed55 import Experiment
from tools.transfer175 import _prism, _bore, _cut, write_step

ROOT = Path(__file__).resolve().parents[1]


def drilled():
    return _cut(_prism(0, 0, 0, 70, 32, 6), _bore(-24, 0, 3, 7),
                _bore(0, 0, 4, 7), _bore(24, 0, 3, 7))


@skipUnless(find_spec('scipy'), 'requires display triangulation')
class Axis(TestCase):
    def test_edit_nonzero_offset_and_reject_false_axis(self):
        plan = (generator.pad(60, 70, 10).axis_hole(0, -21, 7)
                .hole(16, 15, 5, number=2))
        raw, report = plan.build()
        self.assertEqual(report['specification_objects'], 131)
        values = editor.inspect(raw)['editable_mm']
        self.assertNotIn('hole1.offset_x', values)
        self.assertEqual(values['hole1.offset_y'], 21)
        with self.assertRaises(ValueError):
            editor.edit(raw, 'hole1.offset_x', 1)
        other = editor.edit(raw, 'hole1.offset_y', 18)
        model, _ = generator.inspect(other)
        self.assertEqual(model.geometry()['hole'], (0, -18, 7))
        self.assertEqual(model.second, plan.second)
        # Change only FT34 to FT33 in the position sketch. The center stays on the axis.
        from catre.links import CORNER_TYPE, OFFSET_TYPE
        e = Experiment(raw)
        sketch = e.fields(e.chain[1].operation)['Sketch']
        axis = e.fields(sketch)['_FtrList'][-2]
        row = e.rows[axis]
        self.assertIn(CORNER_TYPE, row.data)
        at = read_regions(raw)[16].offset + row.link_end-1-len(row.data) + row.data.index(CORNER_TYPE)
        self.assertEqual(raw[at:at+len(CORNER_TYPE)], CORNER_TYPE)
        damaged = raw[:at]+OFFSET_TYPE+raw[at+len(CORNER_TYPE):]
        with self.assertRaises(ValueError):
            generator.inspect(damaged)

    def test_domain(self):
        pad = generator.pad(100, 80, 10)
        for build in (lambda: pad.hole(0, 13, 5, positioned=True),
                      lambda: pad.axis_hole(1, 13, 5),
                      lambda: pad.axis_hole(0, .001, 5),
                      lambda: pad.pocket(5, 6).axis_hole(0, 18, 5),
                      lambda: pad.axis_hole(0, 0, 5).blind_hole(22, 14, 4, 6)):
            with self.assertRaises(ValueError):
                build()


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires STEP kernel and triangulation')
class Exchange(TestCase):
    def test_many_bores_stay_in_the_neutral_plan(self):
        bores = [_bore(x, y, 2, 9) for x in range(-45, 46, 10) for y in (-10, 10)]
        with TemporaryDirectory() as folder:
            path = Path(folder)/'twenty.step'
            write_step(_cut(_prism(0, 0, 0, 110, 30, 8), *bores), path)
            plan, check = drill_plan.read(path)
            self.assertEqual(len(plan.holes), 20)
            self.assertEqual(check['restored_difference_mm3'], 0)
            self.assertEqual(plan.tree()[-1]['number'], 20)
            larger = plan.with_diameter(1, 5)
            self.assertEqual(larger.holes[1:], plan.holes[1:])
            _, result = larger.step_bytes()
            self.assertAlmostEqual(check['volume_mm3']-result['volume_mm3'], 18*pi, delta=1e-6)
            with self.assertRaisesRegex(ValueError, 'seven Holes'):
                plan.as_design()
            out = Path(folder)/'truncated.CATPart'
            with self.assertRaises(ValueError):
                step_import.convert(path, out, normalize=True)
            self.assertFalse(out.exists())
            with self.assertRaises(ValueError):
                plan.with_diameter(1, 12)
            with self.assertRaises(ValueError):
                plan.with_diameter(21, 6)
            with self.assertRaises(ValueError):
                drill_plan.Plan(80, 60, 10, ((0, 0, 5), (5, 0, 5)))

    def test_translating_a_bar_preserves_the_inferred_thickness(self):
        parts = [_prism(x, 0, 0, 40, 100, 1125) for x in (0, 1)]
        plans = [step_import.recognize(p, normalize=True)[0] for p in parts]
        self.assertEqual(plans[0], plans[1])
        self.assertEqual(plans[0].stock.height, 40)
        self.assertEqual(step_import.recognize(parts[0])[0].stock.height, 1125)

    def test_tilted_three_bores_center_and_placement_round_trip(self):
        from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
        pose = gp_Trsf()
        pose.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(1, 3, 1)), .43)
        pose.SetTranslationPart(gp_Vec(16, 72, -24))
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src, part, result = root/'source.stp', root/'plate.CATPart', root/'result.step'
            write_step(step_frame.transform(drilled(), pose), src)
            original = src.read_bytes()
            with self.assertRaises(ValueError):
                step_import.convert(src, part)
            report = step_import.convert(src, part, normalize=True)
            self.assertTrue(report['step']['normalized'])
            self.assertEqual(report['structure']['rows_checked'], 167)
            self.assertEqual(report['editable_mm'], {
                'pad.height': 6, 'hole1.diameter': 6, 'hole1.offset_x': 24,
                'hole2.diameter': 8, 'hole3.diameter': 6, 'hole3.offset_x': 24})
            out = step_export.convert(part, result, place_like=src)
            self.assertTrue(out['step']['placement_reference_checked'])
            self.assertEqual(out['step']['source_round_trip_mm3'], 0)
            other = root/'other.step'
            wrong = _cut(_prism(0, 0, 0, 70, 32, 6), _bore(-24, 0, 3, 7),
                         _bore(0, 0, 4, 7), _bore(23, 0, 3, 7))
            write_step(wrong, other)
            with self.assertRaisesRegex(ValueError, 'incompatible'):
                step_export.convert(part, root/'misplaced.step', place_like=other)
            self.assertFalse(out['history_exported'])
            self.assertFalse(out['native_edit_verified'])
            self.assertEqual(src.read_bytes(), original)
            with self.assertRaisesRegex(ValueError, 'unused'):
                step_export.convert(part, result)
            changed = root/'edit.CATPart'
            editor.edit_file(part, 'hole2.diameter', 9, changed)
            edit = root/'edited.step'
            out = step_export.convert(changed, edit, place_like=src)
            self.assertFalse(out['step']['placement_reference_checked'])
            expected = _cut(drilled(), _bore(0, 0, 4.5, 7))
            actual = step_frame.transform(step_import.read_solid(edit), pose.Inverted())
            self.assertEqual(step_import._residual(expected, actual)+step_import._residual(actual, expected), 0)

    def test_circle_baseline_changes_history_and_keeps_geometry(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = ROOT/'examples/native/K5_13.CATPart'
            neutral, rebuilt = root/'circle.step', root/'rebuilt.CATPart'
            step_export.convert(src, neutral)
            report = step_import.convert(neutral, rebuilt)
            self.assertFalse(report['native_edit_verified'])
            self.assertEqual(editor.inspect_file(src)['editable_mm']['pocket.radius'], 15)
            self.assertEqual(report['editable_mm']['pocket.diameter'], 30)
            self.assertEqual(generator.reopen(src).geometry(), generator.reopen(rebuilt).geometry())
            self.assertNotEqual(src.read_bytes(), rebuilt.read_bytes())
            altered, result = root/'r18.CATPart', root/'r18.step'
            editor.edit_file(rebuilt, 'pocket.diameter', 36, altered)
            out = step_export.convert(altered, result)
            self.assertAlmostEqual(out['step']['volume_mm3'], 179200-3240*pi, delta=1e-6)
            self.assertEqual(step_import.read(result)[0].geometry()['pocket'], (18, 10))

    def test_reject_incomplete_transfer_and_wrong_export_before_publish(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            src = ROOT/'examples/native/K5_13.CATPart'
            unrelated, out = root/'other.step', root/'out.step'
            write_step(drilled(), unrelated)
            with self.assertRaisesRegex(ValueError, 'incompatible'):
                step_export.convert(src, out, place_like=unrelated)
            with patch.object(step_export, '_write', return_value=unrelated.read_bytes()), self.assertRaises(ValueError):
                step_export.convert(src, out)
            self.assertFalse(out.exists())
            # Unresolved reference outside the transferred geometry still invalidates the exchange.
            damaged = unrelated.read_bytes().replace(b'ENDSEC;\nEND-ISO-', b"#900000=PRODUCT_DEFINITION_CONTEXT('x',#900001,'y');\nENDSEC;\nEND-ISO-")
            self.assertNotEqual(damaged, unrelated.read_bytes())
            with self.assertRaisesRegex(ValueError, 'model or transfer'):
                step_import._load_step(damaged)

    def test_directory_keeps_refusals_and_hides_filenames(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/'private.stp').write_bytes(b'broken')
            write_step(_prism(40, 0, 1, 70, 22, 9), root/'box.STEP')
            report = exchange178.survey(root)
            self.assertEqual(report['inputs'], 2)
            self.assertEqual(report['complete'], 1)
            self.assertEqual(report['refused'], {'import/other': 1})
            self.assertEqual(report['edits'], {'pad.height': 1})
            self.assertNotIn('private', json.dumps(report, allow_nan=False))
            self.assertEqual(len(list(root.iterdir())), 2)
