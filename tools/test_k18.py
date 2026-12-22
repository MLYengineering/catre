"""K18 offline generation, per-cell ancestry, counterexamples and paired R21 saves."""
from dataclasses import replace
import json
import os
from pathlib import Path
from unittest import TestCase,skipUnless

from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.k18 import Blind,Through,Block,create
from catre.product import Identity
from catre.regenerate import dimensions
from tools import audit71,k18,lineage70,regen66,reorder72
from tools.mixed55 import Experiment

ROOT = Path(__file__).resolve().parents[1]
DEV = os.environ.get('CATRE_DEV48')


class PairTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = k18.build('base')
        cls.report = k18.check(cls.base)
        cls.source = json.loads((ROOT/'examples/regeneration/k18.json').read_text())
        cls.ident = Identity(1797811200,18001)

    def test_graph(self):
        a,b = self.report['lineage']['stages']
        self.assertEqual((a['result'],b['prior'],b['result']),(65,65,102))
        self.assertEqual(a['faces'][0]['role'],'floor')
        self.assertEqual(sorted(set(b['carried']) & set(self.report['lineage']['surviving'])),
                         [107,108,109])
        self.assertEqual([v['old'] for v in b['replacements']],[48,111])
        self.assertEqual([v['faces'] for v in self.report['topology']],[9,11])
        self.assertEqual([v['euler'] for v in self.report['topology']],[2,0])

    def test_rebuilds(self):
        for case,(h,x,z,d,u,v) in k18.CASES.items():
            with self.subTest(case=case):
                edit = dict(height=h,left_first=x+90,depth=z,first_diameter=d,
                            left_second=u+90,second_diameter=v)
                raw,report = regen66.checked(self.source,self.ident,edit)
                self.assertEqual(raw,create(Block(180,100,h),Blind(x,-25,d,z),
                                            Through(u,-25,v),self.ident))
                self.assertEqual(report['backend'],'K18')
                if case=='base':
                    self.assertEqual(raw,self.base)
                if case=='move_second':
                    self.assertEqual(report['affected'],['Through'])
                if case=='move_first':
                    self.assertEqual(report['affected'],['Blind','Through'])

    def test_first_move_preserves_second(self):
        moved,_ = regen66.checked(self.source,self.ident,{'left_first':30})
        a,b = map(Experiment,(self.base,moved))
        self.assertNotEqual(a.value(59)[0],b.value(59)[0])
        for i in range(90,125):
            lo,hi = a.rows[i].offset,a.rows[i].end
            self.assertEqual(a.s[lo:hi],b.s[lo:hi])
            self.assertEqual(a.rows[i].data,b.rows[i].data)
        old,new = [objects(read_regions(raw)[20].payload) for raw in (self.base,moved)]
        # Every record across the second support, section and cutter.
        s,_,_ = k18.read_graph(read_regions(self.base)[23].payload)
        start = s[118].body
        stop = self.report['lineage']['stages'][1]['replacements'][1]['added_loop']
        self.assertTrue(start<stop)
        self.assertEqual({i:r for i,r in old.items() if start<=i<stop},
                         {i:r for i,r in new.items() if start<=i<stop})
        with self.assertRaisesRegex(ValueError,'stale K18'):
            regen66.verify(self.base,dimensions(self.source,{'left_first':30})[1])

    def test_invalid_cut_pairs(self):
        for edit in ({'left_second':25},{'left_second':35},{'left_second':34},
                     {'depth':25},{'depth':30},{'left_first':4},{'second_diameter':0}):
            with self.subTest(edit=edit),self.assertRaises(ValueError):
                regen66.checked(self.source,self.ident,edit)
        with self.assertRaises(ValueError):
            create(Block(180,100,25),Through(-65,-25,10),Blind(-30,-25,10,12),self.ident)

    def test_relocated_identity(self):
        raw = create(Block(180,100,25),Blind(-65,-25,10,12),Through(-30,-25,10),
                     replace(self.ident,line_id=8192))
        self.assertEqual(lineage70.trace(raw),self.report['lineage'])
        self.assertEqual(Experiment(raw).nodes[101].refs['ResultIN'],8192+141)

    def test_crossed_parent_links(self):
        self.assertEqual(set(lineage70.controls(self.base,self.report['lineage'])),
                         {'prior_wall','skipped_trim','floor_to_wall'})

    def test_stale_geometry(self):
        raw,_ = regen66.checked(self.source,self.ident,{'left_first':30})
        r = read_regions(self.base)[16]
        replacement = read_regions(raw)[16].payload
        self.assertEqual(len(replacement),len(r.payload))
        mixed = self.base[:r.offset]+replacement+self.base[r.offset+len(r.payload):]
        with self.assertRaisesRegex(ValueError,'wall dimensions'):
            lineage70.trace(mixed)

    @skipUnless(DEV,'local R21 development inputs')
    def test_reference(self):
        for item in audit71.reference(Path(DEV)).values():
            self.assertEqual((item['scopes'],item['cells']),(32,103))
            self.assertEqual(item['visibility_difference'],[166])
        for item in lineage70.audit(Path(DEV)).values():
            self.assertEqual(len(item['stages']),5)
            self.assertEqual(len(item['surviving']),17)
            self.assertEqual(len(item['controls']),3)
            self.assertEqual(item['rejected_floors'],[[64,228],[136,182],[182,136],[228,64]])

    @skipUnless(DEV,'local R21 development inputs')
    def test_old_to_updated(self):
        report = reorder72.audit(Path(DEV))
        self.assertEqual([r['owned'] for r in report['holes']],[33,31,42,35,33])
        for row in report['holes']:
            self.assertEqual(row['matched'],[row['owned']]*2)
            self.assertEqual(len(row['controls']),2)
