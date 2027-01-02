"""H-224: paths, outlines and surfaces from wireframe rows. The rows are made here with the fields H-188 names. They show
that the reader follows the names, not what CATIA means by them: each reading waits for the stored solid."""
import unittest

from catre import studio
from tools import forms224, native212, place198 as P, wire224
from tools.test_native212 import BLOCK, POCKET, pad, plan, rect


class Wires(unittest.TestCase):
    def setUp(self):
        raw = studio.write(plan([BLOCK, POCKET, pad('B', rect(0, 0, 5, 5), 30)]), 'specification')[0]
        self.doc = doc = studio._opened(raw)
        doc.places = native212.Places(raw, doc.spec)
        self.part, self.rows = doc.places().part, doc.places.rows
        self.top = 9000
        self.planes = {k: native212._plane(self.rows, k) for k in ('XY', 'YZ', 'ZX')}

    def add(self, kind, values=(), **links):
        """A row with these numbers and links. A number in place of a link gets a row of its own."""
        self.top += 1
        s = self.top
        size = lambda v: self.add('LENGTH', value=v) if isinstance(v, float) else v
        links = {n: [size(x) for x in v] if isinstance(v, list) else size(v) for n, v in links.items() if n != 'value'} | ({'value': links['value']} if 'value' in links else {})
        o = dict(kind=kind, role=kind, serial=s, flag=8, ident=s, fields=[dict(name=n, value=v, type=28) for n, v in dict(values).items()], value=links.pop('value', None))
        self.part.rows[s] = o, dict(owner=None, links=links)
        self.doc.objects[s], self.doc.links[s], self.doc.owner[s] = o, dict(owner=None, links=links), None
        return s

    def point(self, *q):
        return self.add('GSMPoint', TypeObject=self.add('GSMPointCoord', Values=list(map(float, q))))

    def line(self, a, b, **more):
        return self.add('GSMLine', TypeObject=self.add('GSMLinePtPt', FirstPoint=self.point(*a), SecondPoint=self.point(*b), **more))

    def home(self, name):
        s = self.doc.find(name)
        return self.doc.serials(self.doc.links[self.doc.links[s]['links']['Profile']]['links']['ProfileList'])[0]

    def refused(self, why, how, *args):
        with self.assertRaisesRegex(native212.Refused, why):
            how(*args)

    # ---- paths

    def test_one_line(self):
        way, = wire224.path(self.doc, self.line((1, 2, 3), (1, 2, 13)))
        (x, y), (u, v) = way['points']
        self.assertEqual((way['plane'], way['open'], way['edges'], x, y), ('frame', True, [['line']], 0, 0))
        self.assertAlmostEqual(abs(u)+abs(v), 10)
        o, h, _ = way['frame']
        self.assertEqual([o[k]+u*h[k] for k in range(3)], [1, 2, 13])
        self.refused('runs on past', wire224.path, self.doc, self.line((0, 0, 0), (1, 0, 0), Length1=3.0))
        self.assertEqual(len(wire224.path(self.doc, self.line((0, 0, 0), (1, 0, 0), Length1=0.0))), 1)
        d = self.add('GSMDirection', RatioX=0.0, RatioY=0.0, RatioZ=1.0)
        ray = self.add('GSMLine', TypeObject=self.add('GSMLinePtDir', RefPoint=self.point(1, 0, 0), Direction=d, Values=[0.0, 20.0]))
        ends = [sorted([w['frame'][0][k]+p[0]*w['frame'][1][k] for k in range(3)] for p in w['points']) for w in wire224.path(self.doc, ray)]
        self.assertEqual(ends, [[[1, 0, 0], [1, 0, 20]], [[1, 0, -20], [1, 0, 0]]])

    def test_a_join_in_a_plane_and_in_space(self):
        a, b, c = self.line((0, 0, 0), (10, 0, 0)), self.line((10, 8, 0), (10, 0, 0)), self.line((10, 8, 5), (10, 8, 0))
        way, = wire224.path(self.doc, self.add('GSMAssemble', Elements=[a, b]))
        self.assertEqual((len(way['points']), way['edges'], way['open']), (3, [['line']]*2, True))
        ways = wire224.path(self.doc, self.add('GSMAssemble', Elements=[c, a, b]))
        self.assertEqual([w.get('twist') for w in ways], [None, True])
        self.assertIn(ways[0]['space'], ([['line', [0, 0, 0], [10, 0, 0]], ['line', [10, 0, 0], [10, 8, 0]], ['line', [10, 8, 0], [10, 8, 5]]],
                                         [['line', [10, 8, 5], [10, 8, 0]], ['line', [10, 8, 0], [10, 0, 0]], ['line', [10, 0, 0], [0, 0, 0]]]))
        self.refused('not one connected curve', wire224.path, self.doc, self.add('GSMAssemble', Elements=[a, c]))
        ring = self.add('GSMAssemble', Elements=[a, b, self.line((0, 0, 0), (10, 8, 0))])
        way, = wire224.path(self.doc, ring)
        self.assertEqual((len(way['points']), 'open' in way), (3, False))

    def test_helix(self):
        make = lambda *values, **more: self.add('GSMHelix', values, **{**dict(Direction=self.line((0, 0, 0), (0, 0, 1)), RefPoint=self.point(20, 0, 5), Pitch=10.0, Number=25.0, Angle1=0.0, Angle2=0.0), **more})
        ways = wire224.path(self.doc, make(('Orientation', 0), ('InvertDirection', 1), ('TransitionType', 0)))
        self.assertEqual(ways[0], dict(space=[['helix', [0, 0, 0], [0, 0, -1], [20, 0, 5], 10, 25, 1]]))
        self.assertEqual({(w['space'][0][2][2], w['space'][0][6], w.get('twist', False)) for w in ways}, {(a, b, c) for a in (1, -1) for b in (1, -1) for c in (True, False)})
        self.refused('taper', wire224.path, self.doc, make(Angle2=5.0))
        self.refused('not read: RadiusLaw', wire224.path, self.doc, make(RadiusLaw=self.planes['XY']))
        self.refused('without pitch', wire224.path, self.doc, make(RefPoint=self.point(0, 0, 5)))

    def circle(self, limits, *angles, r=4.0, middle=(0, 0, 0)):
        d = self.add('GSMCircleCtrRad', Center=self.point(*middle), Support=self.planes['XY'], Radius=r, FirstDirection=self.add('GSMDirection', RatioX=1.0, RatioY=0.0, RatioZ=0.0))
        return self.add('GSMCircle', dict(Limits=limits), TypeObject=d, **({'Angle': list(map(float, angles))} if angles else {}))

    def test_circle(self):
        way, = wire224.path(self.doc, self.circle(1))
        self.assertEqual(way['circle'][2], 4)
        ways = wire224.path(self.doc, self.circle(0, 0, 90))
        self.assertEqual([(len(w['points']), w['edges'][0][0], w['open']) for w in ways], [(2, 'arc', True)]*2)
        self.refused('does not lie in its plane', wire224.path, self.doc, self.circle(1, middle=(0, 0, 2)))
        place, rings = wire224.outline(self.doc, self.circle(1, middle=(3, 2, 0)))
        self.assertEqual((place['frame'][0], rings), ([3, 2, 0], [dict(circle=[0, 0, 4])]))
        self.refused('an arc alone', wire224.outline, self.doc, self.circle(0, 0, 90))

    def test_a_circle_through_points(self):
        held = [0.0, 0.0, 0.0, 5.0, 1.0, 0.0, 0.0]
        made = lambda kind, limits, math, **links: self.add('GSMCircle', dict(Limits=limits, CenterMath=math), TypeObject=self.add(kind, **links))
        two = lambda limits, math=held, end=(0, 5, 0): made('GSMCircle2PointsRad', limits, math, FirstPoint=self.point(5, 0, 0), SecondPoint=self.point(*end), Support=self.planes['XY'], Radius=5.0)
        half = 5*.5**.5
        for limits, signs in ((2, (1, -1)), (3, (-1, 1))):      # the shorter way first, or the longer one
            for way, sign in zip(wire224._wires(self.doc, two(limits)), signs, strict=True):
                (kind, a, b, c), = way
                self.assertEqual((kind, [round(x, 9) for x in a+c]), ('arc', [5, 0, 0, 0, 5, 0]))
                self.assertAlmostEqual(b[0], sign*half)
        (piece,), = wire224._wires(self.doc, two(1))
        self.assertEqual((piece[0], piece[1]), ('circle', [0, 0, 0]))
        three = made('GSMCircle3Points', 2, held, Element1=self.point(5, 0, 0), Element2=self.point(-5, 0, 0), Element3=self.point(0, -5, 0))
        ((_, _, b, _),), = wire224._wires(self.doc, three)      # past the second point, so the longer way
        self.assertAlmostEqual(b[0], -half)
        self.refused('does not lie on it', wire224.path, self.doc, two(2, end=(0, 6, 0)))
        self.refused('does not keep its middle', wire224.path, self.doc, two(2, math=None))
        self.refused('Circle2Curves is not read', wire224.path, self.doc, made('GSMCircle2Curves', 1, held))

    def test_corners_as_points(self):
        home, part = self.home('Pad.1'), self.part
        lines = [part.value(e, 'ReportName')[-1] for e in part.owned[home] if part.kind(e) == '2DLine' and part.value(e, 'ReportName')]
        place = lambda n: self.add('ShortBrpLocation', dict(_Label=f'2(E,{n})'.encode()), _SpecList=[home])
        meet = lambda *n: self.add('FeatureWIREFVERTEX', Label=self.add('BrpVertex', _Supports=[self.add('BrpRsur', _Support=place(k)) for k in n]))
        end = lambda n: self.add('FeatureBORDERFVERTEX', Label=self.add('BrpBRedge', dict(_RelativeSens=1), _Support=place(n)))
        ends = [P._ends(part, ('E', home, str(n))) for n in lines]
        beside = next(k for k in range(1, len(lines)) if any(P.far(p, q) < 1e-6 for p in ends[0] for q in ends[k]))
        apart = next(k for k in range(1, len(lines)) if all(P.far(p, q) > 1e-6 for p in ends[0] for q in ends[k]))
        self.assertIn(P.point(part, meet(lines[0], lines[beside])), ends[0])
        for why, s in (('which end of a curve', end(lines[0])), ('does not hold once', end(99)), ('do not meet', meet(lines[0], lines[apart]))):
            with self.assertRaisesRegex(P.Refused, why):
                P.point(part, s)

    def test_the_axis_of_a_round_wall(self):
        raw = studio.write(plan([pad('R', dict(circle=[3, 4, 5]), 20)]), 'specification')[0]
        self.doc = studio._opened(raw)
        self.doc.places = native212.Places(raw, self.doc.spec)
        self.part = part = self.doc.places().part
        pad_, home = self.doc.find('R'), self.home('R')
        number, = part.elements(home)
        wall = lambda n: self.add('FeatureAXIS', Support=self.add('FeatureFSUR', Label=self.add('BrpRsur', _Support=self.add('ShortBrpLocation', dict(_Label=f'2(E,0(E,{n}))'.encode()), _SpecList=[pad_, home]))))
        line = P.axis(part, wall(number))
        self.assertEqual((tuple(line.p), tuple(line.d)), ((3, 4, 0), (0, 0, 1)))

    def test_spline(self):
        flat = self.add('GSMCurve', Elements=[self.point(0, 0, 0), self.add('GSMCurvePt', Point=self.point(5, 4, 0)), self.point(9, 0, 0)])
        way, = wire224.path(self.doc, flat)
        self.assertEqual((way['edges'][0][0], len(way['edges'][0]), len(way['points'])), ('spline', 2, 2))
        ways = wire224.path(self.doc, self.add('GSMCurve', Elements=[self.point(0, 0, 0), self.point(5, 4, 1), self.point(9, 0, 0), self.point(12, 1, 6)]))
        self.assertEqual([[len(c) for c in w['space']] for w in ways], [[7, 7, 7]]*2)
        self.assertEqual((ways[0]['space'][0][1], ways[0]['space'][-1][-1]), ([0, 0, 0], [12, 1, 6]))
        held = self.add('GSMCurve', Elements=[self.point(0, 0, 0), self.add('GSMCurvePt', Point=self.point(5, 4, 0), Direction=self.planes['XY'])])
        self.refused('with a direction', wire224.path, self.doc, held)

    def test_what_is_not_read(self):
        self.refused('its path is a GSMProject', wire224.path, self.doc, self.add('GSMProject'))
        self.refused('its outline is a GSMProject', wire224.outline, self.doc, self.add('GSMProject'))
        self.refused('its surface is a GSMSweep', wire224.surface, self.doc, self.add('GSMSweep'))
        loop = self.add('GSMAssemble', Elements=[])
        self.part.rows[loop][1]['links']['Elements'] = [loop]
        self.refused('ring of definitions', wire224.path, self.doc, loop)

    # ---- elements of a sketch and faces of a pad

    def named(self, home, *numbers, kind='FeatureWIREREDGE'):
        rows = [self.add('BrpWire', _Support=self.add('ShortBrpLocation', dict(_Label=f'2(E,{n})'.encode()), _SpecList=[home])) for n in numbers]
        return self.add(kind, Label=rows[0], SuperBRep=self.add('FeatureSuperBRep', Inits=rows[1:]))

    def test_elements_of_a_sketch(self):
        home = self.home('Pad.1')
        studio._curves(self.doc, home)
        part = self.doc.curves
        numbers = [part.report(e) for e in part.owned[home] if part.shape(e) == 'line']
        way, = wire224.path(self.doc, self.named(home, numbers[0]))
        self.assertAlmostEqual(way['points'][1][0], 60)
        way, = wire224.path(self.doc, self.named(home, *numbers[:3]))
        self.assertEqual((len(way['points']), way['open']), (4, True))
        place, rings = wire224.outline(self.doc, self.named(home, *numbers))
        self.assertEqual((place, len(rings[0]['points'])), (dict(plane='XY'), 4))
        self.refused('does not hold once', wire224.path, self.doc, self.named(home, 99))
        op = self.pad('B', self.named(home, *numbers))
        self.assertEqual(([e for e in op['either']], op['from'], op['to']), ([{'from': 0, 'to': 30}, {'from': -30, 'to': 0}], 0, 30))

    def pad(self, name, outline):
        s = self.doc.find(name)
        profile = self.doc.links[s]['links']['Profile']
        self.doc.links[profile]['links']['ProfileList'] = [outline]
        op, = studio._read_prism(self.doc, s, 'pad', name)
        return op

    def face(self, name, key):
        """The start, the end or the side that an element makes."""
        cap, s, old = {'end': '2', 'start': '1'}.get(key), self.add('FeatureFSUR'), self.part.faces_of
        tree = ('E', self.doc.find(name), *([cap] if cap else ['0', ('E', self.home(name), str(key))]))
        self.part.faces_of = lambda q: [tree] if q == s else old(q)
        return s

    def test_faces_of_a_pad(self):
        place, rings = wire224.outline(self.doc, self.face('Pad.1', 'end'))
        self.assertEqual((place['frame'], len(rings[0]['points'])), ([[0, 0, 20], [1, 0, 0], [0, 1, 0]], 4))
        place, rings = wire224.outline(self.doc, self.face('Pad.1', 'start'))
        self.assertEqual(place['frame'], [[0, 0, 0], [1, 0, 0], [0, -1, 0]])
        studio._curves(self.doc, self.home('Pad.1'))
        number = next(n for n, e in self.part.elements(self.home('Pad.1')).items() for c in [self.doc.curves.curve(e)] if {c.start, c.end} == {(-30, -30), (30, -30)})
        place, rings = wire224.outline(self.doc, self.face('Pad.1', number))
        self.assertEqual((place['frame'], rings[0]['points']), ([[-30, -30, 0], [1, 0, 0], [0, 0, 1]], [[0, 0], [60, 0], [60, 20], [0, 20]]))
        self.refused('a Pocket cut', wire224.outline, self.doc, self.face('Pocket.1', 'end'))
        op = self.pad('B', self.face('Pad.1', 'end'))
        self.assertEqual((op['frame'][0], op['either'][1]), ([0, 0, 20], {'from': -30, 'to': 0}))
        self.assertEqual(forms224.told([op]), [f'B: {forms224.DECIDES}'])

    # ---- surfaces

    def extrude(self, base, *sizes, d=(0.0, 0.0, 1.0), **values):
        return self.add('GSMExtrude', values, Element1=base, Direction=self.add('GSMDirection', RatioX=d[0], RatioY=d[1], RatioZ=d[2]), Length1=sizes[0], Length2=sizes[1])

    def test_a_closed_tube_is_a_prism(self):
        home = self.home('B')
        tube = self.extrude(home, 30.0, 5.0)
        s = self.add('CloseSurface', CloseElement=tube)
        op, = forms224.read(self.doc, self.doc.places.rows, self.taken(s), 'N', self.doc.places)
        self.assertEqual((op['kind'], op['from'], op['to'], op['either']), ('pad', -5, 30, [{'from': -5, 'to': 30}, {'from': -30, 'to': 5}]))
        self.assertEqual(wire224.surface(self.doc, self.extrude(home, 30.0, 5.0, Orientation=1))[2:], (-30, 5))
        self.refused('right angles', wire224.surface, self.doc, self.extrude(home, 30.0, 5.0, d=(0.0, 0.6, 0.8)))
        self.refused('no height', wire224.surface, self.doc, self.extrude(home, 0.0, 0.0))
        self.refused('FirstLimitType', wire224.surface, self.doc, self.extrude(home, 3.0, 0.0, FirstLimitType=1))
        lid = self.add('GSMFill', Boundary=home)
        self.assertEqual(wire224.surface(self.doc, self.add('GSMAssemble', Elements=[self.extrude(home, 30.0, 0.0), lid]))[2:], (0, 30))
        self.refused('joined of several', wire224.surface, self.doc, self.add('GSMAssemble', Elements=[self.extrude(home, 30.0, -5.0), lid]))
        self.refused('joined of several', wire224.surface, self.doc, self.add('GSMAssemble', Elements=[tube, self.extrude(self.home('Pad.1'), 30.0, 5.0)]))
        self.refused('open beside', wire224.closed, self.doc, self.add('CloseSurface', CloseElement=lid), 'N')

    def taken(self, s):
        """The same row where forms224 looks for the kind."""
        self.doc.places.rows.rows[s] = self.part.rows[s][0]
        return s

    def test_thick_surfaces(self):
        home = self.home('B')
        make = lambda on, a, b: self.add('ThickSurface', Surface=on, TopOffset=a, BotOffset=b)
        op, = wire224.thick(self.doc, make(self.add('GSMFill', Boundary=home), 2.0, 1.0), 'N')
        self.assertEqual((op['from'], op['to'], 'thin' in op, op['either'][1]), (-1, 2, False, {'from': -2, 'to': 1}))
        op, = wire224.thick(self.doc, make(self.extrude(home, 30.0, 0.0), 2.0, 0.0), 'N')
        self.assertEqual((op['thin'], op['from'], op['to'], len(op['either'])), ([2, 0], 0, 30, 4))
        self.refused('nothing between', wire224.thick, self.doc, make(self.add('GSMFill', Boundary=home), 0.0, 0.0), 'N')


class Rows(native212.Rows):
    """Rows of kinds that no writer has, in the bytes of a part. Their types are not asked for."""
    def type(self, kind):
        try:
            return super().type(kind)
        except ValueError:
            return super().type('GSMPlane')

    def new(self, kind, owner=2, values=(), **links):
        s = self.add(kind, owner, None, 8, native212.CONTAINER if owner == 2 else None)
        for name, value in dict(values).items():
            self.put(s, name, 28 if isinstance(value, int) else 18, 0xc4 if isinstance(value, int) else 0xc0, '', 'value E8', value)
        for name, to in links.items():
            self.lead(s, name, to)
        return s

    def lead(self, s, name, to):
        size = lambda v: ('to', self.size('LENGTH', s, name, v) if isinstance(v, float) else v)
        many = isinstance(to, list)
        self.put(s, name, native212.LIST if many else native212.LINK, 0xe4 if many else 0xc4, '', 'link E8', [*map(size, to)] if many else size(to))

    def bare(self, s, kind, **links):
        """A pad as a feature of another kind, with its place in the body and nothing else."""
        o, keep = self.rows[s], ('ResultIN', 'ResultOUT', 'MMAlias', '_FtrList')
        o.update(kind=kind, fields=[f for f in o['fields'] if f['name'] in keep])
        o['link']['links'] = [l for l in o['link']['links'] if l[0] in keep]
        for name, to in links.items():
            self.lead(s, name, to)


class Parts(unittest.TestCase):
    """Whole parts through studio.read, where a plan also gets its planes and supports."""
    def setUp(self):
        self.rows = rows = Rows(studio.write(plan([BLOCK, pad('B', rect(0, 0, 5, 5), 30)]), 'specification')[0])
        self.s = rows.find('B')
        self.home, = rows.uses(self.s)
        self.up = rows.new('GSMDirection', RatioX=0.0, RatioY=0.0, RatioZ=1.0)

    def last(self):
        back, notes = studio.read(self.rows.raw())
        self.assertEqual([o['name'] for o in back['operations']], ['Pad.1', 'B'])
        self.assertEqual(notes, forms224.told(back['operations']))
        return back['operations'][-1]

    def point(self, *q):
        return self.rows.new('GSMPoint', TypeObject=self.rows.new('GSMPointCoord', Values=list(map(float, q))))

    def test_a_pad_on_a_circle(self):
        rows = self.rows
        made = rows.new('GSMCircleCtrRad', Center=self.point(3, 2, 0), Support=native212._plane(rows, 'XY'), Radius=4.0)
        rows.lead(rows.link(self.s, 'Profile'), 'ProfileList', [rows.new('GSMCircle', values=dict(Limits=1), TypeObject=made)])
        op = self.last()
        self.assertEqual((op['profile'], op['frame'][0], len(op['either'])), (dict(circle=[0, 0, 4]), [3, 2, 0], 2))

    def test_surfaces(self):
        rows = self.rows
        rows.bare(self.s, 'CloseSurface', CloseElement=rows.new('GSMExtrude', Element1=self.home, Direction=self.up, Length1=30.0, Length2=0.0))
        self.assertEqual([self.last()[k] for k in ('kind', 'from', 'to')], ['pad', 0, 30])
        rows.bare(self.s, 'ThickSurface', Surface=rows.new('GSMFill', Boundary=self.home), TopOffset=2.0, BotOffset=0.0)
        self.assertEqual([self.last()[k] for k in ('kind', 'from', 'to')], ['pad', 0, 2])

    def test_a_rib_along_a_helix(self):
        rows = self.rows
        line = rows.new('GSMLine', TypeObject=rows.new('GSMLinePtPt', FirstPoint=self.point(0, 0, 0), SecondPoint=self.point(0, 0, 1)))
        path = rows.new('GSMHelix', Direction=line, RefPoint=self.point(20, 0, 5), Pitch=10.0, Number=25.0)
        rows.bare(self.s, 'Rib', ExtendedProfile=rows.new('Profile', ProfileList=[self.home]), ExtendedCenterCurve=rows.new('CenterCurve', Item=path), Direction=rows.new('PullDir'),
                  **{k: rows.new('SimpleLimit', Type=rows.new('SweepLimitType')) for k in ('EndLimit', 'StartLimit')})
        op = self.last()
        self.assertEqual((op['kind'], op['path']['space'][0][0], len(op['either'])), ('rib', 'helix', 8))

    def test_a_multipad(self):
        rows, (length, short) = self.rows, [self.rows.link(self.s, k) for k in ('EndLimit', 'StartLimit')]
        curves = studio._opened(rows.raw())
        studio._curves(curves, self.home)
        numbers = [curves.curves.report(e) for e in curves.curves.owned[self.home] if curves.curves.shape(e) == 'line']
        edge = lambda n: rows.new('BrpWire', _Support=rows.new('ShortBrpLocation', values=dict(_Label=f'2(E,{n})'), _SpecList=[self.home]))
        picked = rows.new('FeatureWIREREDGE', Label=edge(numbers[0]), SuperBRep=rows.new('FeatureSuperBRep', Inits=[*map(edge, numbers[1:])]))
        domain = rows.new('ExtrusionDomain', self.s, Profile=rows.new('Profile', ProfileList=[picked]), EndLimit=length, StartLimit=short)
        rows.lead(rows.link(self.s, 'Direction'), 'Direction', self.home)
        rows.bare(self.s, 'MultiPad', Direction=rows.link(self.s, 'Direction'), Profile=self.home, DomainList=[domain])
        op = self.last()
        self.assertEqual((op['kind'], op['to'], len(op['profile']['points']), 'either' in op), ('pad', 30, 4, False))


if __name__ == '__main__':
    unittest.main()
