import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from audit_next import Identity
from catre.pocket import Window
from catre.construct import Block
from catre.display import with_display
from catre.k5 import create_k5
from reader_check import eligible, screen
from reader_lab import controls, local


class ReaderTests(unittest.TestCase):
    def test_require_geometry(self):
        counts = dict(bodies=1, faces=7, surfaces_unknown_geometry=0)
        data = dict(check_exit=0, status='ok', findings=0, dialect='catia:fbb-only',
                    transferred=True, counts=counts)
        self.assertTrue(eligible(data))
        for key, value in [('bodies', 0), ('faces', 0), ('surfaces_unknown_geometry', 1)]:
            self.assertFalse(eligible(dict(data, counts={**counts, key: value})))
        for key, value in [('check_exit', 1), ('findings', 1), ('transferred', False), ('dialect', 'step')]:
            self.assertFalse(eligible({**data, key: value}))

    def test_missing_reader(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'trial.CATPart'
            p.write_bytes(b'')
            r = screen(p, str(Path(tmp)/'absent'))
            self.assertIn('error', r)
            self.assertEqual('unverified', r['geometry'])


@unittest.skipUnless(shutil.which('cadmpeg'), 'cadmpeg missing')
class ReaderIntegration(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exe = shutil.which('cadmpeg')

    def make(self, depth, plane=True):
        trial = Window(Block(140,80,16), Block(60,30,depth))
        path = self.root / ('sample_'+str(depth)+str(plane)+'.CATPart')
        path.write_bytes(with_display(create_k5(trial, Identity(1797341000,38110),local_plane=plane)))
        return path

    def test_external_and_local(self):
        for d in (10,12,16):
            p = self.make(d)
            before = p.read_bytes()
            r = screen(p, self.exe, local)
            self.assertEqual(r.get('error'), None)
            self.assertEqual('one_valid_step_solid', r['geometry'])
            t = r['local']['rectangle_test']
            self.assertTrue(t['consistent'])
            self.assertAlmostEqual(t['step_equivalent_depth_mm'], d)
            self.assertEqual(p.read_bytes(), before)

    def test_plane_diagnostic(self):
        a,b = [screen(self.make(10,v), self.exe, local) for v in (False,True)]
        self.assertIn('sketch_support_identity', a['local']['flags'])
        self.assertEqual([], b['local']['flags'])
        self.assertEqual(a['occt'], b['occt'])

    def test_mixed_data(self):
        cases = controls(self.make(10), self.make(12), self.exe)
        for k,r in cases.items():
            self.assertEqual('one_valid_step_solid', r['geometry'])
            self.assertIn('cross_representation_mismatch', r['local']['flags'])
            t = r['local']['rectangle_test']
            self.assertEqual(12 if k=='display' else 10, t['step_equivalent_depth_mm'])
            self.assertEqual(max(t['step_vs_spec_mm3'], t['step_vs_cgm_operands_mm3']),3600)

    def test_reference(self):
        import cadquery as cq
        ref = self.root / 'wrong.step'
        cq.exporters.export(cq.Workplane('XY').box(1,1,1),str(ref))
        r = screen(self.make(10), self.exe, reference=ref)
        self.assertFalse(r['reference']['match'])

    def test_invalid_input(self):
        p = self.root / 'short.CATPart'
        p.write_bytes(b'V5_CFV2')
        self.assertEqual(screen(p, self.exe)['geometry'],'unverified')
