"""H-184 · Trace the generating edges through retained rounded Pad and Hole walls."""
from struct import pack_into
from unittest import TestCase

from catre import mixed_geometry, rounded_history, rounded_spec, section_cgm
from catre.construct import Block
from catre.lineage import confirmed
from catre.product import Identity
from catre.results import cgm_stream
from catre.scope import read_graph
from tools.test_section_solid181 import block


UID = Identity(1600000000, 18004)


def build(count=4, radius=2.):
    plan = block(count, radius)
    spec = rounded_spec.compose(Block(36.3, 29., 6.), identity=UID.sketch, plan=plan)
    journal = section_cgm.journal(plan)
    cgm = cgm_stream(journal, UID.epoch+UID.elapsed, UID.uid(0x100))
    return cgm, spec, rounded_history.history(cgm, spec, UID, journal)


class RoundedHistory(TestCase):
    def test_solid_chain_and_wall_generators(self):
        for n in range(1, 5):
            with self.subTest(count=n):
                cgm, spec, graph = build(n)
                seen = rounded_history.verify(cgm, spec, graph)
                self.assertEqual((seen['scope_count'], seen['cell_count']), (10+11*n, 45+33*n))
                self.assertEqual(seen['face_counts'], tuple(range(10, 11+2*n, 2)))
                self.assertEqual(len(set(seen['wall_parents'])), 8)
                self.assertEqual(len(set(seen['result_bodies'])), n+1)
                edited, changed, other = build(n, 2.5)
                self.assertNotEqual(spec, changed)
                self.assertNotEqual(cgm, edited)
                self.assertEqual(graph, other)
                self.assertEqual(rounded_history.verify(edited, changed, other), seen)

    def test_substitute_another_quarter_with_the_same_radius(self):
        cgm, spec, graph = build()
        scopes, cells, _ = read_graph(graph)
        pad, = [s for s in scopes.values() if s.feature == 25]
        a, b = (cells[i] for i in pad.nodes[2:5:2])
        corrupt = bytearray(graph)
        # Both arcs still have a wall. Only the pairing is wrong.
        for target, wrong in ((a, b), (b, a)):
            pack_into('<I', corrupt, target.offset+16, wrong.parents[0])
        self.assertEqual(confirmed(spec, graph), confirmed(spec, corrupt))
        with self.assertRaisesRegex(ValueError, 'wrong Pad wall parent'):
            rounded_history.verify(cgm, spec, corrupt)

    def test_stale_cap_target_on_the_same_plane(self):
        cgm, spec, graph = build()
        scopes, cells, _ = read_graph(graph)
        stages = {s.feature:s for s in scopes.values()}
        outputs = [stages[s.result] for s in confirmed(spec, graph)]
        corrupt = bytearray(graph)
        # Keep the last exit on the correct plane but point to the result
        # from two steps back, skipping a bore.
        exit_face = cells[outputs[-1].nodes[0]]
        pack_into('<I', corrupt, exit_face.offset+16, outputs[-3].nodes[0])
        with self.assertRaisesRegex(ValueError, 'Hole cap ancestry'):
            rounded_history.verify(cgm, spec, corrupt)

    def test_equal_bores_cannot_trade_their_sections(self):
        cgm, spec, graph = build()
        scopes, cells, _ = read_graph(graph)
        stages = {s.feature:s for s in scopes.values()}
        _, a, b, *_ = confirmed(spec, graph)
        corrupt = bytearray(graph)
        for original, wrong in ((a, b), (b, a)):
            section = stages[original.sketch]
            tool = stages[original.operation]
            # Swap section owners, tool inputs and wall parents. Each feature
            # still finds its expected serial, attached to the other ZX wire.
            pack_into('<I', corrupt, section.offset+21, wrong.sketch)
            pack_into('<I', corrupt, tool.offset+46+4*len(tool.nodes), stages[wrong.sketch].serial)
            for wall in tool.nodes[2:]:
                pack_into('<I', corrupt, cells[wall].offset+16, stages[wrong.sketch].nodes[0])
        self.assertEqual(confirmed(spec, graph), confirmed(spec, corrupt))
        with self.assertRaisesRegex(ValueError, 'section differs from wall'):
            rounded_history.verify(cgm, spec, corrupt)

    def test_rectangular_writer_stays_narrow(self):
        cgm, spec, _ = build()
        with self.assertRaisesRegex(ValueError, 'cell count'):
            mixed_geometry.history(cgm, spec, UID, section_cgm.journal(block()))
