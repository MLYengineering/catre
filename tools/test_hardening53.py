"""Rejection, numeric boundaries and file publication for the synthetic mounting editor."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from catre.check_document import read_regions
from catre.mounting import compile_design, inspect, parse_design
from catre.mounting_io import MAX_BYTES, load, number, publish
from catre.product import Identity
from tools.audit52 import SINGLE, SOURCE
from tools.k12 import drive
from tools.k11 import rebuild


class Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1797760000,45000)
        cls.raw,cls.info = compile_design(parse_design(SINGLE.read_text()),cls.uid,positioned=True)

    def test_revision(self):
        h = self.info['sha256']
        shifted,_ = drive(self.raw,self.uid,124,63,expected_sha256=h)
        with self.assertRaisesRegex(ValueError,'revision'):
            drive(shifted,self.uid,124,60,expected_sha256=h)

    def test_canonical_records(self):
        for i,r in read_regions(self.raw).items():
            if r.kind!=2:
                continue
            with self.subTest(region=i):
                pos = r.offset+len(r.payload)//2
                bad = self.raw[:pos]+bytes([self.raw[pos]^1])+self.raw[pos+1:]
                with self.assertRaises(ValueError):
                    inspect(bad)

    def test_invalid_framing(self):
        for blob in (b'',self.raw[:-1],self.raw+b'\0',self.raw*2,b'x'*(MAX_BYTES+1),
                     None,self.raw[64:],self.raw[:-36]+bytes(28)+self.raw[-8:]):
            with self.assertRaises(ValueError):
                inspect(blob)

    def test_json(self):
        text = SINGLE.read_text()
        for bad in (text.replace('"x": -78','"x": NaN'),text.replace('-78','-1e-500'),
                    text.replace('-78','1e500'),text.replace('-78','false'),
                    text.replace('"x": -78','"x": -78, "x": -78'),
                    text.replace('"through": true','"through": 1'),
                    text.replace('"roof_mm": 6','"roof_mm": 0.001'),
                    text.replace('"unit": "mm"','"unit": "m"'),
                    '['*5000+']'*5000,' '*MAX_BYTES+text):
            with self.assertRaises(ValueError):
                parse_design(bad)

    def test_invalid_numbers(self):
        for token in ('NaN','-Infinity','inf','1e500','1e-500','-1e-600','oops'):
            with self.assertRaises(ValueError):
                number(token)
        for value in (1e-20,0.00999,10**500):
            with self.assertRaises(ValueError):
                drive(self.raw,self.uid,124,value)
        self.assertEqual(number('-0.0'),0)
        self.assertEqual(number('0.01'),.01)

    def test_offsets_and_perimeter(self):
        for x in (94.999,95.,-95.,.001):
            with self.assertRaises(ValueError):
                rebuild(self.raw,self.uid,'A',x=x)
        for x in (94.99,.01,0,-.01,-94.99):
            raw,info = rebuild(self.raw,self.uid,'A',x=x)
            self.assertEqual(info['positions'][0]['center_mm'][0],x)
            self.assertEqual(inspect(raw)[1]['sha256'],info['sha256'])

    def test_tangency(self):
        base = json.loads(SOURCE.read_text())
        for x in (-68,-67.999,-67.998):
            doc = deepcopy(base)
            doc['sketches'][3]['x'] = x
            with self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
        for x in (56,56.001,56.002):
            doc = deepcopy(base)
            doc['sketches'][6]['x'] = -x
            with self.assertRaises(ValueError):
                parse_design(json.dumps(doc))

        for i,x in [(3,-67.997),(6,-56.003)]:
            doc = deepcopy(base)
            doc['sketches'][i]['x'] = x
            parse_design(json.dumps(doc))

    def test_concurrent_publication(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'result.CATPart'
            def writer(i):
                try:
                    publish(path,bytes([i])*1024)
                    return i
                except FileExistsError:
                    return None
            with ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(writer,range(16)))
            winner, = [v for v in results if v is not None]
            self.assertEqual(load(path),bytes([winner])*1024)
            self.assertEqual(list(path.parent.iterdir()),[path])

    def test_failure_leaves_no_partial_file(self):
        with TemporaryDirectory() as d:
            target = Path(d)/'model.CATPart'
            for failure in ('fsync','link'):
                with patch('catre.mounting_io.os.'+failure,side_effect=OSError('interrupted')):
                    with self.assertRaises(OSError):
                        publish(target,self.raw)
                self.assertEqual(list(target.parent.iterdir()),[])
            target.write_bytes(self.raw)
            with self.assertRaises(FileExistsError):
                publish(target,b'x')
            self.assertEqual(load(target),self.raw)
            target.write_bytes(bytes(MAX_BYTES+1))
            with self.assertRaises(ValueError):
                load(target)
