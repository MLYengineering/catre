"""Offline checks for the R21 full-circle label candidate."""
import json
import os
from pathlib import Path
import unittest

from tools import ordinals111 as o
from tools.ancestry105 import NATIVE, PAIRS
from tools.contours110 import compare, mismatch
from tools.mixed55 import Experiment
from tools.sketch_links94 import extract_one, wire_support


class OrdinalTests(unittest.TestCase):
    def test_invalid_digit(self):
        raw = (NATIVE/'K5_9.CATPart').read_bytes()
        sk = extract_one(raw, 53)
        first, second = o.inspect(raw, sk)
        self.assertEqual((first[2], second[2]), (1, 1))
        for digit in b'029':
            buf = bytearray(raw)
            buf[first[0]] = digit
            with self.assertRaisesRegex(ValueError, 'ordinal range'):
                o.inspect(bytes(buf), sk)

    def test_ambiguous_geometry(self):
        raw = (NATIVE/'K5_9.CATPart').read_bytes()
        sk = extract_one(raw, 53)
        sk['circles'] *= 2
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            o.inspect(raw, sk)

    @unittest.skipUnless(os.getenv('CATRE_DEV83'), 'supply H-083 files')
    def test_cohort(self):
        result = o.report(Path(os.environ['CATRE_DEV83']))
        path = Path(__file__).resolve().parents[1]/'state/h111.json'
        self.assertEqual(result, json.loads(path.read_text()))
        triples = [r for rows in result['files'].values() for r in rows if len(r['edges']) == 6]
        triple, = triples
        self.assertEqual((triple['digits'], triple['alternatives']), ('112233', 89))

    @unittest.skipUnless(os.getenv('CATRE_DEV83'), 'supply H-083 files')
    def test_coordinated_swap(self):
        for digest, _, raw in o.inputs(Path(os.environ['CATRE_DEV83'])):
            if digest not in PAIRS['version']:
                continue
            e = Experiment(raw)
            rows = o.inspect(raw, extract_one(raw, 122))
            a, b = [e.value(i)[1]+18 for i in (128, 129)]
            buf = bytearray(raw)
            buf[a:a+17], buf[b:b+17] = raw[b:b+17], raw[a:a+17]
            for reverse in (False, True):
                if reverse:
                    for pos, _, digit, _ in rows:
                        buf[pos] = 48 + (3-digit)
                changed = bytes(buf)
                sk = extract_one(changed, 122)
                self.assertFalse(mismatch(compare(changed)))
                errors = [p for p, _, d, hit in o.inspect(changed, sk) if d != hit]
                self.assertEqual(len(errors), 0 if reverse else 4)
                with self.assertRaisesRegex(ValueError, 'circle wire geometry'):
                    wire_support(changed, sk)
