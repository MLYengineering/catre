"""H-187. Rows of R19 and later. Runs on shipped generated parts, and on the public parts where they are present."""
import json
from pathlib import Path
import struct
import unittest

from tools import corpus187, rows172, rows187
from tools.graft172 import compact

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = sorted((ROOT/'examples').rglob('*.CATPart'))
CORPUS = (corpus187.SPEC/'corpus.json').exists()
SAME = ('kind', 'role', 'serial', 'ident', 'flag', 'owner', 'position', 'links', 'value', 'magnitude')


def frame(code, body):
    return bytes((0x7c, code))+struct.pack('<I', len(body)+6)+body


def inline(spec):
    """An R21 specification in the form of R19: no type table, each type carried by its first row."""
    doc = rows172.Spec(spec)
    order, objects, links = [], b'', b''
    for i, ((a, b), (c, d)) in enumerate(zip(doc.spans, doc.link_spans)):
        o, link, tokens, more = doc.row(i)
        tag = next((t for t in tokens if t.kind == 'tag'), None)
        if tag is None or not 1 <= tag.value <= len(doc.types):
            head = spec[a+13:tag.start-1]+b'\x02\x81' if tag else spec[a+13:o['frames'][1][1]]
            new = 0
        else:
            record = doc.types[tag.value-1]             # number, E5 and the record, E6 81
            if tag.value in order:
                body = b'\xfd'+compact(order.index(tag.value)+1)
            else:
                order.append(tag.value)
                body = record[1:-2]+record[:1]
            new = order.index(tag.value)+1
            head = spec[a+13:tag.start-1]+b'\x02'+body
        end = o['frames'][1][1]
        objects += frame(5, spec[a+6:a+7]+frame(6, head)+spec[end:b])
        mark = next((t for t in more if t.kind == 'tag'), None)
        if mark:
            links += frame(9, bytes((spec[c+6] & ~4 | 2,))+compact(new)+spec[mark.end:d])
        else:
            links += spec[c:d]
    at = doc.types_at
    out = spec[:at]+rows187.EMPTY_TABLE+spec[doc.count_at[0]:doc.count_at[1]]+frame(4, objects+b'\xde')+frame(8, links)
    out += spec[doc.links_end:doc.visual_end]+b'\xfe'
    directory = len(out)
    out = bytearray(out+spec[doc.directory:])
    struct.pack_into('<I', out, at-4, directory)
    out[4] = 0x81+31
    return bytes(out)


def early(spec):
    """The same in the form of R18: no kind, another order in the header, and the type of each row (H-187)."""
    made = inline(spec)
    doc, objects = rows187.Spec(made), b''
    for i, (a, b) in enumerate(doc.spans):
        o, _, tokens, _ = doc.row(i)
        at = lambda kind, role: next(made[t.start:t.end] for t in tokens if t.kind == kind and t.role == role)
        r = rows187.Row(made, next(t.end for t in tokens if t.kind == 'ident' and t.role == 'own'), b, [])
        end, mark = o['frames'][1][1], (r.compact(), r.compact(), r.p)[2]
        head = at('word', 'role')+compact(o['ident'])+compact(o['second'])+compact(o['third'])+b'\x80\1\2\3\4\x49'
        head += bytes((o['flag'] & ~1 | bool(o['flag'] & 8), 0))+(compact(o['extra']) if o['flag'] & 8 else b'')+b'\xea'+struct.pack('<I', o['serial'])
        objects += frame(5, made[a+6:a+7]+frame(6, head+made[mark:mark+1]+b'\x81'+made[mark+1:end])+made[end:b])
    out = made[:doc.objects_at]+frame(4, objects+b'\xde')+made[doc.links_at:doc.directory]
    directory = len(out)
    out = bytearray(out+made[doc.directory:])
    struct.pack_into('<I', out, doc.types_at-4, directory)
    out[4] = 0x81+30
    return bytes(out)


class Shipped(unittest.TestCase):
    def test_kinds_of_r18_by_their_types(self):
        for name in ('native/K5_13', 'ladder/L3_blind'):
            spec = rows172.specification((ROOT/f'examples/{name}.CATPart').read_bytes())
            old, new = rows172.Spec(spec), rows187.Spec(early(spec))
            self.assertTrue(new.early and new.inline)
            for i in range(len(old.spans)):
                (o, link, _, _), (p, more, _, _) = old.row(i), new.row(i)
                self.assertEqual(p['kind'], o['kind'] if 1 <= o['tag'] <= len(old.types) else o['role'])
                self.assertEqual((link['links'], *(o.get(k) for k in SAME[1:] if k != 'flag')), (more['links'], *(p.get(k) for k in SAME[1:] if k != 'flag')))

    def test_a_type_nobody_met_has_no_kind(self):
        body = old = bytes.fromhex('110309dc64110000011e35dc47a1000000010700000005000904000000000c0000000000000000000004f9d23248')
        self.assertEqual(rows187.kind_of(old), 'MechanicalPart')
        for body in (old[:25]+b'\5'+old[26:], old[:2]+b'\0'+old[3:], old[:-1], old[:18]+b'\x14'+old[19:]):
            self.assertIsNone(rows187.kind_of(body))

    def test_r21_reads_as_before(self):
        self.assertTrue(SHIPPED)
        for path in SHIPPED:
            spec = rows172.specification(path.read_bytes())
            if spec is None or spec[:4] != b'OSMX':
                continue
            old, new = rows172.Spec(spec), rows187.Spec(spec)
            for i in range(len(old.spans)):
                a, b = old.row(i), new.row(i)
                self.assertEqual({k: a[0].get(k) for k in SAME}, {k: b[0].get(k) for k in SAME})
                self.assertEqual({k: a[1].get(k) for k in SAME}, {k: b[1].get(k) for k in SAME})

    def test_types_carried_by_rows(self):
        spec = rows172.specification((ROOT/'examples/native/K5_13.CATPart').read_bytes())
        made = inline(spec)
        with self.assertRaises(rows172.Stop):
            rows172.Spec(made)
        old, new = rows172.Spec(spec), rows187.Spec(made)
        self.assertTrue(new.inline)
        brought = 0
        for i in range(len(old.spans)):
            (o, link, _, _), (p, more, _, _) = old.row(i), new.row(i)
            brought += p.get('brings_type', False)
            self.assertEqual({k: o.get(k) for k in SAME}, {k: p.get(k) for k in SAME})
            self.assertEqual(link['links'], more['links'])
            self.assertEqual(old.types[o['tag']-1][6:-2] if 1 <= o.get('tag', 0) <= len(old.types) else None,
                             new.types[p['tag']-1][1] if p.get('tag') else None)
        self.assertEqual(brought, len(new.types))

    def test_a_row_out_of_order_reads_the_same(self):
        made = inline(rows172.specification((ROOT/'examples/native/K5_13.CATPart').read_bytes()))
        last = len(rows187.Spec(made).spans)-1
        doc = rows187.Spec(made)
        first = doc.row(last)[0]
        self.assertEqual(doc.row(last)[0]['tag'], first['tag'])
        types = len(doc.types)
        doc.row(3)
        self.assertEqual(len(doc.types), types)

    def test_a_stamp_written_short(self):
        """A stamp below 5,120 takes one or two bytes, as every number does."""
        spec = rows172.specification((ROOT/'examples/native/K5_13.CATPart').read_bytes())
        doc = rows187.Spec(spec)
        a, b = doc.spans[5]
        o, _, tokens, _ = doc.row(5)
        stamp = next(t for t in tokens if t.kind == 'stamp' and t.role == 'head')
        self.assertEqual(stamp.end-stamp.start, 5)
        row = bytearray(spec[a:stamp.start]+b'\xd5\xe0'+spec[stamp.end:b])
        struct.pack_into('<I', row, 2, len(row))
        struct.pack_into('<I', row, 9, struct.unpack_from('<I', row, 9)[0]-3)
        found = rows187.Row(bytes(row), 0, len(row), doc.words, list(doc.types)).object()
        self.assertEqual({k: found.get(k) for k in ('kind', 'role', 'serial', 'ident')}, {k: o.get(k) for k in ('kind', 'role', 'serial', 'ident')})
        row[11+stamp.start-a-11] = 0xfe             # no number at all
        with self.assertRaises(rows187.Stop):
            rows187.Row(bytes(row), 0, len(row), doc.words, list(doc.types)).object()

    def test_a_type_that_no_row_brought_is_refused(self):
        made = bytearray(inline(rows172.specification((ROOT/'examples/native/K5_13.CATPart').read_bytes())))
        doc = rows187.Spec(bytes(made))
        for i, (a, b) in enumerate(doc.spans):
            o, _, tokens, _ = doc.row(i)
            tag = next((t for t in tokens if t.kind == 'tag' and t.end-t.start == 1), None)
            if tag and not o.get('brings_type') and made[tag.start-1] == 0xfd:
                made[tag.start] = 0xd0
                with self.assertRaises(rows187.Stop):
                    rows187.Spec(bytes(made)).row(i)
                return
        self.fail('no later row names a type')


@unittest.skipUnless(CORPUS, 'the public parts are not here')
class Public(unittest.TestCase):
    def test_slice(self):
        record = json.loads((ROOT/'state/h187.json').read_text())['releases']
        held = corpus187.parts(('R19',))
        for key in sorted(held)[::200]:
            doc, rows, bad = corpus187.rows(key)
            self.assertLess(bad, 3)
            serials = {o['serial'] for o, _ in rows}
            self.assertGreaterEqual(doc.count, max(serials))
            self.assertTrue(all(link['owner'] in serials for _, link in rows if link['owner'] is not None))
        self.assertEqual(record['R19']['parts'], len(held))


if __name__ == '__main__':
    unittest.main()
