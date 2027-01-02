"""H-224: solids without features. Synthetic bodies worked out by hand, and parts written here whose features were taken away."""
from collections import defaultdict
import json
import os
from math import cos, dist, pi, sin
from pathlib import Path
from shutil import which
import struct
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from catre import studio
from tools import brep206, native212, place198, solid224
from tools.brep206 import CIRCLE, LINE, PLANE, SPHERE, Pcurve, Surface
from tools.freeform216 import Ball, Patch, Spline, Swept
from tools.native212 import LINK
from tools.test_body224 import LIST
from tools.test_native212 import BLOCK, POCKET, plan

ROOT = Path(__file__).resolve().parents[1]
X, Y, Z = (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)


# ---------------------------------------------------------------- bodies by hand

def line(a, b):
    size = dist(a, b)
    return Pcurve(0, LINE, 0, tuple(a), tuple((y-x)/size for x, y in zip(a, b)), span=(0., size)), 0., size


def ring(*corners):
    return [line(a, b) for a, b in zip(corners, corners[1:]+corners[:1])]


def arc(centre, radius, a, b):
    """From angle a to angle b."""
    turn = 1 if b > a else -1
    return Pcurve(0, CIRCLE, 0, tuple(centre), radius=radius, turn=turn, span=(0., 9.)), turn*a*radius, turn*b*radius


def flat(origin, x, y):
    return Surface(0, PLANE, tuple(map(float, origin)), x, y, brep206.cross(x, y))


class Hand:
    """What tools.solid224 asks of a placed solid, for faces given as (surface, side, [loop of (curve, from, to)], [loops with a pole])."""
    def __init__(self, faces):
        self.surfaces, self.curves, self.limits, self.jumps, self.faces = {}, {}, {}, defaultdict(list), []
        for n, (s, member, rings) in enumerate(faces, 1):
            self.surfaces[n], loops = s, []
            for r, way in enumerate(rings):
                tag, uses = 100*n+r, []
                for c, a, b, *pole in way:
                    if pole:
                        self.jumps[tag].append((c, a, b))
                        continue
                    key = 1000*n+10*r+len(uses)
                    self.curves[key], self.limits[tag, len(uses)] = c, (a, b, 'hand')
                    uses.append(SimpleNamespace(curve=key, edge=key))
                loops.append(SimpleNamespace(tag=tag, outer=r == 0, uses=uses))
            self.faces.append(SimpleNamespace(tag=n, sign=1, member=member, loops=loops))

    def way(self, q):
        return [(self.curves[u.curve], *self.limits[q.tag, k][:2]) for k, u in enumerate(q.uses)]+self.jumps[q.tag]

    def data(self, volume, area, *lumps):
        shells = [[solid224.face(self, f) for f in self.faces[a:b]] for a, b in lumps or [(0, None)]]
        return json.loads(json.dumps(dict(shells=shells, volume=volume, area=area, faces=len(self.faces), box=None, bodies=1)))


def rounded(r=3.):
    """A block of 20 x 10 x 10 with one edge rounded by a rolling ball."""
    end = lambda: [line((0, 0), (10, 0)), line((10, 0), (10, 10-r)), arc((10-r, 10-r), r, 0, pi/2), line((10-r, 10), (0, 10)), line((0, 10), (0, 0))]
    row = lambda x: ((x, 10-r, 10., x, 10., 10-r, x, 10-r, 10-r, pi/2), (1., 0, 0, 1., 0, 0, 1., 0, 0, 0), (0.,)*10)
    ball = Ball(0, (0., 7., 20.), tuple(map(row, (0., 7., 20.))), r*pi/2, (0., 20., 0., r*pi/2))
    return Hand([(flat((0, 0, 0), X, Y), -1, [ring((0, 0), (20, 0), (20, 10), (0, 10))]), (flat((0, 0, 0), Z, X), -1, [ring((0, 0), (10, 0), (10, 20), (0, 20))]),
                 (flat((0, 0, 10), X, Y), 1, [ring((0, 0), (20, 0), (20, 10-r), (0, 10-r))]), (flat((0, 10, 0), Z, X), 1, [ring((0, 0), (10-r, 0), (10-r, 20), (0, 20))]),
                 (flat((0, 0, 0), Y, Z), -1, [end()]), (flat((20, 0, 0), Y, Z), 1, [end()]),
                 (ball, 1, [ring((0, 0), (20, 0), (20, r*pi/2), (0, r*pi/2))])]), 2000-(1-pi/4)*r*r*20


def running_out(r=3.):
    """The same block. The ball gets smaller along the edge, and at the far end nothing is left of the round."""
    row = lambda x, q: ((x, 10-q, 10., x, 10., 10-q, x, 10-q, 10-q, pi/2), (1., r/20, 0, 1., 0, r/20, 1., r/20, r/20, 0), (0.,)*10)
    ball, w = Ball(0, (0., 20.), (row(0., r), row(20., 0.)), 4., (0., 20., 0., 4.)), 4.
    near = [line((0, 0), (10, 0)), line((10, 0), (10, 10-r)), arc((10-r, 10-r), r, 0, pi/2), line((10-r, 10), (0, 10)), line((0, 10), (0, 0))]
    return Hand([(flat((0, 0, 0), X, Y), -1, [ring((0, 0), (20, 0), (20, 10), (0, 10))]), (flat((0, 0, 0), Z, X), -1, [ring((0, 0), (10, 0), (10, 20), (0, 20))]),
                 (flat((0, 0, 10), X, Y), 1, [ring((0, 0), (20, 0), (20, 10), (0, 10-r))]), (flat((0, 10, 0), Z, X), 1, [ring((0, 0), (10-r, 0), (10, 20), (0, 20))]),
                 (flat((0, 0, 0), Y, Z), -1, [near]), (flat((20, 0, 0), Y, Z), 1, [ring((0, 0), (10, 0), (10, 10), (0, 10))]),
                 (ball, 1, [[line((0, 0), (20, 0)), (*line((20, 0), (20, w)), 'pole'), line((20, w), (0, w)), line((0, w), (0, 0))]])]), 2000-(1-pi/4)*r*r*20/3


def extruded(profile, lo, hi, area, height=7., turn=False):
    """A cylinder over a closed outline: one or more chart curves in the plane z = 0, each from lo to hi, the material on their left."""
    faces = []
    for k, (c, a, b) in enumerate(zip(profile, lo, hi)):
        s = Swept(0, 0x2c, flat((0, 0, 0), X, Y), c, (min(a, b), max(a, b), 0., height), way=Z)
        side = 1 if b > a else -1
        rim = [(a, 0.), (b, 0.), (b, height), (a, height)]
        faces.append((s, side, [ring(*(rim if b > a else [rim[1], rim[0], rim[3], rim[2]]))]))
    edges = list(zip(profile, lo, hi))
    faces += [(flat((0, 0, 0), X, Y), -1, [edges]), (flat((0, 0, height), X, Y), 1, [edges])]
    return Hand(faces), area*height


def blob(n=30):
    """A closed outline of two splines through points of a wavy circle, and its area by the shoelace over many points."""
    def piece(a, b):
        t = [a+(b-a)*k/n for k in range(n+1)]
        r, dr = (lambda q: 8+cos(3*q)), (lambda q: -3*sin(3*q))
        d2 = lambda q: -9*cos(3*q)
        rows = [(r(q)*cos(q), r(q)*sin(q), dr(q)*cos(q)-r(q)*sin(q), dr(q)*sin(q)+r(q)*cos(q),
                 (d2(q)-r(q))*cos(q)-2*dr(q)*sin(q), (d2(q)-r(q))*sin(q)+2*dr(q)*cos(q)) for q in t]
        return Pcurve(0, brep206.JET, 0, tuple(rows), span=(a, b), knots=tuple(t))
    return [piece(0., pi), piece(pi, 2*pi)], [0., pi], [pi, 2*pi], pi*64.5


def octant(r=6.):
    """An eighth of a ball. Its round face has a pole, where the chart goes on along v = r pi / 2."""
    s, q = Surface(0, SPHERE, (0., 0., 0.), X, Y, Z, 0., r, scale=(r, r)), r*pi/2
    quarter = [line((0, 0), (r, 0)), arc((0, 0), r, 0, pi/2), line((0, r), (0, 0))]
    return Hand([(s, 1, [[line((0, 0), (q, 0)), line((q, 0), (q, q)), (*line((q, q), (0, q)), 'pole'), line((0, q), (0, 0))]]),
                 (flat((0, 0, 0), X, Y), -1, [quarter]), (flat((0, 0, 0), Y, Z), -1, [quarter]), (flat((0, 0, 0), Z, X), -1, [quarter])]), pi*r**3/6


def box(at, size, way=1):
    (x, y, z), (a, b, c) = at, size
    return [(flat((x, y, z), X, Y), -way, [ring((0, 0), (a, 0), (a, b), (0, b))]), (flat((x, y, z+c), X, Y), way, [ring((0, 0), (a, 0), (a, b), (0, b))]),
            (flat((x, y, z), Y, Z), -way, [ring((0, 0), (b, 0), (b, c), (0, c))]), (flat((x+a, y, z), Y, Z), way, [ring((0, 0), (b, 0), (b, c), (0, c))]),
            (flat((x, y, z), Z, X), -way, [ring((0, 0), (c, 0), (c, a), (0, a))]), (flat((x, y+b, z), Z, X), way, [ring((0, 0), (c, 0), (c, a), (0, a))])]


def at(f, u, v):
    """A point of a spline surface as it is handed over."""
    flats = [[k for k, n in zip(f[w]['knots'], f[w]['times']) for _ in range(n)] for w in 'uv']
    weights = f.get('weights') or [[1.]*len(f['poles'][0])]*len(f['poles'])
    poles = tuple(tuple((*(w*x for x in p), w) for p, w in zip(a, b)) for a, b in zip(f['poles'], weights))
    return Patch(0, tuple(f['degree']), tuple(map(tuple, flats)), poles, (0, 1, 0, 1)).at(u, v)


class Splines(unittest.TestCase):
    def near(self, s, box, off=2e-6, places=23):
        f = solid224.surface(s, lambda: box)
        for i in range(places):
            for j in range(places):
                u, v = (box[k]+(box[k+1]-box[k])*(q+.31)/places for k, q in ((0, i), (2, j)))
                self.assertLess(dist(at(f, u, v), s.at(u, v)), off)
        return f

    def test_rounds_and_sweeps_keep_their_chart(self):
        ball = rounded()[0].surfaces[7]
        self.assertEqual(self.near(ball, [0, 20, 0, ball.width])['degree'], [5, 7])
        self.near(running_out()[0].surfaces[7], [0, 20, 0, 4])
        wave = blob()[0][0]
        across = Swept(0, 0x2c, flat((1, 2, 3), Y, Z), wave, (0., pi, 0., 9.), way=(.6, 0., .8))
        self.assertEqual(self.near(across, [0, pi, 0, 9])['degree'], [5, 1])
        about = Swept(0, 0x2d, flat((20, 0, 0), X, Z), wave, (0., pi, 0., 90.), origin=(0., 0., 0.), way=Z, scale=20.)
        self.near(about, [.2, 3, 0, 60])
        rim = Swept(0, 0x2c, flat((0, 0, 0), X, Y), Pcurve(0, CIRCLE, 0, (1., 1.), radius=4., turn=-1, span=(0., 25.)), (0., 25., 0., 5.), way=Z)
        self.near(rim, [0, 25, 0, 5])

    def test_a_patch_and_its_weights_are_handed_over_as_they_are(self):
        w = .5**.5
        rows = (((5., 0., 0., 1.), (5., 0., 3., 1.)), ((5*w, 5*w, 0., w), (5*w, 5*w, 3*w, w)), ((0., 5., 0., 1.), (0., 5., 3., 1.)))
        f = self.near(Patch(0, (2, 1), ((0., 0., 0., 1., 1., 1.), (0., 0., 3., 3.)), rows, (0., 1., 0., 3.), ((0., 1.), (0., 3.))), [0, 1, 0, 3], 1e-12)
        self.assertEqual((f['u'], f['poles'][1][0], f['weights'][1]), (dict(knots=[0., 1.], times=[3, 3]), [5., 5., 0.], [w, w]))

    def test_surfaces_only_a_newer_reader_has(self):
        from tools import freeform216
        if not hasattr(freeform216, 'Ruled'):
            self.skipTest('tools.freeform216 of this checkout reads no ruled and no offset surface')
        rows = tuple(((u, 0., 0., u, 5., sin(u/3)), (1., 0., 0., 1., 0., cos(u/3)/3), (0., 0., 0., 0., 0., -sin(u/3)/9)) for u in (0., 4., 9.))
        self.assertEqual(self.near(freeform216.Ruled(0, (0., 4., 9.), rows, (0., 5.), (0., 9., 0., 5.)), [0, 9, 0, 5])['degree'], [5, 1])
        self.near(freeform216.Offset(0, rounded()[0].surfaces[7], 1.5, (0., 20., 0., 4.)), [0, 20, 0, 4])
        oval = freeform216.Ellipse(0, 0, (0., 20.), (), 0, (1., 2.), (5., 3.), .4, 1.)
        self.curve(oval, 0, 20)

    def curve(self, c, lo, hi, flat_=True):
        f = solid224.curve(c, flat_, lo, hi)
        flat = [k for k, n in zip(f['knots'], f['times']) for _ in range(n)]
        for k in range(40):
            t = lo+(hi-lo)*(k+.37)/40
            i, row, _ = Patch.basis(flat, f['degree'], t)
            self.assertLess(dist([sum(w*f['poles'][i+j][q] for j, w in enumerate(row)) for q in (0, 1)], c.at(t)), 2e-6)
        return f

    def test_curves_of_a_chart(self):
        circle = Pcurve(0, CIRCLE, 0, (1., 2.), radius=3., turn=-1, span=(0., 9.))
        self.assertEqual(solid224.curve(circle, True, 0, 9)['kind'], 'circle')
        self.assertEqual(self.curve(circle, 0, 9, False)['degree'], 7)          # on a cylinder, whose chart is stretched
        from tools.freeform216 import GreatCircle
        self.curve(GreatCircle(0, 0, (0., 20.), shift=1., scale=6., tilt=.7, rate=1/6), 0, 20)
        s = Spline(0, 0, (0., 3.), (0., 1., 3.), 0, 3, (0.,)*4+(1.,)+(3.,)*4, ((0., 0.), (1., 2.), (2., -1.), (4., 0.), (5., 5.)))
        self.assertEqual(self.curve(s, 0, 3)['times'], [4, 1, 4])

    def test_what_has_no_width_or_no_number_is_refused(self):
        ball = rounded()[0].surfaces[7]
        with self.assertRaisesRegex(brep206.Open, 'without width'):
            solid224.surface(ball, lambda: [3, 3, 0, 1])
        with self.assertRaisesRegex(brep206.Open, 'numbers that are none'):
            solid224.fitted(lambda u, v: (float('inf') if u > .9 else u, v), (3, [0, 1], [4, 4]), (1, [0, 1], [2, 2]))
        with self.assertRaisesRegex(brep206.Open, 'from its spline|too many'):
            solid224.fitted(lambda u, v: (abs(u-pi/10), v), (3, [0, 1], [4, 4]), (1, [0, 1], [2, 2]))


def bare(raw, keep=0):
    """All features but the last `keep` go. What they left stands in the body as a solid without a feature."""
    rows = native212.Rows(raw)
    features = rows.features()
    solid = rows.link(features[-1-keep], 'ResultOUT')
    rows.rows[solid]['link']['owner'] = rows.body
    rows.put(rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', s) for s in [solid, *features[len(features)-keep:]]])
    if keep:
        rows.put(features[-keep], 'ResultIN', LINK, 0xc8, '', 'link E8', ('to', solid))      # the solid before it (H-196)
    return rows, solid


def part(name):
    return (ROOT/f'examples/{name}.CATPart').read_bytes()


class Imported(unittest.TestCase):
    def test_a_solid_alone_and_under_a_feature(self):
        block = 140*80*16
        rows, s = bare(part('native/K5_13'))
        back, notes = studio.read(rows.raw())
        op, = back['operations']
        self.assertEqual((op['kind'], op['name'], notes), ('solid', 'Solid.1', []))
        self.assertAlmostEqual(op['solid']['volume'], block-pi*15**2*10, 6)
        self.assertEqual(studio.solid(rows.raw())['tags'], op['solid']['tags'])
        # Below the pocket stands the block as it was before it, not the solid that is shown.
        rows, s = bare(part('native/K5_13'), 1)
        back, notes = studio.read(rows.raw())
        one, two = back['operations']
        self.assertEqual((one['kind'], two['kind'], notes), ('solid', 'pocket', []))
        self.assertAlmostEqual(one['solid']['volume'], block, 6)
        self.assertNotEqual(studio.solid(rows.raw())['tags'], one['solid']['tags'])
        json.dumps(back)

    def test_the_box_beside_it(self):
        low, high = studio.solid(part('native/K5_13'))['box']
        for got, want in zip(low+high, (-70.1, -40.1, -.1, 70.1, 40.1, 16.1)):
            self.assertAlmostEqual(got, want, 4)

    def test_a_solid_whose_result_is_not_known(self):
        rows = native212.Rows(studio.write(plan([BLOCK, POCKET]), 'specification')[0])
        s = rows.add('Solid', rows.body)
        rows.put(rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', s)])
        back, notes = studio.read(rows.raw())
        self.assertEqual(back['operations'], [])
        self.assertRegex(notes[0], 'a solid without features, which is not read: no stored result belongs to it')

    def test_a_solid_behind_a_feature_is_not_guessed(self):
        rows, s = bare(part('features/K18_two_holes'), 1)
        rows.put(rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', k) for k in [rows.features()[-1], s]])
        back, notes = studio.read(rows.raw())
        self.assertEqual(([o['kind'] for o in back['operations']], notes), (['hole'], ['Bore_Through: it does not take the solid of the feature before it', 'Solid.1: a solid without features that stands behind others, which is not read']))

    def test_damaged_faces_give_a_note(self):
        rows, s = bare(part('native/K5_13'))
        raw = rows.raw()
        stored = solid224.Stored(raw)
        book = stored.read()[0].book
        face = next(r for r in book.records.values() if r.kind == brep206.FACE and r.tag in {f['tag'] for f in stored.of(s)['shells'][0]})
        self.assertEqual(raw.count(face.data), 1)
        broken = raw.replace(face.data, face.data[:-2]+(b'\xff\xff' if face.data[-2:] == b'\1\0' else b'\1\0'))
        back, notes = studio.read(broken)
        self.assertEqual(back['operations'], [])
        self.assertRegex(notes[0], 'which is not read: it does not hold together')

    def test_it_is_not_written(self):
        rows, _ = bare(part('native/K5_13'))
        with self.assertRaisesRegex(studio.Refused, 'an imported solid is read, not written'):
            studio.write(studio.read(rows.raw())[0])

    def test_a_part_with_neither(self):
        rows, _ = bare(part('native/K5_13'))
        rows.put(rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [])
        # A solid that no body names belongs to a row of another kind, a loft or a cable. It opens as a solid, by the name of that row.
        back, notes = studio.read(rows.raw())
        self.assertEqual(([o['kind'] for o in back['operations']], notes), (['solid'], []))
        self.assertAlmostEqual(back['operations'][0]['solid']['volume'], studio.solid(rows.raw())['volume'], 6)
        with mock.patch.object(solid224.Stored, 'holds', lambda self: False), mock.patch.object(solid224.Stored, 'rows_shown', lambda self: []):
            self.assertEqual(studio.read(rows.raw())[1], ['the part holds no solid and no feature, only 2 sketches'])


def older(raw, form, spoil=lambda tag, kind, held: held):
    """The records behind the shown solid in the framing of R20 (B5) or R19 (E5), after tools.place198.Kernel."""
    stored = solid224.Stored(raw)
    (compact, history), out, todo, seen = stored.read(), [], [s['body'] for scopes in stored.read()[1].values() for s in scopes if s['shown']], set()
    book, back = compact.book, {v: k for k, v in place198.OF_E5.items()}

    def refs(held):
        names = b''.join(bytes([0x80+t]) if t < 0x80 else b'\x18'+struct.pack('<H', t) for t in held)
        return bytes([0x80+len(held)])+names
    while todo:
        t = todo.pop()
        if t in seen or t not in book.records:
            continue
        seen.add(t)
        kind = book.get(t).kind
        if kind == PLANE:
            q = brep206.surface(book, t)
            data = b'\0'+struct.pack('<9d', *q.origin, *q.x, *q.y)+bytes(48)
        elif kind in (brep206.BODY, brep206.SOLID, brep206.REGION, brep206.SHELL, brep206.FACE, brep206.LOOP):
            held = [x for x in brep206.refs(book.get(t))[0] if kind != brep206.LOOP or book.get(x).kind == brep206.EDGE]
            data, todo = refs(spoil(t, kind, held)), todo+held
        elif kind == brep206.EDGE:
            e = brep206.edge(book, t)
            data, todo = refs([e.start, e.end]), todo+[e.start, e.end]
        else:
            data = b'\x80'+bytes(8)
        out.append((t, kind, data))
    out.sort(key=lambda r: (r[1] != PLANE, r[0]))
    head = b'\1'+bytes(8)
    if form == 'B5':
        return head+b''.join(struct.pack('<BBBBI', 0xb5, 3, k, len(d), t)+d for t, k, d in out), history
    return head+b''.join(b'\xe5\x0d\x03'+bytes([back.get(k, 0x40+(k & 15)), 0])+struct.pack('<HHI', len(d), 0, t)+d for t, k, d in out), history


class Older(unittest.TestCase):
    """Bodies with flat faces in the forms of R19 and R20. Led there from parts written here: no part of those releases was at hand."""
    def test_flat_bodies_are_those_of_the_newer_form(self):
        for name in ('native/K5_7', 'ladder/L1_block'):
            want = studio.solid(part(name))
            for form in ('B5', 'E5'):
                kernel = place198.Kernel(older(part(name), form)[0])
                self.assertEqual(kernel.form, form)
                got = solid224.Flat(kernel).volume(want['tags'][0])
                self.assertAlmostEqual(got['volume'], want['volume'], 6)
                self.assertAlmostEqual(got['area'], want['area'], 6)
                self.assertLess(dist(got['centroid'], want['centroid']), 1e-9)
                self.assertEqual({f['tag']: f['member'] for f in got['shells'][0]}, {f['tag']: f['member'] for f in want['shells'][0]})

    def test_the_second_reader_of_the_history_finds_the_same(self):
        """Where the first one stops. On a part that both read they have to agree."""
        from tools import unbuilt193
        raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
        want = solid224.Stored(raw).shown()
        with mock.patch.object(unbuilt193, 'history', lambda blob: None):
            self.assertEqual(solid224.Stored(raw).shown(), want)
            self.assertIsNone(solid224._history(b'no history'))

    def test_it_is_found_by_the_history_and_surfaces_are_no_solids(self):
        geometry, history = older(part('native/K5_7'), 'E5')
        stored = solid224.Stored(b'')
        stored._read = solid224.Flat(place198.Kernel(geometry)), history
        got = stored.shown()                        # the planes of the origin are shown too, and hold no volume
        self.assertEqual((got['bodies'], got['faces'], got['box']), (1, 11, None))

    def test_what_is_not_closed_or_not_flat_is_refused(self):
        tag = studio.solid(part('native/K5_7'))['tags'][0]
        for spoil, why in ((lambda t, k, held: held[1:] if k == brep206.SHELL else held, 'not between two faces'),
                           (lambda t, k, held: held[1:] if k == brep206.LOOP and len(held) > 3 else held, 'does not close|not one way around'),
                           (lambda t, k, held: held[:2] if k == brep206.FACE else held, 'not between two faces')):
            with self.assertRaisesRegex(brep206.Open, why):
                solid224.Flat(place198.Kernel(older(part('native/K5_7'), 'B5', spoil)[0])).volume(tag)
        tag = studio.solid(part('native/K5_13'))['tags'][0]
        with self.assertRaisesRegex(brep206.Open, 'round or curved faces'):
            solid224.Flat(place198.Kernel(older(part('native/K5_13'), 'B5')[0])).volume(tag)


class OlderRound(unittest.TestCase):
    """K5.13, a plate with a round pocket, in both older forms as tools.test_older233 writes them, found by the history of the part."""
    def forms(self, change=lambda tag, kind, data: data):
        from tools import older233, test_older233 as T
        history = solid224.Stored(part('native/K5_13')).read()[1]
        for case, journal in ((T.Translated, T.journal), (T.TranslatedE5, T.journal_e5)):
            case.setUpClass()
            group, = [s['body'] for scopes in history.values() for s in scopes if s['shown'] and case.body.solid.tag in brep206.refs(case.book.get(s['body']))[0]]
            rows = [(group if kind == brep206.BODY else tag, kind, change(tag, kind, data)) for tag, kind, data in case.rows]
            stored = solid224.Stored(b'')
            stored._read = solid224.Compact(older233.book(journal(rows, [group]))[0]), history
            yield stored

    def test_the_same_solid(self):
        want = studio.solid(part('native/K5_13'))
        for stored in self.forms():
            got = stored.shown()
            self.assertEqual((got['tags'], got['faces'], got['bodies']), (want['tags'], want['faces'], want['bodies']))
            self.assertAlmostEqual(got['volume'], want['volume'], 6)
            self.assertAlmostEqual(got['area'], want['area'], 6)
            self.assertLess(got['width'], 1e-9)

    def test_corners_a_little_apart_are_sewn_that_wide(self):
        """One face stands off by a few thousandths of a mm, as corners of R19 parts do. Further off it is refused."""
        def off(by):
            def change(tag, kind, data):
                if kind != brep206.PLANE or tag != first[0]:
                    return data
                x, y, z = struct.unpack_from('<3d', data, 1)
                return data[:1]+struct.pack('<3d', x+by, y+by, z+by)+data[25:]
            return change
        book = solid224.Stored(part('native/K5_13')).read()[0].book
        first = [next(brep206.refs(book.get(f.tag))[0][0] for faces in brep206.shown(part('native/K5_13'))[1].solid.shells.values() for f in faces if book.get(brep206.refs(book.get(f.tag))[0][0]).kind == brep206.PLANE)]
        built = {}
        for name, stored in zip(('B5', 'E5'), self.forms(off(.003))):
            got = stored.shown()
            self.assertTrue(.002 < got['width'] < .008, got['width'])
            built[name] = json.loads(json.dumps(got))
        script = '''import { Kernel, oc } from './tools/cad/load.mjs';
let text = ''; for await (const c of process.stdin) text += c;
const out = {}; for (const [n, d] of Object.entries(JSON.parse(text))) { const K = new Kernel(oc), { shape } = K.fromStored(d); out[n] = [new oc.BRepCheck_Analyzer(shape, true, false).IsValid(), K.volume(shape), K.explore(shape, 'FACE').length]; }
console.log(JSON.stringify(out));'''
        done = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(built), capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        for name, (valid, volume, faces) in json.loads(done.stdout).items():
            self.assertTrue(valid, name)
            self.assertLess(abs(volume-built[name]['volume']), .008*built[name]['area'])
        for stored in self.forms(off(.02)):
            with self.assertRaisesRegex(brep206.Open, 'corners apart|does not place|not hold together'):
                stored.shown()

    def test_the_way_in(self):
        """A stream that the compact reader refuses goes to the older one, and its history says what is shown."""
        from tools import older233, profile98, test_older233 as T
        raw = part('native/K5_13')
        T.Translated.setUpClass()
        stream = T.journal(T.Translated.rows, [T.Translated.group])
        real = profile98.catalog
        with mock.patch.object(profile98, 'catalog', lambda r: ([dict(e, payload=stream) if e['type'] == 'CGMGeom' else e for e in real(r)[0]], *real(r)[1:])):
            form, _ = solid224.Stored(raw).read()
        self.assertEqual((type(form).__name__, sorted(older233.b.solids(form.book))), ('Compact', [T.Translated.body.solid.tag]))


class Cubes:
    """What solid224.Flat asks of a kernel, for upright blocks (low corner, high corner). `regions` says which shells one holds."""
    form = 'B5'

    def __init__(self, blocks, regions):
        self.book, self.planes, self.points, shells = {}, {}, {}, []
        for low, high in blocks:
            at = {(i, j, k): self.add(brep206.VERTEX) for i in (0, 1) for j in (0, 1) for k in (0, 1)}
            self.points.update({t: tuple((low, high)[b][n] for n, b in enumerate(c)) for c, t in at.items()})
            edges = {frozenset((a, b)): self.add(brep206.EDGE, at[a], at[b]) for a in at for b in at if a < b and sum(x != y for x, y in zip(a, b)) == 1}
            faces = []
            for n in range(3):
                for side in (0, 1):
                    carrier = self.add(PLANE)
                    self.planes[carrier] = SimpleNamespace(p=(low, high)[side], n=(X, Y, Z)[n], u=(Y, Z, X)[n], v=(Z, X, Y)[n])
                    faces.append(self.add(brep206.FACE, carrier, self.add(brep206.LOOP, *(e for c, e in edges.items() if all(q[n] == side for q in c)))))
            shells.append(self.add(brep206.SHELL, *faces))
        self.solid = self.add(brep206.SOLID, *(self.add(brep206.REGION, *(shells[k] for k in held)) for held in regions))

    def add(self, kind, *held):
        self.book[len(self.book)+1] = kind, list(held)
        return len(self.book)

    kind = lambda self, t: self.book[t][0] if t in self.book else None
    refs = lambda self, t, count=None: self.book[t][1]
    plane = lambda self, t: self.planes[t]
    point = lambda self, t: self.points[t]


class Lumps(unittest.TestCase):
    def test_a_cavity_is_never_added_as_a_volume(self):
        big, inner, beside = ((0., 0., 0.), (10., 10., 10.)), ((2., 2., 2.), (5., 5., 5.)), ((20., 2., 2.), (23., 5., 5.))
        volume = lambda *more: (lambda k: solid224.Flat(k).volume(k.solid))(Cubes(*more))['volume']
        self.assertAlmostEqual(volume([big, inner], [[0, 1]]), 973)
        self.assertAlmostEqual(volume([big, beside], [[0], [1]]), 1027)
        # No sign tells a cavity in the older forms. Held by a region of its own it would come to 1,027 too.
        with self.assertRaisesRegex(brep206.Open, 'a volume inside another one'):
            volume([big, inner], [[0], [1]])

    def test_a_layer_as_thin_as_the_corners_are_exact(self):
        """Two public designs hold a body that comes to -0.0000078 mm3, a layer 0.001 mm thick beside larger ones."""
        raw = part('native/K5_13')
        whole, integrate = studio.solid(raw)['volume'], brep206.Shape.integrate
        for v, found in ((-7.8e-6, True), (-2e-5, False), (-5.0, False)):
            def measured(shape):
                out = integrate(shape)
                return dict(out, shells={t: v for t in out['shells']}, volume=whole)
            solid224._kept.cache_clear()
            with self.subTest(v=v), mock.patch.object(brep206.Shape, 'integrate', measured):
                if found:
                    self.assertEqual(studio.solid(raw)['volume'], whole)
                else:
                    with self.assertRaisesRegex(studio.Refused, 'inside out'):
                        studio.solid(raw)
        solid224._kept.cache_clear()


class Names(unittest.TestCase):
    """A face of an imported solid has a number of its maker for a name. The history says which face that is."""
    def setUp(self):
        self.rows, self.solid = bare(part('features/K18_two_holes'), 1)
        raw = self.rows.raw()
        self.doc = studio._opened(raw)
        self.places = native212.Places(raw, self.doc.spec)
        self.part = self.places().part
        newest = self.part.result_of[self.solid]
        self.keys = {}
        for k, c in enumerate(self.part.past['results'][newest]['cells']):
            self.part.past['cells'][c].update(key=str(k+1), sources=[], result=newest)
            self.keys[str(k+1)] = self.part.cell_tags[c][0]
        self.part._cells.clear()

    def test_the_name_leads_to_one_face_and_two_to_an_edge(self):
        rows = self.places.rows
        name = lambda s: 'I'
        for key, tag in self.keys.items():
            self.assertEqual(native212._made(rows, ('E', self.solid, key), name), dict(feature='I', face='stored', tag=tag, row=self.solid))
            # Where the face lies is found by the same name.
            self.assertEqual(self.places.traces.cells(('E', self.solid, key), self.part.result_of[self.solid]), [tag])
            # A solid that came in a set of its own stands around the name once more. The history leaves it away.
            self.assertEqual(native212._made(rows, ('E', self.solid, None, ('E', self.solid, key)), name)['tag'], tag)
        for wrong in (('E', self.solid, '99'), ('E', self.solid, None, ('E', self.solid, '99')), ('E', self.solid, '7', ('E', self.solid, '1'))):
            with self.assertRaisesRegex(native212.Refused, 'does not have'):
                native212._made(rows, wrong, name)
        stored = solid224.stored(self.places.raw)
        faces = {f['tag']: f for f in stored.of(self.solid)['shells'][0]}
        flat_ = [t for t, f in faces.items() if f['kind'] == 'plane']
        shared = {(a, b): stored.between(self.solid, a, b) for a in flat_ for b in flat_ if a < b}
        self.assertEqual(sorted(shared.values()).count(1), 12)
        halves = [t for t, f in faces.items() if f['kind'] == 'cylinder']
        self.assertEqual(stored.between(self.solid, *halves), 2)        # an edge that its two faces do not tell apart

    def test_operations_keep_the_number_of_the_face(self):
        op = dict(kind='solid', name='I', solid={})
        fillet = dict(kind='fillet', name='F', radius=1, edges=[[dict(feature='I', face='stored', tag=5, row=9), dict(feature='I', face='stored', tag=7, row=9)]])
        out, lost = studio._related([op, fillet], {id(op): 'I', id(fillet): 'F'})
        self.assertEqual((out[1]['edges'], lost), ([[dict(feature='I', face='stored', tag=5), dict(feature='I', face='stored', tag=7)]], []))


@unittest.skipUnless(which('node'), 'node is not installed')
class Built(unittest.TestCase):
    """The bodies of above in the modeller of the program."""
    def test_all_of_them(self):
        r, (wave, lo, hi, area) = 5., blob()
        circle = Pcurve(0, CIRCLE, 0, (0., 0.), radius=r, turn=1, span=(0., 40.))
        bodies = {}
        for name, (hand, volume), *skin in (('ball', rounded()), ('running out', running_out()), ('blob', extruded(wave, lo, hi, area)),
                                            ('round', extruded([circle]*2, [0., r*pi], [r*pi, 2*r*pi], r*r*pi), 2*pi*r*7+2*pi*r*r), ('octant', octant(), pi/2*36+3*pi*9)):
            bodies[name] = hand.data(volume, skin[0] if skin else None)
        two = Hand(box((0, 0, 0), (10, 10, 10))+box((2, 2, 2), (3, 3, 3), -1))
        bodies['cavity'] = dict(two.data(973, 654, (0, 6), (6, 12)), lumps=[[0, 1]])
        two = Hand(box((0, 0, 0), (10, 10, 10))+box((20, 2, 2), (3, 3, 3)))
        bodies['side by side'] = dict(two.data(1027, 654, (0, 6), (6, 12)), lumps=[[0], [1]])
        script = '''import { Kernel, oc } from './tools/cad/load.mjs';
let text = ''; for await (const c of process.stdin) text += c;
const out = {}; for (const [n, d] of Object.entries(JSON.parse(text))) { const K = new Kernel(oc), { shape, tags } = K.fromStored(d); out[n] = [new oc.BRepCheck_Analyzer(shape, true, false).IsValid(), tags.every(t => t), K.explore(shape, 'SOLID').length, K.measured(shape, d.volume, d.area)]; }
console.log(JSON.stringify(out));'''
        done = subprocess.run(['node', '--input-type=module', '-e', script], input=json.dumps(bodies), capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(done.returncode, 0, done.stderr[-600:])
        for name, (valid, named, count, (volume, _)) in json.loads(done.stdout).items():
            self.assertEqual((valid, named, count), (True, True, 2 if name == 'side by side' else 1), name)
            self.assertLess(abs(volume/bodies[name]['volume']-1), 1e-5, name)

    def test_parts_as_the_program_opens_them(self):
        with tempfile.TemporaryDirectory() as folder:
            for n, (name, keep) in enumerate((('native/K5_13', 0), ('native/K5_13', 1), ('features/K18_two_holes', 1), ('native/K5_13', None))):
                raw = part(name) if keep is None else bare(part(name), keep)[0].raw()
                Path(folder, f'{n}.CATPart').write_bytes(raw)
            done = subprocess.run(['node', 'tools/cad/open.mjs', *sorted(map(str, Path(folder).iterdir()))], capture_output=True, text=True, cwd=ROOT, env=dict(os.environ, PYTHON=sys.executable))
        rows = [json.loads(line_) for line_ in done.stdout.splitlines()]
        self.assertEqual([(r['state'], r['same'], r.get('solids')) for r in rows], [('solid', True, 1), ('completely', True, 1), ('completely', True, 1), ('completely', True, None)], done.stderr[-600:])


if __name__ == '__main__':
    unittest.main()
