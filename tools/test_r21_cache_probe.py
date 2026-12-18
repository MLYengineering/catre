import unittest
from audit_next import design,Identity
from audit_curved_display import candidate
from catre.display import with_display,reencode,validate_cache
from catre.check_document import read_regions
from r21_cache_probe import read

class CacheTests(unittest.TestCase):
    def make(self,name):
        b,_=design(name).compile(Identity(1797339700,38105))
        if len(read_regions(b))==37:b=with_display(b)
        return b

    def test_new_variant(self):
        for name in ['K1','K6A','K6B','K8']:
            with self.subTest(name=name):
                b=self.make(name)
                c=reencode(b,'curved')
                self.assertEqual(candidate(b),c)
                self.assertTrue(validate_cache(c,read_regions(c)))
                self.assertEqual(reencode(c,'original'),b)
                self.assertGreater(read(c)['mesh_volume_mm3'],0)

    def test_bad_cache(self):
        b=reencode(self.make('K8'),'curved')
        r=read(b)
        broken=bytearray(b)
        broken[r['point_to_facet_span'][1]-1]=255
        with self.assertRaises(ValueError):read(broken)
        with self.assertRaises(ValueError):validate_cache(bytes(broken),read_regions(bytes(broken)))
        with self.assertRaises(ValueError):read(b[:-1])

    def test_no_curves(self):
        with self.assertRaises(ValueError):reencode(self.make('K7'),'curved')
