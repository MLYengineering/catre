"""H-199: the reader, the builder and the comparison, on shipped parts and made-up documents. Public parts only where they
are present. The builder needs OCP, the stored mesh catpart-parser. Without them those tests are skipped."""
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest
from unittest import mock

from tools import rebuild199 as R

ROOT = Path(__file__).resolve().parents[1]
PARTS = ROOT/'examples'
OCP, CATPART = (importlib.util.find_spec(n) is not None for n in ('OCP', 'catpart'))
WORKING = ['ladder/L1_block', 'ladder/L2_through', 'ladder/L3_blind', 'features/K13_blind', 'features/K14_through', 'features/K15_counterbore',
           'features/K16_thread', 'features/K18_two_holes', 'features/K19_pocket_hole', 'features/K20_positioned', 'native/K5_7', 'native/K5_9',
           'native/K5_11', 'native/K5_12', 'native/K5_13']


def part(name):
    return (PARTS/(name+'.CATPart')).read_bytes()


def sketch(name, *things, support='XY'):
    """('rect', x, y, w, h), ('circle', x, y, r), ('hole', x, y) or ('axis', x, y, x, y) in one sketch."""
    out = []

    def point(x, y, **more):
        out.append(dict(id=f'p{len(out)+1}', type='point', x=float(x), y=float(y), **more))
        return out[-1]['id']
    for kind, *v in things:
        if kind == 'rect':
            x, y, w, h = v
            p = [point(a, b) for a, b in ((x, y), (x+w, y), (x+w, y+h), (x, y+h))]
            out.extend([dict(id=f'e{len(out)+1+i}', type='line', p1=p[i], p2=p[(i+1) % 4]) for i in range(4)])
        elif kind == 'circle':
            out.append(dict(id=f'e{len(out)+2}', type='circle', c=point(*v[:2]), r=float(v[2])))
        elif kind == 'hole':
            point(*v, hole=True)
        else:
            a, b = point(*v[:2]), point(*v[2:])
            out.append(dict(id=f'e{len(out)+1}', type='line', p1=a, p2=b, axis=True, construction=True))
    return dict(id=name, type='sketch', name=name, support=support, entities=out, constraints=[])


def dim(x): return dict(mode='dim', value=float(x))


def plate(dx=0., shift=0.):
    """A plate without any symmetry: a round boss, a blind and a through pocket and a row of holes."""
    return dict(features=[
        sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(0), reverse=False),
        sketch('s2', ('circle', 20, 15, 8)), dict(id='f2', type='pad', sketch='s2', limit1=dim(20), limit2=dim(3), reverse=False),
        sketch('s3', ('rect', 55, 30, 15, 10)), dict(id='f3', type='pocket', sketch='s3', limit1=dim(5), limit2=dim(0), reverse=True),
        sketch('s4', ('hole', 40+dx, 8)), dict(id='f4', type='hole', sketch='s4', holeType='simple', diameter=6., limit=dim(7), reverse=True, bottom='flat'),
        dict(id='f5', type='rectpattern', features=['f4'], dir1='X', count1=3, step1=12.+shift, flip1=False, dir2='', count2=1, step2=0)])


@unittest.skipUnless(OCP, 'needs OCP')
class Built(unittest.TestCase):
    """Documents the builder knows the answer to."""
    def volume(self, *features):
        b = R.Builder()
        return b.volume(b.build(dict(features=list(features))))

    def test_block_and_hole(self):
        block = [sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(3), reverse=False)]
        self.assertAlmostEqual(self.volume(*block), 80*50*15, 6)
        hole = [sketch('s2', ('hole', 20, 20)), dict(id='f2', type='hole', sketch='s2', holeType='simple', diameter=10., limit=dim(7), reverse=True, bottom='flat')]
        self.assertAlmostEqual(self.volume(*block, *hole), 60000-math.pi*25*7, 6)
        self.assertAlmostEqual(self.volume(*block, hole[0], dict(hole[1], reverse=False)), 60000-math.pi*25*3, 6)

    def test_ring_by_pappus(self):
        ring = [sketch('s1', ('rect', 10, 0, 4, 6), ('axis', 0, 0, 0, 1)), dict(id='f1', type='shaft', sketch='s1', axis='V', angle1=90., angle2=30.)]
        self.assertAlmostEqual(self.volume(*ring), 24*12*2*math.pi/3, 6)

    def test_a_feature_that_does_not_fit_is_said(self):
        with self.assertRaises(R.Failed):
            self.volume(sketch('s1', ('hole', 0, 0)), dict(id='f2', type='hole', sketch='s1', diameter=10., limit=dim(7), bottom='flat'))


def meshed(shape, sag=0.2):
    """A solid as CATIA would store it: triangles with a chord, corners in single precision."""
    import struct
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_Orientation
    from OCP.TopLoc import TopLoc_Location
    b = R.Builder()
    BRepTools.Clean_s(shape)
    BRepMesh_IncrementalMesh(shape, sag, False, 0.5)
    points, triangles = [], []
    for f in b.faces(shape):
        where = TopLoc_Location()
        t = BRep_Tool.Triangulation_s(f, where)
        at = len(points)
        for i in range(t.NbNodes()):
            p = t.Node(i+1).Transformed(where.Transformation())
            points.append(struct.unpack('<3f', struct.pack('<3f', p.X(), p.Y(), p.Z())))
        for i in range(t.NbTriangles()):
            k = [at+x-1 for x in t.Triangle(i+1).Get()]
            triangles.append(k[::-1] if f.Orientation() == TopAbs_Orientation.TopAbs_REVERSED else k)
    return points, triangles


@unittest.skipUnless(OCP, 'needs OCP')
class Controls(unittest.TestCase):
    """What has to come out as different. The stored side is a mesh of the unchanged plate."""
    @classmethod
    def setUpClass(cls):
        cls.mesh = meshed(R.Builder().build(plate()))

    def verdict(self, doc):
        return R.compare(R.Builder().build(doc), *self.mesh)['equal']

    def changed(self, fid, **fields):
        doc = plate()
        next(f for f in doc['features'] if f['id'] == fid).update(fields)
        return self.verdict(doc)

    def test_same(self):
        self.assertTrue(self.verdict(plate()))

    def test_one_hole_moved(self):
        self.assertFalse(self.verdict(plate(dx=0.01)))
        self.assertTrue(self.verdict(plate(dx=0.0005)))         # below what a stored point can say
        self.assertFalse(self.verdict(plate(shift=0.01)))

    def test_side_turned(self):
        self.assertFalse(self.changed('f3', reverse=False))
        self.assertFalse(self.changed('f2', reverse=True))

    def test_limits_swapped(self):
        self.assertFalse(self.changed('f2', limit1=dim(3), limit2=dim(20)))
        self.assertFalse(self.changed('f4', limit=dim(7.01)))

    def test_pattern_the_other_way(self):
        self.assertFalse(self.changed('f5', flip1=True))
        self.assertFalse(self.changed('f5', count1=2))

    def test_mirror_image(self):
        points, triangles = self.mesh
        m = [(80-x, y, z) for x, y, z in points], [t[::-1] for t in triangles]
        shape = R.Builder().build(plate())
        got = R.compare(shape, *m)
        self.assertLess(abs(got['volume']-got['stored_volume'])/got['volume'], 1e-3)      # the volume alone would not tell
        self.assertLess(got['box'], 1e-3)
        self.assertFalse(got['equal'])


class Read(unittest.TestCase):
    """The reader on shipped parts. Standard library only."""
    def test_block(self):
        doc, _ = R.read(part('ladder/L1_block'))
        pad = next(f for f in doc['features'] if f['type'] == 'pad')
        sk = next(f for f in doc['features'] if f['id'] == pad['sketch'])
        x, y = ([e[k] for e in sk['entities'] if e['type'] == 'point' and not e.get('construction')] for k in 'xy')
        self.assertEqual((pad['limit1'], pad['limit2']['value']), (dim(16), 0))
        self.assertAlmostEqual((max(x)-min(x))*(max(y)-min(y))*16, 179200, 6)

    def test_every_shipped_part_reads(self):
        for name in WORKING:
            doc, _ = R.read(part(name))
            self.assertEqual([f['type'] for f in doc['features'] if f['type'] in ('pad', 'pocket', 'hole')][0], 'pad', name)
            json.dumps(doc)

    def test_the_mesh_is_never_asked(self):
        """The reader works where neither the mesh reader nor the modeller can be loaded."""
        with mock.patch.dict(sys.modules, dict(catpart=None, OCP=None, numpy=None)):
            doc, _ = R.read(part('features/K20_positioned'))
        self.assertEqual(doc, R.read(part('features/K20_positioned'))[0])


    def test_old_names_of_faces(self):
        """A face name as an older release keeps it, made up here byte by byte, and one byte of it wrong."""
        one = lambda n: bytes([n+0x81]) if n < 80 else bytes([0xd1+n//256, n % 256])
        said = lambda key: b'\x81'*4+bytes([0x85+len(key), 0x81+len(key)])+b'\x81'*3+bytes(0x81+ord(c) for c in key)+b'\x81\x20\xdd\x00\x81' \
            if key else b'\x81'*6+b'\x20\xdd\x00\x81'
        links = lambda owner, maker, kids: b'|\x09\x14\0\0\0\x10\xfe'+one(owner)+b'\x82\xd3\xd1\x82'+one(maker)+bytes([0x81+len(kids)])+b''.join(map(one, kids))+b'\x06'
        for owner, maker, key, kids in ((473, 292, '0', [475]), (93, 58, '12', []), (700, 24, None, [5, 600, 79])):
            self.assertEqual(R.early(b'head'+said(key)+b'tail', links(owner, maker, kids)), (owner, maker, key, kids))
        self.assertIsNone(R.early(b'head'+said('0'), links(473, 292, [475])[:-1]+b'\x07'))
        self.assertIsNone(R.early(b'head'+said('12').replace(b'\x87\x83', b'\x87\x84'), links(1, 2, [])))


def reader():
    """A reader without a part, for what works on a document alone."""
    r = R.Reader.__new__(R.Reader)
    r.features, r.beyond, r.sketches, r.from3d = [], [], {}, {}
    return r


class Outlines(unittest.TestCase):
    """Standard library only."""
    def area(self, sk):
        def size(loop):
            p = [q for c in loop for q in R.sampled(c, 200)]
            return abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(p, p[1:]+p[:1])))/2
        rows = R.regions(sk)
        return sum(size(a)-sum(map(size, h)) for a, h in rows)

    def test_one_outline_of_a_multipad_less_those_next_inside(self):
        r = reader()
        r.sketches['s1'] = sk = sketch('s1', ('rect', 0, 0, 40, 40), ('rect', 5, 5, 20, 20), ('rect', 10, 10, 4, 4), ('rect', 50, 0, 3, 3))
        lines = [e['id'] for e in sk['entities'] if e['type'] == 'line']
        for i, size in enumerate((1600-400, 400-16, 16, 9)):
            key = r.region('s1', [n[1:] for n in lines[4*i:4*i+4]], f'9_{i}', 'MultiPad')
            self.assertAlmostEqual(self.area(r.sketches[key]), size, 9)
        with self.assertRaises(R.Refused):
            r.region('s1', [lines[0][1:], lines[1][1:]], '9_9', 'MultiPad')

    def test_open_pocket_runs_on(self):
        r = reader()
        r.sketches['s1'] = sk = sketch('s1', ('rect', 0, 0, 10, 4))
        sk['entities'].pop()                                    # without the line on the left
        r.from3d['s1'] = set()
        r.shut('s1', 'Pocket')
        self.assertAlmostEqual(self.area(sk), 4*(10+1e4), 3)
        r.sketches['s2'] = two = sketch('s2', ('rect', 0, 0, 10, 4))
        two['entities'] = [e for e in two['entities'] if e['type'] == 'point'] + [e for e in two['entities'] if e['type'] == 'line'][:1]
        r.from3d['s2'] = set()
        with self.assertRaises(R.Refused):                      # one line: the ends run apart
            r.shut('s2', 'Pocket')

    def test_surfaces_told_apart(self):
        plane, tube = ('plane', (0., 0., 1.), 5.), ('cylinder', (1., 2., 0.), (0., 0., 1.), 3.)
        from collections import Counter
        self.assertEqual(R.unmatched(Counter([plane, tube]), Counter([('plane', (0., 0., -1.), -5.), ('cylinder', (1., 2., 9.), (0., 0., -1.), 3.)])), ([], []))
        self.assertEqual(R.unmatched(Counter([plane]), Counter([('plane', (0., 0., 1.), 5.01)])), ([plane], [('plane', (0., 0., 1.), 5.01)]))
        self.assertEqual(R.unmatched(Counter([plane, ('other',)]), Counter([plane, tube])), ([], []))      # CATIA keeps many a fillet as another kind


@unittest.skipUnless(OCP, 'needs OCP')
class More(unittest.TestCase):
    """The kinds added for bodies, sweeps and moves."""
    volume = Built.volume

    block = [sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(0), reverse=False)]

    def test_bodies(self):
        other = [dict(id='b9', type='body'), sketch('s9', ('rect', 70, 0, 20, 50)), dict(id='f9', type='pad', sketch='s9', limit1=dim(12), limit2=dim(0), reverse=False)]
        for kind, volume in (('booladd', 54000), ('boolremove', 42000), ('boolintersect', 6000)):
            self.assertAlmostEqual(self.volume(*self.block, *other, dict(id='f10', type=kind, body='b9')), volume, 6)
        cut = [dict(id='b9', type='body'), sketch('s9', ('rect', 70, 0, 20, 50)), dict(id='f9', type='pocket', sketch='s9', limit1=dim(12), limit2=dim(0), reverse=True)]
        self.assertAlmostEqual(self.volume(*self.block, *cut, dict(id='f10', type='boolremove', body='b9')), 42000, 6)
        self.assertAlmostEqual(self.volume(*self.block, *other), 48000+12000, 6)       # side by side, not joined

    def test_three_chamfers_meet_in_a_point(self):
        """Half the length from each face, and not on the flat triangle OCCT leaves."""
        sides = [f'f1:side:{e["id"]}' for e in self.block[0]['entities'] if e['type'] == 'line']
        pairs = [(a, b) for a, b in zip(sides, sides[1:]+sides[:1])]+[(a, end) for a in sides for end in ('f1:start', 'f1:end')]
        b = R.Builder()
        shape = b.build(dict(features=[*self.block, dict(id='f2', type='chamfer', mode='angle', length=2., angle=45., edges=[dict(k='edge', f=list(p)) for p in pairs])]))
        tips = {(round(p.X(), 6), round(p.Y(), 6), round(p.Z(), 6)) for v in b.parts(shape, 'VERTEX') for p in [b.o.BRep_Tool.Pnt_s(v)]}
        self.assertIn((1., 1., 1.), tips)
        self.assertEqual(len(tips), 8*4)
        self.assertEqual(len(b.faces(shape)), 18)

    def test_pattern_with_the_first_one_inside(self):
        hole = [sketch('s2', ('hole', 40, 20)), dict(id='f2', type='hole', sketch='s2', holeType='simple', diameter=4., limit=dim(12), reverse=True, bottom='flat'),
                dict(id='f3', type='rectpattern', features=['f2'], dir1='X', count1=7, step1=10., flip1=False, at1=4, dir2='', count2=1, step2=0)]
        self.assertAlmostEqual(self.volume(*self.block, *hole), 48000-7*math.pi*4*12, 5)
        del hole[-1]['at1']
        self.assertGreater(self.volume(*self.block, *hole), 48000-6*math.pi*4*12)

    def test_wall_sweep_and_moves(self):
        ring = [sketch('s1', ('circle', 0, 0, 10)), dict(id='f1', type='pad', sketch='s1', limit1=dim(5), limit2=dim(0), reverse=False, thin=[1., .5])]
        self.assertAlmostEqual(self.volume(*ring), 5*math.pi*(10.5**2-81), 5)
        path = sketch('s2', ('rect', 0, 0, 30, 1), support='YZ')
        path['entities'] = path['entities'][:2]+[dict(id='e1', type='line', p1='p1', p2='p2')]
        self.assertAlmostEqual(self.volume(sketch('s1', ('circle', 0, 0, 2), support='ZX'), path, dict(id='f1', type='rib', sketch='s1', path='s2')), 30*math.pi*4, 5)
        moved = [dict(id='m1', type='translate', dx=5., dy=0., dz=0.), dict(id='m2', type='split', plane='YZ', reverse=False), dict(id='m3', type='scaling', ratio=.5)]
        self.assertAlmostEqual(self.volume(*self.block, *moved), 6000, 6)
        self.assertAlmostEqual(self.volume(*self.block, dict(id='m1', type='translate', dx=-5., dy=0., dz=0.), moved[1]), 75*50*12, 5)


@unittest.skipUnless(OCP, 'needs OCP')
class Surfaces(unittest.TestCase):
    """The second route: the exact faces stored behind every feature of the shipped parts. Needs no mesh reader."""
    def steps(self, name):
        raw = part(name)
        rows = R.load(raw)
        builder = R.Builder()
        builder.build(R.read(rows)[0])
        return [ok for _, ok in R.walk(raw, rows, builder)]

    def test_each_feature(self):
        for name in WORKING:
            self.assertEqual(set(self.steps(name)), {True}, name)

    def test_a_solid_behind_and_ahead_of_the_tree(self):
        self.assertEqual(self.steps('ablate/A2_solid_behind'), [True, False])
        self.assertEqual(self.steps('ablate/A3_solid_ahead'), [True, False])
        self.assertEqual(self.steps('ablate/A1_display'), [True, True])        # only its display is another

    def test_sides_are_decided(self):
        raw = part('features/K19_pocket_hole')
        found = {name: (a, b) for name, _, a, b in R.decide(raw, R.load(raw))}
        self.assertEqual({found[n] for n in found if n.startswith(('Pad Rev', 'Pocket Rev'))}, {(True, False)})


class Record(unittest.TestCase):
    def test_counts_agree(self):
        r = json.loads(R.RECORD.read_text())
        self.assertEqual(sum(v['designs'] for v in r['states'].values()), r['base']['with_solid_features']['designs'])
        self.assertEqual(r['equal']['designs'], sum(r['states'][k]['designs'] for k in ('equal', 'equal by surfaces')))
        self.assertEqual(r['equal']['designs'], sum(v['designs'] for v in r['equal_by_half'].values()))
        self.assertFalse(r['catia_tested'])
        self.assertLess(R.RECORD.stat().st_size, 300_000)
        for rule, v in r['rules'].items():
            self.assertLessEqual(v.get('no', {}).get('designs', 0), v.get('yes', {}).get('designs', 0), rule)


@unittest.skipUnless(OCP and CATPART, 'needs OCP and catpart-parser')
class Shipped(unittest.TestCase):
    def test_equal(self):
        for name in WORKING:
            raw = part(name)
            self.assertTrue(R.compare(R.Builder().build(R.read(raw)[0]), *R.stored(raw)[:2])['equal'], name)

    def test_parts_whose_tree_and_display_differ_on_purpose(self):
        for name in ('ablate/A1_display', 'ablate/A2_solid_behind', 'ablate/A3_solid_ahead', 'ablate/A4_pocket_off'):
            raw = part(name)
            self.assertFalse(R.compare(R.Builder().build(R.read(raw)[0]), *R.stored(raw)[:2])['equal'], name)


if __name__ == '__main__':
    unittest.main()
