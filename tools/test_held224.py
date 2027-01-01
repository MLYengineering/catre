"""The constraints of a sketch, written one by one, against readers that share nothing with the writer."""
from importlib.util import find_spec
from math import sqrt
import unittest

from catre import studio
from tools import built226, combine196, constraints191, held224, native212
from tools.test_native212 import BLOCK, plan, rect

R = rect(-20, -10, 60, 50)                                      # edges: 0 below, 1 right, 2 above, 3 left
ROUND = dict(points=[[-20, 0], [20, 0], [20, 10], [10, 20], [-20, 20]],
             edges=[['line'], ['line'], ['arc', 10+10*sqrt(.5), 10+10*sqrt(.5)], ['line'], ['line']])
FULL = [['horizontal', 'e0'], ['vertical', 'e1'], ['horizontal', 'e2'], ['vertical', 'e3'], ['length', 'e0', 60], ['length', 'e1', 50], ['distance', 'p0', 'V', 20], ['distance', 'p0', 'H', 10]]
# every kind: outline, ties, aids, what can still move
CASES = dict(
    full=(R, FULL, [], 0),
    parallel=(R, [['parallel', 'e0', 'e2'], ['perpendicular', 'e0', 'e1'], ['distance', 'e3', 'e1', 60]], [], 4),
    middle=(rect(-30, -25, 60, 50), [['equidistant', 'e1', 'e3', 'O'], ['symmetric', 'e0', 'e2', 'H'], ['symmetric', 'p0', 'p1', 'V'], ['length', 'e0', 60]], [], 2),
    corner=(ROUND, [['tangent', 'e1', 'e2'], ['tangent', 'e2', 'e3'], ['radius', 'e2', 10], ['horizontal', 'e0'], ['distance', 'c2', 'V', 10], ['distance', 'c2', 'H', 10]], [], 5),
    angle=(R, [['angle', 'e0', 'e1', 90], ['fix', 'p0']], [], 5),
    aids=(R, [['distance', 'e3', 'a0', 20], ['coincident', 'a0p', 'V'], ['coincident', 'a0q', 'V'], ['midpoint', 'a1', 'e0'], ['tangent', 'a2', 'e1'], ['concentric', 'a1', 'a2'], ['diameter', 'a2', 60]],
          [['line', 0, -40, 0, 60], ['point', 10, -10], ['circle', 10, -10, 30]], None),
    none=(R, [], [], 8))


def part(raw):
    return constraints191.Part(constraints191.specification(raw))


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Written(unittest.TestCase):
    def write(self, profile, ties, aids=(), **more):
        op = dict(BLOCK, profile=profile, ties=ties, **({'aids': list(aids)} if aids else {}), **more)
        raw, report = studio.write(plan([op]), 'specification')
        return raw, report, part(raw)

    def test_each_kind_reads_back_and_fits_the_drawing(self):
        for name, (profile, ties, aids, free) in CASES.items():
            with self.subTest(name):
                raw, report, p = self.write(profile, ties, aids)
                sketch, = p.sketches
                mine = [c for c in p.constraints(sketch)]
                self.assertEqual([constraints191.KINDS[p.rows[c]['number']] for c in mine], [held224.KINDS[t[0]][0] for t in ties])
                for c in mine:
                    self.assertTrue(all(abs(r) < 1e-9 for r in constraints191.fit(p, c)), p.rows[c]['number'])
                unknowns, equations, rank = constraints191.freedom(p, sketch)
                if free is not None:
                    self.assertEqual(unknowns-rank, free)
                self.assertEqual(combine196.check(combine196.Tree.read(raw)), [])
                self.assertEqual(built226.check(raw)['between_the_streams'], {})
                back, notes = studio.read(raw)
                self.assertEqual((notes, studio.agrees(studio.checked(plan([dict(BLOCK, profile=profile)])), back)), ([], []))

    def test_each_row_is_the_row_public_parts_hold(self):
        for name, (profile, ties, aids, _) in CASES.items():
            p = self.write(profile, ties, aids)[2]
            for c in p.constraints(p.sketches[0]):
                kind = constraints191.KINDS[p.rows[c]['number']]
                with self.subTest(name=name, kind=kind):
                    got, want = constraints191.shape(p.rows[c]['fields'], p.rows[c]['links']), constraints191.wanted(kind)
                    plain = lambda s: ([(f[0], f[1] | 0x10 if f[1] & 12 else f[1], *f[2:]) for f in s[0]], s[1])
                    self.assertEqual(plain(got), plain(want))
                    father = p.links(c, 'elts')[0] if kind in ('length', 'radius') else p.sketches[0]
                    self.assertEqual((p.links(c, 'father'), p.links(c, 'blocs')), ([father], p.links(c, 'elts')))
                    for s in p.links(c, 'values'):
                        self.assertEqual((s, p.rows[s]['owner']), (c-1, c))

    def test_the_lists_name_them_in_the_order_of_their_serials(self):
        raw, _, p = self.write(*CASES['aids'][:3])
        rows, sketch = native212.Rows(raw), p.sketches[0]
        mine = sorted(p.constraints(sketch))
        self.assertEqual(rows.link(rows.link(sketch, 'SolveManager'), 'Constraints'), mine)
        self.assertEqual([s for s in rows.link(sketch, '_FtrList') if s in mine], mine)
        named = list(dict.fromkeys(t for c in mine for t in p.links(c, 'elts')))
        self.assertEqual(rows.link(sketch, 'bloc_children'), named)
        self.assertEqual(len({o['ident'] for o in rows.rows.values() if o['ident']}), sum(bool(o['ident']) for o in rows.rows.values()))

    def test_help_geometry_is_no_part_of_the_outline(self):
        raw, _, _ = self.write(*CASES['aids'][:3])
        back, notes = studio.read(raw)
        held, = back['sketches'].values()
        self.assertEqual((notes, [e['type'] for e in held['entities'] if e.get('construction')]), ([], ['line', 'circle']))

    def test_an_outline_that_is_turned_over_keeps_its_names(self):
        back = dict(points=R['points'][::-1], edges=R['edges'])                 # with the clock. Its edge 0 is the one above
        p = self.write(back, [['length', 'e0', 60], ['length', 'e1', 50], ['distance', 'p0', 'H', 40]])[2]
        elements = [p.element(p.links(c, 'elts')[0]) for c in p.constraints(p.sketches[0])]
        self.assertEqual([elements[0][2], abs(elements[1][4]), elements[2][1:]], [40, 1, (-20, 40)])

    def test_openings_and_what_lies_between(self):
        p = self.write(R, [['distance', '1c0', 'e3', 20], ['radius', '1e0', 5]], inner=[dict(circle=[0, 0, 5]), dict(circle=[20, 20, 4])])[2]
        self.assertEqual(len(p.constraints(p.sketches[0])), 2)

    def test_a_turned_outline(self):
        raw, _ = studio.write(plan([dict(kind='shaft', name='S', plane='YZ', profile=rect(5, 0, 20, 40), axis='V', angles=[360, 0], ties=[['distance', 'e3', 'V', 5], ['length', 'e0', 20]])]), 'specification')
        p = part(raw)
        self.assertEqual([constraints191.KINDS[p.rows[c]['number']] for c in p.constraints(p.sketches[0])], ['distance', 'length'])

    def test_what_is_refused(self):
        for ties, why in (([['length', 'e0', 61]], 'does not fit'), ([['length', 'e9', 60]], 'not there'), ([['equal', 'e0', 'e2']], 'no constraint'),
                          ([['length', 'e0', -1]], 'above zero'), ([['tangent', 'e0', 'e1']], 'does not take'), ([['angle', 'e0', 'e1', 80]], 'not what its lines')):
            with self.subTest(why), self.assertRaisesRegex(studio.Refused, why):
                self.write(R, ties)


    def test_one_that_does_not_fit_keeps_no_part_from_being_saved(self):
        design = plan([dict(BLOCK, profile=R, ties=[['length', 'e0', 61]]), dict(kind='fillet', name='F', radius=2, edges=[[dict(feature='Pad.1', face='side', at=[[-20, -10], [40, -10]]), dict(feature='Pad.1', face='side', at=[[40, -10], [40, 40]])]])])
        raw, report = studio.saved(design)
        self.assertIn('does not fit', report['constraints_not_taken'])
        self.assertEqual(studio.read(raw)[1], [])
        self.assertNotIn('constraints_not_taken', studio.saved(plan([dict(BLOCK, profile=R, ties=FULL)]))[1])


if __name__ == '__main__':
    unittest.main()
