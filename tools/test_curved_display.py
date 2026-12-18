"""No external applications. Reconstruct our known graphics in memory only."""
import unittest
from catre.design import Identity
from catre.display import with_display
from catre.display_check import probe,check
from catre.check_document import read_regions
from audit_curved_display import candidate,streams,verify_links,shell
from audit_next import design,mesh_data

class CurvedTests(unittest.TestCase):
    def source(self,name):
        blob,_=design(name).compile(Identity(1797336803,31103))
        return blob if len(read_regions(blob))==40 else with_display(blob)

    def test_points_and_curves(self):
        for name in ('Z1','K1','K2','K3','K4','K6A','K6B','K8','K8_R10','K8_L'):
            with self.subTest(name=name):
                src=self.source(name)
                a,r,_=streams(src)
                old=probe(a,r)
                self.assertFalse(old['vertex_count_ok'])
                self.assertEqual(old['edges_with_arc'],0)
                data=candidate(src)
                aa,rr,_=streams(data)
                result=check(aa,rr)
                self.assertEqual(result['vertex_count'],old['vertex_count'])
                self.assertEqual(result['samples'],old['samples'])
                self.assertEqual(result['normal_matches'],result['normal_count'])
                self.assertGreater(result['edges_with_arc'],0)
                self.assertEqual(mesh_data(src),mesh_data(data))

    def test_swapped_vertex_ids(self):
        src=self.source('K8')
        r=read_regions(src)
        mesh=shell(r[20].payload,r[23].payload)
        scene,reps,_=streams(candidate(src))
        i=probe(scene,reps)['vertex_codes'][0]
        swapped=reps[:i]+reps[i+7:i+14]+reps[i:i+7]+reps[i+14:]
        with self.assertRaisesRegex(ValueError,'vertex id mapping'):
            verify_links(scene,swapped,mesh)

    def test_controls(self):
        for name in ('K5','K7','K7_22'):
            src=self.source(name)
            a,r,_=streams(src)
            self.assertTrue(probe(a,r)['vertex_count_ok'])
            with self.assertRaises(ValueError):candidate(src)
    def test_guardrails(self):
        a,b,_=streams(candidate(self.source('K8')))
        c,d,_=streams(candidate(self.source('K6A')))
        with self.assertRaises(ValueError):check(c,b)
        with self.assertRaises(ValueError):check(a,d)
