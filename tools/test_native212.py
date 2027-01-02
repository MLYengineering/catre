"""H-212. Features written row by row: each against the recipes of H-194, and read back."""
import copy
from math import pi
from pathlib import Path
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
    whole=[BLOCK, dict(kind='fillet', name='EdgeFillet.1', radius=3, edges=[[cap('Pad.1')], [CORNER[0], cap('Pad.1', 'start')]]), dict(kind='chamfer', name='Chamfer.1', length=1, edges=[[CORNER[1]]])],
    mirrored=[{**BLOCK, 'from': -20, 'mirrored': True}, {**POCKET, 'plane': 'YZ', 'from': -7, 'to': 7, 'mirrored': True}],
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
            self.assertEqual(places, 17 if name in ('fillet', 'chamfer', 'shell', 'bolt', 'nut', 'whole') else 16, name)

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


def changed(raw, name, *path, **values):
    """The part with another number in one row, as a control for the reader."""
    rows = native212.Rows(raw)
    s = rows.find(name)
    for step in path:
        s = rows.link(s, step)
    for field, value in values.items():
        if field == 'value':
            rows.rows[s]['parameter']['value'] = value
        else:
            f = rows.field(s, field)
            f.pop('mode', None)
            f['value'] = value
    return rows.raw()


class Reads(unittest.TestCase):
    def test_a_thread_longer_than_its_wall(self):
        pad_, thread = DESIGNS['bolt']
        back, notes = studio.read(studio.write(plan([pad_, dict(thread, depth=41.5)]))[0])
        self.assertEqual((back['operations'][1]['depth'], back['operations'][1]['length'], notes), (41.5, 40, []))
        with self.assertRaisesRegex(studio.Refused, 'longer than its face'):
            studio.write(plan([pad_, dict(thread, depth=44)]))

    def test_a_limit_is_read_for_what_it_is(self):
        raw = studio.write(plan([BLOCK, POCKET, dict(kind='hole', name='Hole.1', x=20, y=5, diameter=4, depth=8)]), 'specification')[0]
        again = studio.read(changed(raw, 'Pocket.1', 'StartLimit', 'Type', value=1))
        self.assertEqual((again[1], studio.agrees(studio.read(raw)[0], again[0])), ([], []))
        for kind in (2, 4, 5):
            why = 'a limit that depends on other geometry' if kind == 2 else 'a limit that names no plane and no face'
            back, notes = studio.read(changed(raw, 'Pocket.1', 'StartLimit', 'Type', value=kind))
            self.assertEqual(([o['name'] for o in back['operations']], notes), (['Pad.1', 'Hole.1'], [f'Pocket.1: {why}']))
            back, notes = studio.read(changed(raw, 'Hole.1', 'StartLimit', 'Type', value=kind))
            self.assertEqual(notes, ['Hole.1: its depth depends on other geometry' if kind == 2 else f'Hole.1: {why}'])
        back, notes = studio.read(changed(raw, 'Hole.1', 'StartLimit', 'Type', value=6))
        self.assertIsNone(back['operations'][2]['depth'])
        self.assertEqual((back['operations'][2]['next'], notes), (True, []))
        self.assertEqual(studio.agrees(studio.checked(back), studio.read(studio.write(back)[0])[0]), [])
        for name, limit, kind, up in (('Pocket.1', 'EndLimit', 6, 'to'), ('Pocket.1', 'StartLimit', 6, 'from'), ('Pad.1', 'EndLimit', 2, 'to')):
            back, notes = studio.read(changed(raw, name, limit, 'Type', value=kind))
            op = next(o for o in back['operations'] if o['name'] == name)
            self.assertEqual((op.get('next'), op['through'], abs(op[up]), notes), (up, True, studio.LIMIT, []))
        both = changed(changed(raw, 'Pocket.1', 'EndLimit', 'Type', value=6), 'Pocket.1', 'StartLimit', 'Type', value=6)
        self.assertIn('up through next', studio.read(both)[1][0])
        self.assertEqual(studio.read(changed(raw, 'Pad.1', Thin=1, MergeThin=1))[1], ['Pad.1: the ends of its thin wall run on into the material'])

    def test_what_a_dress_up_works_on_has_to_be_read(self):
        bolt = studio.write(plan(DESIGNS['bolt']))[0]
        back, notes = studio.read(changed(bolt, 'Thread.1', SensThread=1))
        self.assertEqual((back['operations'][1]['left'], notes), (True, ['Thread.1: its thread has another sense, and no record shows which. It is taken as left-hand']))
        with self.assertRaisesRegex(studio.Refused, 'left-hand'):
            studio.write(back)
        ring = studio.write(plan(DESIGNS['ring'][:3]))[0]
        back, notes = studio.read(changed(ring, 'Hole.1', Type=4))
        self.assertEqual((len(back['operations'][1]['counterdrill']), notes), (3, []))
        self.assertEqual(studio.read(changed(ring, 'Hole.1', Type=1))[0]['operations'][1]['taper'], back['operations'][1]['counterdrill'][2])
        back, notes = studio.read(changed(ring, 'Hole.1', Type=5))            # a form nobody here knows
        self.assertEqual(([o['kind'] for o in back['operations']], len(notes)), (['pad'], 2))
        rounded = studio.write(plan(DESIGNS['fillet']))[0]
        back, notes = studio.read(changed(rounded, 'Pad.1', Thin=1))          # which of its walls a side means is not known
        self.assertEqual(([o['thin'] for o in back['operations']], len(notes)), ([[1, 0]], 1))


class Opens(unittest.TestCase):
    """What a part from elsewhere can hold and ours do not."""
    OPS = [BLOCK, POCKET, dict(kind='hole', name='Hole.1', x=20, y=5, diameter=4, depth=8)]

    def test_a_file_with_a_gap(self):
        raw = studio.write(plan(self.OPS), 'specification')[0]
        end = int.from_bytes(raw[8:12], 'big')
        gap = raw[:8]+(end+512).to_bytes(4, 'big')+raw[12:end]+bytes(512)+raw[end:]
        with self.assertRaises(ValueError):
            read_regions(gap)
        self.assertEqual(studio.read(gap), studio.read(raw))
        for bad in (b'', raw[:5000], raw[:8]+bytes(4)+raw[12:]):
            with self.assertRaisesRegex(studio.Refused, 'does not read'):
                studio.read(bad)

    def outline(self, *rows):
        """What the reader makes of a sketch with these elements."""
        from tools import sketch197
        doc = studio._opened(studio.write(plan([BLOCK]), 'specification')[0])
        doc.curves = sketch197.Part.made([sketch197.Row(s, kind, owner, 0, None, None, fields, {}, links, None) for s, kind, owner, fields, links in rows])
        return studio._ring(doc, 1, 'K')

    def test_a_mirror_at_a_plane_and_a_ring_about_a_wall(self):
        raw = studio.write(plan([dict(kind='plane', name='Q', of='YZ', offset=-45), BLOCK, {**POCKET, 'profile': dict(circle=[12, 5, 4])}, dict(kind='hole', name='H', x=20, y=5, diameter=2, depth=None),
                                 dict(kind='circpattern', name='R', axis='Z', count=5), dict(kind='mirror', name='M', plane='YZ')]))[0]
        rows = native212.Rows(raw)
        mirror, ring = rows.find('M'), rows.find('R')
        rows.put(mirror, 'SymPlane', native212.LINK, 0xc4, '', 'link E8', ('to', rows.find('Q')))
        wall = native212._named(rows, 'circular pattern', ring, [dict(feature='Pocket.1', face='side')], None)[0]
        rows.put(ring, 'Direction', native212.LINK, 0xc4, '', 'link E8', ('to', wall))
        back, notes = studio.read(rows.raw())
        by = {o['name']: o for o in back['operations']}
        self.assertEqual(notes, [])
        self.assertEqual((by['R']['line'], by['R']['count'], 'axis' in by['R']), ([[12, 5, 0], [0, 0, 1]], 5, False))
        self.assertEqual(by['M'], dict(kind='mirror', name='M', plane='Q'))
        with self.assertRaisesRegex(studio.Refused, 'line cannot'):
            studio.write(plan([BLOCK, dict(kind='hole', name='H', x=20, y=5, diameter=2, depth=None), by['R']]))

    def test_bodies_close_after_their_features(self):
        """As in K5.13, which CATIA opened. Before H-232 told of it, every added feature closed after the part."""
        from tools.test_body224 import DESIGNS as bodies
        natives = [(Path(__file__).resolve().parents[1]/'examples'/n).read_bytes() for n in ('native/K5_13.CATPart', 'ablate/A8_no_solid.CATPart')]
        for raw in [*natives, *(studio.write(plan(ops))[0] for ops in (DESIGNS['ring'], DESIGNS['whole'], bodies['beside'], bodies['both']))]:
            rows = native212.Rows(raw)
            closed = lambda s: rows.rows[s]['closing'][0]
            for body in [s for s, o in rows.rows.items() if o['kind'] == 'MechanicalTool']:
                self.assertGreater(closed(body), max(closed(s) for s in rows.link(body, '_FtrList')))
            self.assertEqual(max(rows.rows, key=lambda s: (rows.rows[s].get('closing') or [0])[0]), 2)

    def test_a_shaft_about_a_line(self):
        raw = studio.write(plan(DESIGNS['shaft']))[0]
        p, d = native212.Places(raw)().axis_of(native212.Rows(raw).find('Shaft.1'))
        self.assertEqual((p[:2], [abs(x) for x in d]), ([0, 0], [0, 0, 1]))
        op, outline = dict(kind='shaft', name='S', line=[[0, 12, 7], [0, 0, 1]], angles=[360, 0]), rect(20, 3, 5, 9)
        new = studio._about(op, dict(plane='YZ'), outline, 'S')
        self.assertEqual((new['frame'], new['axis'], 'line' in new), ([[0, 12, 0], [0, 1, 0], [0, 0, 1]], 'V', False))
        self.assertEqual(studio.bounds(new['profile']), (8, 3, 13, 12))
        studio.write(plan([new]))
        with self.assertRaisesRegex(studio.Refused, 'does not lie in its sketch'):
            studio._about(dict(op, line=[[5, 0, 0], [0, 0, 1]]), dict(plane='YZ'), outline, 'S')

    def test_outlines_of_every_curve(self):
        from tools import sketch197
        corners = [(0, 0), (30, 0), (30, 20), (0, 20)]
        line = lambda s, a, b, **more: (s, '2DLine', 1, dict(DataBloc=[*a, *((q-p)/20 for p, q in zip(a, b)), 0., 20., 1.], **more), {})
        box = [line(10+i, corners[i], corners[(i+1) % 4]) for i in range(4)]
        for bits, left in ((b'\x08', 1), (b'\x80', 1), (b'\x01', 0), (b'\x02', 0), (b'\x42', 0)):
            extra = [line(20, (0, 0), (30, 20), MngFlgs=bits)]
            if left:
                with self.assertRaisesRegex(studio.Refused, 'open or branches'):
                    self.outline(*box, *extra)
            else:
                self.assertEqual([len(r['points']) for r in self.outline(*box, *extra)], [4])
        hole = (21, '2DCircle', 1, dict(DataBloc=[10., 10., 0., 3., 0., 2*pi, 1.]), {})
        self.assertEqual(sorted(len(r) for r in self.outline(*box, hole)), [1, 2])
        # A spline in place of one side, and the same taken from its other end.
        through = [(30, 0), (38, 6), (26, 13), (30, 20)]
        for way in (1, -1):
            held = [(30+i, '2DCstPoint', 22, dict(DataBloc=list(map(float, p))), {}) for i, p in enumerate(through[::way])]
            ring, = self.outline(box[0], *box[2:], (22, '2DSplineCurve', 1, dict(DataBloc=[0., 1., 1.]), dict(_FtrList=[30, 31, 32, 33])), *held)
            at = next(i for i, e in enumerate(ring['edges']) if e[0] == 'spline')
            points = ring['edges'][at][1:]
            self.assertEqual(sorted(map(tuple, points)), [(26, 13), (38, 6)])
            order = [tuple(ring['points'][at]), *map(tuple, points), tuple(ring['points'][(at+1) % 4])]
            self.assertIn(order, (through, through[::-1]))
            self.assertGreater(studio.bounds(ring)[2], 32)
            self.assertEqual(studio.agrees(studio.checked(plan([pad('P', ring, 5)])), studio.read(studio.write(plan([pad('P', ring, 5)]))[0])[0]), [])
        # An edge that was taken from the solid.
        taken = [(40, 'R7ProjectedGeometrySet', 1, {}, dict(_FtrList=[41])), (41, 'R7Imported3DGeometry', 40, dict(DataBloc=[30., 0., 0., 1., 0., 20., 1.], DataType=2), {})]
        self.assertEqual([len(r['points']) for r in self.outline(box[0], *box[2:], *taken)], [4])

    def test_features_of_one_name_or_of_none_stay_apart(self):
        """Corpus: 30 public parts went round in a circle here. A fillet went to the first feature of its name."""
        boss = dict(kind='pad', name='Pad.2', on=dict(feature='Pad.1', face='end'), profile=rect(-10, -10, 20, 20), **{'from': 0, 'to': 10})
        raw = studio.write(plan([BLOCK, boss, dict(kind='fillet', name='F', radius=2, edges=[[side('Pad.2', [-10, -10], [10, -10]), side('Pad.2', [10, -10], [10, 10])]])]))[0]
        for alias in ('Pad.1', None):
            rows = native212.Rows(raw)
            for s in [rows.find(n) for n in ('Pad.1', 'Pad.2')]:
                if alias:
                    rows.field(s, 'MMAlias')['value'] = alias
                else:
                    rows.rows[s]['fields'] = [f for f in rows.rows[s]['fields'] if f['name'] != 'MMAlias']
            back, notes = studio.read(rows.raw())
            self.assertEqual(([o['name'] for o in back['operations']], notes), (['Pad.1', 'Pad.1_2', 'F'], []))
            self.assertEqual((back['operations'][1]['on']['feature'], {t['feature'] for t in back['operations'][2]['edges'][0]}), ('Pad.1', {'Pad.1_2'}))
            studio.write(back)

    def test_the_outlines_of_one_sketch_take_no_name_of_a_feature(self):
        raw = studio.write(plan([BLOCK, {**POCKET, 'name': 'Pad.1_2'}]), 'specification')[0]
        real, studio._ring = studio._ring, lambda doc, home, name: [rect(0, 0, 9, 9), rect(20, 0, 5, 5)] if name == 'Pad.1' else real(doc, home, name)
        try:
            self.assertEqual([o['name'] for o in studio.read(raw)[0]['operations']], ['Pad.1', 'Pad.1_3', 'Pad.1_2'])
        finally:
            studio._ring = real

    def test_a_face_that_two_pads_share_keeps_all_its_names(self):
        wall = {**BLOCK, 'name': 'Pad.2', 'from': 20, 'to': 50, 'profile': rect(-30, -30, 10, 60)}
        flank = lambda feature: side(feature, [-30, 30], [-30, -30])
        raw = studio.write(plan([BLOCK, wall, dict(kind='chamfer', name='C', length=2, edges=[[cap('Pad.2'), flank('Pad.2')]])]))[0]
        rows = native212.Rows(raw)
        pads = [rows.find(n) for n in ('Pad.1', 'Pad.2')]
        sketches = [rows.uses(s)[0] for s in pads]
        spot = next(q for q in native212._below(rows, rows.link(rows.link(rows.find('C'), 'RibbonList')[0], 'ObjectList')[0], 'ShortBrpLocation') if len(rows.link(q, '_SpecList')) == 2)
        label = bytes.fromhex(rows.field(spot, '_Label')['value']['hex']).decode()
        one = label[1:]
        rows.field(spot, '_Label')['value'] = dict(hex=f'2(S{one}{one})'.encode().hex())
        rows.put(spot, '_SpecList', rows.field(spot, '_SpecList')['type'], 0xe4, '', 'link E8', [('to', s) for s in (pads[0], sketches[0], pads[1], sketches[1])])
        back, notes = studio.read(rows.raw())
        edge, = back['operations'][2]['edges']
        self.assertEqual((notes, [t['feature'] for t in edge if t['face'] == 'end'], [(t['feature'], [q['feature'] for q in t['also']]) for t in edge if t['face'] == 'side']), ([], ['Pad.2'], [('Pad.1', ['Pad.2'])]))
        # It goes out again with all of them, in the same words (Corpus, 2 January 2027: 132 edges of R21 on such a face).
        again = studio.write(back)[0]
        more, notes = studio.read(again)
        self.assertEqual((notes, studio.agrees(back, more), more['operations'][2]['edges']), ([], [], back['operations'][2]['edges']))
        rows = native212.Rows(again)
        spots = [q for q in native212._below(rows, rows.link(rows.link(rows.find('C'), 'RibbonList')[0], 'ObjectList')[0], 'ShortBrpLocation')]
        self.assertIn(f'2(S{one}{one})'.encode().hex(), [rows.field(q, '_Label')['value']['hex'] for q in spots])
        for wrong, why in (([dict(flank('Pad.1'))], 'one name twice'), ([dict(feature='Pad.9', face='end')], 'no earlier pad, pocket or shaft')):
            bad = copy.deepcopy(back)
            next(t for t in bad['operations'][2]['edges'][0] if t.get('also'))['also'] = wrong
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(bad)

    def test_places_that_were_found_again_are_no_part_of_a_name(self):
        raw = studio.write(plan(DESIGNS['fillet']))[0]
        rows = native212.Rows(raw)
        wrapper = rows.link(rows.link(rows.find('EdgeFillet.1'), 'RibbonList')[0], 'ObjectList')[0]
        self.assertEqual(rows.kind(wrapper), 'FeatureIntersectionEdge')
        spot = native212._below(rows, wrapper, 'ShortBrpLocation')[0]
        again = rows.add('ShortBrpLocation', wrapper, flag=12)
        for name in ('_Label', '_SpecList'):
            f = rows.field(spot, name)
            rows.put(again, name, f['type'], 0xe4 if name == '_SpecList' else f['marker'], '', 'link E8', [('to', s) for s in rows.link(spot, name)] if name == '_SpecList' else f['value'])
        self.assertEqual(len(native212._below(rows, wrapper, 'ShortBrpLocation')), 3)
        self.assertEqual(studio.read(rows.raw()), studio.read(raw))

    def test_a_ribbon_that_holds_only_the_size(self):
        raw = studio.write(plan(DESIGNS['fillet']))[0]
        rows = native212.Rows(raw)
        first = rows.link(rows.find('EdgeFillet.1'), 'RibbonList')[0]
        rows.put(first, 'ObjectList', native212.LINK, 0xe4, '', 'empty E9 04', None)
        back, notes = studio.read(rows.raw())
        self.assertEqual((notes, back['operations'][1]['radius'], len(back['operations'][1]['edges'])), ([], 3, 1))

    def test_islands_are_told_from_openings(self):
        doc = studio._opened(studio.write(plan([BLOCK, POCKET]), 'specification')[0])
        pad_, pocket = doc.find('Pad.1'), doc.find('Pocket.1')
        big, hole, other = rect(0, 0, 40, 40), dict(circle=[10, 10, 3]), dict(circle=[60, 10, 3])
        real = studio._ring
        try:
            studio._ring = lambda *a: [dict(big), dict(hole), dict(other)]
            self.assertEqual([(o['kind'], o['name']) for o in studio._read_prism(doc, pad_, 'pad', 'P')], [('pad', 'P'), ('pad', 'P_2')])
            self.assertEqual(studio._read_prism(doc, pad_, 'pad', 'P')[0]['inner'], [hole])
            self.assertEqual([len(o.get('inner', [])) for o in studio._read_prism(doc, pocket, 'pocket', 'K')], [1, 0])
            studio._ring = lambda *a: [dict(hole), dict(other)]
            self.assertEqual(len(studio._read_prism(doc, pocket, 'pocket', 'K')), 2)
        finally:
            studio._ring = real
        notch = dict(points=[[0, 0], [30, 0], [30, 20], [20, 20], [10, 20], [0, 20]], edges=[['line']]*3+[['arc', 15, 15]]+[['line']]*2)
        self.assertEqual([studio._inside(dict(circle=c), notch) for c in ([15, 18, 1], [15, 10, 1], [40, 10, 1])], [False, True, False])

    def test_the_second_length_follows_the_first(self):
        raw = studio.write(plan(DESIGNS['mirrored']))[0]
        rows = native212.Rows(raw)
        for name in ('Pad.1', 'Pocket.1'):
            s = rows.find(name)
            first, second = (rows.link(rows.link(s, k), 'Length') for k in ('EndLimit', 'StartLimit'))
            driven = [rows.link(k, 'MAvalue') for k in rows.link(s, '_FtrList') if rows.kind(k) == 'MFparameter']
            self.assertEqual((rows.link(second, 'Valby'), first in driven, second in driven), (rows.link(s, 'SymRel'), True, False))
        rows.rows[rows.link(rows.link(rows.find('Pad.1'), 'EndLimit'), 'Length')]['parameter']['value'] = 9.0
        self.assertEqual([studio.read(rows.raw())[0]['operations'][0][k] for k in ('from', 'to')], [-9, 9])
        with self.assertRaisesRegex(studio.Refused, 'as long to both sides'):
            studio.write(plan([{**BLOCK, 'mirrored': True}]))


class Edges(unittest.TestCase):
    def left(self, ops, edge):
        """The face on the left of the first edge of the last feature."""
        raw = studio.write(plan(ops+[dict(kind='chamfer', name='C', length=1, edges=[edge])]))[0]
        rows = native212.Rows(raw)
        made, = [q for q in rows.group(rows.find('C')) if rows.kind(q) == 'BrpIRedge']
        found = native212._below(rows, rows.link(made, '_LeftSupport'), 'ShortBrpLocation')
        return native212._located(rows, found[0], lambda s: next(f['value'] for f in rows.rows[s]['fields'] if f['name'] == 'MMAlias'))['feature']

    def test_a_floor_looks_like_a_top(self):
        small = dict(POCKET, name='P', profile=rect(-5, -5, 10, 10))
        wall = side('P', [-5, -5], [5, -5])
        top = self.left([BLOCK, small], [cap('Pad.1'), wall])
        floor = self.left([BLOCK, POCKET, {**small, 'from': 4, 'to': 10}], [cap('Pocket.1', 'start'), wall])
        self.assertEqual((top, floor), ('Pad.1', 'Pocket.1'))
        boss = {**small, 'kind': 'pad'}
        self.assertEqual((self.left([BLOCK, {**boss, 'from': 20, 'to': 30}], [cap('Pad.1'), wall]), self.left([BLOCK, POCKET, {**boss, 'from': 10, 'to': 15}], [cap('Pocket.1', 'start'), wall])), ('Pad.1', 'Pocket.1'))
        down = {**small, 'plane': 'frame', 'frame': [[0, 0, 20], [1, 0, 0], [0, -1, 0]], 'from': 0, 'to': 10}
        # Seen from its own sketch this pocket opens at its start, where the rule of H-190 puts the wall first.
        self.assertEqual(self.left([BLOCK, down], [cap('Pad.1'), side('P', [-5, -5], [5, -5])]), 'P')

    def test_the_earlier_side_of_a_shaft_is_left(self):
        # 206 of 225 picked edges of Shafts in R21 stand so: about V, the outline to its right (Codex, 2 January 2027). Written to the left of the axis it is the mirror image.
        ring = [[0, 0], [20, 0], [20, 35], [32, 35], [32, 47], [0, 47]]
        for mirrored in (False, True):
            points = [[-x, y] for x, y in ring] if mirrored else ring
            shaft = dict(kind='shaft', name='S', plane='XY', axis='V', angles=[360, 0], profile=dict(points=points, edges=[['line']]*6))
            for i, j in ((1, 2), (2, 3), (3, 4)):
                edge = [side('S', points[k], points[k+1]) for k in (i, j)]
                raw = studio.write(plan([shaft, dict(kind='fillet', name='F', radius=1, edges=[edge])]))[0]
                rows = native212.Rows(raw)
                top = rows.link(rows.link(rows.find('F'), 'RibbonList')[0], 'ObjectList')[0]
                spot, = [q for q in native212._below(rows, top, 'BrpIRedge')]
                part = names190.Part.read(raw)
                left = part.stored(rows.link(rows.link(spot, '_LeftSupport'), '_Support'))
                points_ = part._points(part.elements(rows.uses(rows.find('S'))[0])[int(left[3][2])])
                self.assertEqual(sorted([round(c, 6) for c in p] for p in (points_[0], points_[-1])), sorted([float(c) for c in p] for p in (points[i], points[i+1])), (mirrored, i))

    def test_a_face_of_a_hole_goes_by_the_line_of_its_section(self):
        # The section of a counterbored hole has the lines bottom, wall, seat and head. No picked edge of a hole was counted, so each is reported.
        hole = dict(kind='hole', name='H', x=10, y=5, diameter=9, depth=15, counterbore=[16, 5])
        for face, other in (('head', cap('Pad.1', 'start')), ('wall', dict(feature='H', face='seat')), ('wall', dict(feature='H', face='bottom'))):
            design = plan([BLOCK, hole, dict(kind='fillet', name='F', radius=1, edges=[[dict(feature='H', face=face), other]])])
            raw, report = studio.write(design)
            self.assertEqual(report['edges_without_a_rule'], 1)
            back, notes = studio.read(raw)
            self.assertEqual((notes, {(t['feature'], t['face']) for t in back['operations'][-1]['edges'][0]}), ([], {('H', face), (other['feature'], other['face'])}))
        for bad, why in ((dict(feature='H', face='sink'), '0 lines'), (dict(feature='Pad.1', face='wall'), 'no hole'), (dict(feature='H', face='side'), 'one of wall')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, hole, dict(kind='fillet', name='F', radius=1, edges=[[bad, cap('Pad.1', 'start')]])]))

    def test_a_piece_of_an_edge_ends_at_the_names_below_it(self):
        # A slot divides the long edge. 35 such edges of R21 hold the names of their ends right behind the two faces, those of the begin first.
        slot = dict(POCKET, name='S', profile=rect(-5, -500, 10, 1000))
        x, y = CORNER[0]['at'][0]
        long = side('Pad.1', *next((a, b) for a, b in zip(BLOCK['profile']['points'], BLOCK['profile']['points'][1:]) if a[1] == b[1]))
        ends = [[side('S', [5, -500], [5, 500])], [side('Pad.1', *next((a, b) for a, b in zip(BLOCK['profile']['points'], BLOCK['profile']['points'][1:]) if a[0] == b[0] > 5))]]
        for turned in (False, True):
            edge, piece = [cap('Pad.1'), long], ends
            if turned:
                edge, piece = edge[::-1], ends[::-1]
            design = plan([BLOCK, slot, dict(kind='fillet', name='F', radius=1, edges=[edge], pieces=[piece])])
            raw, _ = studio.write(design)
            rows = native212.Rows(raw)
            label, = [q for q in native212._below(rows, rows.link(rows.link(rows.find('F'), 'RibbonList')[0], 'ObjectList')[0], 'BrpIRedge')]
            found = [rows.link(label, k) for k in ('_BeginLimits', '_EndLimits')]
            self.assertEqual([q for f in found for q in f], [label+5, label+6])
            ident = lambda q: rows.rows[q]['ident']-rows.rows[label]['ident']
            self.assertEqual([(ident(q), rows.rows[q]['extra']) for f in found for q in f], [(-2, 1), (-1, 2)])
            self.assertEqual(sorted(ident(q) for q in range(label+1, label+5)), [-6, -5, -4, -3])
            self.assertEqual(ident(rows.rows[label]['link']['owner']), 1)
            near = [o['ident']-rows.rows[label]['ident'] for o in rows.rows.values() if o.get('ident') and abs(o['ident']-rows.rows[label]['ident']-(-2)) < 5]
            self.assertEqual(sorted(near)[:9], list(range(-6, 3)))     # no number twice and none left out
            self.assertEqual([rows.field(label, k)['seen'] for k in ('_BeginLimits', '_EndLimits')], [1, 1])
            self.assertEqual({rows.rows[q]['link']['owner'] for f in found for q in f}, {label})
            place = studio.read(raw)[0]['places']['F'][0]
            self.assertTrue(place['one'])
            left = studio.read(raw)[0]['operations'][-1]['edges'][0][place['bounds']['left']]
            told = place['bounds']['ends'] if (left['face'] == 'end') else place['bounds']['ends'][::-1]
            self.assertEqual([t[0]['feature'] for t in told], ['S', 'Pad.1'])
        # The other piece may be named beside it, the same one not. And what is meant has to be whole.
        other = [[side('Pad.1', *next((a, b) for a, b in zip(BLOCK['profile']['points'], (BLOCK['profile']['points']*2)[1:]) if a[0] == b[0] < -5))], [side('S', [-5, -500], [-5, 500])]]
        both = dict(kind='fillet', name='F', radius=1, edges=[[cap('Pad.1'), long]]*2)
        studio.write(plan([BLOCK, slot, dict(both, pieces=[ends, other])]))
        for pieces, why in (([ends, ends], 'named twice'), ([ends], 'one for each'), ([ends, [[], []]], 'ends at faces')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, slot, dict(both, pieces=pieces)]))

    def test_equal_legs_without_a_reference_face_keep_both_lengths(self):
        # H-258. At 135 degrees the default 45 degree cut cannot meet the other face.
        top = cap('Pad.1')
        edge = [CORNER[0], top]
        first = dict(kind='chamfer', name='F', length=6, edges=[edge])
        second = dict(kind='chamfer', name='G', length=2, edges=[[dict(feature='F', between=edge), top]])
        for sizes, mode in ((dict(length2=2), 0), (dict(angle=45), 1)):
            raw, _ = studio.write(plan([BLOCK, first, dict(second, **sizes)]), 'specification')
            rows = native212.Rows(raw)
            ribbon, = rows.link(rows.find('G'), 'RibbonList')
            self.assertEqual(rows.field(ribbon, 'Mode')['value'], mode)
            self.assertEqual(studio.read(raw)[0]['operations'][-1].get('length2'), sizes.get('length2'))
        with self.assertRaisesRegex(studio.Refused, 'on which face'):
            studio.write(plan([BLOCK, first, dict(second, length2=3)]))

    def test_beside_a_round_or_a_chamfer_the_other_face_keeps_its_side(self):
        # 128 of 128 picks in R21. And the new face names its two in the order of the first pick, turned round from one Chamfer to the next (Codex).
        for first, second in (('chamfer', 'fillet'), ('chamfer', 'chamfer'), ('fillet', 'chamfer'), ('fillet', 'fillet')):
            size = lambda kind: {'radius' if kind == 'fillet' else 'length': 2}
            edge = [cap('Pad.1'), side('Pad.1', *CORNER[0]['at'])]
            for other in (0, 1):
                new = dict(feature='F', between=edge[::-1])
                raw, report = studio.write(plan([BLOCK, dict(size(first), kind=first, name='F', edges=[edge]), dict(size(second), kind=second, name='G', edges=[[new, edge[other]]])]))
                self.assertNotIn('edges_without_a_rule', report)
                part = names190.Part.read(raw)
                rows = native212.Rows(raw)
                pick = lambda name: part.faces_of(rows.rows[native212._below(rows, rows.link(rows.link(rows.find(name), 'RibbonList')[0], 'ObjectList')[0], 'BrpIRedge')[0]]['link']['owner'])
                was, now = pick('F'), pick('G')
                blend = now[1] if len(now[1]) == 5 else now[0]
                self.assertEqual(tuple(now), (was[0], blend) if now[1] is blend else (blend, was[1]))
                self.assertEqual(tuple(blend[3:]), tuple(was[::-1] if (first, second) == ('chamfer', 'chamfer') else was))
        far = dict(feature='F', between=[edge[0], edge[0]])
        with self.assertRaises(studio.Refused):
            studio.write(plan([BLOCK, dict(kind='fillet', name='G', radius=1, edges=[[far, edge[0]]])]))

    def test_no_sketch_limit_or_thread_stands_on_a_turned_or_bored_face(self):
        shaft = dict(kind='shaft', name='S', plane='XY', axis='V', angles=[360, 0], profile=rect(0, 0, 20, 60))
        wall = side('S', [20, 0], [20, 60])
        for op in (dict(kind='pad', name='P', plane='face', on=wall, **{'from': 0, 'to': 5}, profile=rect(0, 0, 5, 5)), dict(kind='pad', name='P', plane='XY', **{'from': 0, 'to': 5}, upto={'to': {'face': wall}}, profile=rect(0, 0, 5, 5)),
                   dict(kind='thread', name='T', face=wall, limit=cap('S'), diameter=40, pitch=2, depth=10)):
            with self.assertRaises(studio.Refused):
                studio.write(plan([shaft, op]))

    def test_edges_between_two_features_have_no_rule_and_say_so(self):
        # Beside each other on a plate: a wall of one and a wall of the other. The older one is written on the left, and the report counts it (H-250).
        tower = dict(kind='pad', name='T', plane='XY', **{'from': 20, 'to': 50}, profile=rect(-10, -10, 20, 20))
        beside = dict(tower, name='U', to=40, profile=rect(10, -5, 20, 10))
        raw, report = studio.write(plan([BLOCK, tower, beside, dict(kind='fillet', name='F', radius=1, edges=[[side('U', [10, -5], [30, -5]), side('T', [10, -10], [10, 10])]])]))
        self.assertEqual(report['edges_without_a_rule'], 1)
        self.assertNotIn('edges_without_a_rule', studio.write(plan([BLOCK, tower, dict(kind='fillet', name='F', radius=1, edges=[[cap('Pad.1'), side('T', [10, -10], [10, 10])]])]))[1])

    def test_faces_that_do_not_meet_are_refused(self):
        far = {'kind': 'pad', 'name': 'Far', 'plane': 'YZ', 'from': 0, 'to': 5, 'profile': rect(0, 50, 9, 9)}
        for ops, edge, why in (([BLOCK, POCKET], [cap('Pad.1', 'start'), side('Pocket.1', [-10, -10], [10, -10])], 'do not meet'), ([BLOCK, far], [cap('Pad.1'), side('Far', [0, 50], [9, 50])], 'do not meet'), ([BLOCK, far], [side('Pad.1', *CORNER[0]['at']), side('Far', [0, 50], [9, 50])], 'do not meet'),
                               ([BLOCK], CORNER[:1]*2, 'two different faces')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops+[dict(kind='fillet', radius=1, edges=[edge])]))
        for face in ([], [cap('Pad.1')]*2, [cap('Pad.1'), *CORNER]):
            with self.assertRaises(studio.Refused):
                studio.write(plan([BLOCK, dict(kind='fillet', radius=1, edges=[face])]))
        with self.assertRaisesRegex(studio.Refused, 'named twice'):
            studio.write(plan([BLOCK, dict(kind='fillet', radius=1, edges=[CORNER, CORNER[::-1]])]))


class Plans(unittest.TestCase):
    def same(self, *ops, route=None):
        raw = studio.write(plan(list(ops)), route)[0]
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(plan(list(ops))), back)), ([], []))
        return back

    def test_planes_names_and_routes(self):
        frame = [[0, 0, 0], [0, 1, 0], [0, 0, 1]]
        self.same(dict(kind='shaft', name='S', profile=rect(0, 0, 10, 20)))
        for where in (dict(plane='YZ'), dict(plane='ZX'), dict(plane='frame', frame=frame)):
            self.same(BLOCK, dict(kind='hole', name='H', x=5, y=5, diameter=3, depth=None, **where))
            self.same(BLOCK, {'kind': 'pad', 'name': 'P', 'from': 0, 'to': 50, 'profile': rect(0, 0, 9, 9), **where})
        self.same(BLOCK, dict(kind='hole', name='H', x=20, y=10, diameter=5, depth=None, countersink=[2, 90]))
        for name in ('T\u00fcr.1', 'a/b', 'Direction', '7'):
            self.same(dict(BLOCK, name=name), dict(kind='fillet', name='Rundung', radius=2, edges=[[cap(name), side(name, [-30, -30], [30, -30])]]))

    def test_nothing_is_dropped_in_silence(self):
        edge = [[cap('Pad.1'), CORNER[0]]]
        long = {'points': [[0, 0], [10, 0], [10, 10], [0, 10]], 'edges': [['line'], ['arc', 20, 5], ['line'], ['line']]}
        for op, why in ((dict(kind='chamfer', length=2, length2=5, edges=edge), 'on which face its length lies|Name the edges'), (dict(kind='fillet', radius=2, radius2=5, edges=edge), 'radius2 cannot'), (dict(kind='mirror', plane='XY', features=['H']), 'features. is read, not written')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, op]))
        for ops, why in (([BLOCK, dict(BLOCK), dict(kind='fillet', radius=1, edges=edge)], 'more than one feature'), ([BLOCK, 5], 'operation is an object'), ([dict(DESIGNS['shaft'][0], angles=[90])], 'second angle'),
                         ([BLOCK, dict(kind='fillet', radius=1, edges=[[cap('Pad.1'), dict(feature='Pad.1', face='side', at=[[1], [2]])]])], 'two points'),
                         ([pad('P', long, 20), dict(kind='fillet', radius=1, edges=[[cap('P'), side('P', [10, 0], [10, 10])]])], 'more than half a turn')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops))


class Outlines(unittest.TestCase):
    L = [[0, 0], [40, 0], [40, 10], [10, 10], [10, 30], [0, 30]]
    NOTCH = {'points': [[0, 0], [30, 0], [30, 20], [20, 20], [10, 20], [0, 20]], 'edges': [['line'], ['line'], ['line'], ['arc', 15, 15], ['line'], ['line']]}

    def raw(self, profile):
        return studio.write(plan([pad('P', profile, 10)]), 'specification')[0]

    def test_the_last_number_is_counted_from_619(self):
        for profile in (dict(points=self.L), self.NOTCH, dict(points=self.L[:3]), dict(circle=[3, 4, 5])):
            rows = native212.Rows(self.raw(profile))
            f = rows.field(rows.uses(rows.find('P'))[0], 'LastReportName')
            self.assertEqual(f['seen'], 619+f['value'])
            self.assertGreaterEqual(f['value'], len(profile.get('points', [0])))

    def test_an_outline_runs_against_the_clock(self):
        try:
            from tools import sketch197
        except ImportError:
            self.skipTest('the reader of H-197 is not in this checkout')
        held = dict(points=self.L[::-1], constraints=[['horizontal', 4], ['length', 4], ['vertical', 5], ['distance', 'p5', 'V']])
        for profile in (dict(points=self.L), held, self.NOTCH, dict(points=self.NOTCH['points'][::-1], edges=[['line'], ['arc', 15, 15], ['line'], ['line'], ['line'], ['line']])):
            raw = self.raw(profile)
            rows = native212.Rows(raw)
            found = sketch197.outlines(sketch197.Part.read(raw), rows.uses(rows.find('P'))[0])
            self.assertEqual([(q['sense'], all(way == 1 for _, way in q['elements'])) for q in found['loops']], [(1, True)])
            self.assertEqual(studio.agrees(studio.checked(plan([pad('P', profile, 10)])), studio.read(raw)[0]), [])
        flat = studio.checked(plan([pad('P', held, 10)]))['operations'][0]['profile']
        self.assertEqual((flat['points'][:3], flat['constraints']), ([[0, 30], [0, 0], [40, 0]], [['horizontal', 1], ['length', 1], ['vertical', 0], ['distance', 'p1', 'V']]))


class Refuses(unittest.TestCase):
    def test_requests_outside_what_is_known(self):
        hole = dict(kind='hole', name='Hole.1', x=0, y=0, diameter=5, depth=None)
        for ops, why in (([BLOCK, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), cap('Pad.1', 'start')]])], 'start and end have no edge'),
                         ([BLOCK, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), side('Pad.1', [0, 0], [1, 1])]])], 'no such side'),
                         ([BLOCK, hole, dict(kind='fillet', radius=2, edges=[[cap('Pad.1'), dict(feature='Hole.1', face='side')]])], 'a face of a hole is one of'),
                         ([BLOCK, dict(kind='shell', inside=0, faces=[cap('Pad.1')])], 'no thickness'), ([BLOCK, dict(kind='mirror', plane='frame')], 'plane of the origin'), ([BLOCK, dict(kind='circpattern', axis='Z', count=1)], 'instances'),
                         ([BLOCK, dict(kind='mirror', plane='XY'), dict(kind='circpattern', axis='Z', count=4)], 'repeats a pad, pocket, hole'),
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
