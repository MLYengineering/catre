"""Noninteractive checks for H-044. Never send fillet experiments to a viewer."""
from pathlib import Path
from unittest import TestCase
from struct import pack
from zipfile import ZipFile
from catre.check_document import read_regions
from catre.spec_stream import parse,ref
from catre.sections import end_of
from catre.k5 import read_window,verify_k5
from catre.pocket import read_plate,make_spec,Plate
from catre.radius import parse_radius
from catre.construct import Block
from catre.product import Identity
from catre.fillet import Round
from catre.k1 import create_k1
from catre.display import with_display
from solve_centering import system,eliminate
from k57 import build as dual
from k59 import build as radial


class DualTests(TestCase):
    def test_base_and_pocket(self):
        uid=Identity(1797668400,38511)
        raw,meta=dual((140,80,16),(60,30,10),uid)
        self.assertEqual(verify_k5(raw,require_centered_base=True)['spec_objects'],94)
        p=read_regions(raw)[16].payload
        for sk in (15,55):
            eq,_,coords=system(p,sk)
            self.assertEqual(eliminate(eq.values()),(8,coords))
        with ZipFile(Path(__file__).resolve().parents[2]/'CATIA-K5.6-Skizzentest.zip') as archive:
            old=archive.read('K5_6.CATPart')
        with self.assertRaisesRegex(ValueError,'centered base required'):
            verify_k5(old,require_centered_base=True)
        self.assertEqual(verify_k5(old)['face_loops'],verify_k5(raw)['face_loops'])

    def test_wrong_base_size(self):
        raw,_=dual((160,80,16),(70,36,12),Identity(1797668400,38511))
        p=read_regions(raw)[16].payload
        r=parse(p).rows[46]
        pos=p.index(pack('<d',160),r.offset,r.end)
        with self.assertRaises(ValueError):read_window(p[:pos]+pack('<d',140)+p[pos+8:])


class RadiusTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid=Identity(1797670000,39700)
        cls.raw,_=radial(15,10,cls.uid)
        cls.p=read_regions(cls.raw)[16].payload
        cls.s=parse(cls.p)

    def test_control(self):
        old=with_display(create_k1(Plate(Block(140,80,16),15,10),self.uid),variant='curved')
        a,b=map(read_regions,(old,self.raw))
        self.assertEqual([k for k in a if a[k].payload!=b[k].payload],[16,39])
        self.assertEqual(read_plate(self.p,blind=True).radius,15)

    def test_wrong_parameter_headers(self):
        for r in self.s.rows[-4:]:
            pos=end_of(self.p,r.offset+7,r.end,6)-1
            with self.assertRaisesRegex(ValueError,'object type mismatch'):
                read_plate(self.p[:pos]+bytes([self.p[pos]-1])+self.p[pos+1:],blind=True)

    def test_stale(self):
        info=parse_radius(self.p,{r.serial:r for r in self.s.rows},self.s.words,77)
        a,b=info['value_span']
        for x in (18,0,float('nan')):
            with self.assertRaises(ValueError):
                read_plate(self.p[:a+1]+pack('<d',x)+self.p[b:],blind=True)

    def test_references(self):
        for serial,skip in [(59,17),(76,9),(77,9),(78,14),(79,14)]:
            pos=self.s.rows[serial-1].link+skip
            with self.assertRaises(ValueError):
                read_plate(self.p[:pos]+bytes([self.p[pos]^1])+self.p[pos+1:],blind=True)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            make_spec(Plate(Block(140,80,16),15,10,x=5),identity=self.uid.sketch,radial=True)
        for args in [(0,10),(40,3),(15,17),(15,0),(float('nan'),10)]:
            with self.assertRaises(ValueError):radial(*args,self.uid)


class FilletTrialTests(TestCase):
    def test_both_changes_required_by_model(self):
        from radial_trial import experiment,strict,inspect_edges
        part=Round(Block(140,80,16),'-X+Y',5)
        for a,b in [(False,False),(False,True),(True,False),(True,True)]:
            data=experiment(part,Identity(1797669600,39600),straight=a,arc=b)
            edges=inspect_edges(read_regions(data)[20].payload)
            if a and b:strict(edges,part)
            else:
                with self.assertRaises(ValueError):strict(edges,part)
