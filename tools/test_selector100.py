"""Tests for the ordinal base of fixed-width keys in the value block."""
import json
import os
import struct
import unittest
from pathlib import Path

from catre.graph import word
from catre.spec_stream import ref
from tools.selector100 import (COMPACT, fixed, groups, integer, judged, part, population, shape,
                               summary, survey, value)

ROOT = Path(__file__).resolve().parents[1]
STATE = json.loads((ROOT / 'state' / 'h100.json').read_text())
INLINE = bytes.fromhex('8eea84c4ff00')
FLAG = bytes.fromhex('8382')
TABLE = {'VPGlobal': {'8E EA inline': 1}, 'FromArtToShape': {'83': 1}}


def names(count, index):
    words = [f'w{i}' for i in range(count)]
    words[index] = 'VPGlobal'
    if index + 1 < count:
        words[index + 1] = 'FromArtToShape'
    return words


def block(*rows):
    """Encode one group per row from (key, value) pairs."""
    return b''.join(bytes((0x81 + len(row),)) + b''.join(key + packet for key, packet in row)
                    for row in rows)


class Grammar(unittest.TestCase):
    def test_integers(self):
        self.assertEqual(integer(b'\x85', 0), (5, 1))
        self.assertEqual(integer(b'\x80' + struct.pack('<I', 70000), 0), (70000, 5))
        self.assertEqual(integer(b'\xd2\x03', 0), (260, 2))
        with self.assertRaises(ValueError):
            integer(b'\xe5', 0)

    def test_value_lengths(self):
        cases = {
            '81': 1, '8382': 2, '87e6' + '00' * 8: 10, '87e8': 2, '8f' + fixed(300).hex(): 6, '8cfd': 2,
            '8ee984c4ff': 5, '8eea82c4ff00': 6, '8eef80' + '00' * 8: 11, '8eee' + '97' * 8: 10,
            '8ee503000000aabbcc': 9, 'e502000000aabb': 7, '8d848ffd838287e7': 8,
        }
        for text, length in cases.items():
            with self.subTest(value=text):
                self.assertEqual(value(bytes.fromhex(text), 0, []), length)

    def test_inline_marker_range(self):
        self.assertEqual(shape(bytes.fromhex('8eea80c4ff00')), '8E EA inline')
        self.assertEqual(shape(bytes.fromhex('8eee9700000000000000')), '8E EE')
        with self.assertRaises(ValueError):
            value(bytes.fromhex('8eea85c4ff00'), 0, [])
        with self.assertRaises(ValueError):
            value(b'\x82', 0, [])

    def test_selectors_inside_values_are_collected(self):
        inner = []
        value(bytes.fromhex('8d838f') + fixed(881) + bytes.fromhex('8382'), 0, inner)
        self.assertEqual(inner, [(3, 'fixed', 881)])

    def test_groups_must_close_the_block(self):
        body = block([(fixed(206), INLINE)], [], [(b'\xfd', FLAG), (fixed(207), FLAG)])
        found, inner = groups(body, 3)
        self.assertEqual([len(row) for row in found], [1, 0, 2])
        self.assertEqual(found[2][0][1:3], ('compact', 201))
        self.assertEqual(inner, [])
        for count in (2, 4):
            with self.subTest(count=count), self.assertRaises((ValueError, IndexError)):
                groups(body, count)

    def test_key_bounds(self):
        # The one-byte form ends at FD. A fixed key counts from one.
        for good in ('82fd81', '8232cb00000081', '82348cfd', '82348c32cb000000'):
            self.assertEqual(len(groups(bytes.fromhex(good), 1)[0]), 1, good)
        for bad in ('82fe81', '82ff81', '82320000000081', '82348cfe', '82348cff', '82348c3200000000'):
            with self.assertRaises(ValueError, msg=bad):
                groups(bytes.fromhex(bad), 1)


class Reading(unittest.TestCase):
    def test_the_bytes_decide_the_reading(self):
        words = names(210, 205)
        plus_one = block([(fixed(206), INLINE), (fixed(207), FLAG)])
        same = block([(fixed(205), INLINE), (fixed(206), FLAG)])
        one = judged(survey(words, b'', plus_one, 1), TABLE)
        zero = judged(survey(words, b'', same, 1), TABLE)
        self.assertEqual(one['reading'], 'one-based')
        self.assertEqual(one['scores']['one_based'], {'known': 2, 'agree': 2})
        self.assertEqual(one['scores']['zero_based'], {'known': 1, 'agree': 0})
        self.assertEqual(zero['reading'], 'zero-based')
        self.assertEqual(zero['scores']['zero_based'], {'known': 2, 'agree': 2})
        self.assertEqual(judged(survey(words, b'', plus_one, 1), {})['reading'], 'undecided')

    def test_a_one_byte_key_needs_no_base(self):
        words = names(180, 170)
        record = survey(words, b'', block(*[[(bytes((0x34 + 170,)), INLINE)]] * 3), 3)
        self.assertEqual((record['form'], record['compact'], record['fixed_keys']), ('compact', 3, 0))
        # 34 plus 170 is DE. A reader that stops at 7F would miss all three keys.
        self.assertEqual(record['compact_keys_from_80'], 3)
        low = survey(names(180, 60), b'', block([(bytes((0x34 + 60,)), INLINE)]), 1)
        self.assertEqual(low['compact_keys_from_80'], 0)
        self.assertEqual(record['short_forms'], {'VPGlobal': {'8E EA inline': 3}})
        self.assertEqual(judged(record, TABLE)['reading'], 'compact')

    def test_tail_counts(self):
        words = names(207, 202)
        run = [(fixed(number), INLINE) for number in range(203, 208)]
        record = survey(words, b'', block(run), 1)
        self.assertEqual((record['lowest'], record['highest'], record['at_population']), (203, 207, 1))
        self.assertTrue(record['gapless'] and record['first_use_order'])
        self.assertEqual((record['ordinal_202'], record['beyond']), (0, 0))
        self.assertFalse(survey(words, b'', block(run[::-1]), 1)['first_use_order'])
        self.assertFalse(survey(words, b'', block([run[0], run[4]]), 1)['gapless'])
        self.assertEqual(survey(words, b'', block(run + [(fixed(208), INLINE)]), 1)['beyond'], 1)
        self.assertEqual(survey(words, b'', block([(fixed(202), INLINE)]), 1)['ordinal_202'], 1)
        self.assertEqual(survey(words, fixed(203) * 2, block(run), 1)['in_rows'], 2)
        nested = survey(words, b'', block([(fixed(203), b'\x8f' + fixed(204))]), 1)
        self.assertEqual((nested['fixed_keys'], nested['fixed_selectors_inside_values'], nested['highest']),
                         (1, 1, 204))

    def test_a_missing_attribute_is_an_error(self):
        with self.assertRaises(ValueError):
            survey(['a', 'b'], b'', b'', 0)


class Writer(unittest.TestCase):
    def test_the_writer_changes_form_where_the_population_does(self):
        self.assertEqual(COMPACT, 202)
        below, at = names(210, 201), names(210, 202)
        self.assertEqual(ref(below, 'VPGlobal'), b'\xfd')
        self.assertEqual(ref(at, 'VPGlobal'), fixed(203))
        self.assertEqual(word(ref(below, 'VPGlobal'), 0, below), ('VPGlobal', 1))
        self.assertEqual(word(ref(at, 'VPGlobal'), 0, at), ('VPGlobal', 5))

    def test_bundled_examples_use_the_one_byte_form(self):
        for name in ('K5_7', 'K5_9', 'K5_11'):
            with self.subTest(name=name):
                record = part(ROOT / 'examples' / 'native' / (name + '.CATPart'))
                self.assertEqual(record['reading'], 'compact')
                self.assertGreater(record['compact'], 0)
                self.assertEqual(record['fixed_keys'], 0)
                self.assertEqual(set(record['inline_markers']), {'84'})


class Record(unittest.TestCase):
    def test_recorded_population_is_consistent(self):
        counts = STATE['population']
        self.assertEqual(sum(counts['releases'].values()), counts['parts_whose_groups_close_the_block'])
        self.assertEqual(counts['compact_keys'] + counts['fixed_keys'], counts['keys'])
        self.assertEqual(sum(counts['value_forms_of_all_keys'].values()), counts['keys'])
        below, above = counts['attribute_below_202'], counts['attribute_at_202_or_above']
        self.assertEqual(below['parts'] + above['parts'], counts['parts_whose_groups_close_the_block'])
        self.assertEqual(sum(above['word_after_the_attribute'].values()), above['parts'])
        forms = counts['value_forms']
        self.assertEqual(forms['parts_reading_one_based'] + forms['parts_reading_zero_based']
                         + forms['parts_undecided'], forms['parts_with_fixed_keys'])
        for base in ('one_based', 'zero_based'):
            self.assertLessEqual(forms[base]['agree'], forms[base]['known'])
        self.assertNotIn('/', json.dumps(STATE['population']['boundary']))

    @unittest.skipUnless(os.environ.get('CATRE_PUBLIC98'), 'public population not provisioned')
    def test_population_reproduces(self):
        self.assertEqual(summary(*population(os.environ['CATRE_PUBLIC98'])), STATE['population'])

    @unittest.skipUnless(os.environ.get('CATRE_FTC07'), 'shared NIST part not provisioned')
    def test_shared_part_reproduces(self):
        self.assertEqual(part(os.environ['CATRE_FTC07']), STATE['shared_part']['record'])


if __name__ == '__main__':
    unittest.main()
