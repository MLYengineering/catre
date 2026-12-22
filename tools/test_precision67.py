"""Local controls for independent display and CGM radii."""
from struct import unpack_from
import unittest

from tools import k16, precision67


class RadiusTests(unittest.TestCase):
    def test_isolation(self):
        raw = k16.build('base')
        row = k16.check(raw)
        spans = precision67.locate(raw,row)
        self.assertEqual(unpack_from('<d',raw,spans['cgm'])[0],4.188)
        for key in ('face','arc'):
            changed = precision67.altered(raw,spans,key,4.1875)
            self.assertEqual(k16.read_regions(raw)[20].payload,k16.read_regions(changed)[20].payload)
            for record,sign in [('face',-1),('arc',1)]:
                for pos in spans[record]:
                    radius = unpack_from('>f',changed,pos)[0]
                    self.assertEqual(sign*radius,4.1875 if key==record else 4.188000202178955)
            with self.assertRaisesRegex(ValueError,'display radius'):
                precision67.locate(changed,row)
            with self.assertRaises(ValueError):
                k16.check(changed)

    def test_wrong_input(self):
        with self.assertRaisesRegex(ValueError,'CGM radius'):
            precision67.locate(k16.build('m8'),k16.check(k16.build('base')))
