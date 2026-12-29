"""H-146 inputs. Needs SciPy for the builders. No CATIA session ran."""
from hashlib import sha256
from importlib.util import find_spec
import json
import struct
from unittest import SkipTest, TestCase, main

from tools import bold146, profile98
from tools.bold146 import PAIRS, PATCHES, RECORD


class RecordTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads(RECORD.read_text(encoding='ascii'))

    def test_patch_values_are_plain_bytes_and_distinct(self):
        seen = set()
        for patch in PATCHES:
            old, new = patch.access['from_mm'], patch.access['to_mm']
            for value in (old, new)+((old/2, new/2) if patch.half else ()):
                raw = bytes.fromhex(bold146.double_hex(value))
                self.assertEqual(struct.unpack('<d', raw)[0], value)
                self.assertTrue(all(b < 0x80 for b in raw))
            self.assertEqual(old == new, patch.count == 0, patch.key)
            seen.add(old)
            # The part is built with numbers that cannot be taken for the one that is replaced.
            others = [float(x) for x in __import__('re').findall(r'-?\d+\.\d+', patch.build)]
            self.assertNotIn(old, others)
            self.assertNotIn(new, others)
            self.assertNotIn(old/2, others)
        with self.assertRaises(bold146.Refused):
            bold146.double_hex(27.8125)

    def test_patch_volumes(self):
        rows = self.record['patches']
        self.assertEqual((rows['p_pad']['volume_before_mm3'], rows['p_pad']['volume_after_mm3']), (140625.0, 164625.0))
        self.assertEqual(rows['p_identity']['volume_before_mm3'], rows['p_identity']['volume_after_mm3'])
        for key, row in rows.items():
            if key != 'p_identity':
                self.assertGreater(abs(row['volume_before_mm3']-row['volume_after_mm3']), 100, key)

    def test_plate_prediction_matches_the_manifest(self):
        for name in ('E01', 'E02'):
            for side in ('original', 'edited'):
                values = dict(radius=15, depth=10)
                if side == 'edited':
                    values['radius' if name == 'E01' else 'depth'] = PAIRS[name]['to_mm']
                want = PAIRS[name][side]
                got = bold146.plate(values['radius'], values['depth'])
                self.assertAlmostEqual(got['volume_mm3'], want['volume_mm3'], places=6)
                self.assertAlmostEqual(got['centroid_mm'][2], want['centroid_mm'][2], places=8)

    def test_which_pairs_are_mixed(self):
        mixed = {row['pair'] for row in self.record['mixed'].values()}
        self.assertEqual(len(mixed), 31)
        # A thread depth is not mixed: the solid would not show the answer.
        self.assertEqual(self.record['not_mixed'], ['E14'])
        self.assertEqual(mixed | {'E14'}, set(PAIRS))
        self.assertEqual(len({PAIRS[p]['family'] for p in mixed}), 13)
        # Twelve of them have a display of another length than their original. Only the specification moves.
        grown = [row['pair'] for row in self.record['mixed'].values() if row['display_grows_by']]
        self.assertEqual(grown, ['E09', 'E16', 'E18', 'E20', 'E22', 'E24', 'E26', 'E27', 'E28', 'E31', 'E32'])


class BuildTests(TestCase):
    @classmethod
    def setUpClass(cls):
        if find_spec('scipy') is None:
            raise SkipTest('SciPy is needed to build the parts')
        cls.record = json.loads(RECORD.read_text(encoding='ascii'))
        cls.mixed = bold146.mixed()
        cls.sweep = bold146.sweep()

    def test_the_record_reproduces(self):
        self.assertEqual(bold146.summary(), self.record)
        self.assertIs(self.record['catia_tested'], False)

    def test_a_mixed_part_is_the_original_with_another_specification(self):
        identities = set()
        for name, (raw, pair, _) in self.mixed.items():
            self.assertEqual(sha256(raw).hexdigest(), self.record['mixed'][name]['sha256'])
            streams = {e['type']: e['payload'] for e in profile98.catalog(raw)[0]}
            row = PAIRS[pair]
            self.assertEqual(len(raw), row['original']['bytes'], name)
            identities.add(sha256(streams['CATProdCont']).hexdigest())
        # One identity for each, and none of them that of a pair part.
        self.assertEqual(len(identities), len(self.mixed))

    def test_the_sweep(self):
        self.assertEqual(len(self.sweep), 8)
        digests = set()
        for name, (raw, radius, depth) in self.sweep.items():
            row = self.record['sweep'][name]
            self.assertEqual((sha256(raw).hexdigest(), len(raw)), (row['sha256'], 63418))
            self.assertLess(depth, 16)
            self.assertLess(2*radius, 80)
            digests.add(row['sha256'])
        self.assertEqual(len(digests), 8)
        self.assertEqual([r['refused'] for r in self.record['refused_offline']],
                         ['unsupported depth', 'invalid cylinder dimensions in mm'])


if __name__ == '__main__':
    main()
