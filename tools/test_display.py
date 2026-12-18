"""Regression cases for the opt-in display path. No access to external CAD files."""
import unittest
from catre.display import with_display
from catre.k5 import verify_k5
from catre.check_document import read_regions
from test_k5 import plan,UID

class DisplayTest(unittest.TestCase):
    def setUp(self):
        self.base=plan().compile(UID)[0]
        self.buf=with_display(self.base)

    def test_isolated_change(self):
        old=read_regions(self.base)
        new=read_regions(self.buf)
        self.assertEqual(len(new),40)
        self.assertEqual(len(read_regions(new[36].payload)),12)
        for i in [*range(8,35),35,36,37,38]:
            self.assertEqual(old[i].payload,new[i+3 if i>=35 else i].payload)
        self.assertFalse(verify_k5(self.base)['display_cache'])
        self.assertTrue(verify_k5(self.buf)['display_cache'])

    def test_second_insertion_refused(self):
        with self.assertRaises(ValueError):with_display(self.buf)

    def test_stale_geometry_rejected(self):
        p=read_regions(self.buf)[36]
        alt=with_display(plan(62).compile(UID)[0])
        other=read_regions(alt)[36].payload
        self.assertEqual(len(p.payload),len(other))
        bad=self.buf[:p.offset]+other+self.buf[p.offset+len(other):]
        with self.assertRaisesRegex(ValueError,'display cache'):verify_k5(bad)

    def test_corruption(self):
        p=read_regions(self.buf)[36]
        for offset in [0,12,370,700,1400,len(p.payload)-1]:
            i=p.offset+offset
            bad=self.buf[:i]+bytes([self.buf[i]^1])+self.buf[i+1:]
            with self.assertRaises(ValueError):verify_k5(bad)

    def test_external_rectangle(self):
        from audit_display import mesh_readback,status
        self.assertEqual(status(self.base),'missing-geometry-store')
        for u,v,h in [(60,30,10),(60,30,16),(90,20,10),(90,20,16),(23,60,8)]:
            data=with_display(plan(u,v,h).compile(UID)[0])
            m=mesh_readback(data)
            self.assertFalse(m['warnings'])
            self.assertEqual(m['boundary_edges'],0)
            self.assertEqual(m['faces'],11-int(h==16))
            self.assertAlmostEqual(m['volume_mm3'],140*80*16-u*v*h)
            self.assertAlmostEqual(m['area_mm2'],2*(140*80+220*16+(u+v)*h-u*v*int(h==16)))

    def test_complete_series(self):
        from audit_display import generate,CODES,mesh_readback
        for code in CODES:
            _,data,d=generate(code)
            m=mesh_readback(data)
            self.assertLess(abs(m['volume_mm3']/d.reference().Volume()-1),.003)
            self.assertTrue(m['closed'] and m['oriented'] and m['manifold'])
            if code!='K4':self.assertFalse(m['warnings'])
