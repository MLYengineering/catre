"""Roundtrip checks of rectangular saw-through and blind pockets on an XY plate."""
import json,random,tempfile,unittest
from pathlib import Path
from struct import pack
from catre.design import Design,Sketch,Operation,Identity
from catre.check_document import read_regions
from catre.k5 import verify_k5,read_window
from catre.cgm_check import check_solid
from catre.k1 import journal
from catre.scope import read_graph,allocations
from catre.spec_stream import parse
from catre.graph import decode

UID=Identity(1800000000,12345)
ROOT=Path(__file__).resolve().parents[1]

def plan(width=60,length=30,depth=10,*,base=(140,80,16),x=0,y=0):
    return Design([Sketch('outline','rectangle',base[:2]),Sketch('window','rectangle',(width,length),x,y)],
                  [Operation('cut','Pocket','window','base.ResultOUT',depth),
                   Operation('base','Pad','outline',None,base[2])])

class TestK5(unittest.TestCase):
    def setUp(self):
        self.raw,self.meta=plan().compile(UID)
        self.regions=read_regions(self.raw)

    def test_graph(self):
        d=Design.from_dict(json.loads((ROOT/'examples/graph/K5.json').read_text()))
        self.assertEqual(self.raw,d.compile(UID)[0])
        self.assertEqual(d.affected('window'),['cut'])
        self.assertEqual(d.affected('base'),['base','cut'])
        self.assertEqual([(t['decoded']['sketch'],t['decoded']['result']) for t in self.meta['history']],
                         [(15,26),(53,64)])

    def test_both_depths(self):
        rng=random.Random(29)
        for _ in range(32):
            a,b,h=[rng.uniform(10,300) for i in range(3)]
            u,v=a*rng.uniform(.15,.95),b*rng.uniform(.15,.95)
            for z in [h,h*rng.uniform(.1,.9)]:
                raw,_=plan(u,v,z,base=(a,b,h)).compile(UID)
                checks=verify_k5(raw)
                self.assertEqual(checks['cut_mm'],[u,v,z])
                self.assertEqual(checks['topology'],dict(vertices=16,edges=24,loops=12,
                                  faces=10 if z==h else 11,euler=0 if z==h else 2))

    def test_same_tool_as_pad(self):
        # A Q2 prism of the same dimensions must equal the volume K5 removes.
        q2=Design([Sketch('profile','rectangle',(60,30))],[Operation('pad','Pad','profile',None,10)])
        reg=read_regions(q2.compile(UID)[0])
        def polygons(rs,feature):
            ss=read_graph(rs[23].payload)[0]
            return check_solid(rs[20].payload,next(v.body for v in ss.values() if v.feature==feature))
        self.assertEqual(polygons(reg,26),polygons(self.regions,63))

    def test_refused(self):
        for args in [dict(width=140),dict(length=80),dict(width=145),dict(depth=16.01),
                     dict(depth=15.999),dict(x=1),dict(y=-1)]:
            with self.assertRaises(ValueError):plan(**args).compile(UID)
        d=plan()
        with self.assertRaises(ValueError):
            Design([*d.sketches.values(),Sketch('c','circle',(3,),45,0)],
                   [*d.operations,Operation('more','Pocket','c','cut.ResultOUT',7)]).compile(UID)

    def test_stale_spec(self):
        base=self.regions[16]
        for other in (plan(62),plan(90,20),plan(depth=14),plan(depth=16)):
            alt=read_regions(other.compile(UID)[0])[16].payload
            self.assertEqual(len(base.payload),len(alt))
            with self.assertRaises(ValueError):
                verify_k5(self.raw[:base.offset]+alt+self.raw[base.offset+len(alt):])

    def test_links(self):
        reg=self.regions[16]
        s=parse(reg.payload)
        for sn,old,new in [(63,pack('<I',UID.line_id+49),pack('<I',UID.line_id+99)),
                           (55,pack('<I',UID.line_id-16),pack('<I',UID.line_id-14)),
                           (75,pack('<d',-30),pack('<d',-29))]:
            r=s.rows[sn-1]
            pos=reg.offset+reg.payload.index(old,r.offset,r.end)
            with self.assertRaises(ValueError):
                verify_k5(self.raw[:pos]+new+self.raw[pos+len(old):])
        r=s.rows[62]
        pos=reg.offset+reg.payload.index(b'\xfd\x9a',r.link,r.link_end)+1
        with self.assertRaises(ValueError):verify_k5(self.raw[:pos]+b'\x9b'+self.raw[pos+1:])

    def test_inner_orientation_and_ancestry(self):
        reg=self.regions[20]
        frames={f.tag:f for f in allocations(reg.payload)}
        j=journal(plan().native_model()[1])
        for name,offset,bit in [('binner',4,5),('result_shell',4,16)]:
            pos=reg.offset+frames[j.ids[name]].end-offset
            with self.assertRaises(ValueError):
                verify_k5(self.raw[:pos]+bytes([self.raw[pos]^bit])+self.raw[pos+1:])
        g=self.regions[23]
        ss,cc,_=read_graph(g.payload)
        by={s.feature:s for s in ss.values()}
        pos=g.offset+cc[by[64].nodes[0]].offset+16
        with self.assertRaisesRegex(ValueError,'lineage'):
            verify_k5(self.raw[:pos]+pack('<I',by[26].nodes[0])+self.raw[pos+4:])

    def test_solid_difference(self):
        try:
            import cadquery as cq
            from audit_k5 import audit
        except ImportError:
            self.skipTest('requires CadQuery and catpart-parser')
        with tempfile.TemporaryDirectory() as td:
            def actual(d,k):
                p=Path(td)/f'{k}.CATPart'
                p.write_bytes(d.compile(UID)[0])
                step=p.with_suffix('.step')
                report=audit(p,step)
                self.assertTrue(report['roundtrip'])
                shape=cq.importers.importStep(str(step)).val()
                other=d.reference()
                self.assertAlmostEqual(shape.cut(other).Volume()+other.cut(shape).Volume(),0,places=5)
                return shape
            a=actual(plan(),1)
            b=actual(plan(depth=16),2)
            self.assertAlmostEqual(a.cut(b).Volume(),10800,places=5)
            self.assertAlmostEqual(b.cut(a).Volume(),0,places=5)
            c=actual(plan(90,20),3)
            self.assertAlmostEqual(c.Volume(),a.Volume(),places=5)
            self.assertAlmostEqual(c.cut(a).Volume()+a.cut(c).Volume(),12000,places=5)
