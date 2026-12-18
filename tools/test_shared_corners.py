"""K5.3 structural tests including incorrect topology with a good display cache."""
import unittest
from pathlib import Path
from hashlib import sha256
import json
from audit_next import Identity, read_regions
from audit_sketch_points import measure
from catre.k5 import create_k5, verify_k5, read_window, parse, ref, compact
from catre.construct import Block
from catre.pocket import Window
from catre.display import with_display

ROOT = Path(__file__).resolve().parents[1]


class SharedTests(unittest.TestCase):
    def setUp(self):
        self.uid = Identity(1797401000,38144)
        self.model = Window(Block(140,80,16),Block(60,30,10))

    def build(self, shared=True):
        return with_display(create_k5(self.model,self.uid,local_plane=True,shared=shared))

    def test_control(self):
        old = json.loads((ROOT/'state/h038.json').read_text())['trials']['K5_2']
        b = with_display(create_k5(self.model,Identity(1797341000,38110),local_plane=True))
        self.assertEqual(sha256(b).hexdigest(), old['sha256'])
        with self.assertRaisesRegex(ValueError,'shared pocket required'):
            verify_k5(b,require_shared=True)
        with self.assertRaisesRegex(ValueError,'own plane'):
            create_k5(self.model,self.uid,shared=True)

    def test_change_boundary(self):
        x,y = [read_regions(self.build(s)) for s in (False,True)]
        self.assertEqual(x.keys(),y.keys())
        self.assertEqual([k for k in x if x[k].payload!=y[k].payload],[16,39])
        self.assertEqual(sum(a!=b for a,b in zip(x[39].payload,y[39].payload,strict=True)),2)
        a,b = [parse(z[16].payload) for z in (x,y)]
        for old,new in zip(a.rows[:52],b.rows[:52],strict=True):
            self.assertEqual(x[16].payload[old.offset:old.end],y[16].payload[new.offset:new.end])
            self.assertEqual(old.data,new.data)

    def test_new_sizes(self):
        for depth in (3.25,10,12,16):
            model=Window(Block(146,82,16),Block(56,28,depth))
            raw = with_display(create_k5(model,self.uid,local_plane=True,shared=True))
            self.assertEqual(verify_k5(raw,require_shared=True)['cut_mm'],[56,28,depth])
            p=read_regions(raw)[16].payload
            self.assertEqual(read_window(p),model)
            q=measure(p)
            self.assertEqual([q[k]['unique'] for k in (15,53)],[8,4])
            self.assertEqual([q[k]['corner_signatures'] for k in (15,53)],[4,0])
            self.assertTrue(q[53]['cycle_in_order'])

    def test_corrupt_links(self):
        raw = self.build()
        r = read_regions(raw)[16]
        s = parse(r.payload)
        for serial,field,old,new in [(62,'EndPoint',75,76),(59,'StartPoint',75,78),
                                      (63,'ThickThin1',79,81),(81,'MAvalue',67,70)]:
            row=s.rows[serial-1]
            key=ref(s.words,field)
            where=r.payload.index(key+compact(old),row.link,row.link_end)+len(key)+r.offset
            malformed=raw[:where]+compact(new)+raw[where+len(compact(old)):]
            with self.assertRaises(ValueError):
                verify_k5(malformed,require_shared=True)
