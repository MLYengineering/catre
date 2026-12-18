"""Plan, readback and mutation tests. No proprietary runtime required."""
from pathlib import Path
import json
import random
from dataclasses import replace
import unittest
from catre.design import Design,Sketch,Operation,Identity
from catre.lineage import history,confirmed,ordered
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.scope import read_graph

ROOT=Path(__file__).resolve().parents[1]
SK=(Sketch('outline','rectangle',(140,80)),Sketch('bore','circle',(15,)))
BASE=Operation('base','Pad','outline',None,16)
POCKET=Operation('recess','Pocket','bore','base.ResultOUT',12)
UID=Identity(1800000000,12345)


class TestDesign(unittest.TestCase):
    def test_graph(self):
        plan=Design(SK,[POCKET,BASE])
        self.assertEqual(plan.operations,(BASE,POCKET))
        self.assertEqual(plan.affected('outline'),['base','recess'])
        self.assertEqual(plan.affected('recess'),['recess'])
        self.assertEqual(Design.from_dict(json.loads(json.dumps(plan.as_dict()))).operations,plan.operations)
        with self.assertRaises(ValueError):
            plan.affected('wrong')

    def test_bad_graph(self):
        for ops in ([BASE,replace(POCKET,previous=None)],
                    [BASE,replace(POCKET,previous='missing')],
                    [BASE,replace(POCKET,previous=POCKET.output)],
                    [BASE,POCKET,replace(POCKET,name='branch')],
                    [BASE,replace(POCKET,name='base')],
                    [BASE,replace(POCKET,sketch='unknown')],
                    [BASE,replace(POCKET,length=-1)]):
            with self.assertRaises(ValueError):
                Design(SK,ops)

    def test_roundtrip(self):
        for name in ('Z1','Q2','K1','K2'):
            d=Design.from_dict(json.loads((ROOT/'examples/graph'/f'{name}.json').read_text()))
            buf,m=d.compile(UID)
            self.assertEqual(m['backend'],name)
            self.assertEqual(len(m['history']),len(d.operations))
            self.assertEqual(buf,d.compile(UID)[0])

    def test_chain_order(self):
        buf,_=Design(SK,[BASE,POCKET]).compile(UID)
        r=read_regions(buf)
        a,b=confirmed(r[16].payload,r[23].payload)
        self.assertEqual(ordered([b,a]),[a,b])
        for bad in ([a,a],[b],[a,replace(b,result=a.result)],[replace(a,prior=b.result),b]):
            with self.assertRaises(ValueError):
                ordered(bad)

    def test_mutated_serial(self):
        buf,_=Design(SK,[BASE,POCKET]).compile(UID)
        r=read_regions(buf)
        data,graph=r[16].payload,r[23].payload
        a,b=confirmed(data,graph)
        start=data.index(b'\xfd\x9a',*b.links)
        broken=data[:start+1]+b'\x9b'+data[start+2:]
        steps,_=history(broken,graph)
        self.assertFalse(steps[-1].serial_ok)
        self.assertTrue(steps[-1].scope_ok)
        with self.assertRaises(ValueError):
            confirmed(broken,graph)

    def test_changed_scope(self):
        buf,_=Design(SK,[BASE,POCKET]).compile(UID)
        r=read_regions(buf)
        data,g=r[16].payload,r[23].payload
        ss,_,_=read_graph(g)
        last=list(ss.values())[-1]
        pos=last.offset+10+32+4*len(last.nodes)+4
        bad=g[:pos]+last.inputs[0].to_bytes(4,'little')+g[pos+4:]
        steps,_=history(data,bad)
        self.assertTrue(steps[-1].serial_ok)
        self.assertFalse(steps[-1].scope_ok)

    def test_three_planned(self):
        third=Operation('other','Pocket','offset',POCKET.output,10)
        plan=Design(SK+(Sketch('offset','circle',(3,),30,0),),[third,POCKET,BASE])
        self.assertEqual(plan.affected('bore'),['recess','other'])
        self.assertEqual(plan.compile(UID)[1]['backend'],'K4')

    def test_step_transition(self):
        for depth,backend,n,chi in [(12,'K2',9,2),(16,'K1',8,0),(8,'K2',9,2)]:
            plan=Design(SK,[BASE,replace(POCKET,length=depth)])
            buf,report=plan.compile(UID)
            checks=verify_k1(buf,blind=backend=='K2')
            self.assertEqual((checks['topology']['faces'],checks['topology']['euler']),(n,chi))
            with self.assertRaises(ValueError):
                verify_k1(buf,blind=backend!='K2')
        for depth in (16.1,15.999):
            with self.assertRaises(ValueError):
                Design(SK,[BASE,replace(POCKET,length=depth)]).compile(UID)

    def test_blind_sizes(self):
        rng=random.Random(26)
        for _ in range(32):
            h=rng.uniform(1,100)
            dims=(rng.uniform(34,400),rng.uniform(34,400))
            plan=Design([replace(SK[0],dimensions=dims),SK[1]],
                        [replace(BASE,length=h),replace(POCKET,length=rng.uniform(.05,h-.05))])
            self.assertEqual(plan.compile(UID)[1]['backend'],'K2')

    def test_reference(self):
        try:
            import cadquery as cq
            from audit_k1 import audit
            import tempfile
        except ImportError:
            self.skipTest('requires CadQuery and catpart-parser')
        with tempfile.TemporaryDirectory() as td:
            for depth in (16,12):
                design=Design(SK,[BASE,replace(POCKET,length=depth)])
                path=Path(td)/('K1.CATPart' if depth==16 else 'K2.CATPart')
                path.write_bytes(design.compile(UID)[0])
                info=audit(path,path.with_suffix('.step'),blind=depth!=16)
                ref=design.reference()
                for key in ('occt','step_readback'):
                    self.assertAlmostEqual(ref.Volume(),info[key]['volume_mm3'],places=5)
                    self.assertAlmostEqual(ref.Area(),info[key]['area_mm2'],places=5)
                saved=cq.importers.importStep(str(path.with_suffix('.step'))).val()
                self.assertAlmostEqual(ref.cut(saved).Volume()+saved.cut(ref).Volume(),0,places=5)

    def test_published_graphs(self):
        import hashlib
        reports=json.loads((ROOT/'state/graph_examples.json').read_text())
        for label in ('Q2','Z1','K1','K2'):
            record=reports[label]
            design=Design.from_dict(json.loads((ROOT/f'examples/graph/{label}.json').read_text()))
            buf,m=design.compile(Identity(**record['identity']))
            self.assertEqual(hashlib.sha256(buf).hexdigest(),record['sha256'])
            self.assertEqual(json.loads(json.dumps(m['history'])),record['history'])

    def test_neutral_third_operation(self):
        try:
            import cadquery
        except ImportError:
            self.skipTest('requires CadQuery')
        import math
        plan=Design.from_dict(json.loads((ROOT/'examples/graph/three.json').read_text()))
        self.assertAlmostEqual(plan.reference().Volume(),140*80*16-math.pi*(15**2*12+3**2*10))
        self.assertEqual(plan.compile(UID)[1]['backend'],'K4')
