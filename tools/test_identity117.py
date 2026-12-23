"""Profile identity controls. All edits below are in memory."""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from tools import identity117 as probe, profile107, revisions85

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = json.loads((ROOT/'state/h117.json').read_text())
DEV = os.environ.get('CATRE_DEV83')
PAIR = revisions85.PAIRS['version']


def selection(raw):
    return [(r['operation'], r['profile'], r['sketch_pick'], r['ids']) for r in probe.inspect(raw)]


class IdentityTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'examples/native/K5_11.CATPart').read_bytes()
        cls.pad, cls.pocket = probe.inspect(cls.raw)

    def test_member_and_roster_can_agree_on_another_real_id(self):
        for keys in (('member', 'roster'), ('member', 'roster', 'value')):
            with self.subTest(keys=keys):
                changed = probe._replace(self.raw, self.pad, keys, self.pocket['ids']['header'])
                pad, pocket = probe.inspect(changed)
                self.assertEqual(pocket, self.pocket)
                self.assertEqual((pad['profile'], pad['member_serial'], pad['sketch_pick']),
                                 (33, 15, None))
                self.assertEqual(pad['ids']['member'], pad['ids']['roster'])
                self.assertIn('member != header', pad['problems'])

    def test_four_wrong_copies_escape_history_and_wire(self):
        changed = probe._replace(self.raw, self.pad, probe.SPEC, 70000)
        prior = profile107.inspect(changed)['paths'][0]
        self.assertEqual((prior['sketch'], prior['sketch_id']), (15, 70000))
        pad, pocket = probe.inspect(changed)
        self.assertEqual(pad['problems'], ['member != mode'])
        self.assertIsNone(pad['sketch_pick'])
        self.assertEqual(pocket, self.pocket)

    def test_consistent_rename_and_unsigned_mode_word(self):
        changed = probe._replace(self.raw, self.pad, probe.ALL, 0x80000002)
        pad, pocket = probe.inspect(changed)
        self.assertEqual(set(pad['ids'].values()), {0x80000002})
        self.assertEqual(pad['sketch_pick'], 15)
        self.assertEqual(pocket, self.pocket)

    def test_missing_does_not_count_as_agreement(self):
        for key in probe.ALL:
            for oid in (0, 0xffffffff):
                with self.subTest(key=key, null=oid):
                    pad, pocket = probe.inspect(probe._replace(self.raw, self.pad, (key,), oid))
                    self.assertIsNone(pad['sketch_pick'])
                    self.assertIn('missing '+key, pad['problems'])
                    self.assertEqual(pocket, self.pocket)

    def test_invalid_claim_does_not_hide_correct_pocket(self):
        # Redirect only the member serial to sketch 53. Leave the old ID.
        self.assertEqual(self.raw[17007], 0x90)
        pad, pocket = probe.inspect(self.raw[:17007]+b'\xb6'+self.raw[17008:])
        self.assertIsNone(pad['sketch_pick'])
        self.assertEqual(pad['member_serial'], 53)
        self.assertEqual(pocket, self.pocket)

    def test_keep_h107_structural_checks(self):
        for at, index, reason in ((16810, 0, 'feature list separators'),
                                  (17903, 1, 'prior result link')):
            with self.subTest(at=at):
                changed = self.raw[:at]+b'\x82'+self.raw[at+1:]
                rows = probe.inspect(changed)
                self.assertEqual(rows[index]['problems'], [reason])
                self.assertIsNone(rows[index]['sketch_pick'])
                self.assertIsNotNone(rows[1-index]['sketch_pick'])

    def test_duplicate_mode_id(self):
        other = self.raw[:36428]+pack('<I', 27021)+self.raw[36432:]
        pad, pocket = probe.inspect(other)
        self.assertEqual(pad['problems'], ['ambiguous mode ID'])
        self.assertIsNone(pad['sketch_pick'])
        self.assertEqual(pocket, self.pocket)

    def test_two_intact_claims_still_require_the_right_history(self):
        paths = profile107.inspect(self.raw)['paths']
        a, b = [p['spans'] for p in paths]
        base = read_regions(self.raw)[16].offset
        changed = bytearray(self.raw)
        for k in ('ea', 'oid', 'repeated'):
            profile107._exchange(changed, base, a[k], b[k])
        for row in probe.inspect(bytes(changed)):
            self.assertEqual(len(set(row['ids'].values())), 1)
            self.assertEqual(row['problems'], ['history sketch input'])
            self.assertIsNone(row['sketch_pick'])

    def test_mode_order_and_width_controls(self):
        for name in ('K5_7', 'K5_9', 'K5_11', 'K5_12', 'K5_13'):
            with self.subTest(name=name):
                raw = (ROOT/'examples/native'/(name+'.CATPart')).read_bytes()
                pad, pocket = probe.inspect(raw)
                expected = 55 if name == 'K5_7' else 53
                self.assertEqual((pad['sketch_pick'], pocket['sketch_pick']), (15, expected))
                counts, _ = probe.measure(raw)
                self.assertEqual(counts['conflicts_withheld'], 60)
                self.assertEqual(counts['all_five_consistent'], 2)

    def test_pending_k24_keeps_identity(self):
        from tools import k24
        pending, report = k24.edit(self.raw, 20, epoch=1900000000)
        self.assertTrue(report['stale_features'])
        self.assertEqual(probe.inspect(pending), [self.pad, self.pocket])

    @skipUnless(find_spec('scipy'), 'K20 generation requires SciPy')
    def test_hole_sketches_remain_private(self):
        from tools import k20
        raw = k20.build('base')
        before = selection(raw)
        self.assertEqual([x[:3] for x in before], [(25, 33, 15), (62, 70, 55)])
        self.assertEqual(selection(k20.drive(raw, 118, 50)), before)


@skipUnless(DEV, 'CATRE_DEV83 with the frozen development inputs required')
class DevelopmentTests(TestCase):
    def checked(self, digest):
        raw = (Path(DEV)/digest).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), digest)
        return raw

    def test_secondary_body_owner(self):
        digest, row = next((k, v) for k, v in EXPECTED['examples'].items() if v['body'] == 53)
        raw = self.checked(digest)
        a, b = row['owner']
        self.assertEqual(raw[a:b], pack('<I', 53))
        edited = raw[:a]+pack('<I', 3)+raw[b:]
        for before, after in zip(probe.inspect(raw), probe.inspect(edited), strict=True):
            if before['operation'] == row['operation']:
                self.assertIsNone(after['sketch_pick'])
                self.assertEqual(after['problems'], ['mode owner'])
            else:
                self.assertEqual(after, before)

    @skipUnless(find_spec('catpart') and find_spec('PIL'), 'H-092 reader and Pillow required')
    def test_r21_revision_keeps_five_selections(self):
        from tools import rebuild92
        original, revised = map(self.checked, PAIR)
        rows = selection(original)
        self.assertEqual([r[2] for r in rows], [15, 53, 76, 98, 122])
        self.assertEqual(selection(rebuild92.build(original)), rows)
        self.assertEqual(selection(revised), rows)

    def test_measured_selection(self):
        result = probe.audit(Path(DEV))
        self.assertEqual(result, EXPECTED)
        native = result['caaclean']
        self.assertEqual(native['paths'], 87)
        self.assertEqual(native['secondary_body'], 9)
        self.assertEqual(native['conflicts_withheld'], 87*30)
        self.assertEqual(native['agree_on_first_2'], 87*14)
        self.assertEqual(native['agree_on_first_3'], 87*6)
        self.assertEqual(native['agree_on_first_4'], 87*2)
