"""Displaced-circle controls and the standalone cross-reader contract."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from struct import pack
import unittest

from catre.check_document import read_regions
from catre.mounting import compile_design, parse_design, read_spec
from catre.product import Identity
from catre.spec_stream import parse
from catre.radius import observations
from examples.interop.check import check, replay
from tools.audit51 import negatives, ROOT, SOURCE
from tools.k11 import rebuild
from tools.reader51 import fixtures, observe, NATIVE


class K11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.design = parse_design(SOURCE.read_text())
        cls.uid = Identity(1797760000,43000)
        cls.raw,cls.report = compile_design(cls.design,cls.uid,radial_chain=True)
        cls.dims = cls.report['radius_dimensions']
        cls.expected = json.loads((ROOT/'examples/interop/expected.json').read_bytes())['by_sha256']

    def test_promotion(self):
        old,report = compile_design(self.design,self.uid)
        self.assertNotIn('radius_dimensions',report)
        self.assertEqual(read_regions(old)[20].payload,read_regions(self.raw)[20].payload)
        self.assertEqual(len({d['uid'] for d in self.dims}),6)
        self.assertEqual([d['stored'] for d in self.dims],[5,5,5,5,12,10])
        self.assertEqual(len(parse(read_regions(self.raw)[16].payload).rows),256)
        self.assertEqual(rebuild(old,self.uid,'D',radius=4),rebuild(self.raw,self.uid,'D',radius=4))

    def test_stale(self):
        self.assertEqual(negatives(self.raw),12)
        i,j = self.dims[1]['value_span']
        bad = self.raw[:i+1]+pack('<d',6.)+self.raw[j:]
        self.assertFalse(observe(bad)['radii'][1]['agree'])
        with self.assertRaisesRegex(ValueError,'circle value'):
            rebuild(bad,self.uid,'A',radius=4)

    def test_wrong_owner_same_value(self):
        spec = read_regions(self.raw)[16]
        a,b = [n-spec.offset for n in self.dims[0]['link']]
        data = bytearray(spec.payload)
        uid = b'\x80'+pack('<I',self.dims[0]['uid'])
        self.assertEqual(data.count(uid,a,b),1)
        pos = data.index(uid,a,b)+1
        data[pos:pos+4] = pack('<I',self.dims[1]['uid'])
        with self.assertRaisesRegex(ValueError,'radius IDs'):
            read_spec(bytes(data))
        with self.assertRaisesRegex(ValueError,'radius IDs'):
            observations(bytes(data))

    def test_relative_translation(self):
        shifted,_ = rebuild(self.raw,self.uid,'A',x=-63)
        r = observe(shifted)['radii']
        self.assertEqual(r[0]['xy_mm'],[-63,-40])
        self.assertEqual([s['length_mm'] for s in r],[5,5,5,5,12,10])
        self.assertEqual(rebuild(shifted,self.uid,'A',x=-78)[0],self.raw)

    def test_reject(self):
        for letter,edit in [('A',dict(x=0,y=0)),('B',dict(x=-78)),('C',dict(radius=-1)),
                            ('D',dict(radius=5)),('G',dict(radius=4)),('A',dict(x=float('nan')))]:
            with self.subTest(letter=letter),self.assertRaises(ValueError):
                rebuild(self.raw,self.uid,letter,**edit)

    def test_fixtures(self):
        self.assertEqual(fixtures()['by_sha256'],self.expected)
        with redirect_stdout(StringIO()):
            for raw in [self.raw,(NATIVE/'K5_9.CATPart').read_bytes()]:
                self.assertEqual(replay(raw,self.expected),0)
                data = observe(raw)
                for field in ('profiles','radii'):
                    self.assertEqual(check(data,self.expected,field),0)
                    self.assertEqual(check({'sha256':data['sha256']},self.expected,field),1)
                bad = deepcopy(data)
                bad['radii'][0]['agree'] = 1
                self.assertEqual(check(bad,self.expected,'radii'),1)
                data['profiles'][0][2] = data['profiles'][1][2]
                self.assertEqual(check(data,self.expected,'profiles'),1)
                with self.assertRaises(ValueError):
                    replay(raw+b'x',self.expected)
                self.assertEqual(check(dict(sha256=data['sha256'],abstain='reuse'),
                                       self.expected,'profiles'),2)
