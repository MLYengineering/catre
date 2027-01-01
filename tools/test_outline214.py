"""Serialized outline constraints. No source CAD files or CATIA needed."""
from dataclasses import replace
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import editor, rounded_part, step_import
from catre.check_document import read_regions
from catre.construct import scalar
from catre.links import vector
from tools import k24, outline214, tangent185
from tools.test_riser200 import UID, block, outline_ranks


@skipUnless(find_spec('scipy'), 'display triangulation needs SciPy')
class Outline(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = block(radius=2.)
        cls.raw, cls.info = rounded_part.build(cls.plan, identity=UID, constrain_outline=True)

    def test_actual_rows_and_synchronized_inputs(self):
        old, _ = rounded_part.build(self.plan, identity=UID, tangencies=True)
        self.assertEqual(sha256(old).hexdigest(),
                         '83ba572fa800f62a00f7eca49f1be20d828ea909de1b8d281c9fdadcf7bf32ef')
        before, after = map(outline214.audit, (old, self.raw))
        self.assertEqual((before['outline']['free'], after['outline']['free']), (8, 0))
        self.assertEqual((before['members'], after['members']), (20, 28))
        self.assertEqual(after['fitting'], after['total'])
        self.assertEqual(after['total'], 36)
        self.assertEqual(after['verified_inputs'], before['verified_inputs']+4)
        self.assertEqual(after['zero_target_owners'], before['zero_target_owners'])
        self.assertEqual(after['exceptions'], before['exceptions'])
        self.assertEqual(len(editor.inspect(self.raw)['editable_mm']), 19)
        self.assertFalse(self.info['native_edit_verified'])
        self.assertNotIn('pad.width', editor.inspect(old)['editable_mm'])

    def test_square_with_two_widths_still_fits(self):
        square = editor.edit(self.raw, 'pad.length', 36.3)
        broken = outline214.duplicate_width(square)
        self.assertEqual(sum(a != b for a, b in zip(square, broken, strict=True)), 4)
        before, after = map(outline214.audit, (square, broken))
        self.assertEqual((before['outline']['rank'], after['outline']['rank']), (60, 59))
        self.assertEqual(after['fitting'], after['total'])
        self.assertEqual(after['members'], before['members'])
        self.assertEqual(outline_ranks(square)[-2:], [24, 23])
        with self.assertRaisesRegex(ValueError, 'outline distance targets'):
            rounded_part.inspect(broken)
        with self.assertRaises(ValueError):
            editor.edit(broken, 'pad.length', 31.)

    def test_reject_stale_anchor_duplicate_side_and_inactive_relation(self):
        doc = tangent185.specification(self.raw)
        def reject(data, message):
            with self.assertRaisesRegex(ValueError, message):
                rounded_part.inspect(k24.assemble(read_regions(self.raw), {16: bytes(data)}))

        data = bytearray(doc.spec)
        pos = doc.objects[105]['value_at']
        self.assertEqual(data[pos:pos+9], scalar(18.15))
        data[pos:pos+9] = scalar(18.)
        reject(data, 'outline distance values')
        data = bytearray(doc.spec)
        for field in ('elts', 'blocs'):
            a, b = doc.links[99]['spans'][field]
            self.assertEqual(data[a:b], vector(53, 20))
            data[a:b] = vector(21, 20)
        reject(data, 'outline direction targets')
        data = bytearray(doc.spec)
        active, = [f for f in doc.objects[102]['fields'] if f['name'] == 'activity_boolean']
        pos = active['marker_at']+4
        self.assertEqual(data[pos], 0x82)
        data[pos] = 0x81
        reject(data, 'activity_boolean')

    def test_resize_rotated_start_and_unequal_rounds(self):
        corners = tuple(replace(c, radius=r) for c, r in zip(self.plan.section, (2., 1.5, 2.7, 2.2)))
        for i in range(4):
            with self.subTest(start=i):
                plan = replace(self.plan, section=corners[i:]+corners[:i], bores=self.plan.bores[:i+1])
                raw, _ = rounded_part.build(plan, identity=UID, constrain_outline=True)
                changed = editor.edit_many(raw, {'pad.width': 39.73, 'pad.length': 33.33})
                updated, info = rounded_part.inspect(changed)
                self.assertEqual(updated.bores, plan.bores)
                # indexed_ring starts at the least XY corner. A radius must
                # follow its physical quadrant when the input list rotates.
                def by_corner(section):
                    return {(c.xy[0] > 0, c.xy[1] > 0): c.radius for c in section}

                self.assertEqual(by_corner(updated.section), by_corner(plan.section))
                self.assertEqual(info['profile']['outline_constraints'],
                                 dict(width_mm=39.73, height_mm=33.33, left_mm=19.865,
                                      bottom_mm=16.665, directions=4))
                self.assertEqual(outline214.audit(changed)['outline']['free'], 0)

    def test_refuse_crossing_a_hole_and_invalid_options(self):
        with self.assertRaises(ValueError):
            editor.edit(self.raw, 'pad.width', 20.)
        with self.assertRaisesRegex(ValueError, 'boolean outline'):
            rounded_part.build(self.plan, constrain_outline=1)
        with TemporaryDirectory() as folder:
            out = Path(folder)/'bad.CATPart'
            with self.assertRaisesRegex(ValueError, 'rounded import'):
                step_import.convert(Path(folder)/'missing.step', out, constrain_outline=True)
            self.assertFalse(out.exists())

    @skipUnless(find_spec('OCP'), 'separate fillet and STEP checks need Open CASCADE')
    def test_five_states_and_step(self):
        result = outline214.check()
        self.assertEqual(len(result['states']), 5)
        self.assertEqual(result['step_dimensions'], 19)
        for case in result['states'].values():
            self.assertLessEqual(case['symmetric_difference_mm3'], 1e-6)
            self.assertEqual(case['audit']['outline']['rank'], 60)
