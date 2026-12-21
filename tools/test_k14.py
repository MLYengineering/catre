"""K14, R21 table interpretation and independent mesh moments."""
import json
import os
from pathlib import Path
import unittest

from examples.interop.mesh_centroid import measure
from tools import audit63, k13, k14, replay63, table61

STATE = Path(__file__).resolve().parents[1]/'state'


class Moments(unittest.TestCase):
    vertices = [(0,0,0),(1,0,0),(0,1,0),(0,0,1)]
    faces = [(0,2,1),(0,1,3),(0,3,2),(1,2,3)]

    def test_translation(self):
        for dx in (0,-1,100000):
            report = measure([(x+dx,y,z) for x,y,z in self.vertices],self.faces)
            self.assertAlmostEqual(report['volume_mm3'],1/6)
            self.assertEqual(report['centroid_mm'],[dx+.25,.25,.25])

    def test_invalid_inputs(self):
        vertices = self.vertices
        faces = self.faces
        for v,t in [(vertices,faces[:-1]),(vertices,[r[::-1] for r in faces]),
                    (vertices,faces+faces[:1]),(vertices,[(0,1,2)]+faces[1:]),
                    ([(float('nan'),0,0)]+vertices[1:],faces),
                    (vertices+[(x+5,y,z) for x,y,z in vertices],
                     faces+[tuple(i+4 for i in tri) for tri in faces])]:
            with self.assertRaises(ValueError):
                measure(v,t)


class ThroughTests(unittest.TestCase):
    def test_extent_is_independent_of_section(self):
        samples = json.loads((STATE/'h058.json').read_text())['samples']
        for name,(h,x,y,d) in k14.CASES.items():
            r = k14.check(k14.build(name))
            self.assertEqual(r['bore_mm'],dict(x=x,y=y,diameter=d))
            self.assertEqual(r['section_mm'],12)
            self.assertEqual(r['wall']['trim_z'],[0,h])
            self.assertEqual(len(r['wire']['perforated_caps']),2)
            for s in samples.values():
                self.assertEqual(r['signature'],s['holes'][1]['signature'])

    def test_do_not_mix_families(self):
        with self.assertRaises(ValueError):
            k14.check(k13.build('base'))
        with self.assertRaises(ValueError):
            k13.check(k14.build('base'))

    def test_crossed_controls(self):
        r = audit63.controls(k14.build('base'))
        self.assertEqual(len(r),6)
        self.assertEqual(r['type_enum']['reason'],'Up To Last signature')
        self.assertEqual(r['active_height']['reason'],'extent disagreement')

    @unittest.skipUnless(os.getenv('CATRE_DEV48'),'supply the H-048 pair')
    def test_both_saves(self):
        root = Path(os.environ['CATRE_DEV48'])
        for d in table61.audit(root).values():
            self.assertEqual(len(d['controls']),5)
            self.assertEqual([i['standard'].get('ea') for i in d['holes']],[None,None,None,198,None])
        stale,updated = replay63.audit(root).values()
        self.assertEqual((updated['program_matches'],updated['link_matches']),(35,35))
        self.assertEqual((stale['program_matches'],stale['link_matches']),(33,34))
        for d in (stale,updated):
            self.assertTrue(all(x[-1] for x in d['tails']))
            self.assertEqual((d['section_mm'],d['length_mm']),(12,25))
