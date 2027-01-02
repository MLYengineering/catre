"""H-224, bodies. Several bodies with Add and Remove: written, read back, and checked against public parts."""
import copy
import json
import os
from pathlib import Path
import unittest

from catre import studio
from tools import body224, catalog151, constraints191, native212, recipes194, rows172, seen187, table188, unbuilt193
try:
    from tools import combine196, place198
except ImportError:
    combine196 = place198 = None

LINK, LIST = native212.LINK, native212.LIST
rect = lambda x, y, w, h: dict(points=[[x, y], [x+w, y], [x+w, y+h], [x, y+h]])
pad = lambda name, profile, a, b, kind='pad', **more: {'kind': kind, 'name': name, 'from': a, 'to': b, 'profile': profile, **more}
body = lambda name: dict(kind='body', name=name)
take = lambda kind, name, of, **more: dict(kind=kind, name=name, body=of, **more)
side = lambda feature, *at: dict(feature=feature, face='side', **({'at': list(at)} if at else {}))
top = lambda feature: dict(feature=feature, face='end')
plan = lambda ops: dict(schema=studio.SCHEMA, name='T', operations=copy.deepcopy(ops))
BLOCK = pad('Pad.1', rect(-30, -20, 60, 40), 0, 10)
ROD = [body('Body.2'), pad('Pad.2', dict(circle=[0, 0, 8]), 0, 30)]
DESIGNS = dict(
    add=[BLOCK, *ROD, take('add', 'Add.1', 'Body.2')],
    # A cut and a pad stand between two operations. The fillet lies where the added rod leaves the block.
    both=[BLOCK, pad('Pocket.1', dict(circle=[20, 10, 4]), 0, 5, 'pocket'), *ROD, dict(kind='hole', name='Hole.1', x=0, y=0, diameter=5, depth=None), take('add', 'Add.1', 'Body.2'),
          pad('Pad.3', rect(-30, -20, 5, 40), 10, 15), body('Body.3'), dict(kind='shaft', name='Shaft.1', plane='YZ', profile=rect(0, 0, 6, 10)), take('remove', 'Remove.1', 'Body.3'),
          dict(kind='fillet', name='EdgeFillet.1', radius=1, edges=[[top('Pad.1'), side('Pad.2')]])],
    # Two bodies nothing takes, and one that is taken although it was begun first.
    beside=[BLOCK, *ROD, body('Left'), pad('Pad.4', rect(100, 0, 10, 10), 0, 10), dict(kind='chamfer', name='Chamfer.1', length=1, edges=[[top('Pad.4'), side('Pad.4', [100, 0], [110, 0])]]),
            body('Right'), pad('Pad.5', rect(-120, 0, 9, 9), 0, 9), pad('Pocket.5', rect(-118, 2, 3, 3), 0, 9, 'pocket'), dict(kind='mirror', name='Mirror.1', plane='YZ'), take('remove', 'Remove.1', 'Body.2')],
    ring=[BLOCK, body('Ring'), pad('Pad.2', dict(circle=[0, 0, 15]), 5, 12), dict(kind='hole', name='Hole.1', x=10, y=0, diameter=3, depth=None), dict(kind='circpattern', name='CircPattern.1', axis='Z', count=5), take('remove', 'Remove.1', 'Ring')],
    # A head as of a screw: a further body is cut to what it has in common with a third one, goes on, and is then taken.
    within=[BLOCK, *ROD, body('Body.3'), pad('Pad.3', rect(-6, -6, 12, 12), -5, 40), take('intersect', 'Intersect.1', 'Body.3', into='Body.2'), pad('Pad.4', rect(-3, -3, 6, 6), 25, 40),
            body('Body.4'), pad('Pad.5', rect(-1, -9, 2, 18), 28, 45), take('remove', 'Remove.1', 'Body.4', into='Body.2'), take('add', 'Add.1', 'Body.2'), pad('Pad.6', rect(-30, -20, 5, 40), 10, 15)],
    common=[BLOCK, *ROD, take('intersect', 'Intersect.1', 'Body.2')],
    # The PartBody begins with a body, and stays empty.
    first=[*ROD, take('add', 'Assemble.1', 'Body.2'), pad('Pad.1', rect(-30, -20, 60, 40), 0, 10), dict(kind='fillet', name='EdgeFillet.1', radius=1, edges=[[top('Pad.1'), side('Pad.2')]])],
    empty=[*ROD, pad('Pad.3', rect(-4, -4, 8, 8), 30, 35), body('Body.3'), dict(kind='shaft', name='Shaft.1', plane='YZ', profile=rect(0, -40, 6, 10))],
)


class Writes(unittest.TestCase):
    """studio.write refuses a part that does not read back as its plan, so each part here was compared."""
    @classmethod
    def setUpClass(cls):
        cls.parts = {n: studio.write(plan(ops))[0] for n, ops in DESIGNS.items()}

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_combinations_are_those_of_public_parts(self):
        shipped = Path('examples/native/K5_13.CATPart').read_bytes()
        known = {f[0] for f in combine196.check_part(shipped)}
        self.assertEqual(known, {'mesh'})
        for name, raw in self.parts.items():
            self.assertLessEqual({f[0] for f in combine196.check_part(raw)}, known, name)

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_every_row_passes_the_other_checks(self):
        table = table188.recorded()
        for name, raw in self.parts.items():
            self.assertEqual([(k, f) for _, k, f in recipes194.check(raw) if f], [], name)
            spec = rows172.specification(raw)
            self.assertEqual([f for f in table188.judge(spec, table)[0] if f[0] == 'contradiction'], [], name)
            self.assertEqual([(o['kind'], f) for o, f, n, i, _ in seen187.inputs(seen187.read(spec)) if seen187.verdict(n, i) in ('later', 'earlier')], [], name)
            self.assertEqual({r: v for r, v in constraints191.check(constraints191.Part(spec))[0].items() if v[0] != v[1]}, {}, name)
            self.assertEqual([j[:3] for j in place198.judge(place198.Part.read(raw)) if j[2] is not None and j[2] > place198.CLOSE and 'waits' not in j[3]], [], name)
            found = catalog151.inspect(raw)
            self.assertEqual((found['unresolved'], found['wrong_usage']), ([], []), name)
            state = unbuilt193.State.of(raw)
            self.assertTrue(state.pending)
            self.assertEqual([x for x in state.open_inputs() if state.reason(*x) is None], [], name)

    def test_lists_owners_and_results(self):
        rows = native212.Rows(self.parts['both'])
        a, b, c = (rows.find(n) for n in ('PartBody', 'Body.2', 'Body.3'))
        named = lambda s: [next((f['value'] for f in rows.rows[k]['fields'] if f['name'] == 'MMAlias'), None) for k in rows.link(s, '_FtrList') if rows.kind(k) != 'PRTSketch']
        self.assertEqual([named(s) for s in (a, b, c)], [['Pad.1', 'Pocket.1', 'Add.1', 'Pad.3', 'Remove.1', 'EdgeFillet.1'], ['Pad.2', 'Hole.1'], ['Shaft.1']])
        listed = rows.link(2, '_FtrList')
        self.assertLess(listed.index(a), listed.index(b))
        self.assertEqual([rows.rows[s]['link']['owner'] for s in (b, c)], [2, 2])
        self.assertEqual([rows.link(s, 'ResultOUT') for s in (a, b, c)], [rows.find(n) for n in ('EdgeFillet.1', 'Hole.1', 'Shaft.1')])
        self.assertEqual(rows.link(rows.find('Add.1'), 'ToolList'), [b])
        self.assertEqual(rows.link(2, 'CurrentFeature'), rows.find('EdgeFillet.1'))
        for s, o in rows.rows.items():
            if o['kind'] == 'PRTSketch' and o['link']['owner'] in (a, b, c):
                self.assertIn(s, rows.link(o['link']['owner'], '_FtrList'))
        beside = native212.Rows(studio.write(plan(DESIGNS['beside'][:6]))[0])
        self.assertEqual((beside.link(2, 'CurrentFeature'), beside.link(2, 'MainTool')), (beside.find('Chamfer.1'), beside.find('PartBody')))

    def test_a_part_that_begins_with_a_body(self):
        rows = native212.Rows(self.parts['first'])
        s, main, b = (rows.find(n) for n in ('Assemble.1', 'PartBody', 'Body.2'))
        self.assertEqual((rows.kind(s), rows.link(s, 'ResultIN'), rows.link(s, 'ToolList'), rows.features()), ('Assemble', None, [b], [s, rows.find('Pad.1'), rows.find('EdgeFillet.1')]))
        self.assertEqual((rows.link(b, '_FtrList')[-1], rows.link(main, 'ResultOUT')), (rows.find('Pad.2'), rows.find('EdgeFillet.1')))
        rows = native212.Rows(self.parts['empty'])
        main = rows.find('PartBody')
        self.assertEqual((rows.link(main, '_FtrList'), rows.link(main, 'ResultOUT'), rows.link(2, 'CurrentFeature')), (None, None, rows.find('Shaft.1')))

    def test_a_body_within_a_body(self):
        rows = native212.Rows(self.parts['within'])
        a, b, c, d = (rows.find(n) for n in ('PartBody', 'Body.2', 'Body.3', 'Body.4'))
        named = lambda s: [next((f['value'] for f in rows.rows[k]['fields'] if f['name'] == 'MMAlias'), None) for k in rows.link(s, '_FtrList') if rows.kind(k) != 'PRTSketch']
        self.assertEqual([named(s) for s in (a, b, c, d)], [['Pad.1', 'Add.1', 'Pad.6'], ['Pad.2', 'Intersect.1', 'Pad.4', 'Remove.1'], ['Pad.3'], ['Pad.5']])
        self.assertEqual([rows.rows[s]['link']['owner'] for s in (b, c, d, rows.find('Intersect.1'), rows.find('Remove.1'))], [2, 2, 2, b, b])
        self.assertEqual((rows.link(b, 'ResultOUT'), rows.link(rows.find('Intersect.1'), 'SecondOperand')), (rows.find('Remove.1'), c))

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_a_further_body_stores_no_solid_and_says_so(self):
        raw = self.parts['beside']
        tree = combine196.Tree.read(raw)
        seen = {what: (up, where) for _, what, up, where in combine196.drawn(tree, combine196.display_of(raw))}
        self.assertEqual((seen['on its own'], seen['taken by a boolean']), (('the part', 'nothing'), ('the host body', 'nothing')))
        known = json.loads(Path('state/h196.json').read_text())['display']
        self.assertEqual([known[f'{w}, drawn: nothing'] for w in ('on its own: under the part', 'taken by a boolean: under the host body')], [[29, 20, 8], [356, 112, 20]])
        never = unbuilt193.describe(raw)['features_never_built']
        self.assertLessEqual({'Pad.2', 'Pad.4', 'Pad.5', 'Remove.1'}, {f['name'] for f in never})

    def test_the_rows_of_a_boolean_are_those_of_the_records(self):
        recipes, table = json.loads(Path('state/h194.json').read_text()), json.loads(Path('state/h188.json').read_text())['table']['R21']
        self.assertEqual([recipes['recipes']['Assemble']['algorithm']['R21']['octets'], recipes['type_records']['Assemble']['R21']['record'], set(recipes['recipes']['Assemble']['rows']['the feature']['fields'])],
                         [body224.OCTETS['Assemble'], body224.TYPES['Assemble'], {f[0] for f in body224.FIELDS}])
        for kind in ('Add', 'Remove'):
            r = recipes['recipes'][kind]
            self.assertEqual((r['algorithm']['R21']['octets'], recipes['type_records'][kind]['R21']['record']), (body224.OCTETS[kind], body224.TYPES[kind]))
            self.assertEqual({f[0] for f in body224.FIELDS}, set(r['rows']['the feature']['fields']))
            for name, type_, marker, tag, state, _ in body224.FIELDS:
                f = table[kind]['fields'][name]
                self.assertEqual((int(f['type'], 16), int(f['marker'], 16), f.get('tag', '')), (type_, marker, tag), (kind, name))
                self.assertTrue(state == f['state'] or state in f['state'], (kind, name))
        # Every public Intersect names its body in SecondOperand.
        holds = recipes['recipes']['Intersect']['rows']['the feature']['fields']
        self.assertEqual((list(holds['ToolList']['holds']), holds['SecondOperand']['always']), (['unset'], True))
        self.assertEqual((recipes['type_records']['Intersect']['R21']['record'], set(holds)), (body224.TYPES['Intersect'], {f[0] for f in body224.OLDER}))
        for name, type_, marker, tag, _, what in body224.OLDER:
            f = holds[name]
            self.assertEqual(([int(x, 16) for x in f['type']], int(f['marker'], 16) & ~16, f.get('tag', '')), ([type_], marker, tag), name)
            self.assertIn(what if name != 'SecondOperand' else '<solid feature>!ResultOUT', f['holds'])

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_checks_see_a_broken_body(self):
        def broken(change):
            rows = native212.Rows(self.parts['add'])
            change(rows, rows.find('Body.2'), rows.find('Add.1'), rows.find('Pad.2'))
            return {f[0] for f in combine196.check_part(rows.raw())}-{'mesh'}
        def owned(rows, b, add, _):
            rows.rows[b]['link']['owner'] = add
        self.assertEqual(broken(owned), {'operand owner'})
        self.assertEqual(broken(lambda r, b, add, p: r.put(p, 'ResultIN', LINK, 0xc4, '', 'link E8', ('to', r.find('Pad.1'), 'ResultOUT'))), {'chain'})
        self.assertEqual(broken(lambda r, b, add, p: r.put(b, 'ResultOUT', LINK, 0xc8, '', 'empty E9 04', None)), {'body result'})
        self.assertEqual(broken(lambda r, b, add, p: r.put(add, 'ToolList', LINK, 0xe4, 'ToolList', 'link E8', [('to', r.body)])), {'used once'})

    def test_parts_of_one_body_are_left_alone(self):
        rows = native212.Rows(studio.write(plan([BLOCK]), 'specification')[0])
        before = json.dumps(rows.rows)
        body224.divide(rows, studio.checked(plan([BLOCK]))['operations'])
        self.assertEqual(json.dumps(rows.rows), before)


def kinds(raw):
    back, notes = studio.read(raw)
    return ' '.join(o['kind'] for o in back['operations']), notes


class Reads(unittest.TestCase):
    """Forms of other parts, made from a part written here. Public parts themselves are not in this repository."""
    @classmethod
    def setUpClass(cls):
        cls.raw = studio.write(plan(DESIGNS['both']))[0]
        cls.cut = studio.write(plan([*DESIGNS['add'][:3], take('remove', 'Remove.1', 'Body.2')]))[0]

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_older_form_names_the_result_of_the_body(self):
        types = json.loads(Path('state/h194.json').read_text())['type_records']
        for kind in ('Remove', 'Intersect'):
            rows = native212.Rows(self.cut)
            s, b = rows.find('Remove.1'), rows.find('Body.2')
            native212.data()['types'].setdefault('Intersect', types['Intersect']['R21']['record'])
            rows.rows[s].update(kind=kind, role=kind, tag=rows.type(kind))
            rows.rows[s]['link']['tag'] = rows.rows[s]['tag']
            rows.put(s, 'ToolList', LINK, 0xe4, 'ToolList', 'empty E9 04', None)
            rows.put(s, 'SecondOperand', LINK, 0xc4, '', 'link E8', ('to', b, 'ResultOUT'))
            rows.put(s, 'NewActivity', 8, 0xc4, '', 'empty E9 04', None)
            native212.data()['types'].setdefault('Boolean', native212.data()['types'].get('Integer') or TABLE['LENGTH']['record'])
            rows.put(s, 'Activity', LINK, 0xc4, '', 'link E8', ('to', rows.size('LENGTH', s, 'Activity', 0)))
            rows.rows[s]['fields'] = [f for f in rows.rows[s]['fields'] if f['name'] not in ('Context', '_AlgorithmConfiguration', 'FeatureKeep')]
            raw = rows.raw()
            self.assertEqual(combine196.check_part(raw), [])
            self.assertEqual(kinds(raw), (f'pad body pad {kind.lower()}', []))

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_form_with_hybrid_bodies(self):
        rows = native212.Rows(self.raw)
        record = json.loads(Path('state/h188.json').read_text())['table']['R21']['HybridBody']['record']
        native212.data()['types'].setdefault('HybridBody', max(record, key=lambda k: record[k][0]))
        for s in [s for s, o in rows.rows.items() if o['kind'] == 'MechanicalTool']:
            o = rows.rows[s]
            o.update(kind='HybridBody', role='HybridBody', tag=rows.type('HybridBody'), fields=[f for f in o['fields'] if f['name'] != 'ResultOUT'])
            o['link'].update(tag=o['tag'], links=[l for l in o['link']['links'] if l[0] != 'ResultOUT'])
        rows.put(5, 'ResultIN', LINK, 0xc4, '', 'link E8', ('to', rows.body))
        listed = rows.link(2, '_FtrList')
        for name in ('Add.1', 'Remove.1'):
            s, = [s for s in rows.rows if any(f['name'] == 'MMAlias' and f.get('value') == name for f in rows.rows[s]['fields'])]
            b, = rows.link(s, 'ToolList')
            rows.rows[b]['link']['owner'] = s
            rows.put(s, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in rows.link(s, '_FtrList')+[b]])
            listed.remove(b)
        rows.put(2, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', k) for k in listed])
        raw = rows.raw()
        self.assertEqual(combine196.check_part(raw), [])
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(plan(DESIGNS['both'])), back)), ([], []))

    def changed(self, name, kind=None, raw=None, **fields):
        rows = native212.Rows(raw or self.cut)
        s = rows.find(name)
        if kind:
            native212.data()['types'].setdefault(kind, json.loads(Path('state/h194.json').read_text())['type_records'][kind]['R21']['record'])
            rows.rows[s].update(kind=kind, role=kind, tag=rows.type(kind))
            rows.rows[s]['link']['tag'] = rows.rows[s]['tag']
        for k, v in fields.items():
            f = rows.field(s, k)
            f.pop('mode', None)
            f['value'] = v
        return rows.raw()

    def test_what_is_not_read_has_a_reason(self):
        self.assertEqual(kinds(self.changed('Remove.1', NewActivity=0)), ('pad body pad remove', []))
        self.assertEqual(kinds(self.changed('Remove.1', 'Assemble')), ('pad body pad add', []))
        self.assertEqual(kinds(self.changed('Pad.2', Thin=1, MergeThin=1)), ('pad', ['Pad.2: the ends of its thin wall run on into the material', 'Body.2: none of its features is read']))

    def test_a_loose_solid(self):
        rows = native212.Rows(self.cut)
        s = rows.add('Solid', rows.find('Body.2'))
        rows.put(rows.find('Body.2'), '_FtrList', LIST, 0xe4, '', 'link E8', [('to', s)])
        rows.put(rows.find('Body.2'), 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', s))
        self.assertEqual(kinds(rows.raw()), ('pad', ['Solid.1: a solid without features, which is not read: no stored result belongs to it', 'Body.2: none of its features is read']))

    def test_a_part_body_that_starts_with_a_boolean(self):
        rows = native212.Rows(studio.write(plan(DESIGNS['add']))[0])
        add = rows.find('Add.1')
        rows.put(rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', add)])
        rows.put(add, 'ResultIN', LINK, 0xc4, '', 'empty E9 04', None)
        self.assertEqual(kinds(rows.raw()), ('body pad add', []))

    def test_a_body_without_a_name_gets_one(self):
        rows = native212.Rows(studio.write(plan(DESIGNS['beside']))[0])
        for name in ('Left', 'Right'):
            s = rows.find(name)
            rows.rows[s]['fields'] = [f for f in rows.rows[s]['fields'] if f['name'] != 'MMAlias']
        back, notes = studio.read(rows.raw())
        self.assertEqual((notes, [o['name'] for o in back['operations'] if o['kind'] == 'body']), ([], ['Body.2', 'Body.3', 'Body.4']))


class WorkObject(unittest.TestCase):
    """A part shows the solid up to its work object. What stands behind it stays listed and chained (H-196)."""

    PLAN = dict(schema='catre.plan/1', name='W', operations=[
        dict(kind='pad', name='A', plane='XY', **{'from': 0, 'to': 20}, profile=dict(points=[[0, 0], [60, 0], [60, 40], [0, 40]], edges=[['line']]*4)),
        dict(kind='pocket', name='B', plane='XY', **{'from': 10, 'to': 20}, profile=dict(points=[[10, 10], [20, 10], [20, 20], [10, 20]], edges=[['line']]*4)),
        dict(kind='fillet', name='F', radius=2, edges=[[dict(feature='A', face='side', at=[[0, 0], [60, 0]]), dict(feature='A', face='side', at=[[60, 0], [60, 40]])]])])

    def test_one_link_says_it_and_it_comes_back(self):
        from tools import native212
        whole = native212.Rows(studio.write(self.PLAN, 'specification')[0])
        for name in ('A', 'B'):
            raw, report = studio.write(dict(self.PLAN, current=name))
            back, notes = studio.read(raw)
            self.assertEqual((report['route'], back['current'], notes, len(back['operations'])), ('specification', name, [], 3))
            rows = native212.Rows(raw)
            self.assertEqual(rows.link(2, 'CurrentFeature'), rows.find(name))
            differ = [(s, l[0]) for s in rows.rows for l, k in zip(rows.rows[s]['link']['links'], whole.rows[s]['link']['links']) if l[1] != k[1]]
            self.assertEqual(differ, [(2, 'CurrentFeature')])
        self.assertNotIn('current', studio.read(studio.write(dict(self.PLAN, current='F'))[0])[0])

    def test_what_cannot_be_a_work_object(self):
        for name, why in (('X', 'one operation'), (3, 'one operation'), ('G', 'PartBody')):
            ops = self.PLAN['operations']+[dict(kind='body', name='G'), dict(self.PLAN['operations'][0], name='C')]
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(dict(self.PLAN, operations=ops, current=name))
        off = [dict(op, **({'off': True} if op['name'] == 'B' else {})) for op in self.PLAN['operations']]
        with self.assertRaisesRegex(studio.Refused, 'switched off'):
            studio.write(dict(self.PLAN, operations=off, current='B'))


class Plans(unittest.TestCase):
    def test_the_order_of_bodies_is_no_difference_and_where_a_feature_stands_is(self):
        a = studio.checked(plan(DESIGNS['beside']))
        other = studio.checked(plan([BLOCK, *DESIGNS['beside'][3:6], *DESIGNS['beside'][6:10], *ROD, take('remove', 'Remove.1', 'Body.2')]))
        self.assertEqual(studio.agrees(a, other), [])
        b = studio.checked(plan(DESIGNS['add']))
        for change in ([BLOCK, *ROD, take('remove', 'Add.1', 'Body.2')], [BLOCK, ROD[1], body('Body.2'), dict(ROD[1], name='x'), take('add', 'Add.1', 'Body.2')], [BLOCK, *ROD], [BLOCK, ROD[1]]):
            self.assertNotEqual(studio.agrees(b, studio.checked(plan(change))), [])

    def test_requests_outside_what_is_known(self):
        add, other = take('add', 'Add.1', 'Body.2'), [body('Body.3'), pad('Pad.3', rect(0, 0, 9, 9), 0, 9)]
        round_ = lambda *faces: dict(kind='fillet', name='F', radius=1, edges=[list(faces)])
        for ops, why in (([BLOCK, *ROD, take('add', 'I', 'Body.2', into='B')], 'B is no further body'), ([BLOCK, *ROD, take('add', 'I', 'Body.2', into='Body.2')], 'is no further body'),
                         ([BLOCK, *ROD, *other, add, take('remove', 'R', 'Body.3', into='Body.2')], 'Body.2 was taken before'), ([BLOCK, body('B'), take('add', 'A', 'B')], 'B: the body is empty'), ([BLOCK, body('B')], 'B: the body is empty'),
                         ([BLOCK, body('B'), body('C')], 'B: the body is empty'), ([BLOCK, body('B'), dict(BLOCK, kind='pocket', name='P')], 'first operation of a body'), ([BLOCK, body('B'), dict(kind='mirror', plane='XY')], 'first operation of a body'),
                         ([ROD[0], add], 'first operation has to be'), ([*ROD, take('remove', 'R', 'Body.2')], 'nothing in the PartBody yet'), ([BLOCK, take('add', 'A', 'Pad.1')], 'no further body'), ([BLOCK, *ROD, take('add', 'A', 'B')], 'no further body'), ([BLOCK, *ROD, add, take('remove', 'R', 'Body.2')], 'was taken before'),
                         ([BLOCK, *ROD, dict(add, keep=1)], 'keep cannot be written'), ([BLOCK, dict(body('B'), color=1)], 'color cannot be written'), ([BLOCK, *ROD, *other, round_(top('Pad.2'), side('Pad.2'))], 'stands in another body'),
                         ([BLOCK, *ROD, take('remove', 'R', 'Body.2'), round_(top('Pad.1'), side('Pad.2'))], 'in a body that was taken away'), ([BLOCK, *ROD, *ROD, add], 'more than one feature'),
                         ([BLOCK, *ROD, add, dict(kind='circpattern', axis='Z', count=3)], 'repeats a pad, pocket, hole')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops))

    @unittest.skipUnless(os.environ.get('CATRE_BODIES'), 'plans of tools/cad/bodies.test.mjs')
    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_plans_of_the_program(self):
        from tools import unbuilt229
        plans = json.loads(Path(os.environ['CATRE_BODIES']).read_text())
        self.assertTrue(plans, 'no plans exported by the modeller')
        for name, p in plans.items():
            with self.subTest(name=name):
                raw, report = studio.write(p)
                self.assertEqual(report['route'], 'specification')
                # H-229 removes the placeholder plate. There must be no mesh to misplace.
                self.assertEqual(combine196.check_part(raw), [])
                self.assertFalse(any(row[3] for row in combine196.display_of(raw)))
                self.assertEqual(unbuilt229.check(raw)[0], {})


if __name__ == '__main__':
    unittest.main()
