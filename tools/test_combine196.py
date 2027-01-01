"""H-196: bodies, booleans, patterns and copies. Small parts made of rows stand in for native ones."""
from collections import Counter
import json
from pathlib import Path
from unittest import TestCase, main, skipUnless

from tools import combine196 as C, corpus187, empty192, recipes194, unbuilt193

ROOT = Path(__file__).resolve().parents[1]
PLATE = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
RECORD = json.loads(C.RECORD.read_text(encoding='utf8'))
PLANE = [0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 12.0, 3.0, 5.0]


class Rows(dict):
    """serial -> (object, link row), as tools.rows187 gives them."""
    def put(self, serial, kind, owner, links=None, model=None, role=None, value=None, **fields):
        links = dict(links or {})
        out = [dict(name=n, value=None, marker=0xd4) for n in links]+[dict(name=n, value=v, marker=0xd4) for n, v in fields.items()]
        self[serial] = (dict(serial=serial, kind=kind, role=role or kind, fields=out, value=value, ident=1000+serial, flag=8),
                        dict(owner=owner, links=links, model=model))
        return serial

    def link(self, serial, name, to):
        o, link = self[serial]
        link['links'][name] = to
        if to is None:
            del link['links'][name]
        if not any(f['name'] == name for f in o['fields']):
            o['fields'].append(dict(name=name, value=None, marker=0xd4))

    def set(self, serial, name, value):
        next(f for f in self[serial][0]['fields'] if f['name'] == name)['value'] = value

    def tree(self):
        return C.Tree(list(self.values()))

    def rules(self):
        return sorted({rule for rule, *_ in C.check(self.tree())})


def feature(rows, serial, kind, owner, before, model=None, back=None, plane=PLANE, rev=0):
    """A prism: itself, Solid +1, direction +2, sketch +3, its support +4."""
    m = (lambda n: model+n) if model else (lambda n: None)
    rows.put(serial, kind, owner, {'ResultIN': before, 'ResultOUT': serial+1, 'Direction': serial+2, 'Profile': serial+3}, m(0), NewActivity=1)
    rows.put(serial+1, 'Solid', serial, {}, m(1))
    rows.put(serial+2, 'Axis1', serial, {'Direction': serial+3}, m(2), Rev=rev)
    rows.put(serial+3, 'PRTSketch', serial, {'AbsoluteAxis': serial+4}, m(3))
    rows.put(serial+4, 'SketchSupport', serial+3, {}, m(4), DataBloc=list(plane))
    if before is None:
        rows.link(serial, 'ResultIN', None)
    return serial


def boolean_part(form='MechanicalTool'):
    """A block with a pocket, less a second body."""
    rows, tool = Rows(), form == 'MechanicalTool'
    rows.put(2, 'MechanicalPart', None, {'MainTool': 3, 'CurrentFeature': 70, '_FtrList': [3, 50] if tool else [3]})
    rows.put(3, form, 2, {'_FtrList': [10, 20, 70], **({'ResultOUT': (70, 'ResultOUT')} if tool else {})})
    feature(rows, 10, 'Pad', 3, None)
    feature(rows, 20, 'Pocket', 3, (10, 'ResultOUT'))
    rows.put(50, form, 2 if tool else 70, {'_FtrList': [51], **({'ResultOUT': (51, 'ResultOUT')} if tool else {})})
    feature(rows, 51, 'Pad', 50, None)
    rows.put(70, 'Remove', 3, {'ResultIN': (20, 'ResultOUT'), 'ResultOUT': 71, 'ToolList': [50], '_FtrList': [71] if tool else [71, 50]}, NewActivity=1)
    rows.put(71, 'Solid', 70)
    return rows


def pattern_part(places=3, off=(), step=8.0):
    """A block with a pocket, repeated by a rectangular pattern with copies, and mirrored at the yz plane."""
    rows = Rows()
    rows.put(2, 'MechanicalPart', None, {'MainTool': 3, 'CurrentFeature': 300, '_FtrList': [4, 5, 3]})
    rows.put(4, 'GSMPlane', 2, role='xy-plane')
    rows.put(5, 'GSMPlane', 2, role='yz-plane')
    rows.put(3, 'HybridBody', 2, {'_FtrList': [10, 20, 100, 200, 300]})
    feature(rows, 10, 'Pad', 3, None)
    feature(rows, 20, 'Pocket', 3, (10, 'ResultOUT'), rev=1)
    rows.put(100, 'RectPattern', 3, {'ResultIN': (20, 'ResultOUT'), 'ResultOUT': 101, 'Item': 20, 'ListSpec': [20], 'GenerTool': 110, 'Line1': 4,
                                     'Nb1': 102, 'Nb2': 103, 'Step1': 104, 'Nu': 105, 'Site': 106}, Sens1=1, NewActivity=1)
    rows.put(101, 'Solid', 100)
    for serial, role, value in ((102, 'Nb1', places), (103, 'Nb2', 1), (104, 'Step1', step), (105, 'Nu', 1)):
        rows.put(serial, 'Integer', 100, role=role, value=value)
    rows.put(106, 'Site', 100, Posj=[places, 1]+[3 if i in off else 0xffffffff for i in range(1, places)])
    copies = []
    for i in range(1, places):
        moved = PLANE[:6]+[PLANE[6]+i*step]+PLANE[7:]
        copies.append(feature(rows, 110+10*i, 'Pocket', 110, (copies[-1], 'ResultOUT') if copies else (100, 'ResultIN'), 20, plane=moved, rev=1))
    rows.put(110, 'GenerativeTool', 100, {'_FtrList': copies, 'ResultOUT': (copies[-1], 'ResultOUT')})
    feature(rows, 200, 'Pocket', 3, (100, 'ResultOUT'), rev=1)
    rows.put(300, 'Mirror', 3, {'ResultIN': (200, 'ResultOUT'), 'ResultOUT': 301, 'ListSpec': [200], 'GenerTool': 302, 'SymPlane': 5}, NewActivity=1)
    rows.put(301, 'Solid', 300)
    rows.put(302, 'GenerativeTool', 300, {'_FtrList': [310], 'ResultOUT': (310, 'ResultOUT')})
    feature(rows, 310, 'Pocket', 302, (300, 'ResultIN'), 200, plane=[-v if i % 3 == 0 else v for i, v in enumerate(PLANE)], rev=0)
    return rows


class BodyTests(TestCase):
    def test_both_forms_of_a_boolean_are_as_in_public_parts(self):
        for form in C.BODIES:
            rows = boolean_part(form)
            self.assertEqual(rows.rules(), [], form)
            d = next(d for d in C.describe(rows.tree()) if d['what'] == 'boolean')
            self.assertEqual((d['operand'], d['form'], d['depth'], d['operand_starts_with']), (50, form, 1, 'Pad'))

    def test_a_sketch_is_no_link_of_the_chain(self):
        """A second check found both passed: any object of the list that is no solid was taken for a surface operation."""
        for kind, rules in (('GSMTranslate', []), ('PRTSketch', ['body result', 'chain'])):
            rows = boolean_part()
            rows.put(15, kind, 3)
            rows.put(75, kind, 3)
            rows.link(3, '_FtrList', [10, 15, 20, 70, 75])
            self.assertEqual(rows.rules(), [], kind)
            rows.link(20, 'ResultIN', 15)
            rows.link(3, 'ResultOUT', 75)
            self.assertEqual(rows.rules(), rules, kind)

    def test_a_feature_is_switched_off_in_two_ways(self):
        """NewActivity where it is set, the own Boolean where it is not."""
        rows = boolean_part()
        for new, old, on in ((1, None, True), (0, None, False), (None, 0, True), (None, 1, False), (None, 2, True), (1, 1, True), (None, None, True)):
            rows.set(20, 'NewActivity', new)
            rows.link(20, 'Activity', None if old is None else 29)
            rows.put(29, 'Boolean', 20, value=old)
            self.assertEqual(rows.tree().active(20), on, (new, old))

    def test_a_body_kept_where_the_other_form_keeps_it_is_refused(self):
        """The counterexample: each form alone is right, mixed they are not."""
        rows = boolean_part('HybridBody')
        rows[50][1]['owner'] = 2
        rows.link(2, '_FtrList', [3, 50])
        rows.link(70, '_FtrList', [71])
        self.assertEqual(rows.rules(), ['operand owner'])

    def test_a_body_is_taken_once_and_not_by_itself(self):
        rows = boolean_part()
        rows.put(80, 'Add', 3, {'ResultIN': (70, 'ResultOUT'), 'ResultOUT': 81, 'ToolList': [50]})
        rows.put(81, 'Solid', 80)
        rows.link(3, '_FtrList', [10, 20, 70, 80])
        rows.link(3, 'ResultOUT', (80, 'ResultOUT'))
        self.assertEqual(rows.rules(), ['used once'])
        rows = boolean_part()
        rows.link(70, 'ToolList', [3])
        self.assertIn('used once', rows.rules())

    def test_a_feature_put_in_the_middle_has_to_be_led_to_by_the_next(self):
        rows = boolean_part()
        before = rows.tree()
        rows = boolean_part()
        feature(rows, 90, 'Pad', 3, (20, 'ResultOUT'))
        rows.link(3, '_FtrList', [10, 20, 90, 70])
        rows.link(2, 'CurrentFeature', 90)
        self.assertEqual(rows.rules(), ['chain'])
        rows.link(70, 'ResultIN', (90, 'ResultOUT'))
        self.assertEqual(rows.rules(), [])
        self.assertIn('inserted: the one behind takes the new result: yes', C.rewired(before, rows.tree()))
        d = next(d for d in C.describe(rows.tree()) if d['what'].startswith('work object'))
        self.assertEqual(d['behind'], [70])

    def test_the_body_keeps_its_last_result_when_the_work_object_goes_back(self):
        rows = boolean_part()
        rows.link(2, 'CurrentFeature', 10)
        self.assertEqual(rows.rules(), [])
        rows.link(3, 'ResultOUT', (10, 'ResultOUT'))
        self.assertEqual(rows.rules(), ['body result'])


class RepeatTests(TestCase):
    def test_copies_of_a_pattern_and_a_mirror(self):
        rows = pattern_part()
        self.assertEqual(rows.rules(), [])
        found = {d['serial']: d for d in C.describe(rows.tree()) if d['what'] in ('pattern', 'mirror')}
        self.assertEqual((found[100]['places'], found[100]['copies'], found[300]['copies']), (2, 2, 1))

    def test_a_place_switched_off_keeps_its_copy(self):
        self.assertEqual(pattern_part(off=(1,)).rules(), [])
        rows = pattern_part(places=4, off=(3,))
        rows.link(110, '_FtrList', [120, 130])              # the writer that leaves out what is off
        rows.link(110, 'ResultOUT', (130, 'ResultOUT'))
        self.assertEqual(rows.rules(), ['copies'])

    def test_a_copy_that_stands_still_or_turns_the_wrong_way(self):
        rows = pattern_part()
        rows.set(124, 'DataBloc', list(PLANE))
        self.assertEqual(rows.rules(), ['moved by the step'])
        rows = pattern_part()
        rows.set(312, 'Rev', 1)                             # mirrored sketch, side not turned round
        self.assertEqual(rows.rules(), ['mirrored'])

    def test_a_copy_that_leads_back_to_the_seed(self):
        rows = pattern_part()
        rows.link(122, 'Direction', 23)
        self.assertEqual(rows.rules(), ['copied links'])
        rows = pattern_part()
        rows.link(120, 'ResultIN', (20, 'ResultOUT'))
        self.assertEqual(rows.rules(), ['copy chain'])

    def test_a_seed_behind_its_pattern(self):
        rows = pattern_part()
        rows.link(3, '_FtrList', [10, 100, 20, 200, 300])
        self.assertTrue({'chain', 'seed before'} <= set(rows.rules()))


class PartTests(TestCase):
    def test_a_real_part_with_its_chain_cut(self):
        doc = empty192.read(recipes194.spec_of(PLATE))
        self.assertEqual(C.check(C.Tree.read(PLATE)), [])
        pocket = next(o for o in doc['rows'] if o['kind'] == 'Pocket')
        pocket['link']['links'] = [x for x in pocket['link']['links'] if x[0] != 'ResultIN']
        next(f for f in pocket['fields'] if f['name'] == 'ResultIN')['mode'] = 4
        found = C.check(C.Tree.of(empty192.write(doc)))
        self.assertEqual([(rule, s) for rule, s, *_ in found], [('chain', pocket['serial'])])

    def test_the_history_tells_the_same_chain(self):
        t = C.Tree.read(PLATE)
        names = next(e['payload'] for e in recipes194.profile98.catalog(PLATE)[0] if e['type'] == 'CATMFBRP')
        found = list(C.came_from(t, unbuilt193.history(names)))
        self.assertEqual([kind for _, kind, *_ in found], ['Pad', 'Pocket'])
        self.assertTrue(all(want == got for *_, want, got in found))

    def test_shipped_parts_hang_the_mesh_on_the_solid(self):
        """Nothing CATIA saved does. CATIA opened this part all the same."""
        t = C.Tree.read(PLATE)
        tree = C.display_of(PLATE)
        self.assertEqual([what for _, what in C.meshes(t, tree)], ['the Solid of a feature'])
        self.assertEqual([x[1:] for x in C.drawn(t, tree)], [('main', 'the part', 'the last solid')])
        self.assertEqual([rule for rule, *_ in C.check_part(PLATE)], ['mesh'])
        with self.assertRaises(ValueError):
            C.scene(b'\xa3\xff'+bytes(60))


class RecordTests(TestCase):
    def test_what_the_record_rests_on(self):
        rules = RECORD['rules']
        self.assertEqual(set(rules), set(C.RULES))
        for name in ('copy chain', 'one operand', 'used once', 'operand owner', 'tool result', 'seed before', 'copied row'):
            self.assertEqual(rules[name]['breaks'][0], 0, name)
            self.assertGreaterEqual(rules[name]['keeps'][2], 10, name)
        for table in ('facts', 'traits', 'follows'):
            self.assertTrue(all(v[2] >= C.ENOUGH for v in RECORD[table].values()))
        self.assertLess(C.RECORD.stat().st_size, 400_000)

    def test_coverage_counts_designs_once(self):
        got = C.coverage({(1, 1): {'Pad'}, (2, 2): {'Pad', 'Hole'}, (3, 3): {'a solid without a feature'}})
        self.assertEqual((got['designs'], got['steps'][0][1], got['steps'][-1][1]), (2, 1, 2))


@skipUnless((corpus187.SPEC/'corpus.json').exists(), 'the local index of public parts is missing')
class CorpusTests(TestCase):
    def test_a_sample_keeps_the_rules(self):
        held = corpus187.parts(releases={'R21'}, most=150_000)
        held_by, broken_by = Counter(), Counter()
        for key in sorted(held)[:120]:
            try:
                found = list(C.judge(C.Tree.of(corpus187.spec(key))))
            except C.ERRORS:
                continue
            held_by.update(rule for rule, _, ok in found if ok)
            broken_by.update(rule for rule, _, ok in found if not ok)
        seen, broken = sum(held_by.values())+sum(broken_by.values()), sum(broken_by.values())
        self.assertGreater(seen, 500)
        self.assertLess(broken, seen/100)
        for rule in set(held_by) | set(broken_by):          # a rare rule may not hide behind the others
            self.assertLessEqual(broken_by[rule], max(1, (held_by[rule]+broken_by[rule])/10), rule)


if __name__ == '__main__':
    main()
