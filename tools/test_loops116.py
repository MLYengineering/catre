"""Directed wire checks and balanced counterexamples on local development inputs."""
from hashlib import sha256
from importlib.util import find_spec
from itertools import permutations
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.foundation import compact
from catre.spec_stream import ref
from tools import dependencies113 as wires, lines56, loops116 as probe, solver77, state102

RECORD = json.loads((Path(__file__).resolve().parents[1]/'state/h116.json').read_text())
FTC = os.getenv('CATRE_NIST_FTC07')
DEV = os.getenv('CATRE_DEV48')
CAA = os.getenv('CATRE_DEV83')
PARSER = find_spec('catpart')


class GraphTests(TestCase):
    def test_isolated_line_and_ring(self):
        edges = {1: (1, 2), 2: (3, 2), 3: (3, 1), 4: (4, 5)}
        self.assertEqual(sorted(len(p['lines']) for p in probe.paths(edges)), [1, 3])
        with self.assertRaisesRegex(ValueError, 'direction'):
            probe.paths(edges, directed=True)

    def test_directed_open_chain(self):
        chain, = probe.paths({1: (2, 1), 2: (3, 2), 3: (4, 3)}, directed=True)
        self.assertEqual(chain, dict(lines=[3, 2, 1], points=[4, 3, 2, 1], closed=False))

    def test_ambiguous_connections(self):
        for edges in ({1: (1, 1)}, {1: (2, 1), 2: (1, 2)},
                      {1: (1, 2), 2: (1, 3), 3: (1, 4)}):
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                probe.paths(edges)


@skipUnless(PARSER and FTC and Path(FTC).is_file(), 'FTC-07 and pinned reader required')
class TriangleTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(FTC).read_bytes()
        if sha256(cls.raw).hexdigest() != state102.FTC07:
            raise ValueError('FTC-07 digest')
        cls.st = wires.streams(cls.raw)
        cls.book = solver77.Sketches(cls.st['CATPrtCont'], 0)
        cls.plan = probe.predict(cls.book, 2110)

    def test_preserve_projected_constraint(self):
        sample = probe.special(self.raw, state102.FTC07)
        self.assertEqual(sample, RECORD['ftc07'])
        self.assertEqual([w['labels'] for w in sample['wires']], [[2, 7, 8], [9, 10, 3]])
        self.assertEqual(sample['omitted'], [2186])
        self.assertEqual(sample['solver_uses'], [dict(constraint=2189, targets=[2141, 2186])])
        self.assertEqual({v for v, gap in sample['join_gaps_mm'].items() if gap > 1e-8},
                         {'2131', '2140'})

    def relink(self, edits):
        data = bytearray(self.book.data)
        for i, key, old, new in edits:
            prefix = ref(self.book.w, key)
            row = self.book.rows[i]
            offset = self.book.link(i)[0]+row.data.index(prefix+compact(old))+len(prefix)
            self.assertEqual(len(compact(old)), len(compact(new)))
            data[offset:offset+len(compact(old))] = compact(new)
        return solver77.Sketches(bytes(data), 0)

    def test_open_triangle(self):
        book = self.relink([(2141, 'StartPoint', 2140, 2187)])
        with self.assertRaisesRegex(ValueError, 'direction on excluded line'):
            probe.predict(book, 2110)

    def test_relabeling_preserves_both_rings(self):
        # Apply the same permutation to both occurrences of each point.
        base = self.raw.index(self.book.data)
        count = 0
        for route in self.plan['routes']:
            vertices = route['points'][:-1]
            for order in permutations(vertices):
                if list(order) == vertices:
                    continue
                swap = dict(zip(vertices, order, strict=True))
                edits = []
                for i, a, b in zip(route['lines'], vertices, route['points'][1:], strict=True):
                    x, y = (a, b)[::self.plan['signs'][i]]
                    edits.extend([(i, 'StartPoint', x, swap[x]), (i, 'EndPoint', y, swap[y])])
                book = self.relink(edits)
                plan = probe.predict(book, 2110)
                groups = probe.match(book, plan, self.st['CATMFBRP'], self.st['CGMGeom'])
                self.assertEqual([p['lines'] for p in groups],
                                 [p['lines'] for p in RECORD['ftc07']['wires']])
                changed = self.raw[:base]+book.data+self.raw[base+len(book.data):]
                with self.assertRaisesRegex(ValueError, 'point assignment'):
                    probe.point_check(changed, plan)
                count += 1
        self.assertEqual(count, 10)

    def test_crossed_vertex_uses_keep_curves_and_labels(self):
        cgm = bytearray(self.st['CGMGeom'])
        self.assertEqual((cgm[341243], cgm[341296]), (11, 9))
        cgm[341243], cgm[341296] = 15, 13
        st = dict(self.st, CGMGeom=bytes(cgm))
        old = wires.membership(self.book, st, 2110)
        sk, = [s for s in lines56.probe(self.raw)['sketches'] if s['lines']]
        ends = {r['ea']: [p['evaluated'] for p in r['endpoints']] for r in sk['lines']}
        self.assertLess(wires.compare_geometry(st, old, ends), 1e-8)
        with self.assertRaisesRegex(ValueError, 'vertex incidence'):
            probe.match(self.book, self.plan, st['CATMFBRP'], st['CGMGeom'])


class TransferTests(TestCase):
    @skipUnless(PARSER and DEV and (Path(DEV)/solver77.DEV[1][0]).is_file(), 'R21 shaft required')
    def test_center_line_closes_a_false_ring(self):
        digest = solver77.DEV[1][0]
        sample = probe.special((Path(DEV)/digest).read_bytes(), digest)
        self.assertEqual(sample, RECORD['shaft'])
        self.assertTrue(sample['raw'][0]['closed'])
        self.assertEqual(sample['omitted'], [43])
        self.assertEqual(sample['wires'][0]['lines'], [39, 37, 34, 31, 27])
        self.assertFalse(sample['wires'][0]['closed'])

    def four_pad(self):
        digest = solver77.DEV[2][0]
        if not DEV or not (Path(DEV)/digest).is_file():
            self.skipTest('R21 four-Pad control required')
        raw = (Path(DEV)/digest).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), digest)
        r = read_regions(raw)
        return r, solver77.Sketches(r[16].payload, 0)

    def test_cyclic_reassignment_keeps_connectivity(self):
        r, book = self.four_pad()
        offsets = (4122, 4268, 4414, 4560)
        codes = [book.data[i] for i in offsets]
        self.assertEqual(codes, [130, 131, 132, 133])
        plan = probe.predict(book, 15)
        for shift in range(1, 4):
            data = bytearray(book.data)
            for i, code in zip(offsets, codes[shift:]+codes[:shift], strict=True):
                data[i] = code
            edited = solver77.Sketches(bytes(data), 0)
            self.assertEqual(plan, probe.predict(edited, 15))
            groups = probe.match(edited, plan, r[23].payload, r[20].payload)
            with self.assertRaisesRegex(ValueError, 'curve endpoint'):
                probe.check_curves(edited, groups, objects(r[20].payload))

    def test_missing_coincidence(self):
        r, book = self.four_pad()
        joins = probe.coincidences(book, 76)
        self.assertEqual(set(joins.pop(109)), {99, 108})
        with patch.object(probe, 'coincidences', return_value=joins):
            plan = probe.predict(book, 76)
        self.assertFalse(plan['routes'][0]['closed'])
        with self.assertRaisesRegex(ValueError, 'merged vertices'):
            probe.match(book, plan, r[23].payload, r[20].payload)

    @skipUnless(CAA, 'requires the H-083 development selection')
    def test_native_wire_counts(self):
        counts = probe.cohort(Path(CAA))
        self.assertEqual(counts, RECORD['caaclean'])
        self.assertEqual(counts['raw_cycles'], 0)
        self.assertEqual(counts['closed_wires'], 47)
        self.assertEqual(counts['section_edges'], 22)
