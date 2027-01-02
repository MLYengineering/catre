"""H-248: curves of a sketch from what is stored of the sketch. By hand, and on shipped parts with the curve taken out of the rows."""
from importlib.util import find_spec
from math import cos, dist, pi, sin
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest import mock

from tools import drawn248, freeform216, sketch197

ROOT = Path(__file__).resolve().parents[1]


def quintic(at, a, b):
    """(degree 5, two knots, six poles) through place, direction and bend of a curve at both ends, as CATIA stores a piece."""
    h, e = b-a, 1e-4
    d = lambda t, s=1: tuple((x-y)/(2*e) for x, y in zip(at(t+e), at(t-e)))
    dd = lambda t: tuple((x-2*y+z)/e**2 for x, y, z in zip(at(t+e), at(t), at(t-e)))
    p, q, u, v, r, s = at(a), at(b), d(a), d(b), dd(a), dd(b)
    mix = lambda *w: tuple(sum(k*x[i] for k, x in w) for i in (0, 1))
    return [p, mix((1, p), (h/5, u)), mix((1, p), (2*h/5, u), (h*h/20, r)), mix((1, q), (-2*h/5, v), (h*h/20, s)), mix((1, q), (-h/5, v)), q]


def spline(at, a, b):
    flat = (a,)*6+(b,)*6
    return freeform216.Spline(1, 2, (a, b), (a, b), 0, 5, flat, tuple(quintic(at, a, b)))


def circle(x, y, r, start=0., way=1):
    return lambda t: (x+r*cos(start+way*t/r), y+r*sin(start+way*t/r))


def straight(p, q, a=0.):
    n = dist(p, q)
    return lambda t: tuple(x+(y-x)*(t-a)/n for x, y in zip(p, q))


class Shapes(unittest.TestCase):
    def test_a_piece_of_degree_5_is_the_line_or_arc_it_stands_for(self):
        kind, points = drawn248.shape(spline(straight((1, 2), (4, 6)), 0, 5), 0, 5)
        self.assertEqual((kind, [tuple(round(x, 9) for x in p) for p in points]), ('line', [(1, 2), (4, 6)]))
        for way in (1, -1):
            c = spline(circle(3, 4, 2, .5, way), 0, 3)
            off = max(abs(dist(c.at(3*i/50), (3, 4))-2) for i in range(51))
            self.assertGreater(off, 1e-5)                              # the piece itself is no circle
            kind, (a, m, b) = drawn248.shape(c, 0, 3)
            self.assertEqual(kind, 'arc')
            self.assertLess(max(abs(x-y) for x, y in zip(drawn248.centre(a, m, b), (3, 4))), 1e-6)
            self.assertLess(dist(m, circle(3, 4, 2, .5, way)(1.5)), 1e-4)

    def test_what_is_neither_stays_a_spline_with_few_points(self):
        wave = lambda t: (t, .5*sin(t))
        c = spline(wave, 0, 2)
        kind, points = drawn248.shape(c, 0, 2)
        self.assertEqual(kind, 'spline')
        self.assertLess(len(points), 20)
        again = sketch197.drawn('spline', points)
        self.assertLess(max(min(dist(p, c.at(i/500)) for i in range(1001)) for p in again), 2e-3)
        # A flat ellipse is no circle, though its ends and directions could be those of one.
        self.assertEqual(drawn248.shape(spline(lambda t: (3*cos(t), 2*sin(t)), 0, pi/2), 0, pi/2)[0], 'spline')

    def test_one_curve_of_several_edges(self):
        arcs = [(spline(circle(0, 0, 5), a, b), a, b) for a, b in ((0, 8), (8, 16), (16, 24), (24, 10*pi))]
        c = drawn248.curve(arcs)
        self.assertEqual(c.kind, 'circle')
        self.assertTrue(sketch197.whole(c.numbers))
        for x, y in zip(c.numbers[:4], (0, 0, 0, 5)):
            self.assertAlmostEqual(x, y, 6)
        part = drawn248.curve(arcs[:2])
        self.assertEqual((part.kind, sketch197.whole(part.numbers)), ('circle', False))
        self.assertLess(dist(sketch197.place('circle', part.numbers, part.numbers[-2]), circle(0, 0, 5)(16)), 1e-6)
        line = drawn248.curve([(spline(straight((0, 0), (4, 0)), 0, 4), 0, 4), (spline(straight((4, 0), (9, 0), 4), 4, 9), 4, 9)])
        self.assertEqual((line.kind, line.start, tuple(round(x, 9) for x in line.end)), ('line', (0, 0), (9, 0)))
        bent = drawn248.curve([(spline(straight((0, 0), (4, 0)), 0, 4), 0, 4), (spline(straight((4, 0), (4, 5), 4), 4, 9), 4, 9)])
        self.assertEqual(([k for k, _ in bent.pieces], bent.kind), (['line', 'line'], 'polyline'))


class Runs(unittest.TestCase):
    def setUp(self):
        corners, self.edges, at = [(0, 0), (4, 0), (4, 3), (0, 3)], [], 0.
        for p, q in zip(corners, corners[1:]+corners[:1]):
            n = dist(p, q)
            self.edges.append((spline(straight(p, q, at), at, at+n), at, at+n))
            at += n

    def asked(self, a, b, edges=None):
        edges = list(self.edges if edges is None else edges)
        found = drawn248.run(edges, a, b)
        return found and [round(lo, 6) for _, lo, _ in found], len(edges)

    def test_from_the_first_number_to_the_second(self):
        self.assertEqual(self.asked(0, 14), ([0, 4, 7, 11], 0))
        self.assertEqual(self.asked(4, 11), ([4, 7], 2))
        self.assertEqual(self.asked(4, 10), (None, 4))               # an edge is taken whole or not at all
        self.assertEqual(self.asked(0, 14, self.edges[:1]+self.edges[2:]), (None, 3))

    def test_a_closed_curve_counted_from_anywhere(self):
        for a in (2., 14., 16.):
            found, left = self.asked(a, a+14)
            self.assertEqual((sorted(found), left), ([0, 4, 7, 11], 0))
        self.assertEqual(self.asked(2, 15), (None, 4))

    def test_edges_that_do_not_meet_are_not_taken(self):
        c, lo, hi = self.edges[1]
        away = (spline(straight((4, .01), (4, 3.01), 4), 4, 7), lo, hi)
        self.assertEqual(self.asked(0, 14, [self.edges[0], away, *self.edges[2:]]), (None, 4))


class Short(unittest.TestCase):
    """The two forms of a spline whose integers take one byte, made by hand."""
    poles = [(0., 0.), (1., .5), (2., 0.), (3., 1.), (4., 0.), (5., 2.)]

    def read(self, data):
        return freeform216.curve(SimpleNamespace(tag=7, kind=0x21), 2, data)

    def test_the_last_parameter_in_front(self):
        flat = struct.pack('<2d', 10, 15)+b''.join(struct.pack('<2d', *p) for p in self.poles)
        for head in (b'\x1e'+struct.pack('<d', 4), b'\x1a\x05'+struct.pack('<d', 4)):
            c = self.read(head+bytes([5 << 2 | 1, 2 << 2 | 1, 12])+flat)
            self.assertEqual((c.span, c.degree, c.poles), ((10, 14), 5, tuple(self.poles)))
            self.assertEqual(c.at(10), self.poles[0])
        for bad in (head[:-8]+struct.pack('<d', 6), b'\x1b'+head[1:]):
            with self.assertRaises(ValueError):
                self.read(bad+bytes([5 << 2 | 1, 2 << 2 | 1, 12])+flat)

    def test_the_multiplicities_written_out(self):
        data = lambda one=1., many=b'\x09\x09': (b'\1\5\1\1\x09\1'+struct.pack('<2d', 10, 15)+many+struct.pack('<4d', 1, 2, 3, 4)
                                                 + b'\5\5'+struct.pack('<4d', 1, 4, one, 0)+b'\0\7')
        c = self.read(data())
        self.assertEqual((c.span, c.degree, c.at(12.5)), ((11, 14), 1, (2, 3)))
        for bad in (data(one=2.), data(many=b'\x09\x05'), data()[:-1]):
            with self.assertRaises(ValueError):
                self.read(bad)


class Axes(unittest.TestCase):
    def test_an_axis_of_the_part_is_an_edge_between_two_planes(self):
        """Both corners are stated on other curves. Where they lie says the curve in space of the edge, whose number is that of the line."""
        from tools import brep206, place198, trace224
        line, kinds = place198.Line((0., 0., 500000.), (0., 0., 1.)), {5: 0x24, 6: 0x18}
        ask = trace224.Traces.__new__(trace224.Traces)
        ask.book = SimpleNamespace(get=lambda t: SimpleNamespace(kind=kinds[t]))
        for first, want in (((-500000., 1), [(0, 0, 0), (0, 0, 1e6)]), ((-500000., 2), None), ((500000., 1), None)):
            stations = {5: first, 6: (0., 1)}, {5: (500000., 1), 6: (1e6, 1)}
            with self.subTest(first=first), mock.patch.object(brep206, 'edge', lambda book, e: SimpleNamespace(stations=stations)):
                if want:
                    self.assertEqual(ask._along(9, line), want)
                else:
                    with self.assertRaises(place198.Refused):
                        ask._along(9, line)


@unittest.skipUnless(find_spec('scipy'), 'the writer needs SciPy for its plate')
class Parts(unittest.TestCase):
    def test_a_curve_taken_out_of_the_rows_comes_back(self):
        """The circle and a side of the plate say only how long they are, as if they were taken from a face."""
        from catre import studio
        raw = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
        want, notes = studio.read(raw)
        self.assertEqual(notes, [])
        numbers = sketch197.Part.numbers
        for kind, long in (('2DCircle', 30*pi), ('2DLine', None)):
            seen = []

            def bare(part, s):
                v = numbers(part, s)
                if part.kind(s) == kind and v and len(v) == 7 and (not seen or s in seen):
                    seen.append(s)
                    return [0., long, 1.] if long else [v[-3], v[-2], 1.]
                return v
            with self.subTest(kind=kind), mock.patch.object(sketch197.Part, 'numbers', bare):
                got, notes = studio.read(raw)
                self.assertTrue(seen)
                self.assertEqual((notes, studio.agrees(studio.checked(want), studio.checked(got))), ([], []))
            with self.subTest(kind=kind, without='the stored sketch'), mock.patch.object(sketch197.Part, 'numbers', bare), \
                    mock.patch.object(drawn248, 'stored', side_effect=ValueError('no result')):
                self.assertRegex(studio.read(raw)[1][0], 'holds curves that are not read')


if __name__ == '__main__':
    unittest.main()
