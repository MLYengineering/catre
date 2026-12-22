"""K5.11 against K5.9. No native result is implied."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest import TestCase, main

from catre.body_modes import modes
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.k59_measure import measure
from catre.lineage import serial_fields, solid_id
from catre.pocket import modes as legacy
from catre.product import Identity
from catre.spec_stream import parse
from examples.interop.k19_modes import observe
from tools import k511, k59
from tools.audit78 import members, swap, vectors
from tools.mixed55 import Experiment

NATIVE = Path(__file__).resolve().parents[1]/'examples/native'


class CandidateTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.report = k511.build()
        cls.regions = read_regions(cls.raw)

    def test_public_file(self):
        self.assertEqual(self.raw,(NATIVE/'K5_11.CATPart').read_bytes())
        self.assertEqual(self.report['sha256'],sha256(self.raw).hexdigest())
        self.assertEqual((self.report['dimensions_mm'],self.report['depth_mm']),([140,80,16,30],10))
        self.assertFalse(self.report['catia_tested'])

    def test_roster_order(self):
        roster = Experiment(self.raw).fields(3)['_FtrList']
        self.assertEqual(roster,[15,25,60,53])
        self.assertEqual(observe(self.raw)['members'],roster)
        self.assertEqual(members(vectors(self.regions[30].payload)),roster)
        self.assertEqual(self.regions[30].payload,modes(self.regions[16].payload))

    def test_native_identifier_layout(self):
        stream = parse(self.regions[16].payload)
        def ident(i):
            return solid_id(self.regions[16].payload,stream.rows[i-1],stream.words)
        self.assertEqual([ident(i) for i in (4,10,9,15,25,26,53,60,61)],
                         [2416,26965,26966,27021,27030,27031,27055,27064,27065])
        self.assertEqual([ident(i) for i in (3,5,2)],[27066,27067,27068])

    def test_only_expected_regions_change(self):
        uid = Identity(1797670000,39700)
        old = k59.build(15,10,uid)[0]
        self.assertEqual(old,(NATIVE/'K5_9.CATPart').read_bytes())
        for new,expected in [(k59.build(15,10,uid,mode_builder=modes)[0],{30}),
                             (k511.build(uid=replace(uid,line_id=k511.LINE_ID))[0],{12,16,30})]:
            a,b = read_regions(old),read_regions(new)
            self.assertEqual({i for i in a if a[i].payload!=b[i].payload},expected)
            self.assertEqual(len(old),len(new))
            for key in ('radius_mm','depth_mm'):
                self.assertEqual(measure(old)[key],measure(new)[key])

    def test_mixed_states_rejected(self):
        spec = self.regions[16].payload
        verify_k1(self.raw,blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1(swap(self.raw,legacy(spec)),blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1((NATIVE/'K5_9.CATPart').read_bytes(),blind=True,mode_builder=modes)
        with self.assertRaises(ValueError):
            verify_k1(self.raw,blind=True)

    def test_dimension_variants(self):
        for radius,depth in ((18,10),(15,12),(15,16)):
            with self.subTest(radius=radius,depth=depth):
                raw,report = k511.build(radius,depth)
                self.assertEqual((report['dimensions_mm'][-1],report['depth_mm']),(2*radius,depth))
                e = Experiment(raw)
                self.assertEqual(observe(raw)['members'],serial_fields(e.rows[3],e.w)['_FtrList'])


if __name__=='__main__':
    main()
