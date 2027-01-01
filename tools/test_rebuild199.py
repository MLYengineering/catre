"""H-199: the reader, the builder and the comparison, on shipped parts, made-up rows and made-up documents. Public parts only where they
are present. The builder needs OCP, the stored mesh catpart-parser. Without them those tests are skipped."""
import importlib.util
import json
import math
from pathlib import Path
import sys
import unittest
from unittest import mock

from tools import names190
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

    def centre(self, *features):
        b = R.Builder()
        return b.mass(b.build(dict(features=list(features))))[2]

    def test_first_angle_turns_to_the_right(self):
        """About +y to the right, +x goes to -z."""
        ring = [sketch('s1', ('rect', 10, 0, 4, 6)), dict(id='f1', type='shaft', sketch='s1', axis='V', angle1=90., angle2=0.)]
        x, y, z = self.centre(*ring)
        self.assertGreater(x, 5)
        self.assertAlmostEqual(z, -x, 6)
        x, y, z = self.centre(ring[0], dict(ring[1], angle1=0., angle2=90.))
        self.assertAlmostEqual(z, x, 6)

    def test_first_length_lies_on_the_named_face(self):
        """Lengths 2 and 5 at the edge of wall 1 (y 0) and the end (z 12)."""
        block = [sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(0), reverse=False)]
        names = [f'f1:side:{next(e["id"] for e in block[0]["entities"] if e["type"] == "line")}', 'f1:end']
        for first, corners in ((names[0], {(0, 10), (5, 12)}), (names[1], {(0, 7), (2, 12)})):
            b = R.Builder()
            shape = b.build(dict(features=[*block, dict(id='f2', type='chamfer', mode='lengths', length=2., length2=5., edges=[dict(k='edge', f=names, first=[first])])]))
            tips = {(round(p.Y(), 6), round(p.Z(), 6)) for v in b.parts(shape, 'VERTEX') for p in [b.o.BRep_Tool.Pnt_s(v)]}
            self.assertEqual(tips-{(0, 0), (50, 0), (50, 12)}, corners)

    def test_places_around_a_first_one_inside(self):
        """Three by two places, the first one is the third and the second. Steps 9 and 7: the copies lie behind it."""
        block = [sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(0), reverse=False),
                 sketch('s2', ('hole', 40, 30)), dict(id='f2', type='hole', sketch='s2', holeType='simple', diameter=4., limit=dim(12), reverse=True, bottom='flat'),
                 dict(id='f3', type='rectpattern', features=['f2'], dir1='X', count1=3, step1=9., flip1=False, at1=3, dir2='Y', count2=2, step2=7., flip2=False, at2=2)]
        v, x = 48000, 6*math.pi*4*12
        at = self.centre(*block)
        self.assertAlmostEqual(at[0], (v*40-x*31)/(v-x), 5)
        self.assertAlmostEqual(at[1], (v*25-x*26.5)/(v-x), 5)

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
        self.assertFalse(self.verdict(plate(dx=0.005)))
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

    def test_a_face_without_stored_corners(self):
        """A step of 0.0015 mm is below every length the comparison can tell. Only that its floor carries no corner gives it away."""
        doc = plate()
        doc['features'] += [sketch('s9', ('rect', 5, 30, 8, 8)), dict(id='f9', type='pocket', sketch='s9', limit1=dim(.0015), limit2=dim(0), reverse=True)]
        got = R.compare(R.Builder().build(doc), *self.mesh)
        self.assertGreater(got['bare'], 0)
        self.assertEqual((got['part'], got['rebuilt_off_share']), (True, 0))
        self.assertLess(abs(got['volume']-got['stored_volume_rounded']), got['room'])
        self.assertFalse(got['equal'])

    def test_a_triangle_stored_twice_is_a_wrong_volume(self):
        points, triangles = self.mesh
        high = [t for t in triangles if all(points[k][2] == 12 for k in t)]
        twice = max(high, key=lambda t: R.size(R.cross(R.sub(points[t[1]], points[t[0]]), R.sub(points[t[2]], points[t[0]]))))
        got = R.compare(R.Builder().build(plate()), points, [*triangles, twice])
        self.assertEqual((got['part'], got['bare'], got['rebuilt_off_share']), (True, 0, 0))
        self.assertFalse(got['equal'])

    def test_a_hole_in_the_mesh(self):
        """Triangles in the plane x 0 add nothing to volume and centroid. That one is missing is seen from the solid alone."""
        points, triangles = self.mesh
        gone = next(t for t in triangles if all(points[k][0] == 0 for k in t))
        got = R.compare(R.Builder().build(plate()), points, [t for t in triangles if t is not gone])
        self.assertEqual((got['part'], got['bare']), (True, 0))
        self.assertLess(abs(got['volume']-got['stored_volume_rounded']), got['room'])
        self.assertFalse(got['equal'])

    def test_room_of_the_volume(self):
        """One in 100,000, half a thousandth of a millimetre on the surface and a tenth of what the chords leave out."""
        got = R.compare(R.Builder().build(plate()), *self.mesh)
        chords = abs(got['stored_volume_rounded']-got['stored_volume'])
        self.assertGreater(chords, 1)
        self.assertAlmostEqual(got['room'], 1e-5*got['volume']+5e-4*got['area']+.1*chords, 9)
        self.assertAlmostEqual(got['room_of_chords'], .1*chords, 9)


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

    def test_stored_geometry_is_never_asked(self):
        """Every way to it is closed: mesh, display, exact faces, exact solid, modeller and the history. The document is the same."""
        import tools
        right = {name: R.read(part(name))[0] for name in WORKING}

        class Closed:
            def __getattr__(self, name):
                raise AssertionError(f'the reader asks stored geometry for {name}')

            def __len__(self, *_):
                raise AssertionError('the reader asks stored geometry')
            __getitem__ = __iter__ = __contains__ = __bool__ = __len__

        def closed(*_):
            raise AssertionError('the reader asks stored geometry')
        ways = ('brep206', 'older233', 'place198', 'freeform216', 'combine196', 'display232', 'body232', 'built226')
        with mock.patch.dict(sys.modules, {**dict(catpart=None, OCP=None, numpy=None), **{f'tools.{w}': Closed() for w in ways}}), \
                mock.patch.multiple(R, Exact=closed, Masses=closed, stored=closed, shown=closed), \
                mock.patch.object(names190, 'history', lambda _: None):
            for way in ways:
                if hasattr(tools, way):
                    at = mock.patch.object(tools, way, Closed())
                    at.start()
                    self.addCleanup(at.stop)
            for name, doc in right.items():
                rows = R.load(part(name))
                rows.past = rows.results_of = rows.result_of = Closed()
                self.assertEqual(R.read(rows)[0], doc, name)
            with self.assertRaises(AssertionError):             # and the lock holds
                R.load(part('ladder/L1_block')).exact()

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


class Tree:
    """A feature tree made up row by row, in the words of the specification. Main body, three reference planes, no geometry."""
    def __init__(self):
        self.rows = []
        planes = [self.row('GSMPlane') for _ in range(3)]
        self.body = self.row('HybridBody', links=dict(_FtrList=[]))
        self.row('MechanicalPart', links=dict(MainTool=self.body, _ReferencePlanes=planes))
        self.planes = planes

    def row(self, kind, owner=None, links=None, value=None, **fields):
        o = dict(serial=len(self.rows)+1, kind=kind, role='', fields=[dict(name=k, value=v) for k, v in fields.items()])
        if value is not None:
            o['value'] = value
        self.rows.append((o, dict(owner=owner, links={k: v for k, v in (links or {}).items() if v is not None})))
        return o['serial']

    def number(self, x): return None if x is None else self.row('Length', value=x)

    def frame(self, o=(0, 0, 0), h=(1, 0, 0), v=(0, 1, 0)):
        return self.row('SketchSupport', DataBloc=[float(x) for q in (h, v, o) for x in q])

    def sketch(self, *things, frame=None):
        """('line', x, y, x, y), ('circle', x, y, r) or ('point', x, y), numbered from 1."""
        s = self.row('PRTSketch', self.body, dict(AbsoluteAxis=frame or self.frame()))
        for n, (kind, *v) in enumerate(things, 1):
            if kind == 'line':
                size = math.dist(v[:2], v[2:])
                self.row('2DLine', s, DataBloc=[*map(float, v[:2]), (v[2]-v[0])/size, (v[3]-v[1])/size, 0., size, 1.], ReportName=[n])
            elif kind == 'circle':
                self.row('2DCircle', s, DataBloc=[*map(float, v[:2]), 0., float(v[2]), 0., 2*math.pi, 1.], ReportName=[n])
            else:
                self.row('2DPoint', s, DataBloc=[float(x) for x in v], MngFlgs=b'\x80', ReportName=[n])
        return s

    def rect(self, x, y, w, h, **more):
        """Elements 1 to 4: below, right, above, left."""
        p = (x, y), (x+w, y), (x+w, y+h), (x, y+h)
        return self.sketch(*(('line', *p[i], *p[(i+1) % 4]) for i in range(4)), **more)

    def limit(self, kind, length=None, plane=None):
        return self.row('Limit', links=dict(Type=self.number(kind), Length=self.number(length), Init=plane))

    def feature(self, kind, links=None, **fields):
        before = self.rows[self.body-1][1]['links']['_FtrList']
        f = self.row(kind, self.body, dict(links or {}), NewActivity=1, **fields)
        self.rows[f-1][1]['links'].update(ResultOUT=self.row('Solid', f), **({'ResultIN': (before[-1], 'ResultOUT')} if before else {}))
        before.append(f)
        return f

    def prism(self, kind, sketch, rev, end, start=(0, 0.), links=None, **fields):
        return self.feature(kind, dict(Profile=self.row('Profile', links=dict(ProfileList=[sketch])), Direction=self.row('Direction', Rev=rev),
                                       EndLimit=self.limit(*end), StartLimit=self.limit(*start), **(links or {})), **fields)

    def block(self):
        """80 x 50 x 12 on XY. Outward normals of its walls 1 to 4: -y, +x, +y, -x."""
        return self.prism('Pad', self.rect(0, 0, 80, 50), 0, (0, 12.))

    def named(self, tree):
        label, makers = names190.text(tree)
        return self.row('BrpRsur', links=dict(_Support=self.row('ShortBrpLocation', links=dict(_SpecList=makers), _Label=label)))

    def wall(self, f, n):
        sk = self.rows[self.rows[f-1][1]['links']['Profile']-1][1]['links']['ProfileList'][0]
        return 'E', f, '0', ('E', sk, str(n))

    def edge(self, left, right):
        return self.row('FeatureFEDGE', links=dict(Label=self.row('BrpIRedge', links=dict(_Supports=[self.named(left), self.named(right)]))))

    def face(self, tree): return self.row('FeatureFSUR', links=dict(Label=self.named(tree)))

    def read(self):
        return R.read(names190.Part(self.rows))[0]


def last(doc): return doc['features'][-1]


def way(ref, flip):
    """The direction a document names, as numbers."""
    return tuple(-x if flip and x else x for x in R.AXES[ref])


class Rules(unittest.TestCase):
    """Each rule on rows made up here. What is expected is what the stored solids show, worked out by hand for the made-up part, not
    taken from the reader. Standard library only. `Built` and `Turns` hold what the builder makes of the same words."""
    def test_side_of_a_pad_a_pocket_and_a_hole(self):
        for kind, rev, against in (('Pad', 0, False), ('Pad', 1, True), ('Pocket', 0, True), ('Pocket', 1, False)):
            t = Tree()
            t.block()
            t.prism(kind, t.rect(10, 10, 5, 5), rev, (0, 3.))
            # a Pocket of the program runs against the normal unless reversed, a Pad along it
            self.assertEqual(last(t.read())['reverse'], against, (kind, rev))

    def drilled(self, rev, section=None, plane=False):
        t = Tree()
        t.block()
        profile = None if section is None else t.row('PRTSketch', links=dict(AbsoluteAxis=t.frame((20, 20, 0), section, (1, 0, 0))))
        t.feature('Hole', dict(Sketch=t.sketch(('point', 20, 20)), Diameter=t.number(6.), StartLimit=t.limit(0, 5.), EndLimit=t.limit(2),
                               Profile=profile, RefPlane=t.row('GSMPlane') if plane else None), Type=0, Rev=rev, BottomType=0)
        return last(t.read())

    def test_section_of_a_hole_says_where_it_goes(self):
        self.assertFalse(self.drilled(1)['reverse'])            # no section: Rev alone, against the normal
        self.assertTrue(self.drilled(R.MINUS)['reverse'])
        self.assertTrue(self.drilled(1, (0, 0, 1), plane=True)['reverse'])      # the section runs along the normal, whatever Rev says
        self.assertFalse(self.drilled(R.MINUS, (0, 0, -1), plane=True)['reverse'])
        with self.assertRaises(R.Refused):                      # its own plane and no section
            self.drilled(1, plane=True)

    def test_limit_types(self):
        for kind, mode in ((2, 'next'), (3, 'last'), (6, 'thru')):
            t = Tree()
            t.block()
            t.prism('Pocket', t.rect(10, 10, 5, 5), 1, (kind,))
            doc = t.read()
            self.assertEqual(last(doc)['limit1'], dict(mode=mode, turns=True), kind)
            self.assertEqual('limit '+mode in doc['beyond'], mode != 'last')
            t = Tree()
            t.block()
            t.prism('Pad', t.rect(10, 10, 5, 5), 1, (kind,))
            self.assertEqual(last(t.read())['limit1'], dict(mode=mode), kind)   # a Pad was never seen to turn round
        t = Tree()
        t.block()
        t.prism('Pocket', t.rect(10, 10, 5, 5), 1, (5, 1.))
        with self.assertRaises(R.Refused):
            t.read()

    def chamfered(self, side, flat=False):
        t = Tree()
        f = t.block()
        wall, top = t.wall(f, 1), ('E', f, '2')
        what = t.face(top) if flat else t.edge(wall, top)
        t.feature('Chamfer', dict(RibbonList=[t.row('ChamferRibbon', links=dict(
            ObjectList=[what], Length1=t.number(2.), Length2=t.number(5.), Angle=t.number(45.)), Mode=0, ReferenceFace=side)]))
        return last(t.read()), f'f{f}:side:e1', f'f{f}:end'

    def test_reference_face_of_a_chamfer(self):
        got, left, right = self.chamfered(0)
        self.assertEqual((got['length'], got['length2'], got['edges'][0]['first']), (2, 5, [left]))
        got, left, right = self.chamfered(1)
        self.assertEqual(got['edges'][0]['first'], [right])
        got, _, top = self.chamfered(0, flat=True)              # all edges of a face: 0 is that face, 1 its neighbours
        self.assertEqual((got['edges'][0].get('first'), got['edges'][0].get('second')), ([top], None))
        got, _, top = self.chamfered(1, flat=True)
        self.assertEqual((got['edges'][0].get('first'), got['edges'][0].get('second')), (None, [top]))

    def row_of(self, line1, line2=None, sens=(1, 1), at=(1, 1), places=None):
        """A RectPattern of three and two places. The lines are made by functions of the tree and the block."""
        t = Tree()
        f = t.block()
        p = t.prism('Pocket', t.rect(30, 20, 4, 4), 1, (0, 3.))
        t.feature('RectPattern', dict(Item=[p], Nb1=t.number(3), Nb2=t.number(2), Step1=t.number(9.), Step2=t.number(7.), Nu=t.number(at[0]), Nv=t.number(at[1]),
                                      Line1=line1(t, f), Line2=line2(t, f) if line2 else None, Site=t.row('Site', Posj=places) if places else None),
                  Sens1=sens[0], Sens2=sens[1])
        return t.read()

    def test_direction_along_an_edge_is_right_cross_left(self):
        # left is wall 1, outward -y. Right is the end, outward +z. z x -y = x
        front = lambda t, f: t.edge(t.wall(f, 1), ('E', f, '2'))
        back = lambda t, f: t.edge(('E', f, '2'), t.wall(f, 1))
        # left wall 2, +x, right wall 3, +y: y x x = -z
        up = lambda t, f: t.edge(t.wall(f, 2), t.wall(f, 3))
        for line, sens, is_ in ((front, 1, (1, 0, 0)), (front, 0, (-1, 0, 0)), (back, 1, (-1, 0, 0)), (back, 0, (1, 0, 0)), (up, 1, (0, 0, -1)), (up, 0, (0, 0, 1))):
            got = last(self.row_of(line, line, (sens, sens)))
            self.assertEqual((way(got['dir1'], got['flip1']), way(got['dir2'], got['flip2'])), (is_, is_))

    def test_an_edge_in_a_hollow_runs_the_other_way(self):
        # a Pocket from z 0 upwards. Its wall 1 at y 20 looks into the hole, +y, its floor down, -z. left x right = y x -z = -x
        def pocket(left):
            def line(t, f):
                p = t.prism('Pocket', t.rect(60, 20, 4, 4), 0, (0, 3.))
                faces = t.wall(p, 1), ('E', p, '2')
                return t.edge(*(faces if left else faces[::-1]))
            return line
        for left, sens, is_ in ((True, 1, (-1, 0, 0)), (True, 0, (1, 0, 0)), (False, 1, (1, 0, 0))):
            got = last(self.row_of(pocket(left), sens=(sens, 1)))
            self.assertEqual(way(got['dir1'], got['flip1']), is_)

    def test_an_edge_in_a_corner_of_an_outline(self):
        """An L of two walls each way. Left is a wall that looks along +y, right one along +x. Where they stand out it is x x y = z, in the corner -z."""
        corners = (0, 0), (60, 0), (60, 20), (20, 20), (20, 40), (0, 40)
        for walls, is_ in (((3, 2), (0, 0, 1)), ((3, 4), (0, 0, -1)), ((5, 4), (0, 0, 1))):
            t = Tree()
            f = t.prism('Pad', t.sketch(*(('line', *a, *b) for a, b in zip(corners, corners[1:]+corners[:1]))), 0, (0, 12.))
            p = t.prism('Pocket', t.rect(5, 5, 4, 4), 1, (0, 3.))
            t.feature('RectPattern', dict(Item=[p], Nb1=t.number(3), Step1=t.number(3.), Line1=t.edge(*(t.wall(f, w) for w in walls))), Sens1=1)
            got = last(t.read())
            self.assertEqual(way(got['dir1'], got['flip1']), is_, walls)

    def test_direction_from_a_plane_and_an_axis(self):
        for n, (one, two) in enumerate((((1, 0, 0), (0, 1, 0)), ((0, 1, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0)))):
            plane = lambda t, f: t.planes[n]
            got = last(self.row_of(plane, plane))
            self.assertEqual((way(got['dir1'], got['flip1']), way(got['dir2'], got['flip2'])), (one, two))
        axis = lambda t, f: t.row('GSMAxisExplicit', AxisReferenceNumber=2)
        for sens, is_ in ((1, (0, 1, 0)), (0, (0, -1, 0))):
            got = last(self.row_of(axis, sens=(sens, 1)))
            self.assertEqual((way(got['dir1'], got['flip1']), got['count2']), (is_, 1))

    def test_place_of_the_first_one(self):
        axis = lambda t, f: t.row('GSMAxisExplicit', AxisReferenceNumber=1)
        doc = self.row_of(axis, axis, at=(3, 2))
        self.assertEqual((last(doc)['at1'], last(doc)['at2']), (3, 2))
        self.assertIn('seed inside the pattern', doc['beyond'])
        self.assertNotIn('at1', last(self.row_of(axis, axis)))

    def test_a_3_in_posj_is_no_empty_place(self):
        axis = lambda t, f: t.row('GSMAxisExplicit', AxisReferenceNumber=1)
        self.assertNotIn('skip', last(self.row_of(axis, axis, places=[0, 0, R.MINUS, 3, R.MINUS, 3, R.MINUS, R.MINUS])))

    def test_sense_of_a_part_of_a_turn(self):
        for sens, angle in ((1, 30), (0, -30)):
            for line in (lambda t, f: t.row('GSMAxisExplicit', AxisReferenceNumber=3), lambda t, f: t.face(('E', f, '2'))):      # the end looks along z
                t = Tree()
                f = t.block()
                p = t.prism('Pocket', t.rect(30, 20, 4, 4), 1, (0, 3.))
                t.feature('CircPattern', dict(Item=[p], AngularNumber=t.number(3), AngularStep=t.number(30.), Direction=line(t, f)), AxialSens=sens)
                got = last(t.read())
                self.assertEqual((got['axis'], got['angle']), ('Z', angle))

    def test_part_of_a_turn(self):
        for rev, angles in ((0, (90, 20)), (1, (20, 90))):
            t = Tree()
            frame = t.frame()
            sk = t.rect(10, 0, 4, 6, frame=frame)
            v = t.row('2DAxis_VDirection', links=dict(PlanarSupport=frame))
            t.rows[frame-1][1]['owner'] = sk
            t.feature('Shaft', dict(Profile=t.row('Profile', links=dict(ProfileList=[sk])), Axis=t.row('Axis', links=dict(Direction=v), Rev=rev),
                                    EndAngle=t.number(90.), StartAngle=t.number(20.)))
            got = last(t.read())
            self.assertEqual((got['axis'], got['angle1'], got['angle2']), ('V', *angles), rev)

    def test_thin_wall(self):
        t = Tree()
        sk = t.sketch(('circle', 0, 0, 10))
        t.prism('Pad', sk, 0, (0, 5.), links=dict(ThickThin1=t.number(1.), ThickThin2=t.number(.5)), Thin=1)
        self.assertEqual(last(t.read())['thin'], [1, .5])       # inside, outside

    def test_split(self):
        t = Tree()
        t.block()
        t.feature('Split', dict(SplitPlane=t.planes[1]), SplitType=0)
        self.assertFalse(last(t.read())['reverse'])             # keeps the side the normal points to

    def test_a_definition_that_is_not_computed_is_counted(self):
        """What stands in the rows and is taken from the stored element all the same is not called an element without a definition."""
        for how, defined in (('GSMPlaneAngle', 1), (None, 0)):
            t = Tree()
            t.block()
            plane = t.row('GSMPlane', links=dict(TypeObject=t.row(how) if how else None))
            t.feature('Split', dict(SplitPlane=plane), SplitType=0)
            rows = names190.Part(t.rows)
            rows.exact = lambda: mock.Mock(datum=lambda s: ('plane', (0., 0., 1.), 5.))
            doc = R.read(rows)[0]
            self.assertEqual((doc['given'], doc['given_though_defined']), (1, defined))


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
class Turns(unittest.TestCase):
    """Limits 3 and 6 through a part with a gap: 80 x 50, from z 0 to 12 and from z 20 to 30."""
    part = [sketch('s1', ('rect', 0, 0, 80, 50)), dict(id='f1', type='pad', sketch='s1', limit1=dim(12), limit2=dim(0), reverse=False),
            dict(id='f2', type='pad', sketch='s1', limit1=dim(30), limit2=dim(-20), reverse=False),
            sketch('s3', ('rect', 70, 0, 10, 50)), dict(id='f3', type='pad', sketch='s3', limit1=dim(30), limit2=dim(0), reverse=False),
            sketch('s4', ('rect', 10, 10, 5, 5)), sketch('s5', ('hole', 40, 25))]
    whole = 80*50*22+10*50*8

    def cut(self, **fields):
        b = R.Builder()
        f = dict(dict(id='f6', type='pocket', sketch='s4', limit2=dim(0), reverse=True), **fields)
        shape = b.build(dict(features=[*self.part, f]))
        return round(self.whole-b.volume(shape), 6), b.turned

    def test_to_the_next_wall_and_to_the_last(self):
        self.assertEqual(self.cut(limit1=dict(mode='last', turns=True)), (25*22, []))
        self.assertEqual(self.cut(limit1=dict(mode='thru', turns=True)), (25*12, []))
        hole = dict(type='hole', sketch='s5', holeType='simple', diameter=2., bottom='flat')
        self.assertAlmostEqual(self.cut(**hole, limit=dict(mode='last', turns=True))[0], 22*math.pi, 5)
        self.assertAlmostEqual(self.cut(**hole, limit=dict(mode='thru', turns=True))[0], 12*math.pi, 5)

    def test_it_turns_round_only_where_the_document_lets_it_and_says_so(self):
        """Nothing lies below z 0. CATIA then cut upwards."""
        hole = dict(type='hole', sketch='s5', holeType='simple', diameter=2., bottom='flat')
        for mode, size in (('last', 22), ('thru', 12)):
            self.assertEqual(self.cut(reverse=False, limit1=dict(mode=mode, turns=True)), (25*size, [('f6', mode, 'nothing ahead')]))
            got, turned = self.cut(**hole, reverse=False, limit=dict(mode=mode, turns=True))
            self.assertAlmostEqual(got, size*math.pi, 5)
            self.assertEqual(turned, [('f6', mode, 'nothing ahead')])
            with self.assertRaises(R.Failed):
                self.cut(reverse=False, limit1=dict(mode=mode))
            self.assertEqual(self.silent(hole, mode), [])

    def test_a_plane_behind_turns_the_whole_feature(self):
        """The plane lies 10 behind. The offset counts on from it and the second length goes the other way: 10+2 and 3."""
        b = R.Builder()
        shape = b.build(dict(features=[dict(id='p1', type='plane', mode='offset', ref='XY', offset=-10.), sketch('s1', ('rect', 0, 0, 8, 5)),
                                       dict(id='f1', type='pad', sketch='s1', limit1=dict(mode='plane', ref='p1', value=2.), limit2=dim(3), reverse=False)]))
        low, high = b.box(shape)
        self.assertAlmostEqual(low[2], -12, 6)
        self.assertAlmostEqual(high[2], 3, 6)
        self.assertEqual(b.turned, [('f1', 'plane', 'the plane lies behind')])

    def silent(self, hole, mode):
        b = R.Builder()
        try:
            b.build(dict(features=[*self.part, dict(hole, id='f6', reverse=False, limit=dict(mode=mode))]))
        except R.Failed:
            pass
        return b.turned

    def test_a_side_that_fits_both_ways_because_it_turned_is_called_so(self):
        self.assertEqual(R.say('Pocket Rev 1', True, True, True), 'turned')
        self.assertEqual(R.say('Pocket Rev 1', True, True, False), 'both')
        self.assertEqual(R.say('Pocket limit type 3 turns round where nothing lies ahead', True, False, True), 'yes')
        self.assertEqual(R.say('Pocket Rev 1', False, True, False), 'no')
        self.assertEqual(R.say('Pocket Rev 1', False, False, True), 'none')


class Verdict(unittest.TestCase):
    """Who decides. Standard library only."""
    mesh = dict(equal=True, points=True, part=True)

    def test_order(self):
        self.assertEqual(R.judged(False, True, True, self.mesh, True), 'not a valid solid')
        self.assertEqual(R.judged(False, False, True, self.mesh, True), 'different')
        self.assertEqual(R.judged(True, True, False, dict(self.mesh, equal=False)), R.EXACT)       # the exact solid against the mesh
        self.assertEqual(R.judged(True, False, True, self.mesh, True), 'different')
        self.assertEqual(R.judged(True, None, False, self.mesh, True), R.MESH)
        self.assertEqual(R.judged(True, None, True, None), R.FACES)
        self.assertEqual(R.judged(True, None, False, None), 'no geometry')
        coarse = dict(equal=False, points=False, part=True)
        self.assertEqual([R.judged(True, None, fine, coarse, closed) for fine, closed in ((True, False), (True, True), (False, False), (False, True))],
                         [R.FACES, 'different', 'mesh incomplete', 'different'])

    def test_how_near(self):
        self.assertTrue(R.agrees([9e-6, 9e-6, 2.9e-3, 1.9e-3]))
        for i, x in enumerate((1.1e-5, 1.1e-5, 3.1e-3, 2.1e-3)):
            self.assertFalse(R.agrees([x if i == j else 0. for j in range(4)]), i)
        self.assertFalse(R.agrees([0., 0., 0., None]))


@unittest.skipUnless(OCP, 'needs OCP')
class Solids(unittest.TestCase):
    """The third route: the exact solid itself."""
    def both(self, name):
        raw = part(name)
        rows = R.load(raw)
        doc, b = R.read(rows)[0], R.Builder()
        b.build(doc)
        return raw, rows, doc, b

    def test_shipped_parts(self):
        for name in WORKING:
            raw, rows, doc, b = self.both(name)
            self.assertTrue(b.valid(), name)
            self.assertIs(R.as_stored(raw, rows, doc, b)['equal'], True, name)
        raw, rows, doc, b = self.both('ladder/L1_block')
        solid = R.Masses(raw, rows).of(next(s for s in rows.rows if rows.kind(s) == 'Solid'))
        self.assertAlmostEqual(solid[0], 179200, 6)
        self.assertEqual(len(solid[3]), 8)

    def test_another_solid(self):
        for name in ('ablate/A2_solid_behind', 'ablate/A3_solid_ahead'):
            self.assertIs(R.as_stored(*self.both(name))['equal'], False, name)

    def test_volume_area_and_centroid_alone_do_not_do(self):
        """Two bosses on a cross of two planes of symmetry, and the same turned by a quarter about the middle."""
        def made(a, b):
            k = R.Builder()
            return k, k.build(dict(features=[sketch('s1', ('rect', -20, -20, 40, 40)), dict(id='f1', type='pad', sketch='s1', limit1=dim(5), limit2=dim(0), reverse=False),
                                             sketch('s2', ('rect', a-2, b-2, 4, 4), ('rect', -a-2, -b-2, 4, 4)),
                                             dict(id='f2', type='pad', sketch='s2', limit1=dim(9), limit2=dim(0), reverse=False)]))
        k, shape = made(12, 0)
        other, turned = made(0, 12)
        corners = [(p.X(), p.Y(), p.Z()) for v in other.parts(turned, 'VERTEX') for p in [other.o.BRep_Tool.Pnt_s(v)]]
        off = R.beside(k, shape, (*other.mass(turned), corners))
        self.assertLess(max(off[:3]), 1e-9)
        self.assertGreater(off[3], 1)
        self.assertFalse(R.agrees(off))
        self.assertTrue(R.agrees(R.beside(other, turned, (*other.mass(turned), corners))))

    def test_a_solid_that_is_none(self):
        """A prism over an outline that crosses itself has faces and no inside."""
        k = R.Builder()
        w = k.o.BRepBuilderAPI_MakePolygon(*[k.pnt(p) for p in ((0, 0, 0), (10, 10, 0), (10, 0, 0), (0, 10, 0))], True).Wire()
        face = k.o.BRepBuilderAPI_MakeFace(k.o.gp_Pln(k.pnt((0, 0, 0)), k.dir((0, 0, 1))), w, True).Face()
        k.bodies = {'main': R.Body(k.o.BRepPrimAPI_MakePrism(face, k.vec((0, 0, 5))).Shape(), [])}
        self.assertFalse(k.valid())
        k.build(plate())
        self.assertTrue(k.valid())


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
        found = {name: (a, b) for name, _, a, b, _ in R.decide(raw, R.load(raw))}
        self.assertEqual({found[n] for n in found if n.startswith(('Pad Rev', 'Pocket Rev'))}, {(True, False)})


class Record(unittest.TestCase):
    """The counting on results made up here, and the record beside what the note says."""
    def result(self, state, **more):
        doc = dict(features=[dict(id='f1', type='pocket')], bodies=dict(main=1), beyond=[])
        return dict(dict(state=state, tree=['Pad'], kinds=['pad'], beyond=[], doc=doc, pending=0, given=0, valid=True, turned=[], mass=[10., 20.], decided=[], steps=[],
                         exact=dict(equal=True), own=dict(equal=None)), **more)

    def test_counting(self):
        mesh = lambda equal, room=.1, chords=.09: dict(equal=equal, volume=10., room=room, room_of_chords=chords)
        exact = lambda equal, x=0.: dict(equal=equal, off=[x, x, 0., 0.])
        got = dict(a=self.result(R.EXACT, own=exact(True), got=mesh(True), mesh='complete', turned=[('f1', 'last', 'nothing ahead')],
                                 decided=[['Pocket Rev 1', False, 'turned', 'feature'], ['x', 1, 'both', 'whole']]),
                   b=self.result(R.EXACT, own=exact(True, 5e-6), got=mesh(False), decided=[['Pocket Rev 1', False, 'yes', 'feature']]),
                   c=self.result(R.MESH, got=mesh(True, .001, .0001), mesh='inferred', mass=[11., 20.], decided=[['Pocket Rev 1', False, 'no', 'feature']]),
                   d=self.result(R.FACES, mass=[12., 20.], given=2, doc=dict(features=[], bodies=dict(main=1), beyond=[], given_though_defined=1)),
                   e=self.result('different', own=exact(False, 5e-5), got=mesh(True), mesh='complete'),
                   f=self.result('not a valid solid', own=exact(True), got=mesh(True)),
                   g=dict(state='refused', why=['Pad', 'no reason'], tree=['Pad']), h=dict(state='refused', why=['', 'before R19']), i=dict(state='refused', why=['rows', 'x'], tree=[]))
        r = R.record(got, {k: {} for k in got}, {k: (k, n) for n, k in enumerate(got)})
        self.assertEqual({k: v['designs'] for k, v in r['states'].items()},
                         {R.EXACT: 2, R.MESH: 1, R.FACES: 1, 'different': 1, 'not a valid solid': 1, 'refused': 1})
        self.assertEqual((r['base']['designs'], r['base']['with_solid_features']['designs'], r['tried']['designs']), (9, 7, 6))
        self.assertEqual((r['equal'], r['distinct_solids_equal'], r['distinct_solids_equal_to_the_exact_solid']), (dict(designs=4, producers=4), 3, 1))
        self.assertEqual(r['of_the_equal']['not_to_one_in_a_million'], 1)
        self.assertEqual(sorted(r['of_the_equal']['exact_solid_and_mesh'].values()), [0, 1, 1, 2])
        self.assertEqual(r['of_the_equal']['exact_solid_and_mesh']['another to the exact solid, mesh equal'], 1)
        self.assertEqual({k: (v['designs'], v['above_one_in_a_thousand'], v['mostly_for_the_chords']) for k, v in r['room_of_the_volume_by_mesh'].items()},
                         {'equal by the mesh': (4, 3, 3), 'equal by the mesh alone': (1, 0, 0)})
        self.assertEqual(r['turned_round']['equal'], {'pocket, limit last: nothing ahead': dict(designs=1, producers=1)})
        self.assertEqual({w: v if w == 'no say' else v['designs'] for w, v in r['rules']['Pocket Rev 1 = False'].items()}, dict(yes=1, no=1, turned=1, **{'no say': 0}))
        self.assertEqual(r['rules']['x = 1'], {'no say': 1})
        self.assertEqual((r['near_the_exact_solid_and_not_counted'], r['of_them_with_a_definition_in_the_rows']['designs']), (1, 1))

    def test_the_note_says_what_the_record_holds(self):
        r, note = json.loads(R.RECORD.read_text()), (ROOT/'formats/h199.md').read_text()
        n = lambda x: f'{x:,}'
        for words in (f"{n(r['base']['with_solid_features']['designs'])} public designs hold a solid feature", f"{n(r['tried']['designs'])} were tried",
                      *(f"| {word} | {n(r['states'][word]['designs'])} |" for word in (*R.RIGHT, 'different', 'not a valid solid', 'not built')),
                      f"{n(r['equal']['designs'])} designs, {r['equal']['producers']} producers, {n(r['distinct_solids_equal'])} different solids"):
            self.assertTrue(words in ' '.join(note.replace('**', '').split()), words)
        self.assertFalse(r['catia_tested'])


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
