"""H-224: splines and ellipses in the CATPart writer. Without a corpus and without CATIA."""
import copy
from importlib.util import find_spec
from math import cos, pi, sin
import unittest

from catre import studio
from tools import built226, combine196, native212, recipes194, sketch197
from tools.test_native212 import BLOCK, plan


def oval(x, y, turn, a, b):
    return [[x, y], [x+a*cos(turn), y+a*sin(turn)], [x-b*sin(turn), y+b*cos(turn)]]


def drawn(kind, name, profile, a=0, b=10, **more):
    return {'kind': kind, 'name': name, 'from': a, 'to': b, 'profile': profile, **more}


LINE = ['line']
WHOLE = dict(ellipse=oval(5, 3, .4, 30, 12))
HALF = dict(points=[[-20, 0], [20, 0]], edges=[LINE, ['ellipse', [0, 10], *oval(0, 0, 0, 20, 10)]])
WAVE = dict(points=[[0, 0], [40, 0], [40, 20], [0, 20]], edges=[LINE, LINE, ['spline', [30, 26], [15, 15]], LINE])
TWO = dict(points=[[0, 0], [40, 0]], edges=[LINE, ['spline', [30, 16], [10, 20]]])
BENT = dict(points=[[0, 0], [40, 0], [20, 30]], edges=[['spline', [20, -6]], ['spline', [35, 20]], ['spline', [5, 20]]])
LENS = dict(points=[[0, 0], [40, 0]], edges=[['spline', [20, -9]], ['ellipse', [20, 8], *oval(20, 0, 0, 20, 8)]])
ALL = dict(lens=LENS, whole=WHOLE, half=HALF, wave=WAVE, two=TWO, bent=BENT)


def area(profile):
    ring = studio.traced(profile, 400)
    return sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(ring, ring[1:]+ring[:1]))/2


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Curves(unittest.TestCase):
    def good(self, ops):
        raw, report = studio.write(plan(ops))
        self.assertEqual(report['route'], 'specification')
        back, notes = studio.read(raw)
        self.assertEqual((notes, studio.agrees(studio.checked(plan(ops)), back)), ([], []))
        self.assertEqual([f for _, _, f in recipes194.check(raw) if f], [])
        self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
        self.assertEqual(built226.check(raw)['between_the_streams'], {})
        return raw, back

    def test_areas_by_hand(self):
        self.assertAlmostEqual(area(WHOLE), pi*30*12, 1)
        self.assertAlmostEqual(area(HALF), pi*20*10/2, 1)

    def test_each_form_on_each_plane(self):
        for name, profile in ALL.items():
            for where in (dict(plane='XY'), dict(plane='YZ'), dict(plane='ZX'), dict(plane='frame', frame=[[1, 2, 3], [.6, .8, 0], [0, 0, 1]])):
                with self.subTest(name, **where):
                    _, back = self.good([drawn('pad', 'P', profile, **where)])
                    self.assertAlmostEqual(area(back['operations'][0]['profile']), area(profile), 6)

    def test_outlines_of_arcs_alone(self):
        ring = dict(points=[[10, 0], [0, 10], [-10, 0], [0, -10]], edges=[['arc', 6, 6], ['arc', -6, 6], ['arc', -6, -6], ['arc', 6, -6]])
        lens = dict(points=[[-10, 0], [10, 0]], edges=[['arc', 0, -4], ['arc', 0, 6]])
        for name, profile in dict(ring=ring, lens=lens).items():
            for kind, a, b in (('pad', 0, 10), ('pocket', -4, 0)):
                with self.subTest(name, kind=kind):
                    block = [] if kind == 'pad' else [drawn('pad', 'B', dict(points=[[-30, -30], [30, -30], [30, 30], [-30, 30]], edges=[LINE]*4), -20, 0)]
                    _, back = self.good(block+[drawn(kind, 'P', profile, a, b)])
                    self.assertAlmostEqual(area(back['operations'][-1]['profile']), area(profile), 6)

    def test_openings_of_what_is_turned_or_carried(self):
        frame = dict(points=[[10, 0], [30, 0], [30, 20], [10, 20]], edges=[LINE]*4)
        hole, square = dict(circle=[20, 10, 4]), dict(points=[[13, 3], [16, 3], [16, 6], [13, 6]], edges=[LINE]*4)
        way = dict(plane='YZ', points=[[0, 0], [0, 50]], edges=[LINE], open=True)
        for kind, more in (('shaft', dict(axis='V', angles=[360, 0])), ('rib', dict(path=way))):
            with self.subTest(kind):
                _, back = self.good([dict(kind=kind, name='S', plane='XY', profile=frame, inner=[hole, square], **more)])
                self.assertEqual(len(back['operations'][0]['inner']), 2)
        block = drawn('pad', 'B', dict(points=[[-50, -50], [50, -50], [50, 50], [-50, 50]], edges=[LINE]*4), -50, 50)
        for kind, more in (('groove', dict(axis='V', angles=[360, 0])), ('slot', dict(path=way))):
            with self.subTest(kind):
                # What is new about a Groove or a Slot is so without an opening too.
                made = [studio.write(plan([block, dict(kind=kind, name='S', plane='XY', profile=frame, **more, **extra)]))[0] for extra in ({}, dict(inner=[hole]))]
                self.assertEqual(*([f for _, _, f in recipes194.check(raw) if f] for raw in made))
                self.assertEqual((combine196.check(combine196.Tree.read(made[1])), built226.check(made[1])['between_the_streams']), ([], {}))

    def test_openings_beside_further_bodies(self):
        pipe = drawn('pad', 'A', dict(circle=[0, 0, 12]), 0, 42, inner=[dict(circle=[0, 0, 10])])
        self.good([pipe, dict(kind='body', name='B'), drawn('pad', 'C', dict(circle=[0, 0, 8]), -12, 12, plane='YZ', inner=[dict(circle=[0, 0, 3])]), dict(kind='add', name='D', body='B')])

    def test_other_features_with_them(self):
        pin = dict(points=[[-20, -8], [-10, -8]], edges=[LINE, ['spline', [-12, -3], [-18, -2]]])
        lathe = dict(points=[[5, 0], [20, 0], [12, 40], [5, 40]], edges=[LINE, ['spline', [18, 15], [10, 28]], LINE, LINE])
        top = dict(feature='P', face='end')
        for ops in ([BLOCK, drawn('pocket', 'K', dict(ellipse=oval(5, 3, .4, 9, 4)), 0, 20), drawn('pocket', 'L', pin, 0, 20)],
                    [dict(kind='shaft', name='S', plane='XY', axis='V', angles=[360, 0], profile=lathe)],
                    [drawn('pad', 'P', WAVE), dict(kind='fillet', name='F', radius=1, edges=[[dict(feature='P', face='side', at=[[40, 20], [0, 20]]), top]])],
                    [drawn('pad', 'P', WHOLE), dict(kind='chamfer', name='F', length=1, edges=[[dict(feature='P', face='side'), top]])]):
            self.good(ops)

    def test_what_the_rows_hold(self):
        raw, _ = self.good([drawn('pad', 'P', WAVE)])
        rows = native212.Rows(raw)
        curve, = [s for s, o in rows.rows.items() if o['kind'] == '2DSplineCurve']
        points = [tuple(rows.field(s, 'DataBloc')['value']) for s in rows.link(curve, '_FtrList')]
        self.assertEqual(points, [(40, 20), (30, 26), (15, 15), (0, 20)])
        self.assertAlmostEqual(rows.field(curve, 'DataBloc')['value'][1], sketch197.lengths(points)[-1])
        self.assertIn(curve, rows.link(rows.rows[curve]['link']['owner'], 'bloc_children'))
        self.assertFalse([s for s, o in rows.rows.items() if o['kind'] == '2DCircle'], 'the stand-in and its middle are gone')
        raw, _ = self.good([drawn('pad', 'P', WHOLE)])
        rows = native212.Rows(raw)
        curve, = [s for s, o in rows.rows.items() if o['kind'] == '2DEllipse']
        for a, b in zip(rows.field(curve, 'DataBloc')['value'], [5, 3, .4, 30, 12, 0, 2*pi, 1]):
            self.assertAlmostEqual(a, b)
        self.assertEqual(rows.link(rows.rows[curve]['link']['owner'], 'Constraints') or [], [])

    def test_either_way_round(self):
        back = dict(points=[[0, 20], [40, 20], [40, 0], [0, 0]], edges=[['spline', [15, 15], [30, 26]], LINE, LINE, LINE])
        self.assertTrue(studio._same(WAVE, back))
        self.good([drawn('pad', 'P', back)])
        turned = studio.checked(plan([drawn('pad', 'P', back)]))['operations'][0]['profile']       # against the clock, as CATIA runs
        self.assertEqual([e for e in turned['edges'] if e[0] == 'spline'], [['spline', [30, 26], [15, 15]]])

    def test_another_curve_is_another_design(self):
        for profile, change in ((WAVE, lambda p: p['edges'][2][1].__setitem__(1, 27)), (WAVE, lambda p: p['edges'][2].reverse() or p['edges'].__setitem__(2, ['spline', [15, 15], [30, 26]])),
                                (WHOLE, lambda p: p['ellipse'].__setitem__(2, oval(5, 3, .4, 30, 12.1)[2])), (HALF, lambda p: p['edges'][1].__setitem__(1, [0, -10]))):
            other = copy.deepcopy(profile)
            change(other)
            self.assertFalse(studio._same(profile, other))
        self.assertTrue(studio._same(WHOLE, dict(ellipse=[WHOLE['ellipse'][0], WHOLE['ellipse'][2], WHOLE['ellipse'][1]])))

    def test_refusals(self):
        skew = copy.deepcopy(WHOLE)
        skew['ellipse'][2] = [0, 0]
        beside = copy.deepcopy(HALF)
        beside['points'][1] = [21, 0]
        for profile, why in ((skew, 'right angles'), (beside, 'ends beside it'), (dict(ellipse=oval(0, 0, 0, 5, .001)), 'half axis'), (dict(TWO, edges=[LINE, ['spline', [30, 16], [30, 16]]]), 'are one'),
                             (dict(TWO, edges=[LINE, ['spline']]), '1 to 200 points')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([drawn('pad', 'P', profile)]))



RING = dict(circle=[0, 0, 3])
OPEN = lambda *points, edges=None, **where: dict(dict(plane='XY'), points=[list(p) for p in points], edges=edges or [LINE]*(len(points)-1), open=True, **where)
BEND = OPEN((0, 0), (0, 40), (20, 60), (60, 60), edges=[LINE, ['arc', 20-200**.5, 40+200**.5], LINE])


def swept(path, kind='rib', profile=RING, **more):
    return dict(dict(kind=kind, name='R', plane='ZX', profile=profile, path=path), **more)


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Sweeps(unittest.TestCase):
    """Ribs and Slots: an outline and a second sketch, which may be open."""
    good = Curves.good

    def test_paths_of_every_form(self):
        spline = OPEN((0, 0), (0, 20), (20, 60), edges=[LINE, ['spline', [3, 35], [10, 50]]])
        for path in (BEND, spline, OPEN((0, 0), (0, 50)), OPEN((0, 0), (0, 40), (30, 40)), OPEN((0, 0), (10, 60), edges=[['spline', [0, 20], [5, 40]]]), dict(plane='XY', circle=[20, 0, 20]),
                     dict(plane='YZ', points=[[0, 0], [50, 0]], edges=[LINE], open=True), OPEN((0, 0), (0, 30), plane='frame', frame=[[0, 0, 5], [1, 0, 0], [0, 1, 0]])):
            with self.subTest(path=path):
                _, back = self.good([swept(path)])
                self.assertEqual(bool(back['operations'][0]['path'].get('open')), bool(path.get('open')))

    def test_beside_other_features(self):
        edge = dict(kind='plane', name='Q', of='ZX', offset=-5)
        for ops in ([BLOCK, edge, swept(OPEN((0, 5), (0, 50)), plane='Q')], [swept(BEND), dict(kind='mirror', name='M', plane='XY')], [BLOCK, swept(OPEN((0, 0), (0, 50)), name='A'), swept(OPEN((9, 0), (9, 50)), name='B', profile=dict(circle=[-9, 0, 3]))]):
            self.good(ops)

    def test_a_slot(self):
        raw, _ = studio.write(plan([BLOCK, swept(OPEN((0, -50), (0, 50)), 'slot', dict(circle=[0, 20, 4]))]))
        back, notes = studio.read(raw)
        self.assertEqual((back['operations'][1]['kind'], notes), ('slot', []))
        # In all public Slots the sketches belong to the feature, because all stand in bodies of the other form. In this one
        # they belong to the body, as those of every Pad, Pocket and Rib in it. The check names that and nothing else.
        self.assertEqual({(a, b, c) for _, _, f in recipes194.check(raw) for a, b, c, *_ in f}, {('new', '.ExtendedCenterCurve', 'Item'), ('new', '.ExtendedProfile', 'ProfileList')})
        self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])

    def test_what_closed_the_path_is_gone(self):
        rows = native212.Rows(self.good([swept(BEND)])[0])
        rib = rows.find('R')
        outline, path = rows.uses(rib)
        kinds = [rows.kind(s) for s, o in rows.rows.items() if o['link'].get('owner') == path]
        self.assertEqual([kinds.count(k) for k in ('2DLine', '2DCircle', '2DPoint')], [2, 1, 5])      # four corners and a middle
        self.assertEqual([s for s in rows.link(path, '_FtrList') if s not in rows.rows], [])
        listed = rows.link(rows.body, '_FtrList')
        self.assertEqual(listed, [outline, path, rib])

    def test_another_path_is_another_design(self):
        a = dict(plane='XY', **{k: v for k, v in BEND.items() if k != 'plane'})
        back = dict(a, points=a['points'][::-1], edges=a['edges'][::-1])
        self.assertTrue(studio._run(a, back))
        for other in (dict(a, points=[*a['points'][:3], [61, 60]]), dict(a, plane='YZ'), OPEN((0, 0), (0, 40), (20, 60), (60, 60))):
            self.assertFalse(studio._run(a, other))

    def test_refusals(self):
        for op, why in ((swept(dict(space=[])), 'the curve of one sketch'), (swept(None), 'the curve of one sketch'), (swept(OPEN((0, 0), (0, 0))), 'shorter'), (swept(dict(BEND, twist=True)), 'more than a plane and a curve'),
                        (swept(BEND, profile=dict(BEND)), 'open outline'), (swept(BEND, 'slot'), 'has to be a pad')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan([op]))


def round_(x, y, r):
    return dict(circle=[x, y, r])


PLATE = dict(points=[[-60, -40], [60, -40], [60, 40], [-60, 40]], edges=[LINE]*4)
WINDOW = dict(points=[[0, -10], [20, -10], [20, 10], [0, 10]], edges=[LINE]*4)


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Openings(unittest.TestCase):
    """Outlines within another in one sketch."""
    good = Curves.good

    def test_every_form_in_one_sketch(self):
        every = [round_(-40, 0, 5), WINDOW, dict(ellipse=oval(45, 0, 0, 5, 12)), dict(points=[[-20, 0], [-10, 0]], edges=[LINE, ['spline', [-12, 6], [-18, 6]]])]
        raw, back = self.good([drawn('pad', 'P', PLATE, inner=every)])
        self.assertEqual(len(back['operations'][0]['inner']), 4)
        rows = native212.Rows(raw)
        sketches = [s for s, o in rows.rows.items() if o['kind'] == 'PRTSketch']
        self.assertEqual(len(sketches), 1, 'what lent the outlines is gone')
        reports = [rows.field(s, 'ReportName')['value'][0] for s, o in rows.rows.items() if o['kind'] in ('2DLine', '2DCircle', '2DEllipse', '2DSplineCurve')]
        self.assertEqual((len(reports), len(set(reports)), max(reports)), (4+1+4+1+2, 12, rows.field(sketches[0], 'LastReportName')['value']))

    def test_on_planes_in_pockets_and_before_others(self):
        frame = dict(plane='frame', frame=[[1, 2, 3], [.6, .8, 0], [0, 0, 1]])
        top = dict(feature='P', face='end')
        for ops in ([drawn('pad', 'P', round_(5, 5, 10), plane='YZ', inner=[round_(5, 5, 7)])], [drawn('pad', 'P', PLATE, inner=[round_(3, 0, 8)], **frame)],
                    [BLOCK, drawn('pocket', 'K', round_(0, 0, 15), 10, 20, inner=[round_(0, 0, 6)])], [BLOCK, drawn('pocket', 'K', round_(0, 0, 9), 10, 20, inner=[dict(WINDOW, points=[[-2, -2], [2, -2], [2, 2], [-2, 2]])])],
                    [drawn('pad', 'P', PLATE, inner=[WINDOW]), dict(kind='fillet', name='F', radius=1, edges=[[dict(feature='P', face='side', at=[[20, -10], [20, 10]]), top]])],
                    [drawn('pad', 'P', PLATE, inner=[round_(-40, 0, 5), round_(40, 0, 5)]), dict(kind='chamfer', name='F', length=1, edges=[[dict(feature='P', face='side', circle=[40, 0, 5]), top]])]):
            self.good(ops)

    def test_a_pocket_that_takes_away_what_lies_outside(self):
        """`Outer` 1, in 17 public designs. Before it was read, the outline itself was cut, without a note."""
        op = drawn('pocket', 'K', round_(0, 0, 9), 5, 20, outside=True)
        raw, back = self.good([BLOCK, op])
        rows = native212.Rows(raw)
        self.assertEqual((rows.field(rows.find('K'), 'Outer')['value'], back['operations'][1]['outside']), (1, True))
        rows.field(rows.find('K'), 'Outer')['value'] = 0
        other = studio.read(rows.raw())[0]
        self.assertNotIn('outside', other['operations'][1])
        self.assertEqual(studio.agrees(back, other), ['K: side of the outline'])
        with self.assertRaisesRegex(studio.Refused, 'only a pocket'):
            studio.write(plan([drawn('pad', 'P', PLATE, outside=True)]))

    def test_another_opening_is_another_design(self):
        a = studio.checked(plan([drawn('pad', 'P', PLATE, inner=[round_(0, 0, 8), WINDOW | dict(points=[[30, 0], [40, 0], [40, 9], [30, 9]])])]))
        for change in (lambda q: q.pop(), lambda q: q[0]['circle'].__setitem__(2, 8.1), lambda q: q[1]['points'][0].__setitem__(0, 29)):
            b = copy.deepcopy(a)
            change(b['operations'][0]['inner'])
            self.assertEqual(studio.agrees(a, b), ['P: openings'])
        self.assertEqual(studio.agrees(a, dict(a, operations=[dict(a['operations'][0], inner=a['operations'][0]['inner'][::-1])])), [])

    def test_refusals(self):
        top = dict(feature='P', face='end')
        two = [round_(-40, 0, 5), round_(40, 0, 5)]
        for ops, why in (([drawn('pad', 'P', PLATE, inner=[round_(90, 0, 5)])], 'within the outline'), ([drawn('pad', 'P', PLATE, inner=[round_(0, 0, 20), round_(0, 0, 5)])], 'an outline of its own'),
                         ([drawn('pad', 'P', PLATE, inner=two), dict(kind='fillet', name='F', radius=1, edges=[[dict(feature='P', face='side'), top]])], 'nothing says which'),
                         ([BLOCK, dict(kind='hole', name='H', x=0, y=0, diameter=3, depth=None, inner=two)], 'only what has an outline')):
            with self.assertRaisesRegex(studio.Refused, why):
                studio.write(plan(ops))

if __name__ == '__main__':
    unittest.main()
