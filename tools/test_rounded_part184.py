"""One real-size riser and a second, asymmetric design. No external files required."""
from dataclasses import replace
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, machining, rounded_part, rounded_step, step_export, step_import
from catre.check_document import read_regions
from catre.product import Identity
from catre.section_profile import Corner
from tools import k24, riser180
from tools.test_section_solid181 import block


UID = Identity(1600000000, 7211)


@skipUnless(find_spec('scipy'), 'display triangulation needs SciPy')
class Riser(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = block(radius=2.)
        cls.raw, cls.report = rounded_part.build(cls.plan, identity=UID)

    def test_driver_order_and_reversal(self):
        before = editor.inspect(self.raw)
        values = before['editable_mm']
        self.assertEqual(len(values), 17)
        self.assertFalse(before['tangent_constraint_verified'])
        self.assertFalse(before['native_edit_verified'])
        self.assertEqual(self.report['history']['face_counts'], (10, 12, 14, 16, 18))
        changes = {'round1.radius': 2.5, 'bore1.diameter': 3.5}
        edited = editor.edit_many(self.raw, changes, expected_sha256=before['sha256'])
        after, report = rounded_part.inspect(edited)
        self.assertEqual(report['editable_mm'], {**values, **changes})
        self.assertEqual([b.center for b in after.bores], [b.center for b in self.plan.bores])
        self.assertNotEqual(read_regions(edited)[2].name, read_regions(self.raw)[2].name)
        with self.assertRaisesRegex(ValueError, 'revision'):
            editor.edit(edited, 'pad.height', 7., expected_sha256=before['sha256'])
        restored, _ = editor._regenerate(edited, [(key, values[key]) for key in changes], uid=UID)
        self.assertEqual(restored, self.raw)

    def test_same_volume_other_corner_cannot_supply_a_stream(self):
        left = read_regions(editor.edit(self.raw, 'round1.radius', 2.5))
        right = read_regions(editor.edit(self.raw, 'round3.radius', 2.5))
        for index in (16, 20, 36):
            with self.subTest(index=index):
                mixed = k24.assemble(left, {index: right[index].payload})
                with self.assertRaises(ValueError):
                    editor.inspect(mixed)

    def test_refuse_unsupported_edits_and_inputs(self):
        for key, value in (('round4.radius', 40.), ('round2.radius', 0.),
                           ('bore1.offset_x', 18.), ('bore1.offset_y', -12.), ('round5.radius', 1.)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                editor.edit(self.raw, key, value)
        for plan in (None, block(0), replace(self.plan, bores=self.plan.bores*2),
                     replace(self.plan, section=self.plan.section[:3])):
            with self.assertRaises(ValueError):
                rounded_part.build(plan)

    def test_asymmetric_stock_and_bores_keep_their_order(self):
        outline = tuple(Corner((x, y), r) for x, y, r in (
            (-28.5, -19., 1.), (28.5, -19., 3.), (28.5, 19., 4.), (-28.5, 19., 5.)))
        bores = tuple(machining.Bore(2, (x, y), d) for x, y, d in (
            (4., -7., 5.), (-15., 12., 6.), (21., 8., 3.), (-11., -12., 4.)))
        for n in range(1, 5):
            plan = replace(self.plan, length=8., section=outline, bores=bores[:n])
            raw, info = rounded_part.build(plan, identity=UID)
            self.assertEqual(info['history']['face_counts'], tuple(range(10, 11+2*n, 2)))
            self.assertEqual(rounded_part.inspect(raw)[0].bores, bores[:n])
        reverse = replace(plan, section=outline[::-1])
        self.assertEqual(rounded_part.build(reverse, identity=UID)[0], raw)
        if find_spec('OCP'):
            machining.compare(plan.local(), rounded_step.stored_solid(raw, info))

    @skipUnless(find_spec('OCP'), 'STEP exchange needs Open CASCADE')
    def test_two_edits_return_to_step_and_back(self):
        with TemporaryDirectory() as folder:
            source, original, changed, exported, returned = (
                Path(folder, name) for name in ('input.step', 'a.CATPart', 'b.CATPart', 'out.step', 'c.CATPart'))
            source.write_bytes(step_export._write(riser180.control(2.)))
            with self.assertRaises(ValueError):
                step_import.convert(source, original, rounded=True, normalize=True)
            self.assertFalse(original.exists())
            step_import.convert(source, original, rounded=True)
            left = editor.edit(original.read_bytes(), 'round1.radius', 2.5)
            changed.write_bytes(editor.edit(left, 'bore1.diameter', 3.5))
            result = step_export.convert(changed, exported, place_like=source)
            self.assertEqual(result['step']['symmetric_difference_mm3'], 0.)
            self.assertAlmostEqual(result['step']['volume_mm3'], 6090.209744, places=5)
            self.assertFalse(result['history_exported'])
            step_import.convert(exported, returned, rounded=True)
            self.assertEqual(editor.inspect_file(changed)['editable_mm'],
                             editor.inspect_file(returned)['editable_mm'])
            shifted = editor.edit(changed.read_bytes(), 'bore1.offset_x', 9.)
            with self.assertRaisesRegex(ValueError, 'placement reference'):
                rounded_step.export(shifted, source)
            with self.assertRaises(ValueError):
                step_import.convert(exported, returned, rounded=True)
