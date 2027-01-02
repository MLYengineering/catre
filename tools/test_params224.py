"""Parameters and formulas in a written part, held against the readers made from public parts."""
from importlib.util import find_spec
import unittest
from unittest import mock

from catre import studio
from tools import built226, combine196, native212, params224, recipes194, rows172, seen187
from tools.formulas246 import relations
from tools.test_native212 import BLOCK, plan, side


def F(body, *on):
    return dict(body=body, on=list(on))


PARAMETERS = [dict(name='Width', kind='LENGTH', value=60), dict(name='Height', kind='LENGTH', value=20, formula=F('#1_ /3', 'Width')), dict(name='N', kind='Integer', value=3),
              dict(name='Turn', kind='ANGLE', value=90), dict(name='Part', kind='Real', value=0.25)]
PAD = dict(BLOCK, ties=[['length', 'e0', 60], ['angle', 'e0', 'e1', 90]], formulas=dict(to=F('#1_ ', 'Height'), tie0=F('#1_ ', 'Width'), tie1=F('#1_ ', 'Turn')))
HOLE = dict(kind='hole', name='H', x=-20, y=-20, diameter=5, depth=8, counterbore=[9, 3], formulas=dict(diameter=F('#1_ /12', 'Width'), depth=F('#1_ -12mm', 'Height'), head0=F('#1_ +4mm', 'Height2')))
ROW = dict(kind='rectpattern', name='R', axis='X', sense=1, count=3, step=15, formulas=dict(count=F('#1_ ', 'N'), step=F('#1_ *#2_ ', 'Width', 'Part')))
ROUND = dict(kind='fillet', name='F', radius=2, edges=[[side('Pad.1', [-30, -30], [30, -30]), side('Pad.1', [30, -30], [30, 30])]], formulas=dict(radius=F('#1_ /10', 'Height')))


def design(*ops, parameters=PARAMETERS):
    return dict(plan(list(ops)), parameters=parameters)


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Written(unittest.TestCase):
    def hole(self):
        return dict(HOLE, formulas={k: v for k, v in HOLE['formulas'].items() if k != 'head0'})

    def test_every_formula_is_read_as_settled_and_gives_the_stored_number(self):
        raw, report = studio.write(design(PAD, self.hole(), ROW, ROUND), 'specification')
        self.assertEqual((report['parameters'], report['formulas'], report.get('formulas_left')), (5, 9, None))
        found = relations(raw)
        self.assertEqual(len(found), 9)
        for one in found:
            self.assertEqual((one['on'], one['state'], one['findings']), (True, 'settled', []), one['body'])
        self.assertEqual(sorted(f['result'] for f in found), ['ANGLE', 'Integer']+['LENGTH']*7)

    def test_the_part_is_sound_for_the_other_readers(self):
        raw = studio.write(design(PAD, self.hole(), ROW, ROUND), 'specification')[0]
        self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))
        self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
        # No input is older or newer than what its relation last saw of it.
        spec = rows172.specification(raw)
        self.assertEqual([f[0]['kind'] for f in seen187.inputs(seen187.read(spec)) if seen187.verdict(f[2], f[3]) in ('later', 'earlier')], [])
        back, notes = studio.read(raw)
        self.assertEqual((notes, back.get('formulas'), studio.agrees(studio.checked(design(PAD, self.hole(), ROW, ROUND)), back)), ([], None, []))

    def test_they_are_read_with_what_they_drive(self):
        raw = studio.write(design(PAD, self.hole(), ROW, ROUND), 'specification')[0]
        back = studio.read(raw)[0]
        self.assertEqual([(p['name'], p['kind'], p['value']) for p in back['parameters']], [(p['name'], p['kind'], p['value']) for p in PARAMETERS])
        where = lambda w: w.get('name') or (f'{w["op"][0]}.{w["dimension"]}' if 'op' in w else 'sketch')
        self.assertEqual([(where(r['to']), r['body'], [where(w) for w in r['on']]) for r in back['relations']],
                         [('Height', '#1_ /3', ['Width']), ('Pad.1.to', '#1_ ', ['Height']), ('sketch', '#1_ ', ['Width']), ('sketch', '#1_ ', ['Turn']), ('H.diameter', '#1_ /12', ['Width']),
                          ('H.depth', '#1_ -12mm', ['Height']), ('R.count', '#1_ ', ['N']), ('R.step', '#1_ *#2_ ', ['Width', 'Part']), ('F.radius', '#1_ /10', ['Height'])])
        # The same text in the reader made from public parts, and what both take for the number.
        self.assertEqual([(r['body'], r['to']['value']) for r in back['relations']], [(r['body'], r['stored']) for r in relations(raw)])
        # One that is switched off drives nothing. One with an unknown value beside it is counted.
        rows = native212.Rows(raw)
        first, second = [s for s, o in rows.rows.items() if o['kind'] == 'RelationExpFct'][:2]
        rows.rows[rows.link(first, 'active')]['parameter']['value'] = 1
        text = rows.link(second, 'expression')
        rows.rows[text]['fields'] = [f for f in rows.rows[text]['fields'] if f['name'] != 'body']
        back = studio.read(rows.raw())[0]
        self.assertEqual((len(back['relations']), back['formulas']), (7, 1))

    def test_the_rows_of_one_formula(self):
        rows = native212.Rows(studio.write(design(PAD), 'specification')[0])
        home = next(s for s, o in rows.rows.items() if o['kind'] == 'ParameterSet')
        sets = next(s for s, o in rows.rows.items() if o['kind'] == 'RelationSet')
        self.assertEqual(rows.link(2, '_FtrList')[-2:], [home, sets])
        self.assertEqual([rows.field(s, 'name')['value'] for s in rows.link(home, 'Components')], [p['name'] for p in PARAMETERS])
        self.assertEqual([(rows.rows[s]['flag'], rows.rows[s]['role'], rows.rows[s]['parameter']['type']) for s in rows.link(home, 'Components')],
                         [(8, 'LENGTH', 150), (8, 'LENGTH', 150), (8, 'Integer', 157), (8, 'ANGLE', 150), (8, 'Real', 136)])
        for s in rows.link(sets, 'Components'):
            target, = rows.link(s, 'paramout')
            self.assertEqual((rows.link(s, 'expression'), rows.link(s, 'active'), rows.link(s, 'Components'), rows.link(target, 'Valby')), (s-1, s+1, [s+1], s))
            self.assertEqual(rows.rows[s+1]['parameter']['value'], 2)
            self.assertEqual((rows.field(s, 'paramin')['marker'], rows.field(s, 'paramout')['marker'], rows.field(target, 'Valby')['marker']), (0xf4, 0xe8, 0xd4))

    def test_a_formula_that_gives_another_number_is_left_out_and_told(self):
        op = dict(BLOCK, formulas=dict(to=F('#1_ /2', 'Width')))
        raw, report = studio.write(design(op), 'specification')
        self.assertEqual((report['formulas'], report['formulas_left']), (1, ['Pad.1, to: its formula gives 30, and it is 20']))
        # A bare number beside a length is in metres for CATIA.
        report = studio.write(design(dict(BLOCK, formulas=dict(to=F('#1_ -40', 'Width')))), 'specification')[1]
        self.assertEqual(report['formulas_left'], ['Pad.1, to: its formula gives -39940, and it is 20'])

    def test_a_formula_that_leads_out_of_the_part_leaves_the_part_readable(self):
        # Seven public designs hold an input or a target in another document. Such a link is a dict, and the part did not open.
        raw, real = studio.write(design(PAD, self.hole(), ROW, ROUND), 'specification')[0], studio._opened
        out = dict(document=2, serial=7)
        for field, links in (('paramin', lambda old: [(out, 0)]), ('paramout', lambda old: out), ('active', lambda old: out), ('expression', lambda old: out)):
            def opened(given):
                doc = real(given)
                s = min(q for q, o in doc.objects.items() if o['kind'] == 'RelationExpFct')
                doc.links[s]['links'][field] = links(doc.links[s]['links'].get(field))
                return doc
            with self.subTest(field), mock.patch.object(studio, '_opened', opened):
                back, _ = studio.read(raw)
            self.assertEqual((len(back['operations']), back.get('formulas'), len(back['relations'])), (4, None, 9) if field == 'active' else (4, 1, 8))
        with mock.patch.object(params224, 'read', side_effect=TypeError('whatever')):
            back, _ = studio.read(raw)
        self.assertEqual((len(back['operations']), back['formulas'], back.get('relations')), (4, 9, None))

    def test_what_is_refused_and_what_is_saved_all_the_same(self):
        for op, why in ((dict(BLOCK, formulas=dict(to=F('#1_ ', 'X'))), 'not there'), (dict(BLOCK, formulas=dict(radius=F('#1_ ', 'Width'))), 'no dimension'), (dict(BLOCK, formulas=dict(tie4=F('#1_ ', 'Width'))), 'no dimension'),
                        (dict(BLOCK, formulas=dict(to=F('#2_ ', 'Width'))), 'places'), (dict(BLOCK, formulas=dict(to=F('#1_ ;', 'Width'))), 'sign'), (HOLE, 'not there')):
            with self.subTest(why), self.assertRaisesRegex(studio.Refused, why):
                studio.write(design(*([op] if op['kind'] == 'pad' else [BLOCK, op])), 'specification')
        raw, report = studio.saved(design(dict(BLOCK, formulas=dict(to=F('#1_ ', 'X')))), 'specification')
        self.assertIn('not there', report['parameters_not_taken'])
        self.assertEqual(relations(raw), [])
        with self.assertRaisesRegex(studio.Refused, 'name of its own'):
            params224.checked([dict(name='A', kind='LENGTH', value=1)]*2)

    def test_a_complete_part_holds_the_numbers_alone(self):
        raw, report = studio.write(design(BLOCK, dict(kind='hole', name='H', x=10, y=5, diameter=6, depth=None, formulas=dict(diameter=F('#1_ /10', 'Width')))))
        self.assertEqual((report['route'], 'parameters' in report, relations(raw)), ('complete', False, []))


if __name__ == '__main__':
    unittest.main()
