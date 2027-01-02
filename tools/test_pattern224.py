"""H-224. Patterns of one feature, written row by row, read back, and held against the tools of the public parts."""
import copy
import unittest
from unittest import mock

from catre import studio
from tools import built226, forms224, catalog151, constraints191, native212, pattern224, recipes194, rows172, seen187, table188, unbuilt193
try:
    from tools import combine196, place198
except ImportError:
    combine196 = place198 = None
from tools.test_native212 import BLOCK, changed, pad, plan, rect

HOLE = dict(kind='hole', name='H', x=-20, y=-20, diameter=5, depth=None)
CUT = {'kind': 'pocket', 'name': 'K', 'plane': 'XY', 'from': 12, 'to': 20, 'profile': rect(10, 10, 6, 4)}
row = lambda **k: dict(dict(kind='rectpattern', name='R', axis='X', sense=1, count=3, step=15), **k)
ring = lambda **k: dict(dict(kind='circpattern', name='C', axis='Z', count=4), **k)
DESIGNS = dict(x=[BLOCK, HOLE, row()], back=[BLOCK, dict(HOLE, y=20), row(axis='Y', sense=-1, step=12.5)], pocket=[BLOCK, CUT, row(axis='Y', sense=-1, count=2)],
               pad=[BLOCK, {'kind': 'pad', 'name': 'B', 'plane': 'YZ', 'from': 0, 'to': 40, 'profile': rect(-25, 5, 4, 4)}, row(axis='Y')],
               two=[BLOCK, HOLE, row(), CUT, ring()], full=[BLOCK, HOLE, ring()])
made = lambda ops: studio.write(plan(ops))[0]


class Writes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = {n: made(ops) for n, ops in DESIGNS.items()}

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_every_tool_of_the_public_parts_finds_what_it_should(self):
        table = table188.recorded()
        for name, raw in self.parts.items():
            spec = rows172.specification(raw)
            self.assertEqual([(k, f) for _, k, f in recipes194.check(raw) if f], [], name)
            self.assertEqual([f for f in table188.judge(spec, table)[0] if f[0] == 'contradiction'], [], name)
            self.assertEqual([f[0]['kind'] for f in seen187.inputs(seen187.read(spec)) if seen187.verdict(f[2], f[3]) in ('later', 'earlier')], [], name)
            self.assertEqual(combine196.check(combine196.Tree.read(raw)), [], name)
            self.assertEqual([f for f in place198.judge(place198.Part.read(raw)) if f[2] is not None and f[2] > place198.CLOSE and 'waits' not in f[3]], [], name)
            self.assertEqual({k: v for k, v in constraints191.check(constraints191.Part(spec))[0].items() if v[0] != v[1]}, {}, name)
            found = catalog151.inspect(raw)
            self.assertEqual((found['unresolved'], found['wrong_usage']), ([], []), name)

    def test_the_states_are_those_of_the_ring_and_no_others(self):
        """H-193 knows no part like this. A row may bring no state that the full ring of H-212 does not have."""
        def states(raw):
            found = unbuilt193.compare(raw)
            return {k.replace('CircPattern', 'P').replace('RectPattern', 'P') for k in found['never_seen'] if k.split('.')[-1].split('|')[0] not in
                    ('Nb1', 'Nb2', 'Nu', 'Nv', 'Step1', 'Step2', 'AngularNumber', 'AngularPosition', 'AngularStep', 'RadialNumber', 'RadialPosition', 'RadialStep')}
        self.assertEqual(states(self.parts['x']), states(self.parts['full']))
        for name, raw in self.parts.items():
            self.assertTrue(unbuilt193.State.of(raw).pending, name)

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_sense_is_the_one_the_checker_of_public_parts_holds(self):
        """combine196 compares the sketch of each copy with step and sense. Here it is given the copies as the plan means them."""
        from math import isclose
        for name, way in (('x', (1, 0, 0)), ('back', (0, -1, 0)), ('pad', (0, 1, 0))):
            op, t = DESIGNS[name][2], combine196.Tree.read(self.parts[name])
            head = next(s for s in t.rows if t.kind(s) == 'RectPattern')
            was = [1, 0, 0, 0, 1, 0, 7, 8, 9]
            for place in range(op['count']-1):
                now = lambda sign: was[:6]+[a+sign*(place+1)*op['step']*b for a, b in zip(was[6:], way)]
                judged = [list(combine196._placed(t, head, 0, place, now(sign), was)) for sign in (1, -1)]
                self.assertEqual([[ok for _, _, ok in j] for j in judged], [[True], [False]], name)
            self.assertTrue(isclose(t.number(head, 'Step1'), op['step']))

    def test_a_second_direction(self):
        for axis, way, plane in (('X', [0, 1, 0], 'XY'), ('X', [0, -1, 0], 'XY'), ('X', [0, 0, 1], 'YZ'), ('Y', [0, 0, -1], 'YZ')):
            raw = made([BLOCK, HOLE, row(axis=axis, dir2=way, count2=2, step2=6)])
            rows = native212.Rows(raw)
            s = rows.find('R')
            self.assertEqual((rows.link(s, 'Line2'), rows.field(s, 'Sens2')['value']), (native212._plane(rows, plane), int(sum(way) > 0)))
            n = row()['count']
            self.assertEqual(rows.field(rows.link(s, 'Site'), 'Posj')['value'], [n, 2]+[pattern224.MINUS]*(2*n-1))
            self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
            self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
            back, notes = studio.read(raw)
            self.assertEqual(([x+0. for x in back['operations'][-1]['dir2']], notes), (way, []))

    def test_a_row_written_with_the_other_sense_is_found(self):
        straight = pattern224.straight
        with mock.patch.object(pattern224, 'straight', lambda rows, op, after: straight(rows, dict(op, sense=-op['sense']), after)):
            with self.assertRaisesRegex(studio.Refused, 'does not read back as the plan: R: sense'):
                made(DESIGNS['x'])

    def test_it_repeats_the_feature_in_front_and_holds_no_copies(self):
        for name, raw in self.parts.items():
            rows = native212.Rows(raw)
            features = rows.features()
            self.assertEqual([rows.link(s, 'ResultIN') for s in features], [None]+features[:-1], name)
            self.assertFalse([o for o in rows.rows.values() if o['kind'] == 'GenerativeTool'])
            for before, s in zip(features, features[1:]):
                if 'Pattern' in rows.kind(s):
                    self.assertEqual((rows.link(s, 'Item'), rows.link(s, 'ListSpec')), (before, None), name)

    def test_several_features_get_a_pattern_each(self):
        # `Item` names one that stands further back, as in 15 public designs of 9 producers (H-196).
        boss, hole = pad('B', dict(circle=[-20, 0, 4]), 30), dict(kind='hole', name='H', x=-20, y=0, diameter=3, depth=None)
        row = lambda name, **more: dict(kind='rectpattern', name=name, axis='X', sense=1, count=3, step=12, **more)
        ring = dict(kind='circpattern', name='C', axis='Z', count=4, features=['H'])
        design = plan([BLOCK, boss, hole, row('R', features=['B']), row('R_2', features=['H']), ring])
        raw = studio.write(design)[0]
        rows = native212.Rows(raw)
        self.assertEqual([rows.link(rows.find(n), 'Item') for n in ('R', 'R_2', 'C')], [rows.find(n) for n in ('B', 'H', 'H')])
        self.assertEqual([rows.kind(s) for s in rows.features()], ['Pad', 'Pad', 'Hole', 'RectPattern', 'RectPattern', 'CircPattern'])
        self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))
        back, notes = studio.read(raw)
        self.assertEqual((notes, [o.get('features') for o in back['operations'][3:]]), ([], [['B'], ['H'], ['H']]))
        self.assertEqual(studio.agrees(studio.checked(design), back), [])
        other = plan([BLOCK, boss, hole, row('R', features=['H']), row('R_2', features=['H']), ring])
        self.assertEqual(studio.agrees(studio.checked(other), back), ['R: features'])
        # The one right in front needs no name.
        self.assertNotIn('features', studio.checked(plan([BLOCK, boss, hole, row('R', features=['H'])]))['operations'][3])
        for more, why in ((dict(features=['X']), 'does not stand before'), (dict(features=['B', 'H']), 'read, not written'), (dict(features=['R']), 'does not stand before')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, boss, hole, row('R', **more)]))

    def test_the_solid_so_far(self):
        small = pad('Pad.1', rect(-5, -5, 10, 10), 20)
        for op in (row(features=[], step=12), ring(features=[], count=3)):
            with self.subTest(op['kind']):
                raw = made([small, HOLE, op])
                rows = native212.Rows(raw)
                s = rows.find(op['name'])
                self.assertEqual((rows.link(s, 'Item'), rows.link(s, 'ListSpec')), (None, None))
                self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))
                self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
                back, notes = studio.read(raw)
                self.assertEqual((notes, back['operations'][2]['features']), ([], []))

    def test_the_comparison_finds_each_difference(self):
        a = studio.checked(plan(DESIGNS['x']))
        for change in (dict(axis='Y'), dict(sense=-1), dict(count=4), dict(step=15.1)):
            b = copy.deepcopy(a)
            b['operations'][2].update(change)
            self.assertEqual(len(studio.agrees(a, b)), 1, change)


class Inside(unittest.TestCase):
    def test_a_feature_behind_the_first_place_is_read_and_not_written(self):
        # *Position of object in pattern*: `Nu` and `Nv` of a RectPattern, `AngularPosition` of a CircPattern, counted from 1.
        row = dict(kind='rectpattern', name='R', axis='X', sense=1, count=3, step=10)
        raw = studio.write(plan([BLOCK, HOLE, row]), 'specification')[0]
        self.assertNotIn('at', studio.read(raw)[0]['operations'][2])
        back, notes = studio.read(changed(raw, 'R', 'Nu', value=2))
        self.assertEqual((back['operations'][2]['at'], notes), ([2, 1], []))
        self.assertEqual(len(studio.read(changed(raw, 'R', 'Nu', value=4))[1]), 1)
        # An `i` of 2 is no position. Two public designs hold it and stand at the first place, by the stored solid.
        self.assertNotIn('at', studio.read(changed(raw, 'R', 'i', value=2))[0]['operations'][-1])
        with self.assertRaisesRegex(studio.Refused, 'at cannot be written'):
            studio.write(back)
        raw = studio.write(plan([BLOCK, HOLE, dict(kind='circpattern', name='R', axis='Z', count=3, step=40)]), 'specification')[0]
        self.assertEqual(studio.read(changed(raw, 'R', 'AngularPosition', value=3))[0]['operations'][2]['at'], 3)


class Refuses(unittest.TestCase):
    def test_requests_outside_what_is_known(self):
        for op, why in ((row(axis='Z'), 'direction is X or Y'), (row(sense=0), 'sense is 1 or -1'), (row(step=-5), 'step'), (row(step=None), 'step'), (row(count=1), 'instances'), (row(count2=2), 'second direction has an axis'), (row(dir2=[1, 0, 0], count2=2, step2=5), 'y beside x, or z'), (row(dir2=[0, .6, .8], count2=2, step2=5), 'along an axis'), (row(dir2=[0, 1, 0], count2=1, step2=5), '2 instances'), (row(dir2=[0, 1, 0], count2=2), 'second step'),
                        (ring(step=130), 'past its first place'), (ring(step=0), 'no angle')):
            with self.assertRaisesRegex(studio.Refused, why):
                made([BLOCK, HOLE, op])
        for ops in ([BLOCK, HOLE, row(), ring()], [BLOCK, dict(kind='mirror', plane='XY'), row()]):
            with self.assertRaisesRegex(studio.Refused, 'repeats a pad, pocket, hole, shaft or groove'):
                made(ops)

    def test_a_step_that_goes_all_the_way_round_is_the_full_turn(self):
        for step in (90, -90):
            self.assertEqual(studio.checked(plan([BLOCK, HOLE, ring(step=step)])), studio.checked(plan(DESIGNS['full'])))


class Turns(unittest.TestCase):
    """The partial turn is built and waits for a record of its side. These tests say what follows from either answer."""
    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_a_partial_turn_goes_through_once_the_side_is_known(self):
        for side in (1, -1):
            with mock.patch.object(pattern224, 'TURN', side):
                for step in (30, -30):
                    raw = made([BLOCK, HOLE, ring(step=step)])
                    rows = native212.Rows(raw)
                    self.assertEqual(rows.field(rows.find('C'), 'AxialSens')['value'], int(step*side > 0))
                    self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
                    self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
            with mock.patch.object(pattern224, 'TURN', -side):
                back, notes = studio.read(raw)
                self.assertEqual((back['operations'][2]['step'], notes), (30, []))         # the other answer reads the other way
        with mock.patch.object(pattern224, 'TURN', None):       # as it was before H-199
            self.assertEqual(studio.read(raw)[1], ['C: '+forms224.DECIDES])
            with self.assertRaisesRegex(studio.Refused, 'no record shows to which side'):
                made([BLOCK, HOLE, ring(step=30)])

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_checker_of_public_parts_cannot_tell_the_side(self):
        """Why the record does not back AxialSens: a copy turned to either side passes."""
        from math import cos, radians, sin
        with mock.patch.object(pattern224, 'TURN', 1):
            t = combine196.Tree.read(made([BLOCK, HOLE, ring(step=30)]))
        head = next(s for s in t.rows if t.kind(s) == 'CircPattern')
        turned = lambda a: [cos(a), sin(a), 0, -sin(a), cos(a), 0, 0, 0, 0]
        self.assertEqual([list(combine196._placed(t, head, 0, 0, turned(radians(a)), turned(0)))[0][2] for a in (30, -30, 40)], [True, True, False])


class Reads(unittest.TestCase):
    def last(self, raw):
        back, notes = studio.read(raw)
        return back['operations'][-1], notes

    def led(self, raw, name, field, value, many=False):
        rows = native212.Rows(raw)
        find = lambda v: native212._plane(rows, v) if v in studio.FRAMES else rows.find(v)
        rows.put(rows.find(name), field, native212.LINK, 0xe4 if many else 0xc4, '', 'link E8' if value else 'empty E9 04', [('to', find(v)) for v in value] if many else ('to', find(value)) if value else None)
        return rows.raw()

    def test_forms_of_public_parts_are_read_for_what_they_are(self):
        raw = made(DESIGNS['x'])
        op, notes = self.last(raw)
        self.assertEqual((op, notes), (row(), []))
        self.assertEqual(self.last(changed(raw, 'R', Sens1=0)), (row(sense=-1), []))
        op, notes = self.last(self.led(raw, 'R', 'Line1', 'ZX'))    # z and then x by one record, x turned round by another
        self.assertEqual(([w['dir'] for w in op['either']], len(notes)), ([[0, 0, 1], [0, 0, -1], [-1, 0, 0], [1, 0, 0]], 1))
        self.assertEqual(self.last(self.led(raw, 'R', 'Line1', 'YZ')), (row(axis='Y'), []))
        self.assertEqual(self.last(self.led(raw, 'R', 'ListSpec', ['H'], True)), (row(), []))

    def test_a_three_in_the_places_is_a_copy_like_any_other(self):
        """8 of 8 designs by the solid (H-199). H-196 had taken it for an empty place."""
        raw = made([BLOCK, HOLE, row()])
        self.assertEqual(self.last(changed(raw, 'R', 'Site', Posj=[3, 1, 3, pattern224.MINUS])), self.last(raw))

    def test_what_is_not_known_is_named(self):
        raw, turn = made(DESIGNS['x']), made(DESIGNS['full'])
        cases = [(changed(raw, 'R', 'Nu', value=9), 'outside its places'), (changed(raw, 'R', 'Nb1', value=1), 'one place only'), (changed(raw, 'R', 'AngleXY', value=10), 'turned as a whole'),
                 (self.led(raw, 'R', 'Line1', 'H'), 'the place of what it refers to'),
                 (changed(turn, 'C', 'RadialNumber', value=2), 'several rings'), (changed(turn, 'C', InstanceRotation=0), 'keep their direction')]
        for part, why in cases:
            back, notes = studio.read(part)
            self.assertNotIn(back['operations'][-1]['kind'], ('rectpattern', 'circpattern'), why)
            self.assertEqual(len(notes), 1, why)
            self.assertRegex(notes[0], why)
        back, notes = studio.read(changed(turn, 'C', 'AngularStep', value=30))
        self.assertEqual((back['operations'][-1]['step'], notes), (30, []))         # to the right (H-199)

    def test_a_pattern_of_a_pattern_repeats_what_that_one_began_with(self):
        """Seven holes and not six, by the stored solid of a public design. Of a pattern of the whole body the whole body."""
        hole, row = dict(kind='hole', name='H'), dict(kind='rectpattern', name='R')

        def asked(*made, items=None):
            homes = {id(q): n for n, q in enumerate(made)}
            ring = dict(kind='circpattern', name='C', items=items or [len(made)-1])
            return studio._repeated(ring, list(made), homes, len(made)-1)
        pad = dict(kind='pad', name='P')
        self.assertEqual(asked(pad, hole, row)['features'], ['H', 'R'])
        self.assertEqual(asked(pad, hole, dict(row, features=['P', 'H']))['features'], ['P', 'H', 'R'])
        self.assertEqual(asked(pad, dict(row, features=[]))['features'], [])
        self.assertNotIn('features', asked(pad, hole))
        with self.assertRaisesRegex(studio.Refused, 'whole body'):
            asked(pad, dict(row, features=[]), hole, items=[1])

    def test_a_pattern_goes_when_what_it_repeats_is_not_read(self):
        back, notes = studio.read(changed(made(DESIGNS['x']), 'H', Type=4))
        self.assertEqual(([o['kind'] for o in back['operations']], len(notes)), (['pad'], 2))


if __name__ == '__main__':
    unittest.main()
