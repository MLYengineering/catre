"""K8 regression tests. No viewer or CATIA automation."""
from dataclasses import replace
from math import pi,sin
import unittest
from struct import pack
from audit_next import design,mesh_readback
from catre.design import Design,Identity
from catre.fillet import verify
from catre.fillet_spec import CORNERS
from catre.scope import allocations
from catre.check_document import read_regions
from catre.spec_stream import parse,ref
from catre.edge_ref import radius

a=Identity(1797336803,31103)
def generate(corner='+X+Y',r=5,base=(140,80,16)):
    d=design('K8')
    return Design([replace(d.sketches['outline'],dimensions=base[:2])],
        [replace(d.operations[0],length=base[2]),replace(d.operations[1],radius=r,corner=corner)])

class K8Tests(unittest.TestCase):
    def test_positions(self):
        for corner in CORNERS:
            for r in (1.5,5,10,19.5):
                d=generate(corner,r)
                buf,info=d.compile(a)
                m=mesh_readback(buf)
                self.assertTrue(m['closed'] and m['oriented'] and m['manifold'] and not m['warnings'])
                self.assertEqual(m['triangles'],108)
                self.assertAlmostEqual(m['volume_mm3'],16*(140*80-r*r*(1-12*sin(pi/48))),delta=.003)
                result=verify(buf)
                self.assertEqual(result['center'],tuple((1 if ch=='+' else -1)*(dim-r)
                    for ch,dim in zip(corner[::2],(70,40))))
                self.assertEqual(info['history'][1]['decoded']['layout'],'contextual')

    def test_dimensions(self):
        for block in [(71,46,15),(220,90,7.5),(104.25,58.5,15.25)]:
            d=generate('-X-Y',4.25,block)
            self.assertEqual(verify(d.compile(a)[0])['model'].base.height,block[2])
    def test_rebuild(self):
        d=design('K8')
        self.assertEqual(d.affected('base'),['base','round_edge'])
        self.assertEqual(d.affected('round_edge'),['round_edge'])
        self.assertEqual(d.compile(a),Design.from_dict(d.as_dict()).compile(a))
        self.assertNotEqual(d.compile(a)[0],design('K8_R10').compile(a)[0])
    def test_invalid(self):
        for r in (0,-1,40,90,True,float('inf'),float('nan')):
            with self.assertRaises(ValueError):generate(r=r)
        for corner in ('top','+Y+X','X','+X+Z',None):
            with self.assertRaises(ValueError):generate(corner)
    def test_wrong_parameter(self):
        raw=design('K8').compile(a)[0]
        p=read_regions(raw)[16]
        s=parse(p.payload)
        val,(start,end)=radius(p.payload,s.rows[55],s.words)
        self.assertEqual(val,5)
        with self.assertRaises(ValueError):
            verify(raw[:p.offset+start]+pack('<d',10.)+raw[p.offset+end:])
    def test_wrong_name(self):
        raw=design('K8').compile(a)[0]
        self.assertEqual(raw.count(b'2(E,0(E,3))'),1)
        with self.assertRaises(ValueError):verify(raw.replace(b'2(E,0(E,3))',b'2(E,0(E,4))'))
    def test_wrong_scope(self):
        raw=design('K8').compile(a)[0]
        p=read_regions(raw)[16]
        s=parse(p.payload)
        key=b'\xfe'+ref(s.words,'CurrentResolveScopeInfo')+bytes.fromhex('d4b8e8c01c37')
        k=p.offset+p.payload.index(key,s.rows[57].offset,s.rows[57].end)+len(key)
        self.assertEqual(raw[k],129+54)
        with self.assertRaises(ValueError):verify(raw[:k]+bytes([raw[k]-1])+raw[k+1:])
    def test_wrong_surface(self):
        raw=design('K8').compile(a)[0]
        c=read_regions(raw)[20]
        f,=[v for v in allocations(c.payload) if v.kind==55]
        k=c.offset+f.end-24
        self.assertEqual(raw[k:k+8],pack('<d',5))
        with self.assertRaises(ValueError):verify(raw[:k]+pack('<d',10)+raw[k+8:])
    def test_stale(self):
        raw=design('K8').compile(a)[0]
        alt=design('K8_R10').compile(a)[0]
        for k in (16,20,36):
            target=read_regions(raw)[k]
            source=read_regions(alt)[k]
            self.assertEqual(len(source.payload),len(target.payload))
            p=target.offset
            with self.assertRaises(ValueError):verify(raw[:p]+source.payload+raw[p+len(target.payload):])
