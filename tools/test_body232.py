"""H-232. Bodies from plain data: shipped plates, a ring, a tilted link, a drilled tip and a round edge, each with a
volume known by formula, and one control for each statement that can be wrong. Standard library only but for one class."""
from dataclasses import replace
from math import cos, pi, sin, tan
import struct
from pathlib import Path
import unittest

from tools import brep206
from tools.body232 import (Arc, Body, Edge, Open, arc, boxes, cone, count, cylinder, findings, frame, neutral, plane, read, same, stream, torus,
                           write)

ROOT = Path(__file__).resolve().parents[1]
UP, DOWN = (0., 0., 1.), (0., 0., -1.)


class Build:
    """Corners, edges and faces by name. Walls around +Z only, `placed` moves the whole body."""
    def __init__(self):
        self.points, self.edges, self.faces = {}, {}, []

    def ring(self, name, x, y, z, r):
        """Two half circles against the clock, from p over n1 to m and over n2 back."""
        self.points |= {name+'p': (x+r, y, z), name+'m': (x-r, y, z)}
        a = Arc((x, y, z), UP, r)
        self.edges |= {name+'1': Edge(name+'p', name+'m', a), name+'2': Edge(name+'m', name+'p', a)}

    def line(self, name, a, b):
        self.edges[name] = Edge(a, b, None)

    def face(self, surface, *loops):
        self.faces.append((surface, [list(q) for q in loops]))

    def wall(self, surface, low, high, outside):
        """Two halves between two rings."""
        for s in 'pm':
            self.line(low+high+s, low+s, high+s)
        for half, (a, b) in (('1', 'pm'), ('2', 'mp')):
            way = [(low+half, True), (low+high+b, True), (high+half, False), (low+high+a, False)]
            self.face(surface, way if outside else back(way))

    def body(self):
        return Body(self.points, self.edges, self.faces)


def back(ring):
    return [(e, not w) for e, w in ring[::-1]]


def along(name):
    return [(name+'1', True), (name+'2', True)]


def ring(outer=20., inner=12., height=30.):
    b = Build()
    for name, z, r in (('a', 0., outer), ('b', height, outer), ('c', 0., inner), ('d', height, inner)):
        b.ring(name, 0., 0., z, r)
    b.face(plane((0., 0., height), UP), along('b'), back(along('d')))
    b.face(plane((0., 0., 0.), DOWN), back(along('a')), along('c'))
    b.wall(cylinder((0., 0., 0.), UP, outer, True), 'a', 'b', True)
    b.wall(cylinder((0., 0., 0.), UP, inner, False), 'c', 'd', False)
    return b.body(), pi*(outer**2-inner**2)*height


def link(length=40., wide=12., height=9., bore=4., sink=7., deep=3.5):
    """Round at both ends, a bore at one and a counterbore at the other."""
    b = Build()
    for k, z in (('0', 0.), ('1', height)):
        b.points |= {'a'+k: (0., -wide, z), 'b'+k: (length, -wide, z), 'c'+k: (length, wide, z), 'd'+k: (0., wide, z)}
        b.line('ab'+k, 'a'+k, 'b'+k)
        b.line('cd'+k, 'c'+k, 'd'+k)
        b.edges |= {'bc'+k: Edge('b'+k, 'c'+k, Arc((length, 0., z), UP, wide)), 'da'+k: Edge('d'+k, 'a'+k, Arc((0., 0., z), UP, wide))}
    for v in 'abcd':
        b.line('v'+v, v+'0', v+'1')
    for name, x, z, r in (('e', 0., 0., bore), ('f', 0., height, bore), ('g', length, 0., bore), ('h', length, height-deep, bore),
                          ('i', length, height-deep, sink), ('j', length, height, sink)):
        b.ring(name, x, 0., z, r)
    outline = lambda k: [('ab'+k, True), ('bc'+k, True), ('cd'+k, True), ('da'+k, True)]
    b.face(plane((0., 0., height), UP), outline('1'), back(along('f')), back(along('j')))
    b.face(plane((5., 5., 0.), DOWN), along('e'), back(outline('0')), along('g'))        # the outer loop need not be the first
    b.face(plane((length, 0., height-deep), UP), along('i'), back(along('h')))
    side = lambda p, q: [(p+q+'0', True), ('v'+q, True), (p+q+'1', False), ('v'+p, False)]
    b.face(plane((0., -wide, 0.), (0., -1., 0.)), side('a', 'b'))
    b.face(plane((0., wide, 0.), (0., 1., 0.)), side('c', 'd'))
    b.face(cylinder((length, 0., 0.), UP, wide, True), side('b', 'c'))
    b.face(cylinder((0., 0., 77.), DOWN, wide, True), side('d', 'a'))                    # an axis either way, from any point of it
    b.wall(cylinder((0., 0., 0.), UP, bore, False), 'e', 'f', False)
    b.wall(cylinder((length, 0., 0.), UP, bore, False), 'g', 'h', False)
    b.wall(cylinder((length, 0., 0.), UP, sink, False), 'i', 'j', False)
    return b.body(), (2*length*wide+pi*wide**2)*height-pi*bore**2*(2*height-deep)-pi*sink**2*deep


def drilled(r=5., deep=12., size=10., height=30.):
    """A square block with a blind bore that ends in a tip of 118 degrees."""
    b, half = Build(), 59*pi/180
    for k, z in (('0', 0.), ('1', height)):
        b.points |= {'a'+k: (-size, -size, z), 'b'+k: (size, -size, z), 'c'+k: (size, size, z), 'd'+k: (-size, size, z)}
        for p, q in ('ab', 'bc', 'cd', 'da'):
            b.line(p+q+k, p+k, q+k)
    for v in 'abcd':
        b.line('v'+v, v+'0', v+'1')
    outline = lambda k: [(p+k, True) for p in ('ab', 'bc', 'cd', 'da')]
    b.ring('e', 0., 0., height-deep, r)
    b.ring('f', 0., 0., height, r)
    tip = height-deep-r/tan(half)
    b.points['t'] = (0., 0., tip)
    for s in 'pm':
        b.line('t'+s, 't', 'e'+s)
    b.face(plane((0., 0., height), UP), outline('1'), back(along('f')))
    b.face(plane((0., 0., 0.), DOWN), back(outline('0')))
    for (p, q), n in zip(('ab', 'bc', 'cd', 'da'), ((0., -1., 0.), (1., 0., 0.), (0., 1., 0.), (-1., 0., 0.))):
        b.face(plane((size*n[0], size*n[1], 3.), n), [(p+q+'0', True), ('v'+q, True), (p+q+'1', False), ('v'+p, False)])
    b.wall(cylinder((0., 0., 0.), UP, r, False), 'e', 'f', False)
    for narrow, (i, j) in enumerate((('p', 'm'), ('m', 'p')), 1):
        # The axis once down from the wide end, once up from the tip.
        s = cone((0., 0., height-deep), DOWN, r, -half, False) if narrow == 1 else cone((0., 0., tip), UP, 0., half, False)
        b.face(s, [(f'e{narrow}', True), ('t'+j, False), ('t'+i, True)])
    return b.body(), 4*size*size*height-pi*r*r*(deep+r/tan(half)/3)


def rounded(r=10., q=3., height=20.):
    """A cylinder whose upper rim has a radius."""
    b = Build()
    b.ring('a', 0., 0., 0., r)
    b.ring('b', 0., 0., height-q, r)
    b.ring('c', 0., 0., height, r-q)
    b.face(plane((0., 0., 0.), DOWN), back(along('a')))
    b.face(plane((0., 0., height), UP), along('c'))
    b.wall(cylinder((0., 0., 0.), UP, r, True), 'a', 'b', True)
    b.wall(torus((0., 0., height-q), UP, r-q, q, True), 'b', 'c', True)
    for s, x in (('p', 1.), ('m', -1.)):
        b.edges['bc'+s] = Edge('b'+s, 'c'+s, Arc((x*(r-q), 0., height-q), (0., -x, 0.), q))
    k = r-q
    return b.body(), pi*r*r*(height-q)+pi*(k*k*q+pi*k*q*q/2+2*q**3/3)


def moved(body, a=.7, b=.4, by=(11., -7., 3.)):
    def way(p):
        y, z = cos(b)*p[1]-sin(b)*p[2], sin(b)*p[1]+cos(b)*p[2]
        return cos(a)*p[0]-sin(a)*y, sin(a)*p[0]+cos(a)*y, z
    at = lambda p: tuple(x+y for x, y in zip(way(p), by))
    return Body({k: at(p) for k, p in body.points.items()},
                {k: e._replace(arc=e.arc and Arc(at(e.arc.centre), way(e.arc.axis), e.arc.radius)) for k, e in body.edges.items()},
                [(s._replace(at=at(s.at), axis=way(s.axis)), q) for s, q in body.faces])


def prism(outline, *holes, height=10.):
    """A plate over an outline of corners against the clock, with through holes: corners with the clock, or (x, y, radius)."""
    b = Build()
    ends = dict(a=0., b=height)
    loops = dict(a=[], b=[])
    for n, ring in enumerate((outline, *holes)):
        if isinstance(ring, tuple):
            x, y, r = ring
            for k, z in ends.items():
                b.ring(f'{n}{k}', x, y, z, r)
                loops[k].append(back(along(f'{n}{k}')))
            b.wall(cylinder((x, y, 0.), UP, r, False), f'{n}a', f'{n}b', False)
            continue
        m = len(ring)
        for i, (x, y) in enumerate(ring):
            b.points |= {(k, n, i): (float(x), float(y), z) for k, z in ends.items()}
        for i, (x, y) in enumerate(ring):
            j = (i+1) % m
            for k in ends:
                b.line((k, 'e', n, i), (k, n, i), (k, n, j))
            b.line(('up', n, i), ('a', n, i), ('b', n, i))
            b.face(plane(b.points['a', n, i], (ring[j][1]-y, x-ring[j][0], 0.)),
                   [(('a', 'e', n, i), True), (('up', n, j), True), (('b', 'e', n, i), False), (('up', n, i), False)])
        for k in ends:
            loops[k].append([((k, 'e', n, i), True) for i in range(m)])
    b.face(plane((0., 0., 0.), DOWN), *(back(q) for q in loops['a']))
    b.face(plane((0., 0., height), UP), *loops['b'])
    return b.body()


SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]


def window(x, y, half=1.):
    """A square hole around a point."""
    return [(x-half, y-half), (x-half, y+half), (x+half, y+half), (x+half, y-half)]


MADE = dict(ring=ring, link=link, drilled=drilled, rounded=rounded)


class Bodies(unittest.TestCase):
    def test_volume_by_formula(self):
        faces = dict(ring=6, link=13, drilled=10, rounded=6)
        for name, make in MADE.items():
            for tilt in (False, True):
                with self.subTest(name, tilted=tilt):
                    body, want = make()
                    made = write(moved(body) if tilt else body)
                    book, h = read(made)
                    self.assertEqual(findings(h, book), [])
                    self.assertEqual(brep206.check(h, book), [])
                    self.assertAlmostEqual(h.integrate()['volume']/want, 1, 12)
                    self.assertEqual(len(made.faces), faces[name])
        self.assertAlmostEqual(ring()[1], 24127.43157956961, 9)

    def test_tags_name_what_was_given(self):
        body, _ = link()
        made = write(body)
        book, h = read(made)
        up = made.after(1)
        self.assertEqual(brep206.refs(book.records[up.group])[0], [up.solid])
        for name, p in body.points.items():
            self.assertLess(brep206.dist(h.places[up.points[name]], p), 1e-12)
        for name, e in body.edges.items():
            held = h.solid.edges[up.edges[name]]
            self.assertEqual((held.start, held.end), (up.points[e.start], up.points[e.end]))
        self.assertEqual([f.tag for f in h.solid.shells[up.shell]], list(up.faces))
        outer = {q.tag for f in h.solid.shells[up.shell] for q in f.loops if q.outer}
        self.assertEqual(outer, {q[0] for q in up.loops})
        self.assertEqual(len(up.loops[1]), 3)                       # given in the middle, stored first

    def test_plain_data_come_back(self):
        """Names become tags. Written a second time the records are the same bytes."""
        for name, make in MADE.items():
            with self.subTest(name):
                h = read(write(make()[0]))[1]
                once = write(neutral(h))
                twice = write(neutral(read(once)[1]))
                self.assertLess(same(h, read(twice)[1])['volume'], 1e-12)
                self.assertEqual(once.count, twice.count)

    def test_shipped_plates(self):
        seen = 0
        for folder in ('native', 'features', 'ladder', 'ablate'):
            for path in sorted((ROOT/'examples'/folder).glob('*.CATPart')):
                if path.name == 'A8_no_solid.CATPart':
                    continue
                with self.subTest(path.name):
                    h = brep206.shown(path.read_bytes())[1]
                    off = same(h, read(write(neutral(h)))[1])
                    self.assertLess(max(off.values()), 1e-9)
                    seen += 1
        self.assertEqual(seen, 22)

    def test_records_stand_behind_those_of_a_part(self):
        """Distances only: the same bytes behind the records of K5.13. The preface states how many records there are and
        their size. Left as it was, nobody sees the new ones. The foot is left alone, so this is no stream for a part."""
        cgm, _, _ = brep206.extents((ROOT/'examples/native/K5_13.CATPart').read_bytes())
        book = brep206.walk(cgm)
        body, want = link()
        made = write(body)
        framed = lambda inner: b'\1'+len(inner).to_bytes(4, 'little')+inner
        self.assertEqual(set(brep206.walk(framed(cgm[5:book.end]+made.records+cgm[book.end:])).records), set(book.records))
        at = 5
        for _ in range(2):
            at += 4+int.from_bytes(cgm[at:at+4], 'little')
        at += 2
        _, behind = brep206.counter(cgm, at)
        size = (book.end-book.begin+len(made.records)).to_bytes(4, 'little')
        head = cgm[5:at]+count(len(book.records)+made.count)+cgm[behind:book.begin-4]+size
        whole = framed(head+cgm[book.begin:book.end]+made.records+cgm[book.end:])
        more, up = brep206.walk(whole), made.after(max(book.records))
        self.assertEqual(len(more.records), len(book.records)+made.count)
        self.assertAlmostEqual(brep206.shape(more, brep206.solid(more, up.solid)).integrate()['volume']/want, 1, 12)
        self.assertEqual({t: r.data for t, r in more.records.items() if t in book.records}, {t: r.data for t, r in book.records.items()})

    def test_box_of_the_group(self):
        """Round ends reach further than the corners. The stored box is that of the body and a tenth of a millimetre."""
        for make, want in ((link, (-12.1, 52.1, -12.1, 12.1, -.1, 9.1)), (rounded, (-10.1, 10.1, -10.1, 10.1, -.1, 20.1))):
            made = write(make()[0])
            r = read(made)[0].records[made.group+1]
            got = brep206.unpack_from('<6f', r.data, brep206.refs(r)[1]+5)
            for a, b in zip(got, want):
                self.assertAlmostEqual(a, b, 5)

    def test_an_arc_by_a_point_on_it(self):
        a = arc((1., 0., 0.), (0., -1., 0.), (0., 1., 0.), (0., 0., 0.), UP, 1.)
        self.assertEqual(a.axis, DOWN)
        self.assertEqual(arc((1., 0., 0.), (.6, .8, 0.), (0., 1., 0.), (0., 0., 0.), DOWN, 1.).axis, UP)

    def test_a_long_list(self):
        """More than 127 faces and payloads of more than 255 bytes take other forms of length."""
        n, b = 200, Build()
        for k, z in (('a', 0.), ('b', 5.)):
            for i in range(n):
                b.points[k, i] = 50*cos(2*pi*i/n), 50*sin(2*pi*i/n), z
            for i in range(n):
                b.line((k, i), (k, i), (k, (i+1) % n))
        for i in range(n):
            b.line(('c', i), ('a', i), ('b', i))
            w = 2*pi*(i+.5)/n
            b.face(plane(b.points['a', i], (cos(w), sin(w), 0.)), [(('a', i), True), (('c', (i+1) % n), True), (('b', i), False), (('c', i), False)])
        b.face(plane((0., 0., 5.), UP), [(('b', i), True) for i in range(n)])
        b.face(plane((0., 0., 0.), DOWN), back([(('a', i), True) for i in range(n)]))
        made = write(b.body())
        self.assertEqual(len(made.faces), 202)
        self.assertAlmostEqual(read(made)[1].integrate()['volume'], n/2*50*50*sin(2*pi/n)*5, 6)


class Maps(unittest.TestCase):
    def forms(self, made):
        """[(form, the factor and shift it states)] of the relation between the two chart curves of each edge."""
        out = []
        for r in read(made)[0].records.values():
            if r.kind == 0x24:
                data = r.data[brep206.refs(r)[1]:]
                out.append((data[1], struct.unpack_from('<2d', data, 43) if data[1] == 3 else (1., 0.)))
        return out

    def test_one_parameter_is_form_1(self):
        """Native parts write form 3 with factor 1 and shift 0 in a few designs, and between two lines only."""
        for name, make in MADE.items():
            with self.subTest(name):
                got = self.forms(write(make()[0]))
                self.assertNotIn((3, (1., 0.)), got)
                self.assertIn((1, (1., 0.)), got)
        self.assertEqual([f for f, _ in self.forms(write(ring()[0]))].count(1), 8)             # its eight half circles
        self.assertTrue([f for f, _ in self.forms(write(link()[0])) if f == 3])


class Frame(unittest.TestCase):
    """Head, foot and box of the whole stream, for any part."""
    def test_parts_that_catia_took(self):
        for name in ('ladder/L1_block', 'native/K5_13', 'ablate/A8_no_solid'):
            cgm, _, _ = brep206.extents((ROOT/'examples'/(name+'.CATPart')).read_bytes())
            self.assertEqual(frame(cgm), [])
            last = max(brep206.walk(cgm).records)
            at = brep206.walk(cgm).end
            # The foot of A8 is above its last record, as where something was deleted.
            self.assertGreaterEqual(int.from_bytes(cgm[at+2:at+4], 'little'), last)
            low = cgm[:at+2]+(last-1).to_bytes(2, 'little')+cgm[at+4:]
            self.assertEqual(frame(low), [f'the foot says {last-1} is the last tag, and {last} is there'])

    def test_box(self):
        for make in MADE.values():
            made = write(make()[0])
            book, h = read(made)
            self.assertEqual(boxes(book, h, close=True), [])
            r = book.records[made.group+1]
            data = bytearray(r.data)
            at = brep206.refs(r)[1]+5
            box = struct.unpack_from('<6f', data, at)
            for numbers, words in (([x+1000 for x in box], 'elsewhere'), ([2*x for x in box], 'is not that of its faces')):
                struct.pack_into('<6f', data, at, *numbers)
                book.records[made.group+1] = r._replace(data=bytes(data)) if hasattr(r, '_replace') else replace(r, data=bytes(data))
                self.assertIn(words, boxes(book, h, close=True)[0])

    def test_count_leaves_a_zero_byte_out(self):
        self.assertEqual((count(512), count(300), count(127), count(0x10000)), (b'\x10\2', b'\x18\x2c\1', b'\xff', b'\x20\1'))


class Refused(unittest.TestCase):
    """One wrong statement each. The writer says which."""
    def refuse(self, body, why):
        with self.assertRaises(Open) as stop:
            write(body)
        self.assertIn(why, str(stop.exception))

    def change(self, i, surface=None, loops=None, make=ring):
        body, _ = make()
        s, q = body.faces[i]
        faces = list(body.faces)
        faces[i] = surface(s) if surface else s, loops(q) if loops else q
        return body._replace(faces=faces)

    def test_loops_that_cross_or_touch(self):
        """A hole beside its block passed every test here: closed, sound, with the volume of a good part."""
        for name, body, why in (
                ('half outside', prism(SQUARE, window(10, 5)), 'two loops cross or touch'),
                ('larger than the block', prism(SQUARE, window(5, 5, 6)), 'do not run as its side says'),
                ('outside', prism(SQUARE, window(50, 5)), 'a hole lies outside the outline'),
                ('on the outline', prism(SQUARE, window(9, 5)), 'two loops cross or touch'),
                ('a tenth of a micrometre inside', prism(SQUARE, window(8.9999, 5)), 'two loops cross or touch'),
                ('two that overlap', prism(SQUARE, window(4, 5), window(5, 6)), 'two loops cross or touch'),
                ('one in the other', prism(SQUARE, window(5, 5, 3), window(5, 5)), 'two holes lie in each other'),
                ('round, across the edge', prism(SQUARE, (9., 5., 2.)), 'two loops cross or touch'),
                ('round, outside', prism(SQUARE, (20., 5., 2.)), 'a hole lies outside the outline'),
                ('round, touching a line', prism(SQUARE, (8., 5., 2.)), 'two loops cross or touch'),
                ('round, touching each other', prism(SQUARE, (3., 5., 2.), (7., 5., 2.)), 'two loops cross or touch'),
                ('round, in each other', prism(SQUARE, (5., 5., 2.), (5., 5., 1.)), 'two holes lie in each other'),
                ('round, across', prism(SQUARE, (4., 5., 2.), (6., 5., 2.)), 'two loops cross or touch'),
                ('crossing itself', prism([(0, 0), (10, 0), (10, 10), (4, -3), (0, 10)]), 'a loop crosses or touches itself'),
                ('a slit', prism([(0, 0), (10, 0), (10, 10), (5, 10), (5, 2), (5.0000001, 10), (0, 10)]), 'a loop crosses or touches itself'),
                ('a corner on a far edge', prism([(0, 0), (10, 0), (10, 10), (5, 0), (0, 10)]), 'a loop crosses or touches itself')):
            with self.subTest(name):
                self.refuse(body, why)

    def test_loops_that_do_not(self):
        """Near, beside a corner, with a corner in the middle of an edge, and with a hole in the round part of an outline."""
        for name, body, area in (
                ('no hole', prism(SQUARE), 100), ('a corner on an edge', prism([(0, 0), (5, 0), (10, 0), (10, 10), (0, 10)]), 100),
                ('near', prism(SQUARE, window(8.99, 5)), 96), ('four', prism(SQUARE, *(window(x, y) for x in (3, 7) for y in (3, 7))), 84),
                ('round and near', prism(SQUARE, (7.99, 5., 2.), (3.98, 5., 2.)), 100-8*pi),
                ('a narrow angle', prism([(0, 0), (10, 0), (10, .05)]), .25),
                ('a narrow slit', prism([(0, 0), (10, 0), (10, 10), (5.01, 10), (5, 2), (4.99, 10), (0, 10)]), 99.92)):
            with self.subTest(name):
                self.assertAlmostEqual(read(write(body))[1].integrate()['volume'], 10*area, 6)

    def test_a_bore_that_leaves_the_ring(self):
        """Its walls lie apart from the outer ones. Top and bottom say it."""
        body, _ = ring()
        points = {k: (p[0]+(8. if k[0] in 'cd' else 0.), *p[1:]) for k, p in body.points.items()}
        edges = {k: e._replace(arc=e.arc._replace(centre=(8., *e.arc.centre[1:]))) if e.arc and k[0] in 'cd' else e for k, e in body.edges.items()}
        faces = [(s._replace(at=(8., 0., 0.)) if s.kind == 'cylinder' and not s.outside else s, q) for s, q in body.faces]
        self.refuse(Body(points, edges, faces), 'two loops cross or touch')

    def test_one_turned_wall(self):
        for make, i in ((ring, 4), (ring, 2), (link, 5), (drilled, 9), (rounded, 4)):
            with self.subTest(make.__name__, face=i):
                self.refuse(self.change(i, surface=lambda s: s._replace(outside=not s.outside), make=make), f'face {i} do not run as its side says')
        self.refuse(self.change(0, surface=lambda s: s._replace(axis=DOWN)), 'face 0 do not run as its side says')

    def test_a_loop_the_wrong_way(self):
        self.refuse(self.change(2, loops=lambda q: [back(q[0])]), 'is not run once each way')
        self.refuse(self.change(0, loops=lambda q: [q[0], back(q[1])]), 'is not run once each way')

    def test_the_whole_body_inside_out(self):
        """Every edge still runs once each way and every loop agrees with its side. Only the volume knows."""
        body, _ = ring()
        faces = [(s._replace(axis=tuple(-q for q in s.axis)) if s.kind == 'plane' else s._replace(outside=not s.outside),
                  [back(q) for q in loops]) for s, loops in body.faces]
        self.refuse(body._replace(faces=faces), 'the body encloses no positive volume')

    def test_an_open_loop(self):
        self.refuse(self.change(2, loops=lambda q: [q[0][:-1]]), 'is not run once each way')
        swapped = lambda q: [[q[0][1], q[0][0], *q[0][2:]]]
        self.refuse(self.change(2, loops=swapped), 'a loop of face 2 is open')

    def test_a_missing_face(self):
        body, _ = ring()
        self.refuse(body._replace(faces=body.faces[:-1]), 'is not run once each way')

    def test_surfaces_that_miss_their_edges(self):
        self.refuse(self.change(2, surface=lambda s: s._replace(radius=19.99)), 'does not lie on both its faces')
        self.refuse(self.change(0, surface=lambda s: s._replace(at=(0., 0., 30.01))), 'does not lie on both its faces')
        self.refuse(self.change(9, surface=lambda s: s._replace(angle=1.), make=drilled), 'does not lie on both its faces')
        self.refuse(self.change(4, surface=lambda s: s._replace(minor=2.9), make=rounded), 'does not lie on both its faces')

    def test_the_other_half_of_an_arc(self):
        body, _ = link()
        e = body.edges['bc1']
        edges = body.edges | {'bc1': e._replace(arc=e.arc._replace(axis=DOWN))}
        self.refuse(body._replace(edges=edges), 'goes once around its axis')

    def test_what_a_native_body_does_not_have(self):
        body, _ = ring()
        whole = body.edges | {'a1': Edge('ap', 'ap', Arc((0., 0., 0.), UP, 20.))}
        self.refuse(body._replace(edges=whole), 'edge a1 is closed')
        # A whole wall with a seam
        faces = [f for i, f in enumerate(body.faces) if i not in (2, 3)]+[
            (body.faces[2][0], [[('a1', True), ('a2', True), ('abp', True), ('b2', False), ('b1', False), ('abp', False)]])]
        self.refuse(Body(body.points, {k: e for k, e in body.edges.items() if k != 'abm'}, faces), 'is a seam')
        # The same wall with two loops and no seam
        faces = body.faces[:2]+body.faces[4:]+[(body.faces[2][0], [along('a'), back(along('b'))])]
        self.refuse(Body(body.points, {k: e for k, e in body.edges.items() if k not in ('abm', 'abp')}, faces), 'once around its axis')
        # Two lumps
        far = moved(body, by=(99., 0., 0.))
        name = lambda k: 'z'+k
        two = Body(body.points | {name(k): p for k, p in far.points.items()},
                   body.edges | {name(k): Edge(name(e.start), name(e.end), e.arc) for k, e in far.edges.items()},
                   body.faces+[(s, [[(name(e), w) for e, w in q] for q in loops]) for s, loops in far.faces])
        self.refuse(two, '2 shells')

    def test_other_surfaces(self):
        self.refuse(self.change(2, surface=lambda s: s._replace(kind='spiral')), 'surface spiral')

    def test_numbers(self):
        body, _ = ring()
        self.refuse(body._replace(points=body.points | {'ap': (float('nan'), 0., 0.)}), 'number out of range')

    def test_a_turned_wall_in_the_bytes(self):
        """The control that does not use the writer's own tests: one shell bit of a good stream, read by brep206."""
        made = write(ring()[0])
        data = bytearray(stream(made))
        book = brep206.walk(bytes(data))
        r = book.records[made.shell+1]
        data[r.body+brep206.refs(r)[1]+1] ^= 1                       # bit 8, the fifth face
        book = brep206.walk(bytes(data))
        h = brep206.shape(book, brep206.solid(book, made.solid+1))
        self.assertTrue(findings(h, book))
        self.assertEqual(findings(h, book), brep206.check(h, book))


class Kernel(unittest.TestCase):
    """Solids of Open CASCADE, whose own integrals do not know this writer or brep206."""
    @classmethod
    def setUpClass(cls):
        try:
            import OCP.BRepPrimAPI                                   # noqa: F401
        except ImportError:
            raise unittest.SkipTest('Open CASCADE is not installed')

    def compare(self, shape):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        sizes = GProp_GProps(), GProp_GProps()
        BRepGProp.VolumeProperties_s(shape, sizes[0])
        BRepGProp.SurfaceProperties_s(shape, sizes[1])
        h = read(write(neutral(shape)))[1]
        got = h.integrate()
        self.assertAlmostEqual(got['volume']/sizes[0].Mass(), 1, 9)
        self.assertAlmostEqual(got['area']/sizes[1].Mass(), 1, 9)
        c = sizes[0].CentreOfMass()
        self.assertLess(brep206.dist(got['centroid'], (c.X(), c.Y(), c.Z())), 1e-7)
        return {brep206.NAMES[s.kind] for s in h.surfaces.values()}

    def solids(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut as Cut, BRepAlgoAPI_Fuse as Fuse
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox as Box, BRepPrimAPI_MakeCone as Cone, BRepPrimAPI_MakeCylinder as Round
        from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
        at = lambda *p: gp_Ax2(gp_Pnt(*p), gp_Dir(0, 0, 1))
        box = Box(80, 50, 16).Shape()
        plate = Cut(box, Round(at(25, 25, -1), 8, 30).Shape()).Shape()
        yield 'block', box, {'plane'}
        yield 'bore', plate, {'plane', 'cylinder'}
        yield 'sink', Cut(box, Cone(at(25, 25, 6), 4, 12, 12).Shape()).Shape(), {'plane', 'cone'}
        yield 'tip', Cut(box, Cone(at(25, 25, 6), 0, 12, 12).Shape()).Shape(), {'plane', 'cone'}
        boss = Fuse(plate, Round(at(60, 25, 10), 10, 20).Shape()).Shape()
        yield 'boss', boss, {'plane', 'cylinder'}
        yield 'boss with a round foot', self.foot(boss), {'plane', 'cylinder', 'torus'}

    def foot(self, boss):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
        from OCP.GeomAbs import GeomAbs_Circle
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopExp import TopExp
        from OCP.TopTools import TopTools_IndexedMapOfShape
        from OCP.TopoDS import TopoDS
        fillet, edges = BRepFilletAPI_MakeFillet(boss), TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(boss, TopAbs_EDGE, edges)
        for i in range(1, edges.Extent()+1):
            e = TopoDS.Edge_s(edges.FindKey(i))
            c = BRepAdaptor_Curve(e)
            if c.GetType() == GeomAbs_Circle and abs(c.Circle().Location().Z()-16) < 1e-6 and c.Circle().Radius() == 10:
                fillet.Add(3, e)
        return fillet.Shape()

    def test_solids(self):
        for name, shape, kinds in self.solids():
            with self.subTest(name):
                self.assertEqual(self.compare(shape), kinds)

    def test_moved_and_mirrored(self):
        """A mirror makes frames left-handed, so the side of a wall cannot come from the frame alone."""
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.gp import gp_Ax1, gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
        turn, flip = gp_Trsf(), gp_Trsf()
        turn.SetRotation(gp_Ax1(gp_Pnt(1, 2, 3), gp_Dir(.3, .5, .9)), .8)
        flip.SetMirror(gp_Ax2(gp_Pnt(1, 2, 3), gp_Dir(.1, .9, .2)))
        for name, shape, _ in self.solids():
            for way in (turn, flip):
                with self.subTest(name):
                    self.compare(BRepBuilderAPI_Transform(shape, way, True).Shape())

    def test_what_is_refused(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeSphere
        from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
        with self.assertRaises(Open):
            neutral(BRepPrimAPI_MakeSphere(5).Shape())
        tilted = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(40, 25, -10), gp_Dir(.3, .1, 1)), 6, 60).Shape()
        with self.assertRaises(Open):
            neutral(BRepAlgoAPI_Cut(BRepPrimAPI_MakeBox(80, 50, 16).Shape(), tilted).Shape())


if __name__ == '__main__':
    unittest.main()
