"""Translated R21 solids, stale thickness and equal-volume displacement."""
from importlib.util import find_spec
from math import pi
import os
from pathlib import Path
import shutil
from unittest import TestCase, skipUnless

from tools import solid92
from tools.revisions85 import PAIRS

DEV = os.getenv('CATRE_DEV48')


class SolidTests(TestCase):
    @skipUnless(find_spec('cadquery'), 'CadQuery required')
    def test_equal_volume_is_insufficient(self):
        actual, shifted = solid92.reference(), solid92.reference(shift=1)
        self.assertAlmostEqual(actual.Volume(), shifted.Volume(), places=6)
        result = solid92.difference(actual, shifted)
        self.assertFalse(result['match'])
        self.assertAlmostEqual(result['extra_mm3'], result['missing_mm3'], places=6)
        self.assertAlmostEqual(result['symmetric_difference_mm3'],
                               solid92.displaced_difference(), places=6)

    @skipUnless(DEV and all((Path(DEV)/k).is_file() for k in PAIRS['version'])
                and find_spec('cadquery') and find_spec('catpart') and find_spec('PIL')
                and shutil.which('cadmpeg'), 'local version pair, cadmpeg, CadQuery and preview reader')
    def test_step_and_two_native_controls(self):
        result = solid92.audit(Path(DEV))
        rows = result['cases']
        for label in ('candidate', 'v2'):
            self.assertTrue(rows[label]['step']['valid'])
            self.assertTrue(rows[label]['delta']['match'])
        stale = rows['v1']['delta']
        self.assertFalse(stale['match'])
        self.assertAlmostEqual(stale['extra_mm3'], 0, places=6)
        self.assertAlmostEqual(stale['missing_mm3'], 6*(150*100-pi*10**2), places=6)
        self.assertFalse(result['shifted_bore_1mm']['match'])
        for row in rows.values():
            if row['cadmpeg']['findings']:
                self.assertFalse(row['eligible'])
