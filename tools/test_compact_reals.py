"""H-178 integration. A stored number need not occupy an editable double."""
from pathlib import Path
from struct import pack
from unittest import TestCase

from catre import sdk, universal
from catre.check_document import read_regions
from tools import editor156, elder167, graft172, k24, pending149, sketch178
from tools.test_elder167 import container, split
from tools.test_links164 import whole


PLATE = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
CASES = ((0xe7, 1.0), (0xe8, 0.0), (0xe9, -1.0))


def with_value(token):
    # Replace the second Pad limit, leaving the two framing lengths and directory consistent.
    regions = read_regions(PLATE)
    spec = regions[16].payload
    doc = graft172.Doc(spec)
    index = doc.index[32]
    a, b = doc.cut.spans[index]
    pos = doc.objects[32]['value_at']
    assert spec[pos] == 0xe8
    row = graft172.framed(5, spec[a+6:pos]+token+spec[pos+1:b])
    return k24.assemble(regions, {16: sketch178.replace_rows(doc, {index: row})})


class Framed(TestCase):
    def test_edit_cannot_write_a_number_that_the_reader_would_refuse(self):
        for value in (float('inf'), -float('inf'), float('nan')):
            with self.subTest(value=value), self.assertRaisesRegex(pending149.Refused, 'nonfinite_value'):
                editor156.edit(PLATE, 29, value)

    def test_numeric_value_and_edit_width_are_independent(self):
        for tag, number in CASES:
            with self.subTest(tag=tag):
                short = with_value(bytes([tag]))
                long = with_value(b'\xe6'+pack('<d', number))
                a, b = [sdk.decode(raw).node(32).scalar for raw in (short, long)]
                self.assertEqual((a.value, b.value, a.offset), (number, number, None))
                self.assertEqual(sdk._specification(long)[b.offset:b.offset+8], pack('<d', number))
                p = pending149.Part(short)
                self.assertTrue(p.unset(32))
                self.assertEqual(p.value(32), number)
                with self.assertRaises(pending149.Refused):
                    p.header(32)
                with self.assertRaises(pending149.Refused):
                    pending149.apply(short, {32: 7})
                opened = universal.open(short)
                self.assertEqual(opened[32], number)
                self.assertEqual(opened.find(32).routes, ())
                self.assertTrue(opened.find(32).compact)
                self.assertEqual(opened.find('Length').serial, 29)
                self.assertEqual(opened.feature('Pad_Block').secondlimit_length, number)
                with self.assertRaises(universal.Refused):
                    opened.set(32, 7)
                # Numeric zero must not break full-width disambiguation.
                other = universal.open(long)
                self.assertEqual(other[32], number)
                self.assertEqual(other.find(32).routes, ())  # no supported clock
                with self.assertRaises(universal.Refused):
                    other.find('Length')

    def test_damaged_slot_never_becomes_zero(self):
        for token in (b'\xe6', b'\xe6'+pack('<d', float('nan')), b'\xea', b'\xe8\x81'):
            with self.subTest(token=token):
                raw = with_value(token)
                self.assertIsNone(sdk.decode(raw).node(32).scalar)
                part = pending149.Part(raw)
                self.assertFalse(part.unset(32))
                with self.assertRaises(pending149.Refused):
                    part.value(32)
                item, = (p for p in editor156.parameters(raw) if p['serial'] == 32)
                self.assertIsNone(item['value'])
                self.assertFalse(item['compact'] or item['editable'])


class Earlier(TestCase):
    def test_every_form_reports_numbers_without_a_writable_offset(self):
        for magic, version in ((b'SPEC', 19), (b'OSMN', 22), (b'OSMB', 24)):
            source = magic+whole(version)[4:]
            for tag, number in CASES:
                with self.subTest(magic=magic, tag=tag):
                    spec = source.replace(b'\xe6'+pack('<d', 20.), bytes([tag]))
                    raw = container(spec=spec)
                    node, = sdk.decode_spec(spec).dimensions(include_compact=True)
                    self.assertEqual((node.scalar.value, node.scalar.offset), (number, None))
                    param, = universal.open(raw, _split=split).parameters
                    self.assertEqual((param.value, param.compact, param.routes), (number, True, ()))
                    with self.assertRaises(elder167.Refused):
                        elder167.edit(raw, 3, 5, split)
                    with self.assertRaises(elder167.Refused):
                        elder167.verify(raw, raw, 3, 5, split)

    def test_binary64_zero_and_invalid_numbers(self):
        for number in (0., 1., -1.):
            spec = whole(19).replace(pack('<d', 20.), pack('<d', number))
            param, = universal.open(container(spec=spec), _split=split).parameters
            self.assertEqual((param.value, param.compact, param.routes), (number, False, ('pending',)))
        for number in (float('nan'), float('inf')):
            spec = whole(19).replace(pack('<d', 20.), pack('<d', number))
            with self.assertRaises(ValueError):
                sdk.decode_spec(spec)
            with self.assertRaises(universal.Refused):
                universal.open(container(spec=spec), _split=split).parameters
