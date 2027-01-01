"""Small public graphs. The references are genuine, the topology is schematic."""
from types import SimpleNamespace as NS
import unittest

from tools import impact245 as m, shared245 as shared
from tools.roots227 import absolute


def fixture(extra=None):
    records = {
        1: (0x34, []), 2: (0x2e, [1]), 3: (0x18, [2]),
        4: (5, [5]), 5: (6, [3]), 6: (0x5d, [4]), 7: (0x5e, [6, 6, 5, 5]),
        8: (0x62, [3, 7, 2]), 9: (0x5f, [2, 8]), 10: (0x61, [9]),
        11: (0x60, [10]), 12: (0x65, [11]), 13: (0x5b, [12]),
        14: (0x61, [9]), 15: (0x60, [14]), 16: (0x65, [15]), 17: (0x5b, [16]),
    }
    records.update(extra or {})
    part = NS(kind=lambda i: {10: 'Solid', 11: 'Rib', 12: 'MechanicalPart'}[i],
              rows={s: (None, dict(owner=12)) for s in (10, 11, 12)})
    x = NS(family='AB', cgm=b'', records={}, part=part,
           past=dict(results={1: dict(entity=10), 2: dict(entity=11)}),
           tags={1: [(100, 13)], 2: [(120, 17)]})
    for t, (kind, li) in records.items():
        data = absolute(len(li))+b''.join(map(absolute, li))
        x.records[t] = NS(kind=kind, payload=len(x.cgm), end=len(x.cgm)+len(data))
        x.cgm += data
    return x


class Paths(unittest.TestCase):
    def test_multiple_stages(self):
        idx = m.Index(fixture())
        self.assertEqual(shared.plan(idx, 1), (9, 8, [12, 16], [13, 17]))
        report = {r['tag']: r for r in idx.report(1)}
        self.assertEqual(report[17]['path'], [17, 16, 15, 14, 9, 2, 1])
        self.assertEqual(report[17]['results'][0]['owners'][0]['kind'], 'Rib')
        self.assertEqual(report[13]['route'], 'direct')

    def test_secondary_fillet_input(self):
        idx = m.Index(fixture({18: (0x27, []), 19: (0x37, [18, 2, 18, 3, 3]),
                               20: (0x18, [19]), 21: (0x62, [20, 7, 19]),
                               22: (0x5f, [19, 21]), 23: (0x61, [22]), 24: (0x5b, [23])}))
        row, = [r for r in idx.report(1) if r['tag'] == 24]
        self.assertEqual(row['route'], 'construction')
        self.assertEqual(row['path'], [24, 23, 22, 19, 2, 1])
        with self.assertRaisesRegex(ValueError, 'derived'):
            shared.plan(idx, 1)

    def test_station_contact(self):
        idx = m.Index(fixture({18: (0x5c, [7]), 19: (0x5b, [18])}))
        row, = [r for r in idx.report(1) if r['tag'] == 19]
        self.assertEqual(row['route'], 'contact')
        self.assertEqual(row['path'], [19, 18, 7, 5, 3, 2, 1])
        with self.assertRaisesRegex(ValueError, 'contact'):
            shared.plan(idx, 1)

    def test_cycle_and_repeated_link(self):
        rev = {1: [2, 2], 2: [1, 3], 3: [3]}
        self.assertEqual(m.witness(m.paths(rev, 1), 3), [3, 2, 1])

    def test_unresolved_stage(self):
        x = fixture()
        x.tags[2] = []
        with self.assertRaisesRegex(ValueError, 'result_owner'):
            shared.plan(m.Index(x), 1)
        x.tags[2] = [(10, 17), (14, 17)]
        with self.assertRaisesRegex(ValueError, 'result_owner'):
            shared.plan(m.Index(x), 1)

    def test_reject_unaccounted_face(self):
        with self.assertRaisesRegex(ValueError, 'shared_face'):
            shared.plan(m.Index(fixture({18: (0x5f, [2, 8])})), 1)

    def test_group_scope(self):
        with self.assertRaisesRegex(ValueError, 'volume_groups'):
            shared.plan(m.Index(fixture({17: (0x5b, [12, 16])})), 1)

    def test_invalid_links(self):
        for extra, error in [({18: (0xff, [])}, 'class'), ({2: (0x2e, [99])}, 'dangling'),
                             ({8: (0x62, [3, 7, 1])}, 'loop_carrier'),
                             ({2: (0x2e, [2])}, 'type')]:
            with self.assertRaisesRegex(ValueError, error):
                m.Index(fixture(extra))

    def test_compact_point_suffix_is_not_a_reference(self):
        x = NS(family='compact', cgm=bytes([5, 3, 0]),
               records={7: NS(kind=0x5d), 8: NS(kind=0x64, payload=0, end=3)})
        self.assertEqual(m.links(x, 8), (7,))
        x.cgm = bytes([5, 3, 1])
        with self.assertRaisesRegex(ValueError, 'point_tail'):
            m.links(x, 8)


if __name__ == '__main__':
    unittest.main()
