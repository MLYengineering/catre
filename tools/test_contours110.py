"""Cross-check the stored circle sets and expose the within-sketch blind spot."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from tools import contours110 as c


class CoverageTests(unittest.TestCase):
    def test_examples(self):
        for name, result in c.report().items():
            cut, = result['cuts']
            self.assertEqual(cut['spec'], [(0, 0, 15)], name)
            self.assertEqual(cut['spec'], cut['result'])

    def test_missing_and_duplicate(self):
        raw = (c.NATIVE/'K5_9.CATPart').read_bytes()
        cut, = c.inspect(raw)
        for malformed in ([], [cut, cut]):
            with patch.object(c, 'inspect', return_value=malformed):
                with self.assertRaisesRegex(ValueError, 'pocket coverage'):
                    c.compare(raw)

    def test_equal_volume_distinct_centroids(self):
        left, right, both = map(c.prediction, ([-15], [15], [-15, 15]))
        self.assertEqual(left[0], right[0])
        self.assertAlmostEqual(left[1], 0.04841060)
        self.assertEqual(right[1], -left[1])
        self.assertEqual(both[1], 0)
        self.assertAlmostEqual(375000-both[0], 2*(375000-left[0]))

    @unittest.skipUnless(os.getenv('CATRE_DEV48'), 'supply H-092 revisions')
    def test_center_swaps(self):
        report = c.report(Path(os.environ['CATRE_DEV48']))
        for key in ('v1', 'v2'):
            cross, within = report[key]['controls']
            self.assertTrue(cross['global_equal'] and within['global_equal'])
            self.assertEqual(cross['mismatched_operations'], [106, 130])
            self.assertEqual(within['mismatched_operations'], [])
        snapshot = Path(__file__).resolve().parents[1]/'state/h110.json'
        self.assertEqual(json.loads(json.dumps(report)), json.loads(snapshot.read_text()))
