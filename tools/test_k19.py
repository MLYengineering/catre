"""K19. File-only edits, whole-chain checks, and offline negative controls."""
from collections import Counter
from dataclasses import replace
from importlib.util import find_spec
import json
from math import cos,pi
import os
from pathlib import Path
from unittest import TestCase,skipUnless

from catre.check_document import read_regions
from catre.construct import Block
from catre.pocket import Plate
from catre.product import Identity
from catre.through63 import Through
from tools import audit75,k19,regen66

ROOT = Path(__file__).resolve().parents[1]
DEV = os.environ.get('CATRE_DEV48')


class MixedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k19.build('base')
        cls.identity = Identity(1797811200,19001)
        cls.source = json.loads((ROOT/'examples/regeneration/k19.json').read_text())

    def test_graph(self):
        for case,(h,d,z,x,y,v) in k19.CASES.items():
            with self.subTest(case=case):
                edit = dict(height=h,pocket_diameter=d,pocket_depth=z,left=90+x,row=y,hole_diameter=v)
                raw,r = regen66.checked(self.source,self.identity,edit)
                self.assertEqual(raw,k19.create(Plate(Block(180,100,h),d/2,z),Through(x,y,v),self.identity))
                self.assertEqual(r['backend'],'K19')
                if case=='base':
                    self.assertEqual(raw,self.raw)
                if case=='thicker':
                    self.assertEqual(r['affected'],['Pad','Pocket','Through'])
                    self.assertEqual(raw,k19.edit_height(self.raw,30))
                if case=='move':
                    self.assertEqual(r['affected'],['Through'])
                if case=='deeper':
                    self.assertEqual(r['affected'],['Pocket','Through'])

    def test_graph_and_topology(self):
        report = k19.check(self.raw)
        pocket,hole = report['pocket'],report['hole']
        self.assertEqual((pocket['result'],hole['prior'],hole['result']),(63,63,94))
        self.assertEqual(hole['carried'],[50,51,52,53,82,83,84])
        self.assertEqual([p['old'] for p in hole['replacements']],[48,86])
        self.assertEqual([s['euler'] for s in report['topology']],[2,0])

    def test_height_roundtrip(self):
        for case,(old,*_) in k19.CASES.items():
            with self.subTest(case=case):
                raw = k19.build(case)
                self.assertEqual(k19.edit_height(raw,old),raw)
                new = k19.edit_height(raw,30.35)
                self.assertEqual(k19.edit_height(new,old),raw)
                a,b = map(read_regions,(raw,new))
                self.assertEqual([i for i in a if a[i].payload!=b[i].payload],[16,20,36])
                fields = k19.height_fields(raw)
                self.assertEqual(Counter(row[1] for row in fields.values()),
                                 dict(height=32,half=12,negative_half=11,bounds=3))

    def test_decoy_and_relocation(self):
        # The old height also appears in the position and stock width.
        p = Plate(Block(25,160,25),7,8)
        hole = Through(0,-25,10)
        identity = replace(self.identity,line_id=8192)
        b = k19.create(p,hole,identity)
        new = k19.edit_height(b,27)
        self.assertEqual(new,k19.create(Plate(Block(25,160,27),7,8),hole,identity))
        self.assertEqual(k19.edit_height(new,25),b)

    def test_invalid_inputs(self):
        for h in (True,0,10,9,float('nan'),float('inf')):
            with self.subTest(h=h),self.assertRaises(ValueError):
                k19.edit_height(self.raw,h)
        for changes in ({'left':90,'row':0},{'left':110,'row':0},{'pocket_depth':25},
                        {'left':4},{'pocket_diameter':0}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                regen66.checked(self.source,self.identity,changes)

    def test_in_memory_controls(self):
        rejected = audit75.controls(self.raw)
        self.assertEqual(len(rejected),9)
        self.assertEqual(rejected['entry_parent']['reason'],'cap lineage')
        self.assertEqual(rejected['limit_init']['reason'],'end limit predecessor')
        self.assertEqual(len(audit75.revisions(self.raw,k19.edit_height(self.raw,30))),6)

    @skipUnless(DEV,'local R21 development inputs')
    def test_native_mode_projection(self):
        from tools.roster48 import DEV as sources
        for digest,*_ in sources[2:]:
            b = (Path(DEV)/digest).read_bytes()
            self.assertTrue(audit75.mode_evidence(b)['mode_equal'])
        rec = audit75.mode_evidence(self.raw)
        self.assertEqual((rec['by_member'],rec['by_count']),(7,6))

    @skipUnless(find_spec('cadquery'),'OCCT via CadQuery')
    def test_sewn_solids(self):
        from tools.audit74 import reconstruction
        for h in (11,30):
            solids = reconstruction(k19.edit_height(self.raw,h))
            self.assertEqual([len(s.Faces()) for s in solids],[6,9,11])
            self.assertAlmostEqual(solids[-1].Volume(),18000*h-pi*(2250+25*h),places=6)

    @skipUnless(find_spec('catpart'),'catpart-parser')
    def test_rim_tolerance(self):
        from catpart.geometry.export import export_mesh_with_faces
        for r,v,x in [(50,10,0),(15,100,80)]:
            p = Plate(Block(300,160,25),r,10)
            through = Through(80,-0.0,v)
            raw = k19.create(p,through,self.identity)
            self.assertEqual(raw,k19.create(p,Through(80,0.,v),self.identity))
            _,points,_,_ = export_mesh_with_faces(raw)
            large = [i for i,j,z in points if z==0 and abs((i-x)**2+j*j-2500)<.01]
            self.assertEqual(len(large),52)
            self.assertLessEqual(50*(1-cos(pi/len(large))),.1)
