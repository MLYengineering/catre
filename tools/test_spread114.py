"""H-114 controls for disjoint branches, stale values and malformed references."""
from collections import Counter
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.synchro import Field, State
from tools import spread114 as probe

DEV = os.environ.get('CATRE_DEV48')
RECORDED = json.loads((Path(__file__).resolve().parents[1]/'state/h114.json').read_text())
HAS_SHAFT = DEV and (Path(DEV)/probe.solver77.DEV[1][0]).is_file() and find_spec('catpart')


class LocalTests(TestCase):
    def test_only_a_validated_argument_list_can_extend_the_rule(self):
        for kind, name, typ, empty, eligible in [
                (Field, 'paramin', 11, False, False),
                (probe.FormulaInput, 'paramin', 11, False, True),
                (probe.FormulaInput, 'paramin', 11, True, False),
                (probe.FormulaInput, 'paramout', 11, False, False),
                (probe.FormulaInput, 'paramin', 7, False, False)]:
            with self.subTest(kind=kind, name=name, typ=typ, empty=empty):
                self.assertEqual(kind(name, 19, 0xf4, typ, empty, 0).reference, eligible)

    def test_first_argument_reaches_dimension_via_valby(self):
        # The value terminal only identifies the second input. Both must propagate.
        state = State(b'', {}, [])
        state.rows = dict.fromkeys((1, 2, 7, 9))  # Bounds the traversal depth.
        state.fields = {
            7: [probe.FormulaInput('paramin', 2, 0xf4, 11, False, 0),
                Field('paramout', 9, 0xe8, 11, False, 1)],
            9: [Field('Valby', 7, 0xd4, 0x17, False, 2)]}
        state.links = {7: dict(paramin=[1, 2], paramout=[9]), 9: dict(Valby=7)}
        for source in (1, 2):
            cleared, stale, _ = state.spread(source)
            self.assertEqual(set(cleared), {(7, 'paramin'), (9, 'Valby')})
            self.assertEqual(stale, {7, 9})
        state.links[7]['paramin'] = [2]
        self.assertEqual(state.spread(1)[1], set())
        state.links[9].clear()
        self.assertEqual(state.spread(2)[1], {7})

    @skipUnless(find_spec('scipy'), 'K20 builds require SciPy')
    def test_hole_regeneration_changes_records_outside_the_marker_path(self):
        for case in probe.k20.CASES:
            with self.subTest(case=case):
                trials = probe.hole(case)
                if case == 'base':
                    self.assertEqual(trials, RECORDED['k20'])
                self.assertEqual([row['source'] for row in trials], [117, 119])
                for row in trials:
                    self.assertEqual(set(row['flags']), {2, 3, 5, 82, 83, 93, row['constraint']})
                    self.assertEqual(row['rebuilt_records'], [88, 108, row['source']])
                    self.assertEqual(row['outside_reach'], [88, 108])

    @skipUnless(DEV and all((Path(DEV)/d).is_file() for d in probe.revisions85.PAIRS['plate']),
                'H-087 plate saves required')
    def test_native_pending_plate(self):
        self.assertEqual(probe.plate(Path(DEV)), dict(source=29, matched_markers=29, matched_flags=16))


@skipUnless(HAS_SHAFT, 'H-048 shaft and pinned catpart-parser required')
class ShaftTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = probe.shaft_stream(Path(DEV))
        cls.report = probe.shaft(cls.data)

    def test_all_six_pairs_and_the_known_cancellation(self):
        self.assertEqual(self.report, RECORDED['shaft'])
        expected = {17: [45, 55], 18: [47], 19: [49, 55], 20: [51]}
        self.assertEqual({t['source']: t['lengths'] for t in self.report['trials']}, expected)
        for t in self.report['trials']:
            self.assertEqual(t['baseline'], dict(error='missing indirect result'))
            self.assertEqual(t['solver_only'], [t['source']])
            self.assertEqual(t['arithmetic'], expected[t['source']])
            self.assertTrue({21, 22, 79, 81} <= set(t['flags']))
            self.assertIn(80, t['reached'])
        pair = self.report['cancellation']
        self.assertEqual((pair['reached'], pair['arithmetic']), ([45, 49, 55], [45, 49]))

    def test_last_argument_alone_hides_one_dependency(self):
        book = probe.solver77.Sketches(self.data, 0)
        sketch, = book.all()
        state = probe.project(book, sketch)
        self.assertEqual(state.links[75]['paramin'], [17, 19])
        state.links[75]['paramin'] = [19]
        self.assertNotIn(55, state.spread(17)[2])
        self.assertIn(55, state.spread(19)[2])
        self.assertIn(55, probe.changed_lengths(book, [55], {17: 1}))

    def test_geometry_records_break_the_original_flag_rule(self):
        rule = self.report['input_rule']
        self.assertEqual(rule['tested'], 47)
        self.assertEqual(Counter(f['kind'] for f in rule['failures']), {'2DPoint': 5, '2DLine': 6})
        for failure in rule['failures']:
            (name, at), = failure['open_inputs']
            self.assertEqual((name, self.data[at:at+2]), ('DataBloc', b'\xe4\x07'))
            self.assertEqual(self.data[failure['header']] & 4, 0)

    def test_broken_tag_terminal_and_output_at_equal_values(self):
        # Fixed positions in the pinned logical specification. No document is written.
        for pos, reason in [(14524, 'relation argument'), (11216, 'paramin value'),
                            (11293, 'relation descriptor'), (11829, 'profile identity')]:
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, reason):
                bad = bytearray(self.data)
                bad[pos] ^= 1
                probe.shaft(bytes(bad))
        bad = bytearray(self.data)
        self.assertNotEqual(bad[14321], bad[14543])
        bad[14321], bad[14543] = bad[14543], bad[14321]
        with self.assertRaisesRegex(ValueError, 'relation output'):
            probe.shaft(bytes(bad))

    def test_indirect_result_and_root_markers(self):
        for pos, mask, reason in [
                (2927, 1, 'result identity'), (3132, 1, 'result identity'),
                (2929, 16, 'result identity'), (3134, 16, 'result identity'),
                (1986, 16, 'result roster'), (2905, 16, 'result roster')]:
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, reason):
                bad = bytearray(self.data)
                bad[pos] ^= mask
                probe.shaft(bytes(bad))
