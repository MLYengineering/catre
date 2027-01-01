"""H-225, the parts of the third session: targets against known sums, forms that differ in one thing."""
import unittest

from tools import session225 as s


class Targets(unittest.TestCase):
    def test_sums(self):
        by = {c.key: c for c in s.cases()}
        self.assertAlmostEqual(by['B1'].before[0], 120000-144*s.pi*8)
        self.assertAlmostEqual(by['C5'].before[0], 56000)
        self.assertAlmostEqual(by['C2'].before[0], 72000-(1-s.pi/4)*9*60)
        # A cut of the same size on the other side has the same volume and another centroid.
        other = s.total((1, s.plate), (-1, s.rod(-20, 10, 12, 12, 8)))
        self.assertAlmostEqual(other[0], by['B1'].before[0])
        self.assertGreater(abs(other[1][0]-by['B1'].before[1][0]), 1)

    def test_every_case_says_what_it_decides(self):
        self.assertTrue(all(c.decides and c.before for c in s.cases()))
        self.assertTrue(all(bool(c.edit) == bool(c.after) for c in s.cases()))


class Parts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = {c.key: (c, s.make(c)) for c in s.cases()}

    def test_the_three_forms_come_from_one_file(self):
        one, two, three = (self.made[k][1] for k in ('B1', 'B2', 'B3'))
        apart = [(a, b) for a, b in zip(one, two) if a != b]
        self.assertGreater(len(apart), 10)
        self.assertEqual({a ^ b for a, b in apart}, {0x10})         # the synchronized bit and nothing else
        self.assertEqual([(a, b) for a, b in zip(one, three) if a != b], [(0x82, 0x81)])
        self.assertEqual(len(one), len(two))
        self.assertEqual(len(one), len(three))

    def test_each_part_reads_back_and_keeps_the_recipes(self):
        for key, (case, raw) in self.made.items():
            found = s.checks(case, raw)
            self.assertTrue(found['reads_back'], key)
            self.assertEqual((found['recipes'], found['inputs_off_the_rule']), ([], 0), key)

    def test_a_feature_that_is_not_there_is_refused(self):
        with self.assertRaises(s.Refused):
            s.switched_off(self.made['B1'][1], 'Nothing')


if __name__ == '__main__':
    unittest.main()
