import unittest
from audit_next import design,mesh_data,mesh_readback
from catre.display import reencode
from catre.check_document import read_regions
from catre.advanced import verify
from catre.design import Identity

class K61Tests(unittest.TestCase):
    def test_graphics_only(self):
        for name in ('K6A','K6B'):
            data,_=design(name).compile(Identity(1797336803,31103))
            a=read_regions(data)
            for variant in ('fans','compact'):
                raw=reencode(data,variant)
                b=read_regions(raw)
                self.assertEqual([i for i in a if a[i].payload!=b[i].payload],[36])
                self.assertEqual(verify(data)['model'],verify(raw)['model'])
                self.assertEqual(reencode(raw,'original'),data)
                self.assertFalse(mesh_readback(raw)['warnings'])
                self.assertEqual(mesh_data(raw)==mesh_data(data),variant=='fans')
    def test_untouched(self):
        for name in ('K7','K7_22','K8'):
            data,_=design(name).compile(Identity(1797336803,31103))
            self.assertEqual(reencode(data,'fans'),data)
            with self.assertRaises(ValueError):reencode(data,'unknown')
