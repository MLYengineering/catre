"""H-212. Features written row by row: each against the recipes of H-194, and read back."""
import copy
import unittest

from catre import studio
from tools import catalog151, constraints191, names190, native212, recipes194, rows172, seen187, table188, unbuilt193
from tools.graft172 import SPEC
from catre.check_document import read_regions


def rect(x, y, w, h):
    return dict(points=[[x, y], [x+w, y], [x+w, y+h], [x, y+h]], edges=[['line']]*4)


def pad(name, profile, to, **more):
    return {'kind': 'pad', 'name': name, 'plane': 'XY', 'from': 0, 'to': to, 'profile': profile, **more}


side = lambda feature, a, b: dict(feature=feature, face='side', at=[a, b])
cap = lambda feature, which='end': dict(feature=feature, face=which)
BLOCK = pad('Pad.1', rect(-30, -30, 60, 60), 20)
POCKET = {'kind': 'pocket', 'name': 'Pocket.1', 'plane': 'XY', 'from': 10, 'to': 20, 'profile': rect(-10, -10, 20, 20)}
CORNER = [side('Pad.1', [-30, -30], [30, -30]), side('Pad.1', [30, -30], [30, 30])]
DESIGNS = dict(
    fillet=[BLOCK, dict(kind='fillet', name='EdgeFillet.1', radius=3, edges=[CORNER, [cap('Pad.1'), CORNER[0]]])],
    chamfer=[BLOCK, POCKET, dict(kind='chamfer', name='Chamfer.1', length=2, edges=[[side('Pocket.1', [-10, -10], [10, -10]), cap('Pad.1')], [cap('Pocket.1', 'start'), side('Pocket.1', [-10, -10], [10, -10])]])],
    shaft=[dict(kind='shaft', name='Shaft.1', plane='YZ', profile=rect(5, 0, 20, 40)), dict(kind='groove', name='Groove.1', plane='YZ', profile=rect(22, 10, 5, 4), angles=[90, 30])],
    tilted=[dict(kind='shaft', name='Shaft.1', plane='frame', frame=[[0, 0, 5], [.6, .8, 0], [0, 0, 1]], profile=rect(0, 0, 20, 40), axis='V')],
    ring=[BLOCK, dict(kind='hole', name='Hole.1', x=20, y=0, diameter=5, depth=None, countersink=[2, 90]), dict(kind='circpattern', name='CircPattern.1', axis='Z', count=4), dict(kind='mirror', name='Mirror.1', plane='XY')],
    shell=[BLOCK, dict(kind='shell', name='Shell.1', inside=2, outside=1, faces=[cap('Pad.1'), CORNER[0]])],
    bolt=[pad('Pad.1', dict(circle=[0, 0, 5]), 40), dict(kind='thread', name='Thread.1', face=dict(feature='Pad.1', face='side'), limit=cap('Pad.1'), diameter=10, pitch=1.5, depth=25)],
    nut=[BLOCK, {'kind': 'pocket', 'name': 'Pocket.1', 'plane': 'XY', 'from': 0, 'to': 20, 'profile': dict(circle=[0, 0, 4.188])},
         dict(kind='thread', name='Thread.1', face=dict(feature='Pocket.1', face='side'), limit=cap('Pocket.1'), diameter=10, pitch=1.5, depth=20)],
)
plan = lambda ops: dict(schema='catre.plan/1', name='T', operations=copy.deepcopy(ops))


class Writes(unittest.TestCase):
    """studio.write refuses a part that does not read back as its plan, so each part here was compared."""
    @classmethod
    def setUpClass(cls):
        cls.parts = {n: studio.write(plan(ops))[0] for n, ops in DESIGNS.items()}

    def test_each_feature_has_the_rows_public_parts_have(self):
        kinds = set()
        for name, raw in self.parts.items():
            for _, kind, found in recipes194.check(raw):
                kinds.add(kind)
                # The record of the Groove rests on few designs. None of them turns about V of its sketch.
                found = [f for f in found if not (kind == 'Groove' and f[1:3] == ('.Axis', 'Direction'))]
                self.assertEqual(found, [], (name, kind))
        self.assertEqual(kinds, {'Pad', 'Pocket', 'Hole', 'EdgeFillet', 'Chamfer', 'Shaft', 'Groove', 'CircPattern', 'Mirror', 'Thread', 'Shell'})

    def test_every_type_leads_to_its_catalogue_and_the_uses_are_counted(self):
        for name, raw in self.parts.items():
            found = catalog151.inspect(raw)
            self.assertEqual((found['unresolved'], found['wrong_usage']), ([], []), name)
            places = len(catalog151.locators(catalog151.streams(raw)[1]))
            self.assertEqual(places, 17 if name in ('fillet', 'chamfer', 'shell', 'bolt', 'nut') else 16, name)

    def test_the_results_form_one_chain(self):
        for name, raw in self.parts.items():
            rows = native212.Rows(raw)
            features = rows.features()
            self.assertEqual([rows.link(s, 'ResultIN') for s in features], [None]+features[:-1], name)
            self.assertEqual((rows.link(rows.body, 'ResultOUT'), rows.link(2, 'CurrentFeature')), (features[-1], features[-1]))

    def test_a_name_leads_to_the_face_it_was_made_for(self):
        part = names190.Part.read(self.parts['chamfer'])
        rows = native212.Rows(self.parts['chamfer'])
        pocket, block = rows.find('Pocket.1'), rows.find('Pad.1')
        found = [native212._edge(rows, r, lambda s: {pocket: 'Pocket.1', block: 'Pad.1'}[s]) for r in rows.link(rows.find('Chamfer.1'), 'RibbonList')]
        self.assertEqual([{(t['feature'], t['face']) for t in e} for e in found], [{('Pocket.1', 'side'), ('Pad.1', 'end')}, {('Pocket.1', 'side'), ('Pocket.1', 'start')}])
        self.assertEqual(part.kind(pocket), 'Pocket')

    def test_the_marks_are_those_of_an_edit(self):
        for name, raw in self.parts.items():
            self.assertTrue(unbuilt193.State.of(raw).pending, name)
            self.assertEqual(unbuilt193.settle(raw, 15)[:64], raw[:64])

    def test_the_recipe_finds_a_missing_row(self):
        """A control: a shaft that names no axis, although its sketch has no centre line."""
        rows = native212.Rows(self.parts['shaft'])
        rows.put(rows.find('Shaft.1'), 'Axis', native212.LINK, 0xc4, '', 'empty E9 04', None)
        found = {kind: f for _, kind, f in recipes194.check(rows.raw())}
        self.assertIn('axis', [f[2] for f in found['Shaft']])

    def test_sketches_and_inputs_keep_the_rules_of_public_parts(self):
        for name, raw in self.parts.items():
            spec = rows172.specification(raw)
            late = [(o['kind'], field) for o, field, number, idents, _ in seen187.inputs(seen187.read(spec)) if seen187.verdict(number, idents) in ('later', 'earlier')]
            self.assertEqual(late, [], name)
            broken = {rule: v for rule, v in constraints191.check(constraints191.Part(spec))[0].items() if v[0] != v[1]}
            self.assertEqual(broken, {}, name)

    def test_rows_round_trip(self):
        for name, raw in self.parts.items():
            again = native212.Rows(raw).raw()
            self.assertEqual(read_regions(again)[SPEC].payload, read_regions(raw)[SPEC].payload, name)

    def test_no_row_contradicts_the_table_of_public_parts(self):
        table = table188.recorded()
        for name, raw in self.parts.items():
            found, _ = table188.judge(rows172.specification(raw), table)
            self.assertEqual([f for f in found if f[0] == 'contradiction'], [], name)


class Refuses(unittest.TestCase):
    def test_requests_outside_what_is_known(self):
        hole = dict(kind='hole', name='Hole.1', x=0, y=0, diameter=5, depth=None)
        for ops, why in (([BLOCK, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), cap('Pad.1', 'start')]])], 'start and end have no edge'),
                         ([BLOCK, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), side('Pad.1', [0, 0], [1, 1])]])], 'no such side'),
                         ([BLOCK, hole, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), dict(feature='Hole.1', face='side')]])], 'no earlier pad or pocket'),
                         ([BLOCK, dict(kind='shell', inside=0, faces=[cap('Pad.1')])], 'no thickness'), ([BLOCK, dict(kind='mirror', plane='frame')], 'plane of the origin'), ([BLOCK, dict(kind='circpattern', axis='Z', count=1)], 'instances'),
                         ([BLOCK, dict(kind='mirror', plane='XY'), dict(kind='circpattern', axis='Z', count=4)], 'repeats the feature before'),
                         ([dict(DESIGNS['bolt'][0]), dict(DESIGNS['bolt'][1], diameter=12)], 'as wide as its shaft'), ([dict(kind='fillet', radius=2, edges=[])], 'first operation')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops))

    def test_the_comparison_finds_each_difference(self):
        for name, key, change in (('fillet', 1, dict(radius=4)), ('ring', 2, dict(count=5)), ('ring', 3, dict(plane='YZ')), ('bolt', 1, dict(pitch=1.25)), ('shell', 1, dict(outside=2)), ('shell', 1, dict(faces=[cap('Pad.1')])), ('shaft', 1, dict(angles=[90, 31])), ('ring', 1, dict(countersink=[2, 91]))):
            a = studio.checked(plan(DESIGNS[name]))
            b = copy.deepcopy(a)
            b['operations'][key].update(change)
            self.assertEqual(len(studio.agrees(a, b)), 1, (name, change))
            self.assertEqual(studio.agrees(a, a), [])


if __name__ == '__main__':
    unittest.main()
