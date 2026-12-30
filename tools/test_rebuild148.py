"""H-148. Check the mixed report against all completions of missing observations."""
from collections import Counter, defaultdict
from itertools import product
import json
from unittest import TestCase

from tools import session2 as reader
from tools.test_session2 import report_text

STEPS = ('opened', 'updated', 'touched', 'rebuilt')
ACTIONS = ('open', 'update', 'touch', 'force')
CREDIT = ('open', 'update', 'touch', 'off_on', 'never')
CASES = {c.key: c for run in reader.cases() for c in run}


def histories():
    """Independent oracle. Hide any subset of a complete trace, allowing reversals."""
    possible = defaultdict(set)
    for values in product('ON', repeat=4):
        full = ''.join(values)
        first = CREDIT[(full+'N').index('N')]
        for mask in product((True, False), repeat=4):
            partial = ''.join(v if show else '?' for v, show in zip(full, mask))
            possible[partial].add(first)
    return possible


def measurements(pair, trace):
    """Hide both readings, except that a translation keeps its unchanged volume."""
    key = 'm_'+pair.lower()
    row = reader.PAIRS[pair]
    move = row['original']['volume_mm3'] == row['edited']['volume_mm3']
    data = {key+'.begin': '1', key+'.end': 'complete'}
    for stage, action, marker in zip(STEPS, ACTIONS, trace, strict=True):
        data[key+'.'+action] = 'done'
        prefix = key+'.'+stage
        solid = row['original' if marker == 'O' else 'edited']
        data[prefix+'.volume'] = str(solid['volume_mm3']*1e-9)
        data[prefix+'.cog'] = ' '.join(map(str, solid['centroid_mm']))
        if marker == '?':
            data[prefix+'.cog'] = 'unmeasurable'
            if not move:
                data[prefix+'.volume'] = 'unmeasurable'
    return data


def audit():
    """Run the same matrix against the original or corrected reader. No native input."""
    counts = Counter()
    for trace, possible in histories().items():
        obs = {}
        for pair in reader.MIXED:
            obs.update(measurements(pair, trace))
        report = reader.read_mixed(obs, CASES)
        for case in report['cases']:
            counts['pair_traces'] += 1
            if len(possible) == 1:
                counts['unique'] += 1
                counts['unique_correct'] += case['rebuilt_by'] in possible
            else:
                counts['ambiguous'] += 1
                counts['unsupported_step'] += case['rebuilt_by'] != 'not_measured'
        # All pairs have the same trace. One group verdict per trace.
        summary = reader.conclusions(report, {'cases': []}, {'cases': [], 'holds': [], 'fails': []})
        expected = {'O': False, 'N': True, '?': None}[trace[1]]
        counts['update_verdicts'] += 1
        counts['wrong_update_verdict'] += summary['plain_update_is_enough'] is not expected
    return dict(sorted(counts.items()))


def replay(trace='ONNN', changes=None):
    obs = reader.parse_report(report_text(first=[c for c in CASES.values() if c.kind == 'mixed'],
                                          second=[c for c in CASES.values() if c.key.startswith('f_m_')]))
    obs.update(measurements('E27', trace))
    for key, value in (changes or {}).items():
        if value is None:
            obs.pop(key, None)
        else:
            obs[key] = value
    bold = reader.judge(obs)['bold']
    mixed = bold['stored_solid']
    case, = [c for c in mixed['cases'] if c['pair'] == 'E27']
    return case, mixed, bold['conclusions']


class RebuildTests(TestCase):
    def test_first_match_over_all_completions(self):
        record = json.loads((reader.ROOT/'state/h148.json').read_text(encoding='ascii'))
        counts = audit()
        self.assertEqual(counts, record['after'])
        self.assertEqual(counts['pair_traces'], 31*3**4)
        self.assertEqual(counts['unique_correct'], counts['unique'])
        self.assertEqual(counts['unsupported_step'], 0)
        self.assertEqual(counts['wrong_update_verdict'], 0)

    def test_missing_measurement_cannot_identify_a_later_action(self):
        for trace, first, at_update, gap in [('?NNN', 'update', True, 'opened'),
                                             ('O?NN', 'touch', None, 'updated'),
                                             ('OO?N', 'off_on', False, 'touched'),
                                             ('O?OO', None, None, 'updated')]:
            with self.subTest(trace=trace):
                row, group, summary = replay(trace)
                self.assertEqual(row['first_seen'], first)
                self.assertTrue(row['attribution_gap'].startswith(gap))
                self.assertEqual(row['rebuilt_by'], 'not_measured')
                self.assertIs(summary['plain_update_is_enough'], at_update)
                self.assertIsNone(summary['stored_solid_is_not_needed'])
                self.assertNotIn('E27', group['rebuilt_and_kept_after_restart'])

    def test_a_failed_action_is_not_a_trigger_or_a_refutation(self):
        for trace, action in [('OONN', 'touch'), ('OOON', 'force'), ('OOOO', 'force')]:
            with self.subTest(trace=trace):
                row, _, summary = replay(trace, {'m_e27.'+action: 'failed'})
                self.assertEqual(row['rebuilt_by'], 'not_measured')
                self.assertEqual(row['attribution_gap'], action+' failed')
                self.assertIs(summary['plain_update_is_enough'], False)
                self.assertIsNone(summary['stored_solid_is_not_needed'])
        row, _, summary = replay(changes={'m_e27.update': None})
        self.assertEqual(row['attribution_gap'], 'update not confirmed')
        self.assertIsNone(summary['plain_update_is_enough'])

    def test_wrong_axis_and_reversal(self):
        y = reader.PAIRS['E28']['edited']
        row, _, summary = replay(changes={'m_e27.updated.cog': ' '.join(map(str, y['centroid_mm']))})
        self.assertEqual(row['solid']['updated'], 'neither')
        self.assertEqual(row['rebuilt_by'], 'not_measured')
        self.assertIs(summary['plain_update_is_enough'], False)
        row, group, summary = replay('NONN')
        self.assertEqual(row['rebuilt_by'], 'open')
        self.assertIs(summary['plain_update_is_enough'], False)
        self.assertNotIn('E27', group['rebuilt_and_kept_after_restart'])

    def test_all_cases_for_a_positive_and_one_case_for_a_negative(self):
        missing = {'m_e27.begin': None, 'm_e27.end': None, 'm_e27.skip': 'no_input'}
        row, _, summary = replay(changes=missing)
        self.assertIsNone(row['rebuilt_by'])
        self.assertIsNone(summary['plain_update_is_enough'])
        self.assertIsNone(summary['stored_solid_is_not_needed'])
        _, _, summary = replay(changes={**missing, **measurements('E28', 'OOOO')})
        self.assertIs(summary['plain_update_is_enough'], False)
        self.assertIs(summary['stored_solid_is_not_needed'], False)

    def test_complete_restart_requires_the_save_and_both_runs(self):
        for key, value in [('m_e27.rebuilt.saved', None), ('m_e27.reopen', None),
                           ('m_e27.final.saved', None), ('m_e27.end', 'stopped'),
                           ('f_m_e27.open', None), ('f_m_e27.end', 'crashed')]:
            with self.subTest(key=key):
                row, group, summary = replay(changes={key: value})
                self.assertEqual(row['rebuilt_by'], 'update')
                self.assertFalse(row['restart_complete'])
                self.assertNotIn('E27', group['rebuilt_and_kept_after_restart'])
                self.assertIsNone(summary['stored_solid_is_not_needed'])


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
