"""The H-144 target depends on the requested dimensions, never the serialized result."""
import json
from math import dist, pi
from pathlib import Path
from unittest import TestCase

from tools import feature_review, features123, ladder121, twin96
from tools.moments144 import predict

BASE = json.loads((Path(__file__).resolve().parents[1]/'state/h128.json').read_text())['baseline_mm']


def target(family, **edits):
    return predict(family, {**BASE[family], **edits})


class Moments(TestCase):
    def test_baselines(self):
        names = ('K5.7', 'K14', 'K13', 'K15', 'K16', 'K18', 'K19', 'K20')
        for key, rung in zip(names, features123.RUNGS, strict=True):
            with self.subTest(key=key):
                result = target(key)
                self.assertEqual(result['shapes'], rung.shapes)
                self.assertAlmostEqual(result['volume_mm3'], rung.volume)
                self.assertLess(dist(result['centroid_mm'], feature_review.expected(rung)), 1e-10)
        design = twin96.Design()
        for radius in (design.radius, design.edit):
            volume, z = ladder121.expected(ladder121.BY_KEY['k513'], radius, design)
            result = target('K5.13', **{'pocket.radius': radius})
            self.assertAlmostEqual(result['volume_mm3'], volume)
            self.assertAlmostEqual(result['centroid_mm'][2], z)

    def test_material_removed_by_a_deeper_shoulder(self):
        original = target('K15')
        edited = target('K15', **{'hole.head_depth': 7})
        v, w = original['volume_mm3'], edited['volume_mm3']
        self.assertAlmostEqual(v-w, pi*(9**2-5**2)*2)
        center = [(v*x-w*y)/(v-w) for x, y in zip(original['centroid_mm'], edited['centroid_mm'])]
        self.assertLess(dist(center, [5, -25, 6]), 1e-9)

    def test_equal_volumes(self):
        self.assertEqual(target('K16'), target('K16', **{'hole.thread_depth': 12}))
        before = target('K20')
        for i, (axis, to) in enumerate([('x', 50), ('y', 20)]):
            after = target('K20', **{'hole.offset_'+axis: to})
            self.assertEqual(before['volume_mm3'], after['volume_mm3'])
            expected = before['centroid_mm'].copy()
            expected[i] -= 5*pi*5**2*25/before['volume_mm3']
            self.assertLess(dist(expected, after['centroid_mm']), 1e-10)

    def test_equal_initial_diameters_select_different_volumes(self):
        baseline = target('K18')['volume_mm3']
        for operation, length in [('hole1', 12), ('hole2', 25)]:
            wider = target('K18', **{operation+'.diameter': 12})
            self.assertAlmostEqual(baseline-wider['volume_mm3'], pi*(6**2-5**2)*length)
        # Only the through cut extends into the additional material.
        thicker = target('K18', **{'pad.height': 27})
        self.assertAlmostEqual(thicker['volume_mm3']-baseline, 2*(180*100-pi*5**2))

    def test_unsupported_geometry_has_no_prediction(self):
        for key, name, value in [('K5.7', 'pocket.depth', 16), ('K15', 'hole.head_depth', 15),
                                 ('K16', 'hole.thread_depth', 16), ('K18', 'hole2.diameter', 64),
                                 ('K19', 'hole.offset_y', 20), ('K20', 'hole.offset_x', float('nan'))]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                target(key, **{name: value})
        with self.assertRaises(ValueError):
            predict('K14', {'pad.height': 27})
