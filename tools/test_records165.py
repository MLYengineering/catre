"""Frame and field-location controls for H-165."""
from pathlib import Path
from struct import pack
from types import SimpleNamespace
import unittest

from catre.graph import tables
from catre.sections import section
from tools.profile98 import catalog
from tools.records165 import flag, references


def record(fields, header=b'\0\x08'):
    def frame(kind, value):
        return pack('<BBI', 0x7c, kind, len(value)+6) + value

    data = frame(5, b'\x00' + frame(6, header) + frame(7, bytes.fromhex(fields)))
    return data, SimpleNamespace(offset=0, end=len(data))


class Records(unittest.TestCase):
    def test_plate(self):
        raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
        streams = {e['type']: e['payload'] for e in catalog(raw)[0]}

        def read(name, kind):
            data = streams[name]
            (_, stop, words), = tables(data)
            rows, _ = section(data, data.index(b'|\x04'), stop, words)
            row, = [r for r in rows if r.kind == kind]
            return data, row, words

        data, pad, words = read('CATPrtCont', 'Pad')
        self.assertEqual(flag(data, pad), 4776)
        profile, = [f for f in references(data, pad, words) if f.name == 'Profile']
        self.assertEqual((profile.offset, profile.operand, profile.marker, profile.type),
                         (5047, 27024, 0xd4, 0x17))
        data, product, _ = read('CATProdCont', 'ASMPRODUCT')
        self.assertEqual(flag(data, product), 404)

    def test_wide_keys_operands_and_empty_field(self):
        data, row = record('32 cb000000 80 aafebb00 e8 f4 1a 34 fe '
                           '35 81 e9 d4 17 04 34 fe fe '
                           '36 d1fe e8 f4 0b 32 cb000000 fe fe')
        found = references(data, row, list(range(203)))
        self.assertEqual([(f.name, f.operand, f.type) for f in found],
                         [(202, 0xbbfeaa, 0x1a), (2, 254, 0x0b)])

    def test_an_earlier_value_can_look_like_a_fixed_key(self):
        data, row = record('fe 32 c0 e7 fe 34 82 e8 c0 17 35 fe fe')
        ref, = references(data, row, ['input', 'class'])
        self.assertEqual((ref.name, ref.operand), ('input', 1))

    def test_unknown_and_ambiguous_keys(self):
        for fields in ('36 82 e8 c0 17 35 fe fe', '34 80 00 fe 35 82 e8 c0 17 35 fe fe'):
            with self.assertRaises(ValueError):
                references(*record(fields), ['input', 'class'])

    def test_declared_bounds_and_trailer(self):
        data, row = record('34 82 e8 d4 17 35')
        # A terminator beyond the object cannot complete the field.
        with self.assertRaises(ValueError):
            references(data+b'\xfe', row, ['input', 'class'])
        with self.assertRaises(ValueError):
            flag(data[:-1], row)
        with self.assertRaises(ValueError):
            flag(*record('fe', header=b'\x00'))
