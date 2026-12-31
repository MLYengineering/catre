"""H-178-step. Real byte counterexamples in synthetic generated parts only."""
from importlib.util import find_spec
import json
from unittest import TestCase, skipUnless

from catre import generator, universal
from catre.check_document import read_regions
from catre.structure_check import check


def example(name):
    return (universal.ROOT / universal.TEMPLATES[name]).read_bytes()


class Bindings(TestCase):
    def reject(self, raw, offset, before, after, reason):
        at = read_regions(raw)[16].offset + offset
        self.assertEqual(raw[at:at+len(before)], before)
        self.assertEqual(len(after), len(before))
        with self.assertRaisesRegex(ValueError, reason):
            check(raw[:at] + after + raw[at+len(before):])

    def test_examples(self):
        for name in universal.TEMPLATES:
            with self.subTest(name=name):
                report = check(example(name))
                self.assertEqual(report['rows_expected'], report['rows_checked'])
                self.assertEqual(report['skipped_rows'] + report['opaque_rows'], 0)
                self.assertFalse(report['native_edit_verified'])
                self.assertEqual(json.loads(json.dumps(report)), report)

    def test_broken_count_frame_and_short_opaque_row(self):
        raw = example('K5.13')
        self.reject(raw, 1861, b'\xd0', b'\xcf', 'object count')
        self.reject(raw, 1875, b'\x7c', b'\0', 'incomplete')
        self.reject(raw, 13309, b'\x81', b'\x82', 'incomplete')
        self.reject(raw, 1874, bytes.fromhex('00 7c 06 32 00 00 00 01'),
                    bytes.fromhex('03 34 34 ea 01 00 00 00'), 'opaque')

    def test_wrong_predecessor(self):
        # Pocket 60 points to itself. Hole 101 skips Hole 64 and points to Pad 25.
        self.reject(example('K5.13'), 12768, b'\x84', b'\x83', 'Pocket')
        self.reject(example('K5.13'), 12807, b'\x9a', b'\xbd', 'ResultIN')
        self.reject(example('K18'), 18951, b'\xc1', b'\x9a', 'ResultIN')

    def test_up_to_date_reference_uses_the_learned_direction(self):
        raw = example('K5.13')
        self.assertEqual(check(raw)['h176_references_checked'], 12)
        # Same synchronized operand and same target, but marked as an output.
        self.reject(raw, 9197, b'\xd4', b'\xd8', 'R21 reference encoding mismatch for Pocket.ResultIN')

    def test_wrong_owner_roster_or_length(self):
        raw = example('K18')
        # Substitute the spare limit for the active limit, then just its length.
        self.reject(raw, 18025, b'\xc3', b'\xbd', 'HoleLimit')
        self.reject(raw, 17982, b'\xc3', b'\xbd', 'HoleLimit')
        self.reject(raw, 18075, b'\xc5', b'\xbf', 'LENGTH')

    @skipUnless(find_spec('scipy'), 'requires the triangulator')
    def test_same_kind_other_holes_limit(self):
        from tools.repeat158 import UID
        plan = (generator.pad(180, 110, 20).rectangular_pocket(52, 32, 6)
                .blind_hole(-56, 24, 8, 9, number=1).blind_hole(53, -23, 12, 10, number=2)
                .floor_hole(10, 4, 10, number=3))
        raw, _ = plan.build(identity=UID)
        report = check(raw)
        self.assertEqual(report['operations'], ['Pad', 'Pocket', 'Hole', 'Hole', 'Hole'])
        self.assertEqual(report['rows_checked'], 215)
        self.assertEqual(report['owned_hole_limits'], 3)
        self.assertEqual(report['ownerless_hole_limits'], 3)
        self.assertEqual(report['h176_core_rows'], 20)
        self.assertEqual(report['h176_missing_fields']['HoleLimit.NewLength'], 3)
        self.assertEqual(report['h176_observations'], 19)
        self.assertEqual(report['h176_distinct_rows'], 7)
        # H-175 control. Hole 106 selects 149 (owned by Hole 147) in place of 108.
        self.reject(raw, 32456, b'\x6c', b'\x95', 'HoleLimit')
