"""Independent scalar controls for H-165."""
from pathlib import Path
from struct import pack
from types import SimpleNamespace
import unittest

from tools import editor156, pending149, scalar165


def parameter(ident, second, number, ordinal=8, descriptor_size=46):
    """Synthetic typed scalar with an edit ordinal and a catalogue descriptor."""
    def frame(kind, data):
        return pack('<BBI', 124, kind, len(data)+6) + data

    header = (bytes.fromhex('00 08 34 35 ea 01 00 00 00 fe f6') + bytes(16)
              + b''.join(pack('<BI', 128, n) for n in (ordinal, ident, second))
              + bytes.fromhex('81 02 e5 2e000000') + bytes(descriptor_size) + b'\x87')
    suffix = bytes.fromhex('84 96 82 34 e6') + pack('<d', number) + b'\x81\x49'
    return frame(5, b'\0' + frame(6, header) + frame(7, b'\xfe') + suffix)


class Scalar(unittest.TestCase):
    def test_radius_edit_in_shipped_plate(self):
        raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
        source = pending149.Part(raw)
        serial, = source.find('LENGTH', 'Radius', 15)
        made = pending149.Part(editor156.edit(raw, serial, 18))
        ids = scalar165.identifiers(source.spec, source.rows, source.words)
        self.assertEqual(ids, source.ids)
        check = scalar165.check_scalar
        args = source.spec, made.spec, source.rows[serial], source.words
        edited = check(*args, 18, set(ids.values()))
        self.assertEqual(len(edited), 18)
        with self.assertRaisesRegex(ValueError, 'reused'):
            check(*args, 18, {made.ids[serial]})
        with self.assertRaisesRegex(ValueError, 'scalar value'):
            check(*args, 19, set(ids.values()))

    def test_ordinal_is_not_the_identifier_and_clock_advances_once(self):
        # E6 also occurs two bytes into this double. A second tail
        # search would mistake the embedded byte for the value tag.
        source = parameter(30, 80, float.fromhex('0x1.0000000e60000p+2'))
        row = SimpleNamespace(offset=0, end=len(source), kind='ANGLE')
        words = ['ANGLE', 'Heading']
        self.assertEqual(scalar165.identifiers(source, {1: row}, words), {1: 30})
        edited = parameter(31, 81, 14)
        patch = scalar165.check_scalar(source, edited, row, words, 14, {30})
        expected = bytearray(source)
        for pos, byte in patch.items():
            expected[pos] = byte
        self.assertEqual(expected, edited)
        with self.assertRaisesRegex(ValueError, 'clock'):
            scalar165.check_scalar(source, parameter(31, 80, 14, ordinal=42), row, words, 14, {30})
        with self.assertRaisesRegex(ValueError, 'clock'):
            scalar165.check_scalar(source, parameter(31, 82, 14), row, words, 14, {30})

    def test_descriptor_length_is_bounded(self):
        source = parameter(30, 80, 9, descriptor_size=45)
        row = SimpleNamespace(offset=0, end=len(source), kind='ANGLE')
        with self.assertRaisesRegex(ValueError, 'identifier record'):
            scalar165.identifiers(source, {1: row}, ['ANGLE', 'Heading'])

    def test_product_first_byte_is_not_the_ordinal_flag(self):
        # A leading 08 with second byte 00 has no additional number.
        header = (bytes.fromhex('08 00 34 35 ea 01 00 00 00 80 00000000 00')
                  + pack('<BIBI', 128, 300, 128, 100)
                  + bytes.fromhex('81 02 82 3a e5 2e000000') + bytes(46) + b'\x87')
        source = bytes(7) + pack('<BBI', 124, 6, len(header)+6) + header
        row = SimpleNamespace(offset=0, end=len(source), kind='ASMPRODUCT')
        ids = scalar165.identifiers(source, {1: row}, ['ASMPRODUCT', 'Product'])
        self.assertEqual(ids, {1: 300})
