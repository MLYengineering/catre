"""H-115. Distinguish a direct change to a generated Hole from a cold build."""
from collections import Counter
from importlib.util import find_spec
import json
from math import dist, pi
import os
from pathlib import Path
from unittest import TestCase, skipUnless
from unittest.mock import patch

from tools import audit74, audit79, k19, k20, motion115

RECORDED = json.loads((Path(__file__).resolve().parents[1]/'state/h115.json').read_text())
DEV = os.environ.get('CATRE_DEV48')


@skipUnless(find_spec('scipy'), 'K20 display generation requires SciPy')
class MotionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = k20.build('base')

    def test_replay_and_omissions(self):
        report = motion115.synthetic()
        rows = [r for case in report.values() for r in case['runs']]
        self.assertEqual(len(rows), 14)
        self.assertEqual(Counter(r['display_delta'] for r in rows), {3: 2, 0: 7, -3: 5})
        self.assertEqual([len(r['stale']) for r in rows if 'stale' in r], [12, 12, 14])
        self.assertEqual(json.loads(json.dumps(report)), RECORDED['k20'])

    def test_only_source_replayed(self):
        with patch.object(k19, 'create', wraps=k19.create) as replay, \
             patch.object(k20, 'drive', side_effect=AssertionError), \
             patch.object(k20, 'create', side_effect=AssertionError):
            edited = motion115.move(self.raw, 118, 50)
        replay.assert_called_once()
        hole = replay.call_args.args[1]
        self.assertEqual((hole.x, hole.y), (-55, -25))
        self.assertEqual(edited, k20.build('move'))

    def test_guard(self):
        free = k19.build('base')
        self.assertEqual(motion115.locate(free)[1], {})
        with self.assertRaisesRegex(ValueError, 'bound position constraint'):
            motion115.move(free, 118, 50)
        for key, mm in ((118.0, 50), (117, 50), (118, True), (118, float('nan')),
                        (118, 0), (118, -50), (118, 86)):
            with self.subTest(key=key, mm=mm), self.assertRaises(ValueError):
                motion115.move(self.raw, key, mm)
        near = motion115.move(self.raw, 118, 12)
        with self.assertRaisesRegex(ValueError, 'intersecting'):
            motion115.move(near, 120, 16)

    def test_endpoint_links(self):
        # Crossing the openings or breaking an axis can leave every center intact.
        for at, byte, expected in ((43133, 13, 'endpoint references'),
                                   (41802, 25, 'repeated endpoint'),
                                   (41711, self.raw[41711] ^ 1, 'endpoint parameter')):
            bad = self.raw[:at]+bytes([byte])+self.raw[at+1:]
            with self.subTest(at=at), self.assertRaisesRegex(ValueError, expected):
                motion115.locate(bad)

    @skipUnless(find_spec('cadquery') and find_spec('catpart') and find_spec('vtkmodules'),
                'CadQuery, catpart-parser and VTK required')
    def test_independent_shapes_and_wrong_axis(self):
        import cadquery as cq

        def difference(a, b):
            parts = (a.cut(b), b.cut(a))
            self.assertTrue(all(p.isValid() for p in parts))
            return sum(abs(s.Volume()) for p in parts for s in p.Solids())

        stock = cq.Solid.makeBox(180, 100, 25, (-90, -50, 0))
        pocket = stock.cut(cq.Solid.makeCylinder(15, 11, (0, 0, -1)))
        trials = []
        for key, mm, x, y in ((118, 50, -50, -25), (120, 20, -55, -20), (120, .125, -55, -.125)):
            edited = motion115.move(self.raw, key, mm)
            target = pocket.cut(cq.Solid.makeCylinder(5, 27, (x, y, -1)))
            stages = audit74.reconstruction(edited)
            for solid, other in zip(stages, (stock, pocket, target), strict=True):
                self.assertTrue(solid.isValid() and other.isValid())
                self.assertAlmostEqual(solid.Volume(), other.Volume(), delta=1e-6)
                self.assertLess(difference(solid, other), 1e-6)
            measured = dict(volume_mm3=stages[-1].Volume(), centroid_mm=stages[-1].Center().toTuple())
            self.assertLess(dist(audit79.center(measured, 25, 10, False), (x, y)), 1e-8)
            mesh = audit74.display(edited, 25, 30, 10, x, y, 10)
            self.assertLess(dist(audit79.center(mesh, 25, 10, True), (x, y)), .0002)
            trials.append((edited, stages[-1]))
        self.assertAlmostEqual(difference(trials[0][1], trials[1][1]),
                               2*25*(25*pi/2 + 25), delta=1e-6)
        with self.assertRaisesRegex(ValueError, 'display rim'):
            audit74.display(trials[0][0], 25, 30, 10, -55, -20, 10)


class PlateTests(TestCase):
    @skipUnless(DEV and all((Path(DEV)/k).is_file() for k in RECORDED['native']),
                'two local CATRE_DEV48 plate saves required')
    def test_read_only_siblings(self):
        report = motion115.native(Path(DEV))
        self.assertEqual(len(report), 2)
        for row in report.values():
            self.assertEqual(row['xy'], (-30, -25))
            self.assertEqual(row['constraints'], [])
            self.assertIsNotNone(row['tool_bounds'])
            self.assertEqual([len(v) for v in row['rims'].values()], [2, 2])
        self.assertEqual(json.loads(json.dumps(report)), RECORDED['native'])
