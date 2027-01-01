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
        finally:
            studio._loops, sketch197.taken = real, taken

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
        back, notes = studio.read(led(changed(raw, 'H', 'StartLimit', 'Type', value=4), 'H', 'Init', 'Q', path=('StartLimit',)))
        self.assertEqual(notes, ['H: it ends at a face behind its start'])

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

    def test_sides_of_openings(self):
        op = dict(kind='pad', name='P_2', profile=rect(0, 0, 9, 9), inner=[dict(circle=[3, 3, 1]), dict(circle=[6, 6, 1])])
        self.assertEqual(studio._side(dict(feature='P', face='side', circle=[6, 6, 1]), op), dict(feature='P_2', face='side', circle=[6, 6, 1]))
        self.assertEqual(studio._side(side('P', [0, 0], [9, 0]), op)['feature'], 'P_2')
        self.assertIsNone(studio._side(side('P', [0, 1], [9, 0]), op))
        self.assertIsNone(studio._side(cap('P'), dict(kind='hole', name='H')))
        self.assertTrue(pad('P', rect(0, 0, 1, 1), 1))


if __name__ == '__main__':
    unittest.main()
