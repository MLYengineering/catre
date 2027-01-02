"""Frozen offline evidence and negative controls. Requires no external Cardis install."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tools import cardis259 as replay, profile98


def stored(raw):
    kinds = {'CGMGeom', 'CATCGRCont', 'CATSeeBodyCont'}
    parts = {e['type']: e['payload'] for e in profile98.catalog(raw)[0] if e['type'] in kinds}
    if set(parts) != kinds or not all(parts.values()):
        raise ValueError('missing solid or display')
    return parts


class Controls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((replay.ROOT / 'state/h259.json').read_text())
        cls.rows = cls.report['cases']

    def test_reconstruct_both_arms_without_cardis(self):
        self.assertEqual(self.report['cardis'], replay.PIN)
        self.assertEqual(self.report['native_runs'], 0)
        self.assertEqual(len({r['sha256'] for r in self.rows}), 10)
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for case, row in zip(replay.CASES, self.rows, strict=True):
                stem, serial, owner, old, new, key = case
                with self.subTest(stem=stem):
                    plan = replay.pending(case, folder)
                    self.assertEqual(plan, {k: row[k] for k in plan})
                    raw = replay.read_cc0(stem)
                    at = row['offset']
                    self.assertEqual(row['slot'], f"typed_real@{at}#{owner.split(' > ')[-1]}")
                    number = raw[:at] + struct.pack('<d', new) + raw[at+8:]
                    self.assertEqual(replay.sha(number), row['number_sha256'])
                    self.assertEqual(replay.check_number(raw, number, at, old, new), row['changed_offsets'])
                    self.assertEqual(stored(raw), stored(number))
                    self.assertEqual(stored(raw), stored((folder / Path(stem).name).read_bytes()))
                    self.assertEqual(row['parameters_changed'], [0, 0])
                    self.assertEqual(row['different_sections'], ['file', 'inputs', 'unexplained_bytes'])

    def test_other_equal_diameter_fails(self):
        raw = replay.read_cc0('features/K18_two_holes')
        wrong = raw[:15537] + struct.pack('<d', 14) + raw[15545:]
        replay.check_number(raw, wrong, 15537, 10, 14)
        with self.assertRaisesRegex(ValueError, 'wrong field'):
            replay.check_number(raw, wrong, 19658, 10, 14)

    def test_extra_byte_fails_even_with_right_radius(self):
        raw = replay.read_cc0('native/K5_13')
        wrong = bytearray(replay.read_cc0('ablate/A7_number_only'))
        self.assertEqual(replay.check_number(raw, wrong, 15747, 15, 18), [15753])
        wrong[-1] ^= 1
        with self.assertRaisesRegex(ValueError, 'extra change'):
            replay.check_number(raw, wrong, 15747, 15, 18)

    def test_geometry_controls(self):
        rows = {r['input']: r for r in self.rows}
        move = rows['features/K20_positioned.CATPart']
        before, after = move['before'], move['target']
        self.assertEqual(before['volume_mm3'], after['volume_mm3'])
        self.assertEqual(before['centroid_mm'][1:], after['centroid_mm'][1:])
        self.assertAlmostEqual(before['centroid_mm'][0] - after['centroid_mm'][0], .022263472)
        self.assertEqual(rows['ladder/L3_blind.CATPart']['before'], rows['native/K5_13.CATPart']['before'])
        self.assertEqual(len({r['before']['volume_mm3'] for r in self.rows}), 9)
        self.assertEqual(len({r['target']['volume_mm3'] for r in self.rows}), 10)
