"""K5.6. Verify controls, degenerate inputs, exact equations and coordinated failures."""
from pathlib import Path
from unittest import TestCase
from zipfile import ZipFile
from catre.k5 import parse,read_window,verify_k5,compact,ref,create_k5
from catre.check_document import read_regions
from catre.pocket import Window
from catre.construct import Block
from catre.product import Identity
from catre.centering import relationship
from k56 import generate
from solve_centering import system,eliminate,resize
from mutate_centering import run


class CenterTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.details=generate()
        cls.p=read_regions(cls.raw)[16].payload
        cls.s=parse(cls.p)

    def test_comparison(self):
        with ZipFile(Path(__file__).resolve().parents[2]/'CATIA-K5.5-Skizzentest.zip') as archive:
            old=archive.read('K5_5.CATPart')
        with self.assertRaisesRegex(ValueError,'centering required'):
            verify_k5(old,require_centering=True)
        a,b=map(read_regions,(old,self.raw))
        # The two archived documents carry different timestamps and nonces.
        # Compare byte-identical result streams only under the same identity.
        from catre.display import with_display
        same=with_display(create_k5(read_window(self.p),Identity(1797658400,38411),
                          local_plane=True,shared=True,axis_constraints=True,dimensions=True))
        before=read_regions(same)
        self.assertEqual([k for k in before if before[k].payload!=b[k].payload],[16,39])
        self.assertEqual(before[20].payload,b[20].payload)
        self.assertEqual(verify_k5(old)['face_loops'],verify_k5(self.raw)['face_loops'])
        self.assertEqual(eliminate(system(a[16].payload)[0].values())[0],6)

    def test_profile(self):
        self.assertEqual(self.raw,generate()[0])
        self.assertEqual(self.details['cut_mm'],[60,30,10])
        self.assertEqual(len(self.s.rows),92)
        self.assertEqual([relationship(r,self.s.words) for r in self.s.rows[82:84]],
                         [(53,(59,61,56)),(53,(60,62,56))])
        self.assertEqual(read_window(self.p),Window(Block(140,80,16),Block(60,30,10)))

    def test_independence(self):
        eq,dims,coords=system(self.p)
        self.assertEqual(eliminate(eq.values()),(8,coords))
        for i in eq:
            self.assertEqual(eliminate([v for k,v in eq.items() if k!=i])[0],7)
        bad=list(eq.values())+[eq[83][:-1]+[1]]
        with self.assertRaisesRegex(ValueError,'contradictory'):
            eliminate(bad)
        self.assertEqual(resize(eq,dims,70,36),[-35,-18,35,-18,35,18,-35,18])

    def test_all_center_link_bits(self):
        evidence=run(self.p)
        self.assertEqual(evidence['unexpected'],[])
        self.assertEqual(evidence['rejected'],8*sum(r.link_end-r.link for r in self.s.rows[82:84]))

    def test_consistent_but_wrong(self):
        # Both redundant links point to the same wrong origin, wrong edge or duplicate pair.
        r=self.s.rows[82]
        for triple in [(59,61,18),(59,60,56),(60,62,56),(59,59,56)]:
            v=bytearray(self.p)
            for key in ('elts','blocs'):
                k=ref(self.s.words,key)
                pos=self.p.index(k,r.link+12+53,r.link_end)+len(k)+2
                for j,t in enumerate(triple):v[pos+2*j]=compact(t)[0]
            with self.assertRaises(ValueError):read_window(bytes(v))

    def test_dangling_solver_or_count(self):
        for serial,token,skip in [(54,compact(83)+b'\x80',3),(53,ref(self.s.words,'bloc_children'),0),
                                  (83,ref(self.s.words,'elts'),0),(84,ref(self.s.words,'blocs'),0)]:
            r=self.s.rows[serial-1]
            a,b=(r.link+12,r.link_end) if serial==54 else (r.offset+49,r.end)
            pos=self.p.index(token,a,b)+len(token)+skip
            with self.assertRaises(ValueError):
                read_window(self.p[:pos]+bytes([self.p[pos]^1])+self.p[pos+1:])

    def test_bad_windows(self):
        for size in [(140,10,5),(10,80,3),(30,12,16.1),(40,30,15.999),
                     (10,30,0),(0,1,1),(float('nan'),3,3),(10,float('inf'),4)]:
            with self.subTest(size=size),self.assertRaises(ValueError):generate(size)
        with self.assertRaisesRegex(ValueError,'both dimensions'):
            create_k5(read_window(self.p),Identity(1797658400,38411),local_plane=True,
                      shared=True,axis_constraints=True,centered=True)
