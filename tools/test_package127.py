"""One real file-based rebuild per item 5 case, plus geometry-preserving mistakes."""
from dataclasses import replace
from importlib.util import find_spec
import json
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre import advanced, mounting
from catre.check_document import read_regions
from catre.design import Design
from catre.product import Identity
from tools import k11, k12, package127 as kit


class PackageTests(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)/'package'
        cls.report = kit.prepare(cls.folder)
        cls.inputs = {k: (cls.folder/'inputs'/f'{k}.CATPart').read_bytes() for k in kit.CASES}
        cls.targets = {k: (cls.folder/'offline'/f'{k}_edited.CATPart').read_bytes() for k in kit.CASES}
        cls.uid = Identity(1798490000, 27100)

    def test_manifest_and_identities(self):
        report = json.loads((self.folder/'manifest.json').read_text())
        self.assertEqual(self.report, report)
        self.assertFalse(report['catia_tested'])
        frozen = json.loads((kit.ROOT/'state/h127.json').read_text())
        ids = set()
        for key in kit.CASES:
            row = report['cases'][key]
            self.assertTrue(row['matches_fresh_build'] and row['restores_original'])
            for stage, mapping in [('original', self.inputs), ('edited', self.targets)]:
                ids.add(read_regions(mapping[key])[2].name)
                expected = frozen['cases'][key][stage]
                self.assertEqual(row[stage], {k: expected[k] for k in row[stage]})
        self.assertEqual(len(ids), 8)
        with self.assertRaises(ValueError):
            kit.prepare(self.folder)

    def test_k7_new_height_without_source_files(self):
        with patch.object(kit, 'source', side_effect=AssertionError):
            raw = kit.rebuild('K7', self.inputs['K7'], 19.25, self.uid)
        model = advanced.verify(raw)['model']
        self.assertEqual((model.base.height, model.cutter.height), (19.25, 10))
        self.assertEqual(model.cutter, advanced.verify(self.inputs['K7'])['model'].cutter)
        self.assertEqual(kit.rebuild('K7', raw, 22, Identity(1798400000, 12701)), self.targets['K7'])

    def test_k7_stale_support_and_unrelated_mutation(self):
        raw = self.inputs['K7']
        changed = kit.compile_source('K7', kit.source('K7', edited=True),
                                     Identity(1798400000, kit.CASES['K7'].nonce))
        for index in (4, 16, 20, 36):
            r = read_regions(raw)[index]
            mixed = bytearray(raw)
            if index == 4:
                mixed[r.offset + len(r.payload)//2] ^= 1
            else:
                payload = read_regions(changed)[index].payload
                self.assertEqual(len(r.payload), len(payload))
                mixed[r.offset:r.offset+len(payload)] = payload
            with self.subTest(region=index), self.assertRaises(ValueError):
                kit.rebuild('K7', bytes(mixed), 19, self.uid)

    def test_k9_depth_preserves_order_and_through_cuts(self):
        design, _ = mounting.inspect(self.targets['K9'])
        self.assertEqual([o.length for o in design.operations], [24, 11, 24, 24])
        base, window, left, right = design.operations
        swapped = Design(design.sketches.values(), [base, window, replace(left, sketch=right.sketch),
                                                     replace(right, sketch=left.sketch)])
        a, b = [list(kit.moments(d)) for d in (design, swapped)]
        self.assertAlmostEqual(a[-1][0], b[-1][0])
        self.assertEqual(a[-1][1], b[-1][1])
        self.assertGreater(abs(a[-2][0]-b[-2][0]), 1000)
        self.assertEqual([design.sketches[o.sketch].x for o in (left, right)], [-62, 62])
        with self.assertRaises(ValueError):
            kit.rebuild('K9', self.inputs['K9'], 24, self.uid)

    def test_wrong_circle_and_axis_escape_volume(self):
        k11_wrong = k11.rebuild(self.inputs['K11'], self.uid, 'B', radius=4)[0]
        _, data = mounting.inspect(self.inputs['K12'])
        y = data['positions'][0]['axes'][1]
        k12_wrong = k12.drive(self.inputs['K12'], self.uid, y['constraint'], 25)[0]
        for key, wrong, dx in [('K11', k11_wrong, .215045), ('K12', k12_wrong, .055866)]:
            (v, p), (w, q) = [list(kit.moments(mounting.inspect(r)[0]))[-1]
                              for r in (self.targets[key], wrong)]
            self.assertAlmostEqual(v, w)
            self.assertAlmostEqual(q[0]-p[0], dx, places=6)
        _, info = mounting.inspect(self.targets['K12'])
        self.assertEqual(info['positions'][0]['center_mm'], [-63, -40])

    def test_reject_stale_labels_without_publishing(self):
        cases = dict(kit.CASES, K7=replace(kit.CASES['K7'], before=17))
        dest = self.folder/'stale'
        with patch.object(kit, 'CASES', cases), self.assertRaisesRegex(ValueError, 'reverse edit'):
            kit.prepare(dest)
        self.assertFalse(dest.exists())

    def test_refuse_wrong_family_unchanged_or_invalid_edit(self):
        for key, wrong in zip(kit.CASES, ('K9', 'K11', 'K12', 'K7'), strict=True):
            with self.subTest(key=key):
                with self.assertRaises(ValueError):
                    kit.rebuild(key, self.inputs[wrong], kit.CASES[key].after, self.uid)
                for mm in (kit.CASES[key].before, 0, float('nan'), True):
                    with self.assertRaises(ValueError):
                        kit.rebuild(key, self.inputs[key], mm, self.uid)
                with self.assertRaises(ValueError):
                    kit.rebuild(key, self.inputs[key], kit.CASES[key].after,
                                Identity(1798400000, kit.CASES[key].nonce))

    def test_predicted_volume_changes(self):
        for k, change in [('K7', 67200), ('K9', 10080), ('K11', 180*pi), ('K12', 0)]:
            row = self.report['cases'][k]
            self.assertAlmostEqual(row['edited']['volume_mm3']-row['original']['volume_mm3'], change)

    @skipUnless(find_spec('cadquery'), 'CadQuery unavailable')
    def test_independent_solid_stages(self):
        counts = [kit.measure(files[key], kit.source(key, edited=edited), True, False)['cgm_stages_checked']
                  for edited, files in [(False, self.inputs), (True, self.targets)] for key in kit.CASES]
        self.assertEqual(counts, [2, 4, 8, 3]*2)
        # Identical final shape. A different first circular cut must fail at stage three.
        design = kit.source('K9')
        pad, pocket, a, b = design.operations
        swapped = Design(design.sketches.values(), [pad, pocket, replace(a, sketch=b.sketch),
                                                     replace(b, sketch=a.sketch)])
        with self.assertRaisesRegex(ValueError, 'operation 3'):
            kit.measure(self.inputs['K9'], swapped, True, False)

    @skipUnless(find_spec('catpart'), 'external display reader unavailable')
    def test_display_groups_and_swapped_samples(self):
        from tools import audit_display
        for files in (self.inputs, self.targets):
            for key, count in [('K7', 28), ('K9', 420), ('K11', 508), ('K12', 224)]:
                self.assertEqual(audit_display.mesh_readback(files[key])['triangles'], count)
        decode = audit_display.decode_region

        def swapped(node, n):
            slots, rest = decode(node, n)
            return [slots[1], slots[0], *slots[2:]], rest

        with patch.object(audit_display, 'decode_region', swapped), self.assertRaisesRegex(
                ValueError, 'unordered display group'):
            audit_display.mesh_readback(self.inputs['K12'])
