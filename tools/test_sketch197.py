"""H-197. Nothing here needs the local corpus, except the last class, which is skipped without it."""
import json
import math
import re
import shutil
import unittest

from tools import corpus187, sketch197
from tools.sketch197 import Part, Row, beziers, cad, chains, jets, outlines, sketch

EXAMPLES = sketch197.ROOT/'examples/native'
KIND = {name: number for number, name in sketch197.KINDS.items()}
REVERSED = 0xffffffff


def row(serial, kind, owner=1, fields=None, links=None, value=None, number=None, model=None):
    return Row(serial, kind, owner, 8, model, value, fields or {}, {}, links or {}, number)


def base(*rows):
    return Part.made([
        row(1, 'PRTSketch', 99, {'MMAlias': 'S'}, {'AbsoluteAxis': 2}), row(2, 'SketchSupport', 1, {'DataBloc': [1., 0, 0, 0, 1, 0, 0, 0, 5]}),
        row(3, '2DAxis_Origin', 2), row(4, '2DAxis_HDirection', 2), row(5, '2DAxis_VDirection', 2), *rows])


def line(serial, a, b, p, q, sense=1, **fields):
    """A line from a to b whose end points are the rows p and q."""
    n = math.dist(a, b)
    return row(serial, '2DLine', 1, {'DataBloc': [*a, (b[0]-a[0])/n, (b[1]-a[1])/n, 0.0, n, 1.0], 'Sense': sense, 'ReportName': [serial], **fields},
               {'StartPoint': p, 'EndPoint': q})


def point(serial, x, y, **fields):
    return row(serial, '2DPoint', 1, {'DataBloc': [x, y], **fields})


def constraint(serial, name, elts, value=None, **fields):
    c = row(serial, 'ConstraintDYS', 1, {'mode_integer': 1, 'activity_boolean': 1, **fields}, {'elts': elts}, number=KIND[name])
    if value is None:
        return [c]
    c.links['values'] = [serial+1000]
    return [c, row(serial+1000, 'LENGTH', serial, value=value)]


def plate(width=40.0, last=0.0, more=()):
    """A rectangle with a round end as its right side, a hole in it, a diagonal that only helps.

    `last` pulls the last corner away from the first by so much."""
    w, h = width/2, 10.0
    return base(
        point(10, -w, -h), point(11, w, -h), point(12, w, h), point(13, -w, h), point(14, -w, -h+last), point(15, w, 0),
        line(20, (-w, -h), (w, -h), 10, 11),
        # The round end: drawn with the clock from its top to its bottom, so the loop runs through it backwards.
        row(21, '2DCircle', 1, {'DataBloc': [w, 0, 0, h, math.pi/2, -math.pi/2, -1.0], 'Sense': 1, 'ReportName': [21]},
            {'StartPoint': 12, 'EndPoint': 11, 'Center': 15}),
        line(22, (w, h), (-w, h), 12, 13), line(23, (-w, h), (-w, -h+last), 13, 14),
        line(24, (-w, -h), (w, h), 10, 12, MngFlgs=b'\x02'),
        row(25, '2DCircle', 1, {'DataBloc': [0, 0, 0, 3, 0, 2*math.pi, 1.0], 'Sense': 1, 'ReportName': [25]}, {'Center': 3}), *more)


class Elements(unittest.TestCase):
    def test_the_plate_is_read_whole(self):
        ties = constraint(40, 'coincidence', [10, 14])+constraint(41, 'horizontal', [20, 4])+constraint(42, 'radius', [25], 3.0) \
            + constraint(43, 'tangency', [20, 21])+constraint(44, 'distance', [22, 20], 20.0)
        r = sketch(plate(more=ties), 'S')
        self.assertEqual(r['cannot'], [])
        self.assertTrue(all(r['complete'].values()))
        kinds = [e['type'] for e in r['entities']]
        self.assertEqual({k: kinds.count(k) for k in set(kinds)}, {'point': 7, 'line': 4, 'circle': 1, 'arc': 1})   # the 7th: a centre at O
        self.assertEqual([e['id'] for e in r['entities'] if e.get('construction')], ['l24'])
        arc = next(e for e in r['entities'] if e['type'] == 'arc')
        self.assertEqual((arc['p1'], arc['p2']), ('p11', 'p12'))      # turned round: the CAD program runs arcs against the clock
        self.assertEqual([c['type'] for c in r['constraints'] if not c.get('minted')],
                         ['coincident', 'horizontal', 'radius', 'tangent', 'parallel', 'distance'])

    def test_outlines_nest_and_run_against_the_clock(self):
        o = outlines(plate(), 1)
        self.assertEqual([(len(l['elements']), l['depth'], l['sense']) for l in o['loops']], [(1, 1, 1), (4, 0, 1)])
        self.assertEqual(o['loops'][0]['within'], 1)
        self.assertEqual((o['open'], o['branch'], o['gap']), ([], [], 0.0))
        area = 40*20+math.pi*100/2
        self.assertAlmostEqual(o['loops'][1]['area'], area, delta=1)

    def test_a_gap_is_not_a_closed_outline(self):
        self.assertEqual(len(outlines(plate(last=0.0005), 1)['open']), 0)
        o = outlines(plate(last=0.01), 1)
        self.assertEqual((len(o['open']), len(o['loops'])), (1, 1))

    def test_an_end_point_beside_its_curve_is_reported(self):
        p = plate()
        p.rows[11].fields['DataBloc'] = [20.0, -9.9]
        self.assertTrue(any('off the curve' in c['why'] for c in sketch(p, 1)['changed']))

    def test_a_copy_has_the_numbers_of_its_model(self):
        p = base(point(10, 3, 4), row(11, '2DPoint', 1, {}, model=10))
        self.assertEqual([(e['x'], e['y']) for e in sketch(p, 1)['entities']], [(3, 4), (3, 4)])

    def test_marks(self):
        p = base(point(10, 3, 4, MngFlgs=b'\x80'), point(11, 0, 0), point(12, 0, 9), line(20, (0, 0), (0, 9), 11, 12, MngFlgs=b'\x01'))
        e = {x['id']: x for x in sketch(p, 1)['entities']}
        self.assertTrue(e['p10']['hole'] and e['l20']['axis'])
        self.assertEqual(outlines(p, 1)['loops']+outlines(p, 1)['open'], [])

    def test_what_has_no_word_is_named(self):
        ellipse = row(30, '2DEllipse', 1, {'DataBloc': [0, 0, 0, 9, 4, 0, 0, 1.0]}, {'Center': 3})
        frozen = row(31, '2DFrozenSpline', 1, {'DataBloc': [0, 7.5, 1.0]}, {'StartPoint': 10, 'EndPoint': 13})
        r = sketch(plate(more=[ellipse, frozen]+constraint(40, 'symmetry', [20, 22, 4])+constraint(42, 'tangency', [30, 20])), 1)
        self.assertEqual([c['serial'] for c in r['cannot']], [30, 31, 40, 42])
        self.assertEqual(r['complete'], dict(elements=False, constraints=False, everything=False, without_loss=False))
        self.assertEqual((r['cannot'][0]['r1'], r['cannot'][0]['sweep']), (9, 2*math.pi))

    def test_projected_elements_keep_their_source(self):
        held = row(51, 'R7Imported3DGeometry', 50, {'DataBloc': [0, 0, 1, 0, -5, 5, 1.0], 'DataType': 2, 'MngFlgs': b'\x5a'})
        trace = row(53, 'R7Imported3DGeometry', 52, {'DataBloc': [0, 2, 1, 0, -1e6, 1e6, 1.0], 'DataType': 2, 'MngFlgs': b'\x5a'})
        p = base(row(50, 'R7ProjectedGeometrySet', 1, {}, {'ImportedGeometry': 60, '_FtrList': [60, 51]}), held,
                 row(52, 'R7IntersectedGeometrySet', 1, {}, {'ImportedGeometry': 61, '_FtrList': [53]}), trace, row(60, 'FeatureFEDGE', 50),
                 row(61, 'GSMPlane', 99))
        r = sketch(p, 1)
        self.assertEqual([(w['operation'], w['source'], w['source_kind']) for w in r['from3d']],
                         [('project', 60, 'FeatureFEDGE'), ('intersect', 61, 'GSMPlane')])
        self.assertTrue(r['complete']['everything'] and not r['complete']['without_loss'])
        xy = {e['id']: (e['x'], e['y']) for e in r['entities'] if e['type'] == 'point'}
        self.assertTrue(all(abs(x) < 100 for x, _ in xy.values()))             # a trace gets ends near the drawing
        side = [('plane', [0, 1, 0], [0, 0, 0]), ('plane', [0, 0, 1], [0, 0, 25])]
        self.assertTrue(sketch197.on_source(p, 1, 51, side))
        self.assertFalse(sketch197.on_source(p, 1, 53, side))


class Spline(unittest.TestCase):
    P = [(0.0, 0.0), (9.0, 7.0), (20.0, 6.0), (26.0, -3.0), (41.0, 2.0)]

    def test_it_is_the_natural_spline_of_degree_five(self):
        u, d, s = jets(self.P)
        pieces = beziers(self.P)
        diff = lambda b: [tuple(y-x for x, y in zip(p, q)) for p, q in zip(b, b[1:])]
        size = max(abs(x) for p in self.P for x in p)
        last = None
        for i, b in enumerate(pieces):
            h, ends, k = u[i+1]-u[i], [], 1
            for order in range(1, 5):
                b = diff(b)
                k *= (6-order)/h
                ends.append([tuple(k*x for x in b[0]), tuple(k*x for x in b[-1])])
            if last:
                for order in range(4):
                    for x, y in zip(last[order][1], ends[order][0]):
                        self.assertAlmostEqual(x, y, delta=1e-9*size)
            for order, at in ((2, 0), (3, 0)) if i == 0 else ((2, 1), (3, 1)) if i == len(pieces)-1 else ():
                self.assertLess(max(map(abs, ends[order][at])), 1e-10*size)
            last = ends

    def test_a_cubic_through_the_same_points_is_refused(self):
        # Slopes of the natural cubic spline over the same lengths: near, and not what CATIA stores.
        u, n = sketch197.lengths(self.P), len(self.P)
        h = [b-a for a, b in zip(u, u[1:])]
        rows = [[0.0]*n for _ in range(n)]
        right = [[0.0, 0.0] for _ in range(n)]
        for i in range(n):
            for j, far in ((i-1, True), (i, False)):
                if 0 <= j < n-1:
                    rows[i][i] += 2/h[j]
                    rows[i][j if far else j+1] += 1/h[j]
                    for k in (0, 1):
                        right[i][k] += 3*(self.P[j+1][k]-self.P[j][k])/h[j]**2
        cubic = sketch197.solved(rows, right)
        worst = max(abs(a-b) for p, q in zip(cubic, jets(self.P)[1]) for a, b in zip(p, q))
        self.assertGreater(worst, 0.01)

    def test_scipy_agrees(self):
        try:
            import numpy as np
            from scipy.interpolate import make_interp_spline
        except ImportError:
            self.skipTest('no scipy')
        u, d, _ = jets(self.P)
        free = [(3, np.zeros(2)), (4, np.zeros(2))]
        b = make_interp_spline(u, np.array(self.P), k=5, bc_type=(free, free))
        self.assertLess(abs(b(u, 1)-np.array(d)).max(), 1e-12)

    def test_three_points_and_two(self):
        u, d, _ = jets([(0.0, 0.0), (10.0, 5.0), (20.0, 0.0)])
        self.assertAlmostEqual(d[1][1], 0, places=12)
        self.assertEqual(jets([(0.0, 0.0), (3.0, 4.0)])[1], [(0.6, 0.8)]*2)
        with self.assertRaises(ValueError):
            jets([(0.0, 0.0), (0.0, 0.0), (1.0, 0.0)])


class Chains(unittest.TestCase):
    def test_loops_open_chains_and_branches(self):
        a, b, c, d = (0, 0), (1, 0), (1, 1), (5, 5)
        loops, open_, branch, _ = chains({1: (a, b), 2: (c, b), 3: (c, a), 4: (d, (6, 5))})
        self.assertEqual((sorted(t for t, _ in loops[0]), open_, branch), ([1, 2, 3], [[(4, 1)]], []))
        self.assertEqual(chains({1: (a, b), 2: (b, c), 3: (c, a), 4: (a, d)})[2], [a])

    def test_crossing(self):
        square = [(0, 0), (10, 0), (10, 10), (0, 10)]
        self.assertTrue(sketch197.crossing(square, [(5, 5), (15, 5), (15, 15), (5, 15)]))
        self.assertFalse(sketch197.crossing(square, [(2, 2), (4, 2), (4, 4)]))
        self.assertFalse(sketch197.crossing(square, [(10, 0), (20, 0), (20, 10), (10, 10)]))


@unittest.skipUnless(shutil.which('node'), 'no node')
class InTheCadProgram(unittest.TestCase):
    """docs/cad/js reads the result with its own solver and its own outlines."""
    def test_it_finds_the_outlines_and_every_constraint_holds(self):
        ties = constraint(40, 'coincidence', [10, 14])+constraint(43, 'tangency', [20, 21])+constraint(44, 'distance', [22, 20], 20.0)
        good, wrong = plate(more=ties), plate(more=ties[:-1]+[row(1044, 'LENGTH', 44, value=21.0)])
        a, b, c = cad([sketch(good, 1), sketch(wrong, 1), sketch(plate(last=0.01), 1)])
        self.assertEqual((a['error'], a['bad'], a['off'], a['loops'], a['open'], a['branch']), (None, [], [], 2, 0, 0))
        self.assertEqual([i for i, _ in b['off']], ['k44b'])               # a dimension the drawing misses by 1 mm
        self.assertEqual((c['loops'], c['open']), (1, 1))

    def test_shipped_parts(self):
        for name in ('K5_7', 'K5_13'):
            part = Part.read(EXAMPLES/f'{name}.CATPart')
            made = [sketch(part, s) for s in part.sketches()]
            self.assertTrue(made)
            for s, r, a in zip(part.sketches(), made, cad(made)):
                self.assertTrue(r['complete']['elements'])
                # K5.7 holds its plate about the origin by equal distances, for which the solver has no word yet.
                self.assertEqual({c['constraint'] for c in r['cannot']}, {'equidistance'} if name == 'K5_7' and r['cannot'] else set())
                self.assertEqual((a['error'], a['bad'], a['off'], a['open'], a['branch']), (None, [], [], 0, 0))
                self.assertEqual(a['loops'], len(outlines(part, s)['loops']))


class Record(unittest.TestCase):
    def test_it_holds_counts_and_no_names(self):
        text = sketch197.RECORD.read_text(encoding='utf8')
        self.assertLess(len(text), 400_000)
        self.assertIsNone(re.search(r'CATPart|github|work/|[0-9a-f]{40}', text))
        held = json.loads(text)
        rules = held['rules']
        self.assertNotIn('2DLine | False', rules['start and end points'])
        self.assertEqual(rules['spline: last bound is the sum of the chords'].keys(), {'True'})
        for answers in (rules['taken from 3D'], held['completeness']['no word for']):
            for name, n in answers.items():
                self.assertTrue(n['producers'] >= 3 or name.startswith('rare'), name)


@unittest.skipUnless((corpus187.SPEC/'corpus.json').exists(), 'the public parts are not here')
class Corpus(unittest.TestCase):
    def test_a_sample(self):
        held = corpus187.parts(most=150_000)
        seen = closed = tight = 0
        for key in sorted(held)[::97]:
            try:
                part = Part(corpus187.spec(key))
            except sketch197.ERRORS:
                continue
            for s in part.sketches():
                r = sketch(part, s)
                o = outlines(part, s)
                tight += o['gap'] < 1e-6            # ends are joined up to 0.001 mm, and nearly all lie on each other
                named = {c['serial'] for c in r['cannot']} | set(r['native'].values())
                for t in part.owned.get(s, ()):        # nothing is dropped in silence
                    if part.kind(t) in sketch197.SHAPES or part.kind(t) == 'ConstraintDYS':
                        self.assertIn(t, named)
                seen += 1
                closed += bool(o['loops']) and not o['open']
        self.assertGreater(seen, 50)
        self.assertGreater(closed, seen/2)
        self.assertGreater(tight, .98*seen)


if __name__ == '__main__':
    unittest.main()
