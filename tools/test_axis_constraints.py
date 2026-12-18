"""K5.4. Exercise link identities independently of the appearance data."""
import json
import unittest
from hashlib import sha256
from pathlib import Path
from audit_axis_constraints import assignments
from audit_next import Identity
from audit_sketch_points import measure
from catre.k5 import create_k5, verify_k5, read_window, parse, ref, compact
from catre.pocket import Window
from catre.construct import Block
from catre.display import with_display
from catre.check_document import read_regions


class AxisTests(unittest.TestCase):
    def setUp(self):
        self.model = Window(Block(140,80,16),Block(60,30,10))
        self.uid = Identity(1797401000,38144)

    def build(self,axes=True):
        return with_display(create_k5(self.model,self.uid,local_plane=True,
                                      shared=True,axis_constraints=axes))

    def test_control(self):
        raw = self.build(False)
        previous = json.loads((Path(__file__).resolve().parents[1]/'state/h040.json').read_text())
        self.assertEqual(sha256(raw).hexdigest(),previous['trials']['K5_3']['sha256'])
        with self.assertRaisesRegex(ValueError,'axis constraints required'):
            verify_k5(raw,require_axes=True)
        with self.assertRaisesRegex(ValueError,'shared points'):
            create_k5(self.model,self.uid,local_plane=True,axis_constraints=True)

    def test_change_boundary(self):
        before,after = (read_regions(self.build(flag)) for flag in (False,True))
        self.assertEqual([k for k in before if before[k].payload!=after[k].payload],[16,39])
        a,b = [parse(z[16].payload) for z in (before,after)]
        for old,new in zip(a.rows[:52],b.rows[:52],strict=True):
            self.assertEqual(before[16].payload[old.offset:old.end],after[16].payload[new.offset:new.end])
            self.assertEqual(old.data,new.data)

    def test_table(self):
        raw = self.build()
        verify_k5(raw,require_axes=True)
        p=read_regions(raw)[16].payload
        self.assertEqual(read_window(p),self.model)
        relations=assignments(p)
        self.assertEqual([(r['kind'],r['line'],r['axis']) for r in relations],
                         [(49,59,57),(49,61,57),(50,60,58),(50,62,58)])
        self.assertEqual(measure(p)[53]['corner_signatures'],0)
        self.assertTrue(measure(p)[53]['cycle_in_order'])

    def test_other_dimensions(self):
        for depth in (3.125,11,18):
            self.model=Window(Block(144,90,18),Block(51,23,depth))
            raw=self.build()
            self.assertEqual(verify_k5(raw,require_axes=True)['cut_mm'],[51,23,depth])
            self.assertEqual(read_window(read_regions(raw)[16].payload),self.model)

    def test_wrong_links(self):
        raw=self.build()
        p=read_regions(raw)[16].payload
        s=parse(p)
        def change(num,key,skip,value):
            r=s.rows[num-1]
            pos=p.index(ref(s.words,key),r.link+12,r.link_end)+len(ref(s.words,key))+skip
            self.assertNotEqual(p[pos],value)
            with self.assertRaises(ValueError):
                read_window(p[:pos]+bytes([value])+p[pos+1:])
        change(79,'ftype',30,50)
        change(79,'father',0,compact(15)[0])
        change(80,'blocs',4,compact(58)[0])
        change(81,'elts',2,compact(59)[0])
        change(54,'Constraints',2,compact(78)[0])
        change(53,'bloc_children',2,compact(62)[0])
