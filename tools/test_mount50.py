"""Variable mounting chains and fail-closed boundaries for H-050."""
import json
from pathlib import Path
import unittest

from catre.check_document import read_regions
from catre.display import validate_cache
from catre.mounting import compile_design, inspect, parse_design
from catre.product import Identity
from tools.audit48 import ranges
from tools.audit50 import samples


class ChainTests(unittest.TestCase):
    def build(self,doc):
        design = parse_design(json.dumps(doc))
        return compile_design(design,Identity(1797760000,43000))

    def test_variable_history(self):
        for name,doc in samples():
            with self.subTest(case=name):
                raw,report = self.build(doc)
                stages = report['stages']
                self.assertEqual(len(stages),len(doc['operations'])-1)
                faces = 11
                through = 0
                for index,o in enumerate(doc['operations'][2:],1):
                    through += int(o.get('through',False))
                    faces += 2 if o.get('through') else 3
                    self.assertEqual(stages[index]['topology']['faces'],faces)
                    self.assertEqual(stages[index]['topology']['euler'],2-2*through)
                self.assertEqual(report['scene']['feature'],stages[-1]['solid'])

    def test_byte_stability_and_identity(self):
        name,doc = next(samples())
        raw,report = self.build(doc)
        result = json.loads((Path(__file__).resolve().parents[1]/'state/h050.json').read_text())
        self.assertEqual(result['cases'][0]['sha256'],report['sha256'])
        self.assertTrue(validate_cache(raw,read_regions(raw)))
        doc['operations'].reverse()
        doc['sketches'].reverse()
        self.assertEqual(self.build(doc)[0],raw)

    def test_fourth_byte_and_depth(self):
        raw,_ = self.build(next(samples())[1])
        decoded,_ = inspect(raw)
        self.assertEqual([o.length for o in decoded.operations],[20,14,20,20,20,20,8,12])
        final = ranges(raw)['shells'][-1]
        self.assertEqual((final['count'],len(bytes.fromhex(final['control']))),(25,6))
        for bit in (1,128):
            bad = bytearray(raw)
            bad[read_regions(raw)[20].offset+final['span'][1]-3] ^= bit
            with self.assertRaises(ValueError):
                inspect(bytes(bad))

    def test_budgets_and_collisions(self):
        for mode in ('too_many_points','shell','touching','moved_to_corner','seventh','too_deep'):
            doc = next(samples())[1]
            profiles,ops = doc['sketches'],doc['operations']
            if mode=='too_many_points':
                for p in profiles[2:6]:
                    p['dimensions'] = [6]
            elif mode=='shell':
                for op in ops[2:4]:
                    del op['through']
                    op['length'] = 7
            elif mode=='touching':
                profiles[-1].update(x=54,y=0)
            elif mode=='moved_to_corner':
                profiles[-1].update(x=-78,y=40)
            elif mode=='seventh':
                profiles.append(dict(profiles[-1],name='extra',x=0,y=40))
                ops.append(dict(ops[-1],name='extraCut',sketch='extra',previous='cutF.ResultOUT'))
            elif mode=='too_deep':
                ops[-1]['length'] = 21
            with self.subTest(reason=mode), self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
