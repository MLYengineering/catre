"""H-229. Streams that follow the specification. Without the corpus, and without CATIA."""
import contextlib
from importlib.util import find_spec
import io
from pathlib import Path
import struct
import tempfile
import unittest

from catre import cgm_check, studio
from catre.check_document import read_regions
from catre.scope import read_graph
from tools import combine196, graft172, names190, place198, recipes194, remove183, seen187, sketch178, table188, unbuilt193
from tools import unbuilt229 as u

ROOT = Path(__file__).resolve().parents[1]
K513 = (ROOT/'examples/native/K5_13.CATPart').read_bytes()
A8 = (ROOT/'examples/ablate/A8_no_solid.CATPart').read_bytes()
LINE = ['line']
needs_scipy = unittest.skipUnless(find_spec('scipy'), 'catre.studio needs SciPy for the mesh of its plate')


def outline(*points):
    return dict(points=[list(p) for p in points], edges=[LINE]*len(points))


def op(kind, name, **more):
    return {'kind': kind, 'name': name, **more}


BLOCK = op('pad', 'Pad.1', plane='XY', profile=outline((0, 40), (0, 0), (60, 0), (60, 40)), **{'from': 0, 'to': 20})
PLANS = dict(
    shaft=[op('shaft', 'Shaft.1', plane='YZ', profile=outline((5, 40), (5, 0), (30, 0), (30, 10), (15, 10), (15, 40)), axis='V', angles=[360, 0])],
    remove=[BLOCK, op('body', 'Body.2'), op('pad', 'Pad.2', plane='XY', profile=dict(circle=[15, 12, 6]), **{'from': 0, 'to': 30}),
            op('remove', 'Remove.1', body='Body.2')],
    hole=[BLOCK, op('hole', 'Hole.1', x=20, y=15, diameter=8, through=True)])


def made(*ops):
    return studio.write(dict(schema=studio.SCHEMA, name='part', operations=list(ops)), 'specification')[0]


def quiet(module, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.suppress(SystemExit):
        module.main(list(map(str, args)))
    return out.getvalue()


def other(raw, **streams):
    return u.replaced(raw, {getattr(u, k): v for k, v in streams.items()})


@needs_scipy
class Designs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = {}
        for name, ops in PLANS.items():
            raw, _ = studio.write(dict(schema=studio.SCHEMA, name=name, operations=ops), 'specification')
            cls.made[name] = raw, u.consistent(raw)

    def each(self):
        for name, (raw, out) in self.made.items():
            with self.subTest(name):
                yield raw, out

    def test_every_contradiction_goes_and_the_specification_stays(self):
        for raw, out in self.each():
            before, _ = u.check(raw)
            self.assertEqual(before['results of rows that are gone'], 7 if raw is self.made['shaft'][0] else 5)
            self.assertEqual(before['modes with another current feature'], 1)
            self.assertIn('sketch planes without a result', before)
            after, notes = u.check(out)
            self.assertEqual(after, {})
            self.assertNotIn('the modes differ from those the specification gives', notes)
            self.assertEqual(u.containers(out)[u.SPEC], u.containers(raw)[u.SPEC])
            self.assertEqual([r.name for r in read_regions(out).values()], [r.name for r in read_regions(raw).values()])
            self.assertIs(u.consistent(out), out)

    def test_the_form_is_the_one_of_a_part_without_a_solid(self):
        for _, out in self.each():
            held = u.containers(out)
            rows, history = u.Rows(held[u.SPEC]), u.History(held[u.HISTORY])
            self.assertEqual(history.head, 0)
            self.assertEqual({rows.kind(r['serial']) for r in history.results.values()}, {'GSMPlane', 'SketchSupport'})
            self.assertEqual(len(history.results), 3+len(rows.sketches))
            self.assertEqual(held[u.SEEN], u.containers(A8)[u.SEEN])
            display = u.nested(held[u.DISPLAY])
            self.assertNotIn('SurfacicReps', display)
            self.assertEqual(display['Header'][27:51], bytes(24))

    def test_other_readers_follow_the_new_results(self):
        """Readers written before this module: the strict one of H-044, the one of H-190 and the geometry of H-198."""
        for _, out in self.each():
            held = u.containers(out)
            scopes, cells, _ = read_graph(held[u.HISTORY])
            self.assertEqual(len(cells), 5*len(scopes))
            self.assertEqual(len(names190.history(held[u.HISTORY])['results']), len(scopes))
            book = cgm_check.objects(held[u.SOLID])
            faces = [t for t, (kind, _) in book.items() if kind == 0x5f]
            self.assertEqual(len(faces), len(scopes))
            for face in faces:
                (_, cycle), = cgm_check.face_cycles(book, face)
                self.assertEqual(len(cycle), 4)
            part = place198.Part.read(out)
            for sketch in part.of_kind('PRTSketch'):
                plane, said = part.geometry(part.link(sketch, 'AbsoluteAxis')), place198.frame(part, sketch)
                self.assertLess(max(place198.far(plane.p, said.o), place198.far(plane.u, said.h), place198.far(plane.v, said.v)), 1e-9)

    def test_numbers_are_never_used_twice(self):
        for raw, out in self.each():
            old, new = (u.History(u.containers(x)[u.HISTORY]) for x in (raw, out))
            fresh = (set(new.results) | set(new.cells))-(set(old.results) | set(old.cells))
            self.assertGreater(min(fresh), max([old.head, *old.results, *old.cells]))
            old, new = (u.Solid(u.containers(x)[u.SOLID]) for x in (raw, out))
            self.assertGreater(min(set(new.frames)-set(old.frames)), max([old.limit, *old.frames]))

    def test_the_readers_of_the_specification_say_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            for raw, out in self.each():
                self.assertEqual(studio.read(out), studio.read(raw))
                said = []
                for data in (raw, out):
                    path = Path(folder)/'part.CATPart'
                    path.write_bytes(data)
                    said.append([quiet(recipes194, 'check', path), quiet(table188, 'judge', path), quiet(seen187, path)])
                self.assertEqual(*said)
                self.assertTrue(all(said[0]))

    def test_the_state_differs_only_where_the_plate_lent_its_result(self):
        for raw, out in self.each():
            a, b = unbuilt193.describe(raw), unbuilt193.describe(out)
            lent = [f for f in b['features_never_built'] if f not in a['features_never_built']]
            self.assertEqual([f['name'] for f in lent], [] if raw is self.made['shaft'][0] else ['Pad.1'])
            self.assertEqual({k: v for k, v in a.items() if k != 'features_never_built'}, {k: v for k, v in b.items() if k != 'features_never_built'})


class Controls(unittest.TestCase):
    def test_built_and_ablated_parts_come_back_as_they_are(self):
        for path in [ROOT/'examples/native/K5_13.CATPart', *sorted((ROOT/'examples/ablate').glob('*.CATPart'))]:
            with self.subTest(path.name):
                raw = path.read_bytes()
                self.assertEqual(u.check(raw)[0], {})
                self.assertIs(u.consistent(raw), raw)

    def test_the_parts_of_the_writer_give_a8(self):
        """Taking Pad and Pocket out of K5.13 gives the history and the solid CATIA took in the second session."""
        built, empty = u.containers(K513), u.containers(A8)
        rows, history, solid = u.Rows(empty[u.SPEC]), u.History(built[u.HISTORY]), u.Solid(built[u.SOLID])
        self.assertEqual((history.bytes(), solid.bytes()), (built[u.HISTORY], built[u.SOLID]))
        history.drop({k for k, r in history.results.items() if rows.kind(r['serial']) in ('Pad', 'Pocket', 'Solid')})
        history.head = 0
        self.assertEqual(history.bytes(), empty[u.HISTORY])
        keep = solid.below(t for r in history.results.values() for t in r['tags'])
        solid.frames, solid.listed = {t: f for t, f in solid.frames.items() if t in keep}, [2, 35, 68]
        self.assertEqual(solid.bytes(), empty[u.SOLID])
        self.assertEqual(u.encode(*u.modes(rows)), empty[u.MODES])

    def test_a_plane_of_the_generator_is_written_again(self):
        held = u.containers(K513)
        rows, solid, history = u.Rows(held[u.SPEC]), u.Solid(held[u.SOLID]), u.History(held[u.HISTORY])
        for s in rows.sketches:
            self.assertEqual(u._stored(solid, history.of(rows.support(s))['tags'][0], rows.frame(s)), 'byte for byte')

    def test_a_transplant_keeps_the_solid_it_shows(self):
        host = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
        raw, _ = graft172.transplant(host, K513, 'Pocket_Circle')
        self.assertEqual(set(u.check(raw)[0]), {'sketch planes without a result', 'modes with another current feature',
                                                'features or solids missing in the modes'})
        a, b = u.containers(raw), u.containers(u.consistent(raw))
        self.assertEqual({k for k in a if a[k] != b[k]}, {u.HISTORY, u.SOLID, u.MODES})
        old, new = u.Solid(a[u.SOLID]), u.Solid(b[u.SOLID])
        self.assertEqual({t: new.frames[t] for t in old.frames}, old.frames)
        self.assertEqual(new.listed, old.listed)


class LastStep(unittest.TestCase):
    """The function may stand last in any route, so a built part must never lose or hide what it shows."""
    def test_every_example_comes_back_as_the_same_object(self):
        paths = sorted((ROOT/'examples').rglob('*.CATPart'))
        self.assertGreater(len(paths), 20)
        for path in paths:
            with self.subTest(path.name):
                raw = path.read_bytes()
                self.assertIs(u.consistent(raw), raw)
                self.assertIs(u.consistent(raw, stock=True), raw)

    def test_a_pending_edit_of_a_built_part_comes_back_too(self):
        raw = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
        for new, _ in (sketch178.resize(raw, 'Sketch_Block', scale=(1.5, .75)),
                       sketch178.polygon(raw, 'Sketch_Block', [(0, 0), (80, 0), (90, 40), (50, 70), (0, 50)])):
            self.assertIs(u.consistent(new), new)

    def removed(self, name, which):
        raw = (ROOT/f'examples/features/{name}.CATPart').read_bytes()
        rows = u.Rows(u.containers(raw)[u.SPEC])
        body = next(s for s in rows.listed(rows.part) if rows.kind(s) == 'MechanicalTool')
        row = [s for s in rows.listed(body) if rows.solid(s) is not None]
        gone = {row[which]}
        while more := {s for s, link in rows.links.items() if link['owner'] in gone}-gone:
            gone |= more
        before, later = row[which-1], ([rows.part, body] if which == -1 else [row[which+1]])
        return remove183.remove(raw, gone, {(s, row[which]): before for s in later})[0]

    def test_the_last_feature_taken_away(self):
        """The solid before is whole and hidden. No mesh of it is there, and no public part shows a solid without one."""
        for name in ('K14_through', 'K18_two_holes', 'K19_pocket_hole'):
            with self.subTest(name), self.assertRaisesRegex(u.Refused, 'a solid that is still there has to be shown'):
                u.consistent(self.removed(name, -1))

    def test_a_feature_in_the_middle_taken_away(self):
        """The shown solid was made with it, and nothing says that the part waits."""
        for name in ('K18_two_holes', 'K19_pocket_hole'):
            with self.subTest(name), self.assertRaisesRegex(u.Refused, 'rows that are gone, and the part says it is up to date'):
                u.consistent(self.removed(name, -2))

    def test_an_older_result_with_a_wrong_corner_costs_nothing(self):
        held = u.containers(K513)
        history = u.History(held[u.HISTORY])
        cell = history.cells[history.results[47]['cells'][0]]
        cell['raw'] = cell['raw'].replace(struct.pack('<I', cell['tags'][0]), struct.pack('<I', 999), 1)
        raw = other(K513, HISTORY=history.bytes())
        self.assertIn('results with a body, face, edge or corner that the solid does not hold', u.check(raw)[0])
        with self.assertRaisesRegex(u.Refused, 'every row it was built from is there'):
            u.consistent(raw)

    def test_an_older_result_without_a_body_is_what_public_parts_hold(self):
        """CATIA keeps the older result of an object with its cells when the body is gone. It stays, and so does the solid."""
        held = u.containers(K513)
        history = u.History(held[u.HISTORY])
        was = history.results[77]                                       # the sketch of the pocket
        key = max([history.head, *history.results, *history.cells])+1
        history.add(key, was['serial'], 999999, [('1', 999998)], (was['second']-1, 0))
        raw = other(K513, HISTORY=history.bytes())
        self.assertEqual(u.check(raw)[0], {'results with a body, face, edge or corner that the solid does not hold': 1})
        # The same with the number below the one of the result that is there:
        history = u.History(held[u.HISTORY])
        history.add(20, was['serial'], 999999, [('1', 999998)], (was['second']-1, 0))
        raw = other(K513, HISTORY=history.bytes())
        found, notes = u.check(raw)
        self.assertEqual((found, notes['older results whose body is gone']), ({}, 1))
        self.assertIs(u.consistent(raw), raw)

    def test_a_dead_result_beside_the_solid_goes_alone(self):
        held = u.containers(K513)
        history, solid = u.History(held[u.HISTORY]), u.Solid(held[u.SOLID])
        at = solid.append(u.support(place198.Frame((0., 0., 5.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.))))
        history.add(500, 9999, at['body'], [(None, at['face'])], (1, 1))
        raw = other(K513, HISTORY=history.bytes(), SOLID=solid.bytes())
        self.assertEqual(u.check(raw)[0], {'results of rows that are gone': 1})
        new = u.containers(u.consistent(raw))
        self.assertEqual([k for k in held if held[k] != new[k]], [u.HISTORY, u.SOLID])
        self.assertEqual(set(u.History(new[u.HISTORY]).results), set(u.History(held[u.HISTORY]).results))
        self.assertEqual(u.Solid(new[u.SOLID]).frames, u.Solid(held[u.SOLID]).frames)
        self.assertEqual(u.Solid(new[u.SOLID]).listed, u.Solid(held[u.SOLID]).listed)

    def test_a_hidden_solid_under_a_part_that_says_up_to_date(self):
        history, solid = (kind(u.containers(K513)[name]) for kind, name in ((u.History, u.HISTORY), (u.Solid, u.SOLID)))
        r = history.results[85]
        r['raw'], history.head = r['raw'][:25]+b'\0'+r['raw'][26:], 0
        solid.listed = [2, 35, 68]
        empty = u.containers(A8)
        raw = other(K513, HISTORY=history.bytes(), SOLID=solid.bytes(), SEEN=empty[u.SEEN], DISPLAY=empty[u.DISPLAY])
        self.assertEqual(u.check(raw)[0], {'a body ends in a stored solid, and no solid is shown or named as the head': 1,
                                            'a part that says it is up to date, with a stored solid and none shown or named as the head': 1})
        with self.assertRaises(u.Refused):
            u.consistent(raw)

    def test_modes_without_a_fault_of_their_own_stay(self):
        """The rule gives other modes than CATIA in 46 of 465 public designs, so it must not touch sound ones."""
        held = u.containers(A8)
        heads, tables = u.decode(held[u.MODES])
        tables[4][0] += 7                                               # a number of a curve that the rule would not give
        modes, seen = u.encode(heads, tables), held[u.SEEN]
        raw = other(A8, MODES=modes, SEEN=struct.pack('<5I', 4, 2, 35, 68, 999)+seen[16:])
        self.assertEqual(set(u.check(raw)[0]), {'shown bodies that the history does not know'})
        out = u.containers(u.consistent(raw))
        self.assertEqual((out[u.MODES], out[u.SEEN]), (modes, seen))

    def test_every_failure_is_a_refusal(self):
        held = u.containers(A8)
        broken = [b'', b'nothing', A8[:5000], *(other(A8, **{name: data}) for name in ('SPEC', 'HISTORY', 'SOLID', 'MODES', 'SEEN', 'PRODUCT')
                                                for data in (b'\0', b'\1\2\3', held[getattr(u, name)][:len(held[getattr(u, name)])//2]))]
        refused = 0
        for raw in broken:
            for work in (u.check, u.consistent):
                try:
                    work(raw)
                except u.Refused:
                    refused += 1                                        # anything else ends the test
        self.assertGreater(refused, len(broken))


@needs_scipy
class Planes(unittest.TestCase):
    PLAN = [BLOCK, op('plane', 'Plane.1', of='XY', offset=20.0), op('plane', 'Plane.2', of='Plane.1', offset=-5.0),
            op('pad', 'Pad.2', plane='Plane.2', profile=dict(circle=[20, 20, 8]), **{'from': 0, 'to': 12})]

    def test_planes_with_an_offset_get_their_result_and_their_symbol(self):
        raw = made(*self.PLAN)
        self.assertEqual(u.check(raw)[0][u.BARE], 2)
        out = u.consistent(raw)
        self.assertEqual(u.check(out), ({}, {}))
        held = u.containers(out)
        rows, history, kernel = u.Rows(held[u.SPEC]), u.History(held[u.HISTORY]), place198.Kernel(held[u.SOLID])
        planes = list(rows.planes())
        found = [history.of(s) for s in planes]
        self.assertEqual([kernel.shape(r['tags'][0]).p[2] for r in found], [20, 15])
        self.assertEqual([history.results[r['inputs'][0]]['serial'] for r in found], [9, planes[0]])
        self.assertTrue(all(r['shown'] for r in found))
        self.assertEqual(u.rosters(held[u.SEEN])[0], u.Solid(held[u.SOLID]).listed)
        tree = combine196.scene(u.nested(held[u.DISPLAY])['SceneGraph'])
        self.assertEqual([(s, shown) for s, up, shown, _ in tree if s in planes], [(s, True) for s in planes])

    def test_the_symbol_is_the_one_of_the_reference_planes(self):
        from catre.empty_display import _plane
        for i, (o, h, v) in enumerate([((0., 0., 0.), (1., 0., 0.), (0., 1., 0.)), ((0., 0., 0.), (0., 1., 0.), (0., 0., 1.)),
                                       ((0., 0., 0.), (0., 0., 1.), (1., 0., 0.))]):
            self.assertEqual(u.symbol(9, 2, 1, place198.Plane(o, (0., 0., 0.), h, v)), _plane(9, 2, i))

    def test_a_plane_at_an_angle_is_reported(self):
        out = u.consistent(made(BLOCK, op('plane', 'Plane.1', of='XY', axis='X', angle=30.0)))
        found, notes = u.check(out)
        self.assertEqual((found, notes), ({}, {'planes without a result, and not of the one form that is known': 1}))


@needs_scipy
class Stock(unittest.TestCase):
    """The plate as the older result of a first pad whose sketch was redrawn."""
    def test_the_plate_becomes_an_older_result(self):
        for name in ('remove', 'hole'):
            with self.subTest(name):
                raw = made(*PLANS[name])
                out = u.consistent(raw, stock=True)
                self.assertEqual(u.check(out), ({}, {}))
                a, b = u.containers(raw), u.containers(out)
                self.assertEqual([k for k in a if a[k] == b[k]], [u.SPEC, u.SEEN, u.DISPLAY, u.PRODUCT])
                rows, old, new = u.Rows(b[u.SPEC]), u.History(a[u.HISTORY]), u.History(b[u.HISTORY])
                self.assertEqual(new.head, old.head)
                self.assertEqual([rows.kind(new.results[k]['serial']) for k in (26, 32, 34, 38, 42, 47, 54)],
                                 ['SketchSupport', '2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection', 'PRTSketch', 'Pad', 'Solid'])
                lent = [f['name'] for f in unbuilt193.describe(out)['features_never_built']]
                self.assertNotIn('Pad.1', lent)
                self.assertEqual(lent, [f['name'] for f in unbuilt193.describe(raw)['features_never_built']])

    def test_names_resolved_in_the_plate_still_lead_to_it(self):
        raw = made(BLOCK, op('fillet', 'Fillet.1', radius=3, edges=[[dict(feature='Pad.1', face='end')]]))
        lost = 'names of faces or edges resolved in a result that is gone'
        self.assertIn(lost, u.check(u.consistent(raw))[1])
        self.assertNotIn(lost, u.check(u.consistent(raw, stock=True))[1])

    def test_where_the_plate_cannot_be_an_older_result(self):
        slanted = dict(BLOCK, plane='YZ')
        for ops, why in ((Planes.PLAN, 'drawn beside a solid'), (PLANS['shaft'], 'the plate is not the one shown solid'), ([slanted], 'another plane')):
            with self.subTest(why), self.assertRaisesRegex(u.Refused, why):
                u.consistent(made(*ops), stock=True)


class Counterexamples(unittest.TestCase):
    """Each wrong on purpose. The check has to name it, and the writer has to get back to A8 or refuse."""
    def found(self, raw, *names):
        self.assertEqual(set(u.check(raw)[0]), set(names))

    def test_a_dangling_result(self):
        raw = other(A8, HISTORY=u.containers(K513)[u.HISTORY])
        self.assertIn('results with a body, face, edge or corner that the solid does not hold', u.check(raw)[0])
        self.assertEqual(u.consistent(raw), A8)

    def test_a_wrong_current_feature(self):
        heads, tables = u.decode(u.containers(K513)[u.MODES])
        heads[0][-1] = 25
        raw = other(K513, MODES=u.encode(heads, tables))
        self.found(raw, 'modes with another current feature')
        self.assertEqual(u.consistent(raw), K513)

    def test_a_body_that_no_result_names(self):
        solid = u.Solid(u.containers(A8)[u.SOLID])
        solid.append(u.support(place198.Frame((0., 0., 5.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.))))
        raw = other(A8, SOLID=solid.bytes())
        self.found(raw, 'bodies that no result names')
        back, a8 = (u.Solid(u.containers(x)[u.SOLID]) for x in (u.consistent(raw), A8))
        self.assertEqual((back.frames, back.listed), (a8.frames, a8.listed))

    def test_a_sketch_plane_at_another_height(self):
        held = u.containers(A8)
        rows, solid, history = u.Rows(held[u.SPEC]), u.Solid(held[u.SOLID]), u.History(held[u.HISTORY])
        tag = history.of(rows.support(rows.sketches[0]))['tags'][0]-1
        kind, flags, data, short = solid.frames[tag]
        solid.frames[tag] = kind, flags, data[:16]+struct.pack('<d', 3.)+data[24:], short
        raw = other(A8, SOLID=solid.bytes())
        self.found(raw, 'sketch planes stored elsewhere than the specification says')
        with self.assertRaisesRegex(u.Refused, 'stay'):
            u.consistent(raw)

    def test_old_identifiers_and_lost_features_in_the_modes(self):
        heads, tables = u.decode(u.containers(A8)[u.MODES])
        at = heads[6].index(60)
        older = [list(h) for h in heads]
        older[5][len(heads[1])+at] -= 1
        self.found(other(A8, MODES=u.encode(older, tables)), 'modes with an old identifier')
        fewer = [list(h) for h in heads]
        fewer[6][at] = -1
        self.found(other(A8, MODES=u.encode(fewer, tables)), 'features or solids missing in the modes')

    def test_damage_in_the_shown_solid_is_refused(self):
        """A second check found both: the solid and its mesh went without a word, and the part still said it was up to date."""
        raw = (ROOT/'examples/ladder/L1_block.CATPart').read_bytes()
        held = u.containers(raw)
        rows = u.Rows(held[u.SPEC])
        for what in ('wrong body', 'no result'):
            h = u.History(held[u.HISTORY])
            r = next(r for r in h.results.values() if r['shown'] and rows.kind(r['serial']) == 'Solid')
            if what == 'no result':
                h.drop({r['key']})
            else:
                i = r['raw'].rfind(struct.pack('<HI', 4, r['tags'][0]))
                r['raw'] = r['raw'][:i+2]+struct.pack('<I', 0xffffff)+r['raw'][i+6:]
            with self.subTest(what), self.assertRaises(u.Refused):
                u.consistent(other(raw, HISTORY=h.bytes()))

    def test_shown_bodies(self):
        seen = u.containers(A8)[u.SEEN]
        self.found(other(A8, SEEN=struct.pack('<5I', 4, 2, 35, 68, 999)+seen[16:]), 'shown bodies that the history does not know')
        raw = other(A8, SEEN=struct.pack('<5I', 4, 2, 35, 68, 134)+seen[16:])          # a hidden one, as in 10 public designs
        self.assertEqual(u.check(raw), ({}, {'hidden bodies in the list of shown ones': 1}))
        raw = other(A8, DISPLAY=u.containers(K513)[u.DISPLAY])
        self.assertIn('a mesh although no solid is shown', u.check(raw)[0])
        self.assertEqual(u.check(u.consistent(raw))[0], {})

    def test_a_product_that_does_not_wait(self):
        pending = (ROOT/'examples/ablate/A6_pending.CATPart').read_bytes()
        raw = other(pending, PRODUCT=u.containers(K513)[u.PRODUCT])
        self.found(raw, 'part and product disagree on waiting for an update')
        self.assertEqual(u.consistent(raw), pending)


@needs_scipy
class CommandLine(unittest.TestCase):
    def test_check_and_fix(self):
        raw, _ = studio.write(dict(schema=studio.SCHEMA, name='shaft', operations=PLANS['shaft']), 'specification')
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
            source, target = Path(folder)/'a.CATPart', Path(folder)/'b.CATPart'
            source.write_bytes(raw)
            self.assertEqual(u.main(['check', str(source)]), 1)
            self.assertEqual(u.main(['fix', str(source), str(target)]), 0)
            self.assertEqual(u.main(['check', str(target)]), 0)
            self.assertEqual(u.main(['fix', str(source), str(target)]), 2)
            self.assertEqual(u.main(['fix', str(source), str(Path(folder)/'c.CATPart'), '--stock']), 2)     # a shaft has no first pad
            source.write_bytes(b'nothing')
            self.assertEqual(u.main(['check', str(source)]), 2)
        self.assertIn('no contradiction', out.getvalue())


if __name__ == '__main__':
    unittest.main()
