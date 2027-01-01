"""H-224: features that are read and not written. Rows of parts written here, led to other planes, faces and kinds."""
import unittest

from catre import studio
from tools import forms224, native212, sketch197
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

    def test_user_pattern(self):
        doc, rows = self.opened([BLOCK, HOLE, ROW])
        s, hole = rows.find('R'), rows.find('H')
        home = rows.link(hole, 'Sketch')
        op, = self.as_(doc, rows, s, 'UserPattern', sizes=dict(NbCopy=2), Item=hole, ListSpec=[home])
        self.assertEqual((op['points'], op['items'], op['plane']), ([[20, 5]], [hole], 'XY'))
        with self.assertRaisesRegex(native212.Refused, 'not those of the sketch'):
            self.as_(doc, rows, s, 'UserPattern', sizes=dict(NbCopy=5), Item=hole, ListSpec=[home])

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
        with self.assertRaisesRegex(native212.Refused, 'thin wall'):
            self.as_(doc, rows, s, 'Rib', dict(Thin=1))
        self.assertTrue(one and two)


class Domains(unittest.TestCase):
    def test_a_domain_is_an_outline_less_those_next_inside(self):
        raw = studio.write(plan([BLOCK, POCKET]))[0]
        doc = studio._opened(raw)
        doc.places = native212.Places(raw, doc.spec)
        s = doc.find('Pad.1')
        home = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links']['ProfileList'])
        loops = [(rect(0, 0, 40, 40), [1]), (dict(circle=[20, 20, 9]), [2]), (dict(circle=[20, 20, 3]), [3]), (dict(circle=[60, 10, 3]), [4])]
        real, taken = studio._loops, sketch197.taken
        doc.links[s]['links'].update(Profile=home[0], DomainList=[s, s, s])
        doc.links[doc.links[s]['links']['Direction']]['links']['Direction'] = home[0]
        doc.serials = lambda x: x if isinstance(x, list) else [x]
        doc.curves = type('C', (), dict(report=staticmethod(lambda e: e)))
        picks = iter([[(home[0], '1')], [(home[0], '3')], [(home[0], '4')], [(home[0], '9')]])
        try:
            studio._loops, sketch197.taken = lambda *a: loops, lambda part, d: next(picks)
            ops = forms224.domains(doc, s, 'pad', 'N')
            self.assertEqual([(o['name'], len(o.get('inner', []))) for o in ops], [('N', 1), ('N_2', 0), ('N_3', 0)])
            self.assertEqual(ops[0]['inner'], [dict(circle=[20, 20, 9])])
            self.assertEqual((ops[1]['from'], ops[1]['to']), (0, 20))
            with self.assertRaisesRegex(native212.Refused, 'does not pick one outline'):
                forms224.domains(doc, s, 'pad', 'N')
            # A domain of no length adds nothing, and its outline is an opening all the same.
            real_length, studio._length = studio._length, lambda doc, q: 0
            try:
                picks = iter([[(home[0], '1')], [(home[0], '3')], [(home[0], '4')]])
                with self.assertRaisesRegex(native212.Refused, 'it has no domain'):
                    forms224.domains(doc, s, 'pad', 'N')
            finally:
                studio._length = real_length
        finally:
            studio._loops, sketch197.taken = real, taken

    def test_an_island_in_an_opening_is_said(self):
        big, hole, island = rect(0, 0, 40, 40), dict(circle=[20, 20, 9]), dict(circle=[20, 20, 3])
        for rings, notes in (([big, hole], []), ([big, hole, island], [f'N: {forms224.DOUBTED}', f'N_2: {forms224.DOUBTED}'])):
            self.assertEqual(forms224.told(forms224.prisms('pad', 'N', dict(plane='XY'), forms224.regions(rings), {'from': 0, 'to': 5})), notes)

    def test_what_outlines_fill_together(self):
        big, hole, island, other = rect(0, 0, 40, 40), dict(circle=[20, 20, 9]), dict(circle=[20, 20, 3]), dict(circle=[60, 10, 3])
        self.assertEqual(forms224.regions([island, other, hole, big]), [(big, [hole]), (island, []), (other, [])])


class Limits(unittest.TestCase):
    def test_up_to_a_plane(self):
        raw = studio.write(plan([LEVEL, BLOCK, {**POCKET, 'from': 3}, dict(HOLE, depth=8)]), 'specification')[0]
        for name, limit, key, other in (('Pad.1', 'EndLimit', 'to', 0), ('Pocket.1', 'EndLimit', 'to', 3)):
            there = led(changed(raw, name, limit, 'Type', value=4), name, 'Init', 'Q', path=(limit,))
            back, notes = studio.read(there)
            op = next(o for o in back['operations'] if o['name'] == name)
            self.assertEqual((op[key], op['from'], op['upto'][key]['at'], notes), (14, other, [[0, 0, 14], [0, 0, 1]], []))
            with self.assertRaisesRegex(studio.Refused, 'read, not written'):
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
        # z of the plane, length of the other limit, Rev: from, to, and whether the far end is past the sketch.
        for z, other, rev, want in ((30, 5, 0, (-5, 30, False)), (30, 0, 1, (0, 30, False)), (-30, 5, 0, (-30, -5, True)), (-30, 0, 0, (-30, 0, False)), (-30, 5, 1, (-30, 5, False)), (30, 5, 1, (5, 30, True))):
            with self.subTest(z=z, other=other, rev=rev):
                raw = studio.write(plan([dict(LEVEL, offset=z), BLOCK, pad('B', rect(0, 0, 9, 9), 7, **{'from': -other})]), 'specification')[0]
                raw = led(changed(raw, 'B', 'EndLimit', 'Type', value=4), 'B', 'Init', 'Q', path=('EndLimit',))
                rows = native212.Rows(raw)
                rows.field(rows.link(rows.find('B'), 'Direction'), 'Rev')['value'] = rev
                back, notes = studio.read(rows.raw())
                op = next(o for o in back['operations'] if o['name'] == 'B')
                self.assertEqual((op['from'], op['to'], bool(notes)), want)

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
        self.assertEqual(studio._related([low, high, dict(edge, edges=[[cap('P')]])], {id(low): 'P', id(high): 'P'})[1], ['F: it works on a face of P, and several outlines made one'])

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
        self.assertEqual((op['count2'], op['step2'], op['axis'], len(notes)), (3, 7, 'X', 1))
        self.assertEqual(sorted(tuple(map(abs, w['dir2'])) for w in op['either']), [(0, 1, 0), (0, 1, 0), (1, 0, 0), (1, 0, 0)])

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

    def test_a_sense_that_is_no_sense(self):
        rows = native212.Rows(led(self.raw, 'R', 'Line1', 'Q'))
        rows.field(rows.find('R'), 'Sens1')['value'] = 5
        self.assertEqual(studio.read(rows.raw())[1], ['R: its sense or its step is not in a known form'])

    def test_another_plane(self):
        op, notes = self.last(led(self.raw, 'R', 'Line1', 'Q'))
        self.assertEqual((op['dir'], 'either' in op, notes), ([1, 0, 0], False, []))


class Dressings(unittest.TestCase):
    def test_chamfers_of_every_kind(self):
        raw = studio.write(plan(DESIGNS['chamfer']))[0]
        rows = native212.Rows(raw)
        ribbon = rows.link(rows.find('Chamfer.1'), 'RibbonList')[0]
        rows.rows[rows.link(ribbon, 'Angle')]['parameter']['value'] = 30.0
        back, notes = studio.read(rows.raw())
        op = back['operations'][-1]
        self.assertEqual((op['angle'], op['either'], len(notes)), (30, [{}, {'flip': True}], 1))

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
        op = studio._about(dict(kind='shaft', name='S', line=[[0, 0, 0], [1, 0, 0]], angles=[360, 0]), dict(plane='XY'), was, 'S')
        got = studio._side(side('S', [5, 25], [25, 25]), op, [was])['at']
        self.assertEqual({abs(q[0]) for q in got}, {25})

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


if __name__ == '__main__':
    unittest.main()
