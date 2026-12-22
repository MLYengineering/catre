"""Regression and collision tests for the observed CGM layout."""
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.scope import allocations, unpack
from tools.revisions85 import PAIRS
from tools.shape88 import _journal, _trims, audit, cohort, predict, renew

ROOT = Path(__file__).resolve().parents[1]
PAIR = os.environ.get('CATRE_DEV48')
COHORT = os.environ.get('CATRE_DEV83')
REPORT = json.loads((ROOT/'state/h088.json').read_text(encoding='utf-8'))


class SyntheticTests(TestCase):
    def test_roundtrip_control_and_reject_wrong_chain(self):
        for name in ('K5_7', 'K5_9', 'K5_11'):
            with self.subTest(name=name):
                doc = (ROOT/'examples/native'/f'{name}.CATPart').read_bytes()
                raw = read_regions(doc)[20].payload
                book = objects(raw)
                frames = list(allocations(raw))
                self.assertEqual(_journal(raw, frames, book, {k: k for k in book}),
                                 raw[frames[0].start:frames[-1].end])
                with self.assertRaises(ValueError):
                    predict(doc)


@skipUnless(PAIR and all((Path(PAIR)/d).is_file() for d in PAIRS['version']), 'local version pair')
class VersionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.second = [(Path(PAIR)/d).read_bytes() for d in PAIRS['version']]

    def test_timing_separate_from_geometry(self):
        report = audit(Path(PAIR))
        self.assertEqual(report, REPORT['version'])
        self.assertEqual(report['matching'], report['allocations'])
        self.assertEqual(report['source_only_differences'], [report['timestamp'][0]])
        self.assertTrue(report['with_elapsed_equal'])
        with self.assertRaises(ValueError):
            predict(self.second)

    def test_other_height_and_same_value_at_fixed_wall(self):
        # The two last circular cuts are centered at Y = 25. Neither moves.
        proposal = predict(self.first, height=28)
        self.assertNotEqual(proposal, predict(self.first))
        self.assertEqual(_trims(proposal, 28)['0.0,-20.0,r10.0'], [0, 28])
        tags = renew(self.first)
        book = objects(proposal)
        for t in (1310, 1311):
            self.assertEqual(unpack(book[tags[t]][1], 8, 'd')[0], 25)

    def test_tampered_envelope_and_seam(self):
        source = read_regions(self.first)[20]
        seam, = [f for f in allocations(source.payload) if f.tag == 776]
        for offset, message in [(70, 'allocation envelope'), (seam.end-12, 'vertical endpoint')]:
            with self.subTest(offset=offset):
                damaged = bytearray(self.first)
                damaged[source.offset+offset] ^= 1
                with self.assertRaisesRegex(ValueError, message):
                    predict(bytes(damaged))

    def test_invalid_inputs(self):
        for options in (dict(height=25), dict(height=float('nan')), dict(elapsed=-1),
                        dict(elapsed=2**32)):
            with self.assertRaises(ValueError):
                predict(self.first, **options)


class CohortTests(TestCase):
    @skipUnless(COHORT and all((Path(COHORT)/digest).is_file() for digest in
                               json.loads((ROOT/'state/h083_before.json').read_text())['files']),
                'set CATRE_DEV83 for the frozen H-083 selection')
    def test_unchanged_journal(self):
        self.assertEqual(cohort(Path(COHORT)), REPORT['noop'])
