"""Offline regression and counterexamples for H-046. No external reader needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from catre.check_document import read_regions
from catre.k59_edit import edit_radius, edit_pocket
from catre.k59_measure import measure
from catre.profile_guard import check_paths, sketch_paths
from catre.spec_stream import parse
from tools.catia_k59 import REFERENCE
from tools.k59 import Identity, build
from tools.radius46 import audit, spans, write_variant


class TestRadius46(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = REFERENCE.read_bytes()
        cls.b = edit_radius(cls.a, 18)
        cls.rect = REFERENCE.with_name('K5_7.CATPart').read_bytes()

    def test_matrix_and_round_trips(self):
        report = audit()
        self.assertEqual(len(report['comparisons']), 8)
        self.assertEqual(len(report['cases']), 32)
        self.assertEqual([x['mask'] for x in report['cases'] if x['consistent']],
                         ['00000', '11111'])
        self.assertEqual(report['changed_bytes'],
                         dict(length=1, circle=1, cgm=211, scene=212, surfaces=29))
        self.assertEqual(len(report['cgm_frames']), 19)
        depths = report['depth_matrix']['cases']
        self.assertEqual(len(depths), 16)
        self.assertEqual([x['mask'] for x in depths if x['consistent']], ['0000', '1111'])
        self.assertTrue(report['commutes'])

    def test_depth_only_stale_and_limits(self):
        deeper = edit_pocket(self.a, depth_mm=12)
        for name, (start, end) in spans(self.a, depth=True).items():
            with self.subTest(name=name):
                bad = deeper[:start]+self.a[start:end]+deeper[end:]
                obs = measure(bad)
                self.assertTrue(obs['consistent_radii'])
                self.assertFalse(obs['consistent_depths'])
                with self.assertRaises(ValueError):
                    edit_radius(bad, 16)
        for d in (0, 15.999, 16, 20, float('inf'), float('nan'), False, None):
            with self.subTest(depth=d), self.assertRaises(ValueError):
                edit_pocket(self.a, depth_mm=d)

    def test_independent_fractional_dimensions(self):
        both = edit_pocket(self.a, radius_mm=15.123456, depth_mm=12.345)
        self.assertEqual(both, build(15.123456, 12.345, Identity(1797670000, 39700))[0])
        self.assertEqual(edit_pocket(both, radius_mm=15, depth_mm=10), self.a)

    def test_noop_preserves_identity(self):
        self.assertEqual(edit_radius(self.a, 15), self.a)
        self.assertFalse(measure(self.b)['native_edit_verified'])

    def test_stale_input_refused(self):
        for name, (start, end) in spans(self.a).items():
            with self.subTest(name=name):
                bad = self.b[:start]+self.a[start:end]+self.b[end:]
                self.assertFalse(measure(bad)['consistent_radii'])
                with self.assertRaises(ValueError):
                    edit_radius(bad, 16)

    def test_profile_chain(self):
        for raw, expected in [(self.a, (60, 68, 53)), (self.rect, (65, 73, 55))]:
            data = read_regions(raw)[16].payload
            self.assertEqual(sketch_paths(data)['Pocket'], expected)
        s = read_regions(self.a)[16].payload
        link = next(row.data for row in parse(s).rows if row.serial == 68)
        self.assertEqual(s.count(link), 1)
        with self.assertRaises(ValueError):
            sketch_paths(s.replace(link, link[:-1]+bytes([link[-1]^1])))

    def test_abstract_ambiguity_cases(self):
        # Surrogates in the decoded graph, not native encodings of contour selectors.
        body = [15, 25, 60, 53]
        sk = {15, 53}
        for name, members, sketches, targets in [
                ('reused', body, sk, [15]), ('multiple', body, sk, [53, 15]),
                ('subelement', body, sk, [59]), ('outside body', body[:-1], sk, [53]),
                ('orphan', body, sk | {99}, [53])]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_paths(members, {33, 68}, sketches,
                            {'Pad': (25, 33, [15]), 'Pocket': (60, 68, targets)})

    def test_scope_and_domain(self):
        for r in (0, -1, 39.999, 40, float('nan'), float('inf'), True, '18'):
            with self.subTest(radius=r), self.assertRaises(ValueError):
                edit_radius(self.a, r)
        for raw in (self.rect, build(15, 16, Identity(1750000000, 40300))[0]):
            with self.assertRaises(ValueError):
                edit_radius(raw, 18)

    def test_exclusive_output(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'D36.CATPart'
            with self.assertRaises(ValueError):
                write_variant(path, 40)
            self.assertFalse(path.exists())
            write_variant(path, 18)
            with self.assertRaises(FileExistsError):
                write_variant(path, 12)
            self.assertEqual(path.read_bytes(), self.b)
