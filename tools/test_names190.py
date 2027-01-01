"""H-190: names of faces and edges, on shipped parts and the record. Public parts only where they are present."""
import json
from pathlib import Path
import unittest
import zipfile

from tools import names190
from tools.names190 import Part, Refused, compare, chain, misplaced, parse, text

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads(names190.RECORD.read_text())
TABLE = RECORD['table']
PLATE = ROOT/'examples/native/K5_13.CATPart'
SESSION = ROOT/'examples/session2/catre_session2.zip'
INDEX = ROOT/'work/spec/corpus.json'


def target(row, name):
    return next(f['target'] for f in row['fields'] if f['name'] == name)


def value(row, name):
    return next(f['value'] for f in row['fields'] if f['name'] == name)


class Text(unittest.TestCase):
    def test_forms(self):
        for label, makers in ((b'2(E,2)', [7]), (b'2(E,0(E,17))', [7, 3]), (b'2(S(E,1)(E,1)(E,2))', [7, 7, 9]),
                              (b'2(E(E,0(E,5))(E,0(E,2)))', [20, 7, 3, 7, 3]), (b'2(E)', [4]),
                              (b'2(S(E,0(E,7))(E,0#3)(E,0(E,2)))', [7, 3, 7, 7, 3])):
            self.assertEqual(text(parse(label, makers)), (label, makers))

    def test_a_node_named_again_is_the_same_node(self):
        tree = parse(b'2(S(E,0(E,7))(E,0#3))', [7, 3, 9])
        self.assertIs(tree[3][3], tree[4][3])
        self.assertEqual(names190.heads(tree), [7, 9])

    def test_refused(self):
        for label, makers in ((b'2(E,0(E,1)', [1, 2]), (b'2(E,2)', [1, 2]), (b'2(E,0(E,1))', [1]), (b'1(E,2)', [1]),
                              (b'2(E,0#4)', [1]), (b'2(E,2)(E,1)', [1, 2]), (b'2(E,0#1)', [1])):
            with self.assertRaises(Refused):
                parse(label, makers)


class Plate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.part = Part.read(PLATE)
        cls.pad = next(s for s in cls.part.rows if cls.part.kind(s) == 'Pad')
        cls.pocket = next(s for s in cls.part.rows if cls.part.kind(s) == 'Pocket')

    def test_predicted_faces_are_those_of_the_history(self):
        for path in sorted((ROOT/'examples').glob('*/*.CATPart')):
            part = Part.read(path)
            for s in part.rows:
                if part.kind(s) in names190.PRISM and s in part.result_of and part.limit_types(s) == (0, 0):
                    with self.subTest(part=path.name, feature=s):
                        self.assertEqual(set(part.faces(s).values()), part.made_by(s))

    def test_edge_of_a_fillet(self):
        side, top = self.part.side(self.pad, 2), self.part.end(self.pad)
        for faces in ((side, top), (top, side)):             # the order asked in does not matter
            rows = self.part.name('fillet edge', *faces, inside=99)
            self.assertEqual([r['kind'] for r in rows], ['FeatureIntersectionEdge', 'FeatureREDGE', 'BrpIRedge', 'BrpRsur',
                                                         'ShortBrpLocation', 'BrpRsur', 'ShortBrpLocation'])
            self.assertEqual([value(rows[i], '_Label') for i in (4, 6)], [b'2(E,0(E,2))', b'2(E,2)'])
            self.assertEqual(target(rows[4], '_SpecList'), [self.pad, self.part.sketch_of(self.pad)])
            self.assertEqual([r['owner'] for r in rows], ['owner', '+0', '+1', '+2', '+3', '+2', '+5'])
            self.assertEqual(sorted(r['identifier'] for r in rows), list(range(1, 8)))
            self.assertEqual(target(rows[0], 'FirstOperand'), [self.pad])
            self.assertEqual(target(rows[1], 'Support'), (99, 'ResultIN'))
            self.assertEqual(value(rows[1], 'CurrentResolveScopeInfo'), self.part.result_of[self.part.last_solid()])

    def test_start_edge_has_its_cap_on_the_left(self):
        rows = self.part.name('chamfer', self.part.side(self.pad, 2), self.part.start(self.pad), inside=99)
        self.assertEqual([value(rows[i], '_Label') for i in (3, 5)], [b'2(E,1)', b'2(E,0(E,2))'])

    def test_edges_between_sides(self):
        ring = self.part.loops(self.pad)[1][0]
        numbers = {s: n for n, s in self.part.elements(self.part.sketch_of(self.pad)).items()}
        for before, after in zip(ring, ring[1:]+ring[:1]):
            a, b = (self.part.side(self.pad, numbers[s]) for s in (before, after))
            self.assertEqual(self.part.sides(a, b), (b, a))

    def test_face_for_a_sketch(self):
        rows = self.part.name('sketch', self.part.end(self.pad))
        self.assertEqual([r['kind'] for r in rows], ['FeatureFSUR', 'BrpRsur', 'ShortBrpLocation'])
        self.assertEqual(target(rows[0], 'Support'), self.pad)
        self.assertEqual(value(rows[0], 'CurrentResolveScopeInfo'), self.part.result_of[self.pad])
        self.assertEqual(len(value(rows[0], '_AlgorithmConfiguration')), 81)

    def test_support_of_faces_of_two_features(self):
        self.assertEqual(self.part.support([self.part.end(self.pad), self.part.start(self.pocket)]), (self.pocket, 'ResultOUT'))
        self.assertEqual(self.part.support([('S', None, None, self.part.end(self.pad), self.part.start(self.pocket))]), self.pad)

    def test_refused(self):
        end, start = self.part.end(self.pad), self.part.start(self.pad)
        ring = self.part.loops(self.pad)[1][0]
        number = {s: n for n, s in self.part.elements(self.part.sketch_of(self.pad)).items()}
        across = [self.part.side(self.pad, number[ring[i]]) for i in (0, 2)]
        for bad in (lambda: self.part.side(self.pad, 999),
                    lambda: self.part.name('fillet edge', end, self.part.side(self.pad, 2)),    # no dress-up given
                    lambda: self.part.name('chamfer', end, start, inside=99),                   # never meet
                    lambda: self.part.name('chamfer', *across, inside=99),                      # opposite sides
                    lambda: self.part.name('sketch', end, self.part.side(self.pad, 2)),         # an edge carries no sketch
                    lambda: self.part.name('holiday', end)):
            with self.assertRaises(Refused):
                bad()


@unittest.skipUnless(SESSION.exists(), 'the session package is not here')
class Places(unittest.TestCase):
    """A UserPattern over two of three points of its sketch 20. Made rows, in the form of the public ones."""

    @staticmethod
    def part(labels=(b'2(E,9)', b'2(E,7)')):
        def row(s, kind, owner=None, links=None, **fields):
            return dict(serial=s, kind=kind, fields=[dict(name=k, value=v) for k, v in fields.items()]), dict(owner=owner, links=links or {})
        rows = [row(20, 'PRTSketch'), row(30, 'Hole'), row(40, 'UserPattern', links=dict(ListSpec=[30, 20], VertexList=[50, 60]))]
        rows += [row(20+n, '2DPoint', 20, ReportName=[1, n]) for n in (7, 8, 9)]
        for s, label in zip((50, 60), labels):
            rows += [row(s, 'FeatureFVTX', 40, dict(Label=s+1)), row(s+1, 'BrpVertex', s, dict(_Support=s+2)),
                     row(s+2, 'ShortBrpLocation', s+1, dict(_SpecList=20), _Label=label)]
        return Part(rows)

    def test_the_named_points_in_the_order_of_the_pattern(self):
        self.assertEqual(self.part().places(40), [29, 27])

    def test_refused(self):
        with self.assertRaises(ValueError):
            self.part((b'2(E,5)', b'2(E,7)')).places(40)            # no such point
        with self.assertRaises(ValueError):
            self.part().places(30)


class TwoPads(unittest.TestCase):
    """The generated design with a second Pad on the top of the first, which failed in CATIA (H-151)."""
    @classmethod
    def setUpClass(cls):
        with zipfile.ZipFile(SESSION) as package:
            cls.part = Part.read(package.read(next(n for n in package.namelist() if n.endswith('E29_original.CATPart'))))
        cls.face = next(s for s in cls.part.rows if cls.part.kind(s) == 'FeatureFSUR')
        cls.pad = min(s for s in cls.part.rows if cls.part.kind(s) == 'Pad')

    def made(self, tree):
        return compare(self.part, chain(self.part, self.face), self.part.name('sketch', tree, table=TABLE))

    def test_its_rows_are_the_rows_catia_writes(self):
        self.assertEqual(self.made(self.part.end(self.pad)), [])

    def test_another_face_is_told(self):
        self.assertEqual(self.made(self.part.start(self.pad)), ['ShortBrpLocation: value of _Label'])
        self.assertIn('ShortBrpLocation: target of _SpecList', self.made(self.part.side(self.pad, 1)))

    def test_but_its_face_is_numbered_after_the_sketch(self):
        support = next(s for s in self.part.rows if self.part.link(s, 'GenerElts') == self.face)
        self.assertEqual(misplaced(self.part), [(support, self.face)])
        self.part.rows[self.face][0]['ident'], back = 1, self.part.rows[self.face][0]['ident']
        try:
            self.assertEqual(misplaced(self.part), [])
        finally:
            self.part.rows[self.face][0]['ident'] = back


class Record(unittest.TestCase):
    def test_what_the_note_says(self):
        for side in ('derived on', 'tested on'):
            c = RECORD[side]['checks']
            rows = lambda k: c.get(k, [0])[0]
            part = lambda k: rows(k+': True')/(rows(k+': True')+rows(k+': False'))
            self.assertGreater(part('text read and written again'), 0.99)
            self.assertGreater(part('name of a Pad or Pocket face in use, predicted'), 0.99)
            self.assertGreater(part('left and right of an edge of one Pad or Pocket, predicted'), 0.96)
            self.assertGreater(part('sketch on a face: identifier of the face below that of the support'), 0.999)
            self.assertGreater(part('faces of a Pad with two lengths, predicted set is the whole set'), 0.97)

    def test_nothing_private(self):
        found = (ROOT/'state/h190.json').read_text()
        for word in ('/home', 'github', 'CATPart', 'work/'):
            self.assertNotIn(word, found)


@unittest.skipUnless(INDEX.exists(), 'the public parts are not here')
class Public(unittest.TestCase):
    def test_a_sample_of_the_producers_the_table_was_not_learned_from(self):
        from tools import corpus187
        held = corpus187.parts({f'R{n}' for n in range(19, 35)}, most=150_000)
        jobs = [j for j in sorted(held.items()) if j[1]['producer'] % 2 == 0][::40]
        count, misses, read = names190.Count(), names190.Count(), 0
        for job in jobs:
            got = names190._load(job)
            if got:
                read += 1
                names190.survey(got[0], got[1], TABLE, count, misses)
        rows = lambda k: count.get(k, [0])[0]
        self.assertGreater(read, 20)
        good, bad = (rows(f'name of a Pad or Pocket face in use, predicted: {w}') for w in (True, False))
        self.assertGreater(good, 100)
        self.assertLess(bad, good/50)
        made = {w: rows(f'chain remade, Pad or Pocket: {w}') for w in ('exact', 'exact but for the order of fields or an older result', 'differs')}
        self.assertGreater((sum(made.values())-made['differs'])/sum(made.values()), 0.8)


if __name__ == '__main__':
    unittest.main()
