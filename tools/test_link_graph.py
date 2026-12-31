"""Synthetic OSMX link rows for H-174. Offsets in these tests are payload-relative."""
from types import SimpleNamespace
import unittest

from catre._link_graph import recover
from catre.synchro import Field, links


WORDS = ['group', 'input', 'target', 'result']
GROUP = Field('group', 7, 0xe0, 0x1a, False, 0)
INPUT = Field('input', 256, 0xf4, 0x0b, False, 1)
TARGET = Field('target', 17, 0xd4, 0x17, False, 2)


def read(hex_bytes, fields=(GROUP, INPUT, TARGET), **kwargs):
    row = SimpleNamespace(data=bytes.fromhex(hex_bytes))
    return recover(row, WORDS, fields, {1, 2, 39, 82}, **kwargs)


class LocalLinks(unittest.TestCase):
    def test_zero_trailer_on_an_unlisted_key(self):
        raw = '34 82 81 a8 81'
        with self.assertRaises(ValueError):
            links(SimpleNamespace(data=bytes.fromhex(raw)), WORDS)
        self.assertEqual(read(raw), {'group': [39]})
        # E9 does not erase the stored link. The caller treats this separately.
        empty = Field('group', 1, 0xe0, 0x17, True, 0)
        self.assertEqual(read(raw, [empty]), {'group': [39]})

    def test_a_list_can_also_look_like_a_complete_series_of_scalar_links(self):
        # If 81, D1 and 85 are valid keys, parsing the count as a serial
        # can consume the whole row. The stored field type decides.
        words = ['group'] + [f'word{i}' for i in range(1, 158)]
        row = SimpleNamespace(data=bytes.fromhex('34 83 81 84 d1 82 85 81'))
        self.assertEqual(links(row, words),
                         {'group': 2, 'word77': 3, 'word157': 1, 'word81': 0})
        self.assertEqual(recover(row, words, [GROUP], {1, 2, 3, 4}), {'group': [3, 4]})

    def test_typed_arguments_are_ordered_and_retain_trailers(self):
        raw = '34 82 81 82 81 35 83 81 05 d1 52 81 05 83 80 00010000 36 fd 82 37'
        tails = {}
        self.assertEqual(read(raw, trailers=tails),
                         {'group': [1], 'input': [82, 2], 'target': (1, 'result')})
        self.assertEqual(tails, {'group': (0,), 'input': (0, 256)})
        for tag in ('00', '04', '09', '81'):
            with self.assertRaisesRegex(ValueError, 'argument tag'):
                read(raw.replace('05 83', tag+' 83'))

    def test_count_is_not_a_serial(self):
        self.assertEqual(read('34 81 36 83'), {'group': [], 'target': 2})
        self.assertEqual(read('34 83 81 82 81 83 81 36 82'), {'group': [1, 2], 'target': 1})
        with self.assertRaisesRegex(ValueError, 'list start'):
            read('34 82 82 82 81')
        with self.assertRaisesRegex(ValueError, 'list size'):
            read('34 80 ffffffff 81 82 81')

    def test_upper_compact_and_first_fixed_key(self):
        words = ['filler']*201 + ['group', 'target']
        row = SimpleNamespace(data=bytes.fromhex('fd 82 81 83 81 32 cb000000 82'))
        self.assertEqual(recover(row, words, [GROUP, TARGET], {1, 2}), {'group': [2], 'target': 1})
        row.data = bytes.fromhex('fe 82 81 83 81')
        with self.assertRaisesRegex(ValueError, 'invalid link key'):
            recover(row, words, [TARGET], {2})

    def test_incomplete_or_ambiguous_row_never_yields_a_prefix(self):
        for suffix in ('81', '32 010000', '34 81', '37 82', '36 84', '36 fd 83',
                       '36 fd 84 37', '36 e5', '35 82 81 05 83 80 ffffffff'):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                tails = {}
                try:
                    read('34 82 81 82 81 '+suffix, trailers=tails)
                finally:
                    self.assertFalse(tails)
        for fields in ([], [GROUP, GROUP], [Field('group', 1, 0xe0, 0x0a, False, 0)]):
            with self.assertRaises(ValueError):
                read('34 82 81 82 81', fields)
