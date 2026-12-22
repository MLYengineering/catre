"""K20 read-only geometry checks and a control that exchanges the two axes."""
from importlib.util import find_spec
from math import dist
import shutil
from unittest import TestCase,skipUnless

from tools import audit74,audit79,k19,k20


@skipUnless(find_spec('scipy'),'K20 display generation requires SciPy')
class PositionTests(TestCase):
    def test_solver(self):
        old = audit79.position_solver(k19.build('base'))
        new = audit79.position_solver(k20.build('base'))
        self.assertEqual((old['sketch'],old['solver']),(new['sketch'],new['solver']))
        self.assertEqual([len(x['indexed_constraints']) for x in (old,new)],[0,2])

    def test_first_two_solids(self):
        baseline = audit79.geometry(k20.build('base'))
        for case in ('move','move_y','equal','mirror'):
            with self.subTest(case=case):
                view = audit79.geometry(k20.build(case))
                self.assertEqual(view['prefix_sha256'],baseline['prefix_sha256'])
                self.assertEqual(view['center_mm'],list(k20.CASES[case][3:5]))
                self.assertNotEqual(view['center_mm'],baseline['center_mm'])

    @skipUnless(find_spec('catpart') and find_spec('vtkmodules'),'local display readers')
    def test_wrong_axis(self):
        source,target,base = [k20.CASES[k] for k in ('move','move_y','base')]
        self.assertEqual(dist(source[3:5],base[3:5]),dist(target[3:5],base[3:5]))
        raw = k20.build('move')
        mesh = audit74.display(raw,*source)
        recovered = audit79.center(mesh,source[0],source[-1],True)
        self.assertLess(dist(recovered,source[3:5]),.0002)
        self.assertGreater(dist(recovered,target[3:5]),7)
        with self.assertRaisesRegex(ValueError,'display rim'):
            audit74.display(raw,*target)

    @skipUnless(find_spec('cadquery') and find_spec('catpart') and find_spec('vtkmodules')
                and shutil.which('cadmpeg'),'multi-reader geometry audit')
    def test_readers(self):
        result = audit79.audit()
        x,y,cross = result['displacements'][:3]
        self.assertAlmostEqual(x['measured_mm3'],y['measured_mm3'],places=6)
        self.assertFalse(result['parser_x_vs_y']['same_hole_rims'])
        self.assertTrue(result['parser_x_vs_y']['same_pocket_rims'])
        self.assertGreater(cross['measured_mm3'],x['measured_mm3'])
        self.assertEqual(len(result['cases']),5)
        for row in result['cases'].values():
            self.assertEqual([stage['faces'] for stage in row['cgm']],[6,9,11])
            self.assertTrue(row['step']['valid'])
        row = dict(result['cases']['move'],display=result['cases']['move_y']['display'])
        with self.assertRaisesRegex(ValueError,'display axis'):
            audit79.check_center(row,k20.CASES['move'])
