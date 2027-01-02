"""H-247. A part with one imported solid: volumes worked out by hand, what every reader says, and one broken statement at a time.

No SciPy. One class needs the public parts, one catpart-parser. Both are skipped without."""
from contextlib import redirect_stdout
from importlib.util import find_spec
import io
import json
from math import cos, pi, sin, sqrt
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from catre import studio
from catre.archive import LE
from catre.check_document import read_regions
from catre.product import Identity, product
from tools import body232, brep206, built226, empty192, import247, profile98, ring232, schema173
from tools.import247 import box, check, circle, frustum, parts, prism, rounded, write

ROOT = Path(__file__).resolve().parents[1]


def found(raw):
    return {k: v for k, v in check(raw).items() if v}


def moved(body, by):
    to = lambda p: tuple(x+d for x, d in zip(p, by))
    return body232.Body({n: to(p) for n, p in body.points.items()}, {n: e._replace(arc=e.arc and e.arc._replace(centre=to(e.arc.centre))) for n, e in body.edges.items()},
                        [(s._replace(at=to(s.at)), loops) for s, loops in body.faces])


def angle(k):
    """An L of 60 x 50 mm, 12 high, legs 20 wide, with a bore of radius 4 and one of 5."""
    return prism([[(0, 0, None), (60*k, 0, None), (60*k, 20*k, None), (20*k, 20*k, None), (20*k, 50*k, None), (0, 50*k, None)],
                  circle(45*k, 10*k, 4*k, True), circle(10*k, 38*k, 5*k, True)], 0, 12*k)


def bored():
    return prism([[(0, 0, None), (80, 0, None), (80, 60, None), (0, 60, None)], circle(30, 30, 12, True)], 0, 20)


# What is removed from the top of the rounded block: at a height t above the start of the rounding its outline lies
# 3-sqrt(9-t*t) further in. Its area is w*d less 2(w+d) times that and so on, and both integrals have a closed form.
ONE, TWO = 9-pi*9/4, 27*(5/3-pi/2)
ROUNDED = (2400-(4-pi)*100)*20-(2*100-2*(4-pi)*10)*ONE+(4-(4-pi))*TWO
ROUNDED_AREA = 2*(40+20)*17+2*pi*10*17+(2*(40+20))*pi*3/2+pi**2*3*7+2*pi*9+54*34-(4-pi)*49+2400-(4-pi)*100
BORED = 96000-pi*144*20
# name: (body, volume, area, centroid or None)
HAND = {
    'box': (box(40, 30, 20), 24000, 5200, (20, 15, 10)),
    'bored': (bored(), BORED, 2*(4800-pi*144)+280*20+2*pi*12*20, ((96000*40-pi*144*20*30)/BORED, 30, 10)),
    'cylinder': (prism([circle(0, 0, 20)], 0, 30), pi*400*30, 2*pi*20*50, (0, 0, 15)),
    'tube': (ring232.ring(20, 12, 30), pi*256*30, 2*pi*32*30+2*pi*256, (0, 0, 15)),
    'cone': (frustum(20, 10, 30), pi*10*700, pi*30*sqrt(1000)+pi*500, (0, 0, 7.5*1100/700)),
    'widening': (frustum(10, 20, 30), pi*10*700, pi*30*sqrt(1000)+pi*500, (0, 0, 30-7.5*1100/700)),
    'rounded': (rounded(60, 40, 20, 10, 3), ROUNDED, ROUNDED_AREA, None),
    'L': (angle(1), (60*20+20*30-pi*41)*12, 2*(1800-pi*41)+220*12+2*pi*9*12,
          ((1200*30+600*10-pi*(16*45+25*10))/(1800-pi*41), (1200*10+600*35-pi*(16*10+25*38))/(1800-pi*41), 6)),
}


class Whole(unittest.TestCase):
    def test_sizes_by_hand_and_no_reader_finds_anything(self):
        for name, (body, volume, area, centre) in HAND.items():
            with self.subTest(name):
                raw = write(body, name)
                self.assertEqual(found(raw), {})
                got = brep206.shown(raw)[1].integrate()
                self.assertAlmostEqual(got['volume']/volume, 1, 12)
                self.assertAlmostEqual(got['area']/area, 1, 12)
                for x, y in zip(got['centroid'], centre or got['centroid']):
                    self.assertAlmostEqual(x, y, 9)

    def test_from_a_tenth_of_a_millimetre_to_five_metres(self):
        for k in (1/600, .01, 10, 5000/60):
            with self.subTest(k):
                raw = write(angle(k))
                self.assertEqual(found(raw), {})
                self.assertAlmostEqual(brep206.shown(raw)[1].integrate()['volume']/k**3/HAND['L'][1], 1, 11)
        for body in (rounded(.3, .2, .1, .05, .015), rounded(4800, 3200, 1600, 800, 240), frustum(.05, .025, .075), frustum(2500, 1250, 3750)):
            self.assertEqual(found(write(body)), {})

    def test_far_from_the_origin(self):
        for by in ((1e3, -2e3, 5e2), (9e4, -9e4, 9e4), (9e5, 9e5, -9e5)):
            for name in ('L', 'rounded', 'cone'):
                with self.subTest(name, by=by):
                    raw = write(moved(HAND[name][0], by))
                    self.assertEqual(found(raw), {})
                    got = brep206.shown(raw)[1].integrate()
                    self.assertAlmostEqual(got['volume']/HAND[name][1], 1, 9)

    def test_16_rows_and_no_feature(self):
        doc = empty192.read(built226.streams(write(box(1, 2, 3), 'Plate', solid='Body 7'))['CATPrtCont'][0])
        kinds = [o['kind'] for o in doc['rows']]
        self.assertEqual(len(kinds), 16)
        self.assertEqual((kinds[2], kinds[14:]), ('HybridBody', ['GSMTool', 'Solid']))
        self.assertEqual((doc['rows'][1]['role'], doc['rows'][15]['role'], doc['rows'][15]['link']['owner']), ('Plate', 'Body 7', 3))
        self.assertFalse({'PRTSketch', 'Pad', '2DCircle'} & set(kinds))

    def test_the_program_reads_one_solid(self):
        raw = write(bored(), solid='Case')
        plan, notes = studio.read(raw)
        self.assertEqual(([(op['kind'], op['name']) for op in plan['operations']], notes), ([('solid', 'Case.1')], []))
        solid = studio.solid(raw)
        self.assertEqual(solid['faces'], 8)

    def test_streams_of_the_file(self):
        raw = write(box(40, 30, 20))
        self.assertEqual(len(read_regions(raw)), 41)
        names = [n for n, *_ in profile98.entries(raw)]
        self.assertEqual(names.count('CATPreview'), 1)
        self.assertNotIn('CameraStartupContainer', built226.streams(raw))

    def test_same_call_same_bytes_and_two_bodies_are_two_documents(self):
        self.assertEqual(write(bored(), 'A'), write(bored(), 'A'))
        made = [product_id(write(*x)) for x in ((bored(), 'A'), (bored(), 'B'), (angle(1), 'A'), (angle(1.01), 'A'))]
        self.assertEqual(len(set(made)), 4)
        given = Identity(1700000000, 77)
        self.assertIn(given.uid(0x51), write(bored(), identity=given))
        self.assertEqual(found(write(bored(), identity=given)), {})

    def test_a_thin_tube_and_a_shallow_arc_get_a_finer_mesh(self):
        """Two cases of public parts. A tube of a hundredth turned round in the display, and a flat face between a short arc and
        its chord kept no triangle."""
        thin = rounded(4, 4, 2, .8, .01)
        self.assertEqual(found(write(thin)), {})
        self.assertEqual(found(write(shallow())), {})


def shallow():
    """A flat piece between an arc of radius 20 over 0.08 and its chord."""
    a, b = (20*cos(-.04), 20*sin(-.04)), (20*cos(.04), 20*sin(.04))
    return prism([[(*a, (0., 0., True)), (*b, None)]], 0, 5)


def product_id(raw):
    return built226.streams(raw)['CATProdCont'][0][290:360]


class Refused(unittest.TestCase):
    def refused(self, word, *args, **more):
        with self.assertRaises(brep206.Open) as caught:
            write(*args, **more)
        self.assertIsInstance(caught.exception, ValueError)
        self.assertIn(word, str(caught.exception))

    def test_names(self):
        for name in ('', ' A', 'A ', 'Blech\u00e4', 'a/b', 'x'*61, None, 7, 'a\nb'):
            self.refused('name', box(1, 1, 1), name)
        self.refused('solid', box(1, 1, 1), solid='a"b')

    def test_what_is_no_body(self):
        for body in (None, 7, (), ({}, {}, []), ({1: (0, 0)}, {}, []), ({1: 'abc'}, {}, [])):
            with self.subTest(body), self.assertRaises(brep206.Open):
                write(body)
        b = box(1, 1, 1)
        self.refused('not given as', b._replace(faces=[(None, loops) for _, loops in b.faces]))
        self.refused('no point', b._replace(points={k: (float('nan'), 0., 0.) for k in b.points}))
        self.refused('no point', moved(b, (2e6, 0, 0)))

    def test_shapes(self):
        b = box(40, 30, 20)
        self.refused('once each way', b._replace(faces=b.faces[:-1]))
        self.refused('surface sphere', b._replace(faces=[(b.faces[0][0]._replace(kind='sphere'), b.faces[0][1]), *b.faces[1:]]))
        self.refused('', b._replace(faces=[(b.faces[0][0], [b.faces[0][1][0][::-1]]), *b.faces[1:]]))
        two = moved(box(1, 1, 1), (60, 0, 0))
        name = lambda k: ('two', k)
        both = body232.Body({**b.points, **{name(k): p for k, p in two.points.items()}},
                            {**b.edges, **{name(k): e._replace(start=name(e.start), end=name(e.end)) for k, e in two.edges.items()}},
                            [*b.faces, *((s, [[(name(e), w) for e, w in row] for row in loops]) for s, loops in two.faces)])
        self.refused('2 shells', both)
        self.refused('outside', prism([[(0, 0, None), (40, 0, None), (40, 30, None), (0, 30, None)], circle(60, 10, 4, True)], 0, 5))

    def test_a_body_that_24_bits_do_not_tell_apart(self):
        self.refused('too fine', moved(rounded(.06, .04, .02, .01, .003), (9e5, 9e5, 9e5)))


class Against(unittest.TestCase):
    """Each fault alone. `streams` of a good part, one of them changed."""
    @classmethod
    def setUpClass(cls):
        cls.streams, cls.identity = parts(rounded(60, 40, 20, 10, 3), 'Part1', None, 'Solid1')
        cls.other = parts(rounded(60, 40, 20, 10, 2), 'Part1', cls.identity, 'Solid1')[0]

    def spoiled(self, name, stream):
        self.assertNotEqual(stream, self.streams[name])
        return found(ring232.document(dict(self.streams, **{name: stream}), self.identity))

    def rows(self, change):
        doc = empty192.read(self.streams['CATPrtCont'])
        change(dict(zip(import247.ORDER, doc['rows'])))
        return self.spoiled('CATPrtCont', empty192.write(doc))

    def put(self, name, at, new):
        old = self.streams[name]
        return self.spoiled(name, old[:at]+new+old[at+len(new):])

    def test_rows(self):
        field = lambda o, name: next(f for f in o['fields'] if f['name'] == name)
        faults = dict(
            name=lambda r: r['solid'].update(role='Other'),
            owner=lambda r: r['solid']['link'].update(owner=15),
            unlisted=lambda r: empty192.links_of(r['body'])['_FtrList']['entries'].clear(),
            current=lambda r: r['part']['link'].update(links=[[n, 3 if n == 'CurrentFeature' else to] for n, to in r['part']['link']['links']]),
            identifier=lambda r: r['solid'].update(ident=r['solid']['ident']+7),
            not_seen=lambda r: field(r['body'], '_FtrList').update(seen=20001),
            closing=lambda r: r['body'].update(closing=[r['solid']['closing'][0]-5, 0]),
            waits=lambda r: r['solid'].update(flag=4),
            part_waits=lambda r: r['part'].update(flag=4),
            flag=lambda r: r['solid'].update(flag=8, extra=1),
            marker=lambda r: field(r['solid'], 'MMAlias').update(marker=224),
            later=lambda r: r['solid'].update(changed=r['solid']['changed']+1),
            plane=lambda r: r['xy'].update(display=r['xy']['display'][1:]),
            mark=lambda r: r['solid'].update(display=[]),
            plane_of_body=lambda r: r['yz']['link'].update(owner=3),
            inner=lambda r: r['xy']['link'].update(links=[['TypeObject', 12]]))
        for name, change in faults.items():
            with self.subTest(name):
                self.assertTrue(set(self.rows(change))-{'leads'})

    def test_history(self):
        blob = self.streams['CATMFBRP']
        of, cells, _, _, _, spots = built226.results(blob)
        r = of[16][0]
        one, two = (spots['tag', r['nodes'][k]] for k in (3, 4))
        row = blob.index(b'\2\0'+LE(20))+10
        swapped = bytearray(blob)
        swapped[one:one+4], swapped[two:two+4] = blob[two:two+4], blob[one:one+4]
        self.assertIn('the history lists the faces in another order than the shell', self.spoiled('CATMFBRP', bytes(swapped))['structure'])
        for what, at, new in (('head', 3, LE(20)), ('body', spots['body', 20], LE(2)), ('face twice', one, blob[two:two+4]), ('not shown', row+15, b'\0'),
                              ('row', row+11, LE(3)), ('time', row+1, LE(self.identity.epoch+9)), ('name', blob.index(LE(1)+b'3', row)+4, b'9'),
                              ('first attribute', len(blob)-11, b'7'), ('last list', len(blob)-7, b'7')):
            with self.subTest(what):
                self.assertTrue(set(self.put('CATMFBRP', at, new))-{'leads'})

    def test_each_number_of_the_modes(self):
        blob = self.streams['CATBRepModeContainer']
        for k in range(len(blob)//4):
            with self.subTest(k):
                n, = struct.unpack_from('<i', blob, 4*k)
                self.assertTrue(set(self.put('CATBRepModeContainer', 4*k, struct.pack('<i', n+1)))-{'leads'})

    def test_what_is_shown(self):
        for new in (LE(1)+LE(2), LE(1)+LE(101), LE(0)+LE(0)):
            self.assertIn('structure', self.put('CATSeeBodyCont', 0, new))

    def test_streams_of_another_size(self):
        for name in ('CGMGeom', 'CATCGRCont'):
            with self.subTest(name):
                self.assertIn('display232', self.spoiled(name, self.other[name]))

    def test_numbers_of_the_solid(self):
        blob = self.streams['CGMGeom']
        for kind, place, by in ((brep206.CYLINDER, 0, 1.), (brep206.PLANE, 16, .1), (brep206.TORUS, 16, .5)):
            r = [r for r in brep206.walk(blob).records.values() if r.kind == kind][-1]
            self.assertEqual(blob.count(r.data), 1)
            at = blob.index(r.data)+place
            with self.subTest(kind):
                self.assertIn('brep206', self.put('CGMGeom', at, struct.pack('<d', struct.unpack_from('<d', blob, at)[0]+by)))

    def test_product_layers_and_catalogue(self):
        from catre.results import layers
        part = 20000+import247.IDENTS['part']
        self.assertIn('links', self.spoiled('CATProdCont', ring232.named(product(self.identity, product_id=77), 'Part1')))
        self.assertIn('links', self.spoiled('CATProdCont', ring232.named(product(Identity(1600000000, 5), product_id=part+1), 'Part1')))
        self.assertIn('structure', self.spoiled('CATStdCont', layers(alternate=True)))
        places = bytearray(self.streams['CATDocumentProperty'])
        at = [i for i in range(len(places)) if places[i:i+4] == LE(12) and places[i-1:i] == b'#'][0]
        self.assertIn('structure', self.put('CATDocumentProperty', at, LE(13)))

    def test_what_passes(self):
        """Known gaps: the picture, and the name in the product."""
        self.assertEqual(self.spoiled('CATPreview', self.other['CATPreview']), {})
        self.assertEqual(self.spoiled('CATProdCont', ring232.named(product(self.identity, product_id=20024), 'Part2')), {})


class Command(unittest.TestCase):
    def test_write_and_check(self):
        with TemporaryDirectory() as folder:
            for demo in import247.DEMOS:
                out, said = Path(folder)/f'{demo}.CATPart', io.StringIO()
                with redirect_stdout(said):
                    self.assertIsNone(import247.main(['write', str(out), '--demo', demo]))
                    self.assertEqual(import247.main(['write', str(out), '--demo', demo]), 2)        # it is there already
                    self.assertEqual(import247.main(['check', str(out)]), 0)
                self.assertEqual(out.read_bytes(), write(import247.DEMOS[demo](), demo))
                self.assertIn('"catia_tested": false', said.getvalue())

    def test_a_ring_with_a_pad_is_another_kind(self):
        self.assertIn('structure', found(ring232.write()))


class Record(unittest.TestCase):
    def test_the_note_has_the_numbers_of_the_record(self):
        record = json.loads((ROOT/'state/h247.json').read_text())
        note = (ROOT/'formats/h247.md').read_text()
        self.assertFalse(record['catia_tested'])
        for n in (record['sample']['written'], record['sample']['refused'], record['natives']['R21']['designs']['all'][0]):
            self.assertIn(str(n), note)
        for demo, size in record['bytes'].items():
            self.assertEqual(len(write(import247.DEMOS[demo](), demo)), size)


@unittest.skipUnless((ROOT/'work/spec/corpus.json').exists(), 'needs the local public parts')
class Public(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tools import corpus187
        cls.parts = []
        for key, row in sorted(corpus187.parts(['R21'], most=4000).items()):
            doc = empty192.read(corpus187.spec(key), loose=True)
            if len(doc['rows']) == 16 and len(import247.solids(doc)[0]) == 1 and doc['rows'][2]['kind'] == 'HybridBody':
                cls.parts.append((corpus187.WORK/row['file']).read_bytes())

    def test_the_19_of_the_same_form(self):
        self.assertEqual(len(self.parts), 19)
        for raw in self.parts:
            self.assertEqual(check(raw)['structure'], [])

    def test_rows_differ_in_colour_and_order_of_fields_only(self):
        compared = 0
        for raw in self.parts:
            try:
                there = import247.beside(raw)
            except brep206.Open:
                continue
            compared += 1
            places = {p.split('[')[0] for p, *_ in there['CATPrtCont']}
            self.assertLessEqual(places, {'.solid.display.VPMesh', '.part.order', '.xy.order', '.yz.order', '.zx.order'})
            self.assertLessEqual({p for p, *_ in there['CATMFBRP']}, {'.attributes', '.rows'})
            for name in ('CATBRepModeContainer', 'CATSeeBodyCont', 'entries', 'GesToler', 'Data'):
                self.assertEqual(there[name], [], name)
            self.assertNotIn('.planes', [p[:7] for p, *_ in there['CGMGeom']])
        self.assertEqual(compared, 18)

    def test_every_row_passes_the_schema_of_native_parts(self):
        from tools import corpus187
        schema = schema173.learn(corpus187.spec(k) for k in sorted(corpus187.parts(['R21'], most=6_000)))
        got, rows = schema173.conform(built226.streams(write(bored()))['CATPrtCont'][0], schema)
        self.assertEqual((dict(got), rows), ({}, 16))


@unittest.skipUnless(find_spec('catpart'), 'needs catpart-parser')
class SecondReader(unittest.TestCase):
    def test_it_reads_the_same_mesh(self):
        from tools import shown234
        for name in ('bored', 'rounded', 'cone', 'L'):
            raw = write(HAND[name][0])
            a, b = ({tuple(sorted(tuple(round(x, 3) for x in p) for p in t)) for t in reader(raw)[0]} for reader in (shown234._own, shown234._other))
            self.assertEqual(a, b)


class Names(unittest.TestCase):
    def test_the_name_of_results_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'another name'):
            import247.write(import247.DEMOS['box'](), solid='Solid')


if __name__ == '__main__':
    unittest.main()
