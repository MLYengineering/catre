"""H-224: features that are read and not written. Rows of parts written here, led to other planes, faces and kinds."""
from math import cos, pi, sin
from pathlib import Path
import unittest
from unittest import mock

from catre import studio
from tools import built226, combine196, forms224, native212, recipes194, sketch197, wire224
from tools.test_native212 import BLOCK, DESIGNS, POCKET, cap, changed, pad, plan, rect, side

HOLE = dict(kind='hole', name='H', x=20, y=5, diameter=4, depth=None)
ROW = dict(kind='rectpattern', name='R', axis='X', sense=1, count=2, step=5)
LEVEL = dict(kind='plane', name='Q', of='XY', offset=14)


def led(raw, name, field, *to, path=(), many=False, **values):
    """The part with one field led to other rows, and numbers changed besides."""
    rows = native212.Rows(raw)
    s = rows.find(name)
    for step in path:
        s = rows.link(s, step)
    at = [q if isinstance(q, int) else native212._plane(rows, q) if q in studio.FRAMES else rows.find(q) for q in to]
    rows.put(s, field, native212.LINK, 0xe4 if many else 0xc4, '', 'link E8' if at else 'empty E9 04', [('to', q) for q in at] if many else ('to', at[0]) if at else None)
    return rows.raw()


class Kinds(unittest.TestCase):
    """A row of another kind in place of one that is written. Its fields are those the recipes of H-194 name."""
    def opened(self, ops):
        raw = studio.write(plan(ops))[0]
        doc = studio._opened(raw)
        doc.places = native212.Places(raw, doc.spec)
        return doc, native212.Rows(raw, doc.spec)

    def as_(self, doc, rows, s, kind, numbers=(), sizes=(), **links):
        """The feature as another kind, in the rows alone."""
        rows.rows[s]['kind'] = kind
        for name, value in dict(numbers).items():
            rows.rows[s]['fields'] = [f for f in rows.rows[s]['fields'] if f['name'] != name]+[dict(name=name, value=value)]
        held = rows.rows[s]['link']['links']
        for name, value in dict(sizes).items():
            q = rows.add('LENGTH', s)
            rows.rows[q]['parameter'] = dict(value=value)
            links[name] = q
        rows.rows[s]['link']['links'] = [l for l in held if l[0] not in links]+[(n, dict(entries=[dict(to=q) for q in t]) if isinstance(t, list) else t) for n, t in links.items()]
        return forms224.read(doc, rows, s, 'N', doc.places)

    def test_split(self):
        doc, rows = self.opened([LEVEL, BLOCK, dict(kind='mirror', name='M', plane='YZ')])
        op, = self.as_(doc, rows, rows.find('M'), 'Split', dict(SplitType=1), SplitPlane=rows.find('Q'))
        self.assertEqual((op['kind'], op['at'], len(op['either'])), ('split', [[0, 0, 14], [0, 0, 1]], 2))
        self.assertEqual(forms224.told([op]), ['N: no record shows to which side. The stored solid decides'])

    def test_thickness_and_draft(self):
        doc, rows = self.opened(DESIGNS['shell'])
        s = rows.find(DESIGNS['shell'][-1]['name'])
        faces = rows.link(s, 'FaceList')
        op, = self.as_(doc, rows, s, 'Thickness', sizes=dict(Thickness=2.5))
        self.assertEqual((op['thickness'], op['faces'][0]['feature']), (2.5, BLOCK['name']))
        op, = self.as_(doc, rows, s, 'Draft', dict(Mode=0), dict(Angle=3.0), SupportToDraft=faces, Neutral=native212._plane(rows, 'XY'))
        self.assertEqual((op['angle'], op['neutral'], len(op['either'])), (3.0, [[0, 0, 0], [0, 0, 1]], 2))
        with self.assertRaisesRegex(native212.Refused, 'more than one angle'):
            self.as_(doc, rows, s, 'Draft', dict(Mode=1))

    def test_a_fillet_between_two_faces(self):
        doc, rows = self.opened(DESIGNS['shell'])
        s = rows.find(DESIGNS['shell'][-1]['name'])
        face = rows.link(s, 'FaceList')[0]
        op, = self.as_(doc, rows, s, 'TritangentFillet', dict(BitangencyType=0), Face1=face, Face2=face, RemoveFace=face)
        self.assertEqual((op['kind'], len(op['faces']), op['faces'][2]['feature']), ('tritangent', 3, BLOCK['name']))
        with self.assertRaisesRegex(native212.Refused, 'another kind'):
            self.as_(doc, rows, s, 'TritangentFillet', dict(BitangencyType=1))
        with self.assertRaisesRegex(native212.Refused, 'no three faces'):
            self.as_(*self.opened(DESIGNS['shell']), s, 'TritangentFillet', dict(BitangencyType=0), Face1=face)

    def test_user_pattern(self):
        doc, rows = self.opened([BLOCK, HOLE, ROW])
        s, hole = rows.find('R'), rows.find('H')
        home = rows.link(hole, 'Sketch')
        op, = self.as_(doc, rows, s, 'UserPattern', sizes=dict(NbCopy=2), Item=hole, ListSpec=[home])
        self.assertEqual((op['points'], op['items'], op['plane']), ([[20, 5]], [hole], 'XY'))
        with self.assertRaisesRegex(native212.Refused, 'not those of the sketch'):
            self.as_(doc, rows, s, 'UserPattern', sizes=dict(NbCopy=5), Item=hole, ListSpec=[home])
        # Where the pattern names its points, their number says nothing (H-194). names190.Part.places has the rows.
        point = next(q for q in doc.curves.owned[home] if doc.curves.shape(q) == 'point')
        part = doc.places().part
        with mock.patch.object(part, 'places', return_value=[point]):
            op, = self.as_(doc, rows, s, 'UserPattern', sizes=dict(NbCopy=5), Item=hole, ListSpec=[home])
        self.assertEqual((op['points'], 'either' in op), ([[20, 5]], False))

    def test_rib(self):
        doc, rows = self.opened([BLOCK, POCKET])
        s, one, two = rows.find('Pocket.1'), *(rows.link(rows.link(rows.find(n), 'Profile'), 'ProfileList') for n in ('Pad.1', 'Pocket.1'))
        doc.links[900], doc.links[901] = (dict(owner=s, links=dict([(k, v)])) for k, v in (('ProfileList', doc.links[doc.links[s]['links']['Profile']]['links']['ProfileList']), ('Item', doc.links[doc.links[rows.find('Pad.1')]['links']['Profile']]['links']['ProfileList'])))
        rows.rows[rows.link(s, 'Direction')]['link']['links'] = []
        profile, path, end = rows.add('Profile', s), rows.add('CenterCurve', s), rows.add('SimpleLimit', s)
        doc.links[profile], doc.links[path] = doc.links.pop(900), doc.links.pop(901)
        rows.rows[end]['link']['links'] = [('Type', rows.add('SweepLimitType', end))]
        op, = self.as_(doc, rows, s, 'Rib', ExtendedProfile=profile, ExtendedCenterCurve=path, EndLimit=end, StartLimit=end)
        self.assertEqual((op['kind'], len(op['profile']['points']), len(op['path']['points']), op['path']['plane']), ('rib', 4, 4, 'XY'))
        self.assertTrue(one and two)
        row = doc.objects[s]
        row['fields'] = [f for f in row['fields'] if f['name'] != 'Thin']+[dict(name='Thin', value=1)]
        thin, = self.as_(doc, rows, s, 'Rib')
        self.assertEqual((thin['thin'], thin['either'], thin['profile']), ([1, 0], [dict(thin=[1, 0]), dict(thin=[0, 1])], op['profile']))
        # Along a curve that is no sketch every reading waits for the stored solid.
        row['fields'][-1]['value'] = 0
        doc.objects[9000], doc.links[path] = dict(kind='GSMHelix'), dict(owner=s, links=dict(Item=9000))
        ways = [dict(space=[['helix']]), dict(space=[['helix']], twist=True)]
        with mock.patch.object(wire224, 'path', lambda d, q: ways):
            op, = self.as_(doc, rows, s, 'Rib')
        self.assertEqual((op['path'], op['either'], forms224.told([op])), (ways[0], [dict(path=w) for w in ways], [f'N: {forms224.DECIDES}']))


class Domains(unittest.TestCase):
    def test_a_domain_is_an_outline_less_those_next_inside(self):
        raw = studio.write(plan([BLOCK, POCKET]))[0]
        doc = studio._opened(raw)
        doc.places = native212.Places(raw, doc.spec)
        s = doc.find('Pad.1')
        home = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links']['ProfileList'])
        loops = [(rect(0, 0, 40, 40), [1]), (dict(circle=[20, 20, 9]), [2]), (dict(circle=[20, 20, 3]), [3]), (dict(circle=[60, 10, 3]), [4])]
        real, curves, taken = studio._loops, studio._curves, sketch197.taken
        doc.taken = lambda *a: dict(unread=[], open=[], branch=[], loops=loops)
        doc.links[s]['links'].update(Profile=home[0], DomainList=[s, s, s])
        doc.links[doc.links[s]['links']['Direction']]['links']['Direction'] = home[0]
        doc.serials = lambda x: x if isinstance(x, list) else [x]
        doc.curves = type('C', (), dict(report=staticmethod(lambda e: e)))
        picks = iter([[(home[0], '1')], [(home[0], '3')], [(home[0], '4')]])
        try:
            studio._loops, studio._curves, sketch197.taken = lambda *a: loops, doc.taken, lambda part, d: next(picks)
            ops = forms224.domains(doc, s, 'pad', 'N')
            self.assertEqual([(o['name'], len(o.get('inner', []))) for o in ops], [('N', 1), ('N_2', 0), ('N_3', 0)])
            self.assertEqual(ops[0]['inner'], [dict(circle=[20, 20, 9])])
            self.assertEqual((ops[1]['from'], ops[1]['to']), (0, 20))
            # A domain of no length adds nothing, and its outline is an opening all the same.
            real_length, studio._length = studio._length, lambda doc, q: 0
            try:
                picks = iter([[(home[0], '1')], [(home[0], '3')], [(home[0], '4')]])
                with self.assertRaisesRegex(native212.Refused, 'it has no domain'):
                    forms224.domains(doc, s, 'pad', 'N')
            finally:
                studio._length = real_length
        finally:
            studio._loops, studio._curves, sketch197.taken = real, curves, taken

    def test_an_island_in_an_opening_is_said(self):
        big, hole, island = rect(0, 0, 40, 40), dict(circle=[20, 20, 9]), dict(circle=[20, 20, 3])
        for rings, notes in (([big, hole], []), ([big, hole, island], [f'N: {forms224.DOUBTED}', f'N_2: {forms224.DOUBTED}'])):
            self.assertEqual(forms224.told(forms224.prisms('pad', 'N', dict(plane='XY'), forms224.regions(rings), {'from': 0, 'to': 5})), notes)

    def test_what_outlines_fill_together(self):
        big, hole, island, other = rect(0, 0, 40, 40), dict(circle=[20, 20, 9]), dict(circle=[20, 20, 3]), dict(circle=[60, 10, 3])
        self.assertEqual(forms224.regions([island, other, hole, big]), [(big, [hole]), (island, []), (other, [])])


CURVES = dict(line='2DLine', circle='2DCircle', ellipse='2DEllipse')


def curve(s, kind, *numbers, flags=None):
    """One element of a sketch by its numbers, as the rows of H-197 hold them."""
    fields = dict(DataBloc=[float(x) for x in numbers], **({'MngFlgs': bytes([flags])} if flags else {}))
    return lambda home: sketch197.Row(s, CURVES[kind], home, 0, None, None, fields, {}, {}, None)


def line(s, a, b, **more):
    return curve(s, 'line', *a, *((q-p)/20 for p, q in zip(a, b)), 0, 20, 1, **more)


def chain(*points, first=10, **more):
    return [line(first+i, a, b, **more) for i, (a, b) in enumerate(zip(points, points[1:]))]


class Drawn(unittest.TestCase):
    """Whole parts whose one feature gets another sketch, element by element."""
    SHAFT = dict(kind='shaft', name='N', plane='YZ', profile=rect(5, 0, 20, 40), axis='V', angles=[360, 0])

    def opened(self, op, *elements, before=(), change=None):
        raw = studio.write(plan([*before, op]))[0]
        raw = change(raw) if change else raw
        real = studio._opened

        def opened(given):
            doc = real(given)
            s = doc.find('N')
            home, = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links']['ProfileList'])
            made, old = sketch197.Part.made([e(home) for e in elements]), sketch197.Part(doc.spec)
            made.rows = {**{k: v for k, v in old.rows.items() if k not in old.owned.get(home, ())}, **made.rows}
            made.owned = {**old.owned, **made.owned}
            doc.curves = made
            return doc
        studio._opened = opened
        try:
            back, notes = studio.read(raw)
        finally:
            studio._opened = real
        return [o for o in back['operations'] if o['name'].startswith('N')], notes

    def area(self, outline):
        ring = studio.traced(outline, 200)
        return abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(ring, ring[1:]+ring[:1])))/2

    def test_an_outline_that_ends_on_its_axis(self):
        """80 of 85 open outlines of public Shafts and Grooves end on their centre line (H-197)."""
        side = [(0, 0), (20, 0), (12, 30), (0, 30)]
        for order in (side, side[::-1]):
            (op,), notes = self.opened(self.SHAFT, *chain(*order))
            self.assertEqual((notes, 'either' in op, len(op['profile']['points']), self.area(op['profile'])), ([], False, 4, 480))
            studio.write(plan([op]))
        # The axis drawn as a side and marked as the centre line, and as an ordinary line that runs further than the outline.
        for extra in ([line(30, (0, 30), (0, 0), flags=1)], [line(30, (0, 50), (0, -9))], [line(30, (0, 30), (0, 12)), line(31, (0, 12), (0, 0))], [line(30, (0, 30), (0, 40)), line(31, (0, 40), (0, -5))]):
            (op,), notes = self.opened(self.SHAFT, *chain(*side), *extra)
            self.assertEqual((notes, self.area(op['profile'])), ([], 480))
        # Within the tolerance of CATIA the ends count as on the axis, and are put there.
        (op,), notes = self.opened(self.SHAFT, *chain((4e-4, 0), *side[1:3], (-3e-4, 30)))
        self.assertEqual((notes, [q[0] for q in op['profile']['points']]), ([], [0, 20, 12, 0]))
        # Two outlines on one axis, and about H instead of V.
        ops, notes = self.opened(self.SHAFT, *chain(*side), *chain((0, 50), (9, 50), (9, 60), (0, 60), first=20))
        self.assertEqual((notes, [round(self.area(o['profile'])) for o in ops]), ([], [480, 90]))
        (op,), notes = self.opened(dict(self.SHAFT, axis='H', profile=rect(0, 5, 40, 20)), *chain(*((y, x) for x, y in side)))
        self.assertEqual((notes, self.area(op['profile'])), ([], 480))

    def test_an_arc_that_ends_on_its_axis(self):
        (op,), notes = self.opened(self.SHAFT, curve(10, 'circle', 0, 9, 0, 6, -pi/2, pi/2, 1))
        self.assertEqual((notes, [e[0] for e in op['profile']['edges']]), ([], ['arc', 'line']))
        self.assertAlmostEqual(self.area(op['profile']), 18*pi, 2)
        (op,), notes = self.opened(self.SHAFT, curve(10, 'ellipse', 0, 9, pi/2, 8, 3, 0, pi, -1))
        self.assertEqual((notes, [e[0] for e in op['profile']['edges']]), ([], ['ellipse', 'line']))
        self.assertAlmostEqual(self.area(op['profile']), 12*pi, 2)
        self.assertGreater(op['profile']['edges'][0][1][0], 2.9)         # with the clock from the lower end: on the other side it would be below zero

    def test_an_outline_that_ends_beside_its_axis(self):
        """No record shows how it is closed, so each way is a reading and a note stays."""
        (op,), notes = self.opened(self.SHAFT, *chain((5, 0), (20, 0), (20, 30), (5, 40)))
        self.assertEqual(notes, [f'N: {forms224.ENDS}'])
        self.assertEqual([round(self.area(w['profile'])) for w in op['either']], [725, 733])
        groove = dict(self.SHAFT, kind='groove', profile=rect(12, 10, 20, 5))
        (op,), notes = self.opened(groove, *chain((20, 10), (15, 10), (15, 16), (20, 16)), before=[dict(self.SHAFT, name='B', profile=rect(0, 0, 18, 40))])
        self.assertEqual((len(notes), [round(self.area(w['profile'])) for w in op['either']]), (1, [6*1005, 90]))
        for wrong, why in ((chain((0, 0), (20, 0), (-9, 20), (0, 30)), 'crosses its axis'), (chain((5, 0), (-20, 0), (-20, 30), (5, 30)), 'does not end on its axis')):
            self.assertRegex(self.opened(self.SHAFT, *wrong)[1][0], why)
        two = chain((5, 0), (20, 0), (20, 30), (5, 30))+chain((0, 50), (9, 50), (9, 60), (0, 60), first=20)
        self.assertRegex(self.opened(self.SHAFT, *two)[1][0], 'one of its outlines is open')

    def test_both_kinds_of_reading_go_together(self):
        (op,), notes = self.opened(dict(self.SHAFT, angles=[90, 30]), *chain((5, 0), (20, 0), (20, 30), (5, 40)))
        self.assertEqual((op['angles'], len(op['either'])), ([90, 30], 4))
        self.assertEqual(forms224.either(dict(either=[{}, dict(angles=[30, 90])]), [dict(profile=1), dict(profile=2)])['either'],
                         [dict(profile=1), dict(profile=2), dict(angles=[30, 90], profile=1), dict(angles=[30, 90], profile=2)])

    def test_ellipses(self):
        block = pad('N', rect(0, 0, 9, 9), 10)
        (op,), notes = self.opened(block, curve(10, 'ellipse', 4, -3, .5, 9, 5, 0, 2*pi, 1))
        self.assertEqual((notes, list(op['profile'])), ([], ['ellipse']))
        self.assertAlmostEqual(self.area(op['profile']), 45*pi, 1)
        w, h = (sum(x*x for x in v)**.5 for v in ((9*cos(.5), 5*sin(.5)), (9*sin(.5), 5*cos(.5))))
        for a, b in zip(studio.bounds(op['profile']), (4-w, -3-h, 4+w, -3+h)):
            self.assertAlmostEqual(a, b, 9)
        # A hole in it, and one around it.
        (op,), _ = self.opened(block, curve(10, 'ellipse', 0, 0, 0, 9, 5, 0, 2*pi, 1), curve(11, 'circle', 0, 0, 0, 3, 0, 2*pi, 1))
        self.assertEqual((list(op['profile']), op['inner']), (['ellipse'], [dict(circle=[0, 0, 3])]))
        (op,), _ = self.opened(block, curve(10, 'ellipse', 0, 0, 0, 9, 5, 0, 2*pi, 1), curve(11, 'circle', 0, 0, 0, 12, 0, 2*pi, 1))
        self.assertEqual((list(op['profile']), list(op['inner'][0])), (['circle'], ['ellipse']))
        # An arc of one with a chord, run through either way.
        at = lambda t: (9*cos(t), 5*sin(t))
        for a, b, s in ((.3, 2.3, 1), (.3, 2.3, -1), (2.3, .3, 1), (2.3, .3, -1)):
            (op,), notes = self.opened(block, curve(10, 'ellipse', 0, 0, 0, 9, 5, a, b, s), line(11, at(a), at(b)))
            sweep = (b-a)*s % (2*pi)
            self.assertEqual(notes, [])
            self.assertAlmostEqual(self.area(op['profile']), 22.5*(sweep-sin(sweep)), 1)
            self.assertEqual(studio.agrees(studio.checked(plan([op])), studio.read(studio.write(plan([op]))[0])[0]), [])
        self.assertRegex(self.opened(block, curve(10, 'ellipse', 4, -3, .5, 9, 0, 0, 2*pi, 1))[1][0], 'without width')

    def test_led_keeps_an_ellipse(self):
        """Turned over and moved, an outline covers as much, and its points lie where they were led."""
        turn = lambda q: [7-.6*q[0]+.8*q[1], 2+.8*q[0]+.6*q[1]]          # a mirror
        part = dict(points=[[9*cos(.3), 5*sin(.3)], [9*cos(2.3), 5*sin(2.3)]], edges=[['ellipse', [9*cos(1.3), 5*sin(1.3)], [0, 0], [9, 0], [0, 5]], ['line']])
        for p, q in zip(studio.traced(part, 9), studio.traced(studio.led(part, turn), 9)):
            for a, b in zip(turn(p), q):
                self.assertAlmostEqual(a, b, 9)

    def test_curves_on_top_of_each_other_count_once(self):
        block, box = pad('N', rect(0, 0, 9, 9), 10), [(0, 0), (30, 0), (30, 20), (0, 20), (0, 0)]
        for extra in (line(20, (30, 0), (0, 0)), line(20, (30, 4e-4), (30, 20))):
            (op,), notes = self.opened(block, *chain(*box), extra)
            self.assertEqual((notes, round(self.area(op['profile']), 3)), ([], 600))
        ring = curve(20, 'circle', 9, 9, 0, 3, 0, 2*pi, 1)
        (op,), notes = self.opened(block, *chain(*box), ring, curve(21, 'circle', 9, 9, .7, 3, 1, 1+2*pi, -1))
        self.assertEqual((notes, op['inner']), ([], [dict(circle=[9, 9, 3])]))
        # Counterexamples: a part of a side drawn again, a side across, an arc over a side.
        for extra in (line(20, (30, 0), (10, 0)), line(20, (0, 0), (30, 20)), curve(20, 'circle', 15, 0, 0, 15, pi, 2*pi, 1)):
            self.assertEqual(self.opened(block, *chain(*box), extra)[1], ['N: N: the profile is open or branches'])

    def test_outlines_that_touch_in_one_point(self):
        block = pad('N', rect(0, 0, 9, 9), 10)
        ops, notes = self.opened(block, *chain((0, 0), (10, 0), (10, 10), (0, 0)), *chain((0, 0), (-9, 0), (-9, -10), (0, 0), first=20))
        self.assertEqual((notes, sorted(round(self.area(o['profile'])) for o in ops)), ([], [45, 50]))
        (op,), notes = self.opened(block, *chain((0, 0), (20, 0), (20, 20), (0, 20), (0, 0)), *chain((0, 0), (10, 4), (4, 10), (0, 0), first=20))
        self.assertEqual((notes, self.area(op['profile']), [self.area(p) for p in op['inner']]), ([], 400, [42]))
        # Counterexamples: two that meet twice, and a pair that touches and cuts.
        for other in (chain((0, 0), (20, 20), (9, 30), (0, 0), first=20), chain((0, 0), (30, 8), (4, 30), (0, 0), first=20)):
            self.assertEqual(len(self.opened(block, *chain((0, 0), (20, 0), (20, 20), (0, 20), (0, 0)), *other)[1]), 1)

    def test_a_thin_wall_is_written(self):
        outline, foot = rect(-20, -15, 40, 30), pad('P', rect(-40, -40, 80, 80), 5)
        for kind, sizes, span in (('pad', [2, 0], (5, 30)), ('pad', [2, 1.5], (0, 30)), ('pocket', [3, 0], (1, 5)), ('pad', [1.5, 1.5], (5, 20))):
            with self.subTest(kind=kind, sizes=sizes):
                op = dict(kind=kind, name='W', plane='XY', profile=outline, thin=sizes, **{'from': span[0], 'to': span[1]})
                raw, report = studio.write(plan([foot, op]))
                self.assertEqual(report['route'], 'specification')
                rows = native212.Rows(raw)
                s = rows.find('W')
                driven = [rows.link(q, 'MAvalue') for q in rows.link(s, '_FtrList') if rows.kind(q) == 'MFparameter']
                self.assertEqual([rows.rows[rows.link(s, k)]['parameter']['value'] for k in ('ThickThin1', 'ThickThin2')], sizes)
                self.assertTrue({rows.link(s, 'ThickThin1'), rows.link(s, 'ThickThin2')} <= set(driven))
                # A Pad is in every row what public Pads are. Of a thin Pocket R21 has two designs, too few for the recipe.
                self.assertEqual(sorted((f[0], f[1], f[2]) for _, _, found in recipes194.check(raw) for f in found), [('new', 'drives .ThickThin1', ''), ('new', 'drives .ThickThin2', ''), ('new', 'the feature', 'Thin')]*(kind == 'pocket'))
                self.assertEqual((combine196.check(combine196.Tree.read(raw)), built226.check(raw)['between_the_streams']), ([], {}))
                back, notes = studio.read(raw)
                self.assertEqual((back['operations'][1]['thin'], [n for n in notes if kind == 'pad']), (sizes, []))
        wall = dict(pad('W', outline, 9), thin=[2, 0])
        for more, why in ((dict(thin=[0, 0]), 'without thickness'), (dict(thin=[2]), 'inside and one outside'), (dict(inner=[dict(circle=[0, 0, 3])]), 'along one outline')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([foot, dict(wall, **more)]))
        self.assertEqual(studio.agrees(studio.checked(plan([foot, wall])), studio.checked(plan([foot, dict(wall, thin=[2, 1])]))), ['W: its thin wall'])

    def test_thin_walls(self):
        block, thin = pad('N', rect(0, 0, 9, 9), 10), lambda **more: lambda raw: changed(changed(raw, 'N', Thin=1, **more), 'N', 'ThickThin2', value=2.5)
        (op,), notes = self.opened(block, *chain((0, 0), (30, 0), (30, 20)), change=thin())
        self.assertEqual((notes, op['thin'], op['profile']['open'], len(op['profile']['points'])), ([f'N: {forms224.SIDES}'], [1, 2.5], True, 3))
        self.assertEqual(op['either'], [dict(thin=[1, 2.5]), dict(thin=[2.5, 1])])
        ops, notes = self.opened(block, *chain((0, 0), (30, 0), (30, 20), (0, 0)), curve(20, 'circle', 20, 6, 0, 2, 0, 2*pi, 1), change=thin())
        self.assertEqual((len(notes), ['inner' in o for o in ops], [o['name'] for o in ops], ops[0]['check']), (0, [False, False], ['N', 'N_2'], [{}, dict(thin=[2.5, 1])]))      # inside first, in 7 public designs
        with self.assertRaisesRegex(studio.Refused, "'either' is read|'thin' is read"):
            studio.write(plan([op]))
        for outline in (op['profile'], dict(points=[[0, 0], [30, 0], [30, 20]], open=True)):         # without edges it would be closed by a line
            with self.assertRaisesRegex(studio.Refused, 'an open outline is read, not written'):
                studio.write(plan([pad('N', outline, 10)]))
        for field, why in (('MergeThin', 'run on into'), ('NeutralFiber', 'lies evenly')):
            self.assertRegex(self.opened(block, *chain((0, 0), (30, 0)), change=thin(**{field: 1}))[1][0], why)
        (op,), notes = self.opened(self.SHAFT, *chain((5, 0), (5, 30)), change=thin())
        self.assertEqual((op['thin'], op['profile']['open'], len(op['either'])), ([1, 2.5], True, 2))
        # Without the mark the two sizes mean nothing (H-194).
        self.assertEqual(self.opened(block, *chain((0, 0), (30, 0), (30, 20), (0, 0)))[1], [])

    def test_a_pocket_with_an_open_outline_takes_one_side(self):
        cut = dict(POCKET, name='N')
        (op,), notes = self.opened(cut, *chain((0, 0), (10, 0), (10, 9)), before=[BLOCK])
        self.assertEqual(notes, [f'N: {forms224.ENDS}'])
        one, two = (self.area(w['profile']) for w in op['either'])
        far = ((10**2+9**2)**.5+1000)**2*pi
        self.assertAlmostEqual((one+two)/far, 1, 3)
        self.assertLess(min(one, two)/far, .26)
        within = [studio._inside(dict(circle=[*q, .01]), w['profile']) for w in op['either'] for q in ((5, 5), (15, -5))]
        self.assertEqual(sorted((within[:2], within[2:])), [[False, True], [True, False]])
        # Ends that would run into each other, and a Pad, which has nothing to cut.
        self.assertRegex(self.opened(cut, *chain((0, 0), (10, 9), (-10, 9), (-1, 0)), before=[BLOCK])[1][0], 'run into each other')
        self.assertEqual(self.opened(pad('N', rect(0, 0, 9, 9), 10), *chain((0, 0), (10, 0), (10, 9)))[1], ['N: N: the profile is open or branches'])

    def test_sides_of_a_shaft_about_a_line(self):
        """The sketch of such a shaft is moved onto its axis, and so are the names of its sides."""
        op = dict(kind='shaft', name='S', profile=rect(1, 2, 5, 6))
        ref = dict(feature='S', face='side', at=[[11, 2], [16, 2]])
        fillet = dict(kind='fillet', name='F', radius=1, edges=[[ref]])
        owner, move = {id(op): 'S', id(fillet): 'F'}, lambda q: [q[0]-10, q[1]]
        out, lost = studio._related([op, fillet], owner, {id(op): move})
        self.assertEqual((out[1]['edges'][0][0]['at'], lost), ([[1, 2], [6, 2]], []))
        self.assertEqual(len(studio._related([op, fillet], owner, {})[1]), 1)
        self.assertIsNone(studio._side(dict(ref, at=[[1, 2], [6, 2]]), dict(op, thin=[1, 0])))


class Spots(unittest.TestCase):
    def test_which_points_a_user_pattern_means(self):
        dot = lambda s, x, y, **more: lambda home: sketch197.Row(s, '2DPoint', home, 0, None, None, dict(DataBloc=[float(x), float(y)], **({'MngFlgs': bytes([more['flags']])} if more else {})), {}, {}, None)
        free, help, ends, middle = [dot(10, 0, 0), dot(11, 5, 0)], [dot(12, 9, 9, flags=2)], [line(20, (30, 0), (40, 0)), dot(21, 30, 0), dot(22, 40, 0)], [curve(30, 'circle', 7, 7, 0, 2, 0, 2*pi, 1), dot(31, 7, 7)]
        sketch = lambda *e: sketch197.Part.made([q(1) for q in e])
        found = lambda count, *e: forms224.spots(sketch(*e), 1, count)
        self.assertEqual(found(2, *free, *help, *ends), ([[0, 0], [5, 0]], True))
        self.assertEqual(found(3, *free, *middle), ([[0, 0], [5, 0], [7, 7]], True))
        self.assertEqual(found(2, *free, *middle), ([[0, 0], [5, 0]], False))
        self.assertEqual(found(1, *help), ([[9, 9]], False))
        self.assertEqual(found(4, *free, *ends), ([[0, 0], [5, 0], [30, 0], [40, 0]], False))
        self.assertEqual(found(2, *free, dot(13, 5, 0)), ([[0, 0], [5, 0]], False))
        # A point at the end of an edge that was taken from the solid is one of its own all the same.
        edge = [lambda home: sketch197.Row(40, 'R7ProjectedGeometrySet', home, 0, None, None, {}, {}, dict(_FtrList=[41]), None),
                lambda home: sketch197.Row(41, 'Imported3DGeometry', 40, 0, None, None, dict(DataType=2, DataBloc=[5.0, 0.0, 1.0, 0.0, 0.0, 9.0, 1]), {}, {}, None)]
        self.assertEqual(found(2, *free, *edge), ([[0, 0], [5, 0]], True))
        with self.assertRaisesRegex(native212.Refused, 'not those of the sketch'):
            found(7, *free, *ends, *middle)


class Limits(unittest.TestCase):
    def test_up_to_a_plane(self):
        raw = studio.write(plan([LEVEL, BLOCK, {**POCKET, 'from': 3}, dict(HOLE, depth=8)]), 'specification')[0]
        for name, limit, key, other in (('Pad.1', 'EndLimit', 'to', 0), ('Pocket.1', 'EndLimit', 'to', 3)):
            there = led(changed(raw, name, limit, 'Type', value=4), name, 'Init', 'Q', path=(limit,))
            back, notes = studio.read(there)
            op = next(o for o in back['operations'] if o['name'] == name)
            self.assertEqual((op[key], op['from'], op['upto'][key]['at'], notes), (14, other, [[0, 0, 14], [0, 0, 1]], []))
            with self.assertRaisesRegex(studio.Refused, 'a plane or a flat face with a name'):       # read by its place alone
                studio.write(back)
        # The hole goes up from xy here, and down from the top in the second part.
        for hole, depth in ((dict(HOLE, depth=8), 14), (dict(HOLE, depth=8, plane='frame', frame=[[0, 0, 20], [1, 0, 0], [0, -1, 0]]), 6)):
            raw = studio.write(plan([LEVEL, BLOCK, hole]), 'specification')[0]
            back, notes = studio.read(led(changed(raw, 'H', 'StartLimit', 'Type', value=4), 'H', 'Init', 'Q', path=('StartLimit',)))
            self.assertEqual((next(o['depth'] for o in back['operations'] if o['name'] == 'H'), notes), (depth, []))
        raw = studio.write(plan([dict(LEVEL, offset=-5), BLOCK, dict(HOLE, depth=8)]), 'specification')[0]
        back, notes = studio.read(led(changed(raw, 'H', 'StartLimit', 'Type', value=4), 'H', 'Init', 'Q', path=('StartLimit',)))
        self.assertEqual(notes, ['H: it ends at a face behind its start'])

    def test_sides_of_a_limit(self):
        # z of the plane, length of the other limit, Rev: from, to, and whether another reading stays.
        # A plane behind the sketch turns the whole feature, its second length too (H-199). What names call the end stays at the plane.
        for z, other, rev, want in ((30, 5, 0, (-5, 30, False)), (30, 0, 1, (0, 30, False)), (-30, 5, 0, (-30, 5, True)), (-30, 0, 0, (-30, 0, False)), (-30, 5, 1, (-30, 5, False)), (30, 5, 1, (-5, 30, True))):
            with self.subTest(z=z, other=other, rev=rev):
                edge = dict(kind='fillet', name='F', radius=1, edges=[[cap('B'), side('B', [0, 0], [9, 0])]])
                raw = studio.write(plan([dict(LEVEL, offset=z), BLOCK, pad('B', rect(0, 0, 9, 9), 7, **{'from': -other}), edge]), 'specification')[0]
                raw = led(changed(raw, 'B', 'EndLimit', 'Type', value=4), 'B', 'Init', 'Q', path=('EndLimit',))
                rows = native212.Rows(raw)
                rows.field(rows.link(rows.find('B'), 'Direction'), 'Rev')['value'] = rev
                back, notes = studio.read(rows.raw())
                op = next(o for o in back['operations'] if o['name'] == 'B')
                self.assertEqual((op['from'], op['to'], bool(notes)), want)
                self.assertEqual(next(o for o in back['operations'] if o['name'] == 'F')['edges'][0][0]['face'], 'end' if z > 0 else 'start')
                if want[2]:                                  # what lies between the two ends alone
                    self.assertEqual(op['either'][1], {'from': -30, 'to': -5} if z < 0 else {'from': 5, 'to': 30})

    def test_a_distance_from_a_plane(self):
        # Two lengths of public parts. It counts on past the plane, away from the sketch, and turns with the feature.
        raw = studio.write(plan([dict(LEVEL, offset=30), BLOCK, pad('B', rect(0, 0, 9, 9), 30, **{'from': -5}, upto=dict(to=dict(plane='Q')))]), 'specification')[0]
        for past, rev, want in ((2, 0, (-5, 32)), (-3, 0, (-5, 27)), (2, 1, (-5, 32))):
            with self.subTest(past=past, rev=rev):
                rows = native212.Rows(raw)
                limit = rows.link(rows.link(rows.find('B'), 'EndLimit'), 'OffsetFromSurface')
                rows.rows[limit]['parameter']['value'] = float(past)
                rows.field(rows.link(rows.find('B'), 'Direction'), 'Rev')['value'] = rev
                back, notes = studio.read(rows.raw())
                op = next(o for o in back['operations'] if o['name'] == 'B')
                self.assertEqual((op['from'], op['to'], bool(notes)), (*want, rev == 1))
                self.assertEqual(op['upto'], {'to': {'at': [[0, 0, want[1]], [0, 0, 1]]}})       # a place. No face has that name
        level = dict(plane='XY')
        ends, _ = forms224._reached({'to': 4.0}, {'from': ([-30.0], dict(at=[[0, 0, -30], [0, 0, 1]], past=2.0))}, level)
        self.assertEqual(ends, {'to': 4.0, 'from': -32.0})

    def test_lengths_below_zero(self):
        # first length, second length, Rev: from, to, whether the end lies at `from`. A note stays where the order is turned.
        for one, two, rev, want in ((-27, 0, 0, (-27, 0, 'start', 1)), (-27, 0, 1, (0, 27, 'end', 1)), (30, -10, 0, (10, 30, 'end', 0)), (10, -30, 0, (10, 30, 'start', 1)),
                                    (-10, 30, 0, (-30, -10, 'end', 0)), (30, -10, 1, (-30, -10, 'start', 0)), (20, 0, 1, (-20, 0, 'start', 0))):
            with self.subTest(one=one, two=two, rev=rev):
                edge = dict(kind='fillet', name='F', radius=1, edges=[[cap('B'), side('B', [0, 0], [9, 0])]])
                raw = studio.write(plan([pad('B', rect(0, 0, 9, 9), 7, **{'from': -5}), edge]), 'specification')[0]
                rows = native212.Rows(raw)
                for limit, value in (('EndLimit', one), ('StartLimit', two)):
                    rows.rows[rows.link(rows.link(rows.find('B'), limit), 'Length')]['parameter']['value'] = float(value)
                rows.field(rows.link(rows.find('B'), 'Direction'), 'Rev')['value'] = rev
                back, notes = studio.read(rows.raw())
                op, fillet = back['operations']
                self.assertEqual((op['from'], op['to'], fillet['edges'][0][0]['face'], len(notes)), want)
                self.assertNotIn('turned', op)
        raw = changed(studio.write(plan([pad('B', rect(0, 0, 9, 9), 7), BLOCK]), 'specification')[0], 'B', 'EndLimit', 'Length', value=0.0)
        self.assertEqual(studio.read(raw)[1], ['B: its limits leave nothing between them'])

    def test_a_direction_of_its_own(self):
        raw = studio.write(plan([LEVEL, BLOCK, POCKET]), 'specification')[0]
        sketch = native212.Rows(raw).uses(native212.Rows(raw).find('Pad.1'))[0]
        self.assertEqual(studio.read(led(raw, 'Pad.1', 'Direction', sketch, path=('Direction',)))[1], [])
        self.assertEqual(studio.read(led(raw, 'Pad.1', 'Direction', 'Q', path=('Direction',)))[1], ['Pad.1: it does not go along the normal of its sketch'])

    def test_what_two_limits_cannot_say_together(self):
        leaning = dict(kind='plane', name='Q', of='XY', axis='Y', angle=10)
        raw = studio.write(plan([leaning, BLOCK, {**POCKET, 'from': -3}]), 'specification')[0]
        raw = changed(changed(raw, 'Pocket.1', 'EndLimit', 'Type', value=6), 'Pocket.1', 'StartLimit', 'Type', value=4)
        self.assertEqual(studio.read(led(raw, 'Pocket.1', 'Init', 'Q', path=('StartLimit',)))[1], ['Pocket.1: a leaning limit beside one at the next face'])
        raw = studio.write(plan([LEVEL, BLOCK, {**POCKET, 'from': -3, 'to': 3, 'mirrored': True}]), 'specification')[0]
        raw = led(changed(raw, 'Pocket.1', 'EndLimit', 'Type', value=4), 'Pocket.1', 'Init', 'Q', path=('EndLimit',))
        self.assertEqual(studio.read(raw)[1], ['Pocket.1: it mirrors a limit that is no length'])

    def test_the_face_of_a_limit_lies_where_the_limit_is(self):
        # A MultiPad with two domains has two ends, and its name alone does not say which.
        low, high = pad('P', rect(0, 0, 9, 9), 10), pad('P_2', rect(20, 0, 9, 9), 25)
        for z, want in ((25, 'P_2'), (10, 'P'), (12, None)):
            on = dict(pad('B', rect(0, 20, 9, 9), z), upto=dict(to=dict(at=[[0, 0, z], [0, 0, 1]], face=cap('P'))))
            out, lost = studio._related([low, high, on], {id(low): 'P', id(high): 'P', id(on): 'B'})
            self.assertEqual((out[-1]['upto']['to'].get('face', {}).get('feature'), lost), (want, []))
        edge = dict(kind='fillet', name='F', radius=1, edges=[[cap('P'), side('P', [20, 0], [29, 0])]])
        out, lost = studio._related([low, high, edge], {id(low): 'P', id(high): 'P', id(edge): 'F'})
        first, second = out[-1]['edges'][0]
        self.assertEqual(([first['feature'], first['also'][0]['feature'], second['feature']], lost), (['P', 'P_2', 'P_2'], []))
        # Beside no side all of them are meant, each as a face of its own.
        out, lost = studio._related([low, high, dict(edge, edges=[[cap('P')]])], {id(low): 'P', id(high): 'P'})
        self.assertEqual((out[2]['edges'], lost), ([[cap('P')], [cap('P_2')]], []))

    def test_a_limit_that_leans(self):
        raw = studio.write(plan([dict(kind='plane', name='Q', of='XY', axis='Y', angle=10), BLOCK, POCKET]), 'specification')[0]
        back, notes = studio.read(led(changed(raw, 'Pocket.1', 'EndLimit', 'Type', value=5), 'Pocket.1', 'Init', 'Q', path=('EndLimit',)))
        self.assertEqual(len(back['operations'])+len(notes), 3)

    def test_what_names_nothing_is_refused(self):
        raw = studio.write(plan([BLOCK, POCKET]), 'specification')[0]
        self.assertEqual(studio.read(changed(raw, 'Pocket.1', 'EndLimit', 'Type', value=4))[1], ['Pocket.1: a limit that names no plane and no face'])


class Repeats(unittest.TestCase):
    def setUp(self):
        self.raw = studio.write(plan([LEVEL, BLOCK, POCKET, HOLE, ROW]))[0]

    def last(self, raw):
        back, notes = studio.read(raw)
        return next(o for o in back['operations'] if o['name'] == 'R'), notes

    def test_lists_and_the_whole_solid(self):
        self.assertEqual(self.last(led(self.raw, 'R', 'ListSpec', 'Pocket.1', 'H', many=True))[0]['features'], ['Pocket.1', 'H'])
        self.assertEqual(self.last(led(self.raw, 'R', 'Item', 'Pocket.1'))[0]['features'], ['Pocket.1'])
        self.assertEqual(self.last(led(self.raw, 'R', 'Item'))[0]['features'], [])
        self.assertNotIn('features', self.last(self.raw)[0])
        mirror = studio.write(plan([BLOCK, POCKET, HOLE, dict(kind='mirror', name='R', plane='YZ')]))[0]
        self.assertNotIn('features', self.last(mirror)[0])
        op, notes = self.last(led(mirror, 'R', 'ListSpec', 'H', many=True))
        self.assertEqual((op['features'], notes), (['H'], []))
        with self.assertRaisesRegex(studio.Refused, 'read, not written'):
            studio.write(studio.read(led(mirror, 'R', 'ListSpec', 'H', many=True))[0])

    def test_two_directions(self):
        raw = changed(changed(self.raw, 'R', 'Nb2', value=3), 'R', 'Step2', value=7)
        op, notes = self.last(led(raw, 'R', 'Line2', 'XY'))
        self.assertEqual((op['count2'], op['step2'], op['axis'], op['dir2'], notes), (3, 7, 'X', [0, 1, 0], []))     # y comes second at XY (H-199)
        self.assertEqual(sorted(tuple(map(abs, w['dir2'])) for w in op['check']), [(0, 1, 0), (0, 1, 0), (1, 0, 0), (1, 0, 0)])

    def test_one_place_along_the_first_direction(self):
        # The second direction can then run any way, also along x, which stands in for the first.
        raw = studio.write(plan([dict(LEVEL, offset=14), dict(kind='plane', name='A', of='XY', axis='X', angle=5), BLOCK, HOLE, ROW]))[0]
        raw = changed(changed(changed(raw, 'R', 'Nb1', value=1), 'R', 'Nb2', value=3), 'R', 'Step2', value=7)
        x = next(s for s, o in native212.Rows(raw).rows.items() if o['kind'] == 'GSMAxisExplicit')
        for line, ways in (('Q', 4), (x, 2)):
            op, notes = self.last(led(led(raw, 'R', 'Line1', 'Q'), 'R', 'Line2', line))
            self.assertEqual((op['count'], op['count2'], len(op['either']), len(notes)), (1, 3, ways, 1))
            self.assertIn([1, 0, 0], [list(map(abs, w['dir2'])) for w in op['either']])
        raw = changed(raw, 'R', 'Nb1', value=2)
        self.assertEqual(studio.read(led(led(raw, 'R', 'Line1', x), 'R', 'Line2', x))[1], ['R: its two directions are one'])

    def test_no_line_is_named(self):
        op, notes = self.last(led(self.raw, 'R', 'Line1'))
        self.assertEqual((op['dir'], [w['dir'] for w in op['either']], len(notes)), ([1, 0, 0], [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]], 1))
        self.assertEqual(self.last_notes(led(led(self.raw, 'R', 'Line1'), 'R', 'Item')), ['R: its direction is not given by a plane of the origin'])

    def last_notes(self, raw):
        return studio.read(raw)[1]

    def test_a_sense_that_is_no_sense(self):
        rows = native212.Rows(led(self.raw, 'R', 'Line1', 'Q'))
        rows.field(rows.find('R'), 'Sens1')['value'] = 5
        self.assertEqual(studio.read(rows.raw())[1], ['R: its sense or its step is not in a known form'])

    def test_an_edge_gives_its_direction_only_if_one_pad_made_it(self):
        """Checked for an edge of one Pad. It failed at the only edge of a Pocket and between two Pads (H-199)."""
        def along(feature, a, b):
            rows = native212.Rows(self.raw)
            s = rows.find('R')
            edge = native212._named(rows, 'chamfer', s, [dict(feature=feature, face='side', at=[a, b]), dict(feature=feature, face='end')], None)[0]
            rows.put(s, 'Line1', native212.LINK, 0xc4, '', 'link E8', ('to', edge))
            return self.last(rows.raw())
        p, q = ([list(map(float, x)) for x in o['profile']['points']] for o in (BLOCK, POCKET))
        op, notes = along('Pad.1', p[0], p[1])
        self.assertEqual((notes, 'check' in op, 'either' in op), ([], True, False))
        way = [b-a for a, b in zip(p[0], p[1])]
        self.assertEqual(sorted(map(abs, op['dir'])), sorted(abs(x)/max(map(abs, way)) for x in [*way, 0]))
        op, notes = along('Pocket.1', q[0], q[1])
        self.assertEqual((notes, 'check' in op, 'either' in op), (['R: '+forms224.DECIDES], False, True))

    def test_another_plane(self):
        op, notes = self.last(led(self.raw, 'R', 'Line1', 'Q'))
        self.assertEqual((op['dir'], len(op['either']), len(notes)), ([1, 0, 0], 4, 1))      # of planes other than XY and YZ there are too few


class Dressings(unittest.TestCase):
    def test_chamfers_of_every_kind(self):
        raw = studio.write(plan(DESIGNS['chamfer']))[0]
        rows = native212.Rows(raw)
        ribbon = rows.link(rows.find('Chamfer.1'), 'RibbonList')[0]
        rows.rows[rows.link(ribbon, 'Angle')]['parameter']['value'] = 30.0
        back, notes = studio.read(rows.raw())
        op = back['operations'][-1]
        self.assertEqual((op['angle'], op['check'], notes), (30, [{}, {'flip': True}], []))
        # ReferenceFace says on which face of each edge the first length lies. Turned round, on the other one.
        sides = op['first']
        for r in rows.link(rows.find('Chamfer.1'), 'RibbonList'):
            rows.field(r, 'ReferenceFace')['value'] = 1-rows.field(r, 'ReferenceFace')['value']
        self.assertEqual(studio.read(rows.raw())[0]['operations'][-1]['first'], [1-k for k in sides])

    def test_uneven_chamfers_are_written(self):
        cap, wall = dict(feature='Pad.1', face='end'), lambda a, b: dict(feature='Pad.1', face='side', at=[a, b])
        p = [list(map(float, q)) for q in BLOCK['profile']['points']]
        edges = [[wall(p[0], p[1]), cap], [cap, wall(p[1], p[2])]]
        for more in (dict(length2=3), dict(angle=30)):
            for first in ([0, 0], [1, 0], [0, 1], [1, 1]):
                op = dict(kind='chamfer', name='C', length=6, edges=edges, first=first, **more)
                raw, _ = studio.write(plan([BLOCK, op]))
                back, notes = studio.read(raw)
                got = back['operations'][-1]
                self.assertEqual(([e[k]['face'] for e, k in zip(got['edges'], got['first'])], notes), ([e[k]['face'] for e, k in zip(edges, first)], []))
                self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
                rows = native212.Rows(raw)
                # Left and right are the order of the label, and the walls of both edges lie on the same hand.
                values = [rows.field(r, 'ReferenceFace')['value'] for r in rows.link(rows.find('C'), 'RibbonList')]
                self.assertEqual(values[0] == values[1], got['edges'][0][got['first'][0]]['face'] == got['edges'][1][got['first'][1]]['face'])
        uneven = dict(kind='chamfer', name='C', length=6, length2=3)
        for op, why in ((dict(uneven, edges=edges), 'on which face'), (dict(uneven, edges=edges, first=[0]), 'on which face'), (dict(uneven, edges=edges, first=[0, 2]), 'on which face'),
                        (dict(uneven, edges=[[cap]], first=[0]), 'Name the edges'), (dict(uneven, angle=30, edges=edges, first=[0, 0]), 'not both')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([BLOCK, op]))
        self.assertNotIn('first', studio.checked(plan([BLOCK, dict(uneven, length2=6, edges=edges)]))['operations'][1])

    def test_heads_by_any_two_sizes(self):
        sizes = dict(Diameter=6, head=dict(Diameter=10, Depth=2, Angle=90))
        for mode, want in ((0, [2, 90]), (1, [2, 90]), (2, [2, 90]), (None, [10, 2, 90])):
            rows = type('R', (), dict(rows={7: 1}, link=lambda self, s, n: 7, field=lambda self, s, n: dict(value=(3 if mode is not None else 4) if n == 'Type' else mode)))()
            got = native212._sunk(rows, 1, lambda s, n: sizes['head'][n] if s == 7 else sizes[n])
            for a, b in zip(next(iter(got.values())), want):
                self.assertAlmostEqual(a, b, 9)

    def test_faces_of_a_hole(self):
        rows = type('R', (), dict())()
        real = native212._size
        try:
            native212._size = lambda *a: 6
            for v, want in (([0, 3, -1, 0, -10, -4, 1], 'wall'), ([0, 6, -1, 0, -4, 0, 1], 'head'), ([4, 0, 0, 1, 3, 6, 1], 'seat'), ([10, 0, 0, 1, 0, 3, 1], 'bottom'), ([0, 5, 1, -1, 0, 2, 1], 'sink')):
                self.assertEqual(native212._bore(rows, 1, '2DLine', v), want)
        finally:
            native212._size = real

    def test_one_of_several_sides_or_none(self):
        tube = dict(kind='pad', name='T', profile=dict(circle=[3, 3, 9]), inner=[dict(circle=[3, 3, 5])])
        for r in (9, 5):
            self.assertEqual(studio._side(dict(feature='T', face='side', circle=[3, 3, r]), tube)['circle'], [3, 3, r])
        self.assertIsNone(studio._side(dict(feature='T', face='side', circle=[3, 3, 7]), tube))
        half = dict(kind='pad', name='D', profile=dict(points=[[0, 0], [10, 0]], edges=[['line'], ['arc', 5, 5]]))
        self.assertIsNone(studio._side(side('D', [0, 0], [10, 0]), half))
        # A square ring about the horizontal axis. Its sketch gets a frame with that axis upright, and the sides swap.
        was = rect(5, 5, 20, 20)
        shaft = dict(kind='shaft', name='S', line=[[0, 0, 0], [1, 0, 0]], angles=[360, 0])
        op, (_, to) = studio._about(shaft, dict(plane='XY'), was, 'S'), studio._turning(shaft, dict(plane='XY'), 'S')
        out, lost = studio._related([op, dict(kind='fillet', name='F', radius=1, edges=[[side('S', [5, 25], [25, 25])]])], {id(op): 'S'}, {id(op): to})
        self.assertEqual(({abs(q[0]) for q in out[1]['edges'][0][0]['at']}, lost), ({25}, []))

    def test_a_refusal_of_the_sketch_concerns_its_feature_alone(self):
        raw = studio.write(plan(DESIGNS['fillet']+[dict(kind='mirror', name='M', plane='YZ')]))[0]
        doc = studio._opened(raw)
        doc.places, real = native212.Places(raw, doc.spec), forms224.read
        def rows(*a, made=native212.Rows):
            r = made(*a)
            r.rows[r.find('M')]['kind'] = 'Rib'
            return r
        for exc in (studio.Refused('the path is open'), ZeroDivisionError()):
            def fails(*a):
                raise exc
            try:
                native212.Rows, forms224.read, kept = rows, fails, native212.Rows
                out, notes = native212.read(raw, (), doc.spec, doc.called, doc)
            finally:
                native212.Rows, forms224.read = kept, real
            self.assertEqual(([o['kind'] for o in out.values()], list(notes.values())), (['fillet'], ['the path is open' if exc.args else 'its rows are not read']))

    def test_sides_of_openings(self):
        op = dict(kind='pad', name='P_2', profile=rect(0, 0, 9, 9), inner=[dict(circle=[3, 3, 1]), dict(circle=[6, 6, 1])])
        self.assertEqual(studio._side(dict(feature='P', face='side', circle=[6, 6, 1]), op), dict(feature='P_2', face='side', circle=[6, 6, 1]))
        self.assertEqual(studio._side(side('P', [0, 0], [9, 0]), op)['feature'], 'P_2')
        self.assertIsNone(studio._side(side('P', [0, 1], [9, 0]), op))
        self.assertIsNone(studio._side(cap('P'), dict(kind='hole', name='H')))
        self.assertTrue(pad('P', rect(0, 0, 1, 1), 1))




class Mirrors(unittest.TestCase):
    def test_a_mirror_at_a_plane_of_the_plan(self):
        for plane in (dict(offset=-45), dict(axis='Z', angle=20)):
            ops = [BLOCK, dict(kind='plane', name='Q', of='YZ', **plane), POCKET, dict(kind='mirror', name='M', plane='Q')]
            back, notes = studio.read(studio.write(plan(ops))[0])
            self.assertEqual(([o['plane'] for o in back['operations'] if o['kind'] == 'mirror'], notes), (['Q'], []))
        for where in ('Z', 'M', 'Pad.1'):
            with self.assertRaisesRegex(studio.Refused, 'or an earlier plane'):
                studio.write(plan([BLOCK, dict(kind='mirror', name='M', plane=where)]))

class Turns(unittest.TestCase):
    def test_the_side_of_a_partial_turn_is_never_silent(self):
        shaft = dict(kind='shaft', name='S', plane='YZ', axis='V', profile=rect(5, 0, 20, 40))
        for angles, ways in (([90, 30], 2), ([45, 45], 0), ([360, 0], 0), ([0, 120], 2)):
            raw, report = studio.write(plan([dict(shaft, angles=angles)]))       # the way of the writer is the first reading
            back, notes = studio.read(raw)
            op, = back['operations']
            self.assertEqual((op['angles'], len(op.get('either', [])), len(notes)), (angles, ways, int(ways > 0)))
            self.assertTrue(report['read_back'])
            if ways:
                self.assertEqual(op['either'][1]['angles'], angles[::-1])

    def test_a_part_that_waits_for_an_update_says_so(self):
        built, waits = Path(__file__).resolve().parents[1].joinpath('examples/native/K5_13.CATPart').read_bytes(), studio.write(plan(DESIGNS['fillet']))[0]
        self.assertNotIn('pending', studio.read(built)[0])
        self.assertTrue(studio.read(waits)[0]['pending'])

if __name__ == '__main__':
    unittest.main()
