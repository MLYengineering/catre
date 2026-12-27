"""FTC-07 Fill controls. The optional CLI check needs a local cadmpeg build."""
from importlib.util import find_spec
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from examples.interop import ftc_fill as probe

FTC = os.getenv('CATRE_NIST_FTC07')
CLI = os.getenv('CATRE_CADMPEG')


def report(message):
    code = dict(namespace='catia', code=probe.WARNING)
    note = dict(code=dict(value=code), message=message)
    return dict(status='ok', decode_report=dict(transfer=dict(kind='design'), losses=[note]))


class ReadingTests(TestCase):
    def test_digest_before_reader(self):
        with patch.object(probe, 'cadmpeg') as run:
            with self.assertRaisesRegex(ValueError, 'pinned FTC'):
                probe.compare(b'', 'unused')
            run.assert_not_called()

    def test_feature_in_grouped_warning(self):
        other = 'catia:outer:object-record#0000396941'
        fill = 'catia:outer:object-record#0000405364'
        self.assertEqual(probe.assumed_records(report(f'1 feature(s): {other}')), {396941})
        self.assertEqual(probe.assumed_records(report(f'2 feature(s): {other}, {fill}')), {396941, 405364})
        for suffix in ('and 1 more', other):
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                probe.assumed_records(report(f'2 feature(s): {other}, {suffix}'))

    def test_unresolved_patch_is_not_confirmation(self):
        partial = dict(status='ok', decode_report=dict(transfer=dict(kind='geometry'), losses=[]))
        with self.assertRaisesRegex(ValueError, 'design transfer'):
            probe.assumed_records(partial)
        feature = dict(id='catia:outer:feature#0000000004-0000000006',
                       definition=dict(operation=dict(kind='native')))
        with self.assertRaisesRegex(ValueError, 'unresolved Fill'):
            probe.patch_options(dict(features=[feature]), dict(graph=4), dict(ea=6))

    def test_patch_requires_direct_pick_of_the_right_sketch(self):
        target = dict(kind='sketch', value='catia:outer:sketch#0000000004-0000000008')
        edge = dict(curve=dict(picks=dict(kind='named', value=[dict(target=target)])))
        bounds = dict(kind='loops', outer=[edge], inner=[])
        op = dict(kind='patch', value=dict(bounds=bounds, native_options={}))
        feature = dict(id='catia:outer:feature#0000000004-0000000006', definition=dict(operation=op))
        fill = dict(ea=6, boundary=dict(target_ea=8))
        args = dict(features=[feature]), dict(graph=4), fill
        self.assertEqual(probe.patch_options(*args), {})
        edge['condition'] = dict(kind='tangent')
        with self.assertRaisesRegex(ValueError, 'supported Patch'):
            probe.patch_options(*args)
        edge.pop('condition')
        fill['boundary']['target_ea'] = 7
        with self.assertRaisesRegex(ValueError, 'wrong Patch boundary'):
            probe.patch_options(*args)


@skipUnless(FTC and find_spec('catpart'), 'set CATRE_NIST_FTC07 and install catpart')
class FillTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = Path(FTC).read_bytes()
        probe.ftc60.run(cls.raw)
        cls.graph = probe.di54.observe(cls.raw)['comparison']
        cls.fill, = [r for r in cls.graph['candidates'] if r['kind'] == 'GSMFill']

    def test_only_the_first_fe_is_the_value(self):
        pos = probe.SCALAR
        self.assertEqual(self.raw[pos:pos+2], b'\xfe\xfe')
        for byte, expected in ((0xfe, None), (0x81, 0), (0x82, 1), (0x83, 2)):
            trial = self.raw[:pos] + bytes([byte]) + self.raw[pos+1:]
            self.assertEqual(probe.continuity(trial, self.fill), expected)
        for offset in (pos-1, pos+1):
            with self.assertRaisesRegex(ValueError, 'framing'):
                probe.continuity(self.raw[:offset] + b'\x81' + self.raw[offset+1:], self.fill)

    @skipUnless(CLI, 'set CATRE_CADMPEG to the merged #5302 binary')
    def test_merged_reader(self):
        result = probe.compare(self.raw, CLI)
        self.assertEqual(result['fill_field'], 405364)
        self.assertEqual(result['mesh_counts'], [8959, 17974, 304])
        cases = result['cases']
        self.assertEqual([c['continuity'] for c in cases], [None, 0, 1, 2])
        self.assertEqual([c['fill_assumed'] for c in cases], [False, False, True, True])
        self.assertEqual([c['assumed_fields'] for c in cases], [[], [], [405364], [405364]])
        self.assertTrue(all(c['same_geometry'] and c['same_other_design'] for c in cases))

    @skipUnless(CLI, 'set CATRE_CADMPEG to the merged #5302 binary')
    def test_absence_of_warning_does_not_validate_a_boundary(self):
        # Reproduce the pinned decoder's behaviour on the H-054 negative controls.
        from catpart.geometry.export import export_mesh_with_faces
        mesh = export_mesh_with_faces(self.raw)[1:]
        for offset in (231745, 405390, 405392):
            with self.subTest(offset=offset):
                trial = bytearray(self.raw)
                trial[offset] ^= 1
                raw = bytes(trial)
                with self.assertRaises(ValueError):
                    probe.ftc60.inspect(raw)
                self.assertIn('boundary', probe.di54.observe(raw)['diagnostic_abstain'])
                self.assertEqual(export_mesh_with_faces(raw)[1:], mesh)
                report = probe.cadmpeg(CLI, raw, 'check')
                self.assertNotIn(self.fill['field'], probe.assumed_records(report))
                design = probe.cadmpeg(CLI, raw, 'dump')['design']
                if offset == 405390:
                    with self.assertRaisesRegex(ValueError, 'wrong Patch boundary'):
                        probe.patch_options(design, self.graph, self.fill)
                else:
                    self.assertEqual(probe.patch_options(design, self.graph, self.fill), {})
