"""Regression tests. Optional local public fixtures are not included in git."""
from pathlib import Path
import unittest
import importlib.util
from catre.construct import Block, u32
from catre.spec_stream import generate, parse, validate, HEADER
from catre.r21_trial import variant, dimensions


class StreamTest(unittest.TestCase):
    def setUp(self):
        self.data = generate(Block(140,80,16))
        self.stream = parse(self.data)

    def test_self_contained_stream(self):
        self.assertEqual(self.data,generate(Block(140,80,16)))
        self.assertEqual(len(self.stream.types),28)
        self.assertEqual(len(self.stream.attrs),52)
        self.assertEqual(len(self.stream.rows),52)
        self.assertFalse(validate(self.data)['is_catpart'])

    def test_dimensions(self):
        for dims in ((100,60,8),(180,100,27),(130,80,14),(6.5,4.125,2.25)):
            data = generate(Block(*dims))
            self.assertEqual(dimensions(data,parse(data)),Block(*dims))
            self.assertEqual(list(validate(data)['dimensions_mm'].values()),list(dims))

    def test_corruption(self):
        for pos in (len(HEADER),len(HEADER)+4+7+31,self.stream.first-1,
                    self.stream.last+6,self.stream.rows[1].link+8):
            b = bytearray(self.data)
            b[pos] ^= 1
            with self.assertRaises((ValueError,IndexError)):
                validate(bytes(b))
        with self.assertRaises(ValueError):
            validate(self.data[:-1])

    def test_reject_concatenated_stream(self):
        with self.assertRaises(ValueError):
            parse(self.data*2)

    @unittest.skipUnless(importlib.util.find_spec('catpart') and
                         Path('work/h002').exists() and Path('work/extra').exists(),
                         'requires local R21 fixtures and upstream')
    def test_real_cases(self):
        from build_r21_trial import read_source, CASES
        for key,digest,block,_ in CASES:
            source = read_source(digest)
            result,stats = variant(source,block)
            self.assertEqual(len(source),len(result))
            self.assertEqual(dimensions(result,parse(result)),block)
            if key in ('01_B','04_O'):
                self.assertEqual(result,source)
            else:
                self.assertNotEqual(result,source)
                self.assertEqual(set(stats['changed_records']),
                    {'length'} if key=='02_H' else {'length',*('line_'+str(i) for i in range(4)),
                    *('point_'+str(i) for i in range(8))})
        corrupted = bytearray(source)
        corrupted[parse(source).rows[20].offset+14] ^= 4
        with self.assertRaises(ValueError):
            variant(bytes(corrupted),block)
