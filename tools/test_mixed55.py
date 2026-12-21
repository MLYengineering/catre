"""Offline R21 controls. External inputs are local, opt-in and SHA checked."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path
from struct import pack
import unittest

from tools.audit55 import run, plate
from tools.bridge49 import NATIVE, ROOT
from tools.mixed55 import Experiment, Use, observe, partition
from tools.roster48 import DEV


class GuardTests(unittest.TestCase):
    def test_matched_exclusions(self):
        path = Use(25, 33, (15,), 15)

        def check(sketches=(15,53,77), pair=(53,77), p=path, members=(15,25,64)):
            partition(members, {25}, {33}, set(sketches), [p], {64}, {64:pair})

        check()
        for case in (dict(sketches=(15,53,77,90)), dict(pair=(53,53)), dict(pair=(15,77)),
                     dict(members=(25,64)), dict(members=(15,25,64,77)),
                     dict(p=replace(path, selector=b'contour')),
                     dict(p=replace(path, targets=(77,), scope_sketch=77)),
                     dict(p=replace(path, scope_sketch=53))):
            with self.subTest(case=case), self.assertRaises(ValueError):
                check(**case)

    def test_generated_baseline(self):
        for name in ('K5_7', 'K5_9'):
            raw = (NATIVE/(name+'.CATPart')).read_bytes()
            r = observe(raw)
            self.assertEqual((r['paths'], r['hole_pairs']), (2, 0))
            self.assertEqual([x['kind'] for x in r['records']], ['Pad','Pocket'])
            self.assertIn('abstain', observe(raw[:-1]))

    def test_corrupt_field_and_owner(self):
        raw = (NATIVE/'K5_9.CATPart').read_bytes()
        e = Experiment(raw)
        row = e.rows[68]
        for offset in (e.base+row.link+9, e.base+row.link_end-2):
            bad = bytearray(raw)
            bad[offset] ^= 1
            self.assertIn('abstain', observe(bytes(bad)))


@unittest.skipUnless(os.getenv('CATRE_DEV48'), 'supply five SHA-named H-048 inputs')
class MixedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = Path(os.environ['CATRE_DEV48'])
        cls.raw = (cls.directory/DEV[4][0]).read_bytes()
        if sha256(cls.raw).hexdigest() != DEV[4][0]:
            raise ValueError('control changed')

    def test_reproduction(self):
        actual = run(self.directory)
        self.assertEqual(actual, json.loads((ROOT/'state/h055.json').read_text()))
        self.assertEqual([r.get('paths') for r in actual['dev']], [None, None, 4, 2, 2])

    def test_published_measurements(self):
        # CAAclean CATIA_R21_NATIVE_HOLE_FIXTURES.md and fixtures_manifest.json
        expected = [([-65,-25],10), ([-30,-25],10), ([5,-25],10),
                    ([40,-25],8.376), ([70,20],9)]
        for row in run(self.directory)['dev'][3:]:
            records = row['records']
            self.assertEqual([x['kind'] for x in records], ['Pad']+['Hole']*5+['Pocket'])
            holes = records[1:-1]
            self.assertEqual([(h['point']['xy'],h['diameter']['mm']) for h in holes], expected)
            self.assertEqual([h['axial_matches_length'] for h in holes], [True,False,True,True,True])
            self.assertEqual(holes[2]['counterbore_diameter']['mm'], 18)
            self.assertEqual(holes[2]['counterbore_depth']['mm'], 5)
            self.assertTrue(all('abstain' in h for h in holes))
            self.assertFalse(any('profile' in h for h in holes))
            check = row['fixture_check']
            if row['sha256'] == DEV[4][0]:
                self.assertAlmostEqual(check['conditional_volume_mm3'], 441247.239621105, places=6)
                self.assertTrue(check['height_binding']['agreement'])
            else:
                self.assertIsNone(check['conditional_volume_mm3'])
                self.assertFalse(check['height_binding']['agreement'])

    def test_corruptions(self):
        e = Experiment(self.raw)
        holes = e.run()['records'][1:-1]
        for h in holes:
            i = h['operation']['ea']
            data, base = e.value(i)
            oid = pack('<I', h['position']['oid'])
            self.assertEqual(data.count(oid), 1)
            sites = dict(position_oid=base+data.index(oid),
                         profile_packet=h['profile_packet']+1,
                         section_owner=h['section']['field']+9,
                         scope_feature=h['scope']+21,
                         diameter=h['diameter']['offset'],
                         section_radius=h['section_points'][-1]['span'][0]+2)
            for name, pos in sites.items():
                with self.subTest(operation=i, channel=name):
                    bad = bytearray(self.raw)
                    bad[pos] ^= 1
                    got = observe(bytes(bad))
                    self.assertIn('abstain', got)
                    self.assertNotIn('records', got)

    def test_swap_and_reuse(self):
        # Swap the first Hole's two serial targets, or point the last Pocket at the Pad.
        for start, old, new in [(41485, 'abce77b6','abb677ce'), (46913,'d1fe80fc6a','d10f808d69')]:
            bad = bytearray(self.raw)
            k = bad.index(bytes.fromhex(old), start, start+60)
            bad[k:k+len(old)//2] = bytes.fromhex(new)
            self.assertIn('abstain', observe(bytes(bad)))

    def test_stale_height_alone_cannot_validate_volume(self):
        e = Experiment(self.raw)
        result = plate(e, e.run()['records'])
        bad = bytearray(self.raw)
        pos = result['height_offset']
        bad[pos:pos+8] = pack('<d', 27)
        altered = Experiment(bytes(bad))
        check = plate(altered, altered.run()['records'])
        self.assertTrue(check['height_binding']['agreement'])
        self.assertFalse(check['documented_through_length_matches_stock'])
        self.assertIsNone(check['conditional_volume_mm3'])
