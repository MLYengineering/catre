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

    def test_new_targets_by_hand(self):
        by = {c.key: c for c in s.cases()}
        self.assertAlmostEqual(by['A2'].before[0], 140*80*16-225*s.pi*16)
        self.assertAlmostEqual(by['R1'].after[0], (400-144)*s.pi*35)
        self.assertEqual((by['F1'].after[0], by['F2'].before[0], by['F3'].after[0]), (79200, 79200, 86400))
        self.assertTrue(all(abs(v-t[0]) > 5 for c in s.cases() for v in c.wrong for t in (c.before, c.after) if t and not (v == c.before[0] and c.key == 'F1')))

    def test_the_rounded_block(self):
        # Without roundings it is the block, and with r = 0 on top a prism over the rounded outline.
        self.assertAlmostEqual(s.rounded(60, 40, 20, 1e-9, 1e-9)[0], 48000, places=4)
        self.assertAlmostEqual(s.rounded(60, 40, 20, 10, 1e-9)[0], 20*(2400-(4-s.pi)*100), places=4)
        # Top edge alone, r on a long straight edge: each mm loses (1-pi/4) r r. Corners of radius r on a square give an eighth of a ball.
        v = s.rounded(60, 40, 20, 3, 3)[0]
        self.assertAlmostEqual(v, 17*(2400-(4-s.pi)*9)+(54*34*3+2*(54+34)*s.pi*9/4+4*(4/3*s.pi*27/8)), places=6)

    def test_the_order_names_each_case_once(self):
        self.assertEqual(sorted(s.ORDER), sorted(c.key for c in s.cases()))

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
        self.assertEqual([(a, b) for a, b in zip(one, three) if a != b], [(0xfc, 0xfd), (0x82, 0x81)])      # the count of switches, and the switch
        self.assertEqual(len(one), len(two))
        self.assertEqual(len(one), len(three))

    def test_each_part_reads_back_and_keeps_the_recipes(self):
        for key, (case, raw) in self.made.items():
            found = s.checks(case, raw)
            if case.source != 'design':
                # Plain L1 is the control and keeps the two display sides that CATIA took.
                self.assertEqual(found['findings'], ['display232: 2 faces with the other side'] if key == 'A0' else [], key)
                self.assertTrue(found.get('opens_as_asked', not case.opens), key)
                continue
            self.assertTrue(found['reads_back'], key)
            if key in ('H1', 'H2'):
                # Too rare for a recipe. Nothing else may be new than the kind of the Hole itself.
                self.assertEqual({f.split(',')[0] for f in found['recipes']}, {"('new'"}, key)
                self.assertEqual((len(found['recipes']), found['inputs_off_the_rule']), (2, 0), key)
                continue
            # D3 repeats a feature that stands further back. Its pattern then names one whose result does not come in.
            self.assertEqual((found['recipes'], found['inputs_off_the_rule']), (["('rule', '', 'seed', 'Item is the feature whose result comes in')"] if key == 'D3' else [], 0), key)

    def test_formulas(self):
        from tools.formulas246 import relations, value
        one, two, three = (self.made[k][1] for k in ('F1', 'F2', 'F3'))
        [a], [b], [c] = map(relations, (one, two, three))
        self.assertEqual((a['state'], a['stored'], a['computed']), ('settled', 20, 20))
        self.assertEqual((b['state'], b['stored'], b['computed']), ('open', 20, 22))      # only an Update makes them agree
        self.assertEqual((c['state'], c['stored']), ('settled', 22))
        self.assertAlmostEqual(c['computed'], 22)
        self.assertEqual(len(one), len(two))
        self.assertLessEqual(sum(x != y for x, y in zip(one, two)), 12)                    # the number, two marks, two flags
        # The target after the edit is that of metres, and mm would give another one.
        self.assertAlmostEqual(3600*value(c['body'], [('LENGTH', 66.)], 'LENGTH'), self.made['F3'][0].after[0])
        with self.assertRaises(s.Refused):
            s.late(two, 'Width', 70.)

    def test_a_feature_that_is_not_there_is_refused(self):
        with self.assertRaises(s.Refused):
            s.switched_off(self.made['B1'][1], 'Nothing')


if __name__ == '__main__':
    unittest.main()
