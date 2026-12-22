"""K20. Synthetic R21 offset edits, sign preservation and negative controls."""
from itertools import product
import json
from unittest import TestCase

from catre.construct import Block
from catre.pocket import Plate
from catre.product import Identity
from catre.through63 import Through
from tools import audit78,k19,k20,regen66
from tools.mixed55 import Experiment


class OffsetTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k20.build('base')
        cls.source = json.loads(audit78.SOURCE.read_text())
        cls.identity = Identity(1797811200,19001)

    def test_graph_and_file(self):
        for case,key,mm,driver in [('move',118,50,'column'),('move_y',120,20,'row')]:
            with self.subTest(case=case):
                edited = k20.drive(self.raw,key,mm)
                new,r = regen66.checked(self.source,self.identity,{driver:-mm})
                self.assertEqual(r['affected'],['PositionedThrough'])
                self.assertEqual(r['backend'],'K20')
                self.assertEqual(edited,new)
                self.assertEqual(new,k20.build(case))
                self.assertEqual(k20.drive(new,key,55 if key==118 else 25),self.raw)

    def test_equal_axes_and_identity(self):
        plate = Plate(Block(180,100,25),15,10)
        ident = Identity(1797811201,25734,line_id=8000)
        for sx,sy in product((-1,1),repeat=2):
            def build(x,y):
                return k20.create(plate,Through(sx*x,sy*y,10),ident,positioned=True)
            with self.subTest(sx=sx,sy=sy):
                raw = build(35,35)
                self.assertEqual(k20.drive(raw,118,35),raw)
                self.assertEqual(k20.drive(raw,118,30.125),build(30.125,35))
                self.assertEqual(k20.drive(raw,120,23.75),build(35,23.75))

    def test_height_commutes(self):
        def height(raw,mm):
            return k19.edit_height(raw,mm,positioned=True)
        changed = k20.drive(height(self.raw,30),120,20)
        self.assertEqual(changed,height(k20.build('move_y'),30))
        self.assertEqual(height(k20.drive(changed,120,25),25),self.raw)

    def test_distinct_grammars(self):
        with self.assertRaises(ValueError):
            k19.check(self.raw)
        with self.assertRaises(ValueError):
            k20.check(k19.build('base'))
        old = json.loads(audit78.SOURCE.with_name('k19.json').read_text())
        with self.assertRaises(ValueError):
            regen66.verify(self.raw,regen66.checked(old,self.identity)[1]['features'])
        self.assertEqual([o for _,o,*_ in audit78.ordinals(Experiment(self.raw))],list(range(1,12)))

    def test_graph_rejects_ambiguous_xy(self):
        last = self.source['features'][-1]
        for rule in ({'x':'column'},{'position':[]},{'position':last['position'][:1]},
                     {'position':last['position']*2}):
            with self.subTest(rule=rule),self.assertRaises(ValueError):
                bad = dict(self.source,features=self.source['features'][:-1]+[dict(last,**rule)])
                regen66.checked(bad,self.identity)
        for changes in (dict(column=0),dict(row=.001),dict(column=20,row=0),dict(row=46)):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                regen66.checked(self.source,self.identity,changes)

    def test_no_crossing_or_collision(self):
        for invalid in [True,0,-1,.009,float('nan'),float('inf'),86]:
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                k20.drive(self.raw,118,invalid)
        for key in [118.0,True,117,79,119,93]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                k20.drive(self.raw,key,40)
        near = k20.drive(self.raw,118,12)
        with self.assertRaisesRegex(ValueError,'intersecting'):
            k20.drive(near,120,16)

    def test_reject_swaps_and_stale(self):
        report = audit78.controls()
        self.assertEqual(len(report),12)
        for key in ('axes_and_children','duplicate_axis'):
            self.assertTrue(report[key]['magnitudes_match'])
            self.assertEqual(report[key]['reader'],'ordered position axes')
        for k,r in report.items():
            self.assertTrue(r['graph'] and r['reader'],k)
