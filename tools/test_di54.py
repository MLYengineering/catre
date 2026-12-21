"""Always run local R21 checks. Set CATRE_NIST_FTC07 for the pinned external input."""
import json
import os
from pathlib import Path
from struct import pack
import unittest

from catre.graph import uint
from tools.bridge49 import NATIVE, ROOT
from tools.di54 import observe


class OffsetTests(unittest.TestCase):
    def test_graph_keys(self):
        for name in ('K5_7', 'K5_9'):
            raw = (NATIVE / (name+'.CATPart')).read_bytes()
            c = observe(raw)['comparison']
            self.assertEqual(len(c['triples']), 2)
            for path in c['triples']:
                self.assertEqual(path['profile']['field_owner'], path['feature']['ea'])
                self.assertIsNone(path['profile']['first_field'])
                for node in path.values():
                    a, b = node['entity'], node['field']
                    self.assertEqual(raw[a:a+2], b'|\x05')
                    self.assertEqual(raw[b:b+2], b'|\x09')
                    header = raw[a+13:a+7+uint(raw, a+9)]
                    self.assertIn(b'\xea'+pack('<I', node['ea']), header)
                    self.assertIn(b'\x80'+pack('<I', node['oid']), header)

    def test_owner_substitution(self):
        raw = bytearray((NATIVE/'K5_9.CATPart').read_bytes())
        sketch = observe(bytes(raw))['comparison']['sketches'][0]
        offset = sketch['field'] + 9
        self.assertEqual(raw[offset], 0x84)
        raw[offset] = 0x85
        r = observe(bytes(raw))
        self.assertNotIn('comparison', r)
        self.assertEqual(r['diagnostic_abstain'], 'roster and owner disagree')

    def test_reject_short_input(self):
        r = observe(b'V5_CFV2\x00')
        self.assertIn('abstain', r['h049'])
        self.assertNotIn('comparison', r)


@unittest.skipUnless(os.getenv('CATRE_NIST_FTC07'), 'external NIST control not supplied')
class NistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(os.environ['CATRE_NIST_FTC07']).read_bytes()

    def test_report_and_bytes(self):
        r = observe(self.raw)
        self.assertEqual(r, json.loads((ROOT/'state/h054.json').read_text()))
        c = r['comparison']
        self.assertFalse(c['triples'])
        self.assertTrue(all('abstain' in n for n in c['candidates']))
        for n in c['candidates'] + c['sketches']:
            a = n['entity']
            h = a+7+uint(self.raw, a+9)
            self.assertEqual(uint(self.raw, h-16), n['oid'])
            self.assertIn(b'\xea'+pack('<I', n['ea']), self.raw[a+13:h])
        self.assertEqual(self.raw[231739:231755].hex(), '32620200008097980582e8f41737fefe')
        self.assertEqual(self.raw[405382:405396].hex(), '32620200008281d93e8097980582')

    def test_no_boundary_promotion(self):
        # OID in 7C07, EA in 7C0A, OID in 7C0A. Leave frame lengths unchanged.
        for offset in (231745, 405390, 405392):
            with self.subTest(offset=offset):
                raw = bytearray(self.raw)
                raw[offset] ^= 1
                r = observe(bytes(raw))
                self.assertIn('abstain', r['h049'])
                self.assertNotIn('comparison', r)
                self.assertIn('boundary', r['diagnostic_abstain'])
