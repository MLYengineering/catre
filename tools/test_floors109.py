"""Bounded controls for the aligned XY plate series."""
import json
import os
from pathlib import Path
from struct import pack_into
import unittest

from catre.cgm_check import face_cycles, objects
from catre.check_document import read_regions
from catre.scope import count, read_graph
from tools import floors109 as f
from tools.k511 import build


class FloorTests(unittest.TestCase):
    def test_controls(self):
        snapshot = json.loads((Path(__file__).resolve().parents[1]/'state/h109.json').read_text())
        for name, result in f.report().items():
            self.assertEqual(json.loads(json.dumps(result)), snapshot[name])
            cut, = result['cuts']
            self.assertEqual(cut['kind'], 'single')
            self.assertEqual(cut['floor'][0]['loops'][0]['z'], 10)

    def test_change_depth(self):
        for depth in (10, 12, 16):
            raw, _ = build(18, depth)
            cut, = f.inspect(raw)
            self.assertEqual(cut['circles'], [(0, 0, 18)])
            self.assertEqual(cut['kind'], 'through' if depth == 16 else 'single')
            side, = cut['exit'] if depth == 16 else cut['floor']
            self.assertEqual(side['loops'][0]['z'], depth)

    def test_same_rim_stale_cap(self):
        raw, _ = build(18, 16)
        regions = read_regions(raw)
        book = objects(regions[20].payload)
        h = bytearray(regions[23].payload)
        scopes, cells, _ = read_graph(h)
        result, = [s for s in scopes.values() if s.feature == 61]

        def loops(n):
            data = cells[n].details
            tag = count(data, len(data)-5)
            return [(surface, sorted(item[0] for item in cycle))
                    for surface, cycle in face_cycles(book, tag)]

        rim, = loops(84)
        self.assertIn(rim, loops(87))
        cell = cells[87]
        offset = cell.offset + 10 + count(h, cell.offset + 6) - 5
        self.assertEqual(count(h, offset), 535)
        pack_into('<I', h, offset, 507)
        read_graph(h)
        with self.assertRaisesRegex(ValueError, 'result edge incidence'):
            f.observe(h, book)

    def test_partition_controls(self):
        nested = [(38,15,22), (38,15,8)]
        separate = [(-35,25,8), (-5,25,8)]
        for circles, opening, floor in ((nested,[1,1],[2]), (separate,[2],[1,1])):
            with self.assertRaisesRegex(ValueError, 'floor partition'):
                f.check(circles, opening, opening)
            with self.assertRaisesRegex(ValueError, 'entry partition'):
                f.check(circles, floor, floor)
        for x in (0, 1, 16):
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                f.pattern([(0,0,8), (x,0,8)])

    @unittest.skipUnless(os.getenv('CATRE_DEV48'), 'supply H-092 revisions')
    def test_siblings(self):
        results = f.report(Path(os.environ['CATRE_DEV48']))
        for key, height in [('v1',25), ('v2',31)]:
            cuts = results[key]['cuts']
            self.assertEqual([x['kind'] for x in cuts],
                             ['single','through','nested','disjoint'])
            self.assertEqual(cuts[1]['exit'][0]['loops'][0]['z'], height)
            self.assertEqual([len(x['loops']) for x in cuts[2]['floor']], [2])
            self.assertEqual([len(x['loops']) for x in cuts[3]['floor']], [1,1])
        snapshot = Path(__file__).resolve().parents[1]/'state/h109.json'
        self.assertEqual(json.loads(json.dumps(results)), json.loads(snapshot.read_text()))
