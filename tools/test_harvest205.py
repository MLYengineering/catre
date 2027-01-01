"""Public R21 report and synthetic negative controls for H-205."""
from collections import Counter
import json
import unittest

from tools import harvest205 as audit


class Harvest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.obs = audit.session2.parse_report(
            (audit.SESSION / 'session2_report.txt').read_text(encoding='ascii'))
        cls.marks = json.loads((audit.SESSION / 'pending_marks.json').read_text())['twin_pad']
        cls.case = json.loads((audit.ROOT / 'state/h149.json').read_text())[
            'native_harvest']['cases']['twin_pad']

    def twin(self, **edits):
        return audit.trace(self.obs | edits, 'twin_pad', self.marks, self.case)

    def test_published_counts(self):
        report = audit.measure()
        self.assertEqual(report, json.loads((audit.ROOT / 'state/h205.json').read_text()))
        self.assertEqual(report['fixed_width'], 22)
        self.assertEqual(report['output_count_exceptions'], ['boolean_add', 'boolean_remove'])
        self.assertEqual(report['header_count_matches'], 0)
        rows = list(report['cases'].values())
        self.assertEqual(len(rows), 28)
        self.assertEqual(sum(len(r['pending_stale']) for r in rows), 30)
        self.assertTrue(all(r['updated_current'] and r['reopened_current'] for r in rows))
        self.assertTrue(all(r['built_to_pending'] == r['updated_to_reopened']
                            == 'indistinguishable' for r in rows))
        self.assertEqual(Counter(r['pending_to_updated'] for r in rows),
                         dict(volume=25, centroid_only=1, indistinguishable=2))

    def test_missing_action_or_observation(self):
        for key in ('updated.cog', 'pending.saved', 'updated.saved', 'reopen',
                    'reopened.shape2.up_to_date', 'updated.volume', 'update'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.twin(**{'h_twin_pad.'+key: 'unreadable'})

    def test_same_count_different_shape(self):
        for name in ('Pad_Block', 'Other'):
            with self.assertRaises(ValueError):
                self.twin(**{'h_twin_pad.reopened.shape2.name': name})

    def test_later_success_does_not_replace_update(self):
        row = self.twin(**{'h_twin_pad.updated.shape2.up_to_date': 'false',
                          'h_twin_pad.updated.volume': self.obs['h_twin_pad.pending.volume']})
        self.assertFalse(row['updated_current'])
        self.assertTrue(row['reopened_current'])
        self.assertEqual(row['updated_to_reopened'], 'volume')

    def test_role_of_signed_centroid(self):
        self.assertEqual(audit.displacement(self.obs), [20, 10, 0])
        key = 'h_hole_moved.updated.cog'
        x, y, z = self.obs[key].split()
        self.assertEqual(audit.displacement(self.obs | {key: f'{y} {x} {z}'}), [10, 20, 0])

    def test_two_outputs_one_main_body_shape(self):
        controls = audit.plates(self.obs)
        marked, number = controls['A6_pending'], controls['A7_number_only']
        self.assertEqual(marked['opened']['stale'], ['pocket', 'sketch'])
        self.assertEqual(number['opened']['stale'], [])
        self.assertEqual(marked['updated']['radius_mm'], 18)
        self.assertEqual(number['updated']['radius_mm'], 15)
        self.assertEqual({kind for kind, field in marked['outputs'].items()
                          if field['marker'] == 'c8' and number['outputs'][kind]['marker'] == 'd8'},
                         {'MechanicalTool', 'Pocket'})

    def test_misclassified_flip(self):
        flips = self.marks['flips'] | {'d8>c8': 1}
        with self.assertRaises(ValueError):
            audit.trace(self.obs, 'twin_pad', self.marks | {'flips': flips}, self.case)


if __name__ == '__main__':
    unittest.main()
