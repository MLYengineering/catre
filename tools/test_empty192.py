"""Checks for the empty part, its first sketch and its first pad (H-192)."""
import json
import unittest

from tools import empty192, profile98, rows172, rows187

T = empty192.template()
RECORD = json.loads(empty192.RECORD.read_text(encoding='utf8'))
GENERATED = sorted(p for name in ('native', 'features', 'ladder') for p in
                   (empty192.ROOT/'examples'/name).glob('*.CATPart'))


def label(doc, name):
    """The row a base label stands for."""
    names = {n: s for s, n in empty192.base_labels(doc['rows']).items()}
    return next(o for o in doc['rows'] if o['serial'] == names[name])


class Codec(unittest.TestCase):
    def test_generated_parts_mean_the_same_in_the_form_catia_writes(self):
        # None comes back with the same bytes: their dictionary is not in the order of first use, and numbers
        # below 5,120 stand in five bytes. No part CATIA wrote has either. What they say is kept.
        for path in GENERATED:
            spec = rows172.specification(path.read_bytes())
            doc = empty192.read(spec)
            again = empty192.write(doc)
            self.assertNotEqual(again, spec)
            self.assertEqual(empty192.read(again), doc)
            self.assertEqual(sorted(rows187.Spec(again).words), sorted(rows187.Spec(spec).words))

    def test_a_relation_that_takes_a_field_of_something_outside(self):
        """A formula can read a parameter of another document. Its entry has mark 9, a description and then the name."""
        from tools import session225
        case = next(c for c in session225.cases() if c.key == 'F1')
        doc = empty192.read(rows172.specification(session225.make(case)))
        row = next(o for o in doc['rows'] if o['kind'] == 'RelationExpFct')
        entry = next(v for n, v in row['link']['links'] if n == 'paramin')['entries'][0]
        entry.update(mark=9, to=dict(described='61626364', number=0), via='Width')
        again = empty192.read(empty192.write(doc))
        self.assertEqual(again['rows'], doc['rows'])
        self.assertEqual(empty192.read(empty192.write(doc), loose=True)['rows'][doc['rows'].index(row)]['link'], row['link'])

    def test_an_owner_outside(self):
        doc = empty192.instantiate(T)
        i, row = next((i, o) for i, o in enumerate(doc['rows']) if o['link'].get('head', 0) & 0x10)
        del row['link']['owner']
        row['link']['outside'] = dict(described='61626364', number=0)
        spec = empty192.write(doc)
        self.assertEqual(empty192.read(spec)['rows'][i]['link'], row['link'])
        link = rows187.Spec(spec).row(i)[1]
        self.assertEqual((link['owner'], link['outside']['number']), (None, 0))

    def test_a_kind_named_in_the_link_row_and_made_after_something_outside(self):
        doc = empty192.instantiate(T)
        i, row = next((i, o) for i, o in enumerate(doc['rows']) if o['link'].get('head') == 1)
        row['link'] = dict(row['link'], head=5, model=dict(described='61626364', number=11))
        spec = empty192.write(doc)
        self.assertEqual(empty192.read(spec)['rows'][i]['link'], row['link'])
        link = rows187.Spec(spec).row(i)[1]
        self.assertEqual((link['kind_name'], link['model']['number'], link['owner']), (row['link']['kind'], 11, None))

    def test_the_head_of_a_link_row_of_r17(self):
        """Made bytes: no type, nothing it is made after, the kind by name, an owner, no position, and no links."""
        frame, number, early = empty192.frame, empty192.number, rows187.PACKED
        read = lambda b, tag=0: empty192.Loose(b, 0, len(b), ['Kind'], [], True, early).plain_link(dict(tag=tag, fields=[]))
        end = b'\xfe'+frame(10, b'\xfe')
        self.assertEqual(read(frame(9, b'\x04\xfe\xfe\x34'+number(7)+end)), dict(head=4, kind_name='Kind', owner=7, links=[]))
        self.assertEqual(read(frame(9, b'\x34'+number(7)+end), 3), dict(head=0x34, tag=3, owner=7, links=[]))
        with self.assertRaises(empty192.ERRORS):
            read(frame(9, b'\x34'+number(7)+end), 2)                # another type than that of the object

    def test_a_byte_too_many_is_refused(self):
        spec = bytearray(empty192.write(empty192.instantiate(T)))
        at = rows187.Spec(bytes(spec)).spans[1]
        spec[at[0]+2] += 1                          # the frame of a row one byte too long
        with self.assertRaises(empty192.ERRORS):
            empty192.read(bytes(spec))

    def test_short_reals_are_numbers(self):
        self.assertEqual([empty192.real(x) for x in (1, 0, -1)], [b'\xe7', b'\xe8', b'\xe9'])
        self.assertEqual(empty192.real(25.0)[:1], b'\xe6')

    def test_a_word_no_row_uses_keeps_its_place(self):
        doc = empty192.instantiate(T)
        doc['spare'] = [[5, 'nobody uses this']]
        spec = empty192.write(doc)
        self.assertEqual(rows187.Spec(spec).words[5], 'nobody uses this')
        self.assertEqual(empty192.write(empty192.read(spec)), spec)


class Template(unittest.TestCase):
    FORMS = [dict(), dict(body='MechanicalTool', open_body=False), dict(plane='xy'), dict(plane='yz'),
             dict(plane='zx'), dict(plane='zx', radius=10), dict(plane='xy', radius=10, pad=25),
             dict(plane='yz', radius=10, pad=25, body='MechanicalTool')]

    def test_every_form_reads_to_its_last_byte(self):
        for form in self.FORMS:
            doc = empty192.instantiate(T, **form)
            spec = empty192.write(doc)
            other = rows187.Spec(spec)              # the neighbour reader, not the one that wrote
            rows = [other.row(i)[:2] for i in range(len(other.spans))]
            there = {o['serial'] for o, _ in rows}
            for o, link in rows:
                for to in link['links'].values():
                    for t in to if isinstance(to, list) else [to]:
                        self.assertIn(t[0] if isinstance(t, tuple) else t, there)
            self.assertEqual(empty192.read(spec), doc)

    def test_rows_of_each_stage(self):
        kinds = lambda **form: [o['kind'] for o in empty192.instantiate(T, **form)['rows']]
        empty = kinds(open_body=False)
        self.assertEqual(len(empty), 14)
        self.assertEqual(empty[:5], ['CATCatalogManager', 'MechanicalPart', 'HybridBody', 'DefaultValuesBag',
                                     'MechanicalPartProperties'])
        sketch = kinds(open_body=False, plane='xy')
        self.assertEqual(sketch[:14], empty)
        self.assertEqual(sketch[14:], ['PRTSketch', 'SolveManager', 'SketchSupport', '2DAxis_Origin',
                                       '2DAxis_HDirection', '2DAxis_VDirection'])
        pad = kinds(open_body=False, plane='xy', radius=10, pad=25)
        self.assertEqual(pad[:20], sketch)
        self.assertEqual(pad[20], '2DCircle')
        self.assertEqual(len(pad), 14+6+1+16)

    def test_identifiers_are_new_and_rise_towards_the_part(self):
        doc = empty192.instantiate(T, plane='xy', radius=10, pad=25)
        ids = [o['ident'] for o in doc['rows'] if o['ident']]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(max(ids), label(doc, 'part')['ident'])
        by = {o['serial']: o for o in doc['rows']}
        for o in doc['rows']:                       # what a list last saw is what its entries are called now
            for name, to in o['link']['links']:
                if isinstance(to, dict):
                    for e in to['entries']:
                        self.assertIn(e['seen'], (0, by[e['to']]['ident']))

    def test_the_three_planes(self):
        for plane, want in RECORD['template']['planes'].items():
            doc = empty192.instantiate(T, plane=plane)
            support = next(o for o in doc['rows'] if o['kind'] == 'SketchSupport')
            self.assertEqual(next(f['value'] for f in support['fields'] if f['name'] == 'DataBloc'), want)
            self.assertEqual(empty192.single(support, 'GenerElts'), label(doc, plane)['serial'])
            self.assertEqual(label(doc, plane)['role'], plane+'-plane')
            h, v = want[:3], want[3:6]
            normal = [h[1]*v[2]-h[2]*v[1], h[2]*v[0]-h[0]*v[2], h[0]*v[1]-h[1]*v[0]]
            self.assertEqual(normal, dict(xy=[0, 0, 1], yz=[1, 0, 0], zx=[0, 1, 0])[plane])

    def test_an_unknown_placeholder_is_refused(self):
        with self.assertRaises(empty192.Refused):
            empty192.fill({'serial': '$s:nobody'}, {})
        with self.assertRaises(empty192.Refused):
            empty192.instantiate(T, plane='xy', pad=25)


class Counterexamples(unittest.TestCase):
    """Each of these is a part CATIA did not write in the survey. The comparison has to say so."""
    def verdicts(self, doc):
        found, why = empty192.measure(doc, T)
        return {key[:2]: key[2] for key in found if key[0] in ('base', 'sketch', 'pad', 'plane')}, why

    def setUp(self):
        self.doc = empty192.instantiate(T, plane='zx', radius=10, pad=25)
        self.rows = {o['kind']: o for o in self.doc['rows']}

    def test_the_instance_itself_passes(self):
        got, why = self.verdicts(self.doc)
        self.assertEqual({v for k, v in got.items() if k[0] != 'plane'}, {'same'})
        self.assertFalse(why)

    def test_horizontal_direction_the_other_way(self):
        # +x looks natural for the zx plane. CATIA writes -x.
        f = next(f for f in self.rows['SketchSupport']['fields'] if f['name'] == 'DataBloc')
        f['value'] = [1, 0, 0, 0, 0, 1, 0, 0, 0]
        self.assertEqual(self.verdicts(self.doc)[0]['plane', 'zx'], 'other')

    def test_a_list_that_saw_another_identifier(self):
        part = self.rows['MechanicalPart']
        to = dict(map(tuple, part['link']['links']))['_FtrList']
        to['entries'][0]['seen'] += 1
        self.assertEqual(self.verdicts(self.doc)[0]['base', 'part'], 'other')

    def test_a_missing_field_and_a_wrong_marker(self):
        self.rows['GSMInternal']['fields'].pop()
        self.rows['Profile']['fields'][0]['marker'] ^= 0x10
        got, _ = self.verdicts(self.doc)
        self.assertEqual((got['base', 'zx.inner'], got['pad', 'profile']), ('other', 'other'))

    def test_a_pad_that_ends_at_nothing(self):
        pad = self.rows['Pad']
        pad['link']['links'] = [[n, to] for n, to in pad['link']['links'] if n != 'EndLimit']
        self.assertEqual(self.verdicts(self.doc)[0]['pad', 'pad'], 'other')


class Catalogues(unittest.TestCase):
    def test_types_lead_to_their_catalogue(self):
        for path in GENERATED:
            raw = path.read_bytes()
            doc = empty192.read(rows172.specification(raw))
            places = empty192.catalogues(profile98.catalog(raw)[1]['CATIA1/CATDocumentProperty'])
            self.assertEqual(empty192.misled(doc, places), ([], []), path.name)
            # A type number one too high leads elsewhere.
            tag = next(o['tag'] for o in doc['rows'] if o['kind'] == 'GSMPlane')
            doc['types'][tag-1][0] += 1
            self.assertEqual(len(empty192.misled(doc, places)[0]), 3)

    def test_the_template_uses_the_places_of_a_fresh_part(self):
        self.assertEqual(T['slots']['empty'], {'links': [1, 3, 7], 'MechMod.feat': 4, 'Literals.feat': 6,
                                               'CATHybridShape.feat': 8})


class Record(unittest.TestCase):
    def test_scope(self):
        s = RECORD['survey']
        self.assertEqual(s['written back'], s['read'])
        for name, row in s['R21, other producers']['rows'].items():
            self.assertGreater(max(v['producers'] for k, v in row.items() if k.startswith('same')), 5, name)

    def test_nothing_of_a_person_in_the_record(self):
        text = empty192.RECORD.read_text(encoding='utf8')
        for word in ('http', 'Users', '/home', '.CATPart', 'work/'):
            self.assertNotIn(word, text)

    def test_generated_parts_against_the_template(self):
        self.assertEqual(empty192.generated(T), RECORD['generated'])


class Corpus(unittest.TestCase):
    def setUp(self):
        from tools import corpus187
        if not (corpus187.SPEC/'corpus.json').exists():
            self.skipTest('no corpus')
        self.corpus = corpus187

    def test_the_template_is_what_the_three_sources_give(self):
        self.assertEqual(empty192.teach(self.corpus), T)

    def test_a_sample_is_written_back(self):
        held = self.corpus.parts({'R19', 'R20', 'R21', 'R32'}, most=60_000)
        read = same = 0
        for key in sorted(held)[::50]:
            spec = self.corpus.spec(key)
            try:
                doc = empty192.read(spec)
            except empty192.ERRORS:
                continue
            read += 1
            same += empty192.write(doc) == spec
        self.assertGreater(read, 30)
        self.assertEqual(read, same)

    def test_an_empty_part_of_another_producer_row_by_row(self):
        # The only part without a body, a solid or a feature outside the two designs the template came from.
        held = self.corpus.parts({'R19'}, most=3000)
        found = [k for k in held if sum(1 for _ in empty192.read(self.corpus.spec(k))['rows']) == 14]
        self.assertEqual(len(found), 1)
        got, _ = empty192.measure(empty192.read(self.corpus.spec(found[0])), T)
        same = {k[1] for k in got if k[0] == 'base' and k[2].startswith('same')}
        self.assertLessEqual({'body', 'bag', 'properties', 'part', 'xy.inner', 'yz.inner', 'zx.inner'}, same)


if __name__ == '__main__':
    unittest.main()
