"""H-154 and H-155. The native and public measurements are recorded. They are repeated only where the
local inputs are present: CATRE_RETURN2 for the saves of the second native session."""
import json
import os
from pathlib import Path
from unittest import SkipTest, TestCase, main

from tools import group155, reach154

ROOT = Path(__file__).resolve().parents[1]
PLATE = ROOT/'examples/native/K5_13.CATPart'
BLOCK = ROOT/'examples/ladder/L1_block.CATPart'


class ReachTests(TestCase):
    def test_every_set_scalar_of_the_plate(self):
        found = reach154.survey_part(PLATE.read_bytes(), sample=99)
        self.assertEqual((found['readable'], found['release'], found['objects']), (True, 'R21', 79))
        # Nine scalars. Six hold no number. Radius, depth and height are found, reach the part and can be written.
        self.assertEqual((found['scalars'], found['unset'], found['located'], found['reaches_part'], found['written']),
                         (9, 6, 3, 3, 3))
        self.assertEqual(found['refusals'], {})

    def test_the_reader_does_not_depend_on_the_kind_of_field_head(self):
        # R19 writes 12 and 52 where R21 writes 14 and 54. Changing every 14 and 54 head of the plate into
        # the R19 form stops the strict reader and leaves this one with the same objects.
        from tools import di54, pending149
        part = pending149.Part(PLATE.read_bytes())
        spec = bytearray(part.spec)
        changed = 0
        for row in part.rows.values():
            at = row.link+6
            if spec[at] in (0x14, 0x54):
                spec[at] -= 2
                changed += 1
        self.assertGreater(changed, 60)
        rows, words = pending149.objects(bytes(spec))
        self.assertEqual(list(rows), list(part.rows))
        with self.assertRaises(ValueError):
            di54.graph(bytes(spec))

    def test_a_file_that_is_no_part_is_a_result_not_an_error(self):
        for raw in (b'', b'V5_CFV2'+bytes(200), b'not a part'):
            self.assertFalse(reach154.survey_part(raw)['readable'])

    def test_a_pending_part_is_not_written_again(self):
        from tools import pending149
        part = pending149.Part(PLATE.read_bytes())
        radius, = part.find('LENGTH', 'Radius', 15.0)
        made = pending149.apply(PLATE.read_bytes(), {radius: 18.0})
        found = reach154.survey_part(made, sample=99)
        self.assertTrue(found['pending_already'])
        self.assertEqual(found['tried'], 0)

    def test_the_record(self):
        record = json.loads(reach154.RECORD.read_text(encoding='ascii'))
        second = record['second_native_set']
        self.assertEqual((second['pairs'], second['prediction_exact'], second['not_exact']), (32, 32, []))
        native = record['native_parts']
        self.assertEqual(native['scalars'], native['unset']+native['located'])
        self.assertEqual((native['located'], native['reaches_part'], native['written_and_self_checked']), (455, 379, 379))
        self.assertEqual(native['refusals'], {'nothing depends on it': 76})
        public = record['public_parts']
        # Objects are read in 903 of the public parts, R19 to R32. Before the tolerant reader it was 85.
        self.assertEqual((public['parts'], public['readable'], public['before_the_tolerant_reader']['readable']),
                         (1256, 903, 85))
        self.assertEqual(sorted(public['by_release']), ['R19', 'R20', 'R21', 'R23', 'R24', 'R25', 'R26', 'R28', 'R32'])
        # A mark is written only where the product node reads: R21.
        self.assertEqual({k for k, v in public['by_release'].items() if v['product_node']}, {'R21'})
        self.assertEqual((public['product_node_read'], public['tried'], public['written_and_self_checked']),
                         (105, 151, 145))
        self.assertIs(record['catia_tested'], False)


class GroupTests(TestCase):
    def test_a_feature_is_one_appended_group_with_a_small_interface(self):
        base = BLOCK.read_bytes()
        for name, size in (('examples/ladder/L2_through.CATPart', 23), ('examples/native/K5_13.CATPart', 27)):
            found = group155.interface(base, (ROOT/name).read_bytes())
            self.assertEqual((found['comparable'], found['base_objects'], found['group_objects'],
                              found['appended_as_one_group']), (True, 52, size, True), name)
            self.assertEqual(found['group_refers_to_earlier'],
                             {'SketchSupport.GenerElts -> GSMPlane': 1, 'Pocket.ResultIN -> Solid': 1})
            # The generated body is a MechanicalTool. It names the new feature in more places than the
            # HybridBody of a part that CATIA built, where two references lead into the group.
            self.assertEqual(found['earlier_refer_to_group'].get('MechanicalPart.CurrentFeature -> Pocket'), 1)
            self.assertLessEqual(sum(found['earlier_refer_to_group'].values()), 5)

    def test_the_same_part_has_no_group(self):
        found = group155.interface(BLOCK.read_bytes(), BLOCK.read_bytes())
        self.assertEqual((found['group_objects'], found['earlier_objects_of_other_shape']), (0, {}))

    def test_the_record(self):
        cases = json.loads(group155.RECORD.read_text(encoding='ascii'))['cases']
        one = {k for k, v in cases.items() if v.get('appended_as_one_group')}
        self.assertEqual(len(one), 23)
        for key in one:
            row = cases[key]
            # What leads out of the group: the result before it and one support. Never more than five.
            self.assertLessEqual(sum(row['group_refers_to_earlier'].values()), 5, key)
            self.assertIn('HybridBody', row['earlier_objects_of_other_shape'] if key != 'formula' else {'HybridBody': 1})
        self.assertEqual(cases['mirror']['group_objects'], 2)
        self.assertEqual(cases['fillet']['group_refers_to_earlier'],
                         {'EdgeFillet.ResultIN -> Solid': 1, 'FeatureRSUR.Support -> Solid': 1})


class LocalTests(TestCase):
    def test_native_measurements_reproduce(self):
        folder = os.environ.get('CATRE_RETURN2')
        if not folder or not Path(folder).is_dir():
            raise SkipTest('CATRE_RETURN2 is not set')
        self.assertEqual(json.loads(json.dumps(group155.harvest(folder))),
                         json.loads(group155.RECORD.read_text(encoding='ascii'))['cases'])


if __name__ == '__main__':
    main()
