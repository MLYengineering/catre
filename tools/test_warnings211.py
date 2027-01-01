import unittest

from tools import boundary211 as boundary, warnings211 as warnings


class Warnings(unittest.TestCase):
    def test_marker_subsets(self):
        checks = boundary.controls()
        self.assertEqual(checks['a6_missing_file_bytes'], [])
        self.assertEqual(checks['a7_missing_file_bytes'], [15857])
        self.assertEqual(checks['hidden_from_single_state'], [7523, 13236, 15857])
        self.assertEqual(checks['counts']['located_exactly'], 14)
        self.assertEqual(checks['counts']['proper_subset_detected'], 2**14-1)
        self.assertEqual(checks['counts']['no_boundary'], 1)

    def test_empty_boundary_does_not_identify_a_number_only_edit(self):
        a = warnings.controls()
        self.assertTrue(a['A6_pending']['plan_matches'])
        self.assertFalse(a['A7_number_only']['plan_matches'])
        for c in a.values():
            self.assertTrue(c['changed_value'])
            self.assertEqual(c['id_gaps'], 0)

    def test_refuse_initial_pending_and_unchanged(self):
        raw = (warnings.ROOT/'examples/native/K5_13.CATPart').read_bytes()
        pending = (warnings.ROOT/'examples/ablate/A6_pending.CATPart').read_bytes()
        for pair in [(pending, raw), (raw, raw)]:
            with self.assertRaises(ValueError):
                boundary.locate(*pair)

    def test_zero_warning_plate(self):
        raw = (warnings.ROOT/'examples/native/K5_13.CATPart').read_bytes()
        table = warnings.measure(raw)
        self.assertGreater(table['edits'], 0)
        self.assertEqual(table['edits'], table['exact_sets'])
        self.assertEqual(table['new_markers'], 0)
