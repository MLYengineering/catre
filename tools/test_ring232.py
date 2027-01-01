"""H-232. The ring as a whole file: what every reader says of it, and one broken statement at a time that has to be found.

No corpus and no SciPy. One class needs Open CASCADE and catpart-parser, one the public parts, both are skipped without."""
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
import re
import struct
import sys
import unittest
from unittest import mock

from catre import studio
from catre.archive import LE, SHORT
from catre.check_document import read_regions
import tools
from tools import body232, brep206, built226, display232, empty192, judge232, ring232, unbuilt193
from tools.ring232 import check, document, form, given, own, parts, volume, write

FORMULA = {(20, 12, 30): 24_127.43, (20, 12, 35): 28_148.67, (20, 10, 35): 32_986.72}


def found(raw):
    return {k: v for k, v in check(raw).items() if v}


def spoiled(change, **more):
    """A ring with one stream changed by hand, as a file."""
    streams = parts(20, 12, 30, **more)
    before = dict(streams)
    change(streams)
    assert streams != before, 'nothing was changed'
    return document(streams, own(20, 12, 30, form(**more)))


def put(blob, at, new):
    return blob[:at]+new+blob[at+len(new):]


def rewritten(s, change):
    """The rows of the specification by their name, changed and written again."""
    doc = empty192.read(s['CATPrtCont'])
    label = ring232.names(doc)
    change({label[o['serial']]: o for o in doc['rows'] if o['serial'] in label})
    s['CATPrtCont'] = empty192.write(doc)


def native_part(name):
    return empty192.read(built226.streams((ROOT/'examples'/name).read_bytes())['CATPrtCont'][0])


ROOT = Path(__file__).resolve().parents[1]


class Whole(unittest.TestCase):
    def test_no_reader_finds_anything(self):
        for size in FORMULA:
            for layout in ('general', 'native'):
                with self.subTest(size=size, layout=layout):
                    self.assertEqual(found(write(*size, layout=layout)), {})
        for size in ((1, .5, 1), (100, 1, 7), (50, 49.9, 1000)):
            with self.subTest(size=size):
                self.assertEqual(found(write(*size)), {})
                self.assertEqual(found(write(*size, built=False)), {})

    def test_volume_by_formula(self):
        for size, want in FORMULA.items():
            self.assertAlmostEqual(volume(*size), want, places=2)
            _, shape = brep206.shown(write(*size))
            got = shape.integrate()
            self.assertAlmostEqual(got['volume'], volume(*size), places=6)
            self.assertAlmostEqual(got['centroid'][2], size[2]/2, places=9)

    def test_the_file(self):
        raw = write()
        self.assertEqual(raw, write(20., 12., 30.))
        self.assertNotEqual(raw, write(identity=given(1_700_000_000)))
        regions = read_regions(raw)
        self.assertEqual(len(regions), 41)
        held = built226.streams(raw)
        self.assertEqual([k for k, v in held.items() if k.startswith('C') and len(v) != 1], [])
        part = built226.Part(held).report()
        self.assertEqual((part['verdict'], part['leads'], part['habits'], part['not_read']), ('no gap found', {}, {}, {}))
        self.assertEqual(held['CATPreview'][0][:6], bytes(4)+b'\xff\xd8')

    def test_history_as_in_public_rings(self):
        of, cells, _, head, made_from, _ = built226.results(parts(20, 12, 30)['CATMFBRP'])
        self.assertEqual((sum(map(len, of.values())), len(cells), head), (10, 37, 60))
        self.assertEqual([len(made_from[n][1]) for n in of[31][0]['nodes']], [0, 0, 1, 1, 1, 1])
        self.assertEqual(of[31][0]['nodes'], of[32][0]['nodes'])

    def test_rows(self):
        doc = empty192.read(parts(20, 12, 30)['CATPrtCont'])
        self.assertEqual(empty192.write(doc), parts(20, 12, 30)['CATPrtCont'])
        self.assertEqual(ring232.sizes(doc), ([20., 12.], [20., 12.], 30.))
        self.assertEqual([o['kind'] for o in doc['rows']].count('ConstraintDYS'), 2)
        self.assertEqual(ring232.sizes(empty192.read(parts(2, 1, 1)['CATPrtCont'])), ([2., 1], [2., 1], 1))

    def test_both_outlines_stand_in_the_solid_stream(self):
        for built in (True, False):
            streams = parts(20, 12, 30, built)
            sketch = built226.results(streams['CATMFBRP'])[0][15][0]
            self.assertEqual([c for c, _ in ring232.outlines(streams['CGMGeom'], sketch['body'])], [(0., 0., 20.), (0., 0., 12.)])

    def test_the_program_reads_its_plan(self):
        for built in (True, False):
            plan, beyond = studio.read(write(built=built))
            pad, = plan['operations']
            self.assertEqual((pad['profile'], pad['inner'], pad['to'], beyond),
                             ({'circle': [0., 0., 20.]}, [{'circle': [0., 0., 12.]}], 30., []))

    def test_refuses(self):
        for size in ((12, 20, 30), (20, 20, 30), (20, 12, 0), (20, -1, 30), (20, 12, float('nan')), ('20', 12, 30), (True, 12, 30)):
            with self.subTest(size=size), self.assertRaises(ring232.Refused):
                write(*size)
        # One rule for every form. A height of half a micrometre passed in one layout and not in the other.
        for size in ((20, .0005, 30), (20, 12, .0005), (20, 19.999, 30), (10_001, 12, 30), (20, 12, 1e5)):
            for more in (dict(), dict(layout='native'), dict(built=False), dict(off=True)):
                with self.subTest(size=size, **more), self.assertRaises(ring232.Refused):
                    write(*size, **more)

    def test_the_smallest_and_a_large_one(self):
        """Ten metres across in some seconds. The cut by ears took minutes at 50 m, and its triangles were thrown away."""
        for size in ((.02, .01, .01), (1000, 999.99, 1000)):
            for layout in ('general', 'native'):
                with self.subTest(size=size, layout=layout):
                    self.assertEqual(found(write(*size, layout=layout)), {})
        with mock.patch.object(display232, 'ears', side_effect=AssertionError('cut by ears')):
            ring232.drawn(20, 12, 30)
        self.assertEqual(len(ring232.drawn(ring232.LARGEST, 9000, 3).faces[5].triangles), 2048)

    def test_each_file_is_a_document_of_its_own(self):
        """CATIA takes two files of one origin for one document."""
        made = [write(), write(layout='native'), write(built=False), write(off=True), write(height=31)]
        uids = [{uid for _, uid, _, _ in ring232.containers(raw)} for raw in made]
        for i, a in enumerate(uids):
            self.assertEqual(len(a), 8)
            for b in uids[i+1:]:
                self.assertFalse(a & b)
        for raw, name in zip(made, ('Ring', 'RingNative', 'RingPending', 'RingOff')):
            held = built226.streams(raw)
            part = next(o for o in empty192.read(held['CATPrtCont'][0])['rows'] if o['kind'] == 'MechanicalPart')
            self.assertEqual(part['role'], name)
            self.assertIn(bytes([len(name)+1])+name.encode(), held['CATProdCont'][0])
            self.assertNotIn(b'Part1', held['CATProdCont'][0]+held['CATPrtCont'][0])
        with self.assertRaises(ring232.Refused):
            write(layout='other')
        with self.assertRaises(ring232.Refused):
            write(name='a b.c')


class Order(unittest.TestCase):
    """What an independent check found in the rows, and no reader here did."""
    def closings(self, doc):
        return sorted((ring232.at_once(o['closing']), o['ident'], o['kind']) for o in doc['rows'] if o['ident'] and isinstance(o.get('closing'), list))

    def test_rows_close_in_the_order_of_native_parts(self):
        """Contents first, then Pad, Solid, body, properties and part, one behind the other. L1 and our ring agree."""
        last = ['Pad', 'Solid', 'HybridBody', 'MechanicalPartProperties', 'MechanicalPart']
        for doc in (ring232.rows(20, 12, 30), ring232.rows(20, 12, 30, active=False), native_part('ladder/L1_block.CATPart')):
            found_ = self.closings(doc)
            self.assertEqual([n for _, n, _ in found_], sorted(n for _, n, _ in found_))
            self.assertEqual([k if k != 'MechanicalTool' else 'HybridBody' for _, _, k in found_[-5:]], last)
            self.assertEqual(ring232.closing(doc, ring232.names(doc)), [])
            rows = {o['kind']: o for o in doc['rows']}
            self.assertEqual(ring232.at_once(rows['2DCircle' if '2DCircle' in rows else '2DLine']['stamp']),
                             ring232.at_once(rows['2DCircle' if '2DCircle' in rows else '2DLine']['closing'])+1)
            self.assertLess(ring232.at_once(rows['Pad']['stamp']), ring232.at_once(rows['Pad']['closing']))
            # A million events for a second. So the count and the clock agree.
            self.assertEqual((rows['Pad']['stamp'][0]-rows['MechanicalPart']['stamp'][0])//ring232.SECOND, rows['Pad']['made']-rows['MechanicalPart']['made'])

    def test_the_comparison_sees_the_order(self):
        def early(rows):
            rows['body']['closing'] = [rows['pad']['stamp'][0]-1, 0]
        doc = ring232.rows(20, 12, 30)
        before = ring232.tree(doc)
        early({ring232.names(doc)[o['serial']]: o for o in doc['rows']})
        self.assertEqual(list(ring232.unlike(before, ring232.tree(doc)))[-1][0].split('.')[2], 'closes')
        bad = found(spoiled(lambda s: rewritten(s, early)))
        self.assertEqual(bad, {'closing': ['body closes before pad', 'body closes before solid']})

    def test_results_have_the_second_of_their_rows(self):
        for more in (dict(), dict(layout='native'), dict(built=False), dict(off=True)):
            s = parts(20, 12, 30, **more)
            doc = empty192.read(s['CATPrtCont'])
            of = built226.results(s['CATMFBRP'])[0]
            age = {o['kind']: of[o['serial']][0]['second']-o['changed'] for o in doc['rows'] if o['serial'] in of}
            self.assertEqual(age.pop('GSMPlane'), -1)           # hidden after they were made, as in L1
            self.assertEqual(set(age.values()), {0})
        def older(s):
            serial = next(o['serial'] for o in empty192.read(s['CATPrtCont'])['rows'] if o['kind'] == 'Solid')
            at = s['CATMFBRP'].index(LE(serial), s['CATMFBRP'].index(SHORT(2)+LE(60)))
            second = struct.unpack_from('<I', s['CATMFBRP'], at-10)[0]
            s['CATMFBRP'] = put(s['CATMFBRP'], at-10, LE(second-1))
        self.assertEqual(found(spoiled(older)), {'closing': ['the Solid and its result are of two seconds'],
                                                 'history': ['the last result is older than one before it']})
        self.assertEqual(ring232.graph(parts(20, 12, 30)['CATMFBRP'], ring232.rows(20, 12, 30))['solid']['second'], 'of its row')


class Off(unittest.TestCase):
    """The control for the pending file, in the state of A8: nothing waits, no result, the Pad switched off."""
    def test_state(self):
        raw = write(off=True)
        self.assertEqual(found(raw), {})
        about, a8 = (unbuilt193.describe(x) for x in (raw, (ROOT/'examples/ablate/A8_no_solid.CATPart').read_bytes()))
        for x in (about, a8):
            self.assertEqual((x['state'], x['features_never_built'], x['features_pending'], x['open_inputs']), ('up to date', [], [], {}))
            self.assertEqual({(f['kind'], f['has_a_result']) for f in x['features_switched_off']} - {('Pocket', False)}, {('Pad', False)})

    def test_what_changes_is_what_changed_in_A8(self):
        """One value and how often it was set."""
        def switch(a, b):
            return [(o['kind'], f['name'], f['value']-g['value'], f['seen']-g['seen']) for o, p in zip(a['rows'], b['rows'])
                    for f, g in zip(o['fields'], p['fields']) if f != g]
        ours = switch(ring232.rows(20, 12, 30, active=False), ring232.rows(20, 12, 30))
        theirs = switch(native_part('ablate/A8_no_solid.CATPart'), native_part('native/K5_13.CATPart'))
        self.assertEqual(ours, [('Pad', 'NewActivity', -1, 1)])
        self.assertEqual(theirs[:1], ours)

    def test_same_streams_as_the_pending_file(self):
        origin = given()
        a, b = (parts(20, 12, 30, identity=origin, name='Same', **more) for more in (dict(off=True), dict(built=False)))
        self.assertEqual({k for k in a if a[k] != b[k]}, {'CATPrtCont', 'CATProdCont'})
        self.assertEqual(built226.Part(built226.streams(write(off=True))).head, 0)


class Pending(unittest.TestCase):
    """The same tree, and no stream knows a result of the Pad."""
    def setUp(self):
        self.raw = write(built=False)
        self.part = built226.Part(built226.streams(self.raw))

    def test_state(self):
        about = unbuilt193.describe(self.raw)
        self.assertEqual(about['state'], 'a feature was never built')
        self.assertEqual([x['kind'] for x in about['features_never_built']], ['Pad'])
        # Each open input has a reason: the limit has not seen the length, the Pad not the limit, the body not the Pad.
        self.assertEqual(about['open_inputs'], {'the target is stale': 2, 'another identifier': 1})

    def test_no_result_of_the_pad(self):
        serial = {n: s for s, n in ring232.names(empty192.read(self.part.held['CATPrtCont'][0])).items()}
        self.assertNotIn(serial['pad'], self.part.history)
        self.assertNotIn(serial['solid'], self.part.history)
        self.assertEqual((len(self.part.results), len(self.part.cells), self.part.head), (8, 31, 0))
        self.assertFalse(self.part.state.stale(serial['sketch']))
        self.assertEqual(self.part.solids.listed, ())
        self.assertTrue(self.part.solids.whole)
        self.assertEqual(self.part.between(), {})
        with self.assertRaises(brep206.Open):
            brep206.shown(self.raw)

    def test_same_rows(self):
        a, b = (ring232.tree(empty192.read(built226.streams(x)['CATPrtCont'][0])) for x in (self.raw, write()))
        differ = {(x[0].split('.')[1], x[0].split('.')[-1]) for x in ring232.unlike(a, b)}
        self.assertEqual({what for _, what in differ}, {'flag', 'marker', 'seen'})
        self.assertEqual({row for row, _ in differ}, {'first', 'pad', 'body', 'properties', 'part'})


class Links(unittest.TestCase):
    """Single wrong links that passed every reader, one each. The name of the finding is asked too."""
    def finds(self, change, reader, words, **more):
        bad = found(spoiled(change, **more))
        self.assertIn(words, ' | '.join(bad.get(reader, [])), bad)

    def test_head_and_foot_of_the_solid_stream(self):
        for layout in ('general', 'native'):
            def spot(s, lead, n):
                at = s['CGMGeom'].rindex(lead+body232.count(n)) if lead == b'\x80' else s['CGMGeom'].index(lead+body232.count(n))
                return at+len(lead), len(body232.count(n))
            book = brep206.walk(parts(20, 12, 30, layout=layout)['CGMGeom'])
            last, n = max(book.records), len(book.records)

            def foot(s):
                at, _ = spot(s, b'\x80', last)
                s['CGMGeom'] = put(s['CGMGeom'], at, body232.count(last-40))

            def head(s):
                at, _ = spot(s, b'\xb5\x77', n)
                s['CGMGeom'] = put(s['CGMGeom'], at, body232.count(n-10))
            self.assertEqual(len(body232.count(last)), len(body232.count(last-40)))
            self.assertEqual(len(body232.count(n)), len(body232.count(n-10)))
            self.finds(foot, 'frame', f'the foot says {last-40} is the last tag', layout=layout)
            self.finds(head, 'frame', 'number of allocations', layout=layout)          # the reader counts them itself (H-240)
            s = dict(parts(20, 12, 30, layout=layout))
            head(s)
            self.assertEqual(body232.frame(s['CGMGeom'], book), [f'the head counts {n-10} records, there are {n}'])

    def test_boxes(self):
        def box(which, numbers):
            def change(s):
                book = brep206.walk(s['CGMGeom'])
                r = [r for r in book.records.values() if r.kind == brep206.BODY][which]
                s['CGMGeom'] = put(s['CGMGeom'], r.end-26, struct.pack('<6f', *numbers))
            return change
        for layout in ('general', 'native'):
            # groups: three planes, sketch plane, origin, two axes, the outline, then tool and solid
            self.finds(box(-1, (1000, 1040, 1000, 1040, 1000, 1030)), 'frame', 'lies elsewhere', layout=layout)
            self.finds(box(-1, (-50, 50, -50, 50, -50, 50)), 'frame', 'is not that of its faces', layout=layout)
            self.finds(box(-3, [0]*6), 'frame', 'the box of the outline', layout=layout)

    def test_history(self):
        def head(s):
            s['CATMFBRP'] = put(s['CATMFBRP'], 3, LE(53))

        def text(s):
            s['CATMFBRP'] = put(s['CATMFBRP'], s['CATMFBRP'].rindex(b'31'), b'32')
        self.finds(head, 'links', 'the head of the history is no shown solid')
        self.finds(text, 'links', 'an attribute of faces holds the serial of another row')

    def test_circles_and_their_dimensions(self):
        def other(s):
            def change(rows):
                empty192.links_of(rows['constraint'])['elts']['entries'][0]['to'] = rows['circle 2']['serial']
            rewritten(s, change)

        def moved(s):
            def change(rows):
                next(f for f in rows['circle 2']['fields'] if f['name'] == 'DataBloc')['value'][0] = 3.
            rewritten(s, change)
        self.finds(other, 'sizes', 'constraint acts on another circle')
        self.finds(moved, 'sizes', 'the stored outline holds')

    def test_product_and_containers(self):
        origin = own(20, 12, 30)

        def node(s):
            part = next(o['ident'] for o in empty192.read(s['CATPrtCont'])['rows'] if o['kind'] == 'MechanicalPart')
            self.assertEqual(s['CATProdCont'].count(LE(part+1)), 1)
            s['CATProdCont'] = s['CATProdCont'].replace(LE(part+1), LE(99))

        def container(s):
            s['CATProdCont'] = s['CATProdCont'].replace(origin.uid(0x51), origin.uid(0x77))
        self.finds(node, 'links', 'the product node has not the identifier')
        self.finds(container, 'links', 'the product names another container')
        raw, a, b = write(), origin.uid(0x53), origin.uid(0x56)
        at = [i for i in range(len(raw)) if raw.startswith(a, i)]
        self.assertEqual([found(put(raw, i, b)).get('links') for i in at],
                         [['Data has no CGMGeom with the identifier of its directory'], ['the properties of CGMGeom hold another identifier']])

    def test_marks_of_waiting(self):
        """Each has a reason, and nothing is closed over what waits."""
        def limit(s):
            rewritten(s, lambda rows: rows['first'].update(flag=rows['first']['flag'] & ~4))

        def pad(s):
            def change(rows):
                f = next(f for f in rows['pad']['fields'] if f['name'] == 'EndLimit')
                f['marker'] |= 0x10
            rewritten(s, change)
        self.finds(limit, 'marks', 'is open in a row that does not wait', built=False)
        self.finds(pad, 'marks', 'Pad 31 EndLimit has seen something that waits', built=False)

    def test_spheres_of_the_display(self):
        """All nodes had a sphere of 25 mm over a mesh of 32."""
        def small(s):
            block = struct.pack('<5f', *display232.decode_block(display232.read(display232.unpacked(s['CATCGRCont']))[0][0].block)['ball'])
            self.assertEqual(s['CATCGRCont'].count(block), 4)
            s['CATCGRCont'] = s['CATCGRCont'].replace(block, struct.pack('<f', 25)+block[4:], 3)
        self.finds(small, 'display232', '3 nodes with another sphere')

    def test_a_reader_that_is_not_there_is_an_error(self):
        raw = write()
        from tools import unbuilt229                            # noqa: F401
        with mock.patch.dict(sys.modules, {'tools.unbuilt229': None}), mock.patch.object(tools, 'unbuilt229'):
            del tools.unbuilt229
            with self.assertRaises(ImportError):
                check(raw)

    def test_the_parts_that_catia_took_pass_the_general_rules(self):
        for name in ('ladder/L1_block', 'native/K5_13', 'ablate/A5_all_off', 'ablate/A6_pending', 'ablate/A8_no_solid'):
            raw = (ROOT/'examples'/(name+'.CATPart')).read_bytes()
            with self.subTest(name):
                self.assertEqual(ring232.links(raw), [])
                self.assertEqual(ring232.marks(unbuilt193.State.of(raw)), [])
                cgm = built226.streams(raw)['CGMGeom'][0]
                self.assertEqual(body232.frame(cgm), [])


class Broken(unittest.TestCase):
    def test_a_turned_step_is_a_finding_and_no_error(self):
        """A record under another number leaves a reference without a target. Every reader stops somewhere else."""
        raw = write()
        cgm = brep206.extents(raw)[0]
        at, points = raw.index(cgm), [r for r in brep206.walk(cgm).records.values() if r.kind == 0x64]
        self.assertTrue(points)
        for r in points[:3]:
            p = at+r.end-len(r.data)-1
            self.assertTrue(any(check(raw[:p]+bytes([raw[p] ^ 0x80])+raw[p+1:]).values()))


class Found(unittest.TestCase):
    """Counterexamples. Each has to be found, and the reader that finds it is named."""
    def test_a_tag_of_the_display_that_no_face_has(self):
        def change(s):
            _, _, made = ring232.solid(20, 12, 30, own(20, 12, 30))
            tag = LE(made.faces[2])
            self.assertEqual(s['CATCGRCont'].count(tag), 1)
            s['CATCGRCont'] = s['CATCGRCont'].replace(tag, LE(99_999))
        bad = found(spoiled(change))
        self.assertIn('display: the mesh belongs to another body', bad['built226'])
        self.assertTrue(bad['display232'])
        self.assertNotIn('brep206', bad)

    def test_an_inner_wall_turned_round(self):
        for layout in ('general', 'native'):
            def change(s):
                book = brep206.walk(s['CGMGeom'])
                shell = [r for r in book.records.values() if r.kind == brep206.SHELL][-1]
                at = shell.end-4                # two bytes of sides, then FF FF
                blob = bytearray(s['CGMGeom'])
                blob[at] ^= 1 << 4+2
                s['CGMGeom'] = bytes(blob)
            bad = found(spoiled(change, layout=layout))
            self.assertTrue(bad['brep206'], layout)
            self.assertNotIn('built226', bad)   # it compares names, not sides

    def test_a_cell_too_few(self):
        def change(s):
            blob = s['CATMFBRP']
            at = blob.index(SHORT(2)+LE(60))
            size, n = struct.unpack_from('<I', blob, at+6)[0], struct.unpack_from('<I', blob, at+10+16)[0]
            self.assertEqual(n, 6)
            last = at+10+20+4*5
            s['CATMFBRP'] = blob[:at+6]+LE(size-4)+blob[at+10:at+26]+LE(5)+blob[at+30:last]+blob[last+4:]
        bad = found(spoiled(change))
        self.assertIn('solid: the body of its solid has other faces than the history lists', bad['built226'])

    def test_a_wall_that_comes_from_the_other_circle(self):
        def change(s):
            _, _, _, _, made_from, spots = built226.results(s['CATMFBRP'])
            blob, given_ = bytearray(s['CATMFBRP']), [n for n, (_, sources) in made_from.items() if sources]
            a, b = given_[0], given_[-1]
            for n, other in ((a, b), (b, a)):
                blob[spots['sources', n]:spots['sources', n]+4] = LE(made_from[other][1][0])
            s['CATMFBRP'] = bytes(blob)
        self.assertEqual(found(spoiled(change)), {'walls': ['a wall comes from the other circle']*2})

    def test_an_outline_of_another_size(self):
        """CATIA rebuilt from the stored outline in A2 and A3, without a word. So this one matters."""
        def change(s):
            s['CGMGeom'] = ring232.solid(20, 11, 30, own(20, 12, 30))[0]
            s['CATCGRCont'] = parts(20, 11, 30)['CATCGRCont']
        bad = found(spoiled(change))
        self.assertIn('the stored outline holds', bad['sizes'][0])
        self.assertIn('mm3 in place of', bad['brep206'][0])
        self.assertNotIn('built226', bad)

    def test_modes_of_an_older_identifier_and_a_solid_nobody_shows(self):
        def old(s):
            s['CATBRepModeContainer'] = s['CATBRepModeContainer'].replace(LE(self.ident('pad')), LE(19_999), 1)

        def hidden(s):
            s['CATSeeBodyCont'] = bytes(20)
        self.assertTrue(any(x.startswith('modes') for x in found(spoiled(old))['built226']))
        self.assertTrue(any(x.startswith('shown') for x in found(spoiled(hidden))['built226']))

    @staticmethod
    def ident(name):
        doc = empty192.read(parts(20, 12, 30)['CATPrtCont'])
        label = ring232.names(doc)
        return next(o['ident'] for o in doc['rows'] if label.get(o['serial']) == name)


class Planted(unittest.TestCase):
    """What an independent check planted and no reader named. Each is one change, and the reader that finds it is named."""
    def finds(self, change, *names, **more):
        bad = found(spoiled(change, **more))
        self.assertLessEqual(set(names), set(bad), bad)
        return bad

    def test_one_loop_bit_is_reported_and_no_error(self):
        def bit(s):
            book, _, _ = judge232.walk(s['CGMGeom'])
            loop = next(r for t, r in book.items() if r.kind == judge232.LOOP and t > max(x for x, y in book.items() if y.kind == judge232.SHELL))
            s['CGMGeom'] = put(s['CGMGeom'], loop.at+2, bytes([s['CGMGeom'][loop.at+2] ^ 1]))

        def side(s):
            book, _, _ = judge232.walk(s['CGMGeom'])
            face = next(r for t, r in book.items() if r.kind == judge232.FACE and t > max(x for x, y in book.items() if y.kind == judge232.SHELL))
            s['CGMGeom'] = put(s['CGMGeom'], face.at, b'\xff\xff')
        for change in (bit, side):
            bad = self.finds(change, 'brep206', 'judge232', 'frame')
            self.assertIn('the box of the body is not compared', bad['frame'][0])

    def test_an_edge_byte(self):
        def change(s):
            book, _, _ = judge232.walk(s['CGMGeom'])
            edge = [r for r in book.values() if r.kind == judge232.EDGE][-1]
            s['CGMGeom'] = put(s['CGMGeom'], edge.at, bytes([edge.rest[0] ^ 3]))
        self.assertEqual(list(self.finds(change, 'judge232')), ['judge232'])

    def test_an_outline_that_does_not_read(self):
        def change(s):
            wire = [r for r in brep206.walk(s['CGMGeom']).records.values() if r.kind == ring232.WIRE][-1]
            s['CGMGeom'] = put(s['CGMGeom'], wire.start+2, b'\x37')         # another class
        self.assertIn('the stored outline is not read', self.finds(change, 'sizes')['sizes'][0])

    def test_history(self):
        def count(s):
            at = s['CATMFBRP'].index(SHORT(2)+LE(60))+15
            s['CATMFBRP'] = put(s['CATMFBRP'], at, LE(5))

        def late(s):
            at = s['CATMFBRP'].index(SHORT(2)+LE(60))+11
            s['CATMFBRP'] = put(s['CATMFBRP'], at, LE(struct.unpack_from('<I', s['CATMFBRP'], at)[0]+9))
        self.assertEqual(self.finds(count, 'history'), {'history': ['the last result is older than one before it']})
        self.assertEqual(self.finds(late, 'history')['history'], ['a result is younger than every row'])

    def test_modes(self):
        def change(s):
            s['CATBRepModeContainer'] = put(s['CATBRepModeContainer'], 40, s['CATBRepModeContainer'][16:20])
        self.assertEqual(self.finds(change, 'modes'), {'modes': ['HybridBody 3 is paired with Pad 31 and not with its solid']})

    def test_catalogue(self):
        blob = parts(20, 12, 30)['CATDocumentProperty']
        counts = [m.end() for m in re.finditer(re.escape(bytes.fromhex('9f2200000000220000000023')), blob)]
        self.assertEqual(len(counts), 16)
        for k, at in enumerate(counts):
            for n in (99, 0) if k else (99,):
                with self.subTest(place=k, count=n):
                    self.finds(lambda s: s.update(CATDocumentProperty=put(blob, at, LE(n))), 'leads' if k else 'catalogue')
        for k, (low, high) in enumerate(zip(counts, counts[1:]), 1):
            letter = [low+m.start()+2 for m in re.finditer(rb';\x01[A-Za-z]', blob[low:high])][-6]
            with self.subTest(place=k):
                bad = found(spoiled(lambda s: s.update(CATDocumentProperty=put(blob, letter, b'Q'))))
                self.assertIn(list(bad), (['catalogue'], ['leads']))

    def test_preview_and_tail(self):
        self.finds(lambda s: s.update(CATPreview=put(s['CATPreview'], 300, bytes([s['CATPreview'][300] ^ 255]))), 'preview')
        raw = bytearray(write())
        raw[int.from_bytes(raw[8:12], 'big')+30] ^= 1
        self.assertEqual(found(bytes(raw)), {'file': ['the tail says another sum of the streams']})

    def test_parts_that_catia_took(self):
        for name in ('ladder/L1_block', 'ladder/L2_through', 'native/K5_13', 'ablate/A5_all_off', 'ablate/A8_no_solid'):
            held = {k: v[0] for k, v in built226.streams((ROOT/'examples'/(name+'.CATPart')).read_bytes()).items()}
            doc = empty192.read(held['CATPrtCont'], loose=True)
            with self.subTest(name):
                self.assertEqual(ring232.paired(held['CATBRepModeContainer'], doc)+ring232.ages(held['CATMFBRP'], doc)+ring232.pictured(held['CATPreview']), [])
                self.assertEqual(ring232.catalogued(held['CATDocumentProperty'], held['CATProdCont']), ([], []))


class Mesh(unittest.TestCase):
    def test_strips_say_what_the_triangles_say(self):
        """Flat faces with many single triangles are not in public parts, and catpart-parser passes over them."""
        streams = parts(20, 12, 30)
        view, = display232.read(display232.unpacked(streams['CATCGRCont']))[0]
        faces = display232.decode_block(view.block)['faces']
        self.assertEqual([f['how'].get(1, 0) <= 1 for f in faces], [True]*6)
        loose = ring232.drawn(20, 12, 30)
        key = lambda t: min(t[i:]+t[:i] for i in range(3))
        want = [{key(tuple(display232.f32(c[0]) for c in t)) for t in f.triangles} for f in loose.faces]
        self.assertEqual([{key(tuple(c[0] for c in t)) for t in f.triangles} for f in view.mesh.faces], want)
        flat = [t for f in view.mesh.faces[4:] for t in f.triangles]
        self.assertEqual(len(flat), 128)


@unittest.skipUnless(find_spec('OCP') and find_spec('catpart') and find_spec('tools.rebuild199'), 'needs Open CASCADE and catpart-parser')
class Rebuilt(unittest.TestCase):
    def test_second_kernel_and_second_reader_of_the_mesh(self):
        from tools import rebuild199
        for size in FORMULA:
            raw = write(*size)
            doc, _ = rebuild199.read(raw)
            points, triangles, _, closed = rebuild199.stored(raw)
            builder = rebuild199.Builder()
            builder.build(doc)
            got = rebuild199.compare(builder.whole(None), points, triangles)
            self.assertTrue(closed and got['equal'])
            self.assertAlmostEqual(got['volume'], volume(*size), places=4)


class Public(unittest.TestCase):
    """The comparison with the public rings. Skipped where the local parts are not."""
    @classmethod
    def setUpClass(cls):
        try:
            cls.got = ring232.natives()
        except (OSError, KeyError, ValueError) as why:
            raise unittest.SkipTest(f'the local public parts are not here: {type(why).__name__}')
        cls.r21 = [streams for r, streams in cls.got if r['release'] == 'R21']
        cls.near = min(cls.r21, key=lambda s: len(s['CATPrtCont']))

    def test_which(self):
        self.assertEqual(Counter(r['release'] for r, _ in self.got), dict(R21=5, R20=6, R19=14, R32=2))
        for streams in self.r21:
            self.assertFalse([x for x in streams['CGMGeom'] if x[1] == 'another record or other references' and x[0] != 'class 5E'])

    def test_the_nearest_ring_value_by_value(self):
        """Every value that differs in the rows, and nothing else. Who changes the writer sees here what it does to them."""
        counts = ['.bag.fields.Prism_EndLimit_Length.seen', '.bag.fields.Prism_ThickThin1.seen', '.bag.fields.Prism_ThickThin2.seen',
                  '.body.fields.ShowNoShowStamp.seen', '.circle 2.fields.Sense.seen', '.circle.fields.Sense.seen',
                  '.part.fields.CurrentFeature.seen', '.part.fields.ShowNoShowStamp.seen']
        screen = ['.constraint 2.display.center_offset[1]', '.constraint 2.display.vertical_offset[1]', '.constraint.display.center_offset[1]',
                  '.constraint.display.vertical_callout_offset[1]', '.constraint.display.vertical_offset[1]']
        catalogue = ['.catalog.fields.catalogLinks.value[4][0]', '.catalog.fields.catalogLinks.value[5][0]']
        stamps = ['.part.closes', '.part.opens', '.sketch.closes', '.sketch.opens', '.symmetry.opens']
        self.assertEqual(sorted(x[0] for x in self.near['CATPrtCont']),
                         sorted(counts+screen+catalogue+stamps+['.solver.fields.Constraints.seen']))
        self.assertEqual([x for x in self.near['CATPrtCont'] if x[0].endswith('closes')],
                         [(f'.{x}.closes', 'a unique name', 'in turn') for x in ('part', 'sketch')])
        self.assertEqual({k: len(v) for k, v in self.near.items() if k != 'CATPrtCont'},
                         dict(CATMFBRP=4, CATBRepModeContainer=0, CATDocumentProperty=10, CATCGRCont=1, CATStdCont=0, CATProdCont=1,
                              CATSeeBodyCont=0, streams=1, CGMGeom=2))
        self.assertEqual({x[0].split('[')[0] for x in self.near['CATMFBRP']}, {'.pad.attributes', '.solid.attributes'})

    def test_268_of_274_records_are_the_same(self):
        self.assertEqual(sorted(self.near['CGMGeom']), [('class 24', 'another form', 4), ('class 5B', 'another form', 2)])
        self.assertEqual(len(brep206.walk(parts(20, 12, 30, layout='native')['CGMGeom']).records)-6, 268)

    def test_results_are_of_the_second_of_their_rows(self):
        """The Solid in all 27. The Pad in four of five of R21, and in the fifth the row was written once more."""
        seconds = [[x[0] for x in streams['CATMFBRP'] if x[0] in ('.pad.second', '.solid.second')] for _, streams in self.got]
        self.assertEqual(Counter(map(tuple, seconds)), {(): 25, ('.pad.second',): 2})


if __name__ == '__main__':
    unittest.main()
