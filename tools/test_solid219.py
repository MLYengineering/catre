"""Offline controls. All edits are confined to in-memory reader objects."""
from pathlib import Path
import unittest

from tools import faces215, solid219 as s


RAW = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


class FirstPad(unittest.TestCase):
    def setUp(self):
        self.x = s.Part(RAW)
        self.index = s.index(self.x)
        self.history = s.unbuilt193.history(s.dev209.stream(RAW, 'CATMFBRP'))
        self.volume = self.x.stage(25)['faces'][0]['path'][1]

    def read(self):
        return s.examine(self.x, 25, self.index, self.history)

    def hide(self, remove_root=False):
        self.x.part.results_of[26].clear()
        self.history.pop(26)
        if remove_root:
            self.x.past['results'].pop(54)
            self.x.records.pop(354)
            self.index = s.index(self.x)

    def test_control(self):
        row = s.trace(RAW, 25)
        self.assertEqual(row['solid']['result'], 54)
        obs = row['observation']
        self.assertTrue(obs['distinct'] and obs['same_below'])
        self.assertEqual((obs['roots'], obs['volumes'], obs['cells']), (2, 1, 6))

    def test_index_alone_cannot_hide_a_result(self):
        self.x.part.results_of[26].clear()
        with self.assertRaisesRegex(faces215.Open, 'scope_presence'):
            self.read()

    def test_unreported_second_root_refuses_candidate(self):
        self.hide()
        self.x.past['results'].pop(54)
        row = self.read()
        self.assertEqual(row['roots'], 2)
        self.assertFalse(row['candidate'])

    def test_only_one_group_preserves_missing_result(self):
        self.hide(True)
        self.assertTrue(self.read()['candidate'])
        self.assertEqual(self.x.trace(25)['output'], {'open': 'no_result'})
        self.history = None
        self.assertFalse(self.read()['candidate'])

    def test_second_claim_to_the_single_root(self):
        self.hide(True)
        self.x.tags[80] = self.x.tags[47]
        self.assertFalse(self.read()['candidate'])

    def test_stale_or_wrong_id(self):
        self.hide(True)
        obj = self.x.part.rows[25][0]
        obj['flag'] |= 4
        self.assertFalse(self.read()['candidate'])
        obj['flag'] &= ~4
        out, = [f for f in obj['fields'] if f['name'] == 'ResultOUT']
        out['operand'] += 1
        self.assertFalse(self.read()['candidate'])

    def test_predecessor_cannot_be_ignored(self):
        self.x.part.rows[25][1]['links']['ResultIN'] = (60, 'ResultOUT')
        with self.assertRaisesRegex(faces215.Open, 'not_initial'):
            self.read()

    def test_wrong_report_body(self):
        self.history[26][0]['body'] += 1
        with self.assertRaisesRegex(faces215.Open, 'scope_difference'):
            self.read()

    def test_equal_counts_and_faces_wrong_volume(self):
        a, b = self.x.stage(25), self.x.output(25)
        self.assertEqual(s.signature(a), s.signature(b))
        path = b['faces'][0]['path']
        b['faces'][0]['path'] = (path[0], 0, *path[2:])
        self.assertEqual(faces215.face_ids(a), faces215.face_ids(b))
        self.assertNotEqual(s.signature(a), s.signature(b))

    def test_older_group_refuses_truncated_count(self):
        self.x.family = 'E5'
        self.x.cgm = bytes([129, 131, 130, 131, 132])
        self.x.records = {1: faces215.Record(0x1f4, 0, 0, 2), 2: faces215.Record(0x1f4, 2, 2, 5)}
        self.assertEqual(s.index(self.x), {3: {1, 2}, 4: {2}})
        self.x.cgm = self.x.cgm[:-1]
        with self.assertRaisesRegex(faces215.Open, 'group_count'):
            s.index(self.x)

    def test_compare_fields_by_name_and_order(self):
        other = s.Part(RAW)
        other.part.rows[25][0]['fields'].reverse()
        pair = s.describe_pair(self.x, other, 25)
        self.assertTrue(pair['same_named_fields'])
        self.assertFalse(pair['same_order'])
        self.assertTrue(pair['same_relative_members'])

    def test_additional_group_is_not_the_output(self):
        self.index[self.volume].add(9000)
        row = self.read()
        self.assertEqual(row['roots'], 3)
        self.assertTrue(row['same_below'])
        self.assertFalse(row['missing'])
