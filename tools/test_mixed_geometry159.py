"""H-159 · Verify the bare Pad and both through stages without a display or SciPy."""
from dataclasses import replace
from unittest import TestCase

from catre import k13, mixed_geometry
from catre.cgm_check import check_solid, objects
from catre.construct import Block
from catre.feature_groups import compose
from catre.k4 import shell_check
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import allocations, read_graph
from catre.through63 import Through


class BareHistory(TestCase):
    uid = Identity(1797811200, 19001)
    stock = Block(140, 80, 16)
    first = Through(-44, 21, 10)
    second = Through(38, -16, 10)

    def build(self, second):
        j = mixed_geometry.journal(self.stock, self.first, second)
        saved = replace(self.uid, epoch=self.uid.epoch+self.uid.elapsed)
        cgm = cgm_stream(j, saved.epoch, saved.uid(0x100))
        spec = compose(self.stock, identity=self.uid.sketch, hole=self.first,
                       second=second, positioned=True)
        return j, spec, cgm, mixed_geometry.history(cgm, spec, self.uid, j)

    def test_two_holes_own_two_sections_and_two_successive_results(self):
        j, spec, cgm, history = self.build(self.second)
        self.assertEqual(len(j.items), len(list(allocations(cgm))))
        self.assertFalse({'cut_circle', 'cut2_circle', 'cut_sketch'} & j.ids.keys())
        self.assertEqual([(s.operation, s.result, s.sketch) for s in confirmed(spec, history)],
                         [(25, 26, 15), (66, 67, 79), (105, 106, 118)])
        scopes, cells, _ = read_graph(history)
        self.assertEqual([s.feature for s in scopes.values() if s.flag], [9, 11, 13, 106])
        self.assertEqual(len(check_solid(cgm, scopes[54].body)), 6)
        book = objects(cgm)
        for n, result, reverse in [(1, 109, {107, 108, 111}),
                                   (2, 166, {107, 108, 164, 165, 168})]:
            bits = {int.from_bytes(cells[i].details[-5:-1], 'little'): int(i in reverse)
                    for i in scopes[result].nodes}
            topo = shell_check(book, scopes[result].body, self.stock, bits, n, n)
            self.assertEqual((topo['faces'], topo['euler']), (6+2*n, 2-2*n))
        # Both top and bottom trims replace the most recent caps.
        self.assertEqual([cells[i].parents for i in (110, 111, 162, 163, 167, 168)],
                         [(48,), (49,), (110,), (111,), (110,), (111,)])
        self.assertEqual([cells[i].parents for i in (107, 108, 164, 165)],
                         [(101,), (101,), (158,), (158,)])
        self.assertEqual(set(scopes[109].nodes) & set(scopes[166].nodes),
                         {50, 51, 52, 53, 107, 108})

    def test_first_result_is_the_complete_k14_journal(self):
        single = k13.journal(self.stock, self.first.section(), through=True)
        j, _, old, graph = self.build(self.second)
        first = read_graph(graph)[0][109].body
        self.assertEqual(first, single.ids['solid'])
        self.assertTrue(j.encode().startswith(single.encode()))
        _, _, new, updated = self.build(replace(self.second, diameter=14))
        end = next(row.end for row in allocations(old) if row.tag == first)
        self.assertEqual(old[:end], new[:end])
        self.assertNotEqual(old[end:], new[end:])
        self.assertEqual(graph, updated)

    def test_refuse_pocket_history_and_bad_pair(self):
        j, _, cgm, _ = self.build(self.second)
        stale = compose(self.stock, identity=self.uid.sketch, pocket=Plate(self.stock, 15, 10),
                        hole=self.first, second=self.second, positioned=True)
        with self.assertRaisesRegex(ValueError, 'Pocket history count'):
            mixed_geometry.history(cgm, stale, self.uid, j)
        for bad in (False, self.first, Through(-34, 21, 10), Through(68, 20, 10)):
            with self.subTest(second=bad), self.assertRaises(ValueError):
                mixed_geometry.journal(self.stock, self.first, bad)
