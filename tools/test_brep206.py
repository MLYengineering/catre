"""H-206. The stored boundary and controls that break one relation at a time. Standard library only."""
from collections import Counter
import json
from math import pi
import os
from pathlib import Path
import unittest

from tools import brep206 as b
from tools.survey206 import survey

ROOT = Path(__file__).resolve().parents[1]
K5 = (ROOT/'examples/native/K5_13.CATPart').read_bytes()


class Bench:
    """One stream in memory. Every control changes bits at a place the reader itself found."""
    def __init__(self, raw=K5):
        self.stream, self.pieces, self.history = b.extents(raw)
        self.book = b.walk(self.stream)
        self.tag, = b.current(self.book, self.history)
        self.data = bytearray(self.stream)

    def shape(self, data=None):
        book = b.walk(bytes(self.data if data is None else data))
        return b.shape(book, b.solid(book, self.tag))

    def shells(self):
        return b.solid(self.book, self.tag).shells

    def member(self, face):
        """Turn the bit a shell holds for a face."""
        for shell, faces in self.shells().items():
            for k, f in enumerate(faces):
                if f.tag == face:
                    r = self.book.records[shell]
                    at = r.body+b.refs(r)[1]+(k+4)//8
                    self.data[at] ^= 1 << (k+4) % 8

    def sign(self, face):
        r = self.book.records[face]
        at = r.body+b.refs(r)[1]
        self.data[at:at+2] = b'\xff\xff' if self.data[at:at+2] == b'\x01\0' else b'\x01\0'

    def loop_sign(self, loop):
        r = self.book.records[loop]
        self.data[r.body+b.refs(r)[1]+1] ^= 0x80

    def bit(self, loop, k, which):
        r = self.book.records[loop]
        self.data[r.body+b.refs(r)[1]+2+(3*k+which)//8] ^= 1 << (3*k+which) % 8


class Reader(unittest.TestCase):
    def test_body_of_k513(self):
        bench = Bench()
        out = b.summary(bench.shape())
        self.assertEqual(out['findings'], [])
        self.assertEqual((out['faces'], out['loops'], out['edges'], out['vertices']), (9, 10, 18, 12))
        self.assertEqual(out['kinds'], {'cylinder': 2, 'plane': 7})
        self.assertEqual(out['uses_per_edge_and_shell'], {'2': 18})
        self.assertEqual((out['seams'], out['walls_between_shells'], out['poles']), (0, 0, 0))
        # CATIA V5R21 SP0, docs/NATIVE-RUN-1.md: 1.72131416529423E-04 m3
        self.assertAlmostEqual(out['volume_mm3'], 172131.416529423, 8)
        self.assertAlmostEqual(out['volume_mm3'], 140*80*16-pi*15*15*10, 8)
        self.assertAlmostEqual(out['centroid_mm'][2], 8.12319511939941, 12)
        self.assertEqual(bench.pieces, [(21559, 31989)])

    def test_every_shipped_part_is_consistent(self):
        seen = 0
        for folder in ('native', 'features', 'ladder', 'ablate'):
            for path in sorted((ROOT/'examples'/folder).glob('*.CATPart')):
                if path.name == 'A8_no_solid.CATPart':
                    with self.assertRaises(b.Open):
                        b.shown(path.read_bytes())
                    continue
                with self.subTest(path.name):
                    self.assertEqual(b.check(b.shown(path.read_bytes())[1]), [])
                    seen += 1
        self.assertEqual(seen, 22)

    def test_carrier_is_wider_than_its_face(self):
        raw = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
        h = b.shown(raw)[1]
        for faces in h.solid.shells.values():
            for f in (f for f in faces if h.surfaces[f.tag].kind == b.CYLINDER):
                s = h.surfaces[f.tag]
                z = [s.origin[2]+v for v in s.domain[2:]]
                rims = {round(h.places[v][2], 9) for q in f.loops for u in q.uses
                        for v in (h.solid.edges[u.edge].start, h.solid.edges[u.edge].end)}
                self.assertEqual(rims, {0, 16})
                self.assertTrue(z[0] <= 0 and z[1] >= 16)
                self.assertAlmostEqual(h.integrate()['faces'][f.tag], pi*7*16, 8)
                self.assertAlmostEqual(s.domain[1]-s.domain[0], 2*pi*7, 9)      # the carrier goes all the way round

    def test_table_points_at_the_bytes(self):
        bench = Bench()
        rows = b.table(bench.book, bench.shape())
        self.assertEqual(rows['solid_bytes'], [10288, 10293, 10301])
        for face in rows['faces']:
            lo, start, hi = face['face_bytes']
            self.assertTrue(lo < start < hi)
            self.assertEqual(bench.stream[lo+2], b.FACE)
            for q in face['loops']:
                self.assertEqual(bench.stream[q['bytes'][0]+2], b.LOOP)
                for u in q['uses']:
                    edge = rows['edges'][str(u['edge'])]
                    self.assertEqual(bench.stream[edge['bytes'][0]+2], b.EDGE)
                    self.assertEqual([bench.stream[x['bytes'][0]+2] for x in edge['stations']], [b.STATION]*2)
        self.assertEqual(len(rows['vertices']), 12)
        json.dumps(rows)

    def test_long_list_and_references(self):
        self.assertEqual(b.counter(b'\x84', 0), (4, 1))
        self.assertEqual(b.counter(b'\x08\xa4', 0), (164, 2))
        self.assertEqual(b.counter(b'\x18\x1b\x01', 0), (283, 3))
        self.assertEqual(b.token(100, b'\x0d', 0), (97, 1))
        self.assertEqual(b.token(100, b'\x07', 0), (102, 1))
        with self.assertRaises(b.Open):
            b.token(100, b'\x08\x01', 0)


class Jets(unittest.TestCase):
    """Class 20 from numbers made here: u = t^5 - t, v = 3 t^2 over the knots 0, 1, 3."""
    KNOTS = (0., 1., 3.)

    def record(self, lead=0, swap=False):
        from struct import pack
        lanes = [[t**5-t for t in self.KNOTS], [3*t*t for t in self.KNOTS], [5*t**4-1 for t in self.KNOTS],
                 [6*t for t in self.KNOTS], [20*t**3 for t in self.KNOTS], [6. for t in self.KNOTS]]
        first, second = lanes[:4], lanes[4:]
        flat = [x for row in (zip(*first) if swap else first) for x in row]
        data = b'\x05'+pack('<II', 5, 3)+(b'\4' if not lead else b'\0'+pack('<I', lead))+pack('<3d', *self.KNOTS)
        data += b'\1'+pack('<HH', 3, lead)+pack('<12d', *flat)+b'\1\0'+pack('<6d', *(x for row in second for x in row))
        return b.Book({1: b.Record(1, b.JET, 3, 0, 0, len(data)+18, data+pack('<2d', 0., 3.)+b'\xfe\xff')}, 0, 0, 0)

    def test_quintic_is_exact(self):
        c = b.pcurve(self.record(), 1)
        for t in (0., .3, 1., 1.7, 3.):
            self.assertAlmostEqual(c.at(t)[0], t**5-t, 10)
            self.assertAlmostEqual(c.at(t)[1], 3*t*t, 10)
            self.assertAlmostEqual(c.slope(t)[0], 5*t**4-1, 9)
        self.assertEqual(c.pieces(2., .5), [(2., 1.), (1., .5)])

    def test_arc_number_counts_from_its_knot(self):
        self.assertEqual(b.pcurve(self.record(), 1).parameter(.5, 2), 1.5)
        self.assertEqual(b.pcurve(self.record(1), 1).parameter(.5, 1), 1.5)
        with self.assertRaises(b.Open):
            b.pcurve(self.record(), 1).parameter(0., 4)

    def test_values_stand_in_lanes(self):
        """Read knot by knot, as a first version did, the same bytes give another curve."""
        self.assertGreater(abs(b.pcurve(self.record(swap=True), 1).at(1.)[1]-3), 1)


class Relations(unittest.TestCase):
    """Class 24 and 25 from numbers made here. Tags 1 and 2 are the two chart curves."""
    def relation(self, body, kind=0x25):
        data = b'\x82\x09\x05'+body                         # from record 3: two back, one back
        return b.relation(b.Book({3: b.Record(3, kind, 3, 0, 0, len(data), data)}, 0, 0, 0), 3)

    def test_affine(self):
        from struct import pack
        link = self.relation(b'\x0b\x03\0'+pack('<9d', -1e7, 1e7, 0, -1e7, 1e7, 1, -40, -40, 40), 0x24)
        self.assertEqual((link.first, link.second, link.form), (1, 2, 3))
        self.assertEqual(link.other(1, -40), 0)
        self.assertEqual(link.other(2, 80), 40)

    def test_samples_and_their_tolerance(self):
        from struct import pack
        body = b'\x0a\x05\0'+pack('<5d', 0, 2, .028, 0, 5)+b'\x83'+pack('<3d', 0, 1, 2)+pack('<3d', 5, 3, 0)
        link = self.relation(body+pack('<3d', 0, 2, .028))
        self.assertEqual((link.slack, link.other(1, 1), link.other(2, 0)), (.028, 3, 2))
        self.assertIsNone(link.other(1, 1.5))                       # between two samples nothing is stated
        bent = b'\x0a\x05\0'+pack('<5d', 0, 2, .028, 0, 5)+b'\x83'+pack('<3d', 0, 1, 2)+pack('<3d', 5, 6, 0)
        with self.assertRaises(b.Open):
            self.relation(bent+pack('<3d', 0, 2, .028))

    def test_rounding_below_zero_is_no_error(self):
        from struct import pack
        self.assertEqual(self.relation(b'\x0a\x01\0'+pack('<6d', -1, 1, -1e-15, 0, 1, 1e-15), 0x24).slack, 1e-15)


    def test_between_two_samples(self):
        from struct import pack
        body = b'\x0a\x05\0'+pack('<5d', 0, 2, .028, 0, 5)+b'\x83'+pack('<3d', 0, 1, 2)+pack('<3d', 5, 3, 0)
        link = self.relation(body+pack('<3d', 0, 2, .028))
        self.assertEqual((link.bracket(.5), link.bracket(1.5), link.bracket(1), link.bracket(2.0001)), ((3, 5), (0, 3), (3, 3), (0, 3)))
        with self.assertRaises(b.Open):
            link.bracket(2.5)


class Lines(unittest.TestCase):
    """Class 18 with its mode as two bytes and as one compact byte."""
    def line(self, body):
        data = b'\x05'+body                                  # from record 2: one back
        return b.pcurve(b.Book({2: b.Record(2, b.LINE, 3, 0, 0, len(data), data)}, 0, 0, 0), 2)

    def test_modes(self):
        from struct import pack
        for wide, short, body in ((b'\0\0', b'\1', pack('<6d', 1, 2, 0, 1, -3, 4)), (b'\1\0', b'\5', pack('<3d', 1, -3, 4)),
                                  (b'\2\0', b'\x09', pack('<3d', 2, -3, 4))):
            self.assertEqual(self.line(wide+body), self.line(short+body))
        self.assertEqual(self.line(b'\5'+pack('<3d', 1, -3, 4)).at(2), (1, 2))
        self.assertEqual(self.line(b'\x09'+pack('<3d', 1, -3, 4)).at(2), (2, 1))

    def test_other_modes_are_refused(self):
        from struct import pack
        for mode in (b'\0', b'\2', b'\x0d', b'\3\0'):
            with self.assertRaises(b.Open):
                self.line(mode+pack('<3d', 1, -3, 4))

    def test_speed(self):
        """On an offset surface the parameter is not the length in the chart."""
        from struct import pack
        self.assertEqual(self.line(b'\0\0'+pack('<6d', 1, 2, 0, .5, -3, 4)).at(2), (1, 3))
        with self.assertRaises(b.Open):
            self.line(b'\0\0'+pack('<6d', 1, 2, 0, 0, -3, 4))


class Forms(unittest.TestCase):
    """Records made here: a circle with arc numbers, a cylinder with the chart of its source, a signed arc number."""
    def book(self, kind, data):
        return b.Book({2: b.Record(2, kind, 3, 0, 0, len(data), data)}, 0, 0, 0)

    def test_circle_with_arc_numbers(self):
        from struct import pack
        head, rest = b'\x05'+pack('<2d', 1, 2), pack('<3d', 5, 0, 3)+b'\1'+pack('<d', 0)
        plain = b.pcurve(self.book(b.CIRCLE, head+rest), 2)
        self.assertEqual(b.pcurve(self.book(b.CIRCLE, head+pack('<2I', 1, 1)+rest), 2), plain)
        with self.assertRaises(b.Open):
            b.pcurve(self.book(b.CIRCLE, head+pack('<2I', 1, 2)+rest), 2)

    def test_offset_cylinder_keeps_the_chart(self):
        """A quarter of a turn on the source of radius 2 is a quarter of a turn on the result of radius 5."""
        from struct import pack
        body = pack('<3d', 0, 0, 0)+b'\0'+pack('<6d', 1, 0, 0, 0, 1, 0)+pack('<5d', 5, 0, 4*pi, -1, 1)
        s = b.surface(self.book(b.CYLINDER, body+b'\6'+pack('<d', 2.5)), 2)
        self.assertLess(abs(s.at(pi, 0)[1]-5), 1e-12)
        own = b.surface(self.book(b.CYLINDER, body+b'\x07'), 2)
        self.assertGreater(abs(own.at(pi, 0)[1]-5), 1)

    def test_signed_arc_number(self):
        from struct import pack
        data = b'\x81\x05'+pack('<di', .5, -1)
        self.assertEqual(b.stations(self.book(b.STATION, data), 2), {1: (.5, -1)})
        c = b.Pcurve(1, b.JET, 0, (), knots=(-4., -2., -1., 0., 3.), lead=3)
        self.assertEqual(c.parameter(.5, -1), -1.5)


class InSpace(unittest.TestCase):
    """The curve in space has the parameter of the chart curve that its record names first."""
    def setUp(self):
        self.book, self.h = b.shown((ROOT/'examples/native/K5_13.CATPart').read_bytes())

    def test_first_and_not_second(self):
        edges = self.h.solid.edges.values()
        self.assertEqual(Counter(b.leading(self.book, e) for e in edges), {True: 14, None: 4})

    def test_read_on_the_second_curve_it_misses(self):
        """The same number on the second chart curve gives another point, here 70 mm away."""
        from math import dist
        far = []
        for f in (f for faces in self.h.solid.shells.values() for f in faces):
            for q in f.loops:
                for k, u in enumerate(q.uses):
                    e = self.h.solid.edges[u.edge]
                    w, names = b.in_space(self.book, e)
                    c = self.h.curves[u.curve]
                    far.append((names[0] == u.curve, dist(self.h.surfaces[f.tag].at(*c.at(e.stations[0][w][0])), self.h.places[e.start])))
        self.assertLess(max(d for first, d in far if first), 1e-9)
        self.assertGreater(max(d for first, d in far if not first), 10)

    def test_a_corner_between_samples_stays_between_them(self):
        face = next(s for s in self.h.surfaces.values() if s.kind == b.PLANE)
        line = b.Pcurve(1, b.LINE, 0, (0., 0.), (1., 0.), span=(0., 1.))
        self.assertAlmostEqual(b.nearest(face, line, face.at(5., 0.), (4., 6.)), 5, 9)        # outside of its stored span
        with self.assertRaises(b.Open):
            b.nearest(face, line, face.at(5., 0.), (1., 2.))

    def test_another_parameter_is_found(self):
        from dataclasses import replace
        e = next(e for e in self.h.solid.edges.values() if b.leading(self.book, e))
        w, _ = b.in_space(self.book, e)
        value, arc = e.stations[0][w]
        self.h.solid.edges[e.tag] = replace(e, stations=({**e.stations[0], w: (value+.01, arc)}, e.stations[1]))
        self.assertTrue(any('another parameter in space' in x for x in b.check(self.h, self.book)))

    def test_it_replaces_a_missing_station(self):
        """Without the station on the first chart curve the same limits follow."""
        from dataclasses import replace
        for e in list(self.h.solid.edges.values()):
            w, names = b.in_space(self.book, e)
            if b.leading(self.book, e):
                c = b.pcurve(self.book, names[0])
                bare = replace(e, stations=tuple({w: x[w]} for x in e.stations))
                self.assertEqual(b.mapped(self.book, bare, c)[:2], b.mapped(self.book, e, c)[:2])
                self.assertEqual(b.mapped(self.book, bare, c)[2], 'space')


class Inside(unittest.TestCase):
    """What the corners do not show. Found by a review of H-216."""
    @staticmethod
    def edge(bulge):
        """One edge on two planes at a right angle: a line, and a spline of 13 knots that leaves it in one interval only."""
        from types import SimpleNamespace as Any
        knots = tuple(float(k) for k in range(13))
        rows = tuple((k, 0., 1., 0., 0., bulge if k == 4 else 0.) for k in knots)
        faces = [Any(tag=t, loops=[Any(tag=t, uses=[Any(edge=1, curve=t)])]) for t in (5, 6)]
        return Any(solid=Any(shells={0: faces}), limits={(5, 0): (0., 12., ''), (6, 0): (12., 0., '')},
                   surfaces={5: b.Surface(5, b.PLANE, (0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
                             6: b.Surface(6, b.PLANE, (0., 0., 0.), (1., 0., 0.), (0., 0., 1.), (0., -1., 0.))},
                   curves={5: b.Pcurve(5, b.JET, 5, rows, knots=knots, span=(0., 12.)),
                           6: b.Pcurve(6, b.LINE, 6, (0., 0.), (1., 0.), span=(0., 12.))})

    def test_a_spline_that_is_wrong_between_two_knots(self):
        self.assertLess(b.apart(self.edge(0.), 1), 1e-7)
        self.assertGreater(b.apart(self.edge(.5), 1), .005)

    def test_a_sliver_says_nothing_about_its_sign(self):
        """Two long edges 0.0005 mm apart: nothing is reported. At 0.05 mm the wrong direction is."""
        from types import SimpleNamespace as Any
        for width, silent in ((5e-4, True), (.05, False)):
            lines = [b.Pcurve(1, b.LINE, 5, (0., 0.), (1., 0.)), b.Pcurve(2, b.LINE, 5, (10., 0.), (0., 1.)),
                     b.Pcurve(3, b.LINE, 5, (10., width), (-1., 0.)), b.Pcurve(4, b.LINE, 5, (0., width), (0., -1.))]
            h = Any(way=lambda q: [(c, 0., 10. if k % 2 == 0 else width) for k, c in enumerate(lines)])
            self.assertAlmostEqual(b._ring_area(h, None), 10*width, 12)
            self.assertEqual(abs(b._ring_area(h, None)) <= .001*b._ring_length(h, None), silent)

    def test_open_boundary_has_three_volumes(self):
        from dataclasses import replace
        book, h = b.shown(K5)
        self.assertLess(h.integrate()['spread'], 1e-6)
        cap = next(t for t, s in h.surfaces.items() if s.kind == b.PLANE)
        s = h.surfaces[cap]
        h.surfaces[cap], h.total = replace(s, origin=tuple(o+.1*z for o, z in zip(s.origin, s.z))), None
        self.assertGreater(h.integrate()['spread'], 1)
        self.assertTrue(any('do not close' in x for x in b.check(h)))

    def test_a_relation_that_is_not_read_does_not_stop_the_check(self):
        """Findings are returned, never raised. An edge has then no more room than any other."""
        book, h = b.shown(K5)
        e = next(e for e in h.solid.edges.values() if any(w in e.stations[1] and book.get(w).kind in b.WRAPPER for w in e.stations[0]))
        real, calls = b.relation, []

        def refused(*args):
            calls.append(args)
            raise b.Open('sampled map')
        b.relation = refused
        try:
            self.assertEqual(b._slack(book, e), 0.)
            self.assertEqual(b.check(h, book), [])
        finally:
            b.relation = real
        self.assertTrue(calls)

    def test_a_wider_tolerance_is_asked_for(self):
        """Corners 0.005 mm apart: a finding as it stands, none for a caller that allows 0.01, and all else is still looked at."""
        book, h = b.shown(K5)
        h.gap = .005
        self.assertTrue(any('corners apart' in x for x in b.check(h, book)))
        self.assertEqual(b.check(h, book, .01), [])
        h.total = dict(h.integrate(), volume=-1.)
        self.assertEqual(b.check(h, book, .01), ['the body encloses no positive volume'])

    def test_the_point_of_reference_does_not_matter(self):
        """Faces read once for several volumes are taken about one far point. A body with a gap must give the same numbers."""
        from dataclasses import replace
        book, h = b.shown(K5)
        cap = next(t for t, s in h.surfaces.items() if s.kind == b.PLANE)
        s = h.surfaces[cap]
        h.surfaces[cap] = replace(s, origin=tuple(o+.01*z for o, z in zip(s.origin, s.z)))
        near, h.total, h.memo = h.integrate(), None, {'origin': (9e3, -7e3, 5e3)}
        far = h.integrate()
        self.assertAlmostEqual(near['spread'], far['spread'], 4)
        self.assertAlmostEqual(near['volume'], far['volume'], 4)
        self.assertLess(b.dist(near['centroid'], far['centroid']), 1e-6)

    def test_infinite_station_ends_in_open(self):
        from struct import pack
        data = b'\x81\x05'+pack('<di', 1.7e308, 1)
        with self.assertRaises(b.Open):
            b.stations(b.Book({2: b.Record(2, b.STATION, 3, 0, 0, len(data), data)}, 0, 0, 0), 2)


class Cavity(unittest.TestCase):
    """The first four bits of a shell: 1 outside, 8 around a cavity. A zero byte can stand before them."""
    def shell(self, change):
        from dataclasses import replace
        book, h = b.shown(K5)
        tag = next(iter(h.solid.shells))
        r = book.records[tag]
        i = b.refs(r)[1]
        book.records[tag] = replace(r, data=r.data[:i]+change(r.data[i:]))
        return tag, b.solid(book, h.solid.tag), book

    def test_marks(self):
        tag, s, _ = self.shell(lambda d: d)
        self.assertEqual(s.inner, ())
        tag, s, _ = self.shell(lambda d: bytes([d[0] & 0xf0 | 8])+d[1:])
        self.assertEqual(s.inner, (tag,))
        for other in (0, 2, 9):
            with self.assertRaises(b.Open):
                self.shell(lambda d: bytes([d[0] & 0xf0 | other])+d[1:])

    def test_a_zero_byte_before_the_bits(self):
        _, s, book = self.shell(lambda d: b'\0'+d)
        self.assertEqual(b.check(b.shape(book, s), book), [])

    def test_a_cavity_must_be_negative(self):
        """A second shell inside: turned inside out it is a cavity, as it is it contradicts its mark."""
        from dataclasses import replace
        book, h = b.shown(K5)
        (tag, faces), = h.solid.shells.items()
        for member, silent in ((-1, True), (1, False)):
            small = [replace(f, member=f.member*member) for f in faces]
            two = replace(h, solid=replace(h.solid, shells={tag: faces, -1: small}, inner=(-1,)), total=None)
            size = two.integrate()
            size['volume'] = 1.                                  # the sum of both is zero here, only the marks are asked
            self.assertEqual(not any('marked as' in x for x in b.check(two)), silent)


class Controls(unittest.TestCase):
    """Each control keeps the record lengths, the references and all positions."""
    def setUp(self):
        self.bench = Bench()
        faces, = self.bench.shells().values()
        shape = self.bench.shape()
        self.wall = next(f for f in faces if shape.surfaces[f.tag].kind == b.CYLINDER)
        self.ring = next(f for f in faces if len(f.loops) == 2)
        self.faces = faces

    def findings(self):
        return b.check(self.bench.shape())

    def test_one_shell_bit(self):
        self.bench.member(self.wall.tag)
        bad = self.findings()
        self.assertEqual(sum('once each way' in x for x in bad), 4)
        self.assertFalse(any('open' in x or 'against' in x for x in bad))

    def test_all_shell_bits(self):
        """A body inside out passes every test of pairs. Only the volume tells."""
        for f in self.faces:
            self.bench.member(f.tag)
        self.assertEqual(self.findings(), ['the body encloses no positive volume'])
        self.assertAlmostEqual(self.bench.shape().integrate()['volume'], -172131.416529423, 8)

    def test_face_sign_alone_opens_its_loop(self):
        self.bench.sign(self.wall.tag)
        self.assertIn(f'loop {self.wall.loops[0].tag} is open', self.findings())

    def test_three_signs_together(self):
        """Face sign, loop sign and shell bit turned together: graph and pairs stay in order, geometry does not."""
        self.bench.sign(self.wall.tag)
        self.bench.loop_sign(self.wall.loops[0].tag)
        self.bench.member(self.wall.tag)
        bad = self.findings()
        self.assertEqual(bad, [f'loop {self.wall.loops[0].tag} runs against its face sign'])

    def test_one_edge_backwards(self):
        self.bench.bit(self.wall.loops[0].tag, 0, 0)
        bad = self.findings()
        self.assertTrue(any('is open' in x for x in bad) and any('once each way' in x for x in bad))

    def test_outer_and_inner_loop_exchanged(self):
        for q in self.ring.loops:
            r = self.bench.book.records[q.tag]
            self.bench.data[r.body+b.refs(r)[1]+1] ^= 0x11
        bad = self.findings()
        self.assertEqual(sum('against its face sign' in x for x in bad), 2)

    def test_radius_of_the_carrier_alone(self):
        r = self.bench.book.records[self.wall.surface]
        import struct
        at = r.body+41
        self.assertEqual(struct.unpack_from('<d', self.bench.data, at)[0], 15)
        struct.pack_into('<d', self.bench.data, at, 18.)
        bad = self.findings()
        self.assertTrue(any(x.startswith('corners apart by 18 mm') for x in bad), bad)      # the angle moves too

    def test_use_led_to_another_edge(self):
        """One byte leads a use one allocation further back. The edge it names is no neighbour."""
        loop = self.bench.book.records[self.wall.loops[0].tag]
        first = self.wall.loops[0].uses[0].edge
        i = 1
        for name in b.refs(loop)[0]:
            _, j = b.token(loop.tag, loop.data, i)
            if name == first and j-i == 1:
                self.bench.data[loop.body+i] += 4
                break
            i = j
        book = b.walk(bytes(self.bench.data))
        runs = b.circulation(b.solid(book, self.bench.tag))
        self.assertEqual(sorted(len(v) for v in runs.values()).count(1), 1)          # the edge that lost its use
        with self.assertRaisesRegex(b.Open, 'curve is not one of the edge'):
            self.bench.shape()

    def test_bits_one_and_two(self):
        """They move no corner here. Only the comparison with the stored parameters sees them."""
        for which in (1, 2):
            bench = Bench()
            bench.bit(self.wall.loops[0].tag, 1, which)
            book = b.walk(bytes(bench.data))
            bad = b.check(bench.shape(), book)
            self.assertEqual(len(bad), 1)
            self.assertIn(f'against bit {which}', bad[0])

    def test_other_half_of_a_circle(self):
        """Both halves share their ends. Corners, graph and pairs agree, the quarters of the edge do not."""
        h = self.bench.shape()
        q = next(q for q in self.ring.loops if not q.outer)
        lo, hi, how = h.limits[q.tag, 0]
        turn = 2*pi*h.curves[q.uses[0].curve].radius
        h.limits[q.tag, 0] = lo, hi-turn if hi > lo else hi+turn, how
        bad = b.check(h)
        self.assertTrue(any(x.startswith(f'edge {q.uses[0].edge} is stated 21.2') for x in bad), bad)

    def test_numbers_that_are_none(self):
        """Not a number, infinite and out of range end in Open, also in a list without members."""
        from struct import pack_into
        r = self.bench.book.records[self.wall.surface]
        for value in (float('nan'), float('inf'), 1e300):
            bench = Bench()
            pack_into('<d', bench.data, r.body, value)
            with self.assertRaises(b.Open):
                bench.shape()
        face = self.bench.book.records[self.wall.tag]
        self.bench.data[face.body] = 0x80
        with self.assertRaises(b.Open):
            self.bench.shape()

    def test_single_bytes_never_escape(self):
        """Every 23rd byte of the last body, set to three values. Anything but Open is an error of the reader."""
        first = self.bench.book.records[self.faces[0].tag].start-400
        read = 0
        for at in range(first, self.bench.book.end, 23):
            for value in (0, 0x80, 0xff):
                data = bytearray(self.bench.stream)
                data[at] = value
                try:
                    book = b.walk(bytes(data))
                    b.check(b.shape(book, b.solid(book, self.bench.tag)), book)
                    read += 1
                except b.Open:
                    continue
        self.assertGreater(read, 20)

    def test_the_run_is_counted(self):
        """Number and size of the preface must both hold, later marks before them change nothing, a step may go back (H-239, H-240)."""
        stream = b.extents(K5)[0]
        book = b.walk(stream)
        at = 5
        for _ in range(2):
            at += 4+int.from_bytes(stream[at:at+4], 'little')
        count, listed, begin = b.preface(stream, at)
        self.assertEqual((count, listed, begin), (len(book.records), book.listed, book.begin))
        self.assertEqual(b.visible(book), b.current(book, b.extents(K5)[2]))

        def made(front, run, size=None):
            out = stream[5:at]+front+b'\x17\0\xa8\6\x7a'+bytes(4)+(len(run) if size is None else size).to_bytes(4, 'little')+run
            return b'\1'+len(out).to_bytes(4, 'little')+out

        # Three empty records: 5, then back to 3 (-1-1), then on to 9.
        run = b'\xb2\3\x5b\0'+bytes([5 << 2 | 1])+b'\xb2\3\x5b\0'+bytes([1 << 2 | 3])+b'\xb2\3\x5b\0'+bytes([6 << 2 | 1])
        number = lambda n: bytes([128+n])
        for front in (b'\xb5\x75%b%b%b', b'\xb5\x77%b%b%b', b'\xbf\x77%b%b%b', b'\6\xb5\x75\1%b%b%b', b'\x08\xb5\x75\xc1\7\4\0\0\0%b\0%b%b',
                      b'\x08\xb5\x75\xc1\7'+bytes(range(60, 68))+b'\4\0\0\0%b\0%b%b', b'\x08\xb5\x75\xc1\x0f'+bytes(range(60, 78))+b'\4\0\0\0%b\0%b%b\0'):
            with self.subTest(front=front[:5]):
                new = b.walk(made(front % (number(3), number(1), number(9)), run))
                self.assertEqual((sorted(new.records), new.listed), ([3, 5, 9], (9,)))
        plain = b'\xb5\x75%b%b%b'
        for n, size in ((2, None), (4, None), (3, len(run)-1), (3, len(run)+1)):
            with self.subTest(n=n, size=size), self.assertRaises(b.Open):
                b.walk(made(plain % (number(n), number(1), number(9)), run, size))
        twice = run[:10]+b'\xb2\3\x5b\0'+bytes([2 << 2 | 1])        # 5, 3, 5
        with self.assertRaisesRegex(b.Open, 'allocation step'):
            b.walk(made(plain % (number(3), number(1), number(9)), twice))
        # Flag 0B: two more bytes behind the step, which belong to nothing that is known.
        new = b.walk(made(plain % (number(1), number(1), number(5)), b'\xb4\x0b\x5e\1'+bytes([5 << 2 | 1, 7, 9])+b'\x80'))
        self.assertEqual((new.records[5].data, new.records[5].flags), (b'\x80', 11))

    def test_older_stream_is_refused(self):
        with self.assertRaises(b.Open):
            b.walk(b'\x01'+(20).to_bytes(4, 'little')+bytes(20))
        with self.assertRaises(b.Open):
            b.walk(b'OSMX')


@unittest.skipUnless(os.getenv('CATRE_DEV206') and os.getenv('CATRE_MANIFEST206'), 'no development parts')
class Development(unittest.TestCase):
    def test_survey(self):
        want = json.loads((ROOT/'state/h206.json').read_text())['survey']
        self.assertEqual(survey(os.environ['CATRE_DEV206'], os.environ['CATRE_MANIFEST206']), want)


if __name__ == '__main__':
    unittest.main()
