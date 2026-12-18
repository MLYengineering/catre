"""Regression and negative controls for the K9 generated family."""
import json
from pathlib import Path
import tempfile
import unittest

from catre.check_document import read_regions
from catre.display import validate_cache
from catre.mounting import compile_design, inspect, model, parse_design
from catre.product import Identity
from tools.audit48 import SOURCE, ranges, samples
from tools.mount48 import write

UID = Identity(1797680000,42000)


def build(key):
    return compile_design(parse_design(json.dumps(dict(samples())[key])),UID)[0]


class MountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = build('K9')
        cls.moved = build('K9_MoveA')

    def test_roundtrip(self):
        design, report = inspect(self.base)
        self.assertEqual(compile_design(design,UID)[0],self.base)
        self.assertEqual([o.length for o in design.operations],[24,14,24,24])
        self.assertEqual([(r['topology']['faces'],r['topology']['euler'])
                          for r in report['stages']],[(11,2),(13,0),(15,-2)])
        self.assertTrue(validate_cache(self.base, read_regions(self.base)))
        self.assertEqual([o.length for o in inspect(build('K9_Thick'))[0].operations],[30,20,30,30])

    def test_placement(self):
        first,base = inspect(self.base)
        second,moved = inspect(self.moved)
        self.assertEqual(base['stages'],moved['stages'])
        a,b = model(first).cuts,model(second).cuts
        self.assertEqual((a[1].y,b[1].y),(-12,12))
        self.assertEqual((a[0],a[2]),(b[0],b[2]))
        self.assertNotEqual(base['sha256'],moved['sha256'])

    def test_same_id_order(self):
        other = build('swap_order')
        a,b = [inspect(raw)[1]['stages'] for raw in (self.base,other)]
        self.assertNotEqual(a[1]['expected_mm3'],b[1]['expected_mm3'])
        self.assertAlmostEqual(a[2]['expected_mm3'],b[2]['expected_mm3'])
        self.assertNotEqual(read_regions(self.base)[16].payload,read_regions(other)[16].payload)

    def test_wrong_placement_and_stale_display(self):
        baseline,moved = map(read_regions,(self.base,self.moved))
        # Insert both moved model streams into the baseline wrapper, keeping the
        # actual baseline display (its compressed size is different).
        self.assertEqual(baseline[23].payload,moved[23].payload)
        stale = bytearray(self.base)
        for index in (16,20):
            r = baseline[index]
            self.assertNotEqual(r.payload,moved[index].payload)
            self.assertEqual(len(r.payload),len(moved[index].payload))
            mixed = bytearray(self.base)
            region = slice(r.offset,r.offset+len(r.payload))
            mixed[region] = stale[region] = moved[index].payload
            with self.subTest(region=index), self.assertRaisesRegex(ValueError,'CGM circle placement'):
                inspect(bytes(mixed))
        with self.assertRaisesRegex(ValueError,'stale curved display'):
            inspect(bytes(stale))

    def test_mask_corruption(self):
        offset = read_regions(self.base)[20].offset
        rows = ranges(self.base)['shells']
        self.assertEqual([row['count'] for row in rows],[11,13,15])
        for row in rows[1:]:
            for distance,mask in [(5,1),(3,1),(3,128),(1,1)]:
                broken = bytearray(self.base)
                broken[offset+row['span'][1]-distance] ^= mask
                with self.subTest(row=row,distance=distance,mask=mask), self.assertRaises(ValueError):
                    inspect(bytes(broken))

    def test_bad_source(self):
        for index,changes in [(2,dict(x=-48)),(2,dict(x=-82)),(3,dict(x=-62,y=-12)),
                              (3,dict(x=float('inf'))),(1,dict(x=1)),(2,dict(dimensions=[0]))]:
            doc = json.loads(SOURCE.read_text())
            doc['sketches'][index].update(changes)
            with self.subTest(case=changes), self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
        for index,changes in [(1,dict(roof_mm=0)),(2,dict(through=False)),(2,dict(length=24)),
                              (3,dict(previous='recess.ResultOUT')),(3,dict(sketch='left'))]:
            doc = json.loads(SOURCE.read_text())
            doc['operations'][index].update(changes)
            with self.subTest(case=changes), self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
        with self.assertRaises(ValueError):
            parse_design(SOURCE.read_text().replace('"unit":','"unit":"inch","unit":'))

    def test_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'test.CATPart'
            path.write_bytes(b'protected')
            with self.assertRaises(FileExistsError):
                write(SOURCE,path)
            self.assertEqual(path.read_bytes(),b'protected')
