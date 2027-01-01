"""H-159 companion · Through result ancestry after removing either Hole, with no display dependency."""
from dataclasses import replace
from unittest import TestCase

from catre import k13, mixed_geometry
from catre.construct import Block
from catre.feature_groups import compose
from catre.lineage import confirmed
from catre.pocket import Plate
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from catre.through63 import Through


class SurvivorHistory(TestCase):
    uid = Identity(1797811200, 19001)
    stock = Block(140, 80, 16)
    holes = Through(-44, 21, 10), Through(38, -16, 10)

    def build(self, slot, pocket=None):
        hole = self.holes[slot-1]
        spec = compose(self.stock, identity=self.uid.sketch, pocket=pocket,
                       hole=hole, positioned=True, slot=slot)
        j = mixed_geometry.journal(pocket or self.stock, hole)
        saved = replace(self.uid, epoch=self.uid.epoch+self.uid.elapsed)
        cgm = cgm_stream(j, saved.epoch, saved.uid(0x100))
        return spec, j, cgm, mixed_geometry.history(cgm, spec, self.uid, j)

    def test_bare_survivor_matches_k14_except_for_feature_addresses(self):
        for slot, hole in enumerate(self.holes, 1):
            with self.subTest(slot=slot):
                spec, j, cgm, graph = self.build(slot)
                free = compose(self.stock, identity=self.uid.sketch, hole=hole)
                ref = k13.journal(self.stock, hole.section(), through=True)
                self.assertEqual(j.encode(), ref.encode())
                original = k13.history(cgm, free, self.uid, ref)
                old, cells, suffix = read_graph(original)
                # The centered stock places two extra rows before the Hole group.
                moved = {k: replace(s, feature=s.feature+2) if s.feature > 52 else s
                         for k, s in old.items()}
                self.assertEqual(read_graph(graph), (moved, cells, suffix))
                self.assertEqual(sum(a != b for a, b in zip(original, graph, strict=True)), 11)
                pad, survivor = confirmed(spec, graph)
                self.assertEqual((survivor.prior, survivor.operation, survivor.result,
                                  survivor.sketch), (pad.result, 66, 67, 79))

    def test_replaced_caps_and_only_one_through_wall(self):
        for pocket in (None, Plate(self.stock, 15, 10)):
            for slot in (1, 2):
                with self.subTest(slot=slot, pocket=bool(pocket)):
                    spec, j, cgm, graph = self.build(slot, pocket)
                    prior, survivor = confirmed(spec, graph)[-2:]
                    self.assertEqual(survivor.prior, prior.result)
                    scopes, cells, _ = read_graph(graph)
                    final, = (s for s in scopes.values() if s.flag and s.inputs)
                    self.assertEqual((final.feature, final.body), (survivor.result, j.ids['solid']))
                    tool, previous = final.inputs
                    self.assertEqual(scopes[previous].feature, prior.result)
                    self.assertEqual(scopes[tool].feature, survivor.operation)
                    top, bottom, wall_a, wall_b, *carried = final.nodes
                    caps = (48, 86) if pocket else (48, 49)
                    self.assertEqual((cells[top].parents, cells[bottom].parents),
                                     ((caps[0],), (caps[1],)))
                    self.assertEqual(set(carried), set(scopes[previous].nodes)-set(caps))
                    self.assertEqual([cells[i].owner for i in (wall_a, wall_b)], [tool, tool])
                    self.assertEqual(len(final.nodes), 11 if pocket else 8)

    def test_reject_stale_second_stage_in_either_direction(self):
        spec, single, cgm, _ = self.build(2)
        pair = compose(self.stock, identity=self.uid.sketch, hole=self.holes[0],
                       second=self.holes[1], positioned=True)
        double = mixed_geometry.journal(self.stock, *self.holes)
        with self.assertRaisesRegex(ValueError, 'Hole history count'):
            mixed_geometry.history(cgm, pair, self.uid, single)
        with self.assertRaisesRegex(ValueError, 'Hole history count'):
            mixed_geometry.history(cgm_stream(double, self.uid.epoch, self.uid.uid(0x100)),
                                   spec, self.uid, double)
