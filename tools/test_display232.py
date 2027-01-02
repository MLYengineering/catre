"""H-232. Meshes of shipped parts and of the plain bodies of test_body232, written, read back and held against the body."""
from math import cos, pi, sin
from pathlib import Path
import unittest

from tools import body232, brep206, built226, profile98
from tools.combine196 import scene
from tools.display232 import (LINE, PLANE, Open, Tags, View, again, alike, around, balls, check, container, decode_block, decode_reps, direction, ears,
                              encode_block, encode_reps, mesh, normal, read, spans, tags_of, unpacked, volume, write)
from tools.test_body232 import MADE, link, moved, ring

ROOT = Path(__file__).resolve().parents[1]
raw = lambda name: (ROOT/'examples'/(name+'.CATPart')).read_bytes()
PATH = (2, 3, 25)


def display(data):
    return next(e['payload'] for e in profile98.catalog(data)[0] if e['type'] == 'CATCGRCont')


def made(body, sag=.1, last=1):
    tags = body232.write(body).after(last)
    return mesh(body, sag), tags


def shape(body):
    """The body as it stands in a stream of its own, with the tags of made(body)."""
    return body232.read(body232.write(body))[1]


class Written(unittest.TestCase):
    def test_bodies_of_known_volume(self):
        for name, make in MADE.items():
            for tilt in (False, True):
                with self.subTest(name, tilted=tilt):
                    body, want = make()
                    body = moved(body) if tilt else body
                    m, tags = made(body)
                    (view,), shut = read(write([(m, tags, PATH)]))
                    self.assertEqual(shut, [])
                    self.assertEqual((view.path, view.tags.group, view.tags.faces), (PATH, tags.group, tags.faces))
                    self.assertEqual(check(view, shape(body), tags.group), [])
                    inside, torn = volume(view.mesh)
                    self.assertEqual(torn, 0)
                    self.assertLess(abs(inside/want-1), .01)

    def test_a_finer_mesh_comes_closer(self):
        for make in MADE.values():
            body, want = make()
            off = [abs(volume(mesh(body, sag))[0]-want) for sag in (.1, .01, .001)]
            self.assertTrue(off[0] > off[1] > off[2])
            self.assertLess(off[2], off[0]/10)

    def test_ring_by_its_polygon(self):
        """Both circles are polygons with corners at the same angles, so the volume of the mesh has a formula too."""
        m = mesh(ring()[0])
        n = len(m.lines['a1'].points)-1, len(m.lines['c1'].points)-1
        want = 30*(n[0]*20*20*sin(pi/n[0])-n[1]*12*12*sin(pi/n[1]))
        self.assertAlmostEqual(volume(m)[0]/want, 1, 6)
        self.assertEqual({l.smooth for e, l in m.lines.items() if e in ('abp', 'abm', 'cdp', 'cdm')}, {True})
        self.assertEqual({l.smooth for e, l in m.lines.items() if e[1] in '12'}, {False})

    def test_a_corner_in_the_middle_of_a_wall(self):
        """One side of a wall in two pieces. Both walls beside it need the corner, or the skin is torn there."""
        body, want = ring()
        points = body.points | {'q': (20., 0., 11.)}
        edges = {k: e for k, e in body.edges.items() if k != 'abp'} | {'x': body232.Edge('ap', 'q', None), 'y': body232.Edge('bp', 'q', None)}
        up, down = [('x', True), ('y', False)], [('y', True), ('x', False)]
        faces = [(s, [[u for e, w in q for u in ([(e, w)] if e != 'abp' else up if w else down)] for q in loops]) for s, loops in body.faces]
        body = body232.Body(points, edges, faces)
        m, tags = made(body)
        (view,), _ = read(write([(m, tags, PATH)]))
        self.assertEqual(check(view, shape(body), tags.group), [])
        self.assertLess(abs(volume(m)[0]/want-1), .01)

    def test_far_from_the_origin(self):
        """Points are stored with 24 bits. At 20 m that is a step of 0.002 mm. The skin stays closed."""
        body, _ = ring()
        m = mesh(moved(body, 0., 0., (20000., -20000., 15000.)))
        self.assertEqual(volume(m)[1], 0)

    def test_a_round_edge_is_smooth(self):
        lines = mesh(MADE['rounded']()[0]).lines
        self.assertTrue(lines['b1'].smooth and lines['c1'].smooth)
        self.assertFalse(lines['a1'].smooth)

    def test_the_tree_and_the_tags_as_other_readers_see_them(self):
        """tools.combine196 reads the scene, tools.built226 the tags, tools.profile98 the container. None knows this writer."""
        from catre.product import Identity
        m, tags = made(link()[0])
        other, more = made(ring()[0], last=5000)
        streams = write([(m, tags, PATH), (other, more, (2, 90, 91))])
        self.assertEqual(scene(streams['scene']), [(2, None, True, 0), (3, 2, True, 0), (25, 3, True, 1), (90, 2, True, 0), (91, 90, True, 1)])
        payload = container(streams, Identity(1600000000, 1), 132444736000000000)
        self.assertEqual(unpacked(payload), dict(scene=streams['scene'], reps=streams['reps']))
        hangs, sets = built226.drawn(payload)
        self.assertEqual((hangs[25], hangs[91], hangs[3]), (1, 1, 0))
        self.assertEqual(sets, [set(tags.faces), set(more.faces)])
        views, shut = read(unpacked(payload))
        self.assertEqual((shut, [v.tags.group for v in views]), ([], [tags.group, more.group]))
        self.assertGreater(decode_block(views[1].block)['reps'], 255)    # the second place takes five bytes

    def test_every_node_has_the_sphere_of_the_mesh(self):
        """As in L1, in K5.13 and in public parts. It was the one of the corners alone, without the round of the walls."""
        def spheres(scene):
            nodes = []
            a, b = spans(scene, nodes)[0][1:]
            return {ball for _, ball in nodes} | {decode_block(scene[a:b])['ball']}, len(nodes)
        for name, make in MADE.items():
            scene = write([(*made(make()[0]), PATH)])['scene']
            self.assertEqual(len(spheres(scene)[0]), 1, name)
            self.assertEqual((spheres(scene)[1], balls(scene)), (3, []))
        for name in ('ladder/L1_block', 'native/K5_13'):
            self.assertEqual(balls(unpacked(display(raw(name)))['scene']), [])
            self.assertEqual(len(spheres(unpacked(display(raw(name)))['scene'])[0]), 1)

    def test_one_sphere_around_two(self):
        self.assertEqual(around((2., 0., 0., 0., 0.), (1., 0., 5., 0., 0.)), (4., 0., 2., 0., 0.))
        self.assertEqual(around((1., 0., 1., 0., 0.), (9., 0., 0., 0., 0.)), (9., 0., 0., 0., 0.))
        a, b = made(ring()[0]), made(moved(ring()[0]), last=500)
        nodes = []
        spans(write([(*a, (2, 3, 25)), (*b, (2, 4, 26))])['scene'], nodes)
        of = dict(nodes)
        self.assertGreater(of[2,][0], max(of[2, 3][0], of[2, 4][0]))

    def test_plane_faces_left_to_the_caller(self):
        m = mesh(ring()[0], flat=False)
        self.assertEqual([bool(f.triangles) for f in m.faces], [f.code != PLANE for f in m.faces])

    def test_a_mesh_from_elsewhere(self):
        """Any triangles do. Here those of a body that was written and read, with edges under other names."""
        body = body232.neutral(shape(ring()[0]))
        m, tags = made(body)
        (view,), _ = read(write([(m, tags, PATH)]))
        (back,), _ = read(write([(view.mesh, view.tags, PATH)]))
        self.assertTrue(alike(view, back))
        self.assertEqual((view.block, view.reps), (back.block, back.reps))


class Shipped(unittest.TestCase):
    def test_bytes_and_plain_mesh(self):
        seen = 0
        for folder in ('native', 'features', 'ladder', 'ablate'):
            for path in sorted((ROOT/'examples'/folder).glob('*.CATPart')):
                views, shut = read(unpacked(display(path.read_bytes())))
                self.assertEqual(shut, [])
                for v in views:
                    with self.subTest(path.name):
                        self.assertEqual(again(v), (True, True))
                        seen += 1
        self.assertGreater(seen, 20)

    def test_against_the_body(self):
        for name in ('native/K5_13', 'features/K14_through', 'features/K15_counterbore', 'features/K20_positioned'):
            with self.subTest(name):
                data = raw(name)
                book, h = brep206.shown(data)
                (view,), _ = read(unpacked(display(data)))
                self.assertEqual(check(view, h, view.tags.group), [])
                self.assertEqual(brep206.refs(book.records[view.tags.group])[0], [h.solid.tag])

    def test_new_display_of_a_shipped_body(self):
        data = raw('native/K5_13')
        book, h = brep206.shown(data)
        (old,), _ = read(unpacked(display(data)))
        body = body232.neutral(h)                       # its names are the tags of the stored body
        (view,), _ = read(write([(mesh(body), tags_of(h, old.tags.group), old.path)]))
        self.assertEqual(check(view, h, old.tags.group), [])
        self.assertEqual((set(view.tags.faces), set(view.tags.edges), set(view.tags.points)),
                         (set(old.tags.faces), set(old.tags.edges), set(old.tags.points)))
        shape_of = lambda v: {t: (f.code, side, tuple(round(abs(x), 4) for x in f.values[:2]+f.values[3:])) 
                              for t, side, f in zip(v.tags.faces, v.tags.sides, v.mesh.faces)}
        self.assertEqual(shape_of(view), shape_of(old))

    def test_the_wrong_display_of_A1(self):
        """A mesh of other dimensions with the right names. built226 says that it does not see it. Here it shows."""
        data = raw('ablate/A1_display')
        (view,), _ = read(unpacked(display(data)))
        found = check(view, brep206.shown(data)[1], view.tags.group)
        self.assertIn('a corner at another place', found)
        self.assertTrue(any('beside the surface' in w for w in found))

    def test_the_side_of_two_faces_in_L1(self):
        """Found here. No native mesh that was compared holds another side than the shell. Two faces of our block do."""
        data = raw('ladder/L1_block')
        (view,), _ = read(unpacked(display(data)))
        self.assertEqual(check(view, brep206.shown(data)[1], view.tags.group), ['2 faces with the other side'])


class Controls(unittest.TestCase):
    """One thing wrong each. The first two are mistakes of a caller, the others of a writer."""
    @classmethod
    def setUpClass(cls):
        cls.body = link()[0]
        cls.mesh, cls.tags = made(cls.body)
        cls.shape = shape(cls.body)

    def findings(self, m=None, tags=None):
        (view,), _ = read(write([(m or self.mesh, tags or self.tags, PATH)]))
        return check(view, self.shape, self.tags.group)

    def patch(self, i, **change):
        faces = list(self.mesh.faces)
        faces[i] = faces[i]._replace(**change)
        return self.mesh._replace(faces=faces)

    def test_tags_of_another_body(self):
        found = self.findings(tags=body232.write(self.body).after(900))
        self.assertEqual(found[0], 'the mesh names another body')
        self.assertTrue(all('of another body' in w and ' 0 of ' in w for w in found[1:]))
        with self.assertRaisesRegex(Open, 'one tag for each face'):
            write([(self.mesh, body232.write(ring()[0]), PATH)])

    def test_two_faces_exchanged(self):
        t = list(self.tags.faces)
        t[3], t[4] = t[4], t[3]
        tags = Tags(self.tags.group, tuple(t), self.tags.edges, self.tags.points, self.tags.sides)
        found = self.findings(tags=tags)
        self.assertIn('an edge between two other faces', found)
        self.assertTrue(any('beside the surface' in w for w in found))

    def test_a_turned_wall(self):
        wall = self.mesh.faces[5]
        found = self.findings(self.patch(5, triangles=[t[::-1] for t in wall.triangles]))
        self.assertEqual(found[0], f'{len(wall.triangles)} triangles turned round')
        self.assertIn('without a partner', found[1])

    def test_a_triangle_short(self):
        held = self.mesh.faces[0].triangles
        k = next(k for k, t in enumerate(held) if all(sum(c in q for q in held) > 1 for c in t))
        found = self.findings(self.patch(0, triangles=held[:k]+held[k+1:]))
        self.assertEqual(found, ['3 sides of triangles without a partner'])

    def test_the_other_side(self):
        t = self.tags
        sides = (*t.sides[:7], -t.sides[7], *t.sides[8:])
        self.assertEqual(self.findings(tags=Tags(t.group, t.faces, t.edges, t.points, sides)), ['1 faces with the other side'])

    def test_an_edge_off_its_faces(self):
        lines = dict(self.mesh.lines)
        l = lines['ab0']
        lines['ab0'] = l._replace(points=[l.points[0], tuple(x+.5 for x in l.points[1])])
        self.assertEqual(self.findings(self.mesh._replace(lines=lines)), ['an edge beside its faces'])

    def test_a_round_face_needs_normals(self):
        bare = [tuple((p, None) for p, _ in t) for t in self.mesh.faces[5].triangles]
        with self.assertRaisesRegex(Open, 'without normals'):
            write([(self.patch(5, triangles=bare), self.tags, PATH)])

    def test_numbers_that_a_mesh_repeats(self):
        """Spheres, boxes, normals, radii, circles. Each is stored beside the points and the body, and native parts keep to both."""
        (view,), _ = read(write([(self.mesh, self.tags, PATH)]))
        q, x = decode_block(view.block), decode_reps(view.reps)
        wall = next(k for k, f in enumerate(x['faces']) if f[1] == 0x33)
        arc = next(k for k, e in enumerate(x['edges']) if e[1] == 0x37)
        faces, edges = list(x['faces']), list(x['edges'])

        def other(block=None, face=None, k=wall, edge=None):
            rows = dict(x, faces=faces[:k]+[face]+faces[k+1:] if face else faces, edges=edges[:arc]+[edge]+edges[arc+1:] if edge else edges)
            return check(view._replace(block=encode_block(dict(q, **(block or {}))), reps=encode_reps(rows)), self.shape, self.tags.group)
        self.assertEqual(other(), [])
        f, e = faces[wall], edges[arc]
        self.assertEqual(other(dict(ball=(1., *q['ball'][1:]))), ['the sphere of the mesh does not hold it'])
        self.assertEqual(other(face=(*f[:3], (999.,)*10, f[4])), ['1 faces outside of their stated box or sphere'])
        self.assertEqual(other(face=(*f[:2], (*f[2][:5], f[2][5]+1), *f[3:])), ['1 faces on a cylinder with another stated radius or axis'])
        self.assertEqual(other(face=(*f[:2], (f[2][0]+1, *f[2][1:]), *f[3:])), ['1 faces on a cylinder with another stated radius or axis'])
        self.assertEqual(other(edge=(*e[:2], (*e[2][:3], e[2][3]+1), e[3])), ['1 edges beside their stated circle'])
        inward = [f._replace(triangles=[tuple((p, v and tuple(-c for c in v)) for p, v in t) for t in f.triangles]) for f in self.mesh.faces]
        round_ = sum(f.code != 0x32 for f in self.mesh.faces)
        self.assertEqual(self.findings(self.mesh._replace(faces=inward)), [f'{round_} faces with normals that do not point outwards'])

    def test_cut_bytes(self):
        streams = write([(self.mesh, self.tags, PATH)])
        (view,), _ = read(streams)
        for block in (view.block[:-1], view.block[:400], view.block+b'\0'):
            with self.assertRaises((Open, IndexError, brep206.StructError)):
                decode_block(block)
        for reps in (view.reps[:-1], view.reps[:60]+view.reps[61:]):
            with self.assertRaises(Open):
                decode_reps(reps)
        with self.assertRaises(Open):
            read(dict(streams, scene=streams['scene'][:200]))


class Kernel(unittest.TestCase):
    def test_solids_of_open_cascade(self):
        """Skipped without it. Its own integral against the volume of the written skin."""
        from tools import test_body232
        made_by = test_body232.Kernel()
        made_by.setUpClass()
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        for name, solid, _ in made_by.solids():
            with self.subTest(name):
                body, size = body232.neutral(solid), GProp_GProps()
                BRepGProp.VolumeProperties_s(solid, size)
                m, tags = made(body, .01)
                (view,), _ = read(write([(m, tags, PATH)]))
                self.assertEqual(check(view, shape(body), tags.group), [])
                self.assertLess(abs(volume(view.mesh)[0]/size.Mass()-1), 1e-3)


class Pieces(unittest.TestCase):
    def test_normals(self):
        for v in ((0., 0., 1.), (0., -1., 0.), (.6, .8, 0.), (-.6, 0., .8), (1/3, -2/3, 2/3)):
            code, rest = normal(v)
            self.assertEqual(code >= 6, max(map(abs, v)) == 1)
            self.assertLess(brep206.dist(direction(code, rest), v), 1e-4)

    def test_flat_faces(self):
        square = [(0., 0.), (10., 0.), (10., 10.), (0., 10.)]
        hole = lambda x, y, r, n=12: [(x+r*cos(2*pi*k/n), y-r*sin(2*pi*k/n)) for k in range(n)]
        comb = [(0., 0.), (9., 0.), (9., 5.), (8., 5.), (8., 1.), (6., 1.), (6., 5.), (5., 5.), (5., 1.), (3., 1.), (3., 5.), (0., 5.)]
        for rings, holes in (([square], 0), ([comb], 0), ([square, hole(5, 5, 3)], 1), ([square]+[hole(x, y, 1) for x in (2, 5, 8) for y in (2, 5, 8)], 9)):
            n = sum(map(len, rings))
            self.assertEqual(len(ears(rings)), n-2+2*holes)
        touching = [(0., 0.), (5., 3.), (5., 1.)]           # a hole that meets the outline in a corner
        self.assertEqual(len(ears([square, touching])), 5)
        with self.assertRaises(Open):
            ears([square, hole(50, 5, 3)])
        with self.assertRaises(Open):
            ears([square[::-1]])

    def test_rows_that_are_not_read(self):
        m, tags = made(ring()[0])
        (view,), _ = read(write([(m, tags, PATH)]))
        q = decode_block(view.block)
        self.assertEqual(encode_block(q), view.block)
        self.assertEqual(len(spans(write([(m, tags, PATH)])['scene'])), 1)
        self.assertEqual({f.code for f in view.mesh.faces}, {PLANE, 0x33})
        self.assertIsInstance(view, View)
        self.assertEqual({c for _, c, _, _ in decode_reps(view.reps)['edges']}, {LINE, 0x37})


if __name__ == '__main__':
    unittest.main()
