"""Independent graph controls on the generated R21 example, no native data."""
from dataclasses import replace
from pathlib import Path
import unittest

from catre.sdk import decode
from tools.verify_graph174 import check, check_spec


class GraphChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()
        cls.graph = decode(cls.raw)

    def test_redundant_reads(self):
        counts = check(self.raw, self.graph)
        self.assertEqual(counts['references_checked'], 143)
        self.assertEqual(counts['scalars_checked'], 3)
        self.assertEqual(counts['compact_scalars_checked'], 6)
        self.assertEqual(counts['scalars_unverified'], 0)
        self.assertEqual(counts['direct_scalar_inputs_checked'], 4)
        self.assertEqual(counts['direct_scalar_inputs_unverified'], 4)
        self.assertFalse(any(k.endswith(('_disagreed', '_extra', '_errors')) for k in counts), counts)
        with self.assertRaises(ValueError):
            check_spec(b'OSMB', self.graph)

    def test_wrong_value_or_location(self):
        nodes = list(self.graph.nodes)
        n = next(i for i, x in enumerate(nodes) if x.scalar and x.scalar.offset is not None)
        value = nodes[n].scalar
        for wrong in (replace(value, offset=value.offset+1), replace(value, value=value.value+1)):
            nodes[n] = replace(nodes[n], scalar=wrong)
            counts = check(self.raw, replace(self.graph, nodes=tuple(nodes)))
            self.assertEqual(counts['scalars_disagreed'], 1)

    def test_invented_offset_or_dropped_compact_value(self):
        nodes = list(self.graph.nodes)
        n = next(i for i, x in enumerate(nodes) if x.serial == 32)
        value = nodes[n].scalar
        for wrong in (replace(value, offset=nodes[n].end-1), replace(value, value=None), replace(value, value=1)):
            nodes[n] = replace(nodes[n], scalar=wrong)
            self.assertEqual(check(self.raw, replace(self.graph, nodes=tuple(nodes)))['compact_scalars_disagreed'], 1)

    def test_e6_inside_binary64_does_not_move_the_slot(self):
        # The second byte inside the number could look like a scalar tag
        # only nine bytes before the end, including the 81 49 trailer.
        site = 5127 + 5446
        self.assertEqual(self.raw[site+1], 0)
        changed = self.raw[:site+1] + b'\xe6' + self.raw[site+2:]
        graph = decode(changed)
        value = graph.node(29).scalar
        self.assertEqual((value.offset, value.value), (5446, 16.000000000209184))
        checked = check(changed, graph)
        self.assertEqual(checked['scalars_disagreed'], 0)
        self.assertEqual(checked['scalars_with_decoy_tag'], 1)

    def test_same_marker_wrong_scalar(self):
        # In this generated file only. Redirect the Pad limit from the
        # 16 mm length to the Pocket's 10 mm length. Retain the original
        # synchronized operand, both scalar values, body and display.
        self.assertEqual(self.raw[16918], 0x9e)
        bad = self.raw[:16918] + b'\xc1' + self.raw[16919:]
        other = decode(bad)
        for graph, serial, value in ((self.graph, 29, 16), (other, 64, 10)):
            ref, = (r for r in graph.references if r.source == 27 and r.field == 'Length')
            self.assertEqual(ref.targets, (serial,))
            self.assertEqual(graph.node(serial).scalar.value, value)
            self.assertEqual(ref.offset, 5291)
            self.assertEqual(ref.conflict, graph is other)
            self.assertEqual(ref in graph.impact(serial).fields, graph is self.graph)
        counts = check(bad, other)
        self.assertEqual(counts['scalars_disagreed'], 0)
        self.assertEqual(counts['direct_scalar_inputs_disagreed'], 1)
        self.assertEqual(counts['references_disagreed'], 0)

        # A stale input may legitimately retain the former operand.
        # This second mutation tests that condition in isolation.
        open_site = 5127 + 5291
        self.assertEqual(bad[open_site], 0xd4)
        stale = bad[:open_site] + b'\xc4' + bad[open_site+1:]
        graph = decode(stale)
        ref, = (r for r in graph.references if r.source == 27 and r.field == 'Length')
        self.assertFalse(ref.conflict)
        self.assertNotIn(ref, graph.impact(64).fields)
        counts = check(stale, graph)
        self.assertEqual(counts['direct_scalar_inputs_disagreed'], 0)
        self.assertEqual(counts['direct_scalar_inputs_checked'], 3)

    def test_wrong_owner_at_unchanged_roster(self):
        nodes = tuple(replace(n, owner=62) if n.serial == 29 else n for n in self.graph.nodes)
        counts = check(self.raw, replace(self.graph, nodes=nodes))
        self.assertEqual(counts['owners_disagreed'], 1)
        self.assertEqual(counts['direct_scalar_inputs_disagreed'], 0)

    def test_reference_site_and_marker(self):
        edges = list(self.graph.references)
        i = next(i for i, e in enumerate(edges) if not e.stored_only)
        edges[i] = replace(edges[i], marker=edges[i].marker ^ 16)
        counts = check(self.raw, replace(self.graph, references=tuple(edges)))
        self.assertEqual(counts['references_disagreed'], 1)
        edges.pop(i)
        counts = check(self.raw, replace(self.graph, references=tuple(edges)))
        self.assertEqual(counts['references_disagreed'], 1)
