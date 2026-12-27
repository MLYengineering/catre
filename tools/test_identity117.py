"""Profile identity controls. All edits below are in memory."""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.construct import frame, integer
from catre.foundation import compact
from catre.graph import compact_at
from catre.spec_stream import HEADER, dictionary, parse, ref, wrap
from tools import exchange119, identity117 as probe, k24, profile107, revisions85

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = json.loads((ROOT/'state/h117.json').read_text())
DEV = os.environ.get('CATRE_DEV83')
PAIR = revisions85.PAIRS['version']


def selection(raw):
    return [(r['operation'], r['profile'], r['sketch_pick'], r['ids']) for r in probe.inspect(raw)]


def nested_control(raw):
    """Reframe K5.11 links in memory. Move each sketch into its operation."""
    regions = read_regions(raw)
    spec = regions[16].payload
    stream = parse(spec)
    links = []
    nested = {15: 25, 53: 60}
    key = ref(stream.words, '_FtrList')
    for row in stream.rows:
        ea = row.serial
        packet = spec[row.link:row.link_end]
        if ea in nested:
            if packet[9:10] != compact(3):
                raise AssertionError('expected one-byte sketch owner')
            packet = packet[:9] + compact(nested[ea]) + packet[10:]
        if ea == 3 or ea in nested.values():
            data = row.data
            if ea == 3:
                members, _ = indexed(data, stream.words, '_FtrList')
                data = key + compact(2) + compact(0) + b''.join(
                    compact(s)+integer(oid) for s, oid in members if s in nested.values())
            else:
                sketch, = [k for k, op in nested.items() if op == ea]
                start = data.index(key)+len(key)
                count, head = compact_at(data, start)
                data = (data[:start] + compact(count+1) + data[head:head+1] + compact(sketch)
                        + compact(0) + data[head+1:])
            packet = frame(9, packet[6:-(len(row.data)+7)] + frame(10, data+b'\xfe'))
        links.append(packet)
    words = ['HybridBody' if k == 'MechanicalTool' else k for k in stream.words]
    objects = spec[stream.first:stream.rows[0].link-6] + frame(8, b''.join(links))
    visuals = spec[stream.last:stream.end-len(dictionary(stream.words))]
    spec = wrap(spec[len(HEADER)+4:stream.first], objects, visuals, words)
    return k24.assemble(regions, {16: spec})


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
        pending, report = k24.edit(self.raw, 20, epoch=1900000000)
        self.assertTrue(report['stale_features'])
        self.assertEqual(probe.inspect(pending), [self.pad, self.pocket])

    def test_nested_sketch_has_four_copies_and_no_body_slot(self):
        data = nested_control(self.raw)
        paths = profile107.inspect(data)['paths']
        self.assertEqual([(p['edges'], p['before']) for p in paths], [(4, None), (2, None)])
        self.assertEqual(profile107.controls(data, paths)['nested_exchange_rejected'], 1)
        for item in probe.inspect(data):
            self.assertTrue(item['nested_sketch'])
            self.assertEqual(set(item['ids']), {'header', 'member', 'value', 'mode'})
            self.assertEqual(item['sketch_pick'], item['member_serial'])
        counts, _ = probe.measure(data)
        self.assertEqual(counts['conflicts_withheld'], 28)
        self.assertEqual(counts['unaffected_picks'], 28)
        self.assertEqual(counts['all_four_consistent'], 2)
        self.assertEqual(exchange119.survey(data)[0]['edge_orders_rejected'], 46)
        self.assertEqual(exchange119.snapshot(data)[60]['circles'], [[0, 0, 0, 15]])
        # Only the specification owner changed. The mode still lists the body.
        bad = bytearray(data)
        pad, pocket = probe.inspect(data)
        lo, hi = pad['mode_owner_span']
        bad[lo:hi] = pack('<I', pad['operation'])
        first, second = probe.inspect(bytes(bad))
        self.assertIsNone(first['sketch_pick'])
        self.assertEqual(first['problems'], ['mode owner'])
        self.assertEqual(second, pocket)

    def test_nested_profile_requires_matching_sync_marker_and_flag(self):
        raw = nested_control(self.raw)
        spec = read_regions(raw)[16]
        pad, pocket = probe.inspect(raw)
        row, = [r for r in parse(spec.payload).rows if r.serial == pocket['profile']]
        header = spec.offset + row.offset + 14
        marker = pocket['spans']['value'][1] + 1
        self.assertEqual((raw[header] & 4, raw[marker]), (0, 0xf4))
        for offsets in ((header,), (marker,), (header, marker)):
            data = bytearray(raw)
            for pos in offsets:
                data[pos] ^= 4 if pos == header else 16
            first, second = probe.inspect(bytes(data))
            self.assertEqual(first, pad)
            if len(offsets) == 1:
                self.assertIsNone(second['sketch_pick'])
                self.assertEqual(second['problems'], ['ProfileList value layout'])
            else:
                self.assertEqual(second, pocket)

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
