"""K12 controls for axis identity, coordinate signs, solver links and mixed revisions."""
from importlib.util import find_spec
import json
from struct import pack
import unittest

from catre.check_document import read_regions
from catre.foundation import compact
from catre.mounting import compile_design, inspect, parse_design, read_spec
from catre.product import Identity
from catre.spec_stream import parse, ref
from tools.audit52 import SINGLE, SOURCE, negatives
from tools.k11 import rebuild
from tools.k12 import drive
from tools.observe52 import probe


class PositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1797760000,45000)
        cls.design = parse_design(SINGLE.read_text())
        cls.raw,cls.info = compile_design(cls.design,cls.uid,positioned=True)
        cls.pos, = cls.info['positions']
        cls.spec = read_regions(cls.raw)[16].payload
        cls.stream = parse(cls.spec)

    def test_graph(self):
        old,_ = compile_design(self.design,self.uid,radial_chain=True)
        self.assertEqual(read_regions(old)[20].payload,read_regions(self.raw)[20].payload)
        self.assertEqual([d['reference_kind'] for d in self.pos['axes']],
                         ['2DAxis_VDirection','2DAxis_HDirection'])
        self.assertEqual([d['stored_mm'] for d in self.pos['axes']],[78,40])
        self.assertEqual(negatives(self.raw,self.info),2)
        with self.assertRaisesRegex(ValueError,'K12'):
            drive(old,self.uid,124,65)

    def test_distance_branch_and_inverse(self):
        for key,distance,expected,old in [(124,63,[-63,-40],78),(126,25,[-78,-25],40)]:
            moved,report = drive(self.raw,self.uid,key,distance)
            self.assertEqual(report['positions'][0]['center_mm'],expected)
            self.assertEqual(drive(moved,self.uid,key,old)[0],self.raw)
            self.assertEqual(report['stages'][-1]['expected_mm3'],
                             self.info['stages'][-1]['expected_mm3'])

    def test_mirror(self):
        pos,info = rebuild(self.raw,self.uid,'A',x=78)
        self.assertEqual([a['stored_mm'] for a in info['positions'][0]['axes']],[78,40])
        self.assertEqual(drive(pos,self.uid,124,63)[1]['positions'][0]['center_mm'],[63,-40])
        # Every sketch observation is coherent, but the stored CGM still has X = -78.
        new = read_regions(pos)[16].payload
        self.assertEqual(len(new),len(self.spec))
        self.assertEqual(self.raw.count(self.spec),1)
        with self.assertRaisesRegex(ValueError,'CGM circle placement'):
            inspect(self.raw.replace(self.spec,new))

    def test_transitions(self):
        on,info = rebuild(self.raw,self.uid,'A',y=0)
        d = info['positions'][0]['axes'][1]
        self.assertEqual(d['kind'],34)
        self.assertNotIn('length',d)
        with self.assertRaisesRegex(ValueError,'coincidence'):
            drive(on,self.uid,d['constraint'],5)
        self.assertEqual(rebuild(on,self.uid,'A',y=-40)[0],self.raw)
        full,_ = compile_design(parse_design(SOURCE.read_text()),self.uid,positioned=True)
        moved,rep = rebuild(full,self.uid,'E',y=3)
        self.assertEqual(rep['positions'][-1]['center_mm'],[68,0])
        self.assertEqual(rebuild(moved,self.uid,'E',y=0)[0],full)

    def test_no_guessing(self):
        for key,value in [(124,-2),(124,0),(124,True),(124,float('inf')),(124,float('nan')),
                          (125,12),(119,12),(124,105),(126,40)]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                drive(self.raw,self.uid,key,value)

    def test_miswired_axis_even_when_distances_equal(self):
        equal,_ = rebuild(self.raw,self.uid,'A',x=-48,y=-48)
        s = read_regions(equal)[16].payload
        row = parse(s).rows[123]
        fragment = s[row.link:row.link_end]
        tag = compact(100)+compact(0)+compact(122)
        self.assertEqual(fragment.count(tag),2)
        wrong = fragment.replace(tag,compact(99)+compact(0)+compact(122))
        with self.assertRaisesRegex(ValueError,'wrong position target'):
            read_spec(s[:row.link]+wrong+s[row.link_end:])

    def test_center_and_solver(self):
        def alter(serial,old,new,reason):
            r = self.stream.rows[serial-1]
            link = self.spec[r.link:r.link_end]
            self.assertEqual(link.count(old),1)
            with self.assertRaisesRegex(ValueError,reason):
                read_spec(self.spec[:r.link]+link.replace(old,new)+self.spec[r.link_end:])
        alter(101,ref(self.stream.words,'Center')+compact(122),
              ref(self.stream.words,'Center')+compact(98),'circle point link')
        alter(124,pack('<I',4208),pack('<I',4210),'offset list ID')
        alter(96,pack('<I',4209),pack('<I',4211),'solver')
        row = self.stream.rows[121]
        point = self.spec[row.offset:row.end]
        self.assertEqual(point.count(pack('<d',-78.)),1)
        point = point.replace(pack('<d',-78.),pack('<d',78.))
        with self.assertRaisesRegex(ValueError,'circle and point'):
            read_spec(self.spec[:row.offset]+point+self.spec[row.end:])

    @unittest.skipUnless(find_spec('catpart'),'needs catpart-parser with container reader')
    def test_standalone_probe(self):
        result = probe(self.raw)
        self.assertFalse(result['unresolved'])
        self.assertEqual([a['direct_circle_candidates'] for a in result['measurements']],[[101],[101]])
        a,b = self.pos['axes'][0]['value_span']
        bad = self.raw[:a+1]+pack('<d',77.)+self.raw[b:]
        self.assertEqual([d['matches'] for d in probe(bad)['measurements']],[False,True])
