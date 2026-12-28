"""H-144. Reproduce the handoff without CATIA, private inputs or native outputs."""
from hashlib import sha256
from importlib.util import find_spec
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from catre.check_document import read_regions
from catre.spec_stream import parse
from tools import consistency143, pairs144 as kit


class Contract(TestCase):
    def test_select_the_owner_before_the_value(self):
        rows = json.loads(kit.FROZEN.read_text(encoding='utf8'))['cases']
        self.assertEqual(list(rows), [f'E{i:02}' for i in range(1, 33)])
        self.assertEqual([k for k, r in rows.items() if r['access']['conditional']],
                         ['E27', 'E28', 'E31', 'E32'])
        for key in ('E20', 'E24'):
            r = rows[key]
            self.assertEqual((r['from_mm'], r['to_mm']), (30, 36))
            self.assertEqual((r['access']['from_mm'], r['access']['to_mm']), (15, 18))
        self.assertEqual([rows[k]['access']['feature'] for k in ('E16', 'E18')],
                         ['Bore_Blind', 'Bore_Through'])
        self.assertEqual([rows[k]['access']['axis'] for k in ('E27', 'E28')], ['V', 'H'])
        for k in ('volume_mm3', 'centroid_mm'):
            self.assertEqual(rows['E14']['original'][k], rows['E14']['edited'][k])
        self.assertEqual(rows['E14']['access']['member'], 'ThreadDepth')
        self.assertEqual(rows['E14']['offline_changes']['LENGTH: suffix'], 1)
        self.assertEqual(rows['E14']['length_records'], {'73': 'ThreadingDepth'})
        self.assertEqual(rows['E23']['length_records'], {'29': 'Length', '91': 'Depth', '97': 'Depth'})
        self.assertEqual(sum(len(r['length_records']) for r in rows.values()), 44)

    def test_drift_never_publishes_a_candidate(self):
        with TemporaryDirectory() as root:
            out = Path(root)/'inputs'
            with patch.object(kit, 'build', return_value=({}, {'x.CATPart': b'x'}, {})):
                with self.assertRaisesRegex(ValueError, 'manifest differs'):
                    kit.prepare(out)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(ValueError, 'new folder'):
                kit.prepare(root)
        with patch.object(kit, 'TARGETS', kit.TARGETS[:-1]+kit.TARGETS[:1]):
            with self.assertRaisesRegex(ValueError, 'incomplete editor matrix'):
                kit.build()


@skipUnless(find_spec('scipy'), 'SciPy for fresh R21 displays')
class Generated(TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.folder = Path(tmp.name)/'pairs'
        cls.rows = kit.prepare(cls.folder)['cases']

    def raw(self, case, role):
        return (self.folder/self.rows[case][role]['file']).read_bytes()

    def test_manifest_inputs_and_profiles(self):
        self.assertEqual((self.folder/'manifest.json').read_bytes(), kit.FROZEN.read_bytes())
        profiles = json.loads((self.folder/'population.json').read_text(encoding='utf8'))
        ids, digests = set(), set()
        self.assertEqual(set(profiles), {p.name for p in self.folder.glob('*.CATPart')})
        for case, row in self.rows.items():
            self.assertEqual(profiles[row['original']['file']], profiles[row['edited']['file']])
            for role in ('original', 'edited'):
                info = row[role]
                raw = self.raw(case, role)
                digest = sha256(raw).hexdigest()
                self.assertEqual((digest, len(raw)), (info['sha256'], info['bytes']))
                digests.add(digest)
                regions = read_regions(raw)
                ids.add(regions[2].name)
                self.assertIn(row['access']['feature'], parse(regions[16].payload).words)
                self.assertEqual(info['profile98_violations'], len(profiles[info['file']]['rules']))
        self.assertEqual((len(ids), len(digests)), (64, 64))

    def test_three_sources_and_equal_volume_axis_controls(self):
        thru = [k for k, row in self.rows.items() if row['family'] in ('K14', 'K18', 'K19', 'K20')]
        self.assertEqual(len(thru), 16)
        for key in thru:
            for role in ('original', 'edited'):
                result = consistency143.inspect(self.raw(key, role))
                self.assertEqual(result['status'], 'agree')
                if key in ('E27', 'E28'):
                    xy = [-55, -25] if role == 'original' else ([-50, -25] if key == 'E27' else [-55, -20])
                    self.assertEqual(result['specification']['xy_mm'], xy)

    @skipUnless(find_spec('cadquery') and find_spec('catpart'), 'optional CadQuery and mesh reader')
    def test_stored_measurements_and_wrong_axis(self):
        from tools import verify144
        self.assertEqual(len(verify144.audit(self.folder)), 64)
        with self.assertRaisesRegex(ValueError, 'CGM moments'):
            verify144.check(self.raw('E28', 'edited'), 'K20', self.rows['E27']['edited'])
