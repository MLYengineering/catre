"""Small join controls. Set CATRE_H223_REPLAY=1 to rebuild all six documents."""
from copy import deepcopy
import json
import os
import unittest

from tools import bridge223 as bridge


class Controls(unittest.TestCase):
    def setUp(self):
        self.positions, self.holes, self.stages = [], [], []
        self.body = dict(faces=[1, 2, 3, 4, 5], walls=[])
        members = [[1, 9]]
        for i, x in enumerate((-5., 5.)):
            hole = 20 + i * 10
            xy = [x, 3.]
            dims = [dict(axis=kind, targets=[hole+j+2, hole+4], length=hole+j+5, mm=abs(v))
                    for j, (kind, v) in enumerate(zip(bridge.AXES, xy))]
            self.holes.append(dict(hole=hole, sketch=hole+1, previous=hole-3, solid=hole+7,
                                   diameter=hole+8, mm=4., offsets=dims))
            self.positions.append(dict(hole=hole, sketch=hole+1, point=hole+4, xy=xy,
                                       offsets=deepcopy(dims)))
            for tag in [2+i*2, 3+i*2]:
                members.append([tag, hole])
                self.body['walls'].append(dict(face=tag, axis=[0, 0, 1], xy=xy[:], mm=4.))
            self.stages.append(dict(hole=hole, solid=hole+7, members=deepcopy(members)))

    def read(self):
        return bridge.inspect(self.positions, self.holes, self.stages, self.body)

    def test_equal_bores(self):
        self.positions.reverse()
        before = self.read()
        for index in (0, 1):
            after = deepcopy(before)
            after[index]['mm'] = 3.6
            self.assertEqual(bridge.requested(before, after, [-5, 3], 4., 3.6), index == 0)
            after[0]['diameter'] += 1
            with self.assertRaisesRegex(ValueError, 'identity'):
                bridge.requested(before, after, [-5, 3], 4., 3.6)

    def test_rebound_constraint(self):
        self.positions[0]['offsets'][0]['targets'][1] += 10
        with self.assertRaisesRegex(ValueError, 'binding'):
            self.read()

    def test_missing_distance(self):
        self.holes[1]['offsets'].pop()
        with self.assertRaisesRegex(ValueError, 'axis'):
            self.read()

    def test_broken_history(self):
        self.holes[1]['previous'] += 1
        with self.assertRaisesRegex(ValueError, 'chain'):
            self.read()

    def test_duplicate_final_face(self):
        self.stages[-1]['members'].append([2, 20])
        with self.assertRaisesRegex(ValueError, 'face IDs'):
            self.read()

    def test_missing_wall(self):
        self.body['walls'].pop()
        with self.assertRaises(ValueError):
            self.read()

    def test_mirrored_wall(self):
        self.body['walls'][0]['xy'][0] *= -1
        with self.assertRaisesRegex(ValueError, 'wall'):
            self.read()

    def test_stale_wall(self):
        self.holes[0]['mm'] = 3.6
        with self.assertRaisesRegex(ValueError, 'wall'):
            self.read()

    def test_pose(self):
        pose = [[0, -1, 0, 6], [1, 0, 0, 4], [0, 0, 1, 0]]
        body = dict(centroid_mm=[1, 2, 3], volume_mm3=34)
        ref = dict(centroid_mm=[4, 5, 3], volume_mm3=34,
                   step_difference_mm3=0, symmetric_difference_mm3=0)
        bridge.source_check(body, ref, pose)
        ref['centroid_mm'][0] *= -1
        with self.assertRaisesRegex(ValueError, 'centroid'):
            bridge.source_check(body, ref, pose)


@unittest.skipUnless(os.getenv('CATRE_H223_REPLAY') == '1', 'needs pinned Git objects, SciPy and OCP')
class Replay(unittest.TestCase):
    def test_rebuild(self):
        result = bridge.run()
        baseline = json.loads((bridge.ROOT/'state/h223.json').read_text())
        self.assertEqual(result['revisions'], baseline['revisions'])
        self.assertEqual(result['studio'], baseline['studio'])
        self.assertFalse(result['native_edit_verified'])
        for design in ('rectangle', 'signed'):
            for state in ('base', 'edited', 'opposite'):
                with self.subTest(design=design, state=state):
                    row = result[design]['states'][state]
                    expected = baseline[design]['states'][state]
                    self.assertEqual(row['holes'], expected['holes'])
                    self.assertEqual(row['faces'], expected['faces'])
                    self.assertEqual(row.get('matches_request'), expected.get('matches_request'))
                    self.assertAlmostEqual(row['volume_mm3'], expected['volume_mm3'], delta=1e-6)
                    for a, b in zip(row['centroid_mm'], expected['centroid_mm'], strict=True):
                        self.assertAlmostEqual(a, b, delta=1e-7)
