"""Public controls for the frozen routes. No external model or reader is required."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from catre import machining, step_export, step_import as step
from tools import transfer221 as survey
from tools.test_display218 import _plate
from tools.test_transfer215 import plate
from tools.transfer175 import _bore, _cut, _prism


@skipUnless(find_spec('OCP') and find_spec('scipy'), 'requires cadquery-ocp and SciPy')
class Transfers(TestCase):
    def test_equal_volume_other_bore(self):
        from OCP.gp import gp_Trsf
        original = step._single(_cut(_prism(0, 0, 0, 70, 40, 4),
                                     _bore(-15, 5, 2, 5), _bore(15, -5, 2, 5)))
        correct, wrong = (survey._recut(original, gp_Trsf(), p, 4, 4, 3.6)
                          for p in ((-15, 5), (15, -5)))
        self.assertAlmostEqual(step._volume(correct)[0], step._volume(wrong)[0])
        with self.assertRaisesRegex(ValueError, 'centroid or stock mismatch'):
            machining.compare(correct, wrong)
        with self.assertRaisesRegex(ValueError, 'retains a boundary'):
            step._residual(correct, wrong)

    def test_full_height_bore_beside_a_pocket(self):
        shape = _cut(_prism(0, 0, 0, 140, 90, 20), _bore(-40, 20, 5, 21), _bore(0, 0, 15, 8))
        rows, _ = survey.measure(step._single(shape))
        self.assertEqual(rows['rectangle']['status'], 'exact', rows)
        self.assertEqual(rows['rectangle']['after_mm'], 9.)

    def test_incomplete_exchange_kept_as_refusal(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'control.step'
            path.write_bytes(b'ISO-10303-21;')
            result, parts = survey.run(path)
        self.assertEqual((result['status'], result['stage'], parts), ('refused', 'STEP', {}))

    def test_three_routes_including_a_translated_source(self):
        rectangle = _cut(_prism(20, 10, 4, 80, 50, 5),
                         _bore(10, 4, 2, 10), _bore(30, 16, 2, 10))
        for route, shape, cuts in (('rectangle', rectangle, 2), ('rounded', plate(), 2),
                                   ('signed', _plate(1).local(), 1)):
            with self.subTest(route=route), TemporaryDirectory() as d:
                path = Path(d)/'control.step'
                path.write_bytes(step_export._write(shape))
                result, parts = survey.run(path)
                self.assertEqual(result['status'], 'exact', result)
                self.assertEqual(list(parts), [route])
                row = result['routes'][route]
                self.assertEqual(row['status'], 'exact')
                self.assertAlmostEqual(row['after_mm'], .9*row['before_mm'])
                original, changed = parts[route]
                self.assertNotEqual(original, changed)
                for state in ('original', 'edited'):
                    report = row[state]
                    self.assertEqual(report['step_difference_mm3'], 0)
                    self.assertEqual(report['symmetric_difference_mm3'], 0)
                    if route != 'rectangle':
                        self.assertEqual(report['stage_differences_mm3'], [0]*(1+cuts))
                self.assertGreater(row['edited']['volume_mm3'], row['original']['volume_mm3'])
