"""H-198: where sketches, planes and axes lie, on shipped parts and made-up rows. Public parts only where they are present."""
import json
import math
from pathlib import Path
import re
import struct
import unittest
import zipfile

from catre import studio
from tools import empty192, place198
from tools.place198 import BASE, Frame, Kernel, Line, Part, Plane, Refused, far, frame, natural, offset, plane, turned

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads(place198.RECORD.read_text())
SESSION = ROOT/'examples/session2/catre_session2.zip'
INDEX = ROOT/'work/spec/corpus.json'


def part_of(**rows):
    """Made-up rows: name=(kind, {field: value}, {link: name or [names]}, number). A row is known by its place."""
    place = {name: i+1 for i, name in enumerate(rows)}
    serial = lambda to: [serial(x) for x in to] if isinstance(to, list) else place[to]
    out = []
    for name, (kind, fields, links, *number) in rows.items():
        o = dict(serial=place[name], kind=kind, role=name.replace('_', '-'), flag=8, fields=[dict(name=k, value=v) for k, v in fields.items()])
        if number:
            o['value'] = number[0]
        owner = links.pop('owner', None)
        out.append((o, dict(owner=place.get(owner), links={k: serial(v) for k, v in links.items()})))
    return Part(out), place


REFERENCE = {name.replace('-', '_'): ('GSMPlane', {}, {'TypeObject': 'none'}) for name in BASE}


def planes(**more):
    return part_of(none=('GSMInternal', {}, {}), **{k: (a, b, dict(c)) for k, (a, b, c) in REFERENCE.items()}, **more)


class Frames(unittest.TestCase):
    def test_one_rule_gives_the_three_planes_everyone_uses(self):
        script = (ROOT/'docs/cad/js/geom.js').read_text()
        for name, p in BASE.items():
            key, f = name[:2].upper(), natural(p.p, p.n)
            self.assertEqual(studio.FRAMES[key], tuple(tuple(x+0.0 for x in a) for a in (f.h, f.v)))
            drawn = re.search(rf'{key}: {{ o: (.*?), h: (.*?), v: (.*?), n: (.*?) }}', script)
            self.assertEqual([json.loads(t) for t in drawn.groups()], [[x+0.0 for x in a] for a in f])
            self.assertEqual(RECORD['frames'][name], place198.numbers(p))

    def test_right_handed_and_square_for_any_plane(self):
        for n in ((1, 2, 3), (-4, .5, -1), (0, 0, -1), (1e-4, 0, 1), (.01, .002, -1), (0, -1, 0)):
            f = natural((3., -2., 7.), n)
            self.assertLess(far(place198.cross(f.h, f.v), f.n), 1e-12)
            self.assertLess(abs(place198.dot(f.h, f.v)), 1e-12)
            self.assertLess(abs(f.h[2]), 1e-12)                                 # h is level
            self.assertGreaterEqual(f.v[2], -1e-12)                             # v looks up
            self.assertLess(far(f.o, tuple(place198.dot((3., -2., 7.), f.n)*x for x in f.n)), 1e-12)

    def test_a_level_plane_seen_from_below_keeps_h(self):
        self.assertEqual(place198.numbers(BASE['xy-plane'], -1), [1, 0, 0, 0, -1, 0, 0, 0, 0])
        self.assertEqual(place198.numbers(BASE['zx-plane'], -1), [1, 0, 0, 0, 0, 1, 0, 0, 0])

    def test_the_template_of_h192_agrees(self):
        t = empty192.template()
        for name in ('xy', 'yz', 'zx'):
            part = Part.of_spec(empty192.write(empty192.instantiate(t, plane=name)))
            (s,) = part.of_kind('PRTSketch')
            self.assertEqual(place198.sort_of(part, s), (f'{name}-plane', 'sliding', ''))
            d = place198.compare(frame(part, s), place198.expected(part, s))
            self.assertEqual(max(d.values()), 0)

    def test_a_zx_sketch_with_h_along_plus_x_is_refused(self):
        doc = empty192.instantiate(empty192.template(), plane='zx')
        support = next(o for o in doc['rows'] if o['kind'] == 'SketchSupport')
        next(f for f in support['fields'] if f['name'] == 'DataBloc')['value'] = [1, 0, 0, 0, 0, 1, 0, 0, 0]
        part = Part.of_spec(empty192.write(doc))
        (found,) = [r for r in place198.judge(part) if r[1] == 'sketch on zx-plane, sliding']
        self.assertGreater(found[2], 1)                 # the normal points the other way than GenerSense says
        self.assertIn('turned', found[3])

    def test_a_v_out_of_square_is_squared_to_h(self):
        part, at = part_of(s=('SketchSupport', {'DataBloc': [0., 1., 0., math.cos(.07), math.sin(.07), 0., 0., 37.5, 18.]}, {}),
                           bad=('SketchSupport', {'DataBloc': [0., 2., 0., 1., 0., 0., 0., 0., 0.]}, {}))
        f = frame(part, at['s'])
        self.assertLess(far(f.v, (1, 0, 0)), 1e-12)
        self.assertLess(far(f.n, (0, 0, -1)), 1e-12)
        with self.assertRaises(Refused):
            frame(part, at['bad'])


class Definitions(unittest.TestCase):
    def test_offset_and_its_other_side(self):
        part, at = planes(d=('LENGTH', {}, {}, 20.), a=('GSMPlane', {}, {'TypeObject': 'b'}),
                          b=('GSMPlaneOffset', {'Orientation': 0}, {'RefPlane': 'zx_plane', 'Distance': 'd'}),
                          c=('GSMPlane', {}, {'TypeObject': 'e'}), e=('GSMPlaneOffset', {'Orientation': 1}, {'RefPlane': 'a', 'Distance': 'd'}))
        self.assertEqual(plane(part, at['a'])[:2], ((0, 20, 0), (0, 1, 0)))
        self.assertEqual(plane(part, at['c'])[:2], ((0, 0, 0), (0, 1, 0)))           # back again, same normal
        self.assertEqual(place198.numbers(plane(part, at['a'])), [-1, 0, 0, 0, 0, 1, 0, 20, 0])

    def test_an_angle_turns_by_the_right_hand_rule(self):
        part, at = planes(w=('ANGLE', {}, {}, 30.), x=('GSMAxisExplicit', {'AxisReferenceNumber': 1}, {}),
                          a=('GSMPlane', {}, {'TypeObject': 'b'}), b=('GSMPlaneAngle', {'Orientation': 0}, {'RefPlane': 'xy_plane', 'Direction': 'x', 'Angle': 'w'}))
        n = plane(part, at['a']).n
        self.assertLess(far(n, (0, -.5, math.sqrt(.75))), 1e-12)
        self.assertLess(far(n, turned(BASE['xy-plane'], Line((0, 0, 0), (1, 0, 0)), 30).n), 1e-12)

    def test_an_axis_system_turns_what_is_given_in_it(self):
        numbers = {f'n{i}': ('Real', {}, {}, float(v)) for i, v in enumerate((10, 0, 0, 0, 1, 0, -1, 0, 0, 0, 0, 1))}
        part, at = part_of(**numbers, a=('AxisSystem', {}, {'_Coord': list(numbers)}), one=('LENGTH', {}, {}, 1.), two=('LENGTH', {}, {}, 2.),
                           p=('GSMPoint', {}, {'TypeObject': 'q'}), q=('GSMPointCoord', {}, {'RefAxis': 'a', 'Values': ['one', 'two', 'one']}))
        self.assertEqual(place198.axes(part, at['a']), Frame((10, 0, 0), (0, 1, 0), (-1, 0, 0), (0, 0, 1)))
        self.assertEqual(place198.point(part, at['p']), (8, 1, 1))

    def test_refused(self):
        part, at = planes(d=('LENGTH', {}, {}, 20.), a=('GSMPlane', {}, {'TypeObject': 'b'}),
                          b=('GSMPlaneOffset', {}, {'RefPlane': 'a', 'Distance': 'd'}), c=('GSMPlane', {}, {'TypeObject': 'none'}))
        for name in ('a', 'c', 'd'):                    # a ring, a plane without a history, no plane
            with self.assertRaises(Refused):
                plane(part, at[name])


class Geometry(unittest.TestCase):
    def test_packed_planes(self):
        d = lambda *v: struct.pack(f'<{len(v)}d', *v)
        cases = ((b'\xb4\xec'+d(3, 4, -1, 1, -2, 2), (3, 4, 0), (1, 0, 0), (0, 0, 1)),
                 (b'\x08\x68\x1d'+d(1, 2, 3, -1), (1, 2, 3), (1, 0, 0), (0, -1, 0)),
                 (b'\xd4\xa0'+d(1, 2, 3, .6, .8, -1, 1, -1, 1), (1, 2, 3), (.6, 0, .8), (0, 1, 0)))
        for data, o, u, v in cases:
            k = Kernel.__new__(Kernel)
            k.form, k.book = 'B2', {5: (0x27, data)}
            self.assertEqual(k.plane(5)[0::2], (o, u))
            self.assertEqual(k.plane(5).v, v)
            k.book = {5: (0x27, data+bytes(8))}
            with self.assertRaises((Refused, struct.error)):
                k.plane(5)


class Shipped(unittest.TestCase):
    def test_rows_and_solids_agree(self):
        for path in sorted((ROOT/'examples').glob('*/*.CATPart')):
            with self.subTest(part=path.name):
                found = [r for r in place198.judge(Part.read(path)) if r[2] is not None]
                self.assertTrue(any(r[1] == 'end face' for r in found) or path.name.startswith('A8'))
                self.assertLess(max(r[2] for r in found), 1e-6)

    def test_a_solid_that_was_left_behind_is_found(self):
        """M02 has a new depth in its rows and the old solid. That is what it was made for."""
        with zipfile.ZipFile(SESSION) as z:
            part = Part.read(z.read('M02_mixed.CATPart'))
        self.assertEqual([(part.kind(s), what, round(r, 6)) for s, what, r, _ in place198.judge(part) if r and r > 1e-3], [('Pocket', 'end face', 2.)])

    def test_a_sketch_on_a_face_and_a_plane_made_from_it(self):
        with zipfile.ZipFile(SESSION) as z:
            part = Part.read(z.read('E29_original.CATPart'))
        (s,) = [s for s in part.of_kind('PRTSketch') if place198.sort_of(part, s)[0] == 'face']
        d = place198.compare(frame(part, s), place198.expected(part, s))
        self.assertEqual((d['turn'], d['lift']), (0, 0))
        face = part.one(place198.support(part, s), 'GenerElts')
        made, held = part.made_face(part.faces_of(face)[0]), part.stored_face(face)
        self.assertEqual(place198.off(made, held), 0)
        self.assertEqual(made.n, (0, 0, 1))                                          # out of the material: for a sketch
        self.assertEqual(place198.support_plane(part, face).n, (-0., -0., -1.))      # into it: for a plane made from the face
        part.rows[place198.support(part, s)][0]['fields'] = [dict(f, value=-1 if f['name'] == 'GenerSense' else f['value'])
                                                              for f in part.rows[place198.support(part, s)][0]['fields']]
        self.assertGreater(place198.compare(frame(part, s), place198.expected(part, s))['tilt'], 1)


class Stored(unittest.TestCase):
    def test_a_plane_whose_rows_do_not_say_where_it_lies(self):
        """The three planes under another name: their definition is GSMInternal, and the geometry of CATIA holds them."""
        part = Part.read((ROOT/'examples/native/K5_13.CATPart').read_bytes())
        made = {s: BASE[part.role(s)] for s in part.of_kind('GSMPlane')}
        for s in made:
            part.rows[s][0]['role'] = 'Plane.9'
            with self.assertRaisesRegex(Refused, 'GSMInternal says nothing'):
                plane(part, s)                      # the measurements compare rows with geometry, and do not mix them
        part.held = False
        for s, want in made.items():
            found = plane(part, s)
            self.assertLess(max(far(found.p, want.p), far(found.n, want.n)), 1e-9)
            self.assertTrue(part.held)
        part.rows[s][0]['flag'] |= 4                # it waits for an update
        with self.assertRaises(Refused):
            plane(part, s)
        with self.assertRaisesRegex(Refused, 'not a line'):
            place198.axis(part, part.of_kind('PRTSketch')[0])


class Record(unittest.TestCase):
    def test_only_what_three_producers_have(self):
        self.assertLess(place198.RECORD.stat().st_size, 400_000)
        self.assertEqual(RECORD['native_runs'], 0)
        for survey in RECORD['measured'].values():
            self.assertTrue(survey['all'])
            self.assertTrue(all(r['producers'] >= 3 for r in survey['all'].values()))

    def test_command_line(self):
        from contextlib import redirect_stdout
        from io import StringIO
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(place198.main(['sketch', '--plane', 'zx', '--offset', '20']), 0)
        self.assertEqual(json.loads(out.getvalue())['DataBloc'], [-1, 0, 0, 0, 0, 1, 0, 20, 0])


@unittest.skipUnless(INDEX.exists(), 'needs the local index of public parts')
class Corpus(unittest.TestCase):
    def test_sample(self):
        found = place198.measure(processes=1, sample=40)
        self.assertGreater(found['parts'], 30)
        text = 'nine numbers against the stored plane of its curves | '
        self.assertGreater(found['all'][text+'same']['rows'], 60)
        self.assertNotIn(text+'other', found['all'])
        for name in BASE:
            self.assertNotIn(f'definition | {name} | other', found['all'])
        self.assertNotIn('end face of a Pad | other', found['all'])


if __name__ == '__main__':
    unittest.main()
