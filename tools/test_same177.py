"""H-177: a made part against the part that holds the same design. Shipped parts stand in for native ones."""
import json
from pathlib import Path
from unittest import TestCase, main

from tools import graft172, same177

ROOT = Path(__file__).resolve().parents[1]
HOLED = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
POCKET = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECT = (ROOT/'examples/native/K5_7.CATPart').read_bytes()


class SameTests(TestCase):
    def test_a_part_equals_itself_and_its_sibling_in_structure(self):
        spec = same177.spec_of(POCKET)
        found = same177.compare(spec, spec)
        self.assertEqual((found['matched'], found['only_made'], found['only_native'], sum(found['structure'].values()),
                          sum(found['values'].values())), (79, 0, 0, 0, 0))
        sibling = same177.spec_of((ROOT/'examples/native/K5_12.CATPart').read_bytes())
        found = same177.compare(sibling, spec)
        self.assertEqual((found['matched'], sum(found['structure'].values())), (79, 0))

    def test_a_feature_from_a_made_part_gives_the_same_part(self):
        # The pocket taken from the original, and taken from a part it was already moved into.
        first, moved = same177.one(HOLED, POCKET)
        self.assertEqual(moved, ['Pocket_Circle'])
        second, _ = graft172.transplant(HOLED, first, 'Pocket_Circle')
        found = same177.compare(same177.spec_of(second), same177.spec_of(first))
        self.assertEqual((found['matched'], found['only_made'], found['only_native']), (114, 0, 0))
        self.assertEqual((dict(found['structure']), dict(found['values'])), ({}, {}))
        marks = same177.marks(same177.spec_of(second), same177.spec_of(first))
        self.assertEqual(marks['objects CATIA marked'], marks['of them marked here'])
        self.assertEqual(marks['references CATIA opened'], marks['of them open here'])

    def test_a_difference_is_named(self):
        first, _ = same177.one(HOLED, POCKET)
        other, _ = graft172.transplant(HOLED, RECT, 'Pocket_Rect')
        found = same177.compare(same177.spec_of(other), same177.spec_of(first))
        self.assertTrue(found['only_made'] and found['only_native'])
        # A link that leads elsewhere is one difference at that object.
        wrong = bytearray(same177.spec_of(first))
        doc = graft172.Doc(bytes(wrong))
        pocket = doc.find('Pocket_Circle')
        a, b = doc.links[pocket]['spans']['ResultIN']
        token, = [t for t in doc.rows[doc.index[pocket]][3] if a <= t.start < b and t.kind == 'serial']
        self.assertEqual(token.end-token.start, 1)
        wrong[token.start] = 0x81+doc.find('Pad_Block')
        found = same177.compare(bytes(wrong), same177.spec_of(first))
        self.assertEqual(dict(found['structure']), {('Pocket', 'link ResultIN'): 1})


class RecordTests(TestCase):
    def test_the_record(self):
        record = json.loads(same177.RECORD.read_text(encoding='ascii'))
        total = record['against_what_catia_wrote']
        self.assertEqual((total['designs'], total['objects_matched'], total['objects_only_in_one'], total['pass_every_check']),
                         (16, 1286, 0, 16))
        self.assertEqual(total['objects_that_differ_in_structure'], 11)
        self.assertEqual({d['kind'] for d in total['differences']}, {'DefaultValuesBag', 'GSMPlane'})
        marks = record['against_catias_pending_saves']
        self.assertEqual((marks['objects CATIA marked'], marks['of them marked here']), (462, 460))
        self.assertEqual(record['defects_found_and_fixed'][0]['check'], 'no_result_is_taken_twice')


if __name__ == '__main__':
    main()
