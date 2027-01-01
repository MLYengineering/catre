"""H-232. The ring as a whole file: what every reader says of it, and one broken statement at a time that has to be found.

No corpus and no SciPy. One class needs Open CASCADE and catpart-parser, one the public parts, both are skipped without."""
from importlib.util import find_spec
import os
import struct
import unittest

from catre import studio
from catre.archive import LE, SHORT
from catre.check_document import read_regions
from tools import brep206, built226, display232, empty192, ring232, unbuilt193
from tools.ring232 import check, document, given, parts, volume, write

FORMULA = {(20, 12, 30): 24_127.43, (20, 12, 35): 28_148.67, (20, 10, 35): 32_986.72}


def found(raw):
    return {k: v for k, v in check(raw).items() if v}


def spoiled(change, **more):
    """A ring with one stream changed by hand, as a file."""
    streams = parts(20, 12, 30, **more)
    change(streams)
    return document(streams, given())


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
        with self.assertRaises(ring232.Refused):
            write(layout='other')
        with self.assertRaises(ring232.Refused):
            write(name='a b.c')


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


class Found(unittest.TestCase):
    """Counterexamples. Each has to be found, and the reader that finds it is named."""
    def test_a_tag_of_the_display_that_no_face_has(self):
        def change(s):
            _, _, made = ring232.solid(20, 12, 30, given())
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
            s['CGMGeom'] = ring232.solid(20, 11, 30, given())[0]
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


@unittest.skipUnless(os.environ.get('CATRE_NATIVE232'), 'set CATRE_NATIVE232=1 where the local public parts are')
class Public(unittest.TestCase):
    def test_public_rings(self):
        got = ring232.natives()
        self.assertEqual(len(got), 27)
        r21 = [streams for r, streams in got if r['release'] == 'R21']
        self.assertEqual(len(r21), 5)
        for streams in r21:
            self.assertFalse([x for x in streams['CGMGeom'] if x[1] == 'another record or other references' and x[0] != 'class 5E'])


if __name__ == '__main__':
    unittest.main()
