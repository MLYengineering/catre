"""K1 regression and negative checks using synthetic inputs only."""
from pathlib import Path
import math
import random
from struct import pack
import tempfile
import unittest
from catre.k1 import create_k1,Plate,journal
from catre.construct import Block
from catre.product import Identity
from catre.check_k1 import verify_k1
from catre.scope import read_graph,allocations
from catre.check_document import read_regions
from catre.spec_stream import parse


class TestK1(unittest.TestCase):
    def setUp(self):
        self.uid=Identity(1800000000,12345)
        self.part=Plate(Block(140,80,16),15)
        self.data=create_k1(self.part,self.uid)
        self.regions=read_regions(self.data)

    def test_sizes(self):
        rng=random.Random(24)
        for i in range(32):
            w,d,h=[rng.uniform(1,600) for _ in range(3)]
            r=min(w,d)*rng.uniform(.05,.4)
            m=verify_k1(create_k1(Plate(Block(w,d,h),r),self.uid))
            self.assertEqual(m['dimensions_mm'],[w,d,h,2*r])
            self.assertEqual(m['topology'],dict(vertices=12,edges=18,faces=8,loops=10,euler=0))

    def test_open_perimeter(self):
        for r in [40,40.5,-1,0,float('nan'),True]:
            with self.assertRaises(ValueError):
                Plate(self.part.base,r)

    def test_depth(self):
        reg=self.regions[16]
        e=parse(reg.payload).rows[63]
        pos=reg.offset+reg.payload.index(pack('<d',16),e.offset,e.end)
        with self.assertRaisesRegex(ValueError,'pocket depth'):
            verify_k1(self.data[:pos]+pack('<d',12)+self.data[pos+8:])

    def test_history(self):
        reg=self.regions[16]
        e=parse(reg.payload).rows[59]
        pos=reg.offset+reg.payload.index(pack('<I',self.uid.line_id+49),e.offset,e.end)
        with self.assertRaisesRegex(ValueError,'ResultIN'):
            verify_k1(self.data[:pos]+pack('<I',self.uid.line_id+48)+self.data[pos+4:])

    def test_stale_radius(self):
        reg=self.regions[16]
        data=create_k1(Plate(self.part.base,16),self.uid)
        spec=read_regions(data)[16].payload
        with self.assertRaisesRegex(ValueError,'tool dimensions'):
            verify_k1(self.data[:reg.offset]+spec+self.data[reg.offset+len(spec):])

    def test_trim_and_orientation(self):
        reg=self.regions[20]
        frames={f.tag:f for f in allocations(reg.payload)}
        j=journal(self.part)
        for name,offset,value in [('tinner',3,63),('binner',3,63),('result_shell',4,1)]:
            pos=reg.offset+frames[j.ids[name]].end-offset
            with self.assertRaises(ValueError):
                verify_k1(self.data[:pos]+bytes([value])+self.data[pos+1:])

    def test_link(self):
        reg=self.regions[23]
        ss,cc,_=read_graph(reg.payload)
        last=list(ss.values())[-1]
        pos=reg.offset+cc[last.nodes[0]].offset+16
        with self.assertRaisesRegex(ValueError,'ancestry'):
            verify_k1(self.data[:pos]+pack('<I',48)+self.data[pos+4:])

    def test_occ(self):
        try:
            from audit_k1 import audit
            import cadquery
        except ImportError:
            self.skipTest('requires CadQuery and catpart-parser')
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'K1.CATPart'
            out.write_bytes(self.data)
            results=audit(out,Path(td)/'K1.step')
            for k in ('occt','step_readback'):
                v=results[k]
                self.assertEqual(v['faces'].count('CYLINDER'),2)
                self.assertEqual(v['material_checks'],25)
                self.assertAlmostEqual(v['volume_mm3'],16*(140*80-225*math.pi),places=5)
