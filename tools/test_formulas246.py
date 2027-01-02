"""H-246: units, order of work, and the texts of a formula. Numbers by hand."""
from pathlib import Path
from unittest import TestCase, main

from tools import formulas246 as F

ROOT = Path(__file__).resolve().parents[1]
L = lambda *v: [('LENGTH', x) for x in v]


class Values(TestCase):
    def check(self, body, inputs, result, want):
        self.assertAlmostEqual(F.value(body, inputs, result), want, places=9)

    def test_a_bare_number_beside_a_length_is_in_metres(self):
        self.check('#1_ /2 -0.0195', L(200.), 'LENGTH', 80.5)           # not 99.9805
        self.check('#1_ /2 -19.5mm', L(200.), 'LENGTH', 80.5)
        self.check('#1_ ', [('Real', -1.)], 'LENGTH', -1000.)
        self.check('#1_ * 2', L(7.), 'LENGTH', 14.)                     # a factor has no unit

    def test_units_and_kinds(self):
        self.check('#1_+ 5mm', L(10.), 'LENGTH', 15.)
        self.check('1*360deg/ #1_ ', [('Integer', 8)], 'ANGLE', 45.)
        self.check('#1_ * #2_', L(30.)+[('Real', .5)], 'LENGTH', 15.)
        self.check('15 mm *#1_ ', [('Integer', 2)], 'LENGTH', 30.)

    def test_angles(self):
        self.check('#1_ *sin(#2_ )', L(10.)+[('ANGLE', 30.)], 'LENGTH', 5.)
        self.check('atan(#1_ /#2_ )', L(5., 5.), 'ANGLE', 45.)

    def test_order_of_work(self):
        self.check('#1_ -#2_ -#3_', L(10., 3., 2.), 'LENGTH', 5.)
        self.check('#1_ /2*3', L(10.), 'LENGTH', 15.)
        self.check('-2**2', [], 'Real', -4.)
        self.check('sqrt(#1_ **2+#2_ **2)', L(3., 4.), 'LENGTH', 5.)
        self.check('max(#1_ , #2_ )-abs(-1mm)', L(3., 4.), 'LENGTH', 3.)

    def test_an_integer_is_cut_and_can_be_negative(self):
        self.assertEqual(F.value('360deg/#1_ ', [('ANGLE', 9.5186)], 'Integer'), 37)        # 37.8
        self.assertEqual(F.value('#1_ *2', [('Integer', 2**32-1)], 'Integer'), -2)

    def test_what_is_not_known_is_refused(self):
        for body, inputs in (('#2_', L(1.)), ('log(#1_ )', L(1.)), ('#1_ +', L(1.)), ('(#1_ ', L(1.)), ('#1_ #1_', L(1.)), ('1/0', []),
                             ('sqrt(-1)', []), ('`Length.1`', []), ('__import__', []), ('sin()', []), ('abs(1,2)', [])):
            with self.subTest(body), self.assertRaises(F.Refused):
                F.value(body, inputs, 'LENGTH')
        with self.assertRaises(F.Refused):
            F.value('#1_ ', [('String', 'x')], 'String')


class Texts(TestCase):
    def test_signature(self):
        self.assertEqual(F.signature(['LENGTH', 'Integer'], 'LENGTH'), '(#1_ :  #In LENGTH,#2_ :  #In Integer) : LENGTH\n')
        self.assertEqual(F.signature([], 'LENGTH'), '() : LENGTH\n')

    def test_state(self):
        self.assertEqual(F.state((0xf4, False), (0xd4, False)), 'settled')
        self.assertEqual(F.state((0xe4, True), (0xc4, True)), 'open')
        self.assertEqual(F.state((0xe4, False), (0xc4, True)), 'mixed')

    def test_a_part_without_formulas(self):
        self.assertEqual(F.relations((ROOT/'examples/native/K5_13.CATPart').read_bytes()), [])


if __name__ == '__main__':
    main()
