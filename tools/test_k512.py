"""K5.12 against K5.11 and the population rules. No native result is implied."""
from importlib.util import find_spec
from io import BytesIO
import json
import os
from pathlib import Path
import struct
from unittest import SkipTest, TestCase, main

from catre import preview
from catre.check_document import read_regions
from catre.foundation import prism_defaults, scalar
from catre.product import Identity
from tools import audit99, k511, k512, key80
from tools.diff_k59 import compare
from tools.profile98 import entries, signature, violations

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
BAG = ('4882e8c00737e60000000000003040fe' '4982e8c00737e7fe' '4a82e8c00737e8fe' '4b81e8c01c37fe' 'fefe')


def segments(jpeg):
    """Marker and data of each segment up to the scan."""
    need = jpeg[:2] == b'\xff\xd8'
    out, at = [], 2
    while need and jpeg[at] == 0xff:
        size = struct.unpack_from('>H', jpeg, at+2)[0]
        out.append((jpeg[at+1], jpeg[at+4:at+2+size]))
        at += 2+size
        if out[-1][0] == 0xda:
            break
    return out, jpeg[at:]


class CandidateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = k512.build()
        cls.base = (NATIVE/'K5_11.CATPart').read_bytes()
        cls.regions = read_regions(cls.raw)

    def test_generated_candidate(self):
        digest, filename = (NATIVE/'K5_12.sha256').read_text(encoding='ascii').split()
        self.assertEqual((digest, filename, self.report['bytes']), (self.report['sha256'], 'K5_12.CATPart', 63281))
        self.assertEqual(k512.build()[0], self.raw)
        self.assertEqual((self.report['dimensions_mm'], self.report['depth_mm']), ([140, 80, 16, 30], 10))
        self.assertFalse(self.report['catia_tested'])
        # The file is shipped under its own dedication and equals the build.
        self.assertEqual((NATIVE/filename).read_bytes(), self.raw)
        self.assertIn(digest, (NATIVE/(filename+'.license')).read_text(encoding='ascii'))

    def test_each_addition_changes_only_its_stream(self):
        cells = audit99.matrix()
        self.assertEqual(k512.build(uid=k511.IDENTITY, bag=False, picture=False)[0], self.base)
        self.assertEqual(cells['neither'], dict(bytes=60818, equals_k511=True, changed=[]))
        spec = dict(stream=16, kind='CATPrtCont', bytes=[15344, 15432])
        picture = dict(stream=41, name='CATPreview', new_bytes=2127)
        self.assertEqual(cells['bag']['changed'], [spec])
        self.assertEqual(cells['picture']['changed'], [picture])
        self.assertEqual(cells['both']['changed'], [spec, picture])
        self.assertEqual([cells[k]['bytes'] for k in ('bag', 'picture', 'both')], [60906, 63193, 63281])

    def test_bag_has_the_native_form(self):
        payload, rows, words = audit99.part_rows(self.raw)
        found = audit99.bag_entries(payload, rows, words, audit99.PRISM)
        self.assertEqual({k: v[1:] for k, v in found.items()},
                         {'Prism_EndLimit_Length': (1, 16., False), 'Prism_ThickThin1': (1, 1, False),
                          'Prism_ThickThin2': (1, 0, False)})
        at = words.index('DefaultValuesBag')
        self.assertEqual(words[at:at+5], ['DefaultValuesBag', *audit99.PRISM, 'CreationRelease'])
        self.assertIn(bytes.fromhex(BAG), payload)
        self.assertEqual(len(words), 171)
        # K5.11 has the release alone.
        old = audit99.part_rows(self.base)
        self.assertEqual(audit99.bag_entries(*old, audit99.PRISM), {})
        self.assertIn(bytes.fromhex('4881e8c01c37fefefe'), old[0])
        self.assertEqual((scalar(1), scalar(0), scalar(2.5)), (b'\xe7', b'\xe8', b'\xe6'+struct.pack('<d', 2.5)))
        self.assertEqual([name for name, _ in prism_defaults(16)], list(audit99.PRISM))
        for bad in (0, 80):
            with self.assertRaises(ValueError):
                prism_defaults(16, stamp=bad)

    def test_readers_see_the_same_design(self):
        self.assertEqual(compare(self.base, self.raw)['differences'], {'Pad': {}, 'Pocket': {}})
        result = key80.summarize(key80.inspect(self.raw))
        self.assertEqual((result['matches'], result['measured']), (17, 17))
        names = [e[0] for e in entries(self.raw)]
        self.assertEqual(names[-3:], ['CATPropertySets', 'CATPreview', 'CATStorageProperty'])
        self.assertEqual(len(names), len(entries(self.base))+1)

    def test_population_rules(self):
        rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))
        before = {v[1] for v in violations(rules, signature(self.base))}
        after = violations(rules, signature(self.raw))
        self.assertEqual({v[0] for v in after}, {'conditional'})
        self.assertEqual(len(after), 20)
        self.assertEqual(before-{v[1] for v in after}, {
            'lacks stream:CATIA1/CATPreview',
            'lacks part.word:Prism_EndLimit_Length, present in every native with part.kind:Pocket'})
        self.assertLessEqual({v[1] for v in after}, before)

    def test_variant_keeps_both_additions(self):
        raw, report = k512.build(12, 8, Identity(1797670001, 0x2222, line_id=k511.LINE_ID))
        self.assertEqual((report['dimensions_mm'][-1], report['depth_mm'], report['preview']), (24, 8, True))
        self.assertEqual(read_regions(raw)[41].payload, self.regions[41].payload)
        self.assertIn(bytes.fromhex(BAG), audit99.part_rows(raw)[0])
        with self.assertRaises(ValueError):
            k512.build(uid=Identity(1797670000, 39712))

    def test_recorded_measurements(self):
        recorded = json.loads((ROOT/'state/h099.json').read_text(encoding='utf8'))
        folder = os.environ.get('CATRE_PUBLIC98')
        if folder and (Path(folder)/'signatures.json').is_file():
            self.assertEqual(json.loads(json.dumps(audit99.report(Path(folder)))), recorded)
            return
        fresh = json.loads(json.dumps(audit99.report()))
        self.assertEqual(fresh, {k: recorded[k] for k in fresh})
        self.assertFalse(recorded['catia_tested'])


class PreviewTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = preview.stream(140, 80, 16)

    def test_stream_has_the_native_layout(self):
        self.assertEqual(self.payload[:4], bytes(4))
        found, scan = segments(self.payload[4:])
        self.assertEqual([m for m, _ in found], [0xe0, 0xdb, 0xc0, 0xc4, 0xc4, 0xc4, 0xc4, 0xda])
        self.assertEqual(found[0][1], b'JFIF\0'+bytes.fromhex('010001005b005b0000'))
        # All 197 public R21 previews start their quantisation table with these bytes.
        self.assertEqual(found[1][1][:8], bytes.fromhex('0008060607060508'))
        self.assertEqual(len(found[1][1]), 130)
        self.assertEqual(found[2][1], bytes.fromhex('08006e008203012200021101031101'))
        self.assertEqual([d[0] for _, d in found[3:7]], [0x00, 0x10, 0x01, 0x11])
        self.assertEqual(scan[-2:], b'\xff\xd9')
        self.assertNotRegex(scan[:-2], b'\xff[^\x00]')
        self.assertEqual(len(self.payload), 2127)
        self.assertEqual(preview.stream(140, 80, 16), self.payload)

    def test_picture_shows_the_block(self):
        pixels = preview.render(140, 80, 16)
        self.assertEqual(len(pixels), 130*110)
        self.assertEqual(pixels[0], preview.BACKGROUND)
        self.assertEqual(pixels[55*130+65], preview.TOP)
        for colour in (preview.RIGHT, preview.LEFT, preview.OUTLINE):
            self.assertIn(colour, pixels)
        self.assertNotEqual(preview.render(140, 80, 40), pixels)
        with self.assertRaises(ValueError):
            preview.render(140, 0, 16)

    def test_encoder_parts(self):
        table = preview.codes(preview.AC_LUMA)
        self.assertEqual((len(table), table[0x00], table[0x01]), (162, (0b1010, 4), (0b00, 2)))
        words = sorted(format(code, f'0{size}b') for code, size in table.values())
        self.assertFalse(any(b.startswith(a) for a, b in zip(words, words[1:])))
        with self.assertRaises(ValueError):
            preview.codes(((1,)+(0,)*15, b'\x00\x01'))
        bits = preview.Bits()
        bits.put(0xff, 8)
        bits.put(0b101, 3)
        self.assertEqual(bits.finish(), b'\xff\x00\xbf')
        flat = preview.transform([100]*64, preview.scaled(preview.LUMA))
        self.assertEqual((flat[0], set(flat[1:])), (100, {0}))
        ramp = preview.transform([x-4 for _ in range(8) for x in range(8)], (1,)*64)
        self.assertEqual((ramp[0], ramp[2]), (-4, 0))
        self.assertNotEqual(ramp[1], 0)
        self.assertEqual(preview.scaled(preview.LUMA)[:3], (8, 6, 5))

    def test_an_independent_decoder_reads_it(self):
        if find_spec('PIL') is None:
            raise SkipTest('Pillow is not installed')
        from PIL import Image
        image = Image.open(BytesIO(self.payload[4:]))
        image.load()
        self.assertEqual((image.size, image.mode, image.format), ((130, 110), 'RGB', 'JPEG'))
        self.assertEqual(tuple(round(v) for v in image.info['dpi']), (91, 91))
        decoded = image.tobytes()
        source = preview.render(140, 80, 16)
        errors = sorted(max(abs(decoded[3*i+k]-p[k]) for k in range(3)) for i, p in enumerate(source))
        self.assertLessEqual(errors[len(errors)//2], 3)
        self.assertLessEqual(errors[int(.95*len(errors))], 24)
        grey = Image.open(BytesIO(preview.jpeg([(90, 90, 90)]*(40*24), 40, 24)))
        self.assertEqual((grey.size, set(grey.tobytes())), ((40, 24), {90}))

    def test_attach_adds_one_stream_and_refuses_misuse(self):
        base = (NATIVE/'K5_11.CATPart').read_bytes()
        out = preview.attach(base, self.payload)
        before, after = read_regions(base), read_regions(out)
        self.assertEqual((len(after), after[41].name, after[41].marker, after[41].parent),
                         (len(before)+1, 'CATPreview', 5, 3))
        self.assertEqual([after[i].payload for i in range(4, 41) if after[i].kind == 2],
                         [before[i].payload for i in range(4, 41) if before[i].kind == 2])
        self.assertEqual(after[42].payload, before[41].payload)
        self.assertIn(b'\x05\x00'+'CATPreview'.encode('utf-16le'), out)
        for bad in (self.payload[4:], b'\0\0\0\0\xff\xd8', bytes(8)):
            with self.assertRaises(ValueError):
                preview.attach(base, bad)
        with self.assertRaises(ValueError):
            preview.attach(out, self.payload)
        self.assertEqual(base, (NATIVE/'K5_11.CATPart').read_bytes())


if __name__ == '__main__':
    main()
