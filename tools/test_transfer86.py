"""Synthetic stale, wrong-limit, rescale and connectivity controls."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from tools.transfer86 import PAIRS, audit, predict, check_mesh


class TransferTests(TestCase):
    def test_change_only_through_rim_and_exterior(self):
        points = [(x,y,25) for x in (-75,75) for y in (-50,50)]
        points += [(10,-20,25),(0,-10,25),(-10,-20,25),(0,-30,25),(-57,-20,9)]
        faces = [(0,1,2)]
        plan = predict(points)
        self.assertEqual(plan[1:], (4,6*(15000-200)))
        expected = [(x,y,31) for x,y,z in points[:-1]] + [points[-1]]
        check_mesh(plan,faces,expected,faces)
        for wrong in (points, expected[:4]+points[4:], [(x,y,z*31/25) for x,y,z in points]):
            with self.assertRaisesRegex(ValueError,'vertex'):
                check_mesh(plan,faces,wrong,faces)
        with self.assertRaisesRegex(ValueError,'triangle'):
            check_mesh(plan,faces,expected,[(2,1,0)])
        with self.assertRaisesRegex(ValueError,'rim'):
            predict(points+[(38,15,25)])


class DevelopmentTests(TestCase):
    @skipUnless(os.getenv('CATRE_DEV48') and find_spec('catpart') and
                all((Path(os.getenv('CATRE_DEV48'))/d).is_file()
                    for pair in PAIRS.values() for d in pair), 'local revision pairs and comparison reader')
    def test_native_geometry(self):
        measured = audit(Path(os.environ['CATRE_DEV48']))
        expected = Path(__file__).resolve().parents[1]/'state/h086.json'
        self.assertEqual(json.loads(json.dumps(measured)),json.loads(expected.read_text()))
