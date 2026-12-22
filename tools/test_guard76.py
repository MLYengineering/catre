"""Ensure CLI and regeneration reject the same inconsistent states."""
from unittest import TestCase
from pathlib import Path
from examples.interop.k19_modes import observe
from dataclasses import replace

from catre.product import Identity
from catre.regenerate import synthesize
from tools import audit76,k13,k14,k15,k16,k18,regen66
from tools.mixed55 import Experiment


class GuardTests(TestCase):
    def test_unchanged_display(self):
        report = audit76.audit()
        tests = [t for row in report.values() for t in row['tests'].values()]
        self.assertEqual(len(tests),31)
        for trial in tests:
            self.assertTrue(trial['reader'] and trial['graph'],trial)

    def test_independent_mode_scan(self):
        for m in (k13,k14,k15,k16,k18):
            raw = m.build('base')
            self.assertEqual(observe(raw)['members'],Experiment(raw).fields(3)['_FtrList'])
        legacy = Path(__file__).resolve().parents[1]/'examples/native/K5_9.CATPart'
        raw = legacy.read_bytes()
        modes = observe(raw)
        self.assertEqual(modes['members'],[15,25,53,60])
        self.assertEqual(Experiment(raw).fields(3)['_FtrList'],[15,25,60,53])
        a,b = modes['span']
        data = raw[a:b]
        for bad in (data[:-1],data*2,data[:2],data[:16]+bytes(4)+data[20:]):
            with self.assertRaises(ValueError):
                observe(bad)

    def test_full_plan(self):
        raw = k13.build('base')
        plan = [dict(kind='Pad',**vars(k13.STOCK)),dict(kind='Blind',**vars(k13.BASE))]
        for invalid in [plan+[plan[1]]*2, plan+[plan[1]], [plan[0],dict(plan[1],kind='unknown')]]:
            with self.assertRaises(ValueError):
                regen66.verify(raw,invalid)
            with self.assertRaises(ValueError):
                synthesize(invalid,Identity(1797811200,19))

    def test_zero_and_relocated_ids(self):
        identity = Identity(1797811200,19200,line_id=7000)
        for m in (k13,k14,k15,k16,k18):
            def build(x):
                if m==k14:
                    return m.create(k14.Block(140,80,16),k14.Through(x,13,14),identity)
                if m==k18:
                    return m.create(k18.Block(180,100,25),k18.Blind(x,25,10,12),
                                    k18.Through(-30,-25,10),identity)
                return m.create(m.STOCK,replace(m.BASE,x=x),identity)
            with self.subTest(module=m.__name__):
                a = build(-0.0)
                self.assertEqual(a,build(0.0))
                self.assertEqual(Experiment(a).nodes[21].ident,7000)
                self.assertEqual(m.check(a)['native'],'untested')
