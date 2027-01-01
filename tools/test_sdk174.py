"""H-174 public interface, malformed controls and the wrong-slot editor regression."""
from contextlib import redirect_stdout
from dataclasses import FrozenInstanceError, replace
from io import StringIO
import json
from pathlib import Path
from struct import pack
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from catre import sdk, synchro
from catre._framed_graph import _owner, _resolve
from tools import audit165, crosscheck165, editor156, graph174, impact174, pending149
from tools.test_records165 import record

PLATE = Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart'


class PublicReader(unittest.TestCase):
    def test_survey_counts_evidence_and_refusals_separately(self):
        raw = PLATE.read_bytes()
        dialect, counts = graph174.measure(raw)
        self.assertEqual((dialect, counts['read'], counts['values']), ('OSMX', 1, 9))
        self.assertEqual(counts['direct_scalar_inputs_disagreed'], 0)
        self.assertEqual(graph174.measure(b'bad')[1]['refused'], 1)
        comparison = impact174.compare(raw, list(audit165.requests(raw)))
        self.assertEqual((comparison['sdk_exact'], comparison['prior_exact']), (3, 3))
        self.assertEqual(comparison['with_extra'] + comparison['with_missing'], 0)

    def test_examples(self):
        for revision, objects in [(7, 94), (9, 79), (11, 79), (12, 79), (13, 79)]:
            graph = sdk.read(PLATE.with_name(f'K5_{revision}.CATPart'))
            self.assertEqual(len(graph.nodes), objects)
            self.assertEqual(graph.summary()['conflicts'], 0)
            for ref in graph.references:
                for target in ref.targets:
                    self.assertEqual(graph.node(target).serial, target)

    def test_dimensions_and_dependency_are_different(self):
        g = sdk.read(PLATE)
        self.assertEqual((g.dialect, g.version), ('OSMX', 35))
        all_values = g.dimensions(include_compact=True)
        self.assertEqual(g.dimensions(include_unset=True), all_values)
        self.assertEqual([n.scalar.value for n in all_values], [16, 0, 1, 0, 10, 0, 1, 0, 15])
        self.assertEqual(g.summary()['compact_values'], 6)
        self.assertEqual([n.scalar.value for n in g.dimensions()], [16, 10, 15])
        radius, = g.dimensions(under='PRTSketch')
        depth, = g.dimensions(under='Pocket')
        self.assertEqual((radius.role, depth.role), ('Radius', 'Depth'))
        self.assertNotIn(radius, g.dimensions(under='Pocket'))
        self.assertIn('Pocket', [g.node(i).kind for i in g.impact(radius.serial).objects])
        pad, = g.dimensions(under='Pad')
        self.assertEqual([n.kind for n in g.lineage(pad.serial)],
                         ['LENGTH', 'Limit', 'Pad', 'MechanicalTool', 'MechanicalPart'])
        self.assertIn('Length', [r.field for r in g.users(pad.serial)])
        with self.assertRaises(FrozenInstanceError):
            pad.owner = 3
        with self.assertRaises(KeyError):
            g.impact(1000000)

    def test_compare_three_predicted_marker_sets_to_written_bytes(self):
        raw = PLATE.read_bytes()
        g = sdk.decode(raw)
        spec = sdk._specification(raw)
        for n in g.dimensions():
            changed = editor156.edit(raw, n.serial, n.scalar.value+2)
            result = sdk._specification(changed)
            sites = {r.offset for r in g.references if spec[r.offset] != result[r.offset]}
            impact = g.impact(n.serial)
            self.assertEqual({r.offset for r in impact.fields}, sites)
            stale = tuple(s.serial for s in sdk.decode(changed).nodes if s.stale and not g.node(s.serial).stale)
            self.assertEqual(impact.objects, stale)

    def test_cli_summary_and_detailed_views(self):
        def run(*options):
            stream = StringIO()
            with redirect_stdout(stream):
                sdk.main([str(PLATE), *options])
            return json.loads(stream.getvalue())
        report = run()
        self.assertFalse(report['native_edit_verified'])
        self.assertNotIn('graph', report)
        self.assertNotIn('Length', json.dumps(report))
        self.assertEqual(run('--impact', '29')['impact']['objects'], [2, 3, 5, 25, 27, 60])
        self.assertEqual(run('--dimensions', 'Pad')['dimensions'][0]['scalar']['value'], 16)
        self.assertEqual(len(run('--graph')['graph']['references']), report['summary']['references'])

    def test_ambiguous_containers_and_truncated_streams(self):
        raw = PLATE.read_bytes()
        spec = sdk._specification(raw)
        for bad in (b'', raw[:-9], spec[:40]):
            with self.assertRaises(ValueError):
                sdk.decode(bad)
        for bad in (b'', spec[:30], b'????'+spec[4:]):
            with self.assertRaises(ValueError):
                sdk.decode_spec(bad)
        with patch.object(sdk, 'LIMIT', 10), self.assertRaises(ValueError):
            sdk.read(PLATE)
        rows = [('CATStorageProperty', 2, b'CATUnicodeString CATPrtCont', 3, 2),
                ('Cont_A', 2, spec, 4, 2), ('Cont_B', 2, b'other', 5, 2)]
        with patch.object(sdk, 'entries', return_value=rows):
            self.assertEqual(sdk.decode(raw).version, 35)
            rows.append(('Cont_C', 2, spec, 6, 2))
            with self.assertRaisesRegex(ValueError, 'one specification body'):
                sdk.decode(raw)


class Evidence(unittest.TestCase):
    def test_roster_position_is_not_the_owner(self):
        for header in ('12 85 84', '52 85 84 83', '14 01 85 84', '54 01 85 84 83',
                       '1a 85 80 ff ff ff ff 84', '1c 01 85 80 ff ff ff ff 84',
                       '16 85 86 84', '56 85 86 84 83'):
            head = bytes.fromhex(header)
            row = SimpleNamespace(link=0, link_end=13+len(head), data=b'', serial=7)
            self.assertEqual(_owner(bytes(6)+head+bytes(7), row, {2, 3, 4, 7}), 3)
            self.assertIsNone(_owner(bytes(6)+head[:-1]+bytes(7), row, {2, 3, 4, 7}))

    def test_retry_compact_key_after_an_invalid_wide_one(self):
        raw, row = record('fe 32 c0 e7 fe 34 82 e8 c0 17 35 fe fe')
        words = ['input', 'class']
        self.assertEqual(synchro.fields(raw, row, words), [])
        field, = synchro.fields(raw, row, words, retry_invalid=True)
        self.assertEqual((field.name, field.operand), ('input', 1))

    def test_cycle_and_output_link(self):
        a = sdk.Node(1, 'LENGTH', 'A', 2, 0, 10, False)
        b = replace(a, serial=2, owner=1)
        nodes = (a, b, replace(a, serial=3), replace(a, serial=4))
        edges = (sdk.Reference(2, 'input', (1,), 0xd4, 23, 1, 'direct'),
                 sdk.Reference(2, 'result', (3,), 0xd8, 23, 2, 'direct'),
                 sdk.Reference(4, 'list', (3, 1), 0xf4, 23, 3, 'list'),
                 sdk.Reference(1, 'old', (2,), 0xd4, 23, 4, 'direct', stored_only=True))
        g = sdk.Graph('OSMX', 35, nodes, edges)
        self.assertEqual(g.impact(1), sdk.Impact((2, 4), edges[:3]))
        self.assertEqual(g.users(2), ())
        self.assertEqual(g.users(2, include_stored=True), edges[-1:])
        self.assertEqual(_resolve((1, 'x'), {1: a}, {(1, 'x'): (1, 'x')}), ((), 'unresolved'))
        with self.assertRaisesRegex(ValueError, 'cyclic'):
            g.lineage(1)


class WriterSlots(unittest.TestCase):
    def test_decoy_tag_in_input_or_output_preserves_trailer(self):
        raw = PLATE.read_bytes()
        old = raw[:10574]+b'\xe6'+raw[10575:]
        for source, serial, at, requested in [(old, 29, 5446, 20.0), (raw, 64, 9662, 10.0076)]:
            part = pending149.Part(source)
            self.assertEqual(part.header(serial).value_at, at)
            made = editor156.edit(source, serial, requested)
            after = pending149.Part(made)
            self.assertEqual(after.spec[at:at+10], pack('<d', requested)+b'\x81\x49')
            self.assertEqual(after.value(serial), requested)
            self.assertTrue(editor156.verify(source, made, serial, requested)['ok'])
            crosscheck165.Source(source).check(made, serial, requested)

    def test_reject_unsupported_or_nonfinite_slot(self):
        raw = PLATE.read_bytes()
        for start, value in [(10572, b'\xf1'), (10573, pack('<d', float('nan'))), (10581, b'\x12')]:
            bad = raw[:start]+value+raw[start+len(value):]
            self.assertIsNone(sdk.decode(bad).node(29).scalar)
            with self.assertRaises(ValueError):
                editor156.edit(bad, 29, 20)
