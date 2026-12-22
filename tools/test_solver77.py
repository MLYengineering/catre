"""R21 solver terminal references, axis links and equal-value controls."""
from importlib.util import find_spec
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from tools import solver77

DEV = os.environ.get('CATRE_DEV48')


class SolverTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples, cls.axes = {}, {}
        for name, raw in solver77.generated(include_axis=True):
            if name.endswith('zero'):
                cls.axes[name] = solver77.axis_probe(raw)
            else:
                cls.samples[name] = solver77.sample(raw, name)

    def test_axis_coincidence_boundary(self):
        self.assertTrue(self.axes['K12_Yzero']['matches'])
        self.assertFalse(self.axes['K12_Xzero']['matches'])

    def test_dimensioned_and_undimensioned(self):
        plate = self.samples['K19']
        stock, pocket, position, section = plate['sketches']
        self.assertEqual([d['mm'] for d in stock['dimensions']], [180, 100])
        self.assertEqual(pocket['dimensions'][0]['type'], 44)
        self.assertEqual((position['role'], position['xy']), ('position', [-55, -25]))
        self.assertEqual(position['axes'], [85, 86, 87])
        self.assertEqual(position['constraints'], [])
        self.assertEqual(section['constraints'], [])
        self.assertEqual(plate['controls']['wrong_axis_id']['reason'], 'solver object ID')

    def test_constraint_order(self):
        sample = self.samples['K12']
        circle = sample['sketches'][-1]
        self.assertEqual(circle['constraints'], [119, 124, 126])
        self.assertEqual(circle['children'], [101, 100, 122, 99])
        self.assertEqual([d['targets'] for d in circle['dimensions']], [[101], [100, 122], [99, 122]])
        self.assertEqual(sample['controls']['first_instead_of_last']['reason'], 'Constraints value')

    def test_equal_offsets(self):
        sample = self.samples['K12_equal']
        self.assertEqual([d['mm'] for d in sample['sketches'][-1]['dimensions']], [5, 48, 48])
        self.assertEqual(sample['controls']['exchanged_axes']['reason'], 'ordered position axes')
        self.assertEqual(sample['controls']['stale_offset']['reason'], 'offset disagreement')

    @skipUnless(DEV and find_spec('catpart'), 'H-048 inputs and catpart-parser')
    def test_native(self):
        report = solver77.audit(Path(DEV))
        native = report['native']
        self.assertEqual(sum(len(s['sketches']) for s in native.values()), 29)
        self.assertEqual(sum(s['constraints'] for s in native.values()), 32)
        for key in ('older', 'updated'):
            positions = [s for s in native[key]['sketches'] if s['role'] == 'position']
            self.assertEqual(len(positions), 5)
            self.assertTrue(all(not s['constraints'] and s['indexed'] for s in positions))
        shaft = native['shaft']
        sketch, = shaft['sketches']
        self.assertFalse(sketch['indexed'])
        first, second = [d for d in sketch['dimensions'] if d['length'] in (47, 55)]
        self.assertEqual(first['mm'], second['mm'])
        self.assertEqual(first['formula']['inputs'], [18])
        self.assertEqual(second['formula']['inputs'], [17, 19])
        self.assertEqual(shaft['controls']['equal_outputs']['reason'], 'relation output')
