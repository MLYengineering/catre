"""Read-only end-to-end comparisons against generated and independent local controls."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.construct import Block
from catre.k1 import Plate, create_k1
from catre.product import Identity
from tools import edits95, sketch95
from tools.sketch_links94 import extract_one
from tools.sketch_math95 import analyze, resize

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV83')


def sample(name):
    return (ROOT/'examples/native'/(name+'.CATPart')).read_bytes()


class SyntheticTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.circle = sample('K5_11')
        cls.rect = sample('K5_7')

    def test_inventory_and_comparison(self):
        report = sketch95.inspect(self.circle)
        self.assertEqual([s['ea'] for s in report['sketches']], [15, 53])
        self.assertEqual(report['unsupported'], [])
        for ea in (15, 53):
            result = sketch95.inspect(self.circle, sketch=ea, against=sample('K5_9'), other_sketch=ea)
            self.assertTrue(result['wire']['matched'])
            self.assertTrue(result['comparison']['same_ordered_geometry'])
            self.assertEqual(result['comparison']['dependency_delta'], {})
        result = sketch95.inspect(self.circle, sketch=15, against=self.rect, other_sketch=15)
        self.assertTrue(result['comparison']['same_ordered_geometry'])
        self.assertIn('endpoints', result['comparison']['dependency_delta'])

    def test_identical_xy_does_not_bind_a_radius(self):
        free = create_k1(Plate(Block(140,80,16), 15,10), Identity(1797670000,39700))
        result = sketch95.inspect(self.circle, sketch=53, against=free, other_sketch=53)
        delta = result['comparison']
        self.assertTrue(delta['same_ordered_geometry'])
        self.assertEqual(delta['dependency_delta']['centers'], [['origin'], [None]])
        self.assertEqual(delta['dependency_delta']['constraints'], [[[44, ['circle0']]], []])
        with self.assertRaisesRegex(ValueError, 'bound radius'):
            sketch95.inspect(free, sketch=53, radius=18, hold_center=True)

    def test_wrong_plane_and_circle_disagree_with_saved_wire(self):
        s = extract_one(self.circle, 53)
        s['axis'] = 17
        wire = sketch95.links.wire_support(self.circle, s)
        self.assertFalse(wire['matched'])
        self.assertEqual((wire['support'], wire['curve_planes']), (133, [388, 388]))
        s['circles'][0]['radius'] += 1
        with self.assertRaisesRegex(ValueError, 'circle wire geometry'):
            sketch95.links.wire_support(self.circle, s)

    def test_radius_requires_stated_assumption(self):
        trial = dict(sketch=53, outline=15, radius=18)
        unheld = sketch95.inspect(self.circle, **trial)['analysis']
        self.assertEqual((unheld['rank'], unheld['dof'], unheld['center_link']), (1, 2, 'origin'))
        for field in ('center_mm','clearance_mm','valid'):
            self.assertIsNone(unheld['edit'][field])
        held = sketch95.inspect(self.circle, **trial, hold_center=True)['analysis']['edit']
        self.assertEqual((held['diameter_mm'], held['clearance_mm'], held['dof']), (36,22,0))
        self.assertTrue(held['valid'] and held['conditional'])
        failed = sketch95.inspect(self.circle, sketch=53, outline=15, radius=40, hold_center=True)
        self.assertEqual(failed['analysis']['edit']['errors'], ['outline_contact'])

    def test_length_and_unknown_arguments(self):
        result = sketch95.inspect(self.rect, sketch=55, outline=15, length=87, mm=66)
        edit = result['analysis']['edit']
        self.assertTrue(edit['valid'])
        self.assertEqual((edit['area_mm2'], edit['clearance_mm'], edit['rank']), (1980, 25, 8))
        for args in (dict(hold_center=True), dict(other_sketch=53), dict(mm=66),
                     dict(length=47, mm=66), dict(radius=18, length=87, mm=66)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                sketch95.inspect(self.rect, sketch=55, **args)
        with self.assertRaisesRegex(ValueError, 'select'):
            sketch95.inspect(self.rect, length=87, mm=66)

    def test_formula_is_not_an_independent_input(self):
        circle = extract_one(self.circle, 53)
        rectangle = extract_one(self.rect, 55)
        for s in (circle, rectangle):
            s['dimensions'][0]['formula'] = dict(inputs=[13])
        with self.assertRaisesRegex(ValueError, 'formula'):
            analyze(circle, radius=18)
        with self.assertRaisesRegex(ValueError, 'formula'):
            resize(rectangle, length_ea=87, mm=66)
        with self.assertRaisesRegex(ValueError, 'formula'):
            sketch95.compare(circle, circle)


class ReproductionTests(TestCase):
    @skipUnless(find_spec('scipy'), 'display generation needs SciPy')
    def test_fresh_generators_and_historical_control(self):
        result = edits95.examples()
        old = result['K5_1']
        self.assertTrue(old['base']['valid'] and old['pocket']['valid'])
        self.assertEqual(old['changed_payloads'], [20])
        self.assertFalse(old['original']['matched'])
        self.assertTrue(old['local_plane_control']['matched'])
        for k in ('K5_7', 'K5_9', 'K5_11'):
            self.assertEqual(result[k]['wire_matches'], [True, True])
        rect = result['K5_7']
        self.assertEqual(rect['pocket_70']['margins_xyxy_mm'], [35, 25, 35, 25])
        self.assertEqual(rect['base_160']['margins_xyxy_mm'], [50, 25, 50, 25])
        checks = [result[n]['prediction_vs_build'] for n in ('K5_9','K5_11')]
        for c in checks + rect['pocket_70']['comparisons'] + rect['base_160']['comparisons']:
            self.assertTrue(c['same_ordered_geometry'])
            self.assertEqual(c['dependency_delta'], {})
        self.assertEqual(result, json.loads((ROOT/'state/h095.json').read_text())['examples'])

    @skipUnless(DEV and all((Path(DEV)/k).is_file()
                            for k in json.loads((ROOT/'state/h083_before.json').read_text())['files']),
                'local H-083 development cohort')
    def test_cohort(self):
        self.assertEqual(edits95.cohort(Path(DEV)), json.loads((ROOT/'state/h095.json').read_text())['cohort'])
