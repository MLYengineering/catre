"""Public controls for the left/right tests in H-250."""
from types import SimpleNamespace as NS
import unittest

from tools import sense250 as s


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


G = NS(dot=dot, cross=cross)
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)


class Controls(unittest.TestCase):
    def test_face_and_shell_signs(self):
        for face, member in [(1, 1), (-1, 1), (1, -1), (-1, -1)]:
            f = NS(sign=face, member=member)
            self.assertEqual(s.sense(f, NS(forward=True)), face*member)
            self.assertEqual(s.sense(f, NS(forward=False)), -face*member)

    def test_age_comes_from_links(self):
        links = {7: 8, 8: 99}
        part = NS(link=lambda f, key: links.get(f), maker=lambda f: f, solid=lambda f: f)
        self.assertEqual(s.order(part, 7, 99), (1, 0))
        self.assertEqual(s.order(part, 99, 7), (0, 1))
        self.assertIsNone(s.order(part, 7, 6))
        links[99] = 7
        with self.assertRaisesRegex(ValueError, 'history_cycle'):
            s.order(part, 7, 99)

    def test_rev_and_pocket(self):
        axes = [(Z, 1, 1), (Z, -1, -1)]
        answer = s.classify(G, Z, axes, (X, Y), (0, 1))
        self.assertEqual(answer['sketch'], 'both')
        self.assertEqual(answer['pull'], 'older')
        self.assertEqual(answer['pocket_corrected'], 'both')
        self.assertEqual(s.classify(G, Z, axes, (X, Y), (1, 0))['pull'], 'newer')
        self.assertEqual(s.classify(G, (0, 0, -1), axes, (X, Y), (0, 1))['sketch'], 'neither')
        self.assertNotIn('pull', s.classify(G, Z, axes, (X, Y), None))

    def test_cross_product(self):
        self.assertEqual(s.projection(dot, cross(X, Y), Z), 'positive')
        self.assertEqual(s.projection(dot, cross(Y, X), Z), 'negative')
        self.assertEqual(s.projection(dot, cross(X, Y), X), 'zero')
        self.assertEqual(s.projection(dot, cross(X, Y), None), 'unresolved')

    def test_material_direction(self):
        faces = ('E', 2, '0', ('E', 3, '1'))
        part = NS(elements=lambda _: {1: 11}, kind=lambda _: '2DLine',
                  value=lambda *_: [*X, *Y, 0, 0, 0], link=lambda *_: 4,
                  loops=lambda _: ({}, [[11, 12, 13]]),
                  _points=lambda e: [(0, 0), (1, 0)] if e == 11 else [(0, 1), (0, 0)])
        self.assertEqual(s.line_directions(part, faces), (X, (-1, 0, 0)))
        part.loops = lambda _: ({}, [[11]])
        self.assertEqual(s.line_directions(part, faces), (X, None))

    def test_wire_disambiguates(self):
        # Both faces have two common edges. The row of the pick selects just one.
        edges = {k: NS(tag=k) for k in (21, 22)}
        faces = [NS(tag=t, loops=[NS(uses=[NS(edge=i) for i in edges])]) for t in (11, 12)]
        solid = NS(edges=edges, shells={90: faces})
        x = NS(part=NS(value=lambda *_: 1, cell_name=lambda c: c, results_of={7: [4]}),
               past={'results': {1: {'cells': [2, 3]}}}, family='AB',
               tags={1: [(0, 10)], 2: [(0, 11)], 3: [(0, 12)], 4: [(0, 13)]},
               cgm=bytes([129, 142, 129, 150]),
               records={13: NS(payload=0, end=2), 14: NS(kind=0x5c, payload=2, end=4)})
        book = NS(records={10: None}, get=lambda *_: None)
        geo = NS(refs=lambda _: ([15], 0), BODY=0x5b)
        row = s.locate(x, book, geo, {15: solid}, 7, 2, 3)
        self.assertEqual(row[0].tag, 22)
        self.assertTrue(row[-1])
        x.cgm = bytes([129, 142, 129, 151])
        with self.assertRaisesRegex(ValueError, 'wire_mismatch'):
            s.locate(x, book, geo, {15: solid}, 7, 2, 3)


if __name__ == '__main__':
    unittest.main()
