"""H-249. Spheres, spline patches and edges of any shape: bodies made here, whose numbers are worked out by hand.

    python3 -m unittest tools.test_free249
"""
import json
from math import cos, dist, pi, sin, sqrt, tan
import random
import struct
from types import SimpleNamespace
import unittest

from catre import studio
from tools import body232, brep206, display232, freeform216, free249, import247, judge232
from tools.body232 import Arc, Body, Edge, Open, cylinder, patch, plane, sphere
from tools.free249 import spline

UP = (0., 0., 1.)


def ringed(edges, *corners):
    """A loop over these corners, from edges {(from, to): Edge}."""
    return [[((a, b), True) if (a, b) in edges else ((b, a), False) for a, b in zip(corners, corners[1:]+corners[:1])]]


def corner(a=40., d=30., c=20., r=5.):
    """A box with one corner and the three edges at it rounded: a piece of a ball between three cylinders. And its volume."""
    x, y, z = m = a-r, d-r, c-r
    points = dict(o=(0., 0., 0.), x=(a, 0., 0.), y=(0., d, 0.), z=(0., 0., c), xa=(a, y, 0.), xb=(x, d, 0.), ya=(0., d, z), yb=(0., y, c), za=(x, 0., c), zb=(a, 0., z),
                  X=(a, y, z), Y=(x, d, z), Z=(x, y, c))
    edges = {(p, q): Edge(p, q, None) for p, q in ('o x,o y,o z,x xa,xb y,y ya,yb z,z za,zb x,xa X,xb Y,ya Y,yb Z,za Z,zb X'.split(',')[i].split() for i in range(15))}
    for (p, q), at, axis in ((('xa', 'xb'), (x, y, 0.), UP), (('ya', 'yb'), (0., y, z), (1., 0., 0.)), (('zb', 'za'), (x, 0., z), (0., -1., 0.)),
                             (('X', 'Y'), m, UP), (('Y', 'Z'), m, (1., 0., 0.)), (('Z', 'X'), m, (0., 1., 0.))):
        edges[p, q] = Edge(p, q, Arc(at, axis, r))
    faces = [(plane(points['o'], (0., 0., -1.)), 'o y xb xa x'), (plane(points['o'], (-1., 0., 0.)), 'o z yb ya y'), (plane(points['o'], (0., -1., 0.)), 'o x zb za z'),
             (plane(points['x'], (1., 0., 0.)), 'x xa X zb'), (plane(points['y'], (0., 1., 0.)), 'y ya Y xb'), (plane(points['z'], UP), 'z za Z yb'),
             (cylinder((x, y, 0.), UP, r, True), 'xa xb Y X'), (cylinder((0., y, z), (1., 0., 0.), r, True), 'ya yb Z Y'),
             (cylinder((x, 0., z), (0., 1., 0.), r, True), 'za zb X Z'), (sphere(m, UP, r, True), 'X Y Z')]
    return Body(points, edges, [(s, ringed(edges, *row.split())) for s, row in faces]), a*d*c-(1-pi/4)*r*r*(x+y+z)-r**3*(1-pi/6)


def capped(radius, low, ball, high):
    """A rod with a piece of a ball on it that reaches `high` above its end."""
    points = dict(a=(radius, 0., 0.), b=(-radius, 0., 0.), c=(radius, 0., low), d=(-radius, 0., low))
    edges = {(p, q): Edge(p, q, Arc((0., 0., z), UP, radius)) for p, q, z in (('a', 'b', 0.), ('b', 'a', 0.), ('c', 'd', low), ('d', 'c', low))}
    edges |= {('a', 'c'): Edge('a', 'c', None), ('b', 'd'): Edge('b', 'd', None)}
    wall = cylinder((0., 0., 0.), UP, radius, True)
    faces = [(plane((0., 0., 0.), (0., 0., -1.)), [[(('b', 'a'), False), (('a', 'b'), False)]]),
             (wall, [[(('a', 'b'), True), (('b', 'd'), True), (('c', 'd'), False), (('a', 'c'), False)]]),
             (wall, [[(('b', 'a'), True), (('a', 'c'), True), (('d', 'c'), False), (('b', 'd'), False)]]),
             (sphere((0., 0., low+high-ball), UP, ball, True), [[(('c', 'd'), True), (('d', 'c'), True)]])]
    return Body(points, edges, faces), pi*radius**2*low+pi*high**2*(3*ball-high)/3


def dome(radius=10., low=15.):
    return capped(radius, low, radius, radius)


def lens(ball=30., high=4.):
    """The axis of its ball ends within the face, so the writer has to take another one."""
    return capped(sqrt(2*ball*high-high*high), 5., ball, high)


def hill(w=40., d=30., c=10., high=3., rim=2., parts=False):
    """A block under a patch of degree 2 and 2. Two of its rims are parabolas if `rim`. parts: knots from 0 to 5 with one in the middle."""
    net = [[(w*i/2, d*j/2, c+(4*high if i == j == 1 else 2*rim if i == 1 else 0.)) for j in range(3)] for i in range(3)]
    points = {(h, i): (w*(i in (1, 2)), d*(i in (2, 3)), 0. if h == 'low' else c) for h in ('low', 'high') for i in range(4)}
    edges = {(p, q): Edge(p, q, None) for i in range(4) for p, q in ((('low', i), ('low', (i+1) % 4)), (('low', i), ('high', i)), (('high', i), ('high', (i+1) % 4)))}
    if rim:
        for i, j in ((0, 0), (2, 2)):
            e = ('high', i), ('high', i+1)
            edges[e] = edges[e]._replace(arc=spline(2, (0., 1.), (3, 3), [net[k][j] for k in ((0, 1, 2) if j == 0 else (2, 1, 0))]))
    sides = (0., -1., 0.), (1., 0., 0.), (0., 1., 0.), (-1., 0., 0.)
    faces = [(plane((0., 0., 0.), (0., 0., -1.)), ringed(edges, *(('low', i) for i in (3, 2, 1, 0))))]
    faces += [(plane(points['low', i], n), ringed(edges, ('low', i), ('low', (i+1) % 4), ('high', (i+1) % 4), ('high', i))) for i, n in enumerate(sides)]
    top = patch((2, 2), ((0., 1.), (0., 1.)), ((3, 3), (3, 3)), net)
    if parts:                                   # the same surface with a knot that is in it twice, as a kernel writes it
        half = lambda p, q: tuple((x+y)/2 for x, y in zip(p, q))
        rows = []
        for a, b, e in zip(*net):
            rows.append((a, half(a, b), half(half(a, b), half(b, e)), half(b, e), e))
        top = patch((2, 2), ((0., 2.5, 5.), (0., 1.)), ((3, 2, 3), (3, 3)), list(zip(*rows)))
    faces.append((top, ringed(edges, *(('high', i) for i in range(4)))))
    return Body(points, edges, faces), w*d*sum(p[2] for row in net for p in row)/9


def slanted(radius=10., low=20., lean=.4):
    """A rod that is cut askew. Its upper rim is half an ellipse twice, given as splines of degree 5."""
    rise = tan(lean)
    at = lambda t: (radius*cos(t), radius*sin(t), low+rise*radius*cos(t))
    points = dict(a=(radius, 0., 0.), b=(-radius, 0., 0.), c=at(0.), d=at(pi))
    edges = {(p, q): Edge(p, q, Arc((0., 0., 0.), UP, radius)) for p, q in (('a', 'b'), ('b', 'a'))}
    for p, q, t in (('c', 'd', 0.), ('d', 'c', pi)):
        knots, poles = free249.quintic(at, [t, t+pi], 1e-8)
        edges[p, q] = Edge(p, q, spline(5, knots, [6, *[3]*(len(knots)-2), 6], poles))
    edges |= {('a', 'c'): Edge('a', 'c', None), ('b', 'd'): Edge('b', 'd', None)}
    wall = cylinder((0., 0., 0.), UP, radius, True)
    faces = [(plane((0., 0., 0.), (0., 0., -1.)), [[(('b', 'a'), False), (('a', 'b'), False)]]),
             (wall, [[(('a', 'b'), True), (('b', 'd'), True), (('c', 'd'), False), (('a', 'c'), False)]]),
             (wall, [[(('b', 'a'), True), (('a', 'c'), True), (('d', 'c'), False), (('b', 'd'), False)]]),
             (plane((0., 0., low), (-rise, 0., 1.)), [[(('c', 'd'), True), (('d', 'c'), True)]])]
    return Body(points, edges, faces), pi*radius**2*low


def quarter(radius=10., high=12.):
    """A quarter of a rod, whose wall is given as a patch with weights."""
    points = dict(o=(0., 0., 0.), a=(radius, 0., 0.), b=(0., radius, 0.), O=(0., 0., high), A=(radius, 0., high), B=(0., radius, high))
    edges = {(p, q): Edge(p, q, None) for p, q in ('oa', 'bo', 'OA', 'BO', 'oO', 'aA', 'bB')}
    edges |= {(p, q): Edge(p, q, Arc((0., 0., z), UP, radius)) for p, q, z in (('a', 'b', 0.), ('A', 'B', high))}
    w = sqrt(.5)
    wall = patch((2, 1), ((0., 1.), (0., 1.)), ((3, 3), (2, 2)), [[(x, y, z) for z in (0., high)] for x, y in ((radius, 0.), (radius, radius), (0., radius))], [(1., 1.), (w, w), (1., 1.)])
    faces = [(plane((0., 0., 0.), (0., 0., -1.)), ringed(edges, *'oba')), (plane((0., 0., high), UP), ringed(edges, *'OAB')),
             (plane((0., 0., 0.), (0., -1., 0.)), ringed(edges, *'oaAO')), (plane((0., 0., 0.), (-1., 0., 0.)), ringed(edges, *'oOBb')), (wall, ringed(edges, *'abBA'))]
    return Body(points, edges, faces), pi*radius**2*high/4


def tipped(radius=10., high=12.):
    """A quarter of a cone, whose wall is a patch with one side that is its tip."""
    points = dict(o=(0., 0., 0.), a=(radius, 0., 0.), b=(0., radius, 0.), t=(0., 0., high))
    edges = {(p, q): Edge(p, q, None) for p, q in ('oa', 'bo', 'ot', 'at', 'bt')} | {('a', 'b'): Edge('a', 'b', Arc((0., 0., 0.), UP, radius))}
    w = sqrt(.5)
    wall = patch((2, 1), ((0., 1.), (0., 1.)), ((3, 3), (2, 2)), [[(x, y, 0.), (0., 0., high)] for x, y in ((radius, 0.), (radius, radius), (0., radius))], [(1., 1.), (w, w), (1., 1.)])
    faces = [(plane((0., 0., 0.), (0., 0., -1.)), ringed(edges, *'oba')), (plane((0., 0., 0.), (0., -1., 0.)), ringed(edges, *'oat')),
             (plane((0., 0., 0.), (-1., 0., 0.)), ringed(edges, *'otb')), (wall, ringed(edges, *'abt'))]
    return Body(points, edges, faces), pi*radius**2*high/12


MADE = dict(corner=corner, dome=dome, lens=lens, hill=hill, flat_hill=lambda: hill(rim=0.), parted=lambda: hill(parts=True), slanted=slanted, quarter=quarter, tipped=tipped)
classes = lambda book: {k: sum(r.kind == k for r in book.records.values()) for k in (0x20, 0x23, 0x25, 0x2a, 0x34)}


class Written(unittest.TestCase):
    def test_numbers_worked_out_by_hand(self):
        for name, make in MADE.items():
            with self.subTest(name):
                body, volume = make()
                book, h = body232.read(body232.write(body))
                self.assertEqual(body232.findings(h, book), [])
                self.assertLess(abs(h.integrate()['volume']/volume-1), 1e-8)
                self.assertEqual(body232.boxes(book, h, close=True), [])

    def test_area_and_centroid(self):
        r, low = 10., 15.
        _, h = body232.read(body232.write(dome(r, low)[0]))
        got = h.integrate()
        self.assertAlmostEqual(got['area'], pi*r*r+2*pi*r*low+2*pi*r*r, 9)
        rod, ball = pi*r*r*low, 2/3*pi*r**3
        self.assertAlmostEqual(got['centroid'][2], (rod*low/2+ball*(low+3*r/8))/(rod+ball), 9)

    def test_a_reader_of_its_own(self):
        """tools.judge232 shares no code with the writer. It follows the same surfaces and curves and adds up the volume itself."""
        for name, make in MADE.items():
            with self.subTest(name):
                body, volume = make()
                found = judge232.judge(judge232.geometry(import247.write(body)))
                self.assertEqual((found.bad, found.leads, dict(found.unread)), ([], [], {}))
                self.assertEqual(len(found.volumes), 1)
                self.assertLess(abs(found.volumes[0]/volume-1), 1e-6)

    def test_the_forms_that_natives_use(self):
        count = lambda make: classes(body232.read(body232.write(make()[0]))[0])
        # All edges of a round corner and of a dome run along circles of the ball.
        self.assertEqual(count(corner), {0x20: 0, 0x23: 0, 0x25: 0, 0x2a: 1, 0x34: 0})
        self.assertEqual(count(dome)[0x20], 0)
        # An edge askew on both faces: two quintics and one 23. Beside a line: one quintic and a 25.
        self.assertEqual(count(slanted), {0x20: 4, 0x23: 2, 0x25: 0, 0x2a: 0, 0x34: 0})
        self.assertEqual(count(hill), {0x20: 2, 0x23: 0, 0x25: 2, 0x2a: 0, 0x34: 1})

    def test_both_curves_have_one_parameter(self):
        for make in (slanted, hill, lens):
            book, h = body232.read(body232.write(make()[0]))
            ties = [brep206.relation(book, t) for t, r in book.records.items() if r.kind in (0x23, 0x25)]
            self.assertTrue(ties)
            for t in ties:
                self.assertEqual((t.form, t.k, t.shift), (3, 1., 0.))
                self.assertEqual(book.get(t.first).kind, 0x20)
                self.assertLess(t.slack, 2e-6)
            for e in h.solid.edges.values():
                self.assertIsNot(brep206.leading(book, e), False)

    def test_the_bytes_of_a_patch(self):
        """Degree, knots, poles and what stands behind them, against a reader and the lengths that natives have."""
        for make, weighed in ((hill, False), (quarter, True)):
            book, h = body232.read(body232.write(make()[0]))
            r, = (r for r in book.records.values() if r.kind == 0x34)
            s = freeform216.patch(0, r.data, ())
            n = len(s.poles)*len(s.poles[0])
            tail = r.data[-152:]
            self.assertEqual(len(r.data), sum(9+8*len(k)+1 for k in s.knots)+2+n*(32 if weighed else 24)+152)
            self.assertEqual(struct.unpack_from('<4H', tail), (1, 1, 1, 1))
            ends = struct.unpack_from('<8d', tail, 8)
            self.assertEqual(ends, (0., s.knots[0][1], 0., s.knots[1][1], 1., 0., 1., 0.))
            self.assertEqual(tail[72:], bytes(76)+b'\xfe\xff\xfe\xff')

    def test_a_chart_is_in_mm(self):
        """Knots from 0 to 1 over 40 mm are stretched, so that one of the chart is about one of space."""
        body, _ = hill()
        _, h = body232.read(body232.write(body))
        s = next(s for s in h.surfaces.values() if s.kind == 0x34)
        self.assertTrue(40 < s.domain[1] < 42 and 30 < s.domain[3] < 32)
        stretched = patch((2, 2), ((0., 40.), (0., 30.)), ((3, 3), (3, 3)), body.faces[-1][0].net.poles)
        self.assertEqual(free249.patch(stretched.net).domain, (0., 40., 0., 30.))

    def test_a_chart_that_starts_elsewhere(self):
        """A line along u or v of a patch whose knots do not begin at 0 keeps its distance from there."""
        for make in (quarter, tipped, hill):
            body = make()[0]
            want = body232.read(body232.write(body))[1].integrate()
            shifted = [(s._replace(net=s.net._replace(knots=tuple(tuple(k+far for k in row) for row, far in zip(s.net.knots, (3., 55.))))) if s.kind == 'patch' else s, loops) for s, loops in body.faces]
            book, h = body232.read(body232.write(body._replace(faces=shifted)))
            self.assertEqual(body232.findings(h, book), [])
            got = h.integrate()
            self.assertAlmostEqual(got['volume']/want['volume'], 1, 7)
            self.assertAlmostEqual(got['area']/want['area'], 1, 7)

    def test_a_line_whose_parameter_starts_elsewhere(self):
        """The short forms of a line say where it lies and from where to where, and its parameter is the coordinate. One public solid had a
        line from 55.4 on with a parameter from 0 on. Written short it lay 55.4 mm beside its face."""
        for a, b, lo, hi, size in (((2., 0.), (0., 1.), 1., 4., 26), ((2., 55.), (0., 1.), 0., 4., 50), ((0., 2.), (1., 0.), 1., 4., 26), ((55., 2.), (1., 0.), 0., 4., 50), ((1., 2.), (.6, .8), 0., 4., 50)):
            kept = []
            body232._curve(SimpleNamespace(add=lambda name, kind, names, data, last: kept.append(data)), 'c', 's', brep206.Pcurve(0, brep206.LINE, 0, a, b), lo, hi)
            self.assertEqual(len(kept[0]), size)
            book = brep206.Book({2: brep206.Record(2, brep206.LINE, 0, 0, 0, 0, bytes([5])+kept[0])}, 0, 0, 0, [])
            c = brep206.pcurve(book, 2)
            for t in (lo, hi):
                self.assertEqual(c.at(t), (a[0]+t*b[0], a[1]+t*b[1]))

    def test_plain_data_again(self):
        for name, make in MADE.items():
            with self.subTest(name):
                _, h = body232.read(body232.write(make()[0]))
                body = body232.neutral(h)
                book, again = body232.read(body232.write(body))
                off = body232.same(h, again)
                self.assertTrue(off['volume'] < 1e-9 and off['area'] < 1e-9 and off['centroid_mm'] < 1e-6, off)
                for s, t in zip(h.surfaces.values(), again.surfaces.values()):
                    if s.kind == 0x34:
                        self.assertEqual((s.degree, s.flat), (t.degree, t.flat))
                        self.assertLess(max(dist(p, q) for a, b in zip(s.poles, t.poles) for p, q in zip(a, b)), 1e-12)

    def test_the_same_call_gives_the_same_bytes(self):
        self.assertEqual(import247.write(lens()[0]), import247.write(lens()[0]))

    def test_where_the_body_stands(self):
        """Turned in space and far from the origin."""
        c, s, a, b = cos(.3), sin(.3), cos(1.1), sin(1.1)
        turn = lambda p: (c*p[0]-s*p[1], a*(s*p[0]+c*p[1])-b*p[2], b*(s*p[0]+c*p[1])+a*p[2])
        move = lambda p: tuple(x+y for x, y in zip(turn(p), (1200., -3400., 560.)))

        def bow(q):
            if isinstance(q, Arc):
                return Arc(move(q.centre), body232.unit(turn(q.axis), ''), q.radius)
            return q and q._replace(poles=tuple(map(move, q.poles)))
        for make in (corner, lens, hill, slanted):
            body, volume = make()
            faces = [(f._replace(at=move(f.at), axis=body232.unit(turn(f.axis), ''), net=f.net and f.net._replace(poles=tuple(tuple(map(move, r)) for r in f.net.poles))), q) for f, q in body.faces]
            moved = Body({k: move(p) for k, p in body.points.items()}, {k: e._replace(arc=bow(e.arc)) for k, e in body.edges.items()}, faces)
            book, h = body232.read(body232.write(moved))
            self.assertEqual(body232.findings(h, book), [])
            self.assertLess(abs(h.integrate()['volume']/volume-1), 1e-7)


class Smooth(unittest.TestCase):
    """Patches that CATIA was never seen to write, replaced by one of degree 5 with two derivatives everywhere."""
    def near(self, net, body=None):
        given = free249.Spline(*patch(*net).net)
        flats = tuple(free249.flat(p, k, m, n, '') for p, k, m, n in zip(given.degree, given.knots, given.many, (len(given.poles), len(given.poles[0]))))
        poles = tuple(free249.homogeneous(r, w, '') for r, w in zip(given.poles, given.weights or [None]*len(given.poles)))
        raw = freeform216.Patch(0, given.degree, flats, poles, (given.knots[0][0], given.knots[0][-1], given.knots[1][0], given.knots[1][-1]), given.knots)
        made, dice, grid = free249.patch(given), random.Random(5), []
        for _ in range(25):
            p = made.at(*(a+dice.random()*(b-a) for a, b in (made.domain[:2], made.domain[2:])))
            self.assertLess(dist(raw.at(*free249.nearest(raw, p, grid, raw.domain)), p), 1e-6)
        for degree, row in zip(made.degree, made.flat):
            self.assertLessEqual(degree, 5)
            self.assertTrue(all(degree-row.count(k) >= 2 for k in set(row[degree+1:-degree-1])))
        return made

    def test_a_profile_that_was_turned(self):
        """Four arcs of degree 2 in a row. Along the profile nothing changes."""
        h, rows, weights = pi/8, [], []
        for i in range(9):
            c = 1 if i % 2 == 0 else cos(h)
            rows.append([(r/c*cos(i*h), r/c*sin(i*h), z) for r, z in ((20., 0.), (24., 10.), (18., 20.))])
            weights.append([c]*3)
        made = self.near(((2, 2), ([2*i*h for i in range(5)], (0., 1.)), ((3, 2, 2, 2, 3), (3, 3)), rows, weights))
        self.assertEqual(made.degree, (5, 2))
        self.assertEqual(len(made.knots[1]), 2)

    def test_a_high_degree(self):
        net = [[(5.*i, 6.*j, 3*sin(i)*cos(j)) for j in range(4)] for i in range(9)]
        self.assertEqual(self.near(((8, 3), ((0., 1.), (0., 1.)), ((9, 9), (4, 4)), net)).degree, (5, 3))
        weights = [[1+.2*(i*j % 3) for j in range(4)] for i in range(9)]
        self.assertEqual(self.near(((8, 3), ((0., 1.), (0., 1.)), ((9, 9), (4, 4)), net, weights)).degree, (5, 5))

    def test_a_crease(self):
        net = [[(float(i), float(j), float(i == 2)) for j in range(2)] for i in range(5)]
        with self.assertRaisesRegex(Open, 'crease'):
            free249.patch(patch((2, 1), ((0., 1., 2.), (0., 1.)), ((3, 2, 3), (2, 2)), net).net)

    def test_a_curve_through_numbers(self):
        knots, poles = free249.quintic(lambda t: (cos(t), sin(t), t/3), [0., 6.], 1e-9)
        flat = free249.flat(5, knots, [6, *[3]*(len(knots)-2), 6], len(poles), '')
        for k in range(61):
            i, row, _ = freeform216.Patch.basis(flat, 5, k/10)
            p = [sum(w*poles[i+j][c] for j, w in enumerate(row)) for c in range(3)]
            self.assertLess(dist(p, (cos(k/10), sin(k/10), k/30)), 2e-9)


class WholePart(unittest.TestCase):
    def test_no_reader_finds_anything(self):
        for name, make in MADE.items():
            with self.subTest(name):
                raw = import247.write(make()[0], name)
                self.assertEqual({k: v for k, v in import247.check(raw).items() if v}, {})

    def test_the_mesh(self):
        for name, make in MADE.items():
            with self.subTest(name):
                body, volume = make()
                mesh = import247.meshed(body)
                got, bare = display232.volume(mesh)
                self.assertEqual(bare, 0)
                self.assertFalse(import247.turned(mesh, body))
                self.assertTrue(.985 < got/volume < 1.001, got/volume)

    def test_an_edge_that_looks_like_a_face(self):
        """Tags of edges on free curves are as long as those of faces. What runs on to the end of the block is right."""
        for make in (slanted, hill):
            body, _ = make()
            made = body232.write(body)
            streams = display232.write([(import247.meshed(body), made, (1, 2, 3))])
            x = display232.decode_reps(streams['reps'])
            self.assertEqual((len(x['faces']), len(x['edges']), len(x['corners'])), (len(body.faces), len(body.edges), len(body.points)))

    def test_a_small_ball(self):
        body, volume = corner(4., 3., 2., .3)
        self.assertEqual({k: v for k, v in import247.check(import247.write(body)).items() if v}, {})

    def test_what_the_program_sends(self):
        """The form of docs/cad/js/neutral.js, through JSON and catre.studio, and back as the program reads a stored solid."""
        for make in (corner, hill, slanted, quarter):
            body, volume = make()
            points, edges = ({name: i for i, name in enumerate(q, 1)} for q in (body.points, body.edges))

            def way(q):
                return q and (dict(centre=q.centre, axis=q.axis, radius=q.radius) if isinstance(q, Arc) else dict(degree=q.degree, knots=q.knots, many=q.many, poles=q.poles))

            def surface(s):
                if s.kind != 'patch':
                    return {k: getattr(s, k) for k in ('kind', 'at', 'axis', 'radius', 'minor', 'angle', 'outside')}
                return dict(kind='patch', degree=s.net.degree, knots=s.net.knots, many=s.net.many, poles=s.net.poles, outside=s.outside, **({'weights': s.net.weights} if s.net.weights else {}))
            size = body232.read(body232.write(body))[1].integrate()
            data = json.loads(json.dumps(dict(points={points[k]: p for k, p in body.points.items()}, edges={edges[k]: [points[e.start], points[e.end], way(e.arc)] for k, e in body.edges.items()},
                                              faces=[[surface(s), [[[edges[e], w] for e, w in ring] for ring in loops]] for s, loops in body.faces],
                                              volume=volume, area=size['area'], centre=size['centroid'])))
            raw, report = studio.one_solid(data, 'T')
            self.assertEqual(report['faces'], len(body.faces))
            kept = studio.solid(raw)
            self.assertLess(abs(kept['volume']/volume-1), 1e-7)


class Refused(unittest.TestCase):
    def refuse(self, body, why):
        with self.assertRaises(Open) as stop:
            body232.write(body)
        self.assertIn(why, str(stop.exception))

    def change(self, make, i, **more):
        body, _ = make()
        faces = list(body.faces)
        faces[i] = faces[i][0]._replace(**more), faces[i][1]
        return body._replace(faces=faces)

    def test_surfaces_that_do_not_fit(self):
        self.refuse(self.change(corner, 9, radius=5.01), 'does not lie on both its faces')
        self.refuse(self.change(corner, 9, at=(35., 25., 15.01)), 'does not lie on both its faces')
        self.refuse(self.change(corner, 9, outside=False), 'do not run as its side says')
        self.refuse(self.change(hill, 5, outside=False), 'do not run as its side says')
        body, _ = hill()
        net = body.faces[5][0].net
        lifted = [list(r) for r in net.poles]
        lifted[1][0] = (20., 0., 14.1)
        self.refuse(self.change(hill, 5, net=net._replace(poles=tuple(map(tuple, lifted)))), 'does not lie on both its faces')

    def test_numbers_of_a_patch(self):
        net = hill()[0].faces[5][0].net
        for why, more in (('the knots ask for', dict(many=((3, 2), (3, 3)))), ('knots of a patch', dict(knots=((1., 0.), (0., 1.)))), ('degree of a patch', dict(degree=(0, 2))),
                          ('poles of a patch', dict(weights=((1., 1.),)*3)), ('poles of a patch', dict(weights=((0., 1., 1.),)*3)),
                          ('not full at its ends', dict(degree=(1, 2), knots=((0., 1., 2., 3., 4.), (0., 1.)), many=((1,)*5, (3, 3))))):
            with self.subTest(why):
                self.refuse(self.change(hill, 5, net=net._replace(**more)), why)

    def test_edges(self):
        body, _ = hill()
        e = ('high', 0), ('high', 1)

        def bent(**more):
            return body._replace(edges=body.edges | {e: body.edges[e]._replace(arc=body.edges[e].arc._replace(**more))})
        self.refuse(bent(poles=((0., 0., 10.), (20., 0., 13.), (40., 0., 10.))), 'does not lie on both its faces')
        self.refuse(bent(poles=((0., 0., 10.), (20., 0., 14.), (40., 0., 10.01))), 'misses its corners')
        self.refuse(bent(many=(3, 2)), 'the knots ask for')
        self.refuse(bent(degree=1, knots=(0., 1., 2.), many=(2, 1, 2)), 'has a corner')

    def test_a_ball_that_is_too_much(self):
        """One face with more than half of a ball has a pole of every axis in it."""
        body, _ = capped(10., 15., 12., 12+sqrt(44.))
        self.refuse(body, 'Cut it in two')

    def test_loops_that_cross(self):
        body, _ = slanted()
        e = ('c', 'd')
        poles = list(body.edges[e].arc.poles)
        turned = body._replace(edges=body.edges | {e: body.edges[e]._replace(arc=body.edges['d', 'c'].arc._replace(poles=tuple(body.edges['d', 'c'].arc.poles[::-1])))})
        self.refuse(turned, 'face')
        self.assertTrue(poles)


class Planted(unittest.TestCase):
    """One thing changed in the written records. Somebody has to say so."""
    def both(self, make, change):
        body, _ = make()
        made = body232.write(body)
        raw = bytearray(body232.stream(made))
        book = brep206.walk(bytes(raw))
        change(raw, book)
        bad = []
        try:
            again = brep206.walk(bytes(raw))
            h = brep206.shape(again, brep206.solid(again, made.solid+1))
            bad += brep206.check(h, again)
        except Open as why:
            bad.append(str(why))
        written, _ = import247.geometry(made, import247.own(made, 'x'))[0::2]
        shift = written.index(made.records)
        whole = bytearray(written)
        at = bytes(body232.stream(made)).index(made.records)
        whole[shift:shift+len(made.records)] = raw[at:at+len(made.records)]
        try:
            found = judge232.judge(bytes(whole))
            second = found.bad+found.leads
        except judge232.Unread as why:
            second = [str(why)]
        return bad, second

    def first(self, book, kind):
        return next(r for r in book.records.values() if r.kind == kind)

    def set(self, raw, at, value):
        raw[at:at+8] = struct.pack('<d', value)

    def add(self, kind, offset, by, nth=0):
        """Add to one number of a record. Negative offsets count from its end."""
        def change(raw, book):
            r = [r for r in book.records.values() if r.kind == kind][nth]
            at = (r.end if offset < 0 else r.body)+offset
            self.set(raw, at, struct.unpack_from('<d', raw, at)[0]+by)
        return change

    def quintic(self, lane, by):
        """Lanes of a curve of class 20: u, v, u', v'. At its second knot."""
        def change(raw, book):
            r = self.first(book, 0x20)
            _, i = brep206.refs(r, 1)
            n, = struct.unpack_from('<I', r.data, i+4)
            at = r.body+i+9+8*n+5+8*(n*lane+1)
            self.set(raw, at, struct.unpack_from('<d', raw, at)[0]+by)
        return change

    def test_faults(self):
        poles = 2*(9+16+1)+2                    # of a patch with two knots each way
        for name, make, change in (
                ('a pole at the rim of a patch', hill, self.add(0x34, poles+16, .01)),
                ('a knot of a patch', hill, self.add(0x34, 9+8, .5)),
                ('a weight', quarter, self.add(0x34, -152-8*6, .01)),
                ('the radius of a ball', corner, self.add(0x2a, 96, .01)),
                ('the centre of a ball', corner, self.add(0x2a, 0, .01)),
                ('a place in a quintic', slanted, self.quintic(1, .01)),
                ('a slope in a quintic', slanted, self.quintic(3, .05)),
                ('the factor of a tie', slanted, self.add(0x23, -40, .01)),
                ('the end of an edge on a tie', slanted, self.add(0x06, -12, .01, 5))):
            with self.subTest(name):
                one, two = self.both(make, change)
                self.assertTrue(one, 'brep206')
                self.assertTrue(two, 'judge232')

    def test_without_a_change(self):
        for make in (corner, hill, slanted, quarter):
            self.assertEqual(self.both(make, lambda raw, book: None), ([], []))


if __name__ == '__main__':
    unittest.main()
