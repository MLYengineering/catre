"""Offline K13 regressions. None of these tests invoke a viewer."""
from dataclasses import replace
import json
from pathlib import Path
import unittest

from catre.k13 import create
from catre.product import Identity
from tools.audit59 import reject
from tools.hole58 import inspect
from tools.k13 import BASE, CASES, STOCK, build, check
from tools.mixed55 import Experiment


class K13(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = build('base')
        cls.report = check(cls.raw)

    def test_native_structural_comparison(self):
        ref = Path(__file__).resolve().parents[1]/'state'/'h058.json'
        reference = json.loads(ref.read_text(encoding='utf-8'))
        sample,layouts = inspect(self.raw)
        signature = self.report['signature']
        self.assertEqual(layouts[signature],reference['layouts'][signature])
        self.assertEqual(sample['holes'][0]['dimensions'],[72,68])
        for r in reference['samples'].values():
            self.assertEqual([i['signature']==signature for i in r['holes']],
                             [True,False,False,False,True])

    def test_offsets_and_history(self):
        self.assertEqual(self.report['bore_mm'],vars(BASE))
        self.assertEqual(self.report['wall']['trim_z'],[0,9])
        self.assertEqual(len(self.report['programs']),8)
        self.assertEqual(len(self.report['wire']['result_faces']),9)
        self.assertEqual(self.report['native'],'untested')
        e = Experiment(self.raw)
        self.assertEqual(e.nodes[64].alias,'Bore_Blind')
        self.assertEqual(e.nodes[53].alias,'Position_Bore')
        self.assertEqual(e.fields(64)['StartLimit'],66)
        self.assertNotIn(60,e.owners)

    def test_changed_dimensions(self):
        for case,bore in CASES.items():
            with self.subTest(case=case):
                r = check(build(case))
                self.assertEqual(r['bore_mm'],vars(bore))
                self.assertEqual(r['signature'],self.report['signature'])
                self.assertEqual(r['wall']['xy'],[bore.x,bore.y])
                self.assertEqual(r['wall']['radius'],bore.diameter/2)

    def test_reallocated_object_ids(self):
        other = create(STOCK,BASE,Identity(1797811200,13100,line_id=6800))
        self.assertNotEqual(other,self.raw)
        self.assertEqual(check(other)['signature'],self.report['signature'])

    def test_crossed_links_and_stale_layers(self):
        result = reject(self.raw)
        self.assertEqual(len(result),10)
        self.assertEqual(result['dimension_target']['reason'],'parameter binding mismatch')
        self.assertEqual(result['stale_display']['reason'],'stale or invalid display cache')
        self.assertEqual(result['stale_result']['reason'],'stored bore depth')
        self.assertEqual(result['solver_id']['reason'],'solver axis mismatch')

    def test_refuse_unsupported_bores(self):
        for field,value in [('depth',16),('depth',18),('diameter',0),('x',64),('y',34),
                            ('depth',float('nan')),('diameter',True)]:
            with self.subTest(field=field,value=value), self.assertRaises(ValueError):
                create(STOCK,replace(BASE,**{field:value}),Identity(1797811200,13))

    def test_wrong_document(self):
        with self.assertRaises(ValueError):
            check(self.raw[:-35])


if __name__=='__main__':
    unittest.main()
