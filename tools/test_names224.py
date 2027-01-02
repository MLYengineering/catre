"""H-224: names of faces and their places, where holes stand, and what rings turn about, on rows of parts written here."""
import json
from math import pi
from pathlib import Path
from shutil import which
import struct
import subprocess
from types import SimpleNamespace
import unittest
from unittest import mock

from catre import studio
from tools import native212, place198, solid224, trace224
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
        # One piece of them: its place has to say which, so the names stay together.
        ops, lost = studio._related([*pads, dict(cut([cap('P')]), places=[dict(one=True)])], dict(owner))
        self.assertEqual((ops[2]['edges'], lost), ([[dict(cap('P'), also=[cap('P_2')])]], []))
        ops, lost = studio._related([*pads, cut([side('P', [0, 1], [9, 0])])], dict(owner))
        self.assertEqual((len(ops), lost), (2, ['F: it works on a face of P that is not read']))

    def test_faces_of_turned_features(self):
        shaft = dict(kind='shaft', name='S', profile=rect(5, 0, 20, 40), angles=[90, 0])
        self.assertEqual(studio._side(cap('S'), shaft), cap('S'))
        self.assertIsNone(studio._side(cap('S'), dict(shaft, angles=[360, 0])))
        # About a line the sketch got another frame. Names still speak of the one it was drawn in.
        to = lambda q: [q[1]+5, q[0]]
        self.assertEqual(studio._side(side('S', [0, 0], [40, 0]), shaft, to=to), side('S', [5, 0], [5, 40]))
        self.assertIsNone(studio._side(side('S', [0, 1], [40, 0]), shaft, to=to))

    def test_which_end_of_a_partial_turn_is_not_known(self):
        for angles in ([45, 45], [60, 30]):
            raw = studio.write(plan([dict(kind='shaft', name='S', plane='YZ', profile=rect(5, 0, 20, 40), angles=angles), dict(BLOCK, name='P'), dict(kind='fillet', name='F', radius=1, edges=[[cap('P')]])]))[0]
            self.assertEqual(len(studio.read(raw)[1]), int(angles[0] != angles[1]))
            rows = native212.Rows(raw)
            ribbon, = rows.link(rows.find('F'), 'RibbonList')
            q, = native212._stated(rows, rows.link(ribbon, 'ObjectList')[0])
            rows.put(q, '_SpecList', native212.LINK, 0xe4, '', 'link E8', [('to', rows.find('S'))])
            back, notes = studio.read(rows.raw())
            self.assertEqual((back['operations'][2]['edges'], [w['swapped'] for w in back['operations'][0]['either']]), ([[cap('S')]], [False, True] if angles[0] == angles[1] else [False, True, True, False]))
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

    def test_the_end_of_one_outline_of_several(self):
        """A MultiPad names an end by its key and the `Result` of the domain. Ends that became one hold several."""
        kinds = {1: 'MultiPad', 5: 'ExtrusionDomain', 6: 'GeometricalElement3D', 7: 'ExtrusionDomain', 8: 'GeometricalElement3D', 9: 'Pad', 10: 'Solid'}
        rows = type('R', (), dict(rows={s: dict(kind=k, link=dict(owner={6: 5, 8: 7, 10: 9}.get(s, 1))) for s, k in kinds.items()}, kind=lambda self, s: self.rows[s]['kind'] if s in self.rows else None))()
        end = dict(feature='1', face='end', domain=5)
        self.assertEqual(native212._made(rows, ('E', 1, '2', ('E', 6, '0')), str), end)
        self.assertEqual(native212._made(rows, ('E', 1, '1', ('E', 6, '0'), ('E', 8, '0')), str), dict(end, face='start', also=[dict(end, face='start', domain=7)]))
        with self.assertRaisesRegex(native212.Refused, 'no outline or limit'):
            native212._made(rows, ('E', 1, '2', ('E', 10, '0')), str)
        # Each domain became an operation. Only the one that is meant, and no domain in the plan.
        pads = [dict(kind='pad', name=n, profile=rect(x, 0, 9, 9), **{'from': 0, 'to': z}) for n, x, z in (('1', 0, 5), ('1_2', 20, 8))]
        owner, asked = {id(q): '1' for q in pads}, lambda ref, parts, at=(20, 0): studio._related([*pads, dict(kind='fillet', name='F', radius=1, edges=[[ref, side('1', at, [at[0]+9, 0])]], places=[None])], owner, parts=parts)[0][-1]['edges']
        ref = dict(end, domain=7)
        self.assertEqual(asked(dict(ref), {'1': 5, '1_2': 7})[0][0], cap('1_2'))
        self.assertEqual(asked(dict(ref, domain=5), {'1': 5, '1_2': 7}, (0, 0))[0][0], cap('1'))

    def test_the_history_puts_the_domain_around_a_side(self):
        kinds = {70: 'MultiPad', 110: 'GeometricalElement3D', 109: 'ExtrusionDomain', 15: 'PRTSketch', 3: 'Mirror'}
        part = SimpleNamespace(rows={s: (None, dict(owner={110: 109}.get(s, 1))) for s in kinds}, kind=kinds.get)
        ask = trace224.Traces.__new__(trace224.Traces)
        ask.part, plain = part, ask._plain
        one = ('E', 70, '0', ('E', 15, '3'))
        self.assertEqual(plain(('E', 70, '0', ('E', 110, None, ('E', 15, '3')))), one)
        self.assertEqual(plain(('S', None, None, ('E', 70, '0', ('E', 110, None, ('E', 15, '3'))), ('E', 70, '2', ('E', 110, '0')))), ('S', None, None, one, ('E', 70, '2', ('E', 110, '0'))))
        # The image of a face has the name of the face there. So two faces can have one name, and then it tells none of them.
        self.assertEqual(plain(('E', 3, None, one)), one)
        self.assertEqual(plain(('E', 4, None, one)), ('E', 4, None, one))

    def test_faces_by_a_name_that_grew_or_was_mirrored(self):
        a, b, c = (('E', 9, '0', ('E', 15, k)) for k in '123')
        held = {}
        ask = trace224.Traces.__new__(trace224.Traces)
        ask.part = SimpleNamespace(rows={}, kind={3: 'Mirror', 9: 'Pad'}.get, past=dict(results={1: dict(cells=[])}), cell_name=lambda k: held[k], cell_tags={k: [k*10] for k in range(1, 5)},
                                   kernel=SimpleNamespace(kind=lambda t: 0x5f))

        def found(tree, *names):
            held.clear()
            held.update(enumerate(names, 1))
            ask.part.past['results'][1]['cells'] = list(held)
            return ask.cells(tree, 1)
        merged = ('S', None, None, a, b)
        self.assertEqual(found(a, a, b), [10])
        self.assertEqual(found(a, merged, c), [10])                     # it has more names since
        self.assertEqual(found(merged, a, c), [10])                     # the result is older than the union
        self.assertEqual(found(merged, a, b), [])                       # two faces still, and the name means one
        self.assertEqual(found(('E', 3, None, a), a, b), [10])          # the face and its image became one
        self.assertEqual(found(('E', 3, None, a), a, a), [])            # they did not

    def test_the_image_of_a_face(self):
        """A mirrored body names its faces by the mirror, no key, and the whole name of the face they are the image of."""
        rows = type('R', (), dict(rows={s: dict(kind=k, link=dict()) for s, k in ((1, 'Pad'), (5, 'Mirror'), (6, 'Mirror'))}, kind=lambda self, s: self.rows[s]['kind']))()
        one = ('E', 5, None, ('E', 1, '2'))
        self.assertEqual(native212._made(rows, one, str), dict(feature='1', face='end', copy=['5', 1]))
        self.assertEqual(native212._made(rows, ('E', 6, None, one), str), dict(feature='1', face='end', copy=['6', 1, '5', 1]))
        # Of a face that several became the first that has a name counts.
        self.assertEqual(native212._made(rows, ('E', 6, None, ('S', None, None, ('E', 5, None, ('E', 9, '2')), one)), str)['copy'], ['6', 1, '5', 1])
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
        # The names at both ends. The row above is no name, and what is none is left out.
        self.assertEqual(native212._picked(rows, s, str)[1].get('bounds'), None)
        names = native212._stated(rows, s)
        for field, q in (('_BeginLimits', names[1]), ('_EndLimits', names[0])):
            rows.put(label, field, native212.LINK, 0xc4, '', 'link E8', ('to', q))
        found, spot = native212._picked(rows, s, str)
        left, right = (native212._located(rows, q, str) for q in names)
        self.assertEqual(spot['bounds'], dict(ends=[[right], [left]], left=found.index(left)))
        # A whole face keeps what lies beside its piece, in the order of the selection.
        wall = next(q for q in (rows.link(label, '_Supports') or [rows.link(label, n) for n in ('_LeftSupport', '_RightSupport')]))
        rows.put(wall, '_Limits', native212.LINK, 0xc4, '', 'link E8', ('to', names[1]))
        beside = [[], []]
        beside[found.index(left)] = [right]
        self.assertEqual(native212._picked(rows, s, str)[1]['bounds']['beside'], beside)
        # Names of the plan: of a feature that became several operations, and nothing for one that is not here.
        pads = [dict(kind='pad', name='P', profile=rect(0, 0, 9, 9)), dict(kind='fillet', name='F', radius=1, edges=[[cap('P'), side('P', [0, 0], [9, 0])]],
                places=[dict(one=True, bounds=dict(ends=[[side('P', [9, 0], [9, 9])], [cap('gone')]], left=1))])]
        (_, done), lost = studio._related(pads, {id(pads[0]): 'P', id(pads[1]): 'F'})
        self.assertEqual((done['places'][0]['bounds'], lost), (dict(ends=[[side('P', [9, 0], [9, 9])], []], left=1), []))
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

    def test_counterdrilled_and_tapered(self):
        for more, number, kind, sizes in ((dict(counterdrill=[8, 2, 90]), 4, 'HoleCounterDrilledType', ['Diameter', 'Depth', 'Angle']), (dict(counterdrill=[8, 2, 120], depth=None), 4, 'HoleCounterDrilledType', ['Diameter', 'Depth', 'Angle']),
                                          (dict(taper=30), 1, 'HoleTaperedType', ['Angle']), (dict(taper=20, bottom=120), 1, 'HoleTaperedType', ['Angle'])):
            want = plan([BLOCK, dict(HOLE, **more)])
            raw, report = studio.write(want)
            back, notes = studio.read(raw)
            self.assertEqual((report['route'], notes, studio.agrees(studio.checked(want), back)), ('specification', [], []))
            rows = native212.Rows(raw)
            s = rows.find('H')
            head = rows.link(s, 'TypeObject')
            self.assertEqual((rows.field(s, 'Type')['value'], rows.kind(head), [rows.rows[q]['role'] for q in rows.link(head, '_FtrList')]), (number, kind, sizes))
            # Each size is a parameter of the hole: one row more in its list for each, in front of them the head itself.
            own = rows.link(s, '_FtrList')
            self.assertEqual([rows.kind(q) for q in own[own.index(head)+1:]][:len(sizes)], ['MFparameter']*len(sizes))

    def test_heads_that_do_not_fit(self):
        for more, why in ((dict(taper=30, depth=None), 'needs a depth'), (dict(taper=30, counterbore=[14, 3]), 'one head'), (dict(counterdrill=[HOLE['diameter'], 4, 90]), 'wider and shorter'),
                          (dict(counterdrill=[8, 2, 90], countersink=[2, 90]), 'one head'), (dict(taper=30, thread=dict(diameter=9, pitch=1, depth=3)), 'thread in a tapered')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, dict(HOLE, **more)]))

    def test_no_section(self):
        op, notes = self.hole(lambda rows, s, section: rows.put(rows.link(s, 'Profile'), 'AbsoluteAxis', native212.LINK, 0xc4, '', 'empty E9 04', None))
        # Rev tells the way then, by a counted rule (H-199). The other one is asked only if the stored solid is another.
        self.assertEqual((op['x'], op['y'], len(op['check']), 'either' in op, notes), (20, 5, 2, False, []))
        self.assertEqual(op['check'][1]['frame'][2], [0, -1, 0])

    def test_a_left_hand_thread(self):
        raw = studio.write(plan([BLOCK, dict(HOLE, thread=dict(diameter=5, pitch=.8, depth=6))]))[0]
        self.assertNotIn('left', studio.read(raw)[0]['operations'][1]['thread'])
        back, notes = studio.read(changed(raw, 'H', SensThread=1))
        self.assertEqual((back['operations'][1]['thread']['left'], notes), (True, ['H: its thread has another sense, and no record shows which. It is taken as left-hand']))
        with self.assertRaisesRegex(studio.Refused, 'left-hand'):
            studio.write(back)
        self.assertEqual(studio.agrees(studio.read(raw)[0], back), ['H: thread'])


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
        self.assertEqual((op['line'], 'either' in op, notes), ([[0, 0, 14], [0, 0, 1]], False, []))      # through the origin of the part (H-199)


def rows_of(raw):
    """The part as rows that can be changed, with the helpers of tools.test_chain224."""
    from tools.test_chain224 import Part
    part = Part.__new__(Part)
    part.rows = native212.Rows(raw)
    part.find, part.row = part.rows.find, part.rows.rows
    return part


def built(*plans):
    """(volume, middle, errors) of each plan in the modeller of the program, its first reading, without a stored solid."""
    script = '''import { Kernel, oc, lib } from './tools/cad/load.mjs';
const { settle } = await lib('settle'), { loose } = await lib('planes'); let text = ''; for await (const c of process.stdin) text += c;
console.log(JSON.stringify(JSON.parse(text).map(p => { const K = new Kernel(oc), r = settle(K, p, null, loose); return [K.volume(r.shape), K.props(r.shape).cog, Object.values(r.errors)]; })));'''
    done = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(plans), capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
    assert done.returncode == 0, done.stderr[-600:]
    return json.loads(done.stdout)


def unnamed(plan_):
    """The plan without the names of its edges and faces. What it works on is known by the places alone."""
    return dict(plan_, operations=[dict(op, edges=[[] for _ in op['edges']]) if 'edges' in op else op for op in plan_['operations']])


@unittest.skipUnless(which('node'), 'node is not installed')
class Crossings(unittest.TestCase):
    """Places where the solid was moved since, lies in a further body, or has no features. The block holds 72,000 - 3,200 mm³."""
    # Rounds of 1 mm along 60 and 20 meet in a corner. There both take away the integral of (1 - sqrt(1 - u * u)) ** 2 from 0 to 1.
    cut = 60*60*20-20*20*8-80*(1-pi/4)+5/3-pi/2

    def setUp(self):
        self.part = rows_of(dressed([[cap('Pad.1'), CORNER[0]], CORNER]))
        self.pad, self.pocket, self.fillet = self.part.rows.features()

    def near(self, a, b, e=1e-4):
        self.assertLess(abs(a-b), e)

    def test_picked_before_a_move(self):
        move = self.part.add('GSMTranslate', self.part.rows.body)
        for c, v in zip('XYZ', (100.0, -4.0, 5.0)):
            self.part.led(move, f'Coord{c}', self.part.size(move, v, f'Coord{c}'))
        back, notes = self.part.holds('PartBody', self.pad, self.pocket, move, self.fillet).read()
        self.assertEqual((len(notes), [p['after'] for p in back['places']['F']]), (1, ['Pocket_Rect']*2))
        named, placed = built(back, unnamed(back))
        for volume, middle, errors in (named, placed):
            self.assertEqual(errors, [])
            self.near(volume, self.cut)
            self.near(middle[0], 100, .01)
        # A solid that belongs to nothing that is read gives no place. The names still do.
        lost = studio._since
        try:
            studio._since = lambda doc, ops, made: lost(doc, ops, {})
            back, notes = self.part.read()
        finally:
            studio._since = lost
        self.assertEqual((len(back['operations'][-1]['edges']), 'places' in back, len(notes)), (2, False, 1))

    def test_in_a_further_body(self):
        body = self.part.add('MechanicalTool', 2)
        native212.Rows.put(self.part.rows, body, 'MMAlias', 18, 0xc0, '', 'value E8', 'Body.2')
        self.part.holds('PartBody', chain=False).holds(body, self.pad, self.pocket, self.fillet)
        for s in (self.pad, self.pocket, self.fillet):
            self.part.row[s]['link']['owner'] = body
        self.part.rows.put(2, '_FtrList', native212.LIST, 0xe4, '', 'link E8', [('to', s) for s in [*self.part.rows.link(2, '_FtrList'), body]])
        back, notes = self.part.read()
        self.assertEqual(([o['kind'] for o in back['operations']], [p['after'] for p in back['places']['F']], notes), (['body', 'pad', 'pocket', 'fillet'], ['Pocket_Rect']*2, []))
        for plan_ in (back, unnamed(back)):
            (volume, _, errors), = built(plan_)
            self.assertEqual(errors, [])
            self.near(volume, self.cut)
        # A place in the PartBody is none in a further body, also where the same block stands there.
        body, block, _, cut = back['operations']
        other = dict(back, operations=[block, body, dict(block, name='Other'), cut], places={'F': [dict(p, after='Pad_Block') for p in back['places']['F']]})
        self.assertEqual(built(unnamed(other))[0][2], ['an edge that was selected is no longer there'])

    def test_on_a_solid_without_features(self):
        """The names are those of a pad that is gone, so the places do."""
        solid = self.part.rows.link(self.pocket, 'ResultOUT')
        self.part.row[solid]['link']['owner'] = self.part.rows.body
        self.part.rows.put(self.part.rows.body, '_FtrList', native212.LIST, 0xe4, '', 'link E8', [('to', s) for s in (solid, self.fillet)])
        self.part.rows.put(self.fillet, 'ResultIN', native212.LINK, 0xc8, '', 'link E8', ('to', solid))
        back, notes = self.part.read()
        self.assertEqual(([o['kind'] for o in back['operations']], back['operations'][1]['edges'], notes), (['solid', 'fillet'], [[], []], []))
        (volume, _, errors), = built(back)
        self.assertEqual(errors, [])
        self.near(volume, self.cut)
        # Moved after it was imported, and picked before.
        move = dict(kind='translate', name='T', by=[0, 50, 0])
        moved = dict(back, operations=[back['operations'][0], move, back['operations'][1]], places={'F': [dict(p, after='Solid.1') for p in back['places']['F']]})
        (again, middle, errors), = built(moved)
        self.assertEqual(errors, [])
        self.near(again, self.cut)
        self.near(middle[1], 50, .01)

    def test_a_side_whose_corner_two_curves_state_apart(self):
        """Curves of a sketch meet within 0.001 mm. The outline holds one point for both, and the name that of its own curve."""
        line = ['line']
        op = dict(kind='pad', name='P', profile=dict(points=[[0, 0], [9, 0], [9, 5], [0, 5]], edges=[line, ['arc', 11, 2.5], line, line]))
        side = lambda a, b: studio._side(dict(feature='P', face='side', at=[a, b]), op)
        self.assertEqual(side([9, 0.0007], [9.0004, 5]), dict(feature='P', face='side', at=[[9, 0], [9, 5]]))
        self.assertEqual(side([9.0004, 5], [9, 0.0007])['at'], [[9, 5], [9, 0]])
        self.assertIsNone(side([9, 0.01], [9, 5]))

    def test_two_faces_of_an_import_that_share_two_edges(self):
        rows, face = self.part.rows, lambda tag: dict(feature='I', face='stored', tag=tag, row=7)
        real, stated, place = native212._located, native212._stated, type('P', (), dict(raw=b'', spot=lambda self, s, user: self.on))()
        rows.places, shared = place, mock.patch.object(solid224, 'stored', lambda raw: type('S', (), dict(between=lambda self, row, a, b: a+b-10))())
        try:
            native212._stated, native212._located = (lambda rows, s: [5, s]), (lambda rows, q, name: face(q))
            with shared:
                for s, on, want in ((6, None, dict(left=0)), (6, [1], dict(on=[1], left=0)), (7, [1], dict(on=[1], one=True, left=0)), (7, [1, 2], 0), (7, None, 0)):
                    place.on = on and dict(on=on)
                    if want == 0:
                        with self.assertRaisesRegex(native212.Refused, 'do not tell apart'):
                            native212._picked(rows, s, str, place)
                    else:
                        self.assertEqual(native212._picked(rows, s, str, place), ([face(5), face(s)], want))
        finally:
            native212._located, native212._stated = real, stated

    def test_a_face_of_what_is_switched_off_has_no_place(self):
        pads = [dict(kind='pad', name=n, profile=rect(x, 0, 9, 9), **more) for n, x, more in (('P', 0, {}), ('Q', 20, dict(off=True)))]
        spot = dict(on=[dict(kind='plane', points=[[20, 0, 5], [29, 9, 5]])])
        cut = lambda *e, **more: dict(kind='fillet', name='F', radius=1, edges=[list(e)], places=[spot], **more)
        owner = {id(o): o['name'] for o in pads}
        self.assertEqual(studio._related([*pads, cut(cap('Q'))], dict(owner))[1], ['F: it works on a face of Q that is switched off'])
        self.assertEqual(studio._related([*pads, cut(cap('Q'), cap('P'))], dict(owner))[1], ['F: it works on a face of Q that is switched off'])
        self.assertEqual(studio._related([*pads, cut(cap('Q'), off=True)], dict(owner))[0][2]['edges'], [[cap('Q')]])
        # One that is not read keeps its place, and a shared face the names of what is there.
        ops, lost = studio._related([*pads, cut(cap('R')), dict(cut(dict(cap('P'), also=[cap('Q')])), name='G')], dict(owner))
        self.assertEqual(([o['edges'] for o in ops[2:]], lost), ([[[]], [[cap('P')]]], []))

        # Nor has one of what is off and not read, which only `left` names.
        alone = lambda left: studio._related([pads[0], cut(cap('R'))], dict(owner), {}, left)
        self.assertEqual((alone(['R: Loft is not read yet'])[1], alone(['R2: Loft is not read yet'])[1]), (['F: it works on a face of R that is switched off'], []))

    def test_a_copy_goes_with_its_pattern(self):
        pin, row = dict(kind='pad', name='P', profile=rect(0, 0, 9, 9)), dict(kind='rectpattern', name='R')
        cut = dict(kind='fillet', name='F', radius=1, edges=[[dict(cap('P'), copy=['R', 1])]], places=[None])
        said = lambda *ops: (lambda ops, lost: lost or ops[-1]['edges'])(*studio._related([pin, *ops, cut], {id(pin): 'P'}))
        self.assertEqual([said(row), said(), said(dict(row, off=True))], [[[dict(cap('P'), copy=['R', 1])]], ['F: it works on a face of P that is not read'], ['F: it works on a face of P that is switched off']])

    def test_a_thread_is_limited_by_the_end_beside_its_wall(self):
        pads = [dict(kind='pad', name=n, profile=dict(circle=[x, 0, 5])) for n, x in (('P', 0), ('P_2', 20))]
        thread = dict(kind='thread', name='T', face=dict(feature='P', face='side', circle=[20, 0, 5]), limit=cap('P'), places=[None, None])
        (*_, op), lost = studio._related([*pads, thread], {id(o): 'P' for o in pads})
        self.assertEqual((op['face'], op['limit'], lost), (dict(feature='P_2', face='side'), cap('P_2'), []))

    def test_a_partial_turn_that_is_off_needs_no_reading(self):
        shaft, shell = dict(kind='shaft', name='S', profile=rect(5, 0, 20, 40), angles=[60, 0]), dict(kind='shell', name='H', inside=1, outside=0, faces=[cap('S')], places=[None])
        either = lambda a, b: 'either' in studio._related([dict(shaft, **a), dict(shell, **b)], {})[0][0]
        self.assertEqual([either({}, {}), either({}, dict(off=True)), either(dict(off=True), dict(off=True))], [True, False, False])

    def test_half_an_ellipse_and_the_line_between_its_ends(self):
        half = dict(kind='pad', name='P', profile=dict(points=[[0, -5], [0, 5]], edges=[['line'], ['ellipse', [-10, 0], [0, 0], [10, 0], [0, 5]]]))
        ends = side('P', [0, 5], [0, -5])
        for via in ([0, 0], [-10, 0]):
            self.assertEqual(studio._side(dict(ends, via=via), half), dict(ends, via=via))
        self.assertIsNone(studio._side(dict(ends, via=[10, 0]), half))
        self.assertEqual(studio._side(dict(ends, via=[3, 7]), half, to=lambda q: [q[0]-3, q[1]-7] if q == [3, 7] else q), dict(ends, via=[0, 0]))
        wave = dict(half, profile=dict(half['profile'], edges=[['line'], ['spline', [-10, 0]]]))
        self.assertEqual(studio._side(dict(ends, via=[0, 0]), wave), dict(ends, via=[0, 0]))
        self.assertIsNone(studio._side(ends, wave))

    def test_a_hole_up_to_a_face_behind_a_move(self):
        from tools import body224
        hole = dict(kind='hole', name='H')
        self.assertEqual([body224.behind(hole), body224.behind(hole, True)], [hole, dict(hole, either=[{}])])



def aged(raw):
    """(the part with its names of faces made of nothing else in the short rows of parts first written long ago, how many)."""
    from catre.check_document import read_regions
    from tools import graft172, k24, names190, outline182
    from tools.test_early_names import number
    regions = read_regions(raw)
    doc = graft172.Doc(studio._with_words(regions[studio.SPEC].payload, ['BrpLocation', 'CATEarlySpecBrpLocation']))
    word, framed = lambda w: graft172.word_ref(doc.words.index(w)), lambda code, body: b'\x7c'+bytes([code])+struct.pack('<I', len(body)+6)+body
    rows, links = {}, {}
    for s, o in doc.objects.items():
        if o['kind'] != 'ShortBrpLocation':
            continue
        tree = names190.parse(next(f['value'] for f in o['fields'] if f['name'] == '_Label'), doc.serials(doc.links[s]['links']['_SpecList']))
        if tree[0] != 'E' or len(tree) > 3:
            continue
        kind, key = word('BrpLocation')+word('CATEarlySpecBrpLocation'), bytes(ord(c)+0x81 for c in tree[2])
        rows[doc.index[s]] = framed(5, b'\x03'+kind+b'\xea'+struct.pack('<I', s)+b'\x81\x00\x82\x81\x00\x82\xec'+b'\x81'*4+b'\x85'+bytes([0x81+len(key)])+b'\x81'*3+key+b'\x81\x20\xdd\x00\x81\x83\x8b\x86')
        links[doc.index[s]] = framed(9, b'\x10'+number(doc.links[s]['owner'])+b'\x82'+kind+b'\x82'+number(tree[1])+b'\x81\x06')
    return k24.assemble(regions, {studio.SPEC: outline182.rebuild(doc, rows, links)}), len(rows)


class Early(unittest.TestCase):
    """Names of faces in the short rows of old parts, which stopped 29 public designs. The rows are made here from ours."""
    def test_every_reader_takes_them(self):
        from tools import early_names
        top = dict(feature='Pad.1', face='end')
        points = [list(map(float, q)) for q in BLOCK['profile']['points']]
        edge = [dict(feature='Pad.1', face='side', at=points[:2]), top]
        for dress in (dict(kind='fillet', name='F', radius=2, edges=[edge]), dict(kind='fillet', name='F', radius=2, edges=[[top]]), dict(kind='chamfer', name='F', length=3, length2=1, edges=[edge], first=[1]), dict(kind='shell', name='F', inside=2, outside=0, faces=[top])):
            raw = studio.write(plan([BLOCK, dress]))[0]
            old, count = aged(raw)
            self.assertGreater(count, 0)
            self.assertEqual(studio.read(old), studio.read(raw))
            with mock.patch.object(early_names, 'rows', lambda found, data: []):
                self.assertIn('short row', studio.read(old)[1][0])

    def test_a_sketch_on_such_a_face(self):
        raw = studio.write(plan([BLOCK, dict(kind='pad', name='B', plane='XY', on=dict(feature='Pad.1', face='end'), profile=dict(circle=[0, 0, 4]), **{'from': 0, 'to': 5})]))[0]
        old, count = aged(raw)
        self.assertEqual((studio.read(old), count > 0), (studio.read(raw), True))

if __name__ == '__main__':
    unittest.main()
