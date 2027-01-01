"""The solids behind each feature of shipped parts."""
from math import pi
from pathlib import Path
from unittest import TestCase, main

from tools import stored_steps as S

ROOT = Path(__file__).resolve().parents[1]


class Steps(TestCase):
    def test_a_block_and_a_pocket(self):
        got = S.volumes(ROOT/'examples/native/K5_13.CATPart')
        self.assertAlmostEqual(got[0], 140*80*16, places=3)         # the pad, kept as tool and as body
        self.assertTrue(any(abs(a-b-c) < 1e-3 for a in got for b in got for c in got if a > b > 0 and a > c > 0))       # body - pocket = body

    def test_a_block_alone(self):
        self.assertTrue(all(abs(v-179200) < 1e-3 for v in S.volumes(ROOT/'examples/ladder/L1_block.CATPart')))


if __name__ == '__main__':
    main()
