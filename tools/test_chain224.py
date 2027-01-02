"""H-224: what stands in the bodies of a part. Switched off, moved as a whole, nested, assembled, out of the chain.

Rows of parts written here, led to other forms. Public parts themselves are not in this repository.
"""
import json
from pathlib import Path
import unittest

from catre import studio
from tools import body224, native212
from tools.test_body224 import BLOCK, ROD, body, pad, plan, rect, side, take, top

LINK, LIST = native212.LINK, native212.LIST
POCKET = pad('Pocket.1', dict(circle=[20, 10, 4]), 0, 5, 'pocket')
HOLE = dict(kind='hole', name='H', x=20, y=5, diameter=4, depth=None)
TABLE = json.loads(Path('state/h188.json').read_text())['table']['R21']
TYPES = json.loads(Path('state/h194.json').read_text())['type_records']


def known(kind):
    record = TYPES[kind]['R21']['record'] if kind in TYPES else TABLE.get(kind, {}).get('record')
    # A type of the same catalogue stands in where there is no record of one in R21. The reader asks for the name of the kind alone.
    native212.data()['types'].setdefault(kind, record if isinstance(record, str) else TABLE['GSMTranslate']['record'])


class Part:
    """A part written here, as rows that can be changed."""
    def __init__(self, ops):
        self.rows = native212.Rows(studio.write(plan(list(ops)), 'specification')[0])
        self.find, self.row = self.rows.find, self.rows.rows

    def led(self, s, name, *to, many=False):
        s = self.find(s) if isinstance(s, str) else s
        to = [t if isinstance(t, tuple) else ('to', t) for t in to]
        self.rows.put(s, name, LINK, 0xe4 if many else 0xc4, '', 'link E8' if to else 'empty E9 04', to if many else to[0] if to else None)
        return self

    def number(self, s, **values):
        for k, v in values.items():
            f = self.rows.field(self.find(s), k)
            if f is None:
                self.rows.put(self.find(s), k, 8, 0xc4, '', 'value E8', v)
            else:
                f.pop('mode', None)
                f['value'] = v
        return self

    def add(self, kind, owner, **links):
        known(kind)
        s = self.rows.add(kind, owner)
        for name, to in links.items():
            self.led(s, name, to)
        return s

    def size(self, owner, value, role='Distance'):
        return self.rows.size('LENGTH', owner, role, value)

    def holds(self, home, *rows, chain=True):
        """The body holds these, each on the one before. A surface operation is named itself, a feature by its result."""
        home, rows = self.find(home) if isinstance(home, str) else home, [self.find(s) if isinstance(s, str) else s for s in rows]
        self.rows.put(home, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', k) for k in rows])
        out, before = lambda s: ('to', s, 'ResultOUT') if self.rows.link(s, 'ResultOUT') else ('to', s), None
        for s in rows if chain else ():
            if self.rows.kind(s) in ('PRTSketch', 'GSMPlane', 'AxisSystem', 'GSMLine'):
                continue
            self.led(s, 'ToTransfor' if self.rows.kind(s).startswith('GSM') else 'ResultIN', *([out(before)] if before else []))
            before = s
        if chain:
            self.rows.put(home, 'ResultOUT', LINK, 0xc8, '', 'link E8', out(before))
        return self

    def read(self):
        return studio.read(self.rows.raw())

    def kinds(self):
        back, notes = self.read()
        return ' '.join(('-' if o.get('off') else '')+o['kind'] for o in back['operations']), notes


class SwitchedOff(unittest.TestCase):
    def test_it_stays_and_gives_no_note(self):
        back, notes = Part([BLOCK, POCKET, HOLE]).number('Pocket.1', NewActivity=0).read()
        self.assertEqual(([(o['name'], o.get('off')) for o in back['operations']], notes), ([('Pad.1', None), ('Pocket.1', True), ('H', None)], []))
        self.assertNotIn('left_out', back)
        again = studio.read(studio.write(back)[0])[0]
        self.assertEqual((studio.agrees(studio.checked(back), again), again['operations'][1]['off']), ([], True))
        self.assertEqual(studio.agrees(back, studio.read(studio.write(plan([BLOCK, POCKET, HOLE]))[0])[0]), ['Pocket.1: switched off in one of them'])

    def test_one_that_is_not_read_is_left_out_beside_the_notes(self):
        back, notes = Part([BLOCK, POCKET]).number('Pocket.1', NewActivity=0, Thin=1, MergeThin=1).read()
        self.assertEqual((len(back['operations']), notes, back['left_out']), (1, [], ['Pocket.1: the ends of its thin wall run on into the material']))
        with self.assertRaisesRegex(studio.Refused, 'switched off and not read cannot be written'):
            studio.write(back)
        self.assertEqual(Part([BLOCK, POCKET]).number('Pocket.1', Thin=1, MergeThin=1).read()[1], ['Pocket.1: the ends of its thin wall run on into the material'])

    def test_what_refers_to_it(self):
        row = dict(kind='rectpattern', name='R', axis='X', sense=1, count=2, step=5)
        self.assertEqual(Part([BLOCK, HOLE, row]).number('H', NewActivity=0).kinds(), ('pad -hole', ['R: what it repeats is switched off']))
        self.assertEqual(Part([BLOCK, HOLE, row]).number('H', NewActivity=0).number('R', NewActivity=0).kinds(), ('pad -hole -rectpattern', []))
        boss = pad('Boss', dict(circle=[0, 0, 6]), 10, 20)
        edge = lambda *on: dict(kind='fillet', name='F', radius=1, edges=[list(on)])
        part = [BLOCK, boss, edge(top('Boss'), side('Boss'))]
        self.assertEqual(Part(part).number('Boss', NewActivity=0).kinds(), ('pad -pad', ['F: it works on a face of Boss that is switched off']))
        back, notes = Part(part).number('Boss', NewActivity=0).number('F', NewActivity=0).read()
        self.assertEqual(([o.get('off') for o in back['operations']], notes), ([None, True, True], []))

    def test_a_sketch_on_its_face_keeps_its_place_alone(self):
        on = [BLOCK, pad('Boss', dict(circle=[0, 0, 6]), 10, 20), pad('Knob', dict(circle=[0, 0, 2]), 0, 5, plane='face', on=top('Boss'))]
        self.assertEqual(Part(on).read()[0]['operations'][-1]['on'], top('Boss'))
        op = Part(on).number('Boss', NewActivity=0).read()[0]['operations'][-1]
        self.assertEqual((op['plane'], op['frame'][0]), ('frame', [0, 0, 20]))

    def test_an_operation_with_a_body(self):
        part = [BLOCK, *ROD, take('remove', 'Remove.1', 'Body.2'), POCKET]
        self.assertEqual(Part(part).number('Remove.1', NewActivity=0).kinds(), ('pad body pad -remove pocket', []))
        # A body that holds nothing that is on adds nothing and takes nothing away.
        self.assertEqual(Part(part).number('Pad.2', NewActivity=0).kinds(), ('pad body -pad -remove pocket', []))

    def older(self, value):
        """The form with a row Activity in place of the number."""
        part = Part([BLOCK, POCKET])
        s = part.find('Pocket.1')
        part.rows.put(s, 'NewActivity', 8, 0xc4, '', 'empty E9 04', None)
        native212.data()['types'].setdefault('Boolean', native212.data()['types'].get('Integer') or TABLE['LENGTH']['record'])
        return part.led(s, 'Activity', part.rows.size('LENGTH', s, 'Activity', value))

    def test_the_older_form(self):
        self.assertEqual([self.older(value).kinds() for value in (0, 1, 2)], [('pad pocket', []), ('pad -pocket', []), ('pad pocket', [])])
        open_ = [self.older(3), self.older(0).led('Pocket.1', 'Activity', 9), self.older(0).led('Pocket.1', 'Activity')]
        for part in open_:
            back, notes = part.read()
            self.assertEqual((back['operations'][1]['either'], notes), ([{}, dict(off=True)], ['Pocket.1: its rows leave open whether it is switched off. The stored solid decides']))
        # NewActivity comes first, where it says something.
        self.assertEqual(self.older(1).number('Pocket.1', NewActivity=1).kinds(), ('pad pocket', []))
        # One whose result is that of the feature before passes the solid through, whatever else it says.
        part = Part([BLOCK, POCKET, HOLE])
        part.rows.put(part.find('Pocket.1'), 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', part.find('Pad.1'), 'ResultOUT'))
        self.assertEqual(part.kinds(), ('pad -pocket hole', []))
        # Two in a row that are off lead to the same solid. A result that is not that of its input is not known.
        part = Part([BLOCK, POCKET, HOLE])
        for name in ('Pocket.1', 'H'):
            part.rows.put(part.find(name), 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', part.find('Pad.1'), 'ResultOUT'))
        self.assertEqual(part.kinds(), ('pad -pocket -hole', []))
        part = Part([BLOCK, POCKET, HOLE])
        part.rows.put(part.find('H'), 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', part.find('Pad.1'), 'ResultOUT'))
        self.assertEqual(part.kinds(), ('pad pocket hole', ['H: its rows leave open whether it is switched off. The stored solid decides']))


class Moves(unittest.TestCase):
    def moved(self, kind='GSMTranslate', more=(), ops=(BLOCK, POCKET), **links):
        part = Part(ops)
        s = part.add(kind, part.rows.body, **links)
        return part.holds('PartBody', *(o['name'] for o in ops), s, *more), s

    def along(self, part, s, plane='XY', far=25.0):
        d = part.add('GSMDirection', s, ElementDir=native212._plane(part.rows, plane))
        return part.led(s, 'Direction', d).led(s, 'Distance', part.size(s, far))

    def test_a_translation_that_ends_a_body_is_not_passed_over(self):
        part, s = self.moved()
        self.assertEqual(part.kinds(), ('pad pocket', ['GSMTranslate.1: Translate in a form that is not read']))
        back, notes = self.along(part, s).read()
        self.assertEqual(back['operations'][-1], dict(kind='translate', name='GSMTranslate.1', by=[0, 0, 25], either=[{}, dict(by=[0, 0, -25])]))
        self.assertEqual(notes, ['GSMTranslate.1: no record shows to which side. The stored solid decides'])
        with self.assertRaisesRegex(studio.Refused, 'read, not written'):
            studio.write(back)

    def test_by_numbers(self):
        part, s = self.moved()
        for c, v in zip('XYZ', (3.0, -4.0, 5.0)):
            part.led(s, f'Coord{c}', part.size(s, v, f'Coord{c}'))
        self.assertEqual(part.read()[0]['operations'][-1]['by'], [3, -4, 5])
        # In an axis system of its own the three numbers mean something else.
        self.assertEqual(part.led(s, 'RefAxis', part.find('Pad.1')).read()[1], ['GSMTranslate.1: Translate in a form that is not read'])

    def test_a_turn_and_a_symmetry(self):
        part, s = self.moved('GSMRotate')
        sketch = part.rows.link(part.rows.link(part.find('Pad.1'), 'Profile'), 'ProfileList')
        axis = next(q for q, o in part.row.items() if o['kind'] == '2DAxis_VDirection')
        part.led(s, 'Axis', axis).led(s, 'Angle', part.size(s, 30.0, 'Angle'))
        op = part.read()[0]['operations'][-1]
        self.assertEqual((op['line'], op['angle'], op['either']), ([[0, 0, 0], [0, 1, 0]], 30, [{}, dict(angle=-30)]))
        part, s = self.moved('GSMSymmetry')
        back, notes = part.led(s, 'Reference', native212._plane(part.rows, 'YZ')).read()
        self.assertEqual((back['operations'][-1]['at'], notes, bool(sketch)), ([[0, 0, 0], [1, 0, 0]], ['GSMSymmetry.1: no record shows that CATIA builds it as it is built here. The stored solid decides'], True))

    def test_those_that_are_refused_by_name(self):
        for kind in ('GSMAffinity', 'GSMAxisToAxis'):
            self.assertEqual(self.moved(kind)[0].kinds(), ('pad pocket', [f'{kind}.1: {kind[3:]} is not read yet']))
        self.assertEqual(self.moved('GSMScaling')[0].kinds()[1], ['GSMScaling.1: Scaling in a form that is not read'])

    def test_what_moves_something_else_is_harmless_or_named(self):
        part = Part([BLOCK, POCKET])
        sketch = part.rows.link(part.rows.link(part.find('Pad.1'), 'Profile'), 'ProfileList')[0]
        s = part.add('GSMTranslate', part.rows.body, ToTransfor=sketch)
        part.holds('PartBody', 'Pad.1', 'Pocket.1', s, chain=False)
        self.assertEqual(part.kinds(), ('pad pocket', []))
        # A copy of an earlier solid that nothing takes up, and one that is the solid of the body.
        part.led(s, 'ToTransfor', ('to', part.find('Pad.1'), 'ResultOUT'))
        self.assertEqual(part.kinds(), ('pad pocket', []))
        part.rows.put(part.rows.body, 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', s))
        self.assertEqual(part.kinds(), ('pad pocket', ['GSMTranslate.1: it moves another solid than that of the feature before it']))

    def hybrid(self, part):
        """The PartBody as a HybridBody, which has no result of its own."""
        known('HybridBody')
        o = part.row[part.rows.body]
        native212.data()['types']['HybridBody'] = max(TABLE['HybridBody']['record'], key=lambda k: TABLE['HybridBody']['record'][k][0]) if isinstance(TABLE['HybridBody']['record'], dict) else TABLE['HybridBody']['record']
        o.update(kind='HybridBody', role='HybridBody', tag=part.rows.type('HybridBody'), fields=[f for f in o['fields'] if f['name'] != 'ResultOUT'])
        o['link'].update(tag=o['tag'], links=[l for l in o['link']['links'] if l[0] != 'ResultOUT'])
        return part

    def test_at_the_end_of_a_body_without_a_result(self):
        part, s = self.moved()
        self.hybrid(self.along(part, s))
        # It can also be a copy beside the body. Then the part is as it was before it.
        self.assertEqual(part.kinds(), ('pad pocket translate', ['GSMTranslate.1: its rows leave open whether it is a part of the body or a copy beside it. The stored solid decides']))
        self.assertEqual(part.read()[0]['operations'][-1]['either'], [{}, dict(by=[0, 0, -25]), dict(off=True)])
        two = part.add('GSMTranslate', part.rows.body, ToTransfor=s)
        part.rows.put(part.rows.body, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', k) for k in (part.find('Pad.1'), part.find('Pocket.1'), s, two)])
        self.along(part, two, 'YZ', 7.0)
        self.assertEqual([(o.get('by'), o['either'][-1]) for o in part.read()[0]['operations'][2:]], [([0, 0, 25], dict(off=True)), ([7, 0, 0], dict(off=True))])
        # What a feature takes up is no copy.
        part, s = self.moved(ops=(BLOCK, HOLE))
        self.hybrid(self.along(part.holds('PartBody', 'Pad.1', s, 'H'), s))
        self.assertEqual(part.read()[0]['operations'][1]['either'], [{}, dict(by=[0, 0, -25])])
        # Another kind that works on the solid there is named, one that takes a curve from it is not.
        for kind, notes in (('GSMUnknown', ['GSMUnknown: GSMUnknown is not read yet']), ('GSMIntersect', [])):
            part = Part([BLOCK, POCKET])
            s = part.add(kind, part.rows.body, Element1=('to', part.find('Pocket.1'), 'ResultOUT'))
            part.holds('PartBody', 'Pad.1', 'Pocket.1', s, chain=False)
            self.assertEqual(self.hybrid(part).kinds(), ('pad pocket', notes))

    def test_places_at_the_end_of_a_body_are_harmless(self):
        """A plane, a point, a line or a set may name the solid it lies on. It changes none."""
        for kind in ('GSMPlane', 'GSMPlaneOffset', 'GSMPointOnCurve', 'GSMLinePtDir', 'GSMTool'):
            part = Part([BLOCK, POCKET])
            s = part.add(kind, part.rows.body, Element1=('to', part.find('Pocket.1'), 'ResultOUT'))
            part.holds('PartBody', 'Pad.1', 'Pocket.1', s, chain=False)
            self.assertEqual(self.hybrid(part).kinds(), ('pad pocket', []), kind)

    def test_three_in_a_row(self):
        part, s = self.moved()
        two = part.add('GSMSymmetry', part.rows.body, Reference=native212._plane(part.rows, 'YZ'))
        three = part.add('GSMSymmetry', part.rows.body, Reference=native212._plane(part.rows, 'XY'))
        self.along(part.holds('PartBody', 'Pad.1', 'Pocket.1', s, two, three), s)
        self.assertEqual((part.kinds()[0], len(part.read()[1])), ('pad pocket translate symmetry symmetry', 3))

    def test_what_follows_takes_the_moved_solid(self):
        ops = (BLOCK, POCKET, HOLE, pad('Knob', dict(circle=[0, 0, 2]), 0, 5, plane='face', on=top('Pad.1')))
        part = Part(ops)
        s = part.add('GSMTranslate', part.rows.body)
        self.along(part.holds('PartBody', 'Pad.1', 'Pocket.1', s, 'H', 'Knob'), s)
        back, notes = part.read()
        self.assertEqual(([o['kind'] for o in back['operations']], len(notes)), (['pad', 'pocket', 'translate', 'hole', 'pad'], 1))
        # The end face lay at 10 before, so a sketch there is on no face of the moved block by its name.
        self.assertEqual((back['operations'][-1]['plane'], back['operations'][-1]['frame'][0]), ('frame', [0, 0, 10]))

    def test_a_hole_up_to_a_place_behind_a_move(self):
        """The plane or face it ends at can have gone with the solid, and then the depth is another one."""
        from tools.test_forms224 import led
        from tools.test_native212 import changed
        for before in (True, False):
            part = Part((dict(kind='plane', name='Q', of='XY', offset=6), BLOCK, HOLE))
            s = part.add('GSMTranslate', part.rows.body)
            self.along(part.holds('PartBody', *(('Pad.1', s, 'H') if before else ('Pad.1', 'H', s))), s)
            back, notes = studio.read(led(changed(part.rows.raw(), 'H', 'StartLimit', 'Type', value=4), 'H', 'Init', 'Q', path=('StartLimit',)))
            hole = next(o for o in back['operations'] if o['kind'] == 'hole')
            self.assertEqual((hole['depth'], hole.get('either'), len(notes)), (6, [{}] if before else None, 2 if before else 1))

    def test_off(self):
        part, s = self.moved()
        part.rows.put(s, 'NewActivity', 8, 0xc4, '', 'value E8', 0)
        back, notes = part.read()
        self.assertEqual((len(back['operations']), notes, back['left_out']), (2, [], ['GSMTranslate.1: Translate in a form that is not read']))


class Chain(unittest.TestCase):
    """Nothing that holds a solid goes by unnoticed, and no row counts twice."""
    def test_an_unknown_row_in_the_chain(self):
        part = Part([BLOCK, POCKET])
        s = part.add('MechanicalShapeFeature', part.rows.body)
        part.rows.rows[s]['link']['links'].append(['ShapeFeatureOut', part.add('Solid', s)])
        part.holds('PartBody', s, 'Pocket.1')
        self.assertEqual(part.kinds(), ('pocket', ['MechanicalShapeFeature: MechanicalShapeFeature is not read yet']))
        part = Part([BLOCK, POCKET])
        s = part.add('GSMPlane', part.rows.body)
        self.assertEqual(part.holds('PartBody', s, 'Pad.1', 'Pocket.1').kinds(), ('pad pocket', []))

    def test_a_row_that_stands_twice(self):
        part = Part([BLOCK, POCKET, *ROD])
        first = part.find('Pad.1')
        part.holds('PartBody', 'Pad.1', 'Pocket.1', first, chain=False)
        self.assertEqual(part.kinds(), ('pad pocket body pad', []))
        part.holds('Body.2', 'Pad.2', first, chain=False)
        self.assertEqual(part.kinds(), ('pad pocket body pad', ['Pad.1: it stands in the part twice. The second one is left out']))

    def test_a_feature_beside_the_chain(self):
        """A pad that is listed last, and that neither takes the solid so far nor gives the body its own."""
        part = Part([BLOCK, POCKET, pad('Pad.9', BLOCK['profile'], 10, 20)])
        part.led('Pad.9', 'ResultIN')
        self.assertEqual(part.kinds()[1], ['Pad.9: it does not take the solid of the feature before it'])
        part.rows.put(part.rows.body, 'ResultOUT', LINK, 0xc8, '', 'link E8', ('to', part.find('Pocket.1'), 'ResultOUT'))
        self.assertEqual(part.kinds()[1], ['Pad.9: it does not take the solid of the feature before it', 'PartBody: its solid is not that of its last feature'])

    def test_the_work_object(self):
        raw = Part([BLOCK, POCKET, HOLE])
        self.assertNotIn('current', raw.read()[0])
        links = raw.row[2]['link']['links']
        next(l for l in links if l[0] == 'CurrentFeature')[1] = raw.find('Pocket.1')
        back, notes = raw.read()
        self.assertEqual((back['current'], len(back['operations']), notes), ('Pocket.1', 3, []))
        with self.assertRaisesRegex(studio.Refused, 'work object'):
            studio.write(back)
        next(l for l in links if l[0] == 'CurrentFeature')[1] = raw.rows.body
        self.assertNotIn('current', raw.read()[0])


class Nested(unittest.TestCase):
    OPS = [BLOCK, *ROD, take('remove', 'Remove.1', 'Body.2'), body('Body.3'), pad('Pad.3', rect(0, 0, 9, 9), 0, 9), take('add', 'Add.1', 'Body.3')]

    def nested(self, kind='Remove.1', first=False):
        """Body.2 is taken inside Body.3, which the PartBody adds."""
        part = Part(self.OPS)
        part.holds('PartBody', 'Pad.1', 'Add.1').holds('Body.3', *([kind, 'Pad.3'] if first else ['Pad.3', kind]))
        part.row[part.find(kind)]['link']['owner'] = part.find('Body.3')
        return part

    def test_a_body_inside_a_further_body(self):
        part = self.nested()
        self.assertEqual(part.kinds(), ('pad body pad body pad remove add', []))
        ops = part.read()[0]['operations']
        self.assertEqual([(o['body'], o.get('into')) for o in ops if 'body' in o], [('Body.2', 'Body.3'), ('Body.3', None)])
        self.assertEqual([[o['name'] for o in mine] for mine in body224.split(ops)[1].values()], [['Pad.1', 'Add.1'], ['Pad.3', 'Remove.1'], ['Pad.2']])
        # It is written like that too, and reads back as the same plan.
        again, notes = studio.read(studio.write(part.read()[0])[0])
        self.assertEqual((studio.agrees(part.read()[0], again), notes), ([], []))

    def test_first_in_its_body(self):
        self.assertEqual(self.nested(first=True).kinds(), ('pad body pad add body pad', ['Remove.1: it stands first in its body, where it has nothing to work on']))
        part = Part([BLOCK, *ROD, take('add', 'Add.1', 'Body.2')])
        self.assertEqual(part.holds('PartBody', 'Add.1', 'Pad.1').kinds(), ('body pad add pad', []))

    def test_a_ring_of_bodies_ends(self):
        part = self.nested()
        part.led('Remove.1', 'ToolList', part.find('Body.3'), many=True)
        kinds, notes = part.kinds()
        self.assertEqual((kinds, notes), ('pad body pad add body pad', ['Remove.1: it does not name one further body that is still free']))


class Assembled(unittest.TestCase):
    def assembled(self, *ops):
        part = Part([BLOCK, body('Body.2'), *ops, take('add', 'Add.1', 'Body.2'), HOLE])
        known('Assemble')
        s = part.find('Add.1')
        part.row[s].update(kind='Assemble', role='Assemble', tag=part.rows.type('Assemble'))
        part.row[s]['link']['tag'] = part.row[s]['tag']
        return part

    def test_a_body_that_only_adds(self):
        part = self.assembled(pad('Pad.2', dict(circle=[0, 0, 8]), 0, 30))
        self.assertEqual(part.kinds(), ('pad body pad add hole', []))
        self.assertEqual(part.read()[0]['operations'][3], take('add', 'Add.1', 'Body.2'))

    def test_a_body_that_also_cuts(self):
        part = self.assembled(pad('Pad.2', dict(circle=[0, 0, 8]), 0, 30), pad('Pocket.2', dict(circle=[0, 0, 3]), 0, 30, 'pocket'))
        back, notes = part.read()
        self.assertEqual((back['operations'][4]['either'], notes), ([{}], ['Add.1: no record shows that CATIA builds it as it is built here. The stored solid decides']))
        part.number('Pocket.2', NewActivity=0)
        self.assertEqual(part.read()[1], [])
        # With its pad switched off the body is the volume of a cut, which Assemble takes away (H-199). Of more than one nothing is known.
        part.number('Pad.2', NewActivity=0).number('Pocket.2', NewActivity=1)
        self.assertEqual(part.kinds(), ('pad body -pad pocket remove hole', []))
        self.assertEqual([o['name'] for o in body224.split(part.read()[0]['operations'])[1]['']], ['Pad.1', 'Add.1', 'H'])



class Apart(unittest.TestCase):
    def test_a_solid_in_a_set_of_the_body_is_named(self):
        """A ThickSurface stood so in a public part. The part shows it beside the body, and nothing was said."""
        raw = studio.write(plan([BLOCK, dict(kind='plane', name='Q', of='XY', offset=5), pad('Pin', dict(circle=[0, 0, 4]), 0, 30)]))[0]
        rows = native212.Rows(raw)
        pin, tool = rows.find('Pin'), next(s for s, o in rows.rows.items() if o['kind'] == 'GSMTool')
        listed = rows.link(rows.body, '_FtrList')
        rows.order([s for s in rows.features() if s != pin])
        rows.rows[pin]['link']['owner'] = tool
        f = rows.field(rows.body, '_FtrList')
        rows.put(rows.body, '_FtrList', f['type'], f['marker'], f['tag'], 'link E8', [('to', s) for s in listed if s != pin]+[('to', tool)])
        back, notes = studio.read(rows.raw())
        self.assertEqual(([o['kind'] for o in back['operations'] if o['kind'] != 'plane'], notes), (['pad'], ['Pin: a Pad in a set of the body is not read']))
        rows.field(pin, 'NewActivity')['value'] = 0
        self.assertEqual(studio.read(rows.raw())[1], [])

if __name__ == '__main__':
    unittest.main()
