"""Directed geometry, provenance selection and solver controls for H-094."""
from copy import deepcopy
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.construct import Block
from catre.k1 import Plate, create_k1
from catre.product import Identity
from tools import native94 as audit

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV83')


def recipe():
    return [
        dict(alias='Base', geometry=[['Line', -70, -40, 70, -40],
                                     ['Line', 70, -40, 70, 40],
                                     ['Line', 70, 40, -70, 40],
                                     ['Line', -70, 40, -70, -40]]),
        dict(alias='Cut', geometry=[['ClosedCircle', 0, 0, 15]]),
    ]


class SyntheticTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = create_k1(Plate(Block(140, 80, 25), 15, 10), Identity(1800000000, 12345))

    def test_direction_order_and_tolerance(self):
        base, cut = audit.signature(self.raw)
        lines = audit.geometry(base)
        self.assertTrue(audit.matches(recipe()[0]['geometry'], lines))
        self.assertFalse(audit.matches(lines, lines[1:]+lines[:1]))
        self.assertFalse(audit.matches(lines, lines[:-1]))
        first = base['lines'][0]
        first['a'], first['b'] = first['b'], first['a']
        self.assertFalse(audit.matches(lines, audit.geometry(base)))
        circle = audit.geometry(cut)
        self.assertTrue(audit.matches([('ClosedCircle', 0, 0, 15+1e-9)], circle))
        self.assertFalse(audit.matches([('ClosedCircle', 0, 0, 15+2e-8)], circle))
        self.assertFalse(audit.matches([('Circle', 0, 0, 15)], circle))
        point = dict(lines=[], circles=[], points=[dict(xy=[-55, -25])])
        self.assertEqual(audit.geometry(point), [('Point', -55, -25)])

    def test_select_by_ordered_aliases_and_filename(self):
        name = 'plate_scaffold.CATPart'
        rows = recipe()
        plans = {name: dict(recipes={'probe': rows[:1], 'repair': rows})}
        aliases = ['Base', 'Cut']
        self.assertEqual(audit.select(plans, name, aliases), (['repair'], rows, False))
        self.assertEqual(audit.select(plans, name, ['Base']), (['probe'], rows[:1], False))
        self.assertEqual(audit.select(plans, name, aliases[::-1]), ([], None, False))
        backup = 'plate_scaffold_20261222_123456.CATPart'
        self.assertEqual(audit.select(plans, backup, aliases), (['repair'], rows, True))
        self.assertEqual(audit.select(plans, 'other.CATPart', aliases), ([], None, False))

    def test_identical_recipes_preserved_and_conflicts_rejected(self):
        rows = recipe()
        duplicate = deepcopy(rows)
        duplicate[0]['line'] = 42
        plans = {'plate': dict(recipes={'first': rows, 'second': duplicate})}
        aliases = ['Base', 'Cut']
        keys, selected, _ = audit.select(plans, 'plate', aliases)
        self.assertEqual((keys, selected), (['first', 'second'], rows))
        duplicate[1]['geometry'][0][-1] += 1
        with self.assertRaisesRegex(ValueError, 'conflicting recipes'):
            audit.select(plans, 'plate', aliases)

    def test_equal_geometry_different_bindings(self):
        plans = {audit.PRESSURE: dict(recipes={'repair': recipe()})}
        result = audit.controls(self.raw, plans)
        self.assertEqual(result['native_vs_same_dimensions'], [[], []])
        self.assertEqual(result['native_constraints'], [])
        self.assertIsNone(result['native_circle']['center'])
        for name in ('K5_9', 'K5_11'):
            with self.subTest(name=name):
                bound = result['examples'][name]
                self.assertEqual(bound['changed_keys'], [
                    [], ['children', 'circles', 'constraints', 'dimensions', 'roster']])
                self.assertEqual(bound['center'], 56)
                self.assertEqual(bound['dimensions'], [
                    dict(constraint=77, type=44, targets=[59], length=76, kind='radius', mm=15)])
        plans[audit.PRESSURE]['recipes']['repair'][1]['geometry'][0][-1] = 18
        with self.assertRaisesRegex(ValueError, 'native pressure sketch discrepancy'):
            audit.controls(self.raw, plans)


class DevelopmentTests(TestCase):
    @skipUnless(DEV and all((Path(DEV)/digest).is_file()
                            for digest in json.loads((ROOT/'state/h083_before.json').read_text())['files']),
                'local H-083 development cohort')
    def test_inventory_and_comparison(self):
        expected = json.loads((ROOT/'state/h094.json').read_text())
        self.assertEqual(audit.audit(Path(DEV)), expected)
