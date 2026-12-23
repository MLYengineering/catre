"""Offline R21 controls. Never write a modified part."""
from hashlib import sha256
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack_into
from unittest import TestCase, skipUnless

from catre.cgm_check import objects, payload
from catre.check_document import read_regions
from catre.scope import allocations, read_graph
from tools import exchange119 as probe, identity117, profile107, renewal87

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV83')


class SyntheticTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT/'examples/native/K5_11.CATPart').read_bytes()
        cls.base = probe.snapshot(cls.raw)

    def test_two_id_changes_without_a_switch(self):
        older = probe.snapshot((ROOT/'examples/native/K5_9.CATPart').read_bytes())
        pad, pocket = probe.compare(older, self.base)
        self.assertEqual(pad['selection'], 'ID changed')
        self.assertIsNone(pad['equal_circles'])
        self.assertEqual(pocket, dict(operation=60, selection='ID changed', equal_circles=True))
        self.assertEqual([x[60]['ids']['header'] for x in (older, self.base)], [4169, 27055])

    def test_rename_only_one_target(self):
        data = identity117._replace(self.raw, identity117.inspect(self.raw)[1], identity117.ALL, 70000)
        pad, pocket = probe.compare(self.base, probe.snapshot(data))
        self.assertEqual((pad['selection'], pocket['selection']), ('same target', 'ID changed'))

    def test_unstable_anchors_are_not_exchanges(self):
        def changed(**kw):
            return {**self.base, 60: dict(self.base[60], **kw)}
        for key in ('sketch', 'input', 'support', 'stamp'):
            result = probe.compare(self.base, changed(**{key: 999}))
            self.assertEqual(result[1]['selection'], 'ambiguous')
        for key in ('body', 'kind', 'op_stamp', 'profile'):
            with self.assertRaisesRegex(ValueError, 'operation anchor'):
                probe.compare(self.base, changed(**{key: 999}))
        with self.assertRaisesRegex(ValueError, 'operation sets'):
            probe.compare(self.base, {60: self.base[60]})

    def test_same_local_circle_on_displaced_plane(self):
        region = read_regions(self.raw)[20]
        plane = self.base[60]['plane']
        frame, = [f for f in allocations(region.payload) if f.tag == plane]
        data = payload(objects(region.payload), plane, 39)
        offset = region.offset+frame.end-len(data)+16
        buf = bytearray(self.raw)
        pack_into('<d', buf, offset, 2.0)
        after = probe.snapshot(bytes(buf))
        self.assertEqual(after[60]['circles'], [[0, 0, 2, 15]])
        self.assertEqual(probe.compare(self.base, after)[1],
                         dict(operation=60, selection='same target', equal_circles=False))
        pack_into('<d', buf, offset, float('nan'))
        with self.assertRaisesRegex(ValueError, 'nonfinite placement'):
            probe.snapshot(bytes(buf))

    def test_old_checks_accept_edge_permutation(self):
        h = read_regions(self.raw)[23]
        scopes, cells, _ = read_graph(h.payload)
        support, = [q for q in scopes.values() if q.feature == self.base[60]['support']]
        a, b = [profile107._edge_span(cells[k]) for k in support.nodes[-2:]]
        buf = bytearray(self.raw)
        profile107._exchange(buf, h.offset, a, b)
        self.assertEqual(identity117.inspect(bytes(buf)), identity117.inspect(self.raw))
        with self.assertRaisesRegex(ValueError, 'support face or ordered boundary'):
            probe.snapshot(bytes(buf))

    @skipUnless(find_spec('scipy'), 'K20 generation requires SciPy')
    def test_k20_offset_keeps_two_private_supports(self):
        from tools import k20
        raw = k20.build('base')
        moved = k20.drive(raw, 118, 50)
        for part in (raw, moved):
            counts, pairs = probe.survey(part)
            self.assertEqual(counts, dict(Pad=1, Pocket=1, Hole=2, edge_orders_rejected=92))
            self.assertFalse(pairs)
        self.assertEqual(probe.snapshot(raw), probe.snapshot(moved))


@skipUnless(DEV, 'local H-083 inputs required')
class DevelopmentTests(TestCase):
    def test_version_exchange_and_stale_support(self):
        for digest in renewal87.PAIRS['version']:
            raw = (Path(DEV)/digest).read_bytes()
            self.assertEqual(sha256(raw).hexdigest(), digest)
            stages = dict(probe._stages(raw, 106, 130))
            for stage, reason in [('selection', 'history sketch input'),
                                  ('wire', 'wire support identity'),
                                  ('support_body', 'support face or ordered boundary')]:
                with self.assertRaisesRegex(ValueError, reason):
                    probe.snapshot(stages[stage])
            before = probe.snapshot(raw)
            for stage in ('complete', 'same_ids'):
                after = probe.snapshot(stages[stage])
                self.assertEqual([after[i]['sketch'] for i in (106, 130)], [122, 98])
                self.assertEqual([after[i]['input'] for i in (106, 130)], [179, 142])
                for i in (106, 130):
                    self.assertEqual(after[i]['ids'] == before[i]['ids'], stage == 'same_ids')
                    self.assertEqual(after[i]['circles'], before[i]['circles'])
                for i in (25, 60, 83):
                    self.assertEqual(after[i], before[i])

    def test_frozen_audit(self):
        report = probe.audit(Path(DEV))
        self.assertEqual(report, json.loads((ROOT/'state/h119.json').read_text()))
        self.assertEqual(report['native_supports'], dict(readable_files=37, unsupported_files=3,
                                                         Pad=52, Pocket=35, Hole=20, MechanicalTool=8))
        self.assertEqual(report['in_memory_edge_orders_rejected'], 115*23)
        self.assertEqual(len(report['in_memory_exchanges']), 4)
        picks = [row for rows in report['native_pairs'].values() for row in rows]
        self.assertEqual([r['selection'] for r in picks], ['same target']*8)
        self.assertEqual(sum(r['equal_circles'] is True for r in picks), 5)
