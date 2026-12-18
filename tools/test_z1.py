"""Regression and adversarial checks for a synthetic R21 circular Pad."""
import random
from struct import pack
import unittest
from catre.product import Identity
from catre.z1 import create_z1,verify_z1,Cylinder,read_regions
from catre.cgm_circle import cylinder_journal
from catre.scope import allocations,read_graph
from catre.spec_stream import parse
from catre.construct import Block


class CylinderTest(unittest.TestCase):
    def setUp(self):
        self.uid=Identity(1800000000,12345)
        self.part=Cylinder(30,40)
        self.data=create_z1(self.part,self.uid)
        self.regions=read_regions(self.data)

    def test_numeric(self):
        rng=random.Random(23)
        dims=[(.01,.01),(1.,1.),(100000.,100000.),(28,20),(10,7),(30,40)]
        dims.extend((rng.uniform(.02,800),rng.uniform(.02,800)) for _ in range(50))
        for r,h in dims:
            out=verify_z1(create_z1(Cylinder(r,h),self.uid))
            self.assertEqual((out['spec_objects'],out['records'],out['cells']),(37,222,33))
            m=out['physical_mm']
            self.assertEqual((m['radius'],m['height']),(r,h))

    def test_forbidden(self):
        for v in [0,-1,.001,True,100001,float('nan'),float('inf')]:
            for args in [(v,40),(30,v)]:
                with self.assertRaises(ValueError):
                    Cylinder(*args)
        with self.assertRaises(ValueError):
            create_z1(Block(1,1,1),self.uid)

    def test_spec(self):
        s=parse(self.regions[16].payload)
        self.assertNotIn('2DLine',s.words)
        self.assertNotIn('ConstraintDYS',s.words)
        self.assertEqual(s.rows[20].kind,'2DCircle')
        self.assertEqual(s.rows[21].kind,'Pad')

    def test_stale(self):
        reg=self.regions[16]
        for part in (Cylinder(31,40),Cylinder(30,42)):
            new=read_regions(create_z1(part,self.uid))[16].payload
            with self.assertRaisesRegex(ValueError,'spec/shape mismatch'):
                verify_z1(self.data[:reg.offset]+new+self.data[reg.offset+len(reg.payload):])

    def test_charts(self):
        reg=self.regions[20]
        frames={f.tag:f for f in allocations(reg.payload)}
        j=cylinder_journal(self.part)
        for label in ('circle','bcap','tcap','mantle'):
            frame=frames[j.ids[label]]
            pos=self.data.index(pack('<d',30.),reg.offset+frame.start,reg.offset+frame.end)
            with self.assertRaises(ValueError):
                verify_z1(self.data[:pos]+pack('<d',28.)+self.data[pos+8:])

    def test_graph(self):
        reg=self.regions[23]
        ss,cc,_=read_graph(reg.payload)
        sketch,pad,_=list(ss.values())[-3:]
        pos=reg.offset+cc[pad.nodes[-1]].offset+16
        with self.assertRaisesRegex(ValueError,'lineage'):
            verify_z1(self.data[:pos]+pack('<I',sketch.nodes[1])+self.data[pos+4:])

    def test_traversal(self):
        reg=self.regions[20]
        frames={f.tag:f for f in allocations(reg.payload)}
        pos=reg.offset+frames[cylinder_journal(self.part).ids['loop0']].end-4
        with self.assertRaises(ValueError):
            verify_z1(self.data[:pos]+b'\xff'+self.data[pos+1:])
