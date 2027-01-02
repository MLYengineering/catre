"""H-224. Planes as features of the part, and sketches that follow a plane or a flat face."""
import copy
import json
import random
import unittest

from catre import studio
from tools import catalog151, constraints191, names190, native212, plane224, recipes194, rows172, seen187, table188, unbuilt193
try:
    from tools import combine196, place198
except ImportError:
    combine196 = place198 = None
from tools.test_native212 import BLOCK, POCKET, cap, changed, plan, rect, side

plane = lambda name, of='XY', **how: dict(kind='plane', name=name, of=of, **how)
on = lambda kind, name, profile, a, b, **where: {'kind': kind, 'name': name, 'from': a, 'to': b, 'profile': profile, **where}
hole = lambda name, x, y, **more: dict(kind='hole', name=name, x=x, y=y, diameter=3, **{'depth': 5, **more})
WALL = side('Pad.1', [30, -30], [30, 30])
DESIGNS = dict(
    first=[plane('Plane.1', offset=20), plane('Low', 'Plane.1', offset=-5), on('pad', 'Base', rect(-5, -5, 15, 17), 0, 7, plane='Low'), hole('Hole.1', 3, 4, plane='Plane.1', down=True)],
    tilted=[BLOCK, plane('Tilt', axis='X', angle=30), plane('Far', 'Tilt', offset=12.5), on('pocket', 'Cut', rect(-5, -5, 10, 12), -50, 50, plane='Tilt'), hole('Hole.1', 20, 4, plane='Far', depth=None)],
    side=[BLOCK, plane('Side', 'ZX', offset=-30), plane('Turn', 'YZ', axis='Z', angle=-45), on('pocket', 'Cut', rect(-5, 3, 10, 12), 0, 10, plane='Side'), on('pad', 'Rib', rect(-4, 0, 8, 9), 0, 44, plane='Turn')],
    turned=[plane('Plane.1', 'YZ', offset=15), dict(kind='shaft', name='Shaft.1', plane='Plane.1', profile=rect(0, 0, 20, 40)), dict(kind='groove', name='Groove.1', plane='Plane.1', profile=rect(18, 10, 9, 4), angles=[90, 20])],
    faces=[BLOCK, on('pocket', 'Recess', rect(-20, -20, 40, 40), -8, 0, on=cap('Pad.1')), on('pad', 'Boss', rect(-3, -3, 9, 9), 0, 5, on=cap('Recess', 'start')), hole('Side', 13, 4, on=WALL),
           on('pad', 'Foot', rect(-3, -3, 9, 19), 0, 5, on=cap('Pad.1', 'start')), on('pocket', 'Slit', rect(-2, -2, 4, 4), -3, 0, on=side('Recess', [-20, -20], [20, -20])),
           dict(kind='fillet', name='EdgeFillet.1', radius=1, edges=[[cap('Recess', 'start'), side('Recess', [20, -20], [20, 20])]])],
    both=[BLOCK, plane('Plane.1', offset=30), on('pad', 'Post', dict(circle=[0, 0, 6]), -10, 2, plane='Plane.1'), on('pad', 'Knob', dict(circle=[0, 0, 3]), 0, 4, on=cap('Post'))],
)


def support(rows, name, field='Sketch'):
    s = rows.find(name)
    return rows.link(rows.link(s, 'Sketch') if rows.kind(s) == 'Hole' else rows.uses(s)[0], 'AbsoluteAxis')


class Places(unittest.TestCase):
    def test_numbers_by_hand(self):
        raw = studio.write(plan(DESIGNS['tilted']))[0]
        rows = native212.Rows(raw)
        r = 3**.5/2
        held = lambda name: rows.field(support(rows, name), 'DataBloc')['value']
        for a, b in zip(held('Cut'), [1, 0, 0, 0, r, .5, 0, 0, 0]):
            self.assertAlmostEqual(a, b, 12)
        # The normal of Tilt is (0, -1/2, r). Far lies 12.5 mm along it.
        for a, b in zip(held('Hole.1'), [1, 0, 0, 0, r, .5, 0, -6.25, 12.5*r]):
            self.assertAlmostEqual(a, b, 12)
        section = rows.field(rows.link(rows.link(rows.find('Hole.1'), 'Profile'), 'AbsoluteAxis'), 'DataBloc')['value']
        for a, b in zip(section, [0, -.5, r, 1, 0, 0, 20, -6.25+4*r, 12.5*r+2]):
            self.assertAlmostEqual(a, b, 12)
        rows = native212.Rows(studio.write(plan(DESIGNS['faces']))[0])
        for name, numbers, sense in (('Recess', [1, 0, 0, 0, 1, 0, 0, 0, 20], 1), ('Boss', [1, 0, 0, 0, 1, 0, 0, 0, 12], 0xffffffff), ('Foot', [1, 0, 0, 0, -1, 0, 0, 0, 0], 1),
                                     ('Side', [0, 1, 0, 0, 0, 1, 30, 0, 0], 1), ('Slit', [-1, 0, 0, 0, 0, 1, 0, -20, 0], 0xffffffff)):
            s = support(rows, name)
            self.assertEqual((rows.field(s, 'DataBloc')['value'], rows.field(s, 'GenerSense')['value'], rows.field(s, 'SupportMode')['value'], rows.kind(rows.link(s, 'GenerElts'))), (numbers, sense, 4, 'FeatureFSUR'), name)
        # A hole on a face drills into the material: against the normal of its sketch, as Rev 1 says.
        self.assertEqual((rows.field(rows.find('Side'), 'Rev')['value'], rows.field(rows.link(rows.link(rows.find('Side'), 'Profile'), 'AbsoluteAxis'), 'DataBloc')['value']), (1, [-1, 0, 0, 0, 1, 0, 30, 13, 4]))

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_the_rules_are_those_of_h198(self):
        r = random.Random(217)
        for _ in range(200):
            p, n = ([r.uniform(-50, 50) for _ in range(3)] for _ in range(2))
            if r.random() < .3:
                n = [0, r.choice([0, 1e-8, .01]), r.choice([-2, 3])]
            a, b = plane224.natural(p, n), place198.natural(tuple(p), tuple(n))
            self.assertLess(max(abs(x-y) for u, v in zip(a, (b.o, b.h, b.v)) for x, y in zip(u, v)), 1e-9)
        ops, known = {}, {k: place198.BASE[v] for k, v in studio.ROLES.items()}
        for i in range(60):
            of, d = r.choice(list(known)), r.uniform(-30, 30)
            axis = next((a for a in 'XYZ' if abs(plane224.plane(of, ops)[1]['XYZ'.index(a)]) < 1e-9), None)
            new = plane(str(i), of, offset=d) if axis is None or r.random() < .5 else plane(str(i), of, axis=axis, angle=3*d)
            ops[str(i)] = new
            known[str(i)] = place198.offset(known[of], abs(d), d < 0) if 'offset' in new else place198.turned(known[of], place198.Line((0., 0., 0.), tuple(float(c == axis) for c in 'XYZ')), 3*d)
            p, n = plane224.plane(str(i), ops)
            self.assertLess(max(place198.off(known[str(i)], place198.Plane(tuple(p), tuple(n))), place198.far(known[str(i)].n, n)), 1e-9)


class Writes(unittest.TestCase):
    """studio.write refuses a part that does not read back as its plan."""
    @classmethod
    def setUpClass(cls):
        cls.parts = {n: studio.write(plan(ops))[0] for n, ops in DESIGNS.items()}

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_every_plane_and_support_agrees_with_the_rules_of_placement(self):
        for name, raw in self.parts.items():
            part, rows = place198.Part.read(raw), native212.Rows(raw)
            found = [x for x in place198.judge(part) if x[1].startswith('sketch on') and 'isolated' not in x[1]]
            self.assertEqual([(x[2] is not None and x[2] < 1e-9, x[3]) for x in found if x[3] != 'hole'], [(True, '')]*sum(x[3] != 'hole' for x in found), name)
            named = {op['name']: op for op in DESIGNS[name]}
            self.assertEqual(sum('face' in x[1] or 'Offset' in x[1] or 'Angle' in x[1] for x in found), sum('on' in op or op.get('plane') in named for op in named.values()), name)
            for s in (s for s, o in rows.rows.items() if o['kind'] == 'GSMPlane' and o['role'] == 'GSMPlane'):
                said = next((f['value'] for f in rows.rows[s]['fields'] if f['name'] == 'MMAlias'), f'Plane.{rows.rows[s]["extra"]}')
                p, n = plane224.plane(said, named)
                self.assertLess(max(place198.off(place198.plane(part, s), place198.Plane(tuple(p), tuple(n))), place198.far(place198.plane(part, s).n, n)), 1e-9)

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_rows_are_those_public_parts_have(self):
        table = table188.recorded()
        for name, raw in self.parts.items():
            for _, kind, found in recipes194.check(raw):
                self.assertEqual([f for f in found if not (kind == 'Groove' and f[1:3] == ('.Axis', 'Direction'))], [], (name, kind))
            spec = rows172.specification(raw)
            self.assertEqual([f for f in table188.judge(spec, table)[0] if f[0] == 'contradiction'], [], name)
            self.assertEqual([(o['kind'], f) for o, f, number, idents, _ in seen187.inputs(seen187.read(spec)) if seen187.verdict(number, idents) in ('later', 'earlier')], [], name)
            self.assertEqual({rule: v for rule, v in constraints191.check(constraints191.Part(spec))[0].items() if v[0] != v[1]}, {}, name)
            self.assertEqual(combine196.check(combine196.Tree.read(raw)), [], name)
            found = catalog151.inspect(raw)
            self.assertEqual((found['unresolved'], found['wrong_usage']), ([], []), name)

    def test_who_owns_and_lists_what(self):
        rows = native212.Rows(self.parts['tilted'])
        home, = [s for s, o in rows.rows.items() if o['kind'] == 'GSMTool']
        self.assertEqual((rows.rows[home]['link']['owner'], rows.rows[home]['role'], rows.link(2, '_FtrList')[-1]), (2, 'Open_body', home))
        self.assertEqual([rows.kind(s) for s in rows.link(home, '_FtrList')], ['GSMAxisExplicit', 'GSMPlane', 'GSMPlane'])
        for s, kind, number in zip(rows.link(home, '_FtrList')[1:], ('GSMPlaneAngle', 'GSMPlaneOffset'), (9, 7)):
            d = rows.link(s, 'TypeObject')
            self.assertEqual((rows.kind(d), rows.field(s, 'Type')['value'], rows.rows[d]['link']['owner']), (kind, number, s))
            drive, = rows.link(s, '_FtrList')
            self.assertEqual((rows.link(drive, 'MAvalue'), rows.link(d, 'Component')), (rows.link(d, 'Angle' if number == 9 else 'Distance'), [rows.link(drive, 'MAvalue')]))

    def test_names_come_before_what_uses_them_and_wait_for_the_update(self):
        for name, raw in self.parts.items():
            self.assertEqual(names190.misplaced(names190.Part.read(raw)), [], name)
            rows, state = native212.Rows(raw), unbuilt193.State.of(raw)
            for s, o in rows.rows.items():
                if o['kind'] == 'SketchSupport' and isinstance(rows.link(s, 'GenerElts'), int):
                    self.assertGreater(o['ident'], rows.ident(rows.link(s, 'GenerElts')), name)
                # A text of a name is marked in every public part, 142,615 of 142,615 rows (H-193).
                if o['kind'] in ('GSMPlaneOffset', 'GSMPlaneAngle', 'GSMTool', 'ShortBrpLocation') or o['kind'] == 'GSMPlane' == o['role']:
                    self.assertTrue(state.stale(s), (name, o['kind']))

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_a_mirrored_frame_is_found(self):
        """Counterexample: the plane is right, V points the other way."""
        for name, feature, tell in (('first', 'Base', lambda v: [*v[:3], -v[3], -v[4], -v[5], *v[6:]]), ('faces', 'Boss', lambda v: [-v[0], -v[1], -v[2], *v[3:]])):
            rows = native212.Rows(self.parts[name])
            s = support(rows, feature)
            plane224._numbers(rows, s, tell(rows.field(s, 'DataBloc')['value']))
            raw = rows.raw()
            home = rows.uses(rows.find(feature))[0]
            self.assertGreater(next(x for x in place198.judge(place198.Part.read(raw)) if x[0] == home and x[1].startswith('sketch on'))[2], 1)
            back = studio.read(raw)[0]
            self.assertEqual(next(o for o in back['operations'] if o['name'] == feature)['plane'], 'frame')
            self.assertEqual(studio.agrees(studio.checked(plan(DESIGNS[name])), back), [f'{feature}: plane'])


class Reads(unittest.TestCase):
    def back(self, name, change):
        rows = native212.Rows(studio.write(plan(DESIGNS[name]))[0])
        change(rows)
        plan_, notes = studio.read(rows.raw())
        return {o['name']: o for o in plan_['operations']}, notes

    def test_a_sketch_that_was_moved_keeps_its_frame_and_a_hole_its_face(self):
        def move(rows):
            for name in ('Recess', 'Side'):
                f = rows.field(support(rows, name), 'DataBloc')
                f['value'] = [*f['value'][:6], *(float(o+4*h) for o, h in zip(f['value'][6:], f['value'][:3]))]
            # The section of the hole goes with its point.
            f = rows.field(rows.link(rows.link(rows.find('Side'), 'Profile'), 'AbsoluteAxis'), 'DataBloc')
            f['value'] = [*f['value'][:6], 30, 17, 4]
        ops, notes = self.back('faces', move)
        self.assertEqual((ops['Recess']['plane'], ops['Recess']['frame'][0]), ('frame', [4, 0, 20]))
        self.assertEqual((ops['Side']['on'], ops['Side']['x'], ops['Side']['y'], ops['Side']['down'], notes), (WALL, 17, 4, True, []))

    def test_an_offset_says_which_way_by_orientation(self):
        def turn(rows):
            s = rows.find('Low')
            rows.field(rows.link(s, 'TypeObject'), 'Orientation')['value'] = 0
        ops, _ = self.back('first', turn)
        # The rows of the plane now say another place than the nine numbers, so nothing follows it.
        self.assertEqual((ops['Low']['offset'], ops['Base']['plane'], ops['Hole.1']['plane']), (5, 'frame', 'Plane.1'))

    def test_a_plane_from_a_face_is_not_read_and_its_sketch_keeps_its_place(self):
        def lead(rows):
            face = rows.link(support(rows, 'Knob'), 'GenerElts')
            plane_ = next(s for s, o in rows.rows.items() if o['kind'] == 'GSMPlane' == o['role'])
            rows.put(rows.link(plane_, 'TypeObject'), 'RefPlane', native212.LINK, 0xc4, '', 'link E8', ('to', face))
        ops, _ = self.back('both', lead)
        self.assertNotIn('Plane.1', ops)
        self.assertEqual((ops['Post']['plane'], ops['Post']['frame'][0], ops['Knob']['on']['feature']), ('frame', [0, 0, 30], 'Post'))

    def test_a_hole_against_its_sketch_on_an_origin_plane(self):
        raw = studio.write(plan([BLOCK, hole('Hole.1', 20, 5, depth=8)]), 'specification')[0]
        rows = native212.Rows(raw)
        s = rows.find('Hole.1')
        rows.field(s, 'Rev')['value'] = 1
        plane224._numbers(rows, rows.link(rows.link(s, 'Profile'), 'AbsoluteAxis'), [0, 0, -1, 1, 0, 0, 20, 5, 0])
        plan_, notes = studio.read(rows.raw())
        self.assertEqual((plan_['operations'][1]['frame'], plan_['operations'][1]['y'], notes), ([[0, 0, 0], [1, 0, 0], [0, -1, 0]], -5, []))
        # In some parts Rev says the other way. The section then says where the hole goes (H-198).
        plan_, notes = studio.read(changed(raw, 'Hole.1', Rev=1))
        self.assertEqual(([plan_['operations'][1].get(k) for k in ('x', 'y', 'plane')], notes), ([20, 5, None], []))

    def test_what_tells_the_way_of_a_hole_where_its_section_does_not(self):
        raw = studio.write(plan([BLOCK, hole('Hole.1', 20, 5, depth=8)]), 'specification')[0]
        # No section and no RefPlane: 1 drills against the normal of the sketch, -1 along it (H-199). No note, and the other way is a check.
        for rev, along in ((1, -1), (0xffffffff, 1)):
            rows = native212.Rows(raw)
            s = rows.find('Hole.1')
            rows.field(s, 'Rev')['value'] = rev
            section = rows.link(s, 'Profile')
            rows.rows[section]['link']['links'] = [l for l in rows.rows[section]['link']['links'] if l[0] != 'AbsoluteAxis']
            back, notes = studio.read(rows.raw())
            op = back['operations'][1]
            self.assertEqual((notes, 'either' in op, len(op['check'])), ([], False, 2))
            self.assertEqual(op.get('frame', [0, 0, [0, 1, 0]])[2][1], along)
        # A section that starts beside the point of the sketch is right where the hole has a RefPlane. Without one it stays a doubt.
        for given in (True, False):
            rows = native212.Rows(raw)
            s = rows.find('Hole.1')
            plane224._numbers(rows, rows.link(rows.link(s, 'Profile'), 'AbsoluteAxis'), [0, 0, 1, 1, 0, 0, 21, 5, 0])
            if given:
                rows.put(s, 'RefPlane', native212.LINK, 0xc4, '', 'link E8', ('to', native212._plane(rows, 'XY')))
            back, notes = studio.read(rows.raw())
            op = back['operations'][1]
            self.assertEqual(('check' in op, 'either' in op, len(notes), op['x']), (given, not given, int(not given), 21))

    def test_the_comparison_finds_each_difference(self):
        for name, feature, change, what in (('first', 'Low', dict(offset=-6), ['Low: plane']), ('tilted', 'Tilt', dict(angle=31), ['Tilt: plane']), ('first', 'Hole.1', dict(down=False), ['Hole.1: plane']), ('first', 'Base', dict(plane='Plane.1'), ['Base: plane']),
                                            ('faces', 'Boss', dict(on=cap('Pad.1')), ['Boss: plane']), ('turned', 'Shaft.1', dict(plane='YZ'), ['Shaft.1: plane'])):
            a = studio.checked(plan(DESIGNS[name]))
            b = copy.deepcopy(a)
            next(o for o in b['operations'] if o['name'] == feature).update(change)
            self.assertEqual((studio.agrees(a, b), studio.agrees(a, a)), (what, []))


class Plans(unittest.TestCase):
    def test_refusals(self):
        boss = on('pad', 'P', rect(0, 0, 5, 5), 0, 3)
        beside = on('pad', 'Pad.2', rect(30, -30, 20, 60), 0, 20, plane='XY')
        for ops, why in (([plane('P1', offset=1)], 'first operation'), ([BLOCK, plane('P1', 'P2', offset=1), plane('P2', offset=1)], 'an earlier plane'), ([BLOCK, plane('P1', 'Pad.1', offset=1)], 'an earlier plane'),
                         ([BLOCK, plane('XY', offset=1)], 'this name'), ([BLOCK, plane('P1')], 'an offset, or an axis'), ([BLOCK, plane('P1', offset=1, angle=2, axis='X')], 'an offset, or an axis'), ([BLOCK, plane('P1', offset=1, reverse=True)], 'reverse cannot'),
                         ([BLOCK, plane('P1', axis='Z', angle=10)], 'run along XY'), ([BLOCK, plane('P1', axis='X', angle=30), plane('P2', 'P1', axis='Y', angle=10)], 'run along P1'), ([BLOCK, plane('P1', offset=float('nan'))], 'is not a number'),
                         ([BLOCK, dict(boss, plane='P1')], 'on an earlier plane'), ([BLOCK, plane('P1', offset=3), dict(boss, plane='P1', on=cap('Pad.1'))], 'one thing'), ([BLOCK, dict(boss, on=side('Pad.1', [0, 0], [1, 1]))], 'no such side'),
                         ([on('pad', 'Pad.1', dict(circle=[0, 0, 9]), 0, 5), dict(boss, on=dict(feature='Pad.1', face='side'))], 'flat face'), ([BLOCK, hole('H', 1, 2, on=cap('Pad.1'), down=False)], 'into the material'),
                         ([BLOCK, hole('H', 1, 2, down=True)], 'along the normal'), ([BLOCK, plane('P1', offset=3), dict(boss, plane='P1', down=True)], 'only a hole'), ([BLOCK, beside, dict(boss, on=cap('Pad.1'))], 'lies in the same plane'), ([BLOCK, plane('P1', offset=3), dict(kind='mirror', plane='Pad.1')], 'plane of the origin or an earlier plane')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops))

    def test_two_floors_apart_do_not_hide_each_other(self):
        pair = [dict(POCKET, name=n, profile=rect(x, -5, 10, 10)) for n, x in (('A', -20), ('B', 10))]
        raw = studio.write(plan([BLOCK, *pair, on('pad', 'Pin', dict(circle=[-15, 0, 2]), 0, 4, on=cap('A', 'start'))]))[0]
        self.assertEqual(studio.read(raw)[0]['operations'][3]['on'], cap('A', 'start'))

    @unittest.skipUnless(combine196 and place198, 'the rules of H-196 and H-198 are not in this checkout')
    def test_planes_at_random(self):
        r = random.Random(7)
        for _ in range(6):
            ops, known = [BLOCK], ['XY', 'YZ', 'ZX']
            for i in range(4):
                of, sizes = r.choice(known), {op['name']: op for op in ops}
                along = [a for k, a in enumerate('XYZ') if abs(plane224.plane(of, sizes)[1][k]) < 1e-9]
                ops.append(plane(f'E{i}', of, axis=r.choice(along), angle=round(r.uniform(-90, 90), 2)) if along and r.random() < .5 else plane(f'E{i}', of, offset=round(r.uniform(-20, 20), 2)))
                known.append(f'E{i}')
            ops += [on('pocket', f'C{i}', rect(r.uniform(-9, 0), r.uniform(-9, 0), 7, 8), -3, r.uniform(1, 9), plane=f'E{i}') for i in (1, 3)]+[hole('H', r.uniform(-9, 9), r.uniform(-9, 9), plane='E2', down=r.random() < .5)]
            raw = studio.write(plan(ops))[0]
            self.assertEqual([x for x in place198.judge(place198.Part.read(raw)) if x[2] is not None and x[2] > 1e-9 and 'waits' not in x[3]], [])
            again = studio.read(studio.write(studio.read(raw)[0])[0])[0]
            self.assertEqual(studio.agrees(studio.checked(plan(ops)), again), [])

    def test_the_record_is_cut_from_h188(self):
        self.assertEqual(plane224.learn(), json.loads(plane224.RECORD.read_text()))


if __name__ == '__main__':
    unittest.main()
