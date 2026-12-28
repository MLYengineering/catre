"""H-142. The input supplies each edit. Only the oracle may call the writer."""
from contextlib import ExitStack
from importlib.util import find_spec
from os import getenv
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import curved_display, display, display_mesh, k19 as writer
from catre.check_document import read_regions
from tools import audit141, audit142, combine142, k19, k20, motion115, reader142

STEP = getenv('CATRE_STEP141')


class Combined(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = audit141.build('base', 25)

    def test_orders_without_source_replay_or_full_display(self):
        with ExitStack() as stack:
            for mod, functions in [
                    (k19, ('read', 'edit_height', 'create')),
                    (k20, ('build', 'check', 'drive', 'create')),
                    (writer, ('create', 'make_spec', 'with_display')),
                    (motion115, ('move', 'with_display')),
                    (display, ('shell', 'validate_cache', 'with_display')),
                    (curved_display, ('components',)), (display_mesh, ('shell',))]:
                for f in functions:
                    stack.enter_context(patch.object(mod, f, side_effect=AssertionError))
            raised, moved, both = combine142.combine(self.base, 118, 50)
        self.assertTrue(raised == audit141.build('base', 27))
        self.assertTrue(moved == audit141.build('move', 25))
        self.assertTrue(both == audit141.build('move', 27))
        self.assertEqual(len(both)-len(self.base), 3)
        new, old = map(read_regions, (both, self.base))
        self.assertEqual({k for k in old if old[k].payload != new[k].payload}, {16, 20, 36})
        self.assertEqual(new[37].offset, old[37].offset+3)

    def test_y_rounding_and_mixed_copies(self):
        row = audit142.trial('base', 1)
        self.assertEqual(row['end_mm'], [-55, -20])
        self.assertEqual(row['rounded_translation_errors'], 8)
        row = audit142.trial('base', 0)
        for h in ('25', '27'):
            for kind in ('old_display', 'old_cgm'):
                self.assertTrue(row[h]['controls'][kind]['refused'])

    def test_equal_mirrored_and_coincident(self):
        for name, axis, target in [('equal', 0, [-30, -35]), ('equal', 1, [-35, -30]),
                                   ('mirror', 0, [50, -25]), ('positive', 1, [30.125, 18.75]),
                                   ('coincident', 0, [22, -25])]:
            with self.subTest(case=name, axis=axis):
                row = audit142.trial(name, axis)
                self.assertEqual(row['end_mm'], target)
                self.assertTrue(row['exact_cold_builds'])

    def test_bad_distance_and_binding(self):
        for c, mm in ((118, -50), (True, 50), (119, 50), (120, 50), (118, 55),
                      (118, 49), (118, float('nan'))):
            with self.subTest(c=c, mm=mm), self.assertRaises(ValueError):
                combine142._offset(self.base, 25, c, mm)
        with self.assertRaises(ValueError):
            combine142.combine(k19.build('base'), 118, 50)

    def test_crossed_trims_and_stale_carriers(self):
        raw = audit141.build('base', 27)
        for bad in audit141.controls(raw):
            with self.assertRaises(ValueError):
                combine142._offset(bad, 27, 118, 50)
        for bad in reader142.mixed(self.base, audit141.build('move', 25)):
            with self.assertRaises(ValueError):
                combine142.combine(bad, 118, 55)

    @skipUnless(STEP and find_spec('cadquery'), 'optional CadQuery and STEP-enabled cadmpeg')
    def test_step_follows_display(self):
        result = audit142.trial('base', 0, step=STEP)
        for h in ('25', '27'):
            row = result[h]
            self.assertEqual(row['step']['inferred_xy_mm'], [-50, -25])
            self.assertEqual(row['controls']['old_display']['step_xy_mm'], [-55, -25])
            self.assertEqual(row['controls']['old_cgm']['step_xy_mm'], [-50, -25])
