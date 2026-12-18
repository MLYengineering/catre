"""K3 cross-stream checks, including offsets invisible to scalar mass properties."""
import json,math,random,tempfile,unittest
from struct import pack
from pathlib import Path
from catre.design import Design,Sketch,Operation,Identity
from catre.k1 import journal
from catre.check_k1 import verify_k1
from catre.check_document import read_regions
from catre.spec_stream import parse
from catre.scope import allocations

UID=Identity(1800000000,12345)
def plan(x,y,depth=12):
    return Design([Sketch('outline','rectangle',(140,80)),Sketch('circle','circle',(15,),x,y)],
                  [Operation('base','Pad','outline',None,16),
                   Operation('p','Pocket','circle','base.ResultOUT',depth)])

class TestOffset(unittest.TestCase):
    def test_offsets(self):
        rnd=random.Random(27)
        cases=[(1,0),(0,1),(-1,0),(0,-1),(30,-10),(-30,10)]
        cases.extend((rnd.uniform(-54,54),rnd.uniform(-24,24)) for i in range(26))
        for x,y in cases:
            for depth in (12,16):
                raw,m=plan(x,y,depth).compile(UID)
                self.assertEqual(m['backend'],'K3')
                checks=verify_k1(raw,blind=depth==12)
                self.assertEqual(checks['center_mm'],[x,y])
                self.assertEqual(checks['topology']['faces'],9 if depth==12 else 8)
                self.assertEqual(len(raw),(52282 if depth==12 else 52300)+8*((x!=0)+(y!=0)))

    def test_reject(self):
        for x,y in ((55,0),(0,-25),(-56,0),(210,0),(float('nan'),0),(True,0)):
            with self.assertRaises(ValueError):
                plan(x,y).compile(UID)

    def test_stale_spec(self):
        raw,_=plan(30,-10).compile(UID)
        reg=read_regions(raw)[16]
        row=parse(reg.payload).rows[58]
        pos=reg.offset+reg.payload.index(pack('<d',30.),row.offset,row.end)
        with self.assertRaisesRegex(ValueError,'center mismatch'):
            verify_k1(raw[:pos]+pack('<d',-30.)+raw[pos+8:],blind=True)

    def test_stale_geometry(self):
        design=plan(30,-10)
        raw,_=design.compile(UID)
        reg=read_regions(raw)[20]
        ids=journal(design.native_model()[1]).ids
        frames={f.tag:f for f in allocations(reg.payload)}
        for key in ('cut_circle','cut_mantle','cut_bcap','cut_tcap'):
            f=frames[ids[key]]
            pos=reg.offset+reg.payload.index(pack('<d',-10.),f.start,f.end)
            with self.assertRaises(ValueError):
                verify_k1(raw[:pos]+pack('<d',10.)+raw[pos+8:],blind=True)

    def test_boolean_control(self):
        try:
            import cadquery as cq
            from audit_k1 import audit
        except ImportError:
            self.skipTest('requires CadQuery and catpart-parser')
        with tempfile.TemporaryDirectory() as td:
            for depth in (12,16):
                d=plan(30,-10,depth)
                p=Path(td)/f'test{depth}.CATPart'
                p.write_bytes(d.compile(UID)[0])
                step=p.with_suffix('.step')
                audit(p,step,blind=depth==12)
                saved=cq.importers.importStep(str(step)).val()
                accurate=d.reference()
                wrong=plan(-30,-10,depth).reference()
                self.assertAlmostEqual(saved.Volume(),wrong.Volume(),places=5)
                self.assertAlmostEqual(saved.cut(accurate).Volume()+accurate.cut(saved).Volume(),0,places=5)
                self.assertAlmostEqual(saved.cut(wrong).Volume()+wrong.cut(saved).Volume(),
                                       2*math.pi*15**2*depth,places=5)
                solid=saved.Solids()[0]
                self.assertFalse(solid.isInside((30,-10,6)))
                self.assertTrue(solid.isInside((0,0,6)))
                self.assertTrue(solid.isInside((-30,-10,6)))
