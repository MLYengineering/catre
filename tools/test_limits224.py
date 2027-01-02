"""H-224: limits at geometry and features that are switched off, in the CATPart writer. Without a corpus and without CATIA."""
from importlib.util import find_spec
from pathlib import Path
import unittest

from catre import studio
from tools import built226, combine196, limits224, native212, recipes194
from tools.test_curve224 import drawn, round_
from tools.test_native212 import BLOCK, POCKET, plan

FAR, TOP, RIM = studio.LIMIT, dict(feature='Pad.1', face='end'), round_(0, 0, 5)
PLANE = dict(kind='plane', name='Q', of='XY', offset=34)
HOLE = dict(kind='hole', name='H', x=5, y=3, diameter=4, depth=None)
#                 operations, the limits by their rows: type of the first, type of the second
ENDS = dict(
    last=([drawn('pocket', 'K', RIM, 0, FAR, through=True)], 3, 0), both=([drawn('pocket', 'K', RIM, -FAR, FAR, through=True)], 3, 3),
    above=([drawn('pocket', 'K', RIM, 5, FAR, through=True)], 3, 0), down=([drawn('pocket', 'K', RIM, -FAR, 12, through=True)], 0, 3),
    next=([drawn('pocket', 'K', RIM, 0, FAR, through=True, next='to')], 6, 0), reach=([drawn('pad', 'K', RIM, -FAR, 40, next='from')], 0, 2),
    plane=([PLANE, drawn('pad', 'K', RIM, 0, 34, upto=dict(to=dict(plane='Q')))], 4, 0), origin=([drawn('pad', 'K', RIM, -9, 0, upto=dict(to=dict(plane='XY')))], 4, 0),
    face=([drawn('pad', 'K', RIM, -9, 20, upto=dict(to=dict(face=TOP)))], 4, 0))


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Limits(unittest.TestCase):
    def good(self, ops):
        raw, _ = studio.write(plan([BLOCK, *ops]), 'specification')
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(plan([BLOCK, *ops])), back)), ([], []))
        self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
        self.assertEqual(built226.check(raw)['between_the_streams'], {})
        return raw, back

    def test_each_limit_as_public_parts_hold_it(self):
        for name, (ops, *types) in ENDS.items():
            with self.subTest(name):
                raw, _ = self.good(ops)
                self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
                rows = native212.Rows(raw)
                s = rows.find('K')
                driven = {rows.link(q, 'MAvalue') for q in rows.link(s, '_FtrList') if rows.kind(q) == 'MFparameter'}
                for field, mode in zip(('EndLimit', 'StartLimit'), types):
                    limit = rows.link(s, field)
                    self.assertEqual(rows.rows[rows.link(limit, 'Type')]['parameter']['value'], mode)
                    self.assertEqual(rows.link(limit, 'Length') in driven, mode == 0, 'a dimension in force has a driving row, and no other')
                    self.assertEqual(rows.link(limit, 'OffsetFromSurface') is not None, mode != 0)
                    self.assertEqual(rows.link(limit, 'Init') is not None, mode == limits224.PLANE)

    def test_a_hole_up_to_next(self):
        raw, back = self.good([dict(HOLE, next=True)])
        self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
        self.assertEqual((back['operations'][1]['next'], back['operations'][1]['depth']), (True, None))

    def test_another_limit_is_another_design(self):
        read = lambda n: studio.checked(plan([BLOCK, *ENDS[n][0]]))
        for a, b in (('last', 'next'), ('last', 'both'), ('above', 'last')):
            self.assertTrue(studio.agrees(read(a), read(b)))
        fixed = studio.checked(plan([BLOCK, drawn('pad', 'K', RIM, -9, 20)]))
        self.assertEqual(studio.agrees(read('face'), fixed), ['K: its limit at a plane or face'])

    def test_what_is_switched_off(self):
        """`NewActivity` 0 and nothing else, as in 30 public designs of 7 producers that hold such a feature."""
        fillet = dict(kind='fillet', name='F', radius=1, edges=[[TOP]], off=True)
        raw, back = self.good([dict(POCKET, off=True), fillet, HOLE, dict(kind='mirror', name='M', plane='XY', off=True)])
        self.assertEqual([bool(op.get('off')) for op in back['operations']], [False, True, True, False, True])
        rows, on = native212.Rows(raw), native212.Rows(studio.write(plan([BLOCK, POCKET, {k: v for k, v in fillet.items() if k != 'off'}, HOLE, dict(kind='mirror', name='M', plane='XY')]))[0])
        self.assertEqual([rows.kind(s) for s in rows.rows], [on.kind(s) for s in on.rows])
        self.assertEqual([rows.link(s, 'ResultIN') for s in rows.features()], [None, *rows.features()[:-1]], 'the chain runs on through it')

    def test_a_slot_through_a_plate_stays_complete(self):
        long = dict(points=[[-10, -3], [10, -3], [10, 3], [-10, 3]], edges=[['line'], ['arc', 13, 0], ['line'], ['arc', -13, 0]])
        plate = drawn('pad', 'P', dict(points=[[-60, -40], [60, -40], [60, 40], [-60, 40]], edges=[['line']]*4), 0, 10)
        raw, report = studio.write(plan([plate, drawn('pocket', 'K', long, 0, FAR, through=True)]))
        self.assertEqual((report['route'], studio.read(raw)[0]['operations'][1]['to']), ('complete', 10))

    def test_from_below_it_is_a_blind_pocket_with_a_solid(self):
        raw, report = studio.write(plan([BLOCK, *ENDS['down'][0]]))
        self.assertEqual((report['route'], [studio.read(raw)[0]['operations'][1][k] for k in ('from', 'to')]), ('complete', [0, 12]))

    def test_refusals(self):
        for op, why in ((drawn('pad', 'K', RIM, 0, FAR, through=True), 'pad up to the last face'), (drawn('pad', 'K', RIM, 0, 5, next='to'), 'has no number'), (drawn('pad', 'K', RIM, 0, FAR), 'longer than a part'),
                        (drawn('pocket', 'K', RIM, 0, 20, upto=dict(to=dict(plane='XY'))), 'first limit of a pad'), (drawn('pad', 'K', RIM, 0, 20, upto=dict(to=dict(plane='Z'))), 'no earlier plane'),
                        (drawn('pad', 'K', RIM, 0, 20, upto=dict(to={})), 'a plane or a flat face'), (drawn('pad', 'K', RIM, 0, 21, upto=dict(to=dict(face=TOP))), 'does not read back'), (dict(HOLE, next=True, depth=3.), 'ends at geometry')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, op]))
        with self.assertRaisesRegex(studio.Refused, 'switched off'):
            studio.write(plan([dict(BLOCK, off=True)]))



@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Places(unittest.TestCase):
    """What holds the place of a Hole. Found by H-223: a free one came back with two dimensions, and nothing said so."""
    def test_shipped_parts_tell_the_two_apart(self):
        root = Path(__file__).resolve().parents[1]/'examples/features'
        found = [{k: op[k] for k in ('free', 'held') if k in op} for n in ('K19_pocket_hole', 'K20_positioned') for op in studio.read((root/f'{n}.CATPart').read_bytes())[0]['operations'] if op['kind'] == 'hole']
        self.assertEqual(found, [dict(free=True), dict(held=True)])

    def test_each_hole_is_written_as_it_was_held(self):
        for more in ({}, dict(depth=7.), dict(counterbore=[8, 3]), dict(x=0, y=0), dict(x=0)):
            for free in (False, True):
                raw, report = studio.write(plan([BLOCK, dict(HOLE, free=free, **more)]), 'specification')
                self.assertEqual(bool(studio.read(raw)[0]['operations'][1].get('free')), free, more)
                self.assertFalse({'dimensioned', 'not_dimensioned'} & set(report))
                self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
                self.assertEqual(built226.check(raw)['between_the_streams'], {})

    def test_free_point_on_an_axis_needs_no_coincidence(self):
        for x, y in ((5, 3), (0, 3), (0, 0)):
            raw, report = studio.write(plan([BLOCK, dict(HOLE, free=True, x=x, y=y)]))
            self.assertEqual(report['route'], 'complete')
            self.assertTrue(studio.read(raw)[0]['operations'][1].get('free'))

    def test_complete_reopens_then_moves_and_resizes_a_free_or_held_hole(self):
        from catre import plate_measure
        from tools import constraints191

        root = Path(__file__).resolve().parents[1]/'examples/features'
        for part, free in [('K13_blind', [2]), ('K18_two_holes', [2, 2]),
                           ('K19_pocket_hole', [2]), ('K20_positioned', [0])]:
            raw = (root/f'{part}.CATPart').read_bytes()
            for edit in (None, 'x', 'diameter'):
                with self.subTest(part=part, edit=edit):
                    request, notes = studio.read(raw)
                    self.assertFalse(notes)
                    holes = [o for o in request['operations'] if o['kind'] == 'hole']
                    if edit:
                        holes[-1][edit] += 1
                    want = studio._design(studio.checked(request)).geometry()
                    raw, report = studio.write(request, 'complete' if edit else None)
                    self.assertEqual(report['route'], 'complete')
                    self.assertFalse({'dimensioned', 'not_dimensioned'} & set(report))
                    back, notes = studio.read(raw)
                    self.assertEqual(notes + studio.agrees(studio.checked(request), back), [])
                    actual = [o for o in back['operations'] if o['kind'] == 'hole']
                    for op, count in zip(actual, free, strict=True):
                        self.assertTrue(op.get('free' if count else 'held'))
                    rows = constraints191.Part(constraints191.specification(raw))
                    ranks = constraints191.check(rows)[1]
                    tree = native212.Rows(raw)
                    centres = [tree.link(tree.find(o['name']), 'Sketch') for o in actual]
                    self.assertEqual([ranks[s]['free'] for s in centres], free)
                    self.assertEqual(built226.check(raw)['between_the_streams'], {})
                    self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
                    plate_measure.check(raw, **want)  # stored walls, floors and display

    def test_complete_groups_keep_their_own_position_bindings(self):
        from tools import constraints191
        from tools.test_native212 import rect

        # Visit the same geometry with three different assignments. In particular,
        # a free first centre shortens the group before a positioned neighbour.
        depths = [(7, None), (None, 7), (None, None), (7, 7), (7, None, 8)]
        for profile in (None, dict(circle=[0, 0, 4]), rect(-4, -4, 8, 8)):
            pocket = [{**POCKET, 'from': 0, 'to': 4, 'profile': profile}] if profile else []
            for limits in depths + ([] if pocket else [(None,)*7]):
                for free in ((1,), (2,), tuple(range(1, len(limits)+1))):
                    with self.subTest(profile=profile, limits=limits, free=free):
                        holes = [dict(HOLE, name=f'H{i}', x=-24+7*(i-1), y=15, depth=d, free=i in free)
                                 for i, d in enumerate(limits, 1)]
                        request = plan([BLOCK, *pocket, *holes])
                        raw, report = studio.write(request, 'complete')
                        self.assertFalse({'dimensioned', 'not_dimensioned'} & set(report))
                        back, notes = studio.read(raw)
                        self.assertEqual(notes + studio.agrees(studio.checked(request), back), [])
                        ranks = constraints191.check(constraints191.Part(constraints191.specification(raw)))[1]
                        rows = native212.Rows(raw)
                        for i, op in enumerate(back['operations'][-len(holes):], 1):
                            self.assertTrue(op.get('free' if i in free else 'held'))
                            sketch = rows.link(rows.find(op['name']), 'Sketch')
                            self.assertEqual(ranks[sketch]['free'], 2 if i in free else 0)
                        self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
                        self.assertEqual(built226.check(raw)['between_the_streams'], {})

    def test_free_on_axis_does_not_acquire_a_coincidence_from_its_neighbour(self):
        from tools import constraints191

        ops = [BLOCK, dict(HOLE, x=0, free=True), dict(HOLE, name='T', x=12, y=0)]
        raw, report = studio.write(plan(ops), 'complete')
        self.assertFalse({'dimensioned', 'not_dimensioned'} & set(report))
        rows = native212.Rows(raw)
        ranks = constraints191.check(constraints191.Part(constraints191.specification(raw)))[1]
        holes = studio.read(raw)[0]['operations'][1:]
        self.assertEqual([ranks[rows.link(rows.find(o['name']), 'Sketch')]['free'] for o in holes], [2, 0])

if __name__ == '__main__':
    unittest.main()
