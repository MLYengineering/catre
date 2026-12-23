"""In-memory checks for reported edges, solver-only lines and parameter effects."""
from hashlib import sha256
from importlib.util import find_spec
from itertools import combinations
import json
import os
from pathlib import Path
from struct import pack_into
from unittest import TestCase, skipUnless

from catre.centering import local_point
from catre.lineage import serial_fields
from catre.spec_stream import ref
from tools import dependencies113 as probe, lines56, solver77, state102

EXPECTED = json.loads((Path(__file__).resolve().parents[1]/'state/h113.json').read_text())
DEV, FTC = os.getenv('CATRE_DEV48'), os.getenv('CATRE_NIST_FTC07')
SHAFT = DEV and Path(DEV)/solver77.DEV[1][0]
PARSER = find_spec('catpart')


class MotionTests(TestCase):
    def test_signed_shifts_about_a_fixed_point(self):
        equations = [(1, 2, 0, 3), (2, 1, 1, 2), (3, 2, 0, 3), (1, 3, 1, 0)]
        self.assertEqual(probe._motions(1, [1, 2, 3], equations),
                         {1: [0, 0], 2: [3, -2], 3: [0, 0]})

    def test_no_default_for_free_coordinate(self):
        with self.assertRaisesRegex(ValueError, 'free coordinate'):
            probe._motions(1, [1, 2], [(1, 2, 0, 3)])

    def test_inconsistent_cycle(self):
        with self.assertRaisesRegex(ValueError, 'inconsistent displacement'):
            probe._motions(1, [1, 2], [(1, 2, 0, 3), (2, 1, 0, 3)])


def swapped_labels(case, st, book, result, endpoints):
    tried = 0
    for a, b in combinations(result['reported'], 2):
        i, j = a['label_span']
        k, m = b['label_span']
        if j-i != m-k:
            continue
        history = bytearray(st['CATMFBRP'])
        history[i:j], history[k:m] = history[k:m], history[i:j]
        changed = dict(st, CATMFBRP=bytes(history))
        # The same label set and the same CGM tags still pass the roster checks.
        observed = probe.membership(book, changed, result['sketch'])
        with case.assertRaisesRegex(ValueError, 'wire geometry assignment'):
            probe.compare_geometry(changed, observed, endpoints)
        tried += 1
    return tried


@skipUnless(PARSER and SHAFT and SHAFT.is_file(), 'requires H-077 shaft and pinned reader')
class ShaftTests(TestCase):
    @classmethod
    def setUpClass(cls):
        raw = SHAFT.read_bytes()
        if sha256(raw).hexdigest() != solver77.DEV[1][0]:
            raise ValueError('shaft digest')
        cls.st = probe.streams(raw)
        cls.book = solver77.Sketches(cls.st['CATPrtCont'], 0)
        cls.result = probe.shaft(raw)

    def test_center_is_linked_and_dimensioned_but_unreported(self):
        self.assertEqual(dict(self.result, sha256=solver77.DEV[1][0]), EXPECTED['shaft'])
        self.assertEqual(self.result['excluded']['endpoints'], [40, 24])
        self.assertEqual(self.result['center_lengths'], [47, 55])
        self.assertEqual([x['line'] for x in self.result['reported']], [27, 31, 34, 37, 39])

    def test_equal_values_and_cancellation(self):
        trials = self.result['trials']
        self.assertEqual(trials[1]['changes_mm'], {'47': 1})
        self.assertTrue(trials[1]['old_offset_matches'])
        self.assertEqual(trials[-2]['changes_mm'], {'45': 3, '55': 2})
        self.assertFalse(trials[-2]['old_offset_matches'])
        self.assertEqual(trials[-1]['reached'], [45, 49, 55])
        self.assertEqual(trials[-1]['changes_mm'], {'45': 1.5, '49': -3})
        self.assertTrue(trials[-1]['old_offset_matches'])
        self.assertEqual(trials[-1]['moved_points'], [30, 33, 38])

    def test_wrong_equal_dimension_fails_formula(self):
        data = bytearray(self.book.data)
        for i in (18, 55):
            node = self.book.nodes[i]
            pack_into('<d', data, node.payload, node.value+1)
        trial = solver77.Sketches(bytes(data), 0)
        for i in (47, 55):
            with self.assertRaisesRegex(ValueError, 'formula result'):
                trial.formula(i)

    def test_exchanged_edge_labels(self):
        endpoints = {}
        for i in self.book.groups[21]:
            row = self.book.rows[i]
            if row.kind == '2DLine':
                links = serial_fields(row, self.book.w)
                endpoints[i] = [local_point(self.book.data, self.book.rows[links[k]])
                                for k in ('StartPoint', 'EndPoint')]
        self.assertEqual(swapped_labels(self, self.st, self.book, self.result, endpoints), 10)


@skipUnless(PARSER and FTC and Path(FTC).is_file(), 'requires shared FTC-07 and pinned reader')
class ProjectedTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(FTC).read_bytes()
        if sha256(cls.raw).hexdigest() != state102.FTC07:
            raise ValueError('FTC-07 digest')
        cls.st = probe.streams(cls.raw)
        cls.book = solver77.Sketches(cls.st['CATPrtCont'], 0)
        cls.result = probe.projected(cls.raw)

    def test_projected_solver_target_is_absent_from_both_wires(self):
        self.assertEqual(dict(self.result, sha256=state102.FTC07), EXPECTED['ftc07'])
        self.assertEqual(self.result['solver_uses'], [dict(constraint=2189, targets=[2141, 2186])])
        self.assertFalse(self.result['excluded']['center'])
        self.assertFalse(self.result['first_use_order'])
        self.assertEqual([len(x) for x in self.result['wires']], [3, 3])

    def test_broken_paired_targets(self):
        data = bytearray(self.book.data)
        key = ref(self.book.w, 'blocs')
        row = self.book.rows[2189]
        start = self.book.link(2189)[0]+row.data.index(key)+len(key)
        data[start+3] ^= 1
        with self.assertRaisesRegex(ValueError, 'paired constraint targets'):
            probe._projected_targets(solver77.Sketches(bytes(data), 0), 2110, 2186)

    def test_exchanged_edge_labels(self):
        sketch, = [s for s in lines56.probe(self.raw)['sketches'] if s['lines']]
        endpoints = {r['ea']: [p['evaluated'] for p in r['endpoints']] for r in sketch['lines']}
        self.assertEqual(swapped_labels(self, self.st, self.book, self.result, endpoints), 10)
