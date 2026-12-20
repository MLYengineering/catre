"""Centroid checks independent of triangle ordering and synthetic CAD evidence."""
from importlib.util import find_spec
import json
from pathlib import Path
import unittest

from catre.mounting import compile_design,parse_design
from catre.product import Identity
from tools.audit50 import samples
from tools.position50 import centroid, compare

ROOT = Path(__file__).resolve().parents[1]


class PositionTests(unittest.TestCase):
    def test_triangle_weight_and_retriangulation(self):
        points = [(0,0,0),(6,0,0),(6,2,0),(0,2,0),(1,1,0)]
        for triangles in [[(0,1,2),(0,2,3)],[(0,1,4),(1,2,4),(2,3,4),(3,0,4)]]:
            x,y,z = centroid(points,triangles)
            self.assertAlmostEqual(x,3)
            self.assertAlmostEqual(y,1)
            self.assertEqual(z,0)
        for bad in [[],[(1,1,2)],[(1,3,-1)],[(0,1,5)]]:
            with self.assertRaises(ValueError):
                centroid(points,bad)

    def test_paired_digests(self):
        r = json.loads((ROOT/'state/h050_parser.json').read_text())['version_diff']
        p = json.loads((ROOT/'state/h050_position.json').read_text())
        for key in ('a','b'):
            self.assertEqual(r['inputs'][key]['sha256'],p[key])
        self.assertEqual(r['geometry']['face_groups_changed'],0)
        self.assertEqual(len(p['changed']),4)
        self.assertEqual(sum(abs(v['delta_mm'][0]-15)<1e-4 for v in p['changed']),2)

    @unittest.skipUnless(find_spec('catpart'),'optional upstream exporter required')
    def test_positions_with_fixed_and_distinct_document_ids(self):
        docs = {}
        for i,(name,doc) in enumerate(samples()):
            if name in ('K10','K10_shift'):
                design = parse_design(json.dumps(doc))
                docs[name] = compile_design(design,Identity(1797760000+i,43000+i))[0]
                if name=='K10_shift':
                    same_id = compile_design(design,Identity(1797760000,43000))[0]
        a,b = docs['K10'],docs['K10_shift']
        report = compare(a,b)
        self.assertEqual(report,json.loads((ROOT/'state/h050_position.json').read_text()))
        self.assertEqual(compare(a,a)['changed'],[])
        self.assertEqual(compare(a,same_id)['changed'],report['changed'])
