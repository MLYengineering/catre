"""K5.5 local graph, mutations and compatibility."""
from hashlib import sha256
from pathlib import Path
import json
from struct import pack
import unittest

from audit_dimensions import measurements
from audit_next import Identity
from catre.check_document import read_regions
from catre.construct import Block
from catre.display import with_display
from catre.k5 import create_k5,verify_k5,read_window,parse,ref,compact
from catre.pocket import Window


class DimensionTests(unittest.TestCase):
    model=Window(Block(140,80,16),Block(60,30,10))
    uid=Identity(1797486000,38211)

    def build(self,measured=True):
        return with_display(create_k5(self.model,self.uid,local_plane=True,
                                      shared=True,axis_constraints=True,dimensions=measured))

    def test_control(self):
        prev=self.build(False)
        evidence=json.loads((Path(__file__).resolve().parents[1]/'state/h041.json').read_text())
        self.assertEqual(sha256(prev).hexdigest(),evidence['trials']['K5_4']['sha256'])
        with self.assertRaisesRegex(ValueError,'dimensions required'):
            verify_k5(prev,require_dimensions=True)
        a,b=map(read_regions,(prev,self.build()))
        self.assertEqual([k for k in a if a[k].payload!=b[k].payload],[16,39])

    def test_legacy_ninety(self):
        raw=create_k5(self.model,self.uid,local_plane=True)
        self.assertEqual(verify_k5(raw)['spec_objects'],90)
        with self.assertRaisesRegex(ValueError,'dimensions required'):
            verify_k5(raw,require_dimensions=True)
        with self.assertRaisesRegex(ValueError,'axis constraints'):
            create_k5(self.model,self.uid,dimensions=True,shared=True,local_plane=True)

    def test_shapes(self):
        for x,y,z in [(60,30,10),(47.25,28.125,7.125),(35,35,16)]:
            self.model=Window(Block(140,80,16),Block(x,y,z))
            raw=self.build()
            self.assertEqual(verify_k5(raw,require_shared=True,require_local_plane=True,
                                       require_axes=True,require_dimensions=True)['cut_mm'],[x,y,z])
            p=read_regions(raw)[16].payload
            self.assertEqual([(t['line'],t['mm']) for t in measurements(p)],[(59,x),(60,y)])

    def test_stale_specification(self):
        p=read_regions(self.build())[16].payload
        for t in measurements(p):
            lo,hi=t['value_bytes']
            for v in (t['mm']+1,float('nan')):
                with self.assertRaisesRegex(ValueError,'dimension disagreement'):
                    read_window(p[:lo]+pack('<d',v)+p[hi:])

    def test_corrupt_references(self):
        p=read_regions(self.build())[16].payload
        s=parse(p)
        for num,key,off,value in [(84,'ftype',30,33),(84,'blocs',2,compact(60)[0]),
                (86,'father',0,compact(59)[0]),(86,'values',3,83),
                (84,'values',5,0),(54,'Constraints',37,85)]:
            row=s.rows[num-1]
            pos=p.index(ref(s.words,key),row.link+12,row.link_end)+len(ref(s.words,key))+off
            self.assertLess(pos,row.link_end)
            self.assertNotEqual(p[pos],value)
            with self.assertRaises(ValueError):
                read_window(p[:pos]+bytes([value])+p[pos+1:])
