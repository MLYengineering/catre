"""Protect the three-operation graph, each version of a face, and both depth parameters."""
from dataclasses import replace
from pathlib import Path
import tempfile,unittest,random,json,math
from struct import pack
from catre.design import Design,Operation,Sketch,Identity
from catre.k4 import verify_k4,read_pair
from catre.k1 import journal
from catre.scope import read_graph,allocations
from catre.check_document import read_regions
from catre.spec_stream import parse
from catre.graph import decode

UID=Identity(1800000000,12345)
ROOT=Path(__file__).resolve().parents[1]
def plan(depths=(12,16),centers=((30,-10),(-30,10)),reverse=False,radii=(15,10)):
    labels=['a','b']
    sk=[Sketch('plate','rectangle',(140,80))]
    for label,center,r in zip(labels,centers,radii):
        sk.append(Sketch(label,'circle',(r,),*center))
    ops=[Operation('pad','Pad','plate',None,16)]
    for i in ([1,0] if reverse else [0,1]):
        ops.append(Operation('cut'+labels[i],'Pocket',labels[i],ops[-1].output,depths[i]))
    return Design(sk,ops[::-1])

class TestK4(unittest.TestCase):
    def setUp(self):
        self.raw,self.meta=plan().compile(UID)
        self.regions=read_regions(self.raw)

    def test_histories(self):
        rng=random.Random(28)
        for i in range(48):
            centers=((rng.uniform(22,44),rng.uniform(-15,15)),
                     (rng.uniform(-44,-22),rng.uniform(-15,15)))
            depths=[16 if i&(1<<k) else rng.uniform(2,14) for k in (0,1)]
            d=plan(depths,centers,bool(i&4),(rng.uniform(3,18),rng.uniform(4,17)))
            buf,r=d.compile(UID)
            self.assertEqual(r['backend'],'K4')
            self.assertEqual([o['decoded']['prior'] for o in r['history']],[None,26,61])
            self.assertEqual([o['decoded']['result'] for o in r['history']],[26,61,84])
            t=verify_k4(buf)['stages'][-1]['topology']
            self.assertEqual((t['faces'],t['loops'],t['euler']),(12-depths.count(16),14,2-2*depths.count(16)))

    def test_two_profiles(self):
        self.assertEqual(plan().affected('a'),['cuta','cutb'])
        self.assertEqual(plan().affected('b'),['cutb'])
        for name in ('three','K4'):
            d=Design.from_dict(json.loads((ROOT/'examples/graph'/f'{name}.json').read_text()))
            self.assertEqual(d.compile(UID)[1]['backend'],'K4')
        self.assertEqual(d.compile(UID)[0],self.raw)

    def test_illegal(self):
        for other in ((0,0),(25,0),(25.001,0),(60,0),(0,30)):
            with self.assertRaises(ValueError):
                plan(centers=((0,0),other)).compile(UID)
        for depth in (16.1,15.999):
            with self.assertRaises(ValueError):plan((12,depth)).compile(UID)
        d=plan()
        with self.assertRaises(ValueError):
            Design([*d.sketches.values(),Sketch('c','circle',(2,),0,25)],
                   [*d.operations,Operation('cutc','Pocket','c','cutb.ResultOUT',4)]).compile(UID)
        with self.assertRaises(ValueError):
            Design(d.sketches.values(),[*d.operations[:2],replace(d.operations[2],kind='Pad')]).compile(UID)

    def test_spec_mutation(self):
        r=self.regions[16]
        s=parse(r.payload)
        for serial,old,new in [(83,pack('<I',UID.line_id+83),pack('<I',UID.line_id+49)),
                               (78,pack('<I',UID.line_id-16),pack('<I',UID.line_id+18)),
                               (87,pack('<d',16.),pack('<d',8.)),
                               (82,pack('<d',-30.),pack('<d',-32.))]:
            row=s.rows[serial-1]
            pos=r.offset+r.payload.index(old,row.offset,row.end)
            with self.assertRaises(ValueError):
                verify_k4(self.raw[:pos]+new+self.raw[pos+len(old):])
        row=s.rows[82]
        pos=r.offset+r.payload.index(b'\xfd\xbd',row.link,row.link_end)+1
        with self.assertRaises(ValueError):
            verify_k4(self.raw[:pos]+bytes([154])+self.raw[pos+1:])

    def test_stale_second_result(self):
        buf,_=plan((12,8)).compile(UID)
        r=self.regions[16]
        other=read_regions(buf)[16].payload
        self.assertEqual(len(r.payload),len(other))
        with self.assertRaises(ValueError):
            verify_k4(self.raw[:r.offset]+other+self.raw[r.offset+len(other):])

    def test_ancestry(self):
        g=self.regions[23]
        scopes,cells,_=read_graph(g.payload)
        by={s.feature:s for s in scopes.values()}
        self.assertEqual(by[83].inputs,(by[61].serial,by[76].serial))
        self.assertEqual(cells[by[84].nodes[0]].parents,(by[61].nodes[0],))
        self.assertEqual(cells[by[84].nodes[1]].parents,(by[26].nodes[0],))
        pos=g.offset+cells[by[84].nodes[0]].offset+16
        with self.assertRaisesRegex(ValueError,'lineage'):
            verify_k4(self.raw[:pos]+pack('<I',by[26].nodes[1])+self.raw[pos+4:])

    def test_orientation(self):
        cgm=self.regions[20]
        frames={f.tag:f for f in allocations(cgm.payload)}
        j=journal(plan().native_model()[1])
        for name in ('result_shell','cut2_result_shell'):
            pos=cgm.offset+frames[j.ids[name]].end-4
            mutated=self.raw[:pos]+bytes([self.raw[pos]^16])+self.raw[pos+1:]
            with self.assertRaisesRegex(ValueError,'direction'):verify_k4(mutated)

    def test_rebuild_order_and_depth(self):
        try:
            import cadquery as cq
            from audit_k4 import audit
        except ImportError:
            self.skipTest('requires CadQuery and catpart-parser')
        with tempfile.TemporaryDirectory() as td:
            def solid(d,i):
                path=Path(td)/f'{i}.CATPart'
                path.write_bytes(d.compile(UID)[0])
                step=path.with_suffix('.step')
                report=audit(path,step)
                self.assertTrue(report['roundtrip'])
                actual=cq.importers.importStep(str(step)).val()
                other=d.reference()
                self.assertAlmostEqual(actual.cut(other).Volume()+other.cut(actual).Volume(),0,places=5)
                return actual
            a=solid(plan(),1)
            b=solid(plan(reverse=True),2)
            self.assertAlmostEqual(a.cut(b).Volume()+b.cut(a).Volume(),0,places=5)
            c=solid(plan((12,8)),3)
            self.assertAlmostEqual(c.Volume()-a.Volume(),800*math.pi,places=5)
            self.assertAlmostEqual(c.cut(a).Volume(),800*math.pi,places=5)
            self.assertAlmostEqual(a.cut(c).Volume(),0,places=5)
            for x in (a,c):
                self.assertFalse(x.Solids()[0].isInside((30,-10,11)))
                self.assertTrue(x.Solids()[0].isInside((30,-10,13)))
            solid(plan((16,16)),4)
            solid(plan((16,8)),5)
