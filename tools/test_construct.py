import importlib.util
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from catre.construct import Block, synthesize
from catre.block_check import read_block, step_check


def binary(block):
    frames, names = synthesize(block)
    return b''.join(frames.values()) + names


class Construction(unittest.TestCase):
    def test_roundtrip(self):
        rng = random.Random(731)
        for _ in range(100):
            dims = [rng.randint(2, 200000) / 100 for i in range(3)]
            block = Block(*dims)
            data = binary(block)
            self.assertFalse(data.startswith(b'V5_CFV2'))
            report = read_block(data)
            self.assertEqual(list(report['dimensions_mm'].values()), dims)
            self.assertFalse(report['is_catpart'])
            self.assertEqual(report['unresolved_in_decoded_subset'],
                             [('SketchSupport', 'GenerElts', 1)])

    def test_bad_dims(self):
        for v in (0, -4, 100001, float('nan'), float('inf'), True):
            with self.assertRaises(ValueError):
                Block(40, 50, v)

    def test_variants(self):
        def frames(*dims):
            return synthesize(Block(*dims))[0]
        base = frames(140, 80, 16)
        for dims, expected in [((140, 80, 17), {'length'}),
                               ((141, 80, 16), {'line', 'point'}),
                               ((140, 81, 16), {'line', 'point'})]:
            variant = frames(*dims)
            self.assertEqual({k.split('_')[0] for k in base if base[k]!=variant[k]}, expected)

    def test_corruption(self):
        parts, names = synthesize(Block(140, 80, 16))
        original = b''.join(parts.values()) + names
        other, _ = synthesize(Block(150, 100, 16))
        for key in ('point_0', 'line_1'):
            with self.assertRaises(ValueError):
                read_block(original.replace(parts[key], other[key]))
        with self.assertRaises(ValueError):
            read_block(original[:-1])
        with self.assertRaises(ValueError):
            read_block(original.replace(parts['pad'], parts['solid']))

    @unittest.skipUnless(importlib.util.find_spec('cadquery'), 'optional CadQuery')
    def test_step(self):
        with TemporaryDirectory() as d:
            for dims in [(140, 80, 16), (50.5, 33.25, 2.5), (10, 10, 10)]:
                report = read_block(binary(Block(*dims)))
                outcome = step_check(report, Path(d)/'Block.step')
                self.assertEqual(outcome['valid_solids'], 1)
                self.assertEqual(outcome['faces'], 6)
