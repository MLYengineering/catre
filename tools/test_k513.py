"""K5.13 against K5.12 and the native sketch elements. No native result is implied."""
import json
import os
from pathlib import Path
from unittest import TestCase, main

from catre.product import Identity
from catre.spec_stream import VISUAL, attributes
from tools import audit101, k511, k512, k513, key80
from tools import sketch_links94 as links
from tools.diff_k59 import compare
from tools.selector100 import split, stream, survey
from tools.sketch95 import dependencies

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
GENERAL = ('VPGlobal', '8eea84c4ff00')
LINE = ('VPLine', '8eed8419ffffff0102')
POINT = ('VPPoint', '8eec84058c8c8c08')
FORMS = {('2DLine', (LINE, GENERAL)): 4, ('2DCircle', (LINE, GENERAL)): 1, ('2DPoint', (POINT, GENERAL)): 8}


class CandidateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.report = k513.build()
        cls.old = k512.build()[0]
        cls.recorded = json.loads((ROOT/'state/h101.json').read_text(encoding='utf8'))

    def test_generated_candidate(self):
        digest, filename = (NATIVE/'K5_13.sha256').read_text(encoding='ascii').split()
        self.assertEqual((digest, filename, self.report['bytes']), (self.report['sha256'], 'K5_13.CATPart', 63418))
        self.assertEqual(k513.build()[0], self.raw)
        self.assertEqual((self.report['dimensions_mm'], self.report['depth_mm']), ([140, 80, 16, 30], 10))
        self.assertTrue(self.report['sketch_graphics'])
        self.assertFalse(self.report['catia_tested'])
        # The file is shipped under its own dedication and equals the build.
        self.assertEqual((NATIVE/filename).read_bytes(), self.raw)
        self.assertIn(digest, (NATIVE/(filename+'.license')).read_text(encoding='ascii'))

    def test_the_addition_changes_only_the_specification(self):
        self.assertEqual(k513.build(uid=k512.IDENTITY, visual=False)[0], self.old)
        same = k513.build(uid=k512.IDENTITY)[0]
        self.assertEqual(audit101.changed_streams(self.old, same), [dict(stream=16, bytes=[15432, 15569])])
        self.assertEqual(len(same)-len(self.old), 137)

    def test_sketch_elements_carry_the_native_pairs(self):
        self.assertEqual(dict(audit101.elements(self.raw)), FORMS)
        self.assertEqual(dict(audit101.elements(self.old)),
                         {(kind, (GENERAL,)): n for (kind, _), n in FORMS.items()})
        self.assertEqual(audit101.dictionary_tail(self.raw), ['FromArtToShape', 'VPGlobal', 'VPLine', 'VPPoint'])
        block = survey(*split(stream(self.raw)))
        self.assertTrue(block['first_use_order'])
        self.assertEqual((block['fixed_keys'], set(block['inline_markers'])), (0, {'84'}))
        other = {row.kind: pairs for row, pairs in audit101.walk(self.raw) if row.kind not in audit101.ELEMENTS}
        before = {row.kind: pairs for row, pairs in audit101.walk(self.old) if row.kind not in audit101.ELEMENTS}
        self.assertEqual(other, before)

    def test_the_dictionary_selects_the_form(self):
        short = ['a', 'FromArtToShape', 'VPGlobal']
        self.assertEqual(attributes('2DLine', short), attributes('PRTSketch', short).replace(b'\xcd', b'\xc4'))
        self.assertEqual(attributes('2DLine', short)[0], 0x82)
        self.assertEqual(attributes('2DLine', short+['VPLine'])[0], 0x83)
        # A dictionary without the point word leaves points as they were.
        self.assertEqual(attributes('2DPoint', short+['VPLine']), attributes('2DPoint', short))
        self.assertEqual(attributes('2DPoint', short+['VPLine', 'VPPoint'])[0], 0x83)
        self.assertEqual(attributes('PRTSketch', short+['VPLine', 'VPPoint']), attributes('PRTSketch', short))
        self.assertEqual(set(VISUAL), set(audit101.ELEMENTS))
        # The shipped K5.11 keeps the earlier form.
        shipped = audit101.elements((NATIVE/'K5_11.CATPart').read_bytes())
        self.assertEqual({pairs for _, pairs in shipped}, {(GENERAL,)})

    def test_readers_see_the_same_design(self):
        self.assertEqual(compare(self.old, self.raw)['differences'], {'Pad': {}, 'Pocket': {}})
        result = key80.summarize(key80.inspect(self.raw))
        self.assertEqual((result['matches'], result['measured']), (17, 17))
        self.assertEqual([dependencies(s) for s in links.extract(self.raw)],
                         [dependencies(s) for s in links.extract(self.old)])

    def test_population_rules(self):
        found = audit101.against_rules((('K5.12', self.old), ('K5.13', self.raw)))
        self.assertEqual((found['K5.12']['left'], found['K5.13']['left'], found['K5.13']['checks']), (20, 18, 636))
        self.assertEqual(found['resolved'], [
            'lacks part.word:VPLine, present in every native with part.kind:Pocket',
            'lacks part.word:VPPoint, present in every native with part.kind:Pocket'])
        self.assertEqual(found['introduced'], [])
        self.assertEqual(found, self.recorded['population_rules'])

    def test_variant_keeps_the_pairs(self):
        raw, report = k513.build(12, 8, Identity(1797670001, 0x2222, line_id=k511.LINE_ID))
        self.assertEqual((report['dimensions_mm'][-1], report['depth_mm']), (24, 8))
        self.assertEqual(dict(audit101.elements(raw)), FORMS)
        with self.assertRaises(ValueError):
            k513.build(uid=Identity(1797670000, 39713))

    def test_recorded_measurements(self):
        self.assertEqual(self.recorded['k513']['sha256'], self.report['sha256'])
        self.assertEqual(self.recorded['controls'], dict(
            graphics_off_equals_k512=True,
            changed_streams_on_the_k512_identity=[dict(stream=16, bytes=[15432, 15569])]))
        native = self.recorded['public_r21']['elements']
        self.assertEqual([native[kind]['general_attribute_alone'] for kind in audit101.ELEMENTS], [0, 0, 0])
        for row in self.recorded['candidates_against_native_elements']['K5.13']:
            self.assertEqual(row['producers'], 4)
        for row in self.recorded['candidates_against_native_elements']['K5.12']:
            self.assertEqual(row['native_elements_with_the_same_pairs'], 0)
        folder = os.environ.get('CATRE_PUBLIC98')
        if not folder:
            self.skipTest('public population not provisioned')
        self.assertEqual(json.loads(json.dumps(audit101.report(Path(folder)))), self.recorded)


if __name__ == '__main__':
    main()
