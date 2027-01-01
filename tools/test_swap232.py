"""H-232. Bodies written anew inside an accepted part, and one tag at a time that was not renumbered and has to be found.

No corpus, no SciPy, nothing of CATIA."""
from pathlib import Path
import struct
import unittest

from catre.check_document import read_regions
from tools import body232, brep206, built226, display232, judge232, swap232
from tools.swap232 import STREAMS, check, compare, containers, forms, geometry, repack, renumber, write

EXAMPLES = Path(__file__).resolve().parents[1]/'examples'
L1 = (EXAMPLES/'ladder'/'L1_block.CATPart').read_bytes()
L2 = (EXAMPLES/'ladder'/'L2_through.CATPart').read_bytes()       # a Pocket through the block. The two results share faces


def records(raw):
    return brep206.walk(containers(raw)['CGMGeom'][1]).records


class Block(unittest.TestCase):
    """L1 with its solid alone written anew."""
    @classmethod
    def setUpClass(cls):
        cls.raw = write(L1)
        cls.what = compare(L1, cls.raw)

    def test_every_reader(self):
        self.assertEqual(check(self.raw, L1), dict(built226='no gap found', volumes_mm3=[179200.0], bad=[]))
        self.assertEqual(check(L1)['bad'], ['display232: 2 faces with the other side'])      # CATIA took L1 with that
        self.assertEqual(self.raw, write(L1))

    def test_only_four_streams_differ(self):
        a, b = read_regions(L1), read_regions(self.raw)
        self.assertEqual(a.keys(), b.keys())
        self.assertEqual(sum(a[k].payload != b[k].payload for k in a), 4)
        self.assertEqual((self.what['streams'], self.what['other']), (31, sorted(STREAMS)))

    def test_the_solid(self):
        cgm = self.what['CGMGeom']
        self.assertEqual(cgm['size'], (7556, 7594))
        self.assertEqual((cgm['versions']['same'], cgm['head']['rest_same'], cgm['foot']['rest_same']), (True, True, True))
        self.assertEqual(cgm['head']['shown'], ((2, 35, 68, 354), (2, 35, 68, 465)))
        self.assertEqual(cgm['foot']['limit'], (354, 465))
        # planes, axes and the outline stay where they were, byte for byte
        self.assertEqual((cgm['kept']['records'], cgm['kept']['before'], cgm['kept']['after']), (189, [[74, 4218]], [[74, 4218]]))
        self.assertEqual((cgm['bodies']['records'], cgm['bodies']['tags']), ((106, 111), [(232, 354), (355, 465)]))

    def test_the_streams_that_name_it(self):
        self.assertEqual(self.what['CATMFBRP']['other'], [[563, 565], [637, 638], [1831, 1832], [1869, 1870], [1911, 1912], [1953, 1954],
                                                          [1995, 1996], [2037, 2039]])
        self.assertEqual(self.what['CATSeeBodyCont']['other'], [[16, 17]])
        self.assertEqual(self.what['CATCGRCont']['scene']['other'], [[183, 184]])
        self.assertEqual(len(self.what['CATCGRCont']['SurfacicReps']['other']), 27)         # 26 tags and the side of one face

    def test_it_is_no_empty_test(self):
        """The writer says the same block in other records. Were they the same, L1 would say nothing about it."""
        self.assertEqual(self.what['CGMGeom']['bodies']['same_but_for_references'], 53)
        old, new = forms(L1), forms(self.raw)
        self.assertEqual(old['tie of an edge with factor 1, range 10 km']+old['tie of an edge with one number, range 10 km'], 12)
        self.assertEqual(new['tie of an edge with factor 1, range of the edge']+new['tie of an edge with factor -1, range of the edge'], 10)
        self.assertEqual(new['tie of an edge with one number, range of the edge'], 2)          # both charts run alike
        self.assertEqual((old['plane with a range'], new['plane with a range'], new['plane without a range']), (4, 0, 6))
        self.assertEqual((old['edge 22'], new['edge 22']), (0, 5))

    def test_the_records_are_those_of_the_writer(self):
        """The body inside the part against the same body written alone: equal but for the distances between records."""
        book = brep206.walk(containers(L1)['CGMGeom'][1])
        alone, _ = body232.read(body232.write(body232.neutral(brep206.shown(L1)[1])))
        plain = lambda rows: sorted((r.kind, swap232.links(r)[1]) for r in rows if r.kind != brep206.BODY)
        self.assertEqual(plain(r for t, r in records(self.raw).items() if t not in book.records and r.kind != brep206.SHELL),
                         plain(r for t, r in alone.records.items() if t > 1 and r.kind != brep206.SHELL))

    def test_again(self):
        self.assertEqual(compare(self.raw, write(self.raw))['CGMGeom']['bodies']['same_but_for_references'], 111)

    def test_the_control(self):
        """The old records under new tags. What differs from L1 then are the tags alone."""
        raw = write(L1, anew=False)
        self.assertEqual(compare(L1, raw)['CGMGeom']['bodies']['same_but_for_references'], 106)
        self.assertEqual(forms(raw), forms(L1))
        self.assertEqual(check(raw, L1), check(L1))


class Through(unittest.TestCase):
    def test_three_bodies_that_share_faces(self):
        raw = write(L2)
        found = check(raw, L2)
        self.assertEqual(found['bad'], [])
        for got, want in zip(found['volumes_mm3'], (179_200, 11_309.733553, 167_890.266447)):
            self.assertAlmostEqual(got, want, places=5)
        book, held, _, _ = swap232.shapes_of(raw)
        faces = [{f.tag for fs in h.solid.shells.values() for f in fs} for h in held.values()]
        self.assertGreater(sum(map(len, faces)), len(set().union(*faces)))
        self.assertEqual(compare(L2, raw)['other'], sorted(STREAMS))


class Broken(unittest.TestCase):
    """The new part with one tag as it was before."""
    def setUp(self):
        self.held = containers(L1)
        self.cgm, self.tags, self.gone, self.sides = geometry(self.held['CGMGeom'][1], built226.results(self.held['CATMFBRP'][1]))
        self.group = max(t for t in self.tags if records(L1)[t].kind == brep206.BODY)       # the one that is shown
        self.assertEqual(self.part({}), write(L1))

    def part(self, old, only=None):
        """`old` goes over the tags, for one stream or for all behind the solid."""
        tags = self.tags | old
        sides = {g: dict(v) for g, v in self.sides.items()}
        for t, n in old.items():
            for v in sides.values():
                if self.tags[t] in v:
                    v[n] = v[self.tags[t]]
        sides |= {n: sides[self.tags[t]] for t, n in old.items() if self.tags[t] in sides}
        right = renumber(self.held, self.tags, self.gone, self.sides)
        wrong = renumber(self.held, tags, self.gone, sides)
        out = {k: wrong[k] if only in (None, k) else right[k] for k in right} | dict(CGMGeom=self.cgm)
        return repack(L1, {self.held[k][0]: v for k, v in out.items()})

    def one(self, kind):
        return next(t for t in self.tags if records(L1)[t].kind == kind)

    def finds(self, raw, *who):
        self.assertNotEqual(raw, write(L1))
        names = {x.split(':')[0] for x in check(raw, L1)['bad']}
        self.assertLessEqual(set(who), names)

    def test_history(self):
        self.finds(self.part({self.group: self.group}, 'CATMFBRP'), 'built226', 'places')
        face = self.one(brep206.FACE)
        self.finds(self.part({face: face}, 'CATMFBRP'), 'built226', 'places')

    def test_shown(self):
        self.finds(self.part({self.group: self.group}, 'CATSeeBodyCont'), 'built226', 'places')

    def test_display(self):
        self.finds(self.part({self.group: self.group}, 'CATCGRCont'), 'display232', 'places')
        for kind in (brep206.FACE, brep206.EDGE, brep206.VERTEX):
            with self.subTest(kind=kind):
                t = self.one(kind)
                self.finds(self.part({t: t}, 'CATCGRCont'), 'display232', 'places')

    def test_head_of_the_solid(self):
        new, old = (body232.count(t) for t in (self.tags[self.group], self.group))
        at = self.cgm.index(new, 51, 74)
        cgm = self.cgm[:at]+old+self.cgm[at+len(new):]
        self.assertEqual(len(cgm), len(self.cgm))
        seq, _ = containers(write(L1))['CGMGeom']
        self.finds(repack(write(L1), {seq: cgm}), 'built226', 'places')

    def test_two_tags_exchanged(self):
        """Every tag leads somewhere, to the wrong place."""
        a, b = [t for t in self.tags if records(L1)[t].kind == brep206.FACE][:2]
        turned = {a: self.tags[b], b: self.tags[a]}
        raw = self.part(turned, 'CATMFBRP')
        self.assertEqual(check(raw)['bad'], [])                  # only the comparison with L1 sees it
        self.finds(raw, 'places')
        self.finds(self.part(turned, 'CATCGRCont'), 'display232')


class Planted(unittest.TestCase):
    """One wrong statement in a written part, which only the part before or the second reader shows."""
    @classmethod
    def setUpClass(cls):
        cls.raw = write(L1)
        cls.held = {r[0] if r[0] in ('CATPreview', 'CATDocumentProperty', 'GesToler') else s: (s, r[3]) for s, r in swap232.layout(cls.raw).items()}
        cls.own = containers(cls.raw)

    def finds(self, seq, blob, *who):
        bad = check(repack(self.raw, {seq: bytes(blob)}), L1)['bad']
        self.assertLessEqual(set(who), {x.split(':')[0] for x in bad}, bad)

    def solid(self):
        cgm = bytearray(self.own['CGMGeom'][1])
        return cgm, judge232.walk(bytes(cgm))[0]

    def test_an_edge_byte_and_a_curve_cut_short(self):
        cgm, book = self.solid()
        edge = [r for r in book.values() if r.kind == judge232.EDGE][-1]
        cgm[edge.at] ^= 3
        self.finds(self.own['CGMGeom'][0], cgm, 'judge232')
        cgm, book = self.solid()
        line = [r for r in book.values() if r.kind == judge232.LINE][-1]
        cgm[line.at+18:line.at+26] = struct.pack('<d', struct.unpack_from('<d', line.rest, 10)[0]+1)
        self.finds(self.own['CGMGeom'][0], cgm, 'leads')

    def test_boxes(self):
        for by in (-10, 10):
            cgm, book = self.solid()
            box = [r for r in book.values() if r.kind == judge232.GROUP and len(r.rest) == 31][-1]
            cgm[box.at+5:box.at+9] = struct.pack('<f', struct.unpack_from('<f', box.rest, 5)[0]+by)
            self.finds(self.own['CGMGeom'][0], cgm, 'box')

    def test_foot(self):
        cgm = bytes(self.own['CGMGeom'][1])
        at = cgm.rindex(struct.pack('<2d', .001, 1e6))
        self.finds(self.own['CGMGeom'][0], cgm[:at]+struct.pack('<d', 1.)+cgm[at+8:], 'judge232', 'before')

    def test_streams_that_are_not_touched(self):
        for name in ('CATPreview', 'CATDocumentProperty', 'GesToler'):
            seq, blob = self.held[name]
            with self.subTest(name):
                self.finds(seq, blob[:300]+bytes([blob[300] ^ 255])+blob[301:], 'before')

    def test_history(self):
        seq, blob = self.own['CATMFBRP']
        key = max(v['key'] for all_ in built226.results(blob)[0].values() for v in all_)
        at = blob.index(b'\2\0'+struct.pack('<I', key))
        for place, n in ((15, 5), (11, struct.unpack_from('<I', blob, at+11)[0]+9)):
            self.finds(seq, blob[:at+place]+struct.pack('<I', n)+blob[at+place+4:], 'history', 'before')

    def test_display(self):
        seq, blob = self.own['CATCGRCont']
        streams = display232.unpacked(blob)
        _, a, b = display232.spans(streams['scene'])[0]
        q = display232.decode_block(streams['scene'][a:b])
        new = display232.encode_block(dict(q, ball=(1., *q['ball'][1:])))
        self.assertEqual(blob.count(streams['scene'][a:b]), 1)
        self.finds(seq, blob.replace(streams['scene'][a:b], new), 'display232', 'before')


class Identity(unittest.TestCase):
    """L1, L1_body and L1_tags are one document for CATIA, unless each gets a name of its own."""
    def test_own(self):
        one, two = write(L1, apart=True), write(L1, anew=False, apart=True)
        self.assertEqual(one, write(L1, apart=True))
        self.assertEqual(len({*map(tuple, map(swap232.identities, (L1, one, two)))}), 3)
        self.assertEqual((len(one), swap232.identities(write(L1))), (len(write(L1)), swap232.identities(L1)))
        self.assertEqual(check(one, L1)['bad'], [])
        self.assertEqual(check(two, L1), check(L1))
        for raw in (one, two):
            for pair in swap232.identities(L1):
                self.assertFalse([x for x in swap232.spellings(pair) if x in raw])
        read_regions(one)

    def test_a_place_that_was_forgotten(self):
        raw = write(L1, apart=True)
        (new,), (old,) = swap232.identities(raw), swap232.identities(L1)
        x, y = (swap232.spellings(p)[0] for p in (new, old))
        self.assertGreater(raw.count(x), 10)
        for at in (raw.index(x), raw.rindex(x)):
            self.assertIn('before: identity: one of the document before is left', check(raw[:at]+y+raw[at+len(x):], L1)['bad'])


class File(unittest.TestCase):
    def test_no_change_gives_the_same_bytes(self):
        for raw in (L1, L2):
            self.assertEqual(repack(raw, {}), raw)

    def test_refused(self):
        for raw in ((EXAMPLES/'ablate'/'A8_no_solid.CATPart').read_bytes(), L1[:-3000], b'V5_CFV2', b''):
            with self.assertRaises(brep206.Open):
                write(raw)

    def test_a_corner_that_stays_may_not_list_an_edge_that_goes(self):
        book = brep206.walk(containers(L1)['CGMGeom'][1])
        edge = [t for t, r in book.records.items() if r.kind == brep206.EDGE][-1]
        ends = swap232.links(book.get(edge))[0][:2]
        rest = {t for v in ends for t in swap232.links(book.get(v))[0]}
        swap232.stale(book, {edge, *ends, *rest})
        with self.assertRaisesRegex(brep206.Open, 'lists the station of an edge that goes'):
            swap232.stale(book, {edge, ends[0]})


if __name__ == '__main__':
    unittest.main()
