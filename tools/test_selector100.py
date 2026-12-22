"""Tests for the ordinal base of fixed-width keys in the value block."""
import json
import os
import unittest
from pathlib import Path

from catre.graph import word
from catre.spec_stream import ref
from tools.selector100 import COMPACT, fixed, part, population, reading, summary, survey

ROOT = Path(__file__).resolve().parents[1]
STATE = json.loads((ROOT / 'state' / 'h100.json').read_text())
VALUE = bytes.fromhex('8eea84c4ff00')


def names(count, index):
    words = [f'w{i}' for i in range(count)]
    words[index] = 'VPGlobal'
    return words


class Reading(unittest.TestCase):
    def test_the_bytes_decide_the_reading(self):
        words = names(210, 205)
        plus_one = (b'\x81' + fixed(206) + VALUE) * 5
        same = (b'\x81' + fixed(205) + VALUE) * 5
        self.assertEqual(survey(words, b'', plus_one)['reading'], 'one-based')
        self.assertEqual(survey(words, b'', same)['reading'], 'zero-based')
        self.assertEqual(survey(words, b'', plus_one + same)['reading'], 'undecided')
        self.assertEqual(reading({'form': 'compact'}), 'compact')

    def test_a_compact_key_needs_no_base(self):
        words = names(180, 170)
        record = survey(words, b'', (b'\x81' + bytes((0x34 + 170,)) + VALUE) * 3)
        self.assertEqual((record['form'], record['compact'], record['fixed_values']), ('compact', 3, 0))

    def test_tail_counts(self):
        words = names(207, 202)
        run = b''.join(fixed(value) + VALUE for value in range(203, 208))
        record = survey(words, b'', run)
        self.assertEqual((record['lowest'], record['highest'], record['at_population']), (203, 207, 1))
        self.assertTrue(record['gapless'] and record['first_use_order'])
        self.assertEqual((record['value_202'], record['beyond']), (0, 0))
        back = b''.join(fixed(value) + VALUE for value in range(207, 202, -1))
        self.assertFalse(survey(words, b'', back)['first_use_order'])
        self.assertFalse(survey(words, b'', fixed(203) + VALUE + fixed(207) + VALUE)['gapless'])
        self.assertEqual(survey(words, b'', run + fixed(208) + VALUE)['beyond'], 1)
        self.assertEqual(survey(words, b'', fixed(202) + VALUE)['value_202'], 1)
        self.assertEqual(survey(words, fixed(203) * 2, run)['in_rows'], 2)

    def test_a_missing_attribute_is_an_error(self):
        with self.assertRaises(ValueError):
            survey(['a', 'b'], b'', b'')


class Writer(unittest.TestCase):
    def test_the_writer_changes_form_where_the_population_does(self):
        self.assertEqual(COMPACT, 202)
        below, at = names(210, 201), names(210, 202)
        self.assertEqual(ref(below, 'VPGlobal'), b'\xfd')
        self.assertEqual(ref(at, 'VPGlobal'), fixed(203))
        self.assertEqual(word(ref(below, 'VPGlobal'), 0, below), ('VPGlobal', 1))
        self.assertEqual(word(ref(at, 'VPGlobal'), 0, at), ('VPGlobal', 5))

    def test_bundled_examples_use_the_compact_form(self):
        for name in ('K5_7', 'K5_9', 'K5_11'):
            with self.subTest(name=name):
                record = part(ROOT / 'examples' / 'native' / (name + '.CATPart'))
                self.assertEqual(record['reading'], 'compact')
                self.assertGreater(record['compact'], 0)
                self.assertEqual(record['fixed_values'], 0)


class Record(unittest.TestCase):
    def test_recorded_population_is_consistent(self):
        counts = STATE['population']
        wide, values = counts['fixed_form'], counts['fixed_values_in_blocks']
        self.assertEqual(counts['parts'], counts['compact_form']['parts'] + wide['parts'])
        self.assertEqual(sum(counts['releases'].values()), counts['parts'])
        self.assertEqual(sum(wide['word_after_the_attribute'].values()), wide['parts'])
        self.assertEqual(wide['parts_where_index_plus_one_leads'] + wide['parts_where_index_leads']
                         + wide['undecided'], wide['parts'])
        self.assertGreaterEqual(values['parts'], values['parts_without_a_gap'])
        self.assertNotIn('path', json.dumps(STATE).lower())

    @unittest.skipUnless(os.environ.get('CATRE_PUBLIC98'), 'public population not provisioned')
    def test_population_reproduces(self):
        self.assertEqual(summary(population(os.environ['CATRE_PUBLIC98'])), STATE['population'])

    @unittest.skipUnless(os.environ.get('CATRE_FTC07'), 'shared NIST part not provisioned')
    def test_shared_part_reproduces(self):
        self.assertEqual(part(os.environ['CATRE_FTC07']), STATE['shared_part']['record'])


if __name__ == '__main__':
    unittest.main()
