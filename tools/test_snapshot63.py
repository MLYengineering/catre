"""Simulated properties only. Never connect to a workstation from tests."""
from types import SimpleNamespace as Obj
import unittest

from examples.interop.hole_snapshot import sample


class TestSnapshot(unittest.TestCase):
    def setUp(self):
        self.pad = Obj(name='Pad_Block',first_limit=Obj(dimension=Obj(value=16)))
        self.hole = Obj(name='Bore_Through',bottom_limit=Obj(limit_mode=2),diameter=Obj(value=14),
                        type=0,threading_mode=1)
        self.solid = Obj(volume=.000176737,get_cog=lambda:(.3,-.18,8))
        self.part = Obj(is_up_to_date=lambda x:False)

    def capture(self,case='K14'):
        return sample(self.part,self.pad,self.hole,self.solid,case,'opened')

    def test_up_to_last_never_asks_for_depth(self):
        r = self.capture()
        self.assertIsNone(r['depth_mm'])
        self.assertFalse(r['up_to_date'])
        self.assertAlmostEqual(r['volume_mm3'],176737)
        self.assertEqual(r['limit'],'Up To Last')

    def test_unknown_enum(self):
        self.hole.threading_mode = 77
        self.hole.bottom_limit.limit_mode = 99
        r = self.capture()
        self.assertIsNone(r['limit'])
        self.assertIsNone(r['threading'])
        self.assertEqual(r['limit_raw'],99)

    def test_offset_and_identity(self):
        with self.assertRaises(ValueError):
            self.capture('K13')
        self.hole.name = 'Bore_Blind'
        self.hole.bottom_limit = Obj(limit_mode=0,dimension=Obj(value=9))
        self.assertEqual(self.capture('K13')['depth_mm'],9)
