import unittest
from dataclasses import replace
from catre.display import with_display
from catre.k5 import create_k5,verify_k5
from audit_next import design,Identity,read_regions,mesh_data

class PlaneTests(unittest.TestCase):
    def test_isolated_update(self):
        plan=design('K5').native_model()[1]
        for depth in (10,12,16):
            variant=replace(plan,cutter=replace(plan.cutter,height=depth))
            uid=Identity(1797341000,38110)
            def make(local):return with_display(create_k5(variant,uid,local_plane=local))
            a,b=make(False),make(True)
            with self.assertRaisesRegex(ValueError,'different plane'):
                verify_k5(a,require_local_plane=True)
            after=verify_k5(b,require_local_plane=True)
            self.assertEqual(after['face_loops'],verify_k5(a)['face_loops'])
            self.assertEqual(mesh_data(b),mesh_data(a))
            ra,rb=read_regions(a),read_regions(b)
            self.assertEqual([i for i in ra if ra[i].payload!=rb[i].payload],[20])
            self.assertEqual(after['through'],depth==16)
