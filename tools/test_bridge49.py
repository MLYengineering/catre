"""Incidence checks, including the four ambiguity classes raised on cadmpeg #3938."""
from dataclasses import replace
import json
from struct import pack
import unittest

from catre.check_document import read_regions
from catre.incidence import Path,guard,join
from tools.bridge49 import NATIVE, ROOT, controls


class IncidenceTests(unittest.TestCase):
    def test_controls(self):
        report = controls()
        self.assertEqual(report,json.loads((ROOT/'state/h049.json').read_text()))
        self.assertEqual(report['catia_observations'],[])
        self.assertFalse(report['in_memory_length_only']['consistent_radii'])

    def test_graph_ambiguities(self):
        first = Path(25,33,(15,),15)
        second = Path(60,68,(53,),53)
        def run(p,body=(25,60,15,53),sketches=(15,53)):
            guard(body,{25,60},{33,68},set(sketches),[first,p])
        run(second)
        with self.assertRaisesRegex(ValueError,'reused'):
            run(replace(second,targets=(15,),scope_sketch=15))
        with self.assertRaisesRegex(ValueError,'selector'):
            run(replace(second,selector=b'contour'))
        with self.assertRaisesRegex(ValueError,'selector'):
            run(replace(second,targets=(15,53)))
        with self.assertRaisesRegex(ValueError,'membership'):
            run(second,body=(25,60,15))
        with self.assertRaisesRegex(ValueError,'unreferenced'):
            run(second,sketches=(15,53,90))
        with self.assertRaisesRegex(ValueError,'history'):
            run(replace(second,scope_sketch=15))

    def test_corrupt_on_disk_id(self):
        data = read_regions((NATIVE/'K5_9.CATPart').read_bytes())
        spec,history = data[16].payload,data[23].payload
        path = join(spec,history)[1]
        a,b = path['profile']['link']
        token = b'\x80'+pack('<I',path['sketch']['oid'])
        self.assertEqual(spec.count(token,a,b),1)
        broken = bytearray(spec)
        broken[spec.index(token,a,b)+1] ^= 1
        with self.assertRaisesRegex(ValueError,'profile ID disagreement'):
            join(bytes(broken),history)

    def test_unrelated_history(self):
        a,b = [read_regions((NATIVE/(name+'.CATPart')).read_bytes()) for name in ('K5_7','K5_9')]
        with self.assertRaises(ValueError):
            join(a[16].payload,b[23].payload)
