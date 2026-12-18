from pathlib import Path
import random
import unittest
from catre.cgm_pad import Block,Journal,pad_journal,scalar
from catre.cgm_check import decode_targets
from catre.q2 import create_q2,verify_q2
from catre.check_document import read_regions
from catre.product import Identity
from catre.scope import allocations
from catre.results import cgm_stream,layers,see_flags
from types import SimpleNamespace


class PadTest(unittest.TestCase):
    def setUp(self):
        self.uid=Identity(1797282000,0x4432)
        self.block=Block(140,80,16)
        self.raw=create_q2(self.block,self.uid)

    def test_distance_codes(self):
        for delta in (0,1,63,64,255,256,65535,65536):
            for forward in (True,False):
                raw=scalar(delta,forward)
                targets,tail=decode_targets(100000,raw,1)
                self.assertEqual(targets,[100001+delta if forward else 100000-delta])
                self.assertFalse(tail)
        for data in (b'',b'\x08\x0f',b'\x00'):
            with self.assertRaises(ValueError):
                decode_targets(40,data,1)

    def test_dangling(self):
        j=Journal()
        j.add('face',0x5f,('other',))
        with self.assertRaises(ValueError):
            j.encode()
        with self.assertRaises(ValueError):
            j.add('face',0x5f)

    def test_parts(self):
        rng=random.Random(921)
        dims=[(140,80,16),(1,1,1),(.1,2.25,99),(180,100,25)]
        dims.extend(tuple(rng.randint(10,3000)/8 for _ in range(3)) for _ in range(20))
        for xyz in dims:
            out=verify_q2(create_q2(Block(*xyz),self.uid))
            self.assertEqual(out['geometry_check']['stored_mm'],list(xyz))
            self.assertEqual(len(out['polygons']),6)
            self.assertEqual((out['records'],out['scopes'],out['nodes']),(295,10,37))
            self.assertFalse(out['catia_tested'])

    def test_corrupt_link(self):
        region=read_regions(self.raw)[20]
        frame=next(f for f in allocations(region.payload) if f.kind==0x62 and f.tag>232)
        for offset in (frame.start+7,frame.end-4):
            bad=bytearray(self.raw)
            bad[region.offset+offset]^=4
            with self.assertRaises(ValueError):
                verify_q2(bad)

    def test_invalid_roster(self):
        reg=read_regions(self.raw)[26]
        b=bytearray(self.raw)
        b[reg.offset+16]^=1
        with self.assertRaisesRegex(ValueError,'parallel lists'):
            verify_q2(b)

    def test_stale_geometry(self):
        c=create_q2(Block(140,80,18),self.uid)
        r=read_regions(self.raw)[20]
        altered=bytearray(self.raw)
        altered[r.offset:r.offset+len(r.payload)]=read_regions(c)[20].payload
        with self.assertRaisesRegex(ValueError,'stale dimensions'):
            verify_q2(altered)

    def test_measured(self):
        from verify_construct import OTHER,BASE,STALE
        from verify_links import cases
        refs={d:b for d,b in cases() if d in (BASE,STALE,OTHER)}
        if not refs:
            self.skipTest('no development files')
        self.assertEqual(len(refs),3)
        for d,b in refs.items():
            r=read_regions(b)
            c=r[20].payload
            dims=(120,70,12) if d==OTHER else (180,100,25)
            new=pad_journal(Block(*dims)).encode()
            self.assertEqual(new[:-2],c[74:7463])
            self.assertEqual(new[-2:]==c[7463:7465],d==OTHER)
            self.assertEqual(layers(alternate=d==STALE),r[33].payload)
            self.assertEqual(see_flags(),r[28].payload)
            # Check only envelope reconstruction with source records retained.
            j=SimpleNamespace(items=list(allocations(c)),encode=lambda:c[74:-91],
                    ids=dict(zip(('xybody','yzbody','zxbody','solid'),
                                 [2,35,68,int.from_bytes(c[59:61],'little')])))
            self.assertEqual(cgm_stream(j,int.from_bytes(c[-87:-83],'little'),c[-33:-17]),c)

    def test_physical(self):
        try:
            import cadquery
        except ImportError:
            self.skipTest('CadQuery optional')
        from audit_q2 import occt
        for xyz in ((140,80,16),(140,80,18),(75,25,11.5)):
            b=create_q2(Block(*xyz),self.uid)
            result=occt(verify_q2(b)['polygons'])
            self.assertAlmostEqual(result['volume_mm3'],xyz[0]*xyz[1]*xyz[2])
