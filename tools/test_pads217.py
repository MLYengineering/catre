"""CC0 controls and invented links, no external corpus required."""
from pathlib import Path
from types import SimpleNamespace
import unittest

from tools import pads217 as m
from tools.faces215 import Record

ROOT = Path(__file__).resolve().parents[1]/'examples'


def plate(extended=False):
    path = 'features/K20_positioned.CATPart' if extended else 'native/K5_13.CATPart'
    x = m.Part((ROOT/path).read_bytes())
    # Hide the first Solid in the serial index only. No file is changed.
    x.part.results_of[26] = []
    return x


class Pads(unittest.TestCase):
    def test_control(self):
        x = plate()
        first, = m.trace(x, 25)['stages']
        self.assertEqual((first['same'], first['via_sources'], first['absent']), (5, 1, 0))
        self.assertEqual(x.trace(25)['output'], {'open': 'no_result'})

    def test_broken_source_same_number_of_faces(self):
        x = plate()
        x.past['cells'][86]['sources'] = [83]
        row = m.trace(x, 25)
        self.assertEqual(row['stages'][0]['faces'], 9)
        self.assertEqual(row['stages'][0]['absent'], 1)
        self.assertEqual(row['consumer_tool']['same_tag_sources'], [])

    def test_second_transition(self):
        rows = m.trace(plate(True), 25)['stages']
        self.assertEqual([(r['kind'], r['same'], r['via_sources']) for r in rows],
                         [('Pocket', 5, 1), ('Hole', 4, 2)])

    def test_branch_and_missing_endpoint(self):
        x = plate(True)
        x.part.rows[93][1]['links']['ResultIN'] = (25, 'ResultOUT')
        with self.assertRaisesRegex(m.Open, 'fork'):
            m.trace(x, 25)
        x = plate()
        x.part.rows[3][1]['links']['ResultOUT'] = None
        with self.assertRaisesRegex(m.Open, 'owner_end'):
            m.trace(x, 25)

    def test_cross_body(self):
        x = plate()
        x.part.rows[60][1]['owner'] = 1
        with self.assertRaisesRegex(m.Open, 'cycle_or_owner'):
            m.trace(x, 25)

    def test_same_size_wrong_reverse(self):
        x = plate()
        seeds = {f['cell']: {f['cell']} for f in x.stage(25)['faces']}
        result = m.follow(seeds, x.output(60)['faces'])
        result[86] = {48}
        with self.assertRaisesRegex(m.Open, 'reverse_lineage'):
            m.reverse_check(x, 25, 3, [(60, result)])

    def test_split_merge_no_skipping(self):
        start = {1: {1}, 2: {2}, 3: {3}}
        rows = [dict(cell=4, sources=[1, 2]), dict(cell=5, sources=[1])]
        step = m.follow(start, rows)
        self.assertEqual(m.classify(start, step), dict(same=0, via_sources=2, absent=1,
                                                       split_origins=1, mixed_targets=1, descendants=2))
        end = m.follow(step, [dict(cell=6, sources=[4, 3])])
        self.assertEqual(end, {6: {1, 2}})
        with self.assertRaisesRegex(m.Open, 'duplicate_member'):
            m.follow(start, rows+rows)

    def test_counted_e5_references(self):
        obj = SimpleNamespace(family='E5', cgm=bytes([130, 131, 132]),
                              records={1: Record(0x1f6, 0, 0, 3), 3: None, 4: None})
        self.assertEqual(m.refs(obj, 1, 0x1f6), [3, 4])
        with self.assertRaisesRegex(m.Open, 'selection_class'):
            m.refs(obj, 1, 0x208)
        del obj.records[3]
        with self.assertRaisesRegex(m.Open, 'selection_reference'):
            m.refs(obj, 1, 0x1f6)

    def test_tool_paths_are_not_solid_members(self):
        # A group with two shells, both pointing to face 6.
        obj = SimpleNamespace(
            family='E5', cgm=bytes([129, 130, 130, 131, 135, 129, 132, 129, 133,
                                    129, 134, 129, 134]),
            records={1: Record(0x1f4, 0, 0, 2), 2: Record(0x20d, 2, 2, 5),
                     3: Record(0x201, 5, 5, 7), 7: Record(0x201, 7, 7, 9),
                     4: Record(0x208, 9, 9, 11), 5: Record(0x208, 11, 11, 13),
                     6: Record(0x200, 13, 13, 13)},
            group=lambda _: (20, 0, 1), tags={10: [(0, 6)], 11: [(0, 6)]},
            past={'results': {20: {'cells': [11]}}, 'cells': {11: {'sources': [10]}}},
            members={20: {11}})
        solid = dict(faces=[dict(path=(9,))])
        hit, = m.tool_only(obj, 1, {10}, solid)['same_tag_sources']
        self.assertEqual(hit, dict(paths=2, shells=2, in_solid=False, holding_results=1, citing_cells=0))
        obj.past['cells'][11]['sources'] = [12]
        self.assertEqual(m.tool_only(obj, 1, {10}, solid)['same_tag_sources'], [])

    def test_edge_sources_can_exceed_incidence(self):
        obj = SimpleNamespace(
            family='E5', cgm=bytes([129, 130, 129, 131, 129, 132, 129, 131, 129, 130]),
            records={1: Record(0x200, 0, 0, 2), 2: Record(0x209, 2, 2, 4),
                     3: Record(0x1ff, 4, 4, 4), 4: Record(0x1f6, 6, 6, 8),
                     5: Record(0x1f4, 4, 4, 6), 6: Record(0x200, 8, 8, 10)},
            group=lambda _: (20, 0, 5), tags={11: [(0, 3)]},
            past={'results': {20: {'cells': [11]}}, 'cells': {11: {'sources': [7, 8, 9]}}},
            part=SimpleNamespace(rows=[1], link=lambda *_: (25, 'ResultOUT'),
                                 kind=lambda _: 'FeatureREDGE'))
        tool = dict(faces=[dict(cell=7, path=(1,)), dict(cell=8, path=(6,))])
        result = m.selections(obj, 25, tool)
        self.assertEqual((result['two_faces'], result['extra'], result['reached']), (1, 1, 2))
        obj.past['cells'][11]['sources'] = [7, 9]
        self.assertEqual(m.selections(obj, 25, tool)['missing_neighbor'], 1)
