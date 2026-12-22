"""Identifier and body tag renewal. Synthetic controls need no external file."""
import json
import os
from pathlib import Path
from unittest import TestCase, main, skipUnless

from tools.renewal87 import PAIRS, audit, compare, renewed, stamp_move

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
DEV = os.environ.get('CATRE_DEV48')
HAS_PAIRS = DEV and all((Path(DEV)/digest).is_file() for pair in PAIRS.values() for digest in pair)


class SyntheticTests(TestCase):
    def test_same_file(self):
        raw = (NATIVE/'K5_9.CATPart').read_bytes()
        report = compare(raw,raw)
        self.assertEqual([r['operation'] for r in report['operations']],[25,60])
        self.assertFalse(any(r['identifiers_renewed'] or r['tags_renewed'] for r in report['operations']))
        self.assertEqual((report['changed_identifiers'],report['changed_stamps']),({},0))

    def test_channels_are_independent(self):
        # K5.11 relocates every identifier and keeps the stored bodies of K5.9.
        a,b = [(NATIVE/(n+'.CATPart')).read_bytes() for n in ('K5_9','K5_11')]
        rows = compare(a,b)['operations']
        self.assertTrue(all(r['identifiers_renewed'] and not r['tags_renewed'] for r in rows))

    def test_partial_renewal_and_missing_record(self):
        self.assertTrue(renewed({1:5,2:6},{1:7,2:8},(1,2)))
        for second in ({1:7,2:6},{1:7}):
            with self.assertRaises(ValueError):
                renewed({1:5,2:6},second,(1,2))

    def test_stamp_move(self):
        words = ['a','ShowNoShowStamp','b','_UpdateRegister','c']
        self.assertEqual(stamp_move(words),['a','b','_UpdateRegister','ShowNoShowStamp','c'])


@skipUnless(HAS_PAIRS,'six local R21 development inputs required')
class PairTests(TestCase):
    def test_snapshot(self):
        report = audit(Path(DEV))
        self.assertEqual(report,json.loads((ROOT/'state/h087.json').read_text()))
        counts = {k:[sum(r[c] for r in v['operations']) for c in ('identifiers_renewed','tags_renewed')]
                  for k,v in report.items()}
        self.assertEqual(counts,dict(plate=[0,0],version=[5,5],business=[0,0]))
        self.assertEqual(report['business']['h085_rules'],dict(common_words=191,stamp_move_holds=True,
            unchanged_order_holds=False,fields=23,changed_markers=0,changed_operands=0))
        self.assertEqual(list(report['business']['changed_identifiers']),['2'])


if __name__=='__main__':
    main()
