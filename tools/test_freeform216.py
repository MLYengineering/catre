"""H-216. Freeform carriers and chart curves from bytes made here. Standard library only, no CAD file."""
from math import atan, cos, dist, pi, sin, sqrt
import os
from pathlib import Path
from struct import pack
import unittest

from tools import brep206 as b, freeform216 as ff

KNOTS = (0., 2., 5.)


def record(kind, data, tag=1):
    return b.Record(tag, kind, 3, 0, 0, len(data), data)


def normal_by_steps(s, u, v, e=1e-5):
    du = tuple((p-q)/(2*e) for p, q in zip(s.at(u+e, v), s.at(u-e, v)))
    dv = tuple((p-q)/(2*e) for p, q in zip(s.at(u, v+e), s.at(u, v-e)))
    return b.cross(du, dv)


def ball_bytes(swap=False, angle=pi/2, radius=2., turn=4., knots=KNOTS):
    """The round of a rim: the centre runs on a circle of radius `turn`, one rail below it, one outside."""
    lanes = [[], [], []]
    for u in knots:
        c, s = cos(u/turn), sin(u/turn)
        ring = [(c, s, 0.), (-s/turn, c/turn, 0.), (-c/turn**2, -s/turn**2, 0.)]
        for k, e in enumerate(ring):
            centre = tuple(turn*x for x in e)
            low = (*centre[:2], -radius if k == 0 else 0.)
            out = tuple((turn+radius)*x for x in e)
            rails = (out, low) if swap else (low, out)
            lanes[k].append((*rails[0], *rails[1], *centre, angle if k == 0 else 0.))
    body = pack('<3I', len(knots), 5, len(knots))+b'\4'+pack(f'<{len(knots)}d', *knots)+b'\1'
    body += b''.join(pack('<10d', *row) for lane in lanes for row in lane)
    return body+pack('<5d', knots[0], knots[-1], 0., radius, radius)+pack('<i', 1)+pack('<2d', 0., radius)+b'\1\0\0'


class RollingBall(unittest.TestCase):
    def test_it_is_the_torus(self):
        fine = tuple(5*k/16 for k in range(17))
        s = ff.carrier(None, record(ff.BALL, ball_bytes(knots=fine)), ())
        self.assertEqual(s.domain, (0., 5., 0., 2.))
        for u, v in ((.3, .2), (2.9, 1.), (4.7, 1.9)):
            x, y, z = s.at(u, v)
            self.assertAlmostEqual(sqrt((sqrt(x*x+y*y)-4)**2+z*z), 2, 7)
            self.assertLess(dist(s.jacobian(u, v), normal_by_steps(s, u, v)), 1e-6)
        self.assertLess(dist(s.at(0., 0.), (4., 0., -2.)), 1e-12)
        self.assertLess(dist(s.at(0., 2.), (6., 0., 0.)), 1e-12)

    def test_exchanged_rails_turn_the_normal_and_move_the_corners(self):
        a, c = (ff.carrier(None, record(ff.BALL, ball_bytes(swap)), ()) for swap in (False, True))
        self.assertLess(dist(a.at(1., 0.), c.at(1., 2.)), 1e-12)
        self.assertGreater(dist(a.at(1., 0.), c.at(1., 0.)), 2)
        self.assertLess(sum(x*y for x, y in zip(a.jacobian(1., 1.), c.jacobian(1., 1.))), 0)

    def test_runs_out_to_nothing(self):
        """Angle zero: both rails meet. Every v is one point there and no number breaks."""
        row = [0., 0., -2., 0., 0., -2., 0., 0., 0., 0.]
        rows = ((tuple(row), (1., 0, 0, 1., 0, 0, 1., 0, 0, .1), (0.,)*10),
                ((5., 0., -2., 5+2*sin(.5), 0., -2*cos(.5), 5., 0., 0., .5), (1., 0, 0, 1+.2*cos(.5), 0, .2*sin(.5), 1., 0, 0, .1), (0.,)*10))
        s = ff.Ball(1, (0., 5.), rows, 2., (0., 5., 0., 2.))
        self.assertLess(dist(s.at(0., 0.), s.at(0., 2.)), 1e-12)
        self.assertEqual(len([x for x in s.jacobian(0., 1.) if x == x]), 3)

    def test_a_ball_that_does_not_touch(self):
        data = bytearray(ball_bytes())
        data[13+24+1:13+24+9] = pack('<d', 9.)
        with self.assertRaisesRegex(b.Open, 'does not touch'):
            ff.carrier(None, record(ff.BALL, bytes(data)), ())


def patch_bytes(grid, weight=None, degree=(2, 1), knots=((0., 1.), (0., 3.))):
    out = b''
    for p, k in zip(degree, knots):
        out += pack('<2I', p, len(k))+b'\4'+pack(f'<{len(k)}d', *k)+b'\1'
    out += pack('<H', bool(weight))+b''.join(pack('<3d', *p) for row in grid for p in row)
    return out+(b''.join(pack('<d', w) for row in weight for w in row) if weight else b'')+bytes(152)


class Patch(unittest.TestCase):
    """A quarter of a cylinder, radius 5 and length 3, as a rational patch."""
    GRID = [[(5., 0., 0.), (5., 0., 3.)], [(5., 5., 0.), (5., 5., 3.)], [(0., 5., 0.), (0., 5., 3.)]]
    WEIGHT = [[1., 1.], [sqrt(.5)]*2, [1., 1.]]

    def test_exact_circle(self):
        s = ff.carrier(None, record(ff.PATCH, patch_bytes(self.GRID, self.WEIGHT)), ())
        for u, v in ((0., 0.), (.2, 1.), (.77, 2.5)):
            x, y, z = s.at(u, v)
            self.assertAlmostEqual(sqrt(x*x+y*y), 5, 12)
            self.assertAlmostEqual(z, v, 12)
        self.assertLess(dist(s.jacobian(.3, 1.), normal_by_steps(s, .3, 1.)), 1e-6)
        self.assertEqual(s.turns, (None, None))

    def test_exchanged_directions(self):
        """The same numbers with the directions of the grid exchanged are another surface."""
        flat = [p for row in self.GRID for p in row]
        turned = ff.carrier(None, record(ff.PATCH, patch_bytes([flat[:3], flat[3:]], None, (1, 2), ((0., 3.), (0., 1.)))), ())
        right = ff.carrier(None, record(ff.PATCH, patch_bytes(self.GRID)), ())
        self.assertGreater(dist(turned.at(0., 1.), right.at(0., 3.)), 1)

    def test_closed_patch_knows_its_turn(self):
        ring = [[(cos(a), sin(a), z) for a in (0, 2, 4, 0)] for z in (0., 1.)]
        s = ff.carrier(None, record(ff.PATCH, patch_bytes(ring, None, (1, 1), ((0., 1.), (1., 2., 3., 4.)))), ())
        self.assertEqual(s.turns, (None, 3.))

    def test_sheared_list_is_refused(self):
        with self.assertRaises(b.Open):
            ff.carrier(None, record(ff.PATCH, patch_bytes(self.GRID)[:100]), ())


def spline_bytes(knots, poles, degree=3, lead=0, spans=None, last=None):
    n = len(knots)
    data = b'\0\0'+pack('<2I', degree, n)+(b'\0'+pack('<I', lead) if lead else b'\4')+pack(f'<{n}d', *knots)+b'\1'
    data += b''.join(pack('<2d', *p) for p in poles)+b'\1\0'
    spans = spans or n-1-lead
    last = last or knots[lead+spans]-knots[lead+spans-1]
    return data+pack('<2I', spans, 0)+b'\0\0'+pack('<3d', last, 1., 0.)+b'\0\xfe\xff'


class Curves(unittest.TestCase):
    def test_spline(self):
        line = [(t, 2*t) for t in (0., 1/3, 1., 5/3, 2.)]                # Greville points, so a straight line
        c = ff.curve(record(0x21, b''), 7, spline_bytes((0., 1., 2.), line))
        for t in (0., .4, 1., 1.9, 2.):
            self.assertAlmostEqual(c.at(t)[0], t, 12)
            self.assertAlmostEqual(c.slope(t)[1], 2, 11)
        self.assertEqual((c.span, c.parameter(.25, 2)), ((0., 2.), 1.25))

    def test_leading_knots_stay_outside_the_span(self):
        line = [(t, 0.) for t in (0., 1/3, 1., 2., 8/3, 3.)]
        c = ff.curve(record(0x21, b''), 7, spline_bytes((0., 1., 2., 3.), line, lead=1, spans=1))
        self.assertEqual((c.span, c.parameter(.5, 1)), ((1., 2.), 1.5))

    def test_great_circle(self):
        """A plane through the centre of a unit sphere, tilted by 45 degrees."""
        shift, scale, tilt, phase = .3, 1., 1., .4
        data = pack('<4d', 0., 1., -1., 1.)+b'\x41\1\0\x81'+pack('<3d', shift, 1., 0.)+b'\x41\7\0'+pack('<5d', scale, tilt, -1/scale, phase, 0.)
        c = ff.curve(record(0x1d, b''), 7, data)
        points = []
        for t in (0., .5, 1.1, 2.):
            u, v = c.at(t)
            self.assertAlmostEqual(v, atan(cos(phase-t)), 12)
            points.append((cos(v)*cos(u), cos(v)*sin(u), sin(v)))
        n = b.cross(points[0], points[1])
        for p in points[2:]:
            self.assertAlmostEqual(sum(x*y for x, y in zip(n, p)), 0, 12)

    def test_circle_with_its_own_factor(self):
        c = ff.curve(record(0x19, b''), 7, pack('<5d', 1., 2., 3., 0., 6.)+b'\0'+pack('<2d', -1., 4.))
        self.assertAlmostEqual(c.at(3*pi/2)[1], -1, 12)
        self.assertAlmostEqual(c.slope(0.)[1], -1, 12)


class Sweeps(unittest.TestCase):
    PLANE = b.Surface(1, b.PLANE, (0., 0., 0.), (1., 0., 0.), (0., 0., 1.), (0., -1., 0.))

    def test_extrusion_and_revolution(self):
        line = b.Pcurve(2, b.LINE, 1, (2., 0.), (0., 1.), span=(0., 4.))
        pull = ff.Swept(3, 0x2c, self.PLANE, line, (0., 4., 0., 5.), way=(0., 1., 0.))
        self.assertEqual(pull.at(1., 3.), (2., 3., 1.))                    # u along the profile, v the distance
        self.assertLess(dist(pull.jacobian(1., 3.), normal_by_steps(pull, 1., 3.)), 1e-6)
        turn = ff.Swept(3, 0x2d, self.PLANE, line, (0., 4., 0., 6.), scale=2.)
        x, y, z = turn.at(1., pi)
        self.assertLess(dist((x, y, z), (0., 2., 1.)), 1e-12)
        self.assertLess(dist(turn.jacobian(1., .7), normal_by_steps(turn, 1., .7)), 1e-6)


class RuledAndOffset(unittest.TestCase):
    @staticmethod
    def cone(r=3., swap=False):
        """Lines from a circle of radius r at z = 0 to one of radius r+3 at z = 4. They are 5 long."""
        knots, lanes = tuple(k/8 for k in range(17)), [[], [], []]
        for u in knots:
            for k, (x, y) in enumerate(((cos(u), sin(u)), (-sin(u), cos(u)), (-cos(u), -sin(u)))):
                low, top = (r*x, r*y, 0.), ((r+3)*x, (r+3)*y, 4. if k == 0 else 0.)
                lanes[k].append(top+low if swap else low+top)
        body = pack('<3I', 17, 5, 17)+b'\4'+pack('<17d', *knots)+b'\1'+b''.join(pack('<6d', *row) for lane in lanes for row in lane)
        return record(0x39, body+pack('<6d', 0., 2., 0., 5., 0., 5.))

    def test_ruled_is_the_cone(self):
        s = ff.carrier(None, self.cone(), ())
        for u, v in ((.3, .2), (1.1, 2.5), (1.9, 4.8)):
            x, y, z = s.at(u, v)
            self.assertAlmostEqual(z, .8*v, 9)
            self.assertAlmostEqual(sqrt(x*x+y*y), 3+.6*v, 7)
            self.assertLess(dist(s.jacobian(u, v), normal_by_steps(s, u, v)), 1e-6)
        turned = ff.carrier(None, self.cone(swap=True), ())
        self.assertGreater(dist(turned.at(1., 0.), s.at(1., 0.)), 4.9)

    def test_a_class_40_names_its_guide(self):
        g = self.cone()
        book = b.Book({1: g}, 0, 0, 0)
        data = b'\x82\x09\x05\1\0'                          # from record 3: two back, one back
        s = ff.carrier(book, b.Record(3, 0x40, 3, 0, 0, len(data), data), ())
        self.assertEqual(s.at(1., 2.), ff.carrier(None, g, ()).at(1., 2.))

    def test_offset(self):
        """Two outward of a cone with half angle atan(3/4): the distance from every ruling is two."""
        base = ff.carrier(None, self.cone(), ())
        s = ff.Offset(4, base, 2., base.domain)
        for u, v in ((.3, .2), (1.1, 2.5), (1.9, 4.8)):
            x, y, z = s.at(u, v)
            self.assertAlmostEqual(abs(.8*(sqrt(x*x+y*y)-3)-.6*z), 2, 7)
            self.assertLess(dist(s.jacobian(u, v), normal_by_steps(s, u, v)), 1e-5)
        other = ff.Offset(4, base, -2., base.domain)
        self.assertAlmostEqual(dist(s.at(1., 1.), other.at(1., 1.)), 4, 9)


class ReviewOfH216(unittest.TestCase):
    def test_angle_that_is_not_between_the_rails(self):
        ff.carrier(None, record(ff.BALL, ball_bytes()), ())
        for angle in (pi/2+1e-3, pi/2-1e-3):
            with self.assertRaises(b.Open):
                ff.carrier(None, record(ff.BALL, ball_bytes(angle=angle)), ())

    def test_slope_of_the_angle(self):
        data = bytearray(ball_bytes())
        at = 13+8*3+1+80*3+72                                    # first derivative of the angle at the first knot
        self.assertEqual(data[at:at+8], pack('<d', 0.))
        data[at:at+8] = pack('<d', .01)
        with self.assertRaises(b.Open):
            ff.carrier(None, record(ff.BALL, bytes(data)), ())

    def test_sweep_is_cut_at_the_knots_under_its_profile(self):
        """A straight profile on a zigzag of 40 knots. Without the cuts its length comes out wrong."""
        knots = tuple(float(k) for k in range(41))
        grid = [[(k, k % 2, 0.), (k, k % 2, 1.)] for k in range(41)]
        base = ff.carrier(None, record(ff.PATCH, patch_bytes(grid, None, (1, 1), (knots, (0., 1.)))), ())
        line = b.Pcurve(2, b.LINE, 1, (0., .5), (1., 0.), span=(0., 40.))
        s = ff.Swept(3, 0x2c, base, line, (0., 40., 0., 1.), way=(0., 0., 1.))
        self.assertEqual([round(x, 9) for x in s.breaks[0]], list(knots))
        area = sum((q-p)/2*w*dist(s.jacobian((p+q)/2+x*(q-p)/2, .5), (0., 0., 0.))
                   for p, q in zip(s.breaks[0], s.breaks[0][1:]) for x, w in b.GAUSS[8])
        self.assertAlmostEqual(area, 40*sqrt(2), 9)

    def test_curved_line_across_knots(self):
        circle = b.Pcurve(1, b.CIRCLE, 0, (0., 0.), radius=2., span=(0., 4*pi))
        found = sorted(b.crossings(circle, 0., 4*pi, ((1.,), (0., 1.))))
        self.assertEqual([round(t/2*180/pi, 6) for t in found], [30, 60, 150, 180, 300])

    def test_a_surface_that_names_itself(self):
        data = b'\x01'+pack('<5d', 1., 0., 0., 1., 1.)
        book = b.Book({3: b.Record(3, 0x31, 3, 0, 0, len(data), data)}, 0, 0, 0)
        with self.assertRaises(b.Open):
            b.surface(book, 3)

    def test_arc_number_without_knots(self):
        c = ff.Ellipse(1, 7, (0., 1.))
        self.assertEqual(c.parameter(.5, 1), .5)
        with self.assertRaises(b.Open):
            c.parameter(.5, 7)


class PlaneCurves(unittest.TestCase):
    def test_circle_with_its_own_factor_is_a_circle(self):
        """Backwards with the factor -1. Other code may rely on the one class for all circles."""
        body = pack('<5d', 1., 2., 3., 0., 6.)+b'\0'+pack('<2d', -1., 0.)
        c = ff.curve(record(0x19, b''), 7, body)
        self.assertEqual(c, b.Pcurve(1, b.CIRCLE, 7, (1., 2.), radius=3., turn=-1, span=(0., 6.)))
        self.assertLess(dist(c.at(pi/2*3), (1., -1.)), 1e-12)

    def test_ellipse(self):
        """On both half axes after a quarter of the angle, whose parameter is not a length."""
        from math import hypot
        size = hypot(5, 2)
        body = pack('<2d', 1., 1.)+b'\5\5'+pack('<7d', 5., 2., pi/2, 0., 3*size, 1., 0.)
        c = ff.curve(record(0x1a, b''), 7, body)
        self.assertLess(dist(c.at(0.), (1., 6.)), 1e-12)
        self.assertLess(dist(c.at(pi/2*size), (-1., 1.)), 1e-12)
        step = tuple((p-q)/2e-6 for p, q in zip(c.at(2+1e-6), c.at(2-1e-6)))
        self.assertLess(dist(c.slope(2), step), 1e-8)
        with self.assertRaises(b.Open):
            ff.curve(record(0x1a, b''), 7, body[:16]+b'\5\4'+body[18:])


@unittest.skipUnless(os.getenv('CATRE_DEV206'), 'no development parts')
class Native(unittest.TestCase):
    """The same three mistakes on native bodies. Each must fail at the corners, not only in the volume."""
    @classmethod
    def setUpClass(cls):
        """The first three visible bodies with each kind, in files below 700 kB, by digest."""
        cls.found = {k: [] for k in ('rolling ball', 'patch', 'extrusion')}
        for path in sorted(Path(os.environ['CATRE_DEV206']).iterdir()):
            if all(len(v) == 3 for v in cls.found.values()):
                break
            if path.stat().st_size > 700_000:
                continue
            try:
                stream, _, history = b.extents(path.read_bytes())
                book = b.walk(stream)
                shown = b.current(book, history)
            except b.Open:
                continue
            for tag in shown[:1]:
                try:
                    h = b.shape(book, b.solid(book, tag))
                except b.Open:
                    continue
                for kind, rows in cls.found.items():
                    if len(rows) < 3 and any(b.NAMES[s.kind] == kind for s in h.surfaces.values()):
                        rows.append((book, tag))

    def gaps(self, kind, change=None):
        old = ff.carrier
        if change:
            ff.carrier = lambda *a: change(old(*a))
        try:
            out = []
            for book, tag in self.found[kind]:
                try:
                    out.append(b.shape(book, b.solid(book, tag)).gap)
                except b.Open:
                    self.assertIsNotNone(change)        # only a changed body may be refused
                    out.append(float('inf'))
            return out
        finally:
            ff.carrier = old

    def test_mistakes(self):
        from dataclasses import replace

        def rails(s):
            return replace(s, rows=tuple(tuple((*r[3:6], *r[:3], *r[6:]) for r in k) for k in s.rows)) if s.kind == ff.BALL else s

        def scale(s):
            return replace(s, width=2*s.width) if s.kind == ff.BALL else s

        def grid(s):
            return replace(s, poles=tuple(r[::-1] for r in s.poles)) if s.kind == ff.PATCH else s

        def axes(s):
            return replace(s, way=tuple(-x for x in s.way)) if s.kind == 0x2c else s
        for kind, wrong in (('rolling ball', rails), ('rolling ball', scale), ('patch', grid), ('extrusion', axes)):
            with self.subTest(wrong.__name__):
                right, bad = self.gaps(kind), self.gaps(kind, wrong)
                self.assertGreaterEqual(len(right), 2)
                self.assertLess(max(right), .001)
                self.assertGreater(min(bad), .01, bad)


class Strips(unittest.TestCase):
    """Integrals ask for a point and a normal a million times, always many along u at one v. That way gives the same."""
    def same(self, s, us, v):
        held = {}
        for w in (v, v+.3):
            both = s.strip(w, held)
            for u in us:
                for a, b in zip(both(u), s.both(u, w)):
                    for x, y in zip(a, b):
                        self.assertAlmostEqual(x, y, delta=1e-12*max(1, abs(y)))

    def test_on_a_patch_with_and_without_weights(self):
        flat = (0., 0., 0., 0., 2., 5., 5., 5., 5.), (0., 0., 0., 3., 4., 4., 4.)
        for weight in (lambda i, k: 1., lambda i, k: 1+.1*i+.05*k):
            poles = tuple(tuple((w*i*2., w*(k*3.+i*i*.1), w*((i-2)*(k-1)*.7), w) for k in range(4) for w in [weight(i, k)]) for i in range(5))
            s = ff.Patch(1, (3, 2), flat, poles, (0, 5, 0, 4))
            self.same(s, (0., .7, 2., 3.1, 5.), 1.2)
            self.same(s, (1.5,), 3.5)
            for u, v in ((0., 0.), (2.5, 3.2), (5., 4.)):
                self.assertEqual(max(abs(x-y) for x, y in zip(s.at(u, v), s.derive(u, v)[0])) < 1e-12, True)

    def test_on_planes_and_what_turns(self):
        from tools import brep206
        x, y, z = (.6, .8, 0.), (0., 0., 1.), (.8, -.6, 0.)
        for kind, radius, minor in ((brep206.PLANE, 0, 0), (brep206.CYLINDER, 7, 0), (brep206.CONE, 7, 0), (brep206.SPHERE, 0, 4), (brep206.TORUS, 9, 2)):
            self.same(brep206.Surface(1, kind, (1., 2., 3.), x, y, z, float(radius), float(minor), .4, (7., 2.)), (-3., 0., 1.1, 20.), .9)


class Rails(unittest.TestCase):
    """Class 16, a curve in space that an extrusion carries on."""
    poles = tuple((float(k), k*k*.5, 3.-k) for k in range(6))

    def made(self, lo=0., hi=2., one=1.):
        return pack('<3B2dB18d2B4d2B', 21, 9, 12, 1., 3., 1, *(x for p in self.poles for x in p), 5, 5, lo, hi, one, 0., 0, 7)

    def test_it_is_read_and_carried_on(self):
        c = ff.rail(b.Record(1, 0x16, 0, 0, 0, 0, self.made()))
        self.assertEqual((c.span, c.at(1.)), ((1., 3.), self.poles[0]))
        for x, y in zip(c.at(3.), self.poles[-1]):
            self.assertAlmostEqual(x, y)
        wall = ff.Swept(2, 0x2c, ff.Space(), c, (1, 3, -1e7, 1e7), way=(0., 0., 1.))
        here, du, dv = wall.derive(2., 4.)
        self.assertEqual((here[:2], here[2]-c.at(2.)[2], dv), (c.at(2.)[:2], 4, (0., 0., 1.)))
        step = [(y-x)/2e-5 for x, y in zip(wall.at(2-1e-5, 4.), wall.at(2+1e-5, 4.))]
        self.assertLess(max(abs(x-y) for x, y in zip(step, du)), 1e-6)

    def test_other_forms_are_refused(self):
        for d in (self.made()[:-1], self.made(one=2.)):
            with self.assertRaises(b.Open):
                ff.rail(b.Record(1, 0x16, 0, 0, 0, 0, d))


if __name__ == '__main__':
    unittest.main()
