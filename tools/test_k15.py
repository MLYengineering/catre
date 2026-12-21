"""One R21 counterbore. No CAD workstation, network or original files required."""
from dataclasses import replace
import json
from math import pi
import os
from pathlib import Path
from types import SimpleNamespace as Obj
import unittest

from catre.product import Identity
from examples.interop.hole_snapshot import sample
from examples.interop.k15_caa import fixture
from tools import audit64,k13,k14,k15,replay64

STATE = Path(__file__).resolve().parents[1]/'state'


class CounterboreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k15.build('base')
        cls.base = k15.check(cls.raw)

    def test_siblings(self):
        sources = json.loads((STATE/'h058.json').read_text())['samples']
        for case,b in k15.CASES.items():
            with self.subTest(case=case):
                row = k15.check(k15.build(case))
                self.assertEqual(row['bore_mm'],vars(b))
                for src in sources.values():
                    self.assertEqual(row['signature'],src['holes'][2]['signature'])
                t = row['topology']
                self.assertEqual(len(set(t['result_faces'])),12)
                self.assertEqual(len(row['section']['spans']),12)
                self.assertEqual(len(t['section_edges']),4)
                self.assertEqual([w['trim_z'] for w in row['walls']],
                                 [[0,b.head_depth],[b.head_depth,b.depth]])
                self.assertEqual(t['shoulder_center'],[b.x,b.y,b.head_depth])
                self.assertEqual(t['bottom_center'],[b.x,b.y,b.depth])
                if case=='deeper_head':
                    self.assertAlmostEqual(self.base['analytic_mm3']-row['analytic_mm3'],112*pi)

    def test_controls(self):
        rejected = audit64.controls(self.raw)
        self.assertEqual(len(rejected),9)
        self.assertEqual(rejected['ancestor']['reason'],'face ancestry')
        self.assertEqual(rejected['binding']['reason'],'parameter binding mismatch')
        self.assertEqual(rejected['solid']['reason'],'stored bore depth')

    def test_boundary_and_nonfinite(self):
        for changes in (dict(head_depth=0),dict(head_depth=15),dict(depth=25),
                        dict(head_diameter=10),dict(head_diameter=9),dict(diameter=True),
                        dict(head_depth=float('nan')),dict(head_diameter=float('inf')),
                        dict(y=41),dict(x=-81)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                k15.create(k15.STOCK,replace(k15.BASE,**changes),Identity(1797811200,15099))

    def test_other_layouts(self):
        for module in (k13,k14):
            with self.assertRaises(ValueError):
                k15.check(module.build('base'))
            with self.assertRaises(ValueError):
                module.check(self.raw)

    def test_comparison_graph(self):
        feature,faces,links = fixture(self.base)
        self.assertEqual(feature['native_hole']['head'],dict(kind='counterbore',diameter_mm=18,depth_mm=5))
        self.assertEqual(len(faces),6)
        t = self.base['topology']
        adjacent = {int(r['source_entity_id']) for r in links if int(r['target_entity_id'])==t['shoulder']}
        self.assertEqual(adjacent,set(t['body_faces']+t['head_faces']))

    def test_snapshot(self):
        hole = Obj(name='Bore_Counterbored',type=2,threading_mode=1,diameter=Obj(value=10),
                   head_diameter=Obj(value=18),head_depth=Obj(value=7),get_origin=lambda:(5,-25,0),
                   bottom_limit=Obj(limit_mode=0,dimension=Obj(value=15)))
        args = (Obj(is_up_to_date=lambda h:True), Obj(name='Pad_Block',
                first_limit=Obj(dimension=Obj(value=25))),hole,
                Obj(volume=.00044759,get_cog=lambda:(0,0,12.5)),'K15','after_edit')
        r = sample(*args)
        self.assertEqual((r['head_diameter_mm'],r['head_depth_mm'],r['depth_mm']),(18,7,15))
        hole.type = 0
        with self.assertRaises(ValueError):
            sample(*args)

    @unittest.skipUnless(os.getenv('CATRE_DEV48'),'supply the CAAclean pair')
    def test_replay(self):
        actual = replay64.audit(Path(os.environ['CATRE_DEV48']))
        self.assertEqual(actual,json.loads((STATE/'h064_replay.json').read_text()))
        self.assertEqual([(v['program_matches'],v['link_matches']) for v in actual.values()],
                         [(44,45),(46,46)])
