"""H-237. Rows of R17 and R18. A shipped R21 part is written in their forms and read back. No corpus is needed,
the last class uses it where it is present."""
import json
from pathlib import Path
import struct
import unittest

from tools import corpus187, early237, empty192, rows172, rows187
from tools.graft172 import compact, word_ref
from tools.test_rows187 import SHIPPED, frame, inline

ROOT = Path(__file__).resolve().parents[1]
PART = ROOT/'examples/native/K5_13.CATPart'
CORPUS = (corpus187.SPEC/'corpus.json').exists()
SAME = ('kind', 'role', 'serial', 'ident', 'second', 'third', 'flag', 'extra', 'mark', 'tag', 'value', 'magnitude')
LINK = ('owner', 'position', 'extra', 'tag', 'kind_name', 'links')
OTHER = bytes.fromhex('1103'+'77'*16+'07000000050009'+'05000000'+'000c00000000000000000000')+b'\x04abcd'


def older(spec, version, names=(), table=rows187.EMPTY_TABLE, untyped=(), head_bits=0):
    """An R19 specification in the form of R18 (version 30) or R17 (version 28), from H-162, H-164 and H-187."""
    doc = rows187.Spec(spec)
    word = lambda text: word_ref(doc.words.index(text))
    objects = links = b''
    for i, ((a, b), (c, d)) in enumerate(zip(doc.spans, doc.link_spans)):
        o, link, tokens, _ = doc.row(i)
        end = o['frames'][1][1]
        stamp = next(t.start for t in tokens if t.kind == 'serial')+4
        after = stamp+18 if spec[stamp:stamp+2] == b'\xfe\xf6' else stamp+6
        at = a+13+spec[a+13:end].rindex(bytes((o['mark'],))+(b'\xe5' if o.get('brings_type') else b'\xfd' if o['tag'] else b'\x81'))
        brought = b'\x81' if i in untyped else spec[at+1:end]
        head = word(o['role'])+b''.join(compact(o[k]) for k in ('ident', 'second', 'third'))+spec[stamp:after]
        head += bytes((o['flag'] & 4 | (o['flag'] & 8) >> 3, 0))+(compact(o['extra']) if 'extra' in o else b'')
        head += b'\xea'+struct.pack('<I', o['serial'])+bytes((o['mark'],))
        mine = names if i == 1 else ()
        head += compact(len(mine))+b''.join(map(word, mine))+brought
        objects += frame(5, spec[a+6:a+7]+frame(6, head)+spec[end:b])
        rest = spec[link['frames'][1][0]:d]
        if version > 28:
            links += spec[c:d]
            continue
        number = lambda key: b'\xfe' if link.get(key) is None else compact(link[key])
        tag = 0 if i in untyped else o['tag']
        bits = head_bits | (4 if link['owner'] is not None or not tag else 0) | (2 if 'extra' in link else 0)
        head = bytes((tag << 4 | bits,)) if tag < 16 else bytes((bits,))+b'\xfd'+compact(tag)
        if i in untyped:
            head += b'\xe5'+struct.pack('<I', len(OTHER))+OTHER+b'\xa2'
        elif not tag:
            head += b'\xfe\xfe'+word(link['kind_name'])
        head += (compact(link['extra']) if 'extra' in link else b'')+(number('owner') if bits & 4 else b'')+number('position')
        links += frame(9, head+rest)
    start = bytearray(spec[:doc.types_at-4])
    start[4] = 0x81+version
    body = table+spec[slice(*doc.count_at)]+frame(4, objects+b'\xde')+frame(8, links)+spec[doc.links_end:doc.visual_end]+b'\xfe'
    return bytes(start)+struct.pack('<I', len(start)+4+len(body))+body+spec[doc.directory:]


def rows(spec):
    doc = rows187.Spec(spec)
    return doc, [doc.row(i)[:2] for i in range(len(doc.spans))]


def pick(found):
    return [({k: o.get(k) for k in SAME}, {k: link.get(k) for k in LINK}) for o, link in found]


class Made(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r19 = inline(rows172.specification(PART.read_bytes()))
        cls.doc, cls.rows = rows(cls.r19)

    def test_both_forms_say_what_r19_says(self):
        """The same rows, the kind from the type alone, and every fact of H-237 on them."""
        for version in (28, 30):
            doc, found = rows(older(self.r19, version))
            self.assertEqual(doc.early, version)
            self.assertEqual(pick(found), pick(self.rows))
            facts = list(early237.facts(found, doc.count))
            self.assertEqual([f for f in facts if not f[2]], [])
            self.assertGreater(len({f[0] for f in facts}), 14)

    def test_more_than_fifteen_types_need_the_long_head(self):
        _, found = rows(older(self.r19, 28))
        self.assertTrue(any(o['tag'] > 15 and link['head'] >> 4 == 0 for o, link in found))

    def test_written_in_the_form_of_r19(self):
        for version in (28, 30):
            spec = early237.later(older(self.r19, version))
            doc, found = rows(spec)
            self.assertFalse(doc.early)
            self.assertEqual(pick(found), pick(self.rows))
            self.assertEqual(len(empty192.read(spec)['rows']), len(self.rows))         # a second reader of R19
        with self.assertRaises(rows187.Stop):
            early237.later(self.r19)

    def test_each_form_is_refused_under_another_version(self):
        for version, said in ((28, 30), (28, 31), (30, 28), (30, 31)):
            spec = bytearray(older(self.r19, version))
            spec[4] = 0x81+said
            with self.assertRaises(rows187.Stop, msg=(version, said)):
                rows(bytes(spec))
        spec = bytearray(self.r19)
        spec[4] = 0x81+30
        with self.assertRaises(rows187.Stop):
            rows(bytes(spec))

    def test_a_link_row_repeats_the_type_of_its_object(self):
        spec = bytearray(older(self.r19, 28))
        doc, found = rows(bytes(spec))
        i = next(i for i, (o, _) in enumerate(found) if 1 < o['tag'] < 15)
        spec[doc.link_spans[i][0]+6] += 0x10
        with self.assertRaisesRegex(rows187.Stop, 'type of the link row'):
            rows187.Spec(bytes(spec)).row(i)

    def test_a_bit_nobody_has_seen_stops(self):
        with self.assertRaisesRegex(rows187.Stop, 'link head bits'):
            rows(older(self.r19, 28, head_bits=8))

    def test_a_byte_left_over_stops(self):
        spec = bytearray(older(self.r19, 28))
        doc, found = rows(bytes(spec))
        i = next(i for i, (o, link) in enumerate(found) if link.get('position') is None and link['owner'] is not None)
        at = found[i][1]['frames'][1][0]-1
        self.assertEqual(spec[at], 0xfe)                # no second number: FE stands for it
        spec[at] = 0xff
        with self.assertRaises(rows187.Stop):
            rows187.Spec(bytes(spec)).row(i)

    def test_a_list_of_names(self):
        """The key of H-187 is this list: R19 writes its length too."""
        for version in (28, 30):
            spec = older(self.r19, version, names=('xy-plane',))
            self.assertEqual(rows(spec)[1][1][0]['names'], ['xy-plane'])
            o = rows(early237.later(spec))[1][1][0]
            self.assertEqual((o['key_number'], o['key']), (1, 'xy-plane'))

    def test_a_type_that_stands_in_the_link_row(self):
        last = len(self.rows)-1
        doc, found = rows(older(self.r19, 28, untyped=(last,)))
        o, link = found[last]
        self.assertEqual((o['tag'], o['kind'], link['type']), (0, '77'*16+':5', OTHER))
        self.assertEqual(link['owner'], self.rows[last][1]['owner'])
        self.assertEqual(rows(early237.later(doc.data))[1][last][0]['kind'], o['kind'])

    def test_a_table_of_types_made_from_others(self):
        new = b'\xe5'+struct.pack('<I', len(OTHER))+OTHER
        pad = next(t[1] for t in self.doc.types if early237.kind_of(t[1]) == 'Pad')
        old = b'\xe5'+struct.pack('<I', len(pad))+pad
        table = lambda n, body: b'\x7c\x03'+struct.pack('<I', 9+len(body))+b'\x82'+compact(n)+body+b'\xfe'
        doc, found = rows(older(self.r19, 30, table=table(1, new+old)))
        self.assertEqual(doc.made_from, {(b'\x77'*16, 5): early237.type_key(pad)})
        self.assertEqual(pick(found), pick(self.rows))
        with self.assertRaises(rows187.Stop):                   # a record without its prototype
            rows(older(self.r19, 30, table=table(1, new)))
        at, more = self.doc.types_at, table(1, new+old)         # R19 has such a table too (H-239)
        spec = lambda to: self.r19[:at-4]+struct.pack('<I', to)+more+self.r19[at+7:]
        self.assertEqual(pick(rows(spec(self.doc.directory+len(more)-7))[1]), pick(self.rows))
        with self.assertRaises(rows187.Stop):                   # the pointer in front has to lead to the dictionary
            rows(spec(self.doc.directory+len(more)-6))

    def test_kinds(self):
        """One kind per catalogue and number. The same number in another catalogue is another kind."""
        self.assertGreater(len(early237.KINDS), 270)
        by_kind = {early237.type_key(t[1]): o['kind'] for o, _ in self.rows if o['tag'] for t in [self.doc.types[o['tag']-1]]}
        self.assertEqual(by_kind, {k: early237.KINDS[k] for k in by_kind})
        catalogues = [c for c, n in early237.KINDS if n == 4]
        self.assertGreater(len({early237.KINDS[c, 4] for c in catalogues}), 3)
        self.assertEqual(early237.kind_of(OTHER), '77'*16+':5')
        with self.assertRaises(rows187.Stop):
            early237.kind_of(b'\x11\x04'+OTHER[2:])

    def test_the_facts_see_what_is_wrong(self):
        def broken(change):
            _, found = rows(older(self.r19, 28))
            change({o['serial']: (o, link) for o, link in found}, next(o['serial'] for o, _ in found if o['kind'] == 'Pocket'))
            return {name for name, _, holds in early237.facts(found) if not holds}
        end = lambda at, s: at[s][1]['links']['EndLimit']
        cases = (
            (lambda at, s: at[s][1].update(owner=999999), 'an owner is a row'),
            (lambda at, s: at[s][1]['links'].update(Profile=999999), 'a target is a row'),
            (lambda at, s: at[s][1]['links'].update(ResultIN=(s, 'ResultOUT')), 'ResultIN is the ResultOUT before'),
            (lambda at, s: at[end(at, s)][1]['links'].update(Length=s), 'a limit has a LENGTH'),
            (lambda at, s: at[s][0].update(kind='MechanicalPart'), 'one MechanicalPart'),
            (lambda at, s: next(k for o, k in at.values() if o['kind'] == 'MFparameter')['links'].update(MAvalue=s),
             'MAvalue leads to a value'),
            (lambda at, s: at[at[end(at, s)][1]['links']['Length']][0].update(kind='ANGLE'), 'the magnitude of a value is its kind'))
        for change, name in cases:
            self.assertIn(name, broken(change))


class Later(unittest.TestCase):
    def test_r19_and_later_do_not_take_the_early_way(self):
        self.assertTrue(SHIPPED)
        for path in SHIPPED:
            spec = rows172.specification(path.read_bytes())
            if spec is None or spec[:4] != b'OSMX':
                continue
            doc, found = rows(spec)
            self.assertEqual((doc.early, doc.made_from), (0, {}))
            self.assertFalse(any('early_flag' in o or 'type' in link for o, link in found))
            old = rows172.Spec(spec)
            self.assertEqual([old.row(i)[0]['flag'] for i in range(len(old.spans))], [o['flag'] for o, _ in found])


@unittest.skipUnless(CORPUS, 'the public parts are not here')
class Public(unittest.TestCase):
    def test_every_part(self):
        record = json.loads((ROOT/'state/h237.json').read_text())['versions']
        found = early237.survey()
        self.assertEqual({v: {k: r[k] for k in ('parts', 'rows', 'rows_read')} for v, r in found.items()},
                         {v: {k: r[k] for k in ('parts', 'rows', 'rows_read')} for v, r in record.items()})


if __name__ == '__main__':
    unittest.main()
