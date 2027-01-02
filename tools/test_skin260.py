"""H-260: the stored surface of a surface feature. The surfaces here are bodies made by this project with a face taken away.

    python3 -m unittest tools.test_skin260
"""
from dataclasses import replace
from math import dist, pi
from struct import pack
import unittest

from tools import body232, brep206, freeform216, older233, skin260
from tools.brep206 import BODY, SHELL, Open, refs
from tools.test_free249 import corner


def link(tag, to):
    """A reference from one record to another, as CGMGeom writes it."""
    n, way = (to-tag-1, 2) if to > tag else (tag-to, 0)
    return bytes([4*3 | way])+n.to_bytes(3, 'little')


def opened(made, without=(), mark=skin260.SKIN):
    """The book of a body with its outer shell hung on the group itself, and the tags of group and faces."""
    book, _ = body232.read(body232.write(made))
    records = dict(book.records)
    group, shell = (next(t for t, r in records.items() if r.kind == k) for k in (BODY, SHELL))
    faces, at = refs(records[shell])
    bits = int.from_bytes(records[shell].data[at:at+(len(faces)+11)//8], 'little') >> 4
    kept = [(f, bits >> k & 1) for k, f in enumerate(faces) if k not in without]
    word = mark | sum(b << 4+k for k, (_, b) in enumerate(kept))
    count = older233.count
    records[shell] = replace(records[shell], data=count(len(kept))+b''.join(link(shell, f) for f, _ in kept)+word.to_bytes((len(kept)+11)//8, 'little')+b'\xff\xff')
    records[group] = replace(records[group], data=count(1)+link(group, shell)+records[group].data[refs(records[group])[1]:])
    return replace(book, records=records), group, faces


class Skin(unittest.TestCase):
    def test_a_closed_one(self):
        made = corner()[0]
        whole = body232.read(body232.write(made))[1].integrate()
        book, group, faces = opened(made)
        got = skin260.of(book, group)
        self.assertEqual((got['free'], len(got['shells']), [f['tag'] for f in got['shells'][0]]), (0, 1, faces))
        self.assertAlmostEqual(got['area'], whole['area'], 6)

    def test_an_open_one_says_how_many_edges_are_free(self):
        made = corner()[0]
        rims = [sum(map(len, loops)) for _, loops in made.faces]
        full = skin260.of(*opened(made)[:2])
        for k in range(len(rims)):
            got = skin260.of(*opened(made, (k,))[:2])
            self.assertEqual((got['free'], len(got['shells'][0])), (rims[k], len(rims)-1))
            self.assertLess(got['area'], full['area'])

    def test_a_shell_of_a_volume_is_none(self):
        """The number in front of the sides: 1 a volume, 8 a cavity, 3 an open shell."""
        for mark in (1, 8, 0):
            with self.assertRaisesRegex(Open, 'no open shell'):
                skin260.of(*opened(corner()[0], mark=mark)[:2])
        book, _ = body232.read(body232.write(corner()[0]))
        with self.assertRaisesRegex(Open, 'no surface'):
            skin260.of(book, next(t for t, r in book.records.items() if r.kind == BODY))

    def test_a_face_twice(self):
        book, group, faces = opened(corner()[0])
        shell = next(t for t, r in book.records.items() if r.kind == SHELL)
        r = book.records[shell]
        book.records[shell] = replace(r, data=older233.count(2)+link(shell, faces[0])*2+b'\3\0\xff\xff')
        with self.assertRaisesRegex(Open, 'roster'):
            skin260.of(book, group)


class Older(unittest.TestCase):
    def test_the_number_of_an_open_shell_before_r21(self):
        """`0d` is 4*3+1, in the same place as `05` of a volume. Some write 3 as an i16."""
        flags = b'\1\0\xff\xff'
        for lead, want in ((b'\x05', 1), (b'\x03', 8), (b'\x0d', 3), (b'\3\0', 3), (b'\1\0', 1)):
            self.assertEqual(older233.shell_word(lead+flags, 0, 2)[0] & 15, want)


KNOTS, MANY = (0., 2., 5., 9.), (7, 4, 3, 7)
POLES = [(float(i), float(i*i % 7), float(-i % 5)) for i in range(14)]


def e5(first=1, last=3):
    """Class 16 as R19 writes it, in numbers of four bytes."""
    return (b'\x80'+pack('<5I', 6, 0, 0, 4, 0)+pack('<4d', *KNOTS)+pack('<4I', *MANY)+b'\0\0'+b''.join(pack('<3d', *p) for p in POLES)
            + pack('<2H', first, last)+pack('<4d', 0., 4., 1., 0.)+b'\0')


def b5():
    small = lambda n: bytes([4*n+1])
    return (b'\x80'+small(6)+b'\1\1'+small(4)+small(0)+pack('<4d', *KNOTS)+b''.join(map(small, MANY))+b'\1'+b''.join(pack('<3d', *p) for p in POLES)
            + small(1)+small(3)+pack('<4d', 0., 4., 1., 0.)+b'\0\7')


def curve(data):
    return freeform216.rail(brep206.Record(9, skin260.RAIL, 0, 0, 0, 0, older233.rail(data)))


class Curves(unittest.TestCase):
    def test_both_older_forms_are_one_curve(self):
        a, b = curve(e5()), curve(b5())
        self.assertEqual((a.degree, a.knots, a.flat, a.poles), (b.degree, b.knots, b.flat, b.poles))
        self.assertEqual((a.degree, a.poles), (6, tuple(POLES)))
        self.assertEqual(a.parameter(1.5, 2), 3.5)             # a station counts from the knot that its number names
        for short in (e5()[:-1], b5()[:-1], e5()+b'\0'):
            with self.assertRaises(Open):
                curve(short)

    def test_pieces_lie_on_the_curve(self):
        """Control points of the part between two parameters, against the curve itself."""
        from tools.sketch197 import along
        c = curve(e5())
        for lo, hi in ((0., 9.), (1., 7.5), (7.5, 1.), (2.5, 4.)):
            got = skin260.beziers(c, lo, hi)
            marks = sorted({lo, hi, *(k for k in KNOTS if min(lo, hi) < k < max(lo, hi))}, reverse=lo > hi)
            self.assertEqual([len(p) for p in got], [7]*(len(marks)-1))
            for p, a, b in zip(got, marks, marks[1:]):
                for t in (0., .2, .7, 1.):
                    self.assertLess(dist(along(p, t), c.at(a+(b-a)*t)), 1e-9)

    def test_a_curve_without_length(self):
        with self.assertRaisesRegex(Open, 'without length'):
            skin260.beziers(curve(e5()), 3., 3.)


class Instead(unittest.TestCase):
    """What the rows say goes first. What is stored comes where they say nothing."""
    def test_order(self):
        from tools.native212 import Refused

        class Doc:
            def skin(self, s):
                if s == 5:
                    return 'held'
                raise Open('nothing stored')

        def how(held):
            if held:
                return held
            raise Refused('not read')
        self.assertEqual(skin260.instead(Doc(), 5, lambda held: held or 'rows'), 'rows')
        self.assertEqual(skin260.instead(Doc(), 5, how), 'held')
        for doc, s in ((Doc(), 6), (Doc(), None), (object(), 5)):
            with self.assertRaisesRegex(Refused, 'not read'):
                skin260.instead(doc, s, how)
        with self.assertRaisesRegex(Refused, 'not read'):
            skin260.instead(Doc(), 5, how, 'curve')

    def test_an_outline_that_is_stored(self):
        from tools import wire224
        place, rings = wire224._ring([['arc', [5., 0., 2.], [0., 5., 2.], [-5., 0., 2.]], ['arc', [-5., 0., 2.], [0., -5., 2.], [5., 0., 2.]]])
        self.assertEqual((place['plane'], len(rings), [e[0] for e in rings[0]['edges']]), ('frame', 1, ['arc', 'arc']))
        for bad in ([['line', [0., 0., 0.], [1., 0., 0.]]], [['bezier', [0., 0., 0.], [1., 0., 0.], [0., 0., 0.]]]):
            with self.assertRaises(ValueError):
                wire224._ring(bad)


class Names(unittest.TestCase):
    def test_what_only_stands_around_a_name(self):
        inner = ('E', 90, '0', ('E', 73, '*2'))
        self.assertEqual(skin260.bare(('E', 94, None, ('E', 90, '0', ('E', 75, None, ('E', 73, '*2'))))), inner)
        self.assertEqual(skin260.bare(inner), inner)
        between = ('E', 58, None, ('E', 16, '*4'), ('E', 16, '*6'))      # the new face between two others keeps its maker
        self.assertEqual(skin260.bare(between), between)


if __name__ == '__main__':
    unittest.main()
