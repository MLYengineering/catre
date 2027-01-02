"""H-256. An imported solid among features, in the CATPart writer. Made bodies only."""
import copy
from math import pi
import struct
import unittest

from catre import studio
from tools import body232, brep206, built226, import247, names190, native212, place198, solid256, unbuilt193, unbuilt229

BLOCK = solid256.plain(import247.box(40, 30, 20))
ROD = solid256.plain(import247.prism([import247.circle(50, 15, 12)], 0, 30))


def face(data, axis):
    return next(n for n, (s, _) in enumerate(data['faces'], 1) if max(abs(a-b) for a, b in zip(s['axis'], axis)) < 1e-9 and s['kind'] == 'plane')


TOP, FRONT, RIGHT = (face(BLOCK, v) for v in ((0, 0, 1), (0, -1, 0), (1, 0, 0)))
SOLID = dict(kind='solid', name='Import', solid=BLOCK)
OTHER = dict(kind='solid', name='Other', solid=ROD)
BODY = dict(kind='body', name='Body.2')
on = lambda tag, name='Import': dict(feature=name, face='stored', tag=tag)
rect = lambda a, b, c, d: dict(points=[[a, b], [c, b], [c, d], [a, d]])
HOLE = dict(kind='hole', name='Hole.1', x=12, y=11, diameter=6, depth=None, plane='XY')
PAD = {'kind': 'pad', 'name': 'Pad.1', 'plane': 'XY', 'from': 0, 'to': 30, 'profile': rect(5, 5, 15, 15)}
FILLET = dict(kind='fillet', name='EdgeFillet.1', radius=2, edges=[[on(TOP), on(FRONT)]])
PLANS = dict(
    hole=[SOLID, HOLE], pad=[SOLID, PAD], fillet=[SOLID, FILLET], whole_face=[SOLID, dict(FILLET, edges=[[on(TOP)]])],
    pocket_across=[SOLID, {'kind': 'pocket', 'name': 'Pocket.1', 'plane': 'YZ', 'from': 0, 'to': 25, 'profile': dict(circle=[10, 10, 3])}],
    shaft=[SOLID, dict(kind='shaft', name='Shaft.1', plane='YZ', profile=rect(1, 1, 5, 40), axis='V', angles=[360, 0])],
    row=[SOLID, HOLE, dict(kind='rectpattern', name='RectPattern.1', axis='X', count=3, step=8, sense=1)],
    plane=[SOLID, dict(kind='plane', name='Plane.1', of='XY', offset=20), dict(PAD, plane='Plane.1', to=5)],
    frame=[SOLID, dict(PAD, plane='frame', frame=[[40, 0, 0], [0, 1, 0], [0, 0, 1]], to=5)],
    chamfer=[SOLID, dict(kind='chamfer', name='Chamfer.1', length=2, length2=3, first=[0], edges=[[on(TOP), on(FRONT)]])],
    on_top={**{'x': [SOLID, {k: v for k, v in dict(PAD, on=on(TOP), to=5).items() if k != 'plane'}]}}['x'],
    hole_in_side=[SOLID, dict(kind='hole', name='Hole.1', x=10, y=10, diameter=5, depth=8, on=on(RIGHT))],
    up_to=[SOLID, {**PAD, 'kind': 'pocket', 'name': 'Pocket.1', 'to': 20, 'upto': {'to': {'face': on(TOP)}}}],
    shell=[SOLID, dict(kind='shell', name='Shell.1', inside=2, outside=0, faces=[on(TOP)])],
    mirror=[SOLID, dict(kind='mirror', name='Mirror.1', plane='YZ')],
    between_two=[SOLID, PAD, dict(FILLET, radius=1, edges=[[on(TOP), dict(feature='Pad.1', face='side', at=[[5, 5], [15, 5]])]])],
    body_add=[BODY, SOLID, dict(kind='add', name='Add.1', body='Body.2')],
    solid_body_solid_add=[SOLID, BODY, OTHER, dict(kind='add', name='Add.1', body='Body.2')],
    add_then_fillet=[SOLID, BODY, OTHER, dict(kind='add', name='Add.1', body='Body.2'), FILLET],
    pad_body_solid_remove=[PAD, BODY, OTHER, dict(kind='remove', name='Remove.1', body='Body.2')],
    solid_body_pad=[SOLID, BODY, PAD], body_fillet=[BODY, SOLID, FILLET], two=[SOLID, HOLE, BODY, OTHER, dict(HOLE, name='Hole.2', x=50, y=15)],
    solids=[SOLID, BODY, OTHER], in_bodies=[BODY, SOLID, dict(BODY, name='Body.3'), OTHER])


def plan(ops):
    return dict(schema=studio.SCHEMA, name='T', operations=ops)


def apart(*data):
    """Several solids as one of several pieces."""
    out = dict(points={}, edges={}, faces=[], volume=0, area=0, centre=[0, 0, 0])
    for n, d in enumerate(data):
        k = 1000*n
        out['points'].update({str(int(v)+k): p for v, p in d['points'].items()})
        out['edges'].update({str(int(e)+k): [a+k, b+k, w] for e, (a, b, w) in d['edges'].items()})
        out['faces'] += [[s, [[[e+k, way] for e, way in ring] for ring in rings]] for s, rings in d['faces']]
        out['centre'] = [(out['volume']*a+d['volume']*b)/(out['volume']+d['volume']) for a, b in zip(out['centre'], d['centre'])]
        out.update({q: out[q]+d[q] for q in ('volume', 'area')})
    return out


class Written(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = {name: studio.write(plan(ops)) for name, ops in PLANS.items()}

    def test_no_reader_finds_anything(self):
        for name, (raw, report) in self.made.items():
            with self.subTest(name):
                self.assertEqual({k: v for k, v in solid256.check(raw).items() if v and k != 'leads'}, {})
                self.assertEqual((report['route'], report['catia_tested'], report.get('streams')), ('specification', False, None))

    def test_the_stored_solid_is_the_one_that_was_given(self):
        for name, size in (('hole', 24000), ('pad_body_solid_remove', pi*144*30), ('solid_body_solid_add', 24000+pi*144*30)):
            self.assertAlmostEqual(studio.solid(self.made[name][0])['volume'], size, 6)
        back = studio.read(self.made['solid_body_solid_add'][0])[0]
        self.assertEqual([(op['kind'], op['name']) for op in back['operations']], [('solid', 'Import'), ('body', 'Body.2'), ('solid', 'Other'), ('add', 'Add.1')])
        self.assertEqual([op['solid']['faces'] for op in back['operations'] if 'solid' in op], [6, 4])

    def test_what_waits_says_so(self):
        for name, (raw, _) in self.made.items():
            state = unbuilt193.describe(raw)
            self.assertEqual(studio.read(raw)[0].get('pending', False), name not in ('solids', 'in_bodies'), name)
            self.assertEqual(state['state'], 'up to date' if name in ('solids', 'in_bodies') else 'a feature was never built', name)
            self.assertNotIn('no reason', state['open_inputs'])

    def test_the_rows_are_those_of_public_parts(self):
        rows = native212.Rows(self.made['hole'][0])
        s, hole = rows.find('Import'), rows.find('Hole.1')
        o = rows.rows[s]
        self.assertEqual((o['kind'], o['flag'], o['link']['head'], [(f['name'], f['seen'], f['marker'], f.get('mode')) for f in o['fields']]),
                         ('Solid', 0, 20, [('Activity', 972, 0xd4, 4), ('NewActivity', 1019, 0xd4, 4), ('FromExternalSpecification', 970, 0xd4, 4), ('MMAlias', 1, 0xc0, None)]))
        self.assertEqual((rows.link(hole, 'ResultIN'), rows.field(hole, 'ResultIN')['seen'], rows.field(hole, 'ResultIN')['marker']), (s, o['ident'], 0xd4))
        self.assertEqual(next(t for n, t in rows.rows[rows.body]['link']['links'] if n == 'ResultOUT'), [hole, 'ResultOUT'])
        rows = native212.Rows(self.made['solids'][0])
        body, solid = rows.find('Body.2'), rows.find('Other')
        self.assertEqual((rows.link(body, 'ResultOUT'), rows.field(body, 'ResultOUT')['seen'], rows.field(body, 'ResultOUT')['marker']), (solid, rows.ident(solid), 0xd8))

    def test_nothing_of_the_block_that_stood_in_is_left(self):
        raw = self.made['fillet'][0]
        kinds = {o['kind'] for o in native212.Rows(raw).rows.values()}
        self.assertFalse({'Pad', 'PRTSketch', '2DLine', 'Limit'} & kinds)
        history = unbuilt229.History(unbuilt229.containers(raw)['CATMFBRP'])
        self.assertEqual([len(r['cells']) for r in history.results.values()], [5, 5, 5, 6])
        self.assertEqual(history.head, max(history.results))
        self.assertEqual(unbuilt229.History(unbuilt229.containers(self.made['body_add'][0])['CATMFBRP']).head, 0)

    def test_a_name_leads_to_the_face_that_was_meant(self):
        raw = self.made['fillet'][0]
        part, stored = names190.Part.read(raw), studio.read(raw)[0]['operations'][0]['solid']
        edge = next(s for s in part.rows if part.kind(s) == 'FeatureREDGE')
        label = part.link(edge, 'Label')
        label = label[0] if isinstance(label, list) else label
        trees = [part.stored(names190.listed(part.link(part.link(label, n), '_Support'))[0]) for n in ('_LeftSupport', '_RightSupport')]
        solid = native212.Rows(raw).find('Import')
        self.assertEqual({t[:3] for t in trees}, {('E', solid, str(TOP)), ('E', solid, str(FRONT))})
        # The number of the result it was picked on, and left the face that runs the edge against its stored way.
        self.assertEqual(part.value(edge, 'CurrentResolveScopeInfo'), part.result_of[solid])
        book = brep206.walk(built226.streams(raw)['CGMGeom'][0])
        faces = {f.tag: f for shell in brep206.solid(book, stored['tags'][0]).shells.values() for f in shell}
        from tools import solid224
        place = place198.Part.read(raw)
        found = [faces[solid224.Stored(raw).face(place, t, solid)] for t in trees]
        uses = [{u.edge: u.forward for q in f.loops for u in q.uses} for f in found]
        edge, = uses[0].keys() & uses[1].keys()
        self.assertEqual((uses[0][edge], uses[1][edge]), (False, True))

    def test_planted_faults_are_found(self):
        raw = self.made['two'][0]
        held = unbuilt229.containers(raw)
        rows = native212.Rows(raw)
        s, hole = rows.find('Import'), rows.find('Hole.1')
        bad = lambda r: any(v for k, v in solid256.check(r).items() if k != 'leads')
        self.assertFalse(bad(raw))

        def spec(change):
            r = native212.Rows(raw)
            change(r)
            return r.raw()

        def led(r, to):
            next(l for l in r.rows[hole]['link']['links'] if l[0] == 'ResultIN')[1] = to

        def stream(kind, old, new):
            data = held[kind]
            self.assertIn(old, data)
            at = data.rindex(old)
            return unbuilt229.replaced(raw, {kind: data[:at]+new+data[at+len(old):]})
        history = unbuilt229.History(held['CATMFBRP'])
        r, other = history.of(s), history.of(rows.find('Other'))
        for what, part in (
                ('the feature takes another solid', spec(lambda r: led(r, rows.find('Other')))),
                ('an older identifier', spec(lambda r: r.field(hole, 'ResultIN').update(seen=r.ident(s)-1))),
                ('the solid of another row', stream('CATMFBRP', struct.pack('<HI', 4, other['serial']), struct.pack('<HI', 4, s))),
                ('the body of the other solid', stream('CATMFBRP', struct.pack('<HI', 4, other['tags'][0]), struct.pack('<HI', 4, r['tags'][0]))),
                ('a face under another number', stream('CATMFBRP', struct.pack('<I', 1)+b'6', struct.pack('<I', 1)+b'7')),
                ('the modes name another row', stream('CATBRepModeContainer', struct.pack('<2i', -1, s), struct.pack('<2i', -1, s+1))),
                ('another solid is shown', stream('CATSeeBodyCont', struct.pack('<I', r['tags'][0]), struct.pack('<I', r['tags'][0]+1)))):
            self.assertTrue(bad(part), what)

    def test_several_pieces_are_one_solid(self):
        data = apart(BLOCK, solid256.plain(import247.prism([import247.circle(80, 15, 12)], 0, 30)))
        raw, _ = studio.write(plan([dict(SOLID, solid=data), FILLET]))
        self.assertEqual({k: v for k, v in solid256.check(raw).items() if v and k != 'leads'}, {})
        op = studio.read(raw)[0]['operations'][0]
        self.assertEqual((op['solid']['lumps'], op['solid']['faces'], len(op['solid']['tags'])), ([[0], [1]], 10, 2))
        self.assertAlmostEqual(op['solid']['volume'], 24000+pi*144*30, 6)
        mixed = copy.deepcopy(data)
        mixed['faces'].insert(1, mixed['faces'].pop())
        with self.assertRaisesRegex(studio.Refused, 'stand in between each other'):
            studio.write(plan([dict(SOLID, solid=mixed), HOLE]))

    def test_one_solid_alone_is_an_import(self):
        raw, report = studio.write(plan([SOLID]))
        self.assertEqual(report['route'], 'solid')
        self.assertEqual({k: v for k, v in import247.check(raw).items() if v and k != 'leads'}, {})



class Refused(unittest.TestCase):
    def test_what_is_not_written(self):
        part = lambda **k: dict(SOLID, solid={**copy.deepcopy(BLOCK), **k})
        rod = dict(OTHER, name='Import')
        wall, other = (n for n, (s, _) in enumerate(ROD['faces'], 1) if s['kind'] == 'cylinder')
        ring = solid256.plain(import247.prism([import247.circle(0, 0, 20), import247.circle(0, 0, 10, True)], 0, 30))
        for ops, why in (
                ([PAD, SOLID], 'stands first in its body'), ([SOLID, OTHER], 'stands first in its body'),
                ([dict(SOLID, solid=dict(shells=[], volume=1)), HOLE], 'plain data of neutral.js'),
                ([dict(SOLID, off=True), HOLE], 'cannot be written for a solid'),
                ([part(volume=24100), HOLE], 'another solid'), ([part(faces=BLOCK['faces'][1:]), HOLE], 'the imported solid is not written'),
                ([part(edges={}), HOLE], 'not there'), ([part(points={}), HOLE], 'not there'), ([part(faces=[]), HOLE], 'no face'), ([part(faces=[[1, 2]]), HOLE], 'do not read'),
                ([SOLID, dict(FILLET, edges=[[on(7), on(1)]])], 'a number from 1 to 6'), ([SOLID, dict(FILLET, edges=[[dict(feature='Import', face='end'), on(1)]])], 'is `stored`'),
                ([SOLID, dict(FILLET, edges=[[on(TOP), on(face(BLOCK, (0, 0, -1)))]])], 'do not meet'),
                ([rod, dict(FILLET, edges=[[on(wall), on(other)]])], 'share 2 edges'),
                ([rod, {k: v for k, v in dict(PAD, on=on(wall)).items() if k != 'plane'}], 'flat face'),
                ([rod, {**PAD, 'kind': 'pocket', 'name': 'P', 'to': 20, 'upto': {'to': {'face': on(wall)}}}], 'round face'),
                ([rod, dict(kind='thread', name='T', face=on(wall), limit=on(1), diameter=24, pitch=1, depth=5)], 'a thread on a wall of an imported solid'),
                ([SOLID, {**PAD, 'from': 20, 'to': 25}, {'kind': 'pad', 'name': 'Pad.2', 'on': on(FRONT), 'from': 0, 'to': 5, 'profile': rect(0, 0, 5, 5)}], None),
                ([dict(SOLID, solid=ring), HOLE], None)):
            with self.subTest(why):
                if why is None:
                    studio.write(plan(ops))
                    continue
                with self.assertRaisesRegex(ValueError, why):
                    studio.write(plan(ops))

    def test_a_face_that_may_be_one_with_another_has_no_sure_name(self):
        beside = {**PAD, 'from': 0, 'to': 20, 'profile': rect(40, 0, 50, 30)}
        with self.assertRaisesRegex(studio.Refused, 'lies in the same plane'):
            studio.write(plan([SOLID, beside, {'kind': 'pad', 'name': 'Pad.2', 'on': on(TOP), 'from': 0, 'to': 5, 'profile': rect(5, 5, 9, 9)}]))

    def test_pieces(self):
        body = body232.given(BLOCK)
        self.assertEqual(solid256.pieces(body), [body])


if __name__ == '__main__':
    unittest.main()
