"""Offline R21 tapped Hole controls."""
from dataclasses import replace
import json
import os
from pathlib import Path
from struct import pack
from types import SimpleNamespace as Obj
import unittest

from examples.interop.hole_snapshot import sample
from tools import audit65, k13, k16

STATE = Path(__file__).resolve().parents[1]/'state'


class ThreadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k16.build('base')
        cls.base = k16.check(cls.raw)

    def test_siblings(self):
        samples = json.loads((STATE/'h058.json').read_text())['samples']
        for key,bore in k16.CASES.items():
            with self.subTest(key=key):
                row = k16.check(k16.build(key))
                m = row['metric']
                self.assertEqual(row['bore_mm'],vars(bore))
                self.assertEqual(m['name'],dict(m8='M8',m12='M12').get(key,'M10'))
                self.assertEqual(row['wall']['trim_z'],[0,bore.depth])
                for src in samples.values():
                    self.assertEqual(m['signature'],src['holes'][3]['signature'])

    def test_thread_depth_only(self):
        raw = k16.create(k16.STOCK,k16.CASES['longer_thread'],k16.Identity(1797811200,16001))
        self.assertEqual(k16.check(raw)['metric']['thread_mm'],12)
        a,b = map(k16.read_regions,(self.raw,raw))
        self.assertEqual([i for i in a if a[i].payload!=b[i].payload],[16])
        x,y = self.base['metric']['threading_depth']
        self.assertEqual(self.raw[:x]+pack('<d',12)+self.raw[y:],raw)

    def test_reject_conflicts(self):
        m = self.base['metric']
        e = k16.Experiment(self.raw)
        st = m['markers']['standard']
        start,end = m['sheet']
        pilot = self.raw.index(k16.ref(e.w,'8.376mm'),start,end)
        edits = dict(thread=m['markers']['thread']['span'][1]-2,table=st['span'][0]+1,
                     roster=st['roster'][1]-2,link=st['link'][1]-1,
                     description=m['description'][1]-5,pilot=pilot+1,
                     pitch=e.base+e.nodes[75].payload,nominal=e.base+e.nodes[74].payload,
                     binding=e.base+e.rows[90].link_end-2)
        for key,i in edits.items():
            with self.subTest(key=key):
                bad = bytearray(self.raw)
                bad[i] ^= 3 if key=='thread' else 1
                with self.assertRaises((ValueError,KeyError)):
                    k16.metric(k16.Experiment(bytes(bad)),64)
        self.assertIsNone(k16.metric(k16.Experiment(k13.build('base')),64))

    def test_invalid_inputs(self):
        for changes in (dict(diameter=10),dict(thread_depth=15),dict(depth=25),
                        dict(thread_depth=0),dict(thread_depth=True),dict(thread_depth=float('nan'))):
            with self.assertRaises(ValueError):
                k16.create(k16.STOCK,replace(k16.BASE,**changes),k16.Identity(1797811200,16001))

    def test_attended_mock(self):
        def dim(x):
            return Obj(value=x)
        pad = Obj(name='Pad_Block',first_limit=Obj(dimension=dim(25)))
        hole = Obj(name='Bore_Metric',type=0,bottom_limit=Obj(limit_mode=0,dimension=dim(15)),
                   diameter=dim(8.376),threading_mode=0,thread_depth=dim(12),
                   thread_diameter=dim(10),thread_pitch=dim(1.5),thread_side=0,
                   hole_thread_description=dim('M10'))
        solid = Obj(volume=.000449,get_cog=lambda:[0,0,12])
        part = Obj(is_up_to_date=lambda _:False)
        row = sample(part,pad,hole,solid,'K16','before_update')
        self.assertEqual((row['description'],row['thread_mm'],row['pitch_mm']),('M10',12,1.5))
        hole.threading_mode = 1
        self.assertNotIn('thread_mm',sample(part,pad,hole,solid,'K16','after_reopen'))

    @unittest.skipUnless(os.environ.get('CATRE_DEV48'),'local R21 dev pair')
    def test_source(self):
        self.assertEqual(len(audit65.source(Path(os.environ['CATRE_DEV48']))),2)
