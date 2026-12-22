"""Serial, face, slot and visibility controls for H-089. Damaged inputs stay in memory."""
from dataclasses import replace
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.lineage import confirmed
from catre.scope import count, read_graph
from tools import history89 as h

ROOT = Path(__file__).resolve().parents[1]
STATE = json.loads((ROOT/'state/h089.json').read_text())
NATIVE = ROOT/'examples/native'
DEV = os.getenv('CATRE_DEV48')
COHORT = os.getenv('CATRE_DEV83')
HAS_VERSION = DEV and all((Path(DEV)/k).is_file() for k in h.PAIRS['version'])
HAS_PAIRS = DEV and all((Path(DEV)/k).is_file() for pair in h.PAIRS.values() for k in pair)


def exchange(raw, a, b):
    return raw[:a]+raw[b:b+4]+raw[a+4:b]+raw[a:a+4]+raw[b+4:]


class SyntheticTests(TestCase):
    def test_examples(self):
        actual = h.controls()
        self.assertEqual(actual, STATE['controls'])
        for report in actual.values():
            self.assertEqual(len(report['differences']), 2)
            self.assertEqual(report['order_only']['ownership_agrees'], 3)
            self.assertEqual(report['renumber_owned']['ownership_agrees'], 4)

    def test_history_round_trip_and_consistent_parentage(self):
        source = (NATIVE/'K5_11.CATPart').read_bytes()
        regions = read_regions(source)
        data = regions[23].payload
        scopes, cells, end = read_graph(data)
        self.assertEqual(h._serialize(count(data, 3), scopes.values(), cells.values(), data[end:]), data)
        edited = h.project_order(source)
        new, updated, _ = read_graph(edited)
        self.assertEqual(edited[end:], data[end:])
        self.assertEqual(scopes.keys(), new.keys())
        self.assertEqual(cells.keys(), updated.keys())

        def ancestors(group):
            return {h._tag(c): (c.owner, tuple(h._tag(group[i]) for i in c.parents))
                    for c in group.values()}

        self.assertEqual(ancestors(cells), ancestors(updated))
        start = regions[23].offset
        control = source[:start]+edited+source[start+len(edited):]
        self.assertEqual(h.project_order(control), edited)

    def test_mode_reprojection_on_examples(self):
        for name in ('K5_9', 'K5_11'):
            source = (NATIVE/(name+'.CATPart')).read_bytes()
            ids = h.revisions85.headers(h.Experiment(source))
            data = read_regions(source)[30].payload
            self.assertEqual(h._modes(data, ids, ids), data)
            with self.assertRaisesRegex(ValueError, 'mode IDs'):
                h._modes(data, ids | {2: ids[2]+1}, ids)

    def test_slot_models(self):
        self.assertGreater(h._slot_evidence([], [7, 8, 3, 5])['affine_matches'], 0)
        self.assertEqual(h._slot_evidence([], [5, 6, 7, 4, 3, 2])['affine_matches'], 0)
        with self.assertRaisesRegex(ValueError, 'invalid slot'):
            h._reorder([], (1,), 1)


@skipUnless(HAS_VERSION, 'local version pair required')
class PairTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, cls.target = [(Path(DEV)/k).read_bytes() for k in h.PAIRS['version']]
        cls.layout = h.measured_layout(cls.source, cls.target)

    def test_prediction_then_measured_replay(self):
        raw = h.predict(self.source)
        r = read_regions(self.target)
        for key in (26, 30):
            self.assertEqual(raw[key], r[key].payload)
        self.assertNotEqual(raw[23], r[23].payload)
        replay = h.predict(self.source, layout=self.layout, epoch=self.layout.stamps[0][0])
        self.assertEqual(replay, {i: r[i].payload for i in (23, 26, 30)})
        with self.assertRaisesRegex(ValueError, 'invalid save timestamps'):
            h.predict(self.source, layout=self.layout, epoch=0)
        with self.assertRaisesRegex(ValueError, 'invalid slot permutation'):
            h.predict(self.source, layout=replace(self.layout, cell_order=(0,)*len(self.layout.cell_order)))

    def test_swap_invisible_to_lineage(self):
        for raw in (self.source, self.target):
            r = read_regions(raw)
            spec = r[16].payload
            scopes, _, _ = read_graph(r[23].payload)
            pad, = [s for s in scopes.values() if s.feature == 25]
            pos = r[23].offset + pad.offset + 30
            bad = exchange(raw, pos, pos+4)
            self.assertEqual(confirmed(spec, read_regions(bad)[23].payload),
                             confirmed(spec, r[23].payload))
            if raw is self.source:
                with self.assertRaisesRegex(ValueError, 'ambiguous cell order|shell face order'):
                    h.predict(bad)
            else:
                with self.assertRaisesRegex(ValueError, 'unexplained history difference'):
                    h.measured_layout(self.source, bad)

    def test_visible_roster_and_modes(self):
        r = read_regions(self.source)
        for key, offset in ((26, 32), (30, 72)):
            pos = r[key].offset+offset
            bad = bytearray(self.source)
            bad[pos] ^= 1
            with self.assertRaisesRegex(ValueError, 'source visible bodies|source mode vectors'):
                h.predict(bytes(bad))

    def test_swapped_face_tags(self):
        r = read_regions(self.source)
        scopes, cells, _ = read_graph(r[23].payload)
        pad, = [s for s in scopes.values() if s.feature == 25]

        def position(i):
            c = cells[i]
            return r[23].offset + c.offset + 16+4*len(c.parents)+len(c.details)-5

        a, b = map(position, pad.nodes[:2])
        with self.assertRaisesRegex(ValueError, 'shell face order'):
            h.predict(exchange(self.source, a, b))


class TransferTests(TestCase):
    @skipUnless(HAS_PAIRS, 'six local R21 development inputs required')
    def test_snapshot(self):
        self.assertEqual(h.audit(Path(DEV)), STATE['streams'])

    @skipUnless(COHORT and all((Path(COHORT)/digest).is_file() for digest in
                               json.loads((ROOT/'state/h083_before.json').read_text())['files']),
                'set CATRE_DEV83 to the H-083 selection')
    def test_node_order(self):
        self.assertEqual(h.cohort(Path(COHORT)), STATE['order'])
