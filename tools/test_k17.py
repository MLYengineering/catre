"""K17 hypothesis checks. No native session."""
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest
from importlib.util import find_spec

from examples.interop.hole_snapshot import sample
from tools import audit69, k16, k17


class ConicalBottomTests(unittest.TestCase):
    def test_predictions(self):
        changes = []
        for mode in k17.MODES:
            a,b = pair = [k17.predict(mode,angle) for angle in k17.ANGLES]
            self.assertEqual(k17.classify(pair),mode)
            self.assertEqual(b['tip_mm']-b['junction_mm'],6)
            self.assertEqual(a[mode+'_mm'],b[mode+'_mm'])
            changes.append(b['volume_mm3']-a['volume_mm3'])
        self.assertLess(changes[0],0)
        self.assertAlmostEqual(changes[1],-2*changes[0])

    def test_invalid_pairs(self):
        a,b = [k17.predict('tip',angle) for angle in k17.ANGLES]
        for pair in ([a], [b,a], [a,k17.predict('junction',90)],
                     [a,dict(b,tip_mm=9)], [a,dict(b,volume_mm3=450000-36*pi*15)],
                     [a,dict(b,junction_mm=float('nan'))]):
            with self.assertRaises(ValueError):
                k17.classify(pair)

    def test_flat_negative(self):
        e = k16.Experiment(k16.build('base'))
        self.assertEqual(audit69.angle_default(e,64)['angle_deg'],120)

    def test_attended_sample(self):
        pad = Obj(name='Pad_Block',first_limit=Obj(dimension=Obj(value=25)))
        hole = Obj(name='Bore_VBottom',type=0,bottom_limit=Obj(limit_mode=0,dimension=Obj(value=15)),
                   diameter=Obj(value=12),threading_mode=1,bottom_type=0,get_origin=lambda:(40,-25,0))
        part = Obj(is_up_to_date=lambda _:True)
        solid = Obj(volume=.000448,get_cog=lambda:[0,0,12])
        self.assertNotIn('bottom_angle_raw',sample(part,pad,hole,solid,'K17','opened'))
        hole.bottom_type = 1
        hole.bottom_angle = Obj(value=120)
        self.assertEqual(sample(part,pad,hole,solid,'K17','after_edit')['bottom_angle_raw'],120)

    @unittest.skipUnless(find_spec('cadquery'),'optional CadQuery')
    def test_reimport(self):
        with TemporaryDirectory() as tmp:
            results = k17.controls(Path(tmp))
            self.assertEqual(set(results),set(k17.MODES))
            with self.assertRaises(ValueError):
                k17.controls(Path(tmp))
