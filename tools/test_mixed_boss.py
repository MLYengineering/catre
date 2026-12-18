"""K6/K7 ordering, topology and failure cases."""
from dataclasses import replace
import unittest
from audit_next import design,mesh_data,mesh_readback,solid_from_tools,delta
from catre.design import Design,Identity
from catre.check_document import read_regions
from catre.advanced import verify,read_spec
from catre.scope import read_graph
from catre.spec_stream import parse,ref
from catre.foundation import compact
from catre.construct import scalar

uid=Identity(1800000000,12346)
def build(label):
    return design(label).compile(uid)[0]

class AdvancedTest(unittest.TestCase):
    def test_orders(self):
        a,b=[build(label) for label in ('K6A','K6B')]
        self.assertNotEqual(a,b)
        self.assertEqual(mesh_data(a),mesh_data(b))
        x,v=solid_from_tools(a)
        y,w=solid_from_tools(b)
        self.assertNotAlmostEqual(v[1],w[1])
        self.assertAlmostEqual(delta(x,y),0,places=6)
        self.assertEqual(mesh_readback(b)['triangles'],228)

    def test_shift(self):
        d=design('K7')
        a,b=d.operations
        for z in (4,16,22,32,55.25):
            changed=Design(d.sketches.values(),[replace(a,length=z),b])
            raw,m=changed.compile(uid)
            self.assertEqual(m['backend'],'K7')
            mesh=mesh_readback(raw)
            self.assertEqual(mesh['bounds']['max'][2],z+10)
            self.assertAlmostEqual(mesh['volume_mm3'],140*80*z+18000)
            self.assertEqual(verify(raw)['model'].base.height,z)
            self.assertEqual(changed.affected('base'),['base','boss'])

    def test_boss_size(self):
        d=design('K7')
        for x,y,z in [(75,22,8),(120,60,14),(20,30,30)]:
            plan=Design([d.sketches['outline'],replace(d.sketches['inner'],dimensions=(x,y))],
                        [d.operations[0],replace(d.operations[1],length=z)])
            raw,_=plan.compile(uid)
            self.assertAlmostEqual(mesh_readback(raw)['volume_mm3'],140*80*16+x*y*z)

    def test_mixed_shift(self):
        for x,y,r in [(50,-10,8),(-48,4,11),(0,28,8)]:
            parts=[]
            for name in ['K6A','K6B']:
                d=design(name)
                s=[replace(a,x=x,y=y,dimensions=(r,)) if a.name=='round' else a for a in d.sketches.values()]
                parts.append(mesh_data(Design(s,d.operations).compile(uid)[0]))
            self.assertEqual(*parts)

    def test_attachment(self):
        d=design('K7')
        for s in ('XY','unknown.top','base.bottom'):
            with self.assertRaises(ValueError):
                Design([d.sketches['outline'],replace(d.sketches['inner'],support=s)],d.operations).compile(uid)

    def test_refused(self):
        d=design('K6B')
        for x in (0,40,60):
            with self.assertRaises(ValueError):
                Design([replace(s,x=x) if s.shape=='circle' else s for s in d.sketches.values()],d.operations).compile(uid)
        for k in (1,2):
            with self.assertRaises(ValueError):
                Design(d.sketches.values(),[replace(t,length=12) if i==k else t for i,t in enumerate(d.operations)]).compile(uid)

    def test_fsur_corruption(self):
        p=read_regions(build('K7'))[16].payload
        spec=parse(p)
        for i,old,new in [(93,b'2(E,2)',b'2(E,1)'),(91,bytes.fromhex('d4b8e8c01c37')+compact(47),
            bytes.fromhex('d4b8e8c01c37')+compact(54)),(55,scalar(16),scalar(22))]:
            r=spec.rows[i-1]
            n=p.index(old,r.offset,r.end)
            with self.assertRaises(ValueError):read_spec(p[:n]+new+p[n+len(old):])
        key=ref(spec.words,'GenerElts')
        n=p.index(key,spec.rows[54].link,spec.rows[54].link_end)+len(key)
        with self.assertRaises(ValueError):read_spec(p[:n]+compact(92)+p[n+len(compact(91)):])

    def test_stale(self):
        a=build('K7')
        b=build('K7_22')
        for i in [16,20,36]:
            origin=read_regions(a)[i]
            alt=read_regions(b)[i].payload
            self.assertEqual(len(origin.payload),len(alt))
            with self.assertRaises(ValueError):
                verify(a[:origin.offset]+alt+a[origin.offset+len(alt):])
