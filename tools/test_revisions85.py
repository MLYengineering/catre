"""Controls for the R21 paired-save audit. No altered document is written."""
import json
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre.foundation import compact
from catre.spec_stream import ref
from tools.mixed55 import Experiment
from tools.revisions85 import PAIRS, PARAMETER, audit, compare, parameter, predict, references, scan


DEV = os.environ.get('CATRE_DEV48')
HAS_PAIRS = DEV and all((Path(DEV)/digest).is_file() for pair in PAIRS.values() for digest in pair)


class MarkerTests(TestCase):
    def test_initial_long_and_delimited_short_keys(self):
        words = [str(i) for i in range(210)]
        # The second FE must not initiate a second parse at key 202.
        value = (ref(words, '204')+compact(27023)+bytes.fromhex('e8d41737fefe')+
                 bytes.fromhex('e482e8c41737fefe')+
                 ref(words, '3')+compact(1365)+bytes.fromhex('e8d81737fefefe'))
        fields = scan(value, 42, words)
        self.assertEqual(list(fields), ['204', '176', '3'])
        self.assertEqual([f.first for f in fields.values()], [True, False, False])
        self.assertEqual([f.operand for f in fields.values()], [27023, 1, 1365])
        self.assertEqual([value[f.offset-42] for f in fields.values()], [212, 196, 216])

    def test_duplicate_and_nonfield(self):
        packet = bytes.fromhex('3482e8c81737fefe')
        self.assertFalse(scan(b'\x01'+packet, 0, ['key']))
        self.assertFalse(scan(packet[:-1], 0, ['key']))
        with self.assertRaisesRegex(ValueError, 'ambiguous field'):
            scan(packet*2, 0, ['key'])


@skipUnless(HAS_PAIRS, 'four local R21 development inputs required')
class PairTests(TestCase):
    @classmethod
    def setUpClass(cls):
        folder = Path(DEV)
        cls.report = audit(folder)
        cls.raw = {name: tuple((folder/d).read_bytes() for d in pair) for name, pair in PAIRS.items()}

    def test_snapshot_and_coverage(self):
        recorded = Path(__file__).resolve().parents[1]/'state'/'h085.json'
        self.assertEqual(self.report, json.loads(recorded.read_text()))
        plate, version = self.report['plate'], self.report['version']
        self.assertEqual((len(plate['changed']), len(version['changed'])), (27, 13))
        self.assertEqual([p['fields']-p['initial_fields'] for p in (plate, version)], [183, 95])
        self.assertEqual(version['common_bodies'], {'values': {'exact':145, 'changed':56},
                                                    'links': {'exact':145, 'changed':28}})
        self.assertEqual(version['reverse_common_mismatch'], [141, 142])

    def test_swap_stale_marks_preserving_counts(self):
        a, b = self.raw['plate']
        fields, _ = references(Experiment(b))
        x, y = (fields[25, name].offset for name in ('EndLimit', 'StartLimit'))
        self.assertEqual((b[x], b[y]), (0xc4, 0xd4))
        bad = bytearray(b)
        bad[x], bad[y] = b[y], b[x]
        with self.assertRaisesRegex(ValueError, 'keyed packet prediction'):
            compare(a, bytes(bad), True, predict(Experiment(a), True))

    def test_swap_compact_targets_preserving_marker_counts(self):
        a, b = self.raw['version']
        fields, _ = references(Experiment(b))
        x, y = (fields[ea, name].offset-3 for ea, name in [(25, 'EndLimit'), (27, 'Length')])
        self.assertEqual((b[x:x+2], b[y:y+2]), (compact(1512), compact(1508)))
        bad = bytearray(b)
        bad[x:x+2], bad[y:y+2] = b[y:y+2], b[x:x+2]
        with self.assertRaisesRegex(ValueError, 'keyed packet prediction'):
            compare(a, bytes(bad), False, predict(Experiment(a), False))

    def test_wrong_height_string_or_field_order(self):
        a, b = self.raw['version']
        e = Experiment(b)
        offset = e.base+e.nodes[29].payload
        token, end = parameter(e, 146)['value_key']
        plan = predict(Experiment(a), False)
        start = self.report['version']['changed']['25.EndLimit'][1]-4
        x, y = b[start:start+9], b[start+9:start+18]
        self.assertEqual((x[:1], y[:1]), (ref(e.w, 'EndLimit'), ref(e.w, 'ResultOUT')))
        for reason, bad in [
            ('height prediction', b[:offset]+pack('<d', 25)+b[offset+8:]),
            ('parameter value', b[:token]+ref(e.w, PARAMETER)+b[end:]),
            ('values prediction', b[:start]+y+x+b[start+18:])]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                compare(a, bad, False, plan)
