"""H-224: names of faces and their places, where holes stand, and what rings turn about, on rows of parts written here."""
import unittest

from catre import studio
from tools import native212, place198, trace224
from tools.test_forms224 import led
from tools.test_native212 import BLOCK, CORNER, DESIGNS, POCKET, cap, changed, plan, rect, side

BLIND = {'kind': 'pocket', 'name': 'Pocket.1', 'plane': 'XY', 'from': 0, 'to': 8, 'profile': rect(-10, -10, 20, 20)}
WALL = side('Pocket.1', [-10, -10], [10, -10])
HOLE = dict(kind='hole', name='H', x=20, y=5, diameter=4, depth=8)
FLAT = lambda notes: [n for n in notes if not n.endswith('decides')]


def dressed(edges, kind='fillet'):
    """A part with its solid and its history, and a dress-up that waits. So each name has a face that it was picked on."""
    ops = studio.checked(plan([BLOCK, BLIND]))['operations']
    raw, report = studio.write(plan(ops))
    assert report['route'] == 'complete'
    rows = native212.Rows(raw)
    called, find = dict(zip(('Pad.1', 'Pocket.1'), rows.features())), rows.find
    rows.find, rows.plan = lambda n: called.get(n) or find(n), {o['name']: o for o in ops}
    native212.dressed(rows, dict(kind=kind, name='F', radius=1, length=1, edges=edges), called['Pocket.1'])
    return rows.raw()


class Ends(unittest.TestCase):
    """The end of a pad or pocket is the face at its first limit, wherever that lies in the sketch."""
    def test_a_reversed_pocket(self):
        raw = studio.write(plan([{**BLOCK, 'from': -20}, BLIND, dict(kind='chamfer', name='C', length=1, edges=[[cap('Pocket.1', 'start'), WALL]])]))[0]
        back, notes = studio.read(raw)
        self.assertEqual((back['operations'][1]['to'], back['operations'][2]['edges'][0][1]['face'], notes), (8, 'start', []))
        back, notes = studio.read(changed(raw, 'Pocket.1', 'Direction', Rev=1))
        self.assertEqual((back['operations'][1]['from'], back['operations'][1]['to'], notes), (-8, 0, []))
        self.assertEqual([t['face'] for t in back['operations'][2]['edges'][0]], ['side', 'end'])
        self.assertNotIn('turned', back['operations'][1])

    def test_ends_of_several_outlines(self):
        pads = [dict(kind='pad', name=n, profile=rect(x, 0, 9, 9)) for n, x in (('P', 0), ('P_2', 20))]
        owner = {id(o): 'P' for o in pads}
        cut = lambda *edges: dict(kind='fillet', name='F', radius=1, edges=list(edges), places=[None]*len(edges))
        ops, lost = studio._related([*pads, cut([cap('P')], [cap('P'), side('P', [20, 0], [29, 0])])], dict(owner))
        self.assertEqual(lost, [])
        self.assertEqual(ops[2]['edges'][:2], [[cap('P')], [cap('P_2')]])
        self.assertEqual(ops[2]['edges'][2], [dict(cap('P'), also=[cap('P_2')]), side('P_2', [20, 0], [29, 0])])
        ops, lost = studio._related([*pads, cut([side('P', [0, 1], [9, 0])])], dict(owner))
        self.assertEqual((len(ops), lost), (2, ['F: it works on a face of P that is not read']))

    def test_faces_of_turned_features(self):
        shaft = dict(kind='shaft', name='S', profile=rect(5, 0, 20, 40), angles=[90, 0])
        self.assertEqual(studio._side(cap('S'), shaft), cap('S'))
        self.assertIsNone(studio._side(cap('S'), dict(shaft, angles=[360, 0])))
        # About a line the sketch got another frame. Names still speak of the one it was drawn in.
        moved = {'S': lambda q: [q[1]+5, q[0]]}
        self.assertEqual(studio._side(side('S', [0, 0], [40, 0]), shaft, moved=moved), side('S', [5, 0], [5, 40]))
        self.assertIsNone(studio._side(side('S', [0, 1], [40, 0]), shaft, moved=moved))

    def test_which_end_of_a_partial_turn_is_not_known(self):
        for angles in ([45, 45], [60, 30]):
            raw = studio.write(plan([dict(kind='shaft', name='S', plane='YZ', profile=rect(5, 0, 20, 40), angles=angles), dict(BLOCK, name='P'), dict(kind='fillet', name='F', radius=1, edges=[[cap('P')]])]))[0]
            self.assertEqual(studio.read(raw)[1], [])
            rows = native212.Rows(raw)
            ribbon, = rows.link(rows.find('F'), 'RibbonList')
            q, = native212._stated(rows, rows.link(ribbon, 'ObjectList')[0])
            rows.put(q, '_SpecList', native212.LINK, 0xe4, '', 'link E8', [('to', rows.find('S'))])
            back, notes = studio.read(rows.raw())
            self.assertEqual((back['operations'][2]['edges'], [w['swapped'] for w in back['operations'][0]['either']]), ([[cap('S')]], [False, True]))
            self.assertEqual(notes, ['S: no record shows to which side. The stored solid decides'])
        # With two readings of its turn there are four.
        shaft = dict(kind='shaft', name='S', profile=rect(5, 0, 20, 40), angles=[60, 30], either=[{}, dict(angles=[30, 60], swapped=True)])
        (op, _), _ = studio._related([shaft, dict(kind='shell', name='H', inside=1, outside=0, faces=[cap('S', 'start')], places=[None])], {id(shaft): 'S'})
        self.assertEqual(op['either'], [dict(swapped=False), dict(angles=[30, 60], swapped=True), dict(swapped=True), dict(angles=[30, 60], swapped=False)])

    def test_an_arc_and_the_line_between_its_ends(self):
        half = dict(kind='pad', name='P', profile=dict(points=[[0, -10], [0, 10]], edges=[['line'], ['arc', -10, 0]]))
        ends = side('P', [0, 10], [0, -10])
        for via in ([0, 0], [-10, 0]):
            self.assertEqual(studio._side(dict(ends, via=via), half), dict(ends, via=via))
        self.assertIsNone(studio._side(dict(ends, via=[10, 0]), half))
        self.assertIsNone(studio._side(ends, half))
        # One side alone needs no more than its ends, and the plan says no more.
        self.assertEqual(studio._side(dict(side('Pad.1', [-30, -30], [30, -30]), via=[0, -30]), BLOCK), CORNER[0])

    def test_a_copy_in_a_list(self):
        rows = type('R', (), dict(rows={1: dict(kind='Pad', link=dict()), 2: dict(kind='Pad', link=dict(owner=9, model=1)), 3: dict(kind='Pad', link=dict(owner=9, model=1)), 9: dict(kind='GenerativeTool', link=dict(owner=8))},
                                  kind=lambda self, s: self.rows[s]['kind'], link=lambda self, s, n: [2, 3]))()
        self.assertEqual(native212._made(rows, ('E', 3, '2'), str), dict(feature='1', face='end', copy=['8', 2]))
        self.assertEqual(native212._made(rows, ('E', 1, '1'), str), dict(feature='1', face='start'))
        for more in (dict(copy=['R', 1]), dict(more=True)):
            with self.assertRaisesRegex(studio.Refused, 'read, not written'):
                studio.checked(plan([BLOCK, dict(kind='fillet', name='F', radius=1, edges=[[CORNER[0], dict(CORNER[1], **more)]])]))


class Traces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = dressed([[cap('Pad.1'), CORNER[0]], CORNER, [cap('Pad.1')], [WALL, cap('Pad.1', 'start')]])

    def test_places_of_edges_and_faces(self):
        back, notes = studio.read(self.raw)
        places, name = back['places']['F'], [o['name'] for o in back['operations']]
        self.assertEqual((notes, name[-1], len(places)), ([], 'F', 4))
        line = lambda p: sorted([p['on'][0][0], p['on'][0][2]])
        self.assertEqual((line(places[0]), places[0]['on'][0][1]), ([[-30, -30, 20], [30, -30, 20]], [0, -30, 20]))
        self.assertEqual(line(places[1]), [[30, -30, 0], [30, -30, 20]])
        self.assertEqual((places[2]['on'][0]['kind'], {p[2] for p in places[2]['on'][0]['points']}), ('plane', {20}))
        self.assertEqual(line(places[3]), [[-10, -10, 0], [10, -10, 0]])
        # They are told beside the plan. It can be written as before.
        self.assertEqual(studio.checked(back)['operations'][-1]['edges'], back['operations'][-1]['edges'])

    def test_a_face_without_a_name_keeps_its_place(self):
        real = native212._made

        def deaf(rows, tree, name):
            if tree[2] == '2':
                raise native212.Refused('no such name')
            return real(rows, tree, name)
        native212._made = deaf
        try:
            back, notes = studio.read(self.raw)
            self.assertEqual(([len(e) for e in back['operations'][-1]['edges']], notes), ([0, 2, 0, 2], []))
            with self.assertRaisesRegex(studio.Refused, 'an edge is two faces'):
                studio.write(back)
            # Without the solid nothing is left of it, and a note says so.
            spot, native212.Places.spot = native212.Places.spot, lambda *a: None
            try:
                self.assertEqual(studio.read(self.raw)[1], ['F: no such name'])
            finally:
                native212.Places.spot = spot
        finally:
            native212._made = real

    def test_what_limits_an_edge_is_told(self):
        rows = native212.Rows(self.raw)
        ribbon = rows.link(rows.find('F'), 'RibbonList')[0]
        s = rows.link(ribbon, 'ObjectList')[0]
        self.assertFalse(native212._limited(rows, s))
        label = native212._first(rows, native212._first(rows, s, 'AreteInit') or s, 'Label')
        rows.put(label, '_BeginLimits', native212.LINK, 0xc4, '', 'link E8', ('to', label))
        self.assertTrue(native212._limited(rows, s))
        for place in (None, dict(one=True)):
            back = dict(plan([BLOCK, dict(kind='fillet', name='F', radius=1, edges=[CORNER])]), places={'F': [place]})
            self.assertEqual(len(studio.checked(back)['operations']), 2) if place is None else self.assertRaisesRegex(studio.Refused, 'one piece', studio.checked, back)

    def test_a_flat_face_of_any_feature(self):
        part = place198.Part.read(self.raw)
        traces = trace224.Traces(self.raw, part)
        face = next(s for s, (o, _) in part.rows.items() if o['kind'] == 'FeatureRSUR')
        kind, p, n, rounds = traces.carrier(face)
        self.assertEqual((kind, p[2], list(map(abs, n)), rounds), ('plane', 20, [0, 0, 1], []))
        with self.assertRaises(trace224.ERRORS):
            traces.edge(face)


class Holes(unittest.TestCase):
    """The section of a hole says where it starts and which way it goes."""
    @classmethod
    def setUpClass(cls):
        cls.raw = studio.write(plan([BLOCK, HOLE]), 'specification')[0]

    def hole(self, change):
        rows = native212.Rows(self.raw)
        s = rows.find('H')
        change(rows, s, rows.link(rows.link(s, 'Profile'), 'AbsoluteAxis'))
        back, notes = studio.read(rows.raw())
        return next((o for o in back['operations'] if o['kind'] == 'hole'), None), notes

    def numbers(self, *values):
        from tools import plane224
        return lambda rows, s, section: plane224._numbers(rows, section, list(values))

    def test_as_written(self):
        op, notes = self.hole(lambda *a: None)
        self.assertEqual((op['x'], op['y'], 'plane' in op, 'either' in op, notes), (20, 5, False, False, []))

    def test_against_the_sketch_and_across_it(self):
        op, notes = self.hole(self.numbers(0, 0, -1, 1, 0, 0, 20, 5, 0))
        self.assertEqual((op['frame'], op['x'], op['y'], notes), ([[0, 0, 0], [1, 0, 0], [0, -1, 0]], 20, -5, []))
        op, notes = self.hole(self.numbers(1, 0, 0, 0, 1, 0, 20, 5, 0))
        self.assertEqual((op['frame'], op['x'], op['y'], notes), ([[20, 5, 0], [0, 1, 0], [0, 0, 1]], 0, 0, []))

    def test_lines_on_the_other_side_of_the_start(self):
        def turned(rows, s, section):
            sketch = rows.link(s, 'Profile')
            for q in rows.group(sketch):
                f = rows.field(q, 'DataBloc') if rows.kind(q) == '2DLine' else None
                if f and f['value']:
                    f['value'][0], f['value'][2] = -f['value'][0], -f['value'][2]
        op, notes = self.hole(turned)
        self.assertEqual((op['frame'][2], op['y'], notes), ([0, -1, 0], -5, ['H: no record shows to which side. The stored solid decides']))
        self.assertEqual([(w.get('y'), w.get('frame')) for w in op['either']], [(None, None), (5, [[0, 0, 0], [1, 0, 0], [0, 1, 0]])])

    def test_a_section_elsewhere_is_one_reading(self):
        op, notes = self.hole(self.numbers(0, 0, 1, 1, 0, 0, 12, 7, 0))
        self.assertEqual((op['x'], op['y'], len(notes)), (12, 7, 1))
        self.assertEqual([(w.get('x'), w.get('y')) for w in op['either']], [(None, None), (20, 5)])

    def test_no_section(self):
        op, notes = self.hole(lambda rows, s, section: rows.put(rows.link(s, 'Profile'), 'AbsoluteAxis', native212.LINK, 0xc4, '', 'empty E9 04', None))
        self.assertEqual((op['x'], op['y'], len(op['either']), len(notes)), (20, 5, 2, 1))
        self.assertEqual(op['either'][1]['frame'][2], [0, -1, 0])

    def test_a_left_hand_thread(self):
        raw = studio.write(plan([BLOCK, dict(HOLE, thread=dict(diameter=5, pitch=.8, depth=6))]))[0]
        self.assertNotIn('left', studio.read(raw)[0]['operations'][1]['thread'])
        back, notes = studio.read(changed(raw, 'H', SensThread=1))
        self.assertEqual((back['operations'][1]['thread']['left'], notes), (True, ['H: its thread has another sense, and no record shows which. It is taken as left-hand']))
        with self.assertRaisesRegex(studio.Refused, 'left-hand'):
            studio.write(back)


class Rings(unittest.TestCase):
    """A ring about a round wall has its axis. About a flat face the point is open."""
    def about(self, tree, **given):
        raw = studio.write(plan([BLOCK, {**POCKET, 'profile': dict(circle=[4, 3, 5])}, DESIGNS['shaft'][0] | dict(name='S'), HOLE]), 'specification')[0]
        where = native212.Places(raw)()
        part, rows = where.part, native212.Rows(raw)
        from tools import pattern224
        serial = rows.find(tree[0])
        home = rows.uses(serial)[0] if tree[0] != 'H' else rows.link(serial, 'Profile')
        inner = []
        if len(tree) > 2:
            wanted = [e for e in part.owned[home] if part.kind(e) in ('2DLine', '2DCircle') and part.value(e, 'ReportName')]
            inner = [('E', home, str(part.value(e, 'ReportName')[-1])) for e in wanted if tree[2](part.kind(e), part.value(e, 'DataBloc'))][:1]
            self.assertTrue(inner)
        return pattern224._turned_about(part, where, ('E', serial, tree[1], *inner))

    def test_walls(self):
        upright, level = (lambda k, v: abs(v[2]) < 1e-9), (lambda k, v: abs(v[3]) < 1e-9)
        self.assertEqual(self.about(('Pocket.1', '0', lambda k, v: k == '2DCircle')), ([[4, 3, 0], [0, 0, 1]], []))
        self.assertEqual(self.about(('S', '0', upright)), ([[0, 0, 0], [0, 0, 1]], []))
        self.assertEqual(self.about(('S', '0', level)), (None, [[0, 0, 0]]))
        line, more = self.about(('H', '0', level))
        self.assertEqual((line, more), ([[20, 5, 0], [0, 0, 1]], []))
        self.assertIsNone(self.about(('Pad.1', '0', upright))[0])
        line, more = self.about(('Pocket.1', '2'))
        self.assertEqual((line, [list(map(float, p)) for p in more]), (None, [[4, 3, 0], [0, 0, 0]]))

    def test_about_a_plane(self):
        ring = studio.write(plan([dict(kind='plane', name='Q', of='XY', offset=14), BLOCK, HOLE, dict(kind='circpattern', name='C', axis='Z', count=4)]))[0]
        back, notes = studio.read(led(ring, 'C', 'Direction', 'Q'))
        op = next(o for o in back['operations'] if o['kind'] == 'circpattern')
        self.assertEqual((op['line'], op['either'], FLAT(notes), len(notes)), ([[0, 0, 14], [0, 0, 1]], [{}], [], 1))


if __name__ == '__main__':
    unittest.main()
