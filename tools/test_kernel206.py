"""H-206 and H-207 against Open CASCADE. Skipped without cadquery-ocp."""
from importlib.util import find_spec
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(find_spec('OCP'), 'Open CASCADE is not installed')
class Kernel(unittest.TestCase):
    def test_radius_edits_on_both_sides(self):
        from tools import kernel206
        for name, row in kernel206.session2().items():
            with self.subTest(name):
                self.assertEqual(row['valid'], [True, True])
                self.assertLess(max(row['forecast_to_new_mm3']), 1e-6)
                self.assertLess(abs(max(row['old_to_new_mm3'])-row['expected_mm3']), 1e-4)
                self.assertLess(min(row['old_to_new_mm3']), 1e-6)

    def test_shipped_body(self):
        from tools import brep206, kernel206
        out = kernel206.inspect(brep206.shown((ROOT/'examples/native/K5_13.CATPart').read_bytes())[1])
        self.assertTrue(out['valid'])
        self.assertLess(out['volume_error_mm3'], 1e-6)

    @unittest.skipUnless(os.getenv('CATRE_DEV206'), 'no development parts')
    def test_native_plates(self):
        from tools import kernel206
        for row in kernel206.plates(os.environ['CATRE_DEV206']).values():
            self.assertTrue(row['valid'])
            self.assertLess(max(row['against_the_construction_mm3']), 1e-6)
            self.assertLess(row['bore_1_mm_off']['volume_change_mm3'], 1e-6)
            self.assertGreater(min(row['bore_1_mm_off']['difference_mm3']), 499)


if __name__ == '__main__':
    unittest.main()
