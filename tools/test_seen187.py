"""H-187, the number in front of a synchronized input. Shipped generated parts, and public ones where present."""
from pathlib import Path
import unittest

from tools import corpus187, rows172, seen187

ROOT = Path(__file__).resolve().parents[1]


def leave(name):
    rows = seen187.read(rows172.specification((ROOT/'examples'/name).read_bytes()))
    return [(o['kind'], name, number, max(idents)) for o, name, number, idents, _ in seen187.inputs(rows)
            if seen187.verdict(number, idents) in ('later', 'earlier')]


class Seen(unittest.TestCase):
    def test_verdict(self):
        self.assertEqual(seen187.verdict(9, [7, 9, 8]), 'highest')
        self.assertEqual(seen187.verdict(8, [7, 9, 8]), 'earlier')         # the last entry is not the rule
        self.assertEqual(seen187.verdict(10, [7, 9, 8]), 'later')
        self.assertEqual(seen187.verdict(1, [0]), 'no identifier to hold')

    def test_generated_parts(self):
        self.assertEqual(leave('native/K5_13.CATPart'), [])
        self.assertEqual(leave('ladder/L3_blind.CATPart'), [])
        # These three write the last constraint of the list where CATIA writes the highest identifier.
        for name in ('native/K5_7.CATPart', 'features/K19_pocket_hole.CATPart', 'features/K20_positioned.CATPart'):
            found = leave(name)
            self.assertTrue(found)
            self.assertEqual({(kind, field) for kind, field, _, _ in found}, {('SolveManager', 'Constraints')})

    @unittest.skipUnless((corpus187.SPEC/'corpus.json').exists(), 'the public parts are not here')
    def test_public_slice(self):
        shapes = seen187.survey(60)['shapes']
        self.assertGreater(shapes['one object']['highest'], 1000)
        self.assertEqual(sum(s.get('later', 0) for s in shapes.values()), 0)


if __name__ == '__main__':
    unittest.main()
