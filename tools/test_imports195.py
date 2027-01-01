"""Small counterexamples for H-195. No private or third-party fixtures."""
from collections import Counter
from types import SimpleNamespace
import unittest

from catre.synchro import Field
from tools import imports195, sources195


class Lists(unittest.TestCase):
    def read(self, raw):
        return imports195.rosters(bytes.fromhex(raw), [imports195.IMPORT, 'AbsoluteAxis'], {})

    def test_absence_zero_count_and_null_id(self):
        self.assertNotIn(imports195.IMPORT, self.read('35 86'))
        self.assertEqual(self.read('34 81 35 86')[imports195.IMPORT], [])
        self.assertEqual(self.read('34 82 81 86 81 35 86')[imports195.IMPORT], [(5, 0)])

    def test_offset_duplicate_truncation_and_null_serial(self):
        for case in ('34 82 82 86 83', '34 81 34 81', '34 82 81 86', '34 82 81 81 83'):
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.read(case)

    def test_reorder_keeps_max_but_changes_last(self):
        f = Field(imports195.IMPORT, 9, 0xf4, 0x17, False, 0)
        rows = self.read('34 83 81 86 8a 87 83')[f.name]
        counts = Counter()
        for order in (rows, rows[::-1]):
            imports195.compare(counts, f, order, {5: 9, 6: 2}, {})
        self.assertEqual(counts['max_header'], 2)
        self.assertEqual(counts['last_header'], 1)
        self.assertEqual(counts['prefers_max'], 1)

    def test_seen_id_is_a_separate_number(self):
        counts = Counter()
        f = Field(imports195.IMPORT, 8, 0xf4, 0x17, False, 0)
        imports195.compare(counts, f, [(3, 0)], {3: 8}, {})
        self.assertEqual(counts['last_header'], 1)
        self.assertEqual(counts['last_seen'], 0)
        self.assertEqual(counts['seen_zero'], 1)


class Sources(unittest.TestCase):
    def test_both_header_forms_and_class_control(self):
        for case in ('14 00 84 89', '54 00 84 89 81', '16 8f 84 89', '56 8f 84 89 81'):
            self.assertEqual(sources195.head(bytes.fromhex(case)), (3, 8))
        self.assertEqual(sources195.head(bytes.fromhex('14 01 84 89')), (None, None))
        for case in ('14 00 84', '14 00 84 89 81', '54 00 84 89'):
            with self.assertRaises(ValueError):
                sources195.head(bytes.fromhex(case))

    def test_parallel_links_and_single_operand_change(self):
        # Rows 3 and 4 point back to 1 and 2. Only the earlier field says 7.
        rows, spec = {}, bytearray()
        for i, head in enumerate(('14 01 85 81', '14 01 85 82', '14 00 82 81', '14 00 83 84'), 1):
            start = len(spec)
            spec.extend(bytes.fromhex('7c0911000000 '+head+' 7c0a07000000fe'))
            rows[i] = SimpleNamespace(link=start, link_end=len(spec), data=b'', kind=i%2, role=i%2)
        links = {1: {'Length': 2}, 3: {'Length': 4, '_FtrList': [4]}}
        for value in (8, 9, 0):
            fields = {i: [Field('Length', x, 0xd4, 0x17, False, 0)] for i, x in ((1, 7), (3, value))}
            part = SimpleNamespace(rows=rows, spec=spec, ids={1: 8, 2: 0, 3: 11, 4: 0},
                                   by_ident={8: [1], 11: [3], 0: [2, 4]},
                                   state=SimpleNamespace(fields=fields, links=links))
            found = sources195.measure(part)
            self.assertEqual(found['source_field_plus_one'], int(value == 8))
            self.assertEqual(found['zero_unique_other'], int(value == 8))
            self.assertEqual(found['source_id_plus_one'], 0)
            self.assertEqual(found['zero_stamp'], int(value == 0))
            self.assertEqual(found['zero_parallel'], 1)


if __name__ == '__main__':
    unittest.main()
