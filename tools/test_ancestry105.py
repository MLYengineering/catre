"""Regression cases for aligned XY circular wall ancestry."""
import json
import os
from pathlib import Path
import unittest

from tools.ancestry105 import errors, report


class AncestryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = report()
        path = Path(__file__).resolve().parents[1] / 'state' / 'h105.json'
        cls.expected = json.loads(path.read_text())

    def test_synthetic_halves(self):
        for name, result in self.demo.items():
            with self.subTest(name=name):
                self.assertEqual(len(result['rows']), 2)
                self.assertEqual(result['center_radius'], 0)
                self.assertEqual(result['with_start'], 1)
                self.assertEqual(json.loads(json.dumps(result)), self.expected[name])

    def test_common_change_is_invisible_to_local_comparison(self):
        row = self.demo['K5_11.CATPart']['rows'][0]
        changed = (row['wall'][0] + 1, *row['wall'][1:])
        self.assertEqual(errors([dict(row, wall=changed)], 4), [row['cell']])
        self.assertEqual(errors([dict(row, wall=changed, arc=changed)], 4), [])

    @unittest.skipUnless(os.getenv('CATRE_DEV48'), 'supply H-092 revisions')
    def test_revision_pair(self):
        results = report(Path(os.environ['CATRE_DEV48']))
        for key in ('v1', 'v2'):
            record = results[key]
            self.assertEqual(len(record['rows']), 12)
            self.assertEqual(record['swaps'], 66)
            self.assertEqual(record['center_radius'], 60)
            self.assertEqual(record['with_start'], 66)
        self.assertEqual(json.loads(json.dumps(results)), self.expected)
