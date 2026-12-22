"""K5.11 against K5.9. No native result is implied."""
import json
from hashlib import sha256
from pathlib import Path
from unittest import TestCase, main

from catre.body_modes import modes
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.foundation import compact
from catre.k59_edit import edit_radius
from catre.k59_measure import measure
from catre.lineage import serial_fields, solid_id
from catre.pocket import modes as legacy
from catre.product import Identity
from catre.spec_stream import parse, ref
from examples.interop.k19_modes import observe
from tools import k511, key80, matrix84
from tools.audit84 import members, swap, vectors
from tools.mixed55 import Experiment

NATIVE = Path(__file__).resolve().parents[1]/'examples/native'


class CandidateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.report = k511.build()
        cls.regions = read_regions(cls.raw)

    def test_generated_candidate(self):
        digest,filename = (NATIVE/'K5_11.sha256').read_text(encoding='ascii').split()
        self.assertEqual((digest,filename),(self.report['sha256'],'K5_11.CATPart'))
        self.assertEqual(self.report['sha256'],sha256(self.raw).hexdigest())
        self.assertEqual((NATIVE/filename).read_bytes(),self.raw)
        self.assertIn(digest,(NATIVE/(filename+'.license')).read_text(encoding='ascii'))
        self.assertEqual((self.report['dimensions_mm'],self.report['depth_mm']),([140,80,16,30],10))
        self.assertFalse(self.report['catia_tested'])

    def test_roster_order(self):
        roster = Experiment(self.raw).fields(3)['_FtrList']
        self.assertEqual(roster,[15,25,60,53])
        self.assertEqual(observe(self.raw)['members'],roster)
        self.assertEqual(members(vectors(self.regions[30].payload)),roster)
        self.assertEqual(self.regions[30].payload,modes(self.regions[16].payload))

    def test_parameter_dictionary_across_id_and_mode_changes(self):
        for raw in ((NATIVE/'K5_9.CATPart').read_bytes(), self.raw):
            result = key80.summarize(key80.inspect(raw))
            self.assertEqual((result['matches'],result['measured']),(17,17))
            self.assertEqual(result['parameter_keys'],{'cd':4})

    def test_native_identifier_layout(self):
        stream = parse(self.regions[16].payload)
        def ident(i):
            return solid_id(self.regions[16].payload,stream.rows[i-1],stream.words)
        self.assertEqual([ident(i) for i in (4,10,9,15,25,26,53,60,61)],
                         [2416,26965,26966,27021,27030,27031,27055,27064,27065])
        self.assertEqual([ident(i) for i in (3,5,2)],[27066,27067,27068])

    def test_matrix_readback(self):
        measured = matrix84.audit()
        expected = json.loads((NATIVE.parents[1]/'state/matrix84.json').read_text(encoding='utf8'))
        self.assertEqual(measured,expected)
        self.assertEqual({k:v['bytes'] for k,v in measured['edges'].items()},
                         dict(AB=20,CD=20,AC=306,BD=306,AD=322))
        self.assertEqual(measured['K5_11']['changed_from_D'],58)
        self.assertEqual(measured['shared']['scene'],dict(feature=61,body=537))

    def test_wrong_identifier_base(self):
        with self.assertRaises(ValueError):
            k511.build(uid=Identity(1797670000,39700))
        with self.assertRaises(ValueError):
            matrix84.inspect(self.raw,Identity(1797670000,39711),modes)
        # Right order but wrong object IDs from the B cell.
        spec = read_regions((NATIVE/'K5_9.CATPart').read_bytes())[16].payload
        crossed = swap(self.raw,modes(spec))
        self.assertEqual(observe(crossed)['members'],observe(self.raw)['members'])
        with self.assertRaises(ValueError):
            verify_k1(crossed,blind=True,mode_builder=modes)

    def test_short_operands(self):
        region = self.regions[16]
        spec = region.payload
        s = parse(spec)
        cases = [(77,'Activity',926),(77,'CstAttr_DimensionAxis',940)]
        for op in (25,60):
            cases.extend([(op,'ThickThin2',1),(op+2,'Type',1),(op+5,'Type',1),(op+5,'Length',1)])
        for serial,key,value in cases:
            with self.subTest(row=serial,field=key):
                row = s.rows[serial-1]
                field = ref(s.words,key)+compact(value)
                at = region.offset+spec.index(field,row.offset,row.end)+len(field)-1
                damaged = self.raw[:at]+bytes([self.raw[at]+1])+self.raw[at+1:]
                with self.assertRaisesRegex(ValueError,'short operands'):
                    verify_k1(damaged,blind=True,mode_builder=modes)

    def test_mixed_states_rejected(self):
        spec = self.regions[16].payload
        verify_k1(self.raw,blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1(swap(self.raw,legacy(spec)),blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1((NATIVE/'K5_9.CATPart').read_bytes(),blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1(self.raw,blind=True)
        with self.assertRaises(ValueError):
            verify_k1(self.raw,blind=True,mode_builder=lambda _:self.regions[30].payload)
        with self.assertRaises(ValueError):
            edit_radius(self.raw,18)

    def test_dimension_variants(self):
        for radius,depth in ((18,10),(15,12),(15,16)):
            with self.subTest(radius=radius,depth=depth):
                raw,report = k511.build(radius,depth)
                self.assertEqual((report['dimensions_mm'][-1],report['depth_mm']),(2*radius,depth))
                if depth<16:
                    readings = measure(raw)
                    self.assertEqual(set(readings['radius_mm'].values()),{radius})
                    self.assertEqual(set(readings['depth_mm'].values()),{depth})
                e = Experiment(raw)
                self.assertEqual(observe(raw)['members'],serial_fields(e.rows[3],e.w)['_FtrList'])


if __name__=='__main__':
    main()
