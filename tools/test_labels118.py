"""Offline R21 mixed-slot controls."""
import json
import os
from pathlib import Path
import unittest

from tools import labels118 as h


class LabelTests(unittest.TestCase):
    def test_compensating_arc_swap(self):
        rows = [dict(ea=137, rank=4, cell=156, parent=154, label=2),
                dict(ea=138, rank=2, cell=154, parent=156, label=4)]
        labels = {r['cell']: r['label'] for r in rows}
        self.assertTrue(all(labels[r['parent']] == r['rank'] for r in rows))
        for key in ('parent', 'label'):
            self.assertEqual(h.errors(rows, key), [137, 138])

    def test_plane_direction(self):
        from struct import pack
        from unittest.mock import patch
        data = pack('<3dB6d', 43, -29, 0, 94, -1, 1, 0, 36, 0, 12)
        book = {1: (95, b''), 2: (39, data)}
        row = dict(kind='line', a=[43,-29], b=[7,-29])
        with patch.object(h, 'counted', return_value=([2, 3], b'')):
            self.assertTrue(h.wall_matches(book, 1, row))
            self.assertFalse(h.wall_matches(book, 1, dict(row, a=row['b'], b=row['a'])))

    @unittest.skipUnless(os.getenv('CATRE_DEV83'), 'supply H-097 development slot')
    def test_slot(self):
        result = h.report(Path(os.environ['CATRE_DEV83']))
        self.assertEqual(result, json.loads((h.ROOT/'state/h118.json').read_text()))
        self.assertEqual([r['label'] for r in result['rows']], [1, 3, 4, 2])
        self.assertEqual(result['controls'], dict(label=23, parent=23, paired=23))
