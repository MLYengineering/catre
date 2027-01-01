"""Names of faces in rows of kind BrpLocation. The bytes are made here after the layout in formats/h190.md."""
import struct
from unittest import TestCase, main

from tools import early_names as E, names190


def number(n):
    return bytes([n+0x81]) if n < 0x50 else bytes([0xd1+n//256, n % 256])


def row(serial, owner, maker, key, kids=(), lead=b'\x10', size=b'\x85'):
    text = b'' if key is None else bytes(ord(c)+0x81 & 0xff for c in key)
    words = b'\xd5\xd6'
    body = b'\x03'+words+b'\xea'+struct.pack('<I', serial)+b'\x81\x00\x82\x81\x00\x82'+b'\xec'
    body += (b'\x81'*4+size+bytes([0x81+len(text)])+b'\x81'*3+text+b'\x81\x20\xdd\x00\x81' if key is not None else b'\x81'*6+b'\x20\xdd\x00\x81')+b'\x83\x8b\x86'
    obj = b'\x7c\x05'+struct.pack('<I', len(body)+6)+body
    link = lead+number(owner)+b'\x82'+b'\xd7\xd5'+b'\x82'+number(maker)+bytes([0x81+len(kids)])+b''.join(map(number, kids))+b'\x06'
    link = b'\x7c\x09'+struct.pack('<I', len(link)+6)+link
    return obj, link


def rows(*made):
    data, found = b'', []
    for serial, *rest in made:
        more = rest.pop() if isinstance(rest[-1], dict) else {}
        obj, link = row(serial, *rest, **more)
        a, b = len(data), len(data)+len(obj)
        found.append((dict(serial=serial, kind='BrpLocation', role='CATEarlySpecBrpLocation', opaque=True, frames=[(a, b)]), dict(frames=[(b, b+len(link))])))
        data += obj+link
    return found, data


class Names(TestCase):
    def test_the_end_of_a_pad_and_a_side(self):
        found, data = rows((20, 19, 7, '2'), (30, 29, 7, '0', (31,)), (31, 30, 300, '5'))
        self.assertEqual(E.trees(found, data), {20: (19, ('E', 7, '2')), 30: (29, ('E', 7, '0', ('E', 300, '5'))), 31: (30, ('E', 300, '5'))})
        out = {o['serial']: (o, link) for o, link in E.rows(found, data)}
        o, link = out[30]
        self.assertEqual((o['kind'], link['owner']), ('ShortBrpLocation', 29))
        self.assertEqual(names190.parse(o['fields'][0]['value'], link['links']['_SpecList']), ('E', 7, '0', ('E', 300, '5')))

    def test_r17_leaves_out_a_byte(self):
        found, data = rows((20, 300, 7, '1', dict(lead=b'\xfe')))
        self.assertEqual(E.trees(found, data), {20: (300, ('E', 7, '1'))})

    def test_what_does_not_read_stays_a_short_row(self):
        found, data = rows((20, 19, 7, '0', (21,)), (40, 39, 8, '2'))           # 21 is not there
        self.assertEqual(set(E.trees(found, data)), {40})
        obj, link = row(20, 19, 7, '2')
        self.assertIsNone(E.early(obj, link[:-1]+b'\x07'))                      # not read to its end
        self.assertIsNone(E.early(obj.replace(b'\x20\xdd', b'\x21\xdd'), link))
        self.assertEqual(E.rows([(dict(serial=1, kind='Pad', role='Pad', frames=[(0, 9)]), {})], data), [])

    def test_a_name_within_itself_ends(self):
        found, data = rows((20, 19, 7, '0', (20,)))
        self.assertEqual(E.trees(found, data), {})


if __name__ == '__main__':
    main()
