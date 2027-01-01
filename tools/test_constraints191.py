"""H-191: the kinds, rows and freedom of sketch constraints, on shipped generated parts and the record."""
import json
import math
from pathlib import Path
from struct import pack
import unittest

from tools import constraints191 as c

ROOT = Path(__file__).resolve().parents[1]
K57, K513 = ROOT/'examples/native/K5_7.CATPart', ROOT/'examples/native/K5_13.CATPart'
K20 = ROOT/'examples/features/K20_positioned.CATPart'
FITS = 'the geometry fits the constraint'
MARK = 'the mark of `values`: E0 on a reference, F4 or E4 on a driving one'
SHOWN = 'a radius with CstAttr_Dimension 1 has Tolerance and Range, with 2 it has not'
ORDER = 'the solver lists the constraints of the sketch in the order of the sketch'


def spec(path):
    return c.specification(path.read_bytes())


def first(part, name):
    return next(s for s, r in part.rows.items() if r.get('number') == c.NUMBER[name])


def broken(part, rule):
    return c.check(part)[0][rule][2]


class Shipped(unittest.TestCase):
    """Parts a program of this repository wrote, next to the row CATIA writes most often."""
    def test_every_constraint_row_is_the_recipe(self):
        for path, rows in ((K57, 16), (K513, 5), (K20, 11)):
            part, seen = c.Part(spec(path)), 0
            for s, r in part.rows.items():
                if r['kind'] == 'ConstraintDYS':
                    self.assertEqual(c.shape(r['fields'], r['links']), c.wanted(c.KINDS[r['number']]), (path.name, s))
                    self.assertEqual([part.rows[t]['role'] for t in part.links(s, '_FtrList')], c.recipe(c.KINDS[r['number']])['owned'])
                    seen += 1
            self.assertEqual(seen, rows)

    def test_what_is_still_free(self):
        left = lambda path: [x['free'] for x in c.check(c.Part(spec(path)))[1].values()]
        self.assertEqual(left(K57), [0, 0])             # a dimensioned rectangle about the origin, twice
        self.assertEqual(left(K513), [8, 0])            # a rectangle of ties only, a circle named to the origin with a radius
        self.assertEqual(left(K20), [0, 0, 0, 4])       # the last is the section of a hole, which nothing constrains

    def test_the_centre_a_circle_names_holds_it(self):
        part = c.Part(spec(K513))
        circle = part.sketches[1]
        self.assertEqual(c.freedom(part, circle), (3, 3, 3))
        self.assertEqual(c.freedom(part, circle, ('centre',))[2], 1)

    def test_how_they_are_held(self):
        part = c.Part(spec(K57))
        for s in part.sketches:
            self.assertEqual(c.profile(part, s), 'rectangle')
            self.assertEqual(c.holds(part, s), '2 x equidistance (line, line, origin), 2 x horizontal (line, H), '
                                               '2 x length (line), 2 x vertical (line, V)')
        part = c.Part(spec(K513))
        self.assertEqual(c.holds(part, part.sketches[1]), 'centre named: origin, radius (circle)')

    def test_the_one_rule_they_leave(self):
        for path in (K57, K513, K20):
            rules = c.check(c.Part(spec(path)))[0]
            self.assertEqual({r for r, (good, asked, _) in rules.items() if good != asked}, set() if path == K57 else {SHOWN})


class Counterexamples(unittest.TestCase):
    """Parts that are wrong in one place. The check has to say so."""
    def setUp(self):
        self.spec = bytearray(spec(K57))
        self.part = c.Part(bytes(self.spec))

    def test_another_kind(self):
        """A horizontal called vertical keeps every link and byte but one."""
        s = first(self.part, 'horizontal')
        at = self.part.rows[s]['description_at'][0]+30
        self.assertEqual(self.spec[at], 0x31)
        self.assertEqual(broken(self.part, FITS), [])
        self.spec[at] = 0x28                # parallel: still true of a line and the H axis
        self.assertEqual(broken(c.Part(bytes(self.spec)), FITS), [])
        self.spec[at] = 0x2a                # perpendicular: not true
        self.assertEqual(broken(c.Part(bytes(self.spec)), FITS), [s])

    def test_a_length_that_is_not_there(self):
        self.assertEqual(self.spec.count(b'\xe6'+pack('<d', 60.)), 1)
        at = self.spec.index(b'\xe6'+pack('<d', 60.))
        self.spec[at+1:at+9] = pack('<d', 61.)
        bad = broken(c.Part(bytes(self.spec)), FITS)
        self.assertEqual([c.KINDS[self.part.rows[s]['number']] for s in bad], ['length'])

    def test_a_driving_dimension_marked_as_reference(self):
        from tools import rows187
        doc = rows187.Spec(bytes(self.spec))
        s = first(self.part, 'length')
        row = next(o for o, _, _, _ in map(doc.row, range(len(doc.spans))) if o.get('serial') == s)
        at = next(f['marker_at'] for f in row['fields'] if f['name'] == 'values')
        self.assertEqual(self.spec[at], 0xf4)
        self.spec[at] = 0xe0
        self.assertEqual(broken(c.Part(bytes(self.spec)), MARK), [s])

    def test_a_solver_that_lists_them_in_another_order(self):
        sketch = self.part.sketches[0]
        solver = self.part.links(sketch, 'SolveManager')[0]
        listed = self.part.rows[solver]['links']['Constraints']
        listed[0], listed[1] = listed[1], listed[0]
        self.assertEqual(broken(self.part, ORDER), [sketch])

    def test_an_unknown_catalogue_is_not_read(self):
        a, b = self.part.rows[first(self.part, 'horizontal')]['description_at']
        one = bytes(self.spec[a:b])
        self.assertEqual(c.kind_number(one), (0x31, 52))
        self.assertEqual(c.kind_number(one[:10]+b'\x65'+one[11:]), (None, None))
        long = bytes.fromhex('e53b000000110309dc64110000011e35dc47a100000001140000001200021009dc64110000011e35dc47a9'
                             '00000034000c0000000000000000000004a947dc3585')
        self.assertEqual(c.kind_number(long), (0x31, 65))
        second = bytes.fromhex('e53b0000001103b97f457600001bb04eca68e10000000314000000120002109df1c8a200002ce8586cd1af'
                               '00000031000c0000000000000000000004afd16c588e')
        self.assertEqual(c.KINDS[c.kind_number(second)[0]], 'equality')      # the same number, another catalogue


class Geometry(unittest.TestCase):
    def test_sectors_of_an_angle(self):
        line = lambda degrees: ('L', 0., 0., math.cos(math.radians(degrees)), math.sin(math.radians(degrees)), 0., 1.)
        for orientation, side, expected in ((0, 0, 30), (1, 1, 30), (1, 2, 330), (2, 1, 210), (2, 2, 150)):
            self.assertAlmostEqual(c.angle(line(10), line(40), orientation, side), expected)

    def test_each_kind_refuses_what_it_does_not_mean(self):
        flat, tilted = ('L', 0., 5., 1., 0., -4., 4.), ('L', 0., 0., .6, .8, 0., 10.)
        h = ('L', 0., 0., 1., 0.)
        bad = lambda *a: max(map(abs, c.residuals(*a))) > c.CLOSE
        self.assertFalse(bad('horizontal', [flat, h]))
        self.assertTrue(bad('horizontal', [tilted, h]))
        self.assertFalse(bad('midpoint', [('P', 0., 5.), flat]))
        self.assertTrue(bad('midpoint', [('P', 1., 5.), flat]))
        self.assertFalse(bad('coincidence', [('P', 1., 5.), flat]))
        self.assertFalse(bad('tangency', [('C', 2., 8., 3.), flat]))
        self.assertTrue(bad('tangency', [('C', 2., 9., 3.), flat]))
        self.assertFalse(bad('symmetry', [('P', -2., 1.), ('P', 2., 1.), ('L', 0., 0., 0., 1.)]))
        self.assertTrue(bad('equality', [flat, tilted]))
        self.assertIsNone(c.residuals('tangency', [('P', 0., 0.), flat]))

    def test_rank(self):
        self.assertEqual(c.rank([{0: 1., 1: 2.}, {0: 2., 1: 4.}, {1: 1., 2: 1.}]), 2)
        self.assertEqual(c.rank([]), 0)

    def test_grown(self):
        self.assertEqual(c.grown([1, 2, 3], [1, 3, 9]), (True, True))
        self.assertEqual(c.grown([1, 2, 3], [3, 1]), (False, False))
        self.assertEqual(c.grown([1, 2], [1, 9, 2]), (True, False))


class Record(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(c.RECORD.read_text(encoding='utf8'))

    def test_the_kinds_rest_on_geometry(self):
        for name, k in self.record['kinds'].items():
            g = k['geometry']
            if name != 'fixed':
                self.assertGreater(g['current fits'], 0, name)
                self.assertLessEqual(g.get('current off', 0), 22, name)
            self.assertLessEqual(sum(g.values()), k['rows'])
        self.assertFalse(self.record['catia_tested'])

    def test_freedom_against_the_mark_of_catia(self):
        f = self.record['freedom']
        self.assertEqual((f['3 | some left']['rows'], f['4 | none left']['rows'], f['4 | some left']['rows']), (211, 190, 2))
        self.assertNotIn('3 | none left', f)

    def test_nothing_of_the_corpus_is_named(self):
        text = c.RECORD.read_text(encoding='utf8')
        self.assertNotIn('CATPart', text)
        self.assertNotIn('/', text.replace('catre.constraints/1', ''))

    def test_a_sample_again(self):
        """Every part from R29 on, where the corpus is present."""
        try:
            from tools import corpus187
            held = {k: r for k, r in corpus187.parts().items() if int(r['release'][1:]) >= 29}
        except (OSError, ValueError):
            self.skipTest('the corpus is local')
        seen = {}
        for key in sorted(held):
            found = c._count(key)[1]
            for entry, n in (found or {}).items():
                if entry[0] == 'freedom':
                    seen[' | '.join(entry[1:])] = seen.get(' | '.join(entry[1:]), 0)+n
        for entry in ('3 | some left', '4 | none left', '4 | some left'):
            self.assertEqual(seen[entry], self.record['freedom'][entry]['rows'], entry)


if __name__ == '__main__':
    unittest.main()
