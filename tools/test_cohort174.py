"""H-174. Preserve the development selection and keep H-165 and H-169 separate."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import audit165, graph174

PLATE = (Path(__file__).resolve().parents[1]/'examples/native/K5_13.CATPart').read_bytes()


class Audit(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        digest = sha256(PLATE).hexdigest()
        (self.root/(digest+'.CATPart')).write_bytes(PLATE)
        self.cohort = dict(sha256_of_the_originals_with_a_verified_edit=[digest],
                           edits_verified=2, parts_with_a_verified_edit=1,
                           by_release={'R21': {'verified_parts': 1}})

    def test_gap_does_not_remove_a_byte_check(self):
        base = (1, 0, 0, 0)
        # One fewer link gap cannot cancel a new identifier gap.
        with patch.object(audit165, 'reference_gaps', side_effect=[base, base, (0, 0, 1, 0), base]):
            result = audit165.survey(self.root, self.cohort)
        self.assertTrue(result['matches_cohort'])
        counts = result['by_release']['R21']
        self.assertEqual((counts['selected'], counts['verified'], counts['gap_accepted'],
                          counts['gap_refused'], counts['accepted_parts']), (3, 3, 2, 1, 1))

    def test_failed_byte_check_cannot_be_a_gap_refusal(self):
        check = audit165.Source.check
        calls = []

        def disagree(source, made, serial, value):
            calls.append(serial)
            if len(calls) == 1:
                raise ValueError('unexpected byte')
            return check(source, made, serial, value)

        with patch.object(audit165.Source, 'check', disagree):
            report = audit165.survey(self.root, self.cohort)
        self.assertFalse(report['matches_cohort'])
        self.assertEqual(len(calls), 3)
        self.assertEqual(report['totals']['unconfirmed'], 1)
        self.assertEqual(report['totals']['gap_accepted'], 2)

    def test_every_part_and_release_needs_an_accepted_edit(self):
        self.cohort['edits_verified'] = 0
        with patch.object(audit165, 'reference_gaps', side_effect=[(0,)] + [(1,)]*3):
            self.assertFalse(audit165.survey(self.root, self.cohort)['matches_cohort'])
        self.cohort.update(edits_verified=3, by_release={'R19': {'verified_parts': 1}})
        self.assertFalse(audit165.survey(self.root, self.cohort)['matches_cohort'])

    def test_arbitrary_selection_is_refused_before_opening_inputs(self):
        record = self.root/'survey.json'
        record.write_text('{"survey": {}}')
        with self.assertRaisesRegex(ValueError, '14e6c5e'):
            audit165.cohort_digests(record)
        with patch.object(audit165, 'cohort_digests', return_value=['a'*64]), \
             patch.object(graph174.profile98, 'manifest_rows', return_value=[]):
            with self.assertRaisesRegex(ValueError, 'development manifest'):
                list(graph174.inputs(record))
