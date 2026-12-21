import json
from math import nan, pi
import os
from pathlib import Path
from struct import pack
import unittest

from catre.bore56 import Blind, read_scalars
from tools.audit56 import run, synthetic
from tools.bore56 import inspect
from tools.bridge49 import ROOT
from tools.lines56 import probe
from tools.roster48 import DEV
from tools.update57 import controls, evidence, measure


def stored(name):
    return json.loads((ROOT/'state'/name).read_text())


class ProgramTests(unittest.TestCase):
    def test_isolation(self):
        r = synthetic()
        self.assertEqual(r,stored('h056.json')['synthetic'])
        self.assertEqual(r['changed_fields'], dict(
            x=['position','section_frame'], y=['position','section_frame'],
            diameter=['bottom','corner','entry','wall'], depth=['bottom','corner','foot','wall']))
        self.assertEqual(read_scalars(bytes.fromhex(r['programs']['wall'])[6:],7)[0],
                         (0,7,-1,0,-9,0,1))

    def test_scalar_controls(self):
        for blob in (b'', b'\xe6', b'\xe6'+pack('<d',nan), b'\x00'):
            with self.assertRaises(ValueError):
                read_scalars(blob,1)
        for v in (0,-1,nan,True):
            with self.assertRaises(ValueError):
                Blind(1,2,v,5).packets()

    def test_two_independent_solids(self):
        try:
            import cadquery as cq
        except ImportError:
            self.skipTest('CadQuery unavailable')
        for d,h in ((14,9),(10,12),(9,12),(8.376,15)):
            packets = Blind(-22,13,d,h).packets()
            coords = [read_scalars(packets[k][6:],2)[0] for k in ('foot','corner','entry')]
            solid = cq.Workplane('XY').polyline([(0,0),*coords]).close().revolve(360,(0,0),(1,0))
            self.assertTrue(solid.val().isValid())
            self.assertAlmostEqual(solid.val().Volume(), pi*(d/2)**2*h, places=7)

    def test_depth_matrix(self):
        rows = dict(controls())
        self.assertEqual(len(rows),9)
        for name,raw in rows.items():
            state = measure(raw)
            self.assertEqual(state['consistent_depths'],name in ('000','111','marker_only'))
            self.assertTrue(state['consistent_radii'])
            fields = evidence(raw)
            self.assertTrue(all(x['ids_agree'] for x in fields))
            self.assertEqual(fields[-1]['result']['tag'],'c8' if name=='marker_only' else 'd8')
        for name,off in [('100',14763), ('marker_only',14280)]:
            self.assertEqual([i for i,(a,b) in enumerate(zip(rows['000'],rows[name],strict=True))
                              if a!=b],[off])


@unittest.skipUnless(os.getenv('CATRE_DEV48'), 'supply H-048 pair')
class NativeInputs(unittest.TestCase):
    def test_pair(self):
        actual = run(Path(os.environ['CATRE_DEV48']))
        self.assertEqual(actual, stored('h056.json'))
        for data in actual['revisions'].values():
            self.assertEqual([x['reproduced'] for x in data['holes']],[8,None,None,8,8])
            self.assertEqual(sum(x['lines'] for x in data['holes']),11)
            expected = [[0,12],[0,25],[5,15],[0,5],[0,15],[0,12],[0,7]]
            for wall, bounds in zip(data['walls'],expected,strict=True):
                for actual_mm, expected_mm in zip(wall['trim_z'], bounds, strict=True):
                    self.assertAlmostEqual(actual_mm,expected_mm,delta=1e-8)
        a,b = list(actual['revisions'].values())
        self.assertEqual(a['walls'], b['walls'])
        self.assertEqual(a['holes'], b['holes'])
        self.assertEqual([set(x['result']['tag'] for x in item['relationships'])
                          for item in (a,b)],[{'c8'},{'d8'}])
        self.assertFalse(a['relationships'][0]['ids_agree'])
        self.assertTrue(b['relationships'][0]['ids_agree'])

    def test_disagreeing_packets(self):
        raw = (Path(os.environ['CATRE_DEV48'])/DEV[4][0]).read_bytes()
        result = inspect(raw)
        for key,(_,a,b) in result['holes'][0]['spans'].items():
            with self.subTest(field=key):
                bad = bytearray(raw)
                bad[b-2] ^= 1
                with self.assertRaises(ValueError):
                    inspect(bytes(bad))

    def test_cylinder_mismatch(self):
        raw = bytearray((Path(os.environ['CATRE_DEV48'])/DEV[4][0]).read_bytes())
        pos = raw.index(pack('<3dB',-65,-25,.1,46),64136,64220)
        raw[pos:pos+8] = pack('<d',-60.)
        with self.assertRaises(ValueError):
            inspect(bytes(raw))


@unittest.skipUnless(os.getenv('CATRE_NIST_FTC07'), 'supply FTC-07')
class Nist(unittest.TestCase):
    def test_projected_endpoint(self):
        result = probe(Path(os.environ['CATRE_NIST_FTC07']).read_bytes())
        self.assertEqual(json.loads(json.dumps(result)), stored('h056_nist.json'))
        lines = result['sketches'][1]['lines']
        self.assertEqual(sum(x['direct_pair'] for x in lines),6)
        self.assertEqual(lines[-1]['endpoints'][0]['owner'],2119)
        self.assertIsNone(lines[-1]['sense'])
        self.assertGreater(lines[-1]['endpoints'][1]['residual_mm'],1e-5)
