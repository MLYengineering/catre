"""H-073 regression cases. All damaged controls stay in memory."""
from importlib.util import find_spec
from math import pi
import os
from pathlib import Path
from struct import pack
from unittest import TestCase, skipUnless

from catre.product import Identity
from catre.regenerate import synthesize
from tools.pocket73 import audit, trace

DEV = os.environ.get('CATRE_DEV48')


class PocketTraceTests(TestCase):
    @classmethod
    def setUpClass(cls):
        plan = [dict(kind='Pad', width=180, depth=100, height=25),
                dict(kind='Pocket', diameter=20, depth=7)]
        cls.raw, backend = synthesize(plan, Identity(1797811200, 18101))
        cls.row = trace(cls.raw)

    def test_blind_pocket(self):
        row = self.row
        self.assertEqual((row['prior'], row['result']), (26, 63))
        self.assertEqual((row['center_mm'], row['radius_mm'], row['depth_mm']), ([0, 0], 10, 7))
        self.assertEqual(row['entry'], [49, 86])
        self.assertEqual(row['carried'], [48, 50, 51, 52, 53])
        self.assertEqual(row['arc_intervals_mm'], [[0, 10*pi], [10*pi, 20*pi]])

    def test_crossed_halves(self):
        altered = bytearray(self.raw)
        for (arc, wall), (other, _) in zip(self.row['walls'], reversed(self.row['walls'])):
            self.assertNotEqual(arc, other)
            lo, hi = self.row['spans']['parent_' + str(wall)]
            altered[lo:hi] = pack('<I', other)
        with self.assertRaisesRegex(ValueError, 'crossed arc intervals'):
            trace(bytes(altered))

    def test_wrong_depth(self):
        lo, hi = self.row['spans']['depth']
        with self.assertRaisesRegex(ValueError, 'Pocket dimensions'):
            trace(self.raw[:lo] + pack('<d', 8) + self.raw[hi:])

    @skipUnless(DEV and find_spec('catpart'), 'local R21 development inputs and catpart-parser')
    def test_native_chain(self):
        report = audit(Path(DEV))
        self.assertEqual(len(report['samples']), 2)
        for row in report['samples'].values():
            self.assertEqual((row['operation'], row['profile'], row['sketch']), (261, 269, 254))
            self.assertEqual(row['entry'], [344, 376])
            self.assertEqual(row['walls'], [[368, 373], [369, 372]])
            self.assertEqual((len(row['carried']), row['hole_faces']), (22, 17))
            self.assertEqual(row['display']['points_per_rim'], 16)
            self.assertEqual(len(row['controls']), 6)
        delta = report['changes']
        self.assertEqual(delta['records'], 23)
        self.assertEqual(len({i for i, *_ in delta['values']}), 9)
        self.assertEqual(len({i for i, *_ in delta['links']}), 5)
        self.assertEqual([(x, y) for _, _, x, y in delta['values'] if x != 0x3b],
                         [(0xc8, 0xd8), (0xc4, 0xd4)])
