"""H-134. Synthetic controls, then optional tests of the authorized local returns."""
from collections import Counter
from dataclasses import replace
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.construct import frame
from catre.spec_stream import ref
from catre.synchro import parts
from tools import accept106, audit83, di54, limits134 as limits, regen133 as r, transfer86
from tools.bore56 import trims
from tools.mixed55 import Experiment

ROOT = Path(__file__).resolve().parents[1]
COUNTS = json.loads((ROOT/'state/h134.json').read_text())
RUN = os.getenv('CATRE_RUN134')
DEV = os.getenv('CATRE_DEV83')


class Controls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = r.k513.build(18)[0]

    def setUp(self):
        self.snap = r.pad125.Snapshot(self.raw)
        self.e = e = self.snap.e
        self.types = [e.rows[i] for i in sorted(e.group('PrismLimitType'))]
        self.params = [row for row in e.rows.values() if row.kind in limits.KINDS]

    def mark(self, rows, value):
        b = bytearray(self.e.s)
        for row in rows:
            b[row.end-1] = value
        self.e.s = bytes(b)

    def test_synthetic_long_frame_only_qualifies_as_a_reference(self):
        # Exercise the decoded frame reader only. No file is written or resized.
        e = self.e
        i, = e.group('MechanicalPart')
        root = e.rows[i]
        self.assertEqual(limits.plate(self.snap, 18), 0x49)
        self.mark(self.params, 0x92)
        record = frame(5, e.s[root.offset+6:root.end-6]+b'\xfe\xf6'+bytes(range(16)))
        e.rows[i] = replace(root, offset=len(e.s), end=len(e.s)+len(record))
        e.s += record
        self.assertEqual(limits.plate(self.snap, 18, reference=True), 0x92)
        for radius, reference in [(18, False), (15, True)]:
            with self.assertRaisesRegex(ValueError, 'outside saved reference'):
                limits.plate(self.snap, radius, reference=reference)
        self.mark(self.types, 0x49)
        with self.assertRaisesRegex(ValueError, 'trailer disagrees'):
            limits.plate(self.snap, 18, reference=True)

    def test_identical_limit_and_document_wide_corruption(self):
        self.assertEqual((len(self.types), len(self.params)), (4, 19))
        for rows in (self.types, self.params, [self.params[0]]):
            for value in (0x92, 0):
                self.mark(rows, value)
                with self.assertRaisesRegex(ValueError, 'trailer disagrees'):
                    limits.plate(self.snap, 18, reference=True)
                self.mark(rows, 0x49)

    def test_every_limit_rejects_another_value_key_tag_or_trailer(self):
        e = self.e
        for row in self.types:
            for back, bad in [(3, 0x82), (3, 0x83), (3, 0x84), (2, 0x82),
                              (4, ref(e.w, 'Boolean')[0]), (5, 0x82)]:
                broken = bytearray(self.raw)
                broken[e.base+row.end-back] = bad
                with self.subTest(back=back, value=bad, row=row.serial), self.assertRaises(ValueError):
                    limits.plate(r.pad125.Snapshot(bytes(broken)), 18, reference=True)
            with self.assertRaises(ValueError):
                limits.packet(e.s, replace(row, end=row.end-1), e.w)

    def test_parameter_agreement_does_not_replace_ownership(self):
        e = self.e
        i = e.link(e.chain[0].operation, 'EndLimit', 'Limit')
        j = e.link(e.chain[0].operation, 'StartLimit', 'Limit')
        row = e.rows[i]
        self.assertTrue(row.data.endswith(ref(e.w, 'Type')+bytes([129+e.fields(i)['Type']])))
        broken = bytearray(self.raw)
        broken[e.base+row.link_end-2] = 129+e.fields(j)['Type']
        with self.assertRaisesRegex(ValueError, 'limit ownership'):
            limits.plate(r.pad125.Snapshot(bytes(broken)), 18, reference=True)

    def test_repeated_count_and_inactive_limit_fields(self):
        e = self.e
        i = e.link(e.chain[0].operation, 'EndLimit', 'Limit')
        body, offset = e.value(i)
        for key in ('_FtrList', 'Init', 'NewLength', 'NewType'):
            value, = [v for k, v in r.saved122.items(e.s, e.rows[i], e.w) if k == key]
            token = ref(e.w, key)+value
            self.assertEqual(body.count(token), 1)
            broken = bytearray(self.raw)
            broken[offset+body.index(token)+len(ref(e.w, key))] ^= 1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'limit attributes'):
                limits.plate(r.pad125.Snapshot(bytes(broken)), 18, reference=True)

    def test_hidden_header_and_member_ids_are_zero(self):
        e = self.e
        op = e.chain[0].operation
        end = e.link(op, 'EndLimit', 'Limit')
        start = e.link(op, 'StartLimit', 'Limit')
        row = e.rows[end]
        base = row.link_end-1-len(row.data)
        targets = (e.fields(end)['Type'], e.fields(start)['Length'])
        headers = [parts(e.s, e.rows[i])[0]+15 for i in targets]
        for pos in (base+4, base+6, *headers):
            self.assertEqual(e.s[pos], 0x81)
            broken = bytearray(self.raw)
            broken[e.base+pos] = 0x82
            with self.subTest(pos=pos), self.assertRaises(ValueError):
                r._synchronized(bytes(broken), 18, reference=True)

    def test_volume_and_root_controls(self):
        for kind in ('VOLUME', 'MechanicalPart'):
            row, = [self.e.rows[i] for i in self.e.group(kind)]
            b = bytearray(self.e.s)
            b[row.end-(1 if kind == 'VOLUME' else 6)] ^= 1
            with self.assertRaises(ValueError):
                limits.predict(bytes(b), self.e.rows, self.e.w)


def check_markers(raw, expected):
    s = read_regions(raw)[16].payload
    rows, words, *_ = di54.graph(s)
    marker = limits.predict(s, rows, words)
    packets = [limits.packet(s, row, words) for row in rows.values() if row.kind in limits.KINDS]
    if marker != expected or {p[-1] for p in packets} != {marker}:
        raise ValueError('marker prediction')
    return len(packets)


@skipUnless(RUN, 'authorized R21 return')
class Returns(TestCase):
    def read(self, folder, name):
        raw = r.returned.read(Path(RUN)/folder/name, r.MAX_BYTES)
        self.assertTrue(isinstance(raw, bytes))
        return raw

    def twin(self, state):
        return self.read('step1_twin', f'twin_{state}.CATPart')

    def test_root_prediction_on_controls_and_other_twin_states(self):
        controls = [self.twin(n) for n in ('resave', 'pending', 'updated')]
        for label, src, dest in r.saved122.PAIRS:
            ladder = label.startswith('l')
            controls.append((ROOT/'examples'/('ladder' if ladder else 'native')/src).read_bytes())
            if ladder:
                controls.append(self.read('step2_ladder', dest))
        further = [self.twin(n) for n in ('first', 'pocket_off', 'all_off', *r.twin96.STAGES)]
        for label, group in [('short_controls', controls), ('further_twins', further)]:
            count = sum(check_markers(x, 0x49) for x in group)
            self.assertEqual(dict(files=len(group), parameter_rows=count), COUNTS[label])

    @skipUnless(find_spec('catpart'), 'pinned mesh reader')
    def test_updated_saves_against_reconstruction(self):
        built, _ = r.rebuild(self.twin('resave'), self.twin('pending'))
        refs = {dest: self.read('step2_ladder', dest) for key, _, dest in r.saved122.PAIRS
                if key.startswith('k')}
        refs.update({f: self.read('step3-4_accept', f) for f in r.returned.SAVES})
        record = COUNTS['generated_saves']
        self.assertEqual(len(refs), record['references'])
        self.assertEqual(sum(check_markers(x, 0x92) for x in refs.values()), record['parameter_rows'])
        clean = 0
        for name, raw in refs.items():
            with self.assertRaisesRegex(ValueError, 'outside saved reference'):
                r._synchronized(raw, 18)
            result = r.compare(built, raw)
            self.assertEqual(result['matched_allocations'], record['matched_allocations_per_file'])
            self.assertEqual(result['matched_edges'], record['matched_edges_per_file'])
            self.assertEqual(result['display_clean'], name in (accept106.REOPENED, accept106.FRESH))
            clean += result['display_clean']
            if not result['display_clean']:
                self.assertTrue(result['mesh']['dup_pin'])
            if find_spec('cadquery'):
                self.assertEqual(r.solid_check(raw, 18), [0, 0])
        self.assertEqual((clean, len(refs)-clean), (record['clean'], record['warning']))


@skipUnless(DEV, 'local H-083 development files')
class Development(TestCase):
    def test_nondefault_pocket_against_trimmed_rims(self):
        totals = Counter()
        rims = []
        for digest, _, raw in audit83.inputs(Path(DEV)):
            try:
                s = read_regions(raw)[16].payload
                rows, w, *_ = di54.graph(s)
            except ValueError:
                totals['unreadable'] += 1
                continue
            totals['readable'] += 1
            totals['parameter_rows'] += check_markers(raw, 0x49)
            for i, row in rows.items():
                if row.kind != 'PrismLimitType':
                    continue
                tags, value, _ = limits.packet(s, row, w)
                if limits.dimension(tags, value):
                    totals['dimension_form'] += 1
                    continue
                totals['other_form'] += 1
                self.assertEqual((tags, value), (b'\x81\x92\x82', b'\x84'))
                e = Experiment(raw)
                step, = [op for op in e.chain if op.kind == 'Pocket'
                         and e.fields(e.link(op.operation, 'EndLimit', 'Limit'))['Type'] == i]
                sk, = [x for x in r.sketch_links94.scan(raw)['sketches'] if x['ea'] == step.sketch]
                circle, = sk['circles']
                self.assertEqual((*circle['xy'], circle['radius']), transfer86.THROUGH)
                if digest in transfer86.PAIRS['version']:
                    height = (25, 31)[transfer86.PAIRS['version'].index(digest)]
                    wall, = [w for w in trims(raw) if (*w['xy'], w['radius']) == transfer86.THROUGH]
                    self.assertEqual(wall['trim_z'], [0, height])
                    rims.append(wall['trim_z'][1])
        self.assertEqual(dict(totals, version_rims_mm=sorted(rims)), COUNTS['development'])
