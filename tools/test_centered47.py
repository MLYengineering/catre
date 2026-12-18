"""H-047 offline regression checks. Never open negative controls in a viewer."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from catre.centered import compile_design, inspect, parse_design
from catre.check_document import read_regions
from catre.k59_measure import radius_slots
from catre.product import Identity
from catre.spec_stream import parse
from tools.audit47 import (CIRCLE, RECT, SAMPLES, compare_reference, describe,
                           equations, pad_fragments)
from tools.centered47 import write


class CenteredTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.uid = Identity(1797670000,39700)
        cls.source = CIRCLE.read_text()
        cls.raw, cls.report = compile_design(parse_design(cls.source), cls.uid)
        cls.regions = read_regions(cls.raw)

    def test_published_controls_and_identity(self):
        old = compile_design(parse_design(self.source), self.uid, legacy_base=True)[0]
        self.assertEqual(old, (SAMPLES/'K5_9.CATPart').read_bytes())
        rect = compile_design(parse_design(RECT.read_text()), Identity(1797668400,38511))[0]
        self.assertEqual(rect, (SAMPLES/'K5_7.CATPart').read_bytes())
        change = compare_reference(old, self.raw)
        self.assertEqual(change['changed_payloads'], [16,23,30,36,39])
        self.assertFalse(self.report['catia_tested'])

    def test_shared_pad(self):
        rect = compile_design(parse_design(RECT.read_text()),self.uid)[0]
        self.assertEqual(pad_fragments(rect)[0], pad_fragments(self.raw)[0])
        self.assertEqual(equations(self.regions[16].payload,15)['rank'], 8)
        self.assertEqual(self.report['paths']['Pocket'], (62,70,55))
        self.assertEqual(self.report['scene']['feature'], 63)

    def test_resolved_graph_round_trip(self):
        design, report = inspect(self.raw)
        self.assertEqual(report['depth_mm'], 10)
        self.assertEqual(report['roof_mm'], 6)
        self.assertNotIn('roof_mm', design.as_dict()['operations'][1])
        self.assertEqual(compile_design(design,self.uid)[0], self.raw)

    def test_thicker_stock(self):
        for circular in (True,False):
            for i, d, roof in [(2,18,6), (3,10,14)]:
                doc = describe(i,circular)
                doc['operations'].reverse()
                doc['sketches'].reverse()
                _, report = compile_design(parse_design(json.dumps(doc)),self.uid)
                self.assertEqual((report['depth_mm'],report['roof_mm']), (d,roof))

    def test_bad_inputs(self):
        for values in ({'length':10}, {'roof_mm':0}, {'roof_mm':16}, {'roof_mm':True},
                       {'roof_mm':-1}, {'previous':'cut.ResultOUT'}, {'kind':'Pad'}):
            doc = json.loads(self.source)
            doc['operations'][1].update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
        for values in ({'x':1}, {'support':'base.top'}, {'dimensions':[40]},
                       {'dimensions':[True]}, {'dimensions':[float('nan')]},
                       {'dimensions':[10,5]}, {'name':'outline'}):
            doc = json.loads(self.source)
            doc['sketches'][1].update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                parse_design(json.dumps(doc))
        with self.assertRaises(ValueError):
            parse_design(self.source.replace('"unit":', '"unit":"cm","unit":'))
        with self.assertRaises(ValueError):
            parse_design(self.source.replace('"mm"', '"cm"'))

    def test_stale_scene_ids(self):
        cache = self.regions[36]
        scene = read_regions(cache.payload)[12]
        for offset, value in [(131,61),(183,0)]:
            pos = cache.offset+scene.offset+offset
            bad = self.raw[:pos]+value.to_bytes(4,'little')+self.raw[pos+4:]
            with self.assertRaisesRegex(ValueError,'stale scene reference'):
                inspect(bad)

    def test_stale_profile_and_solver(self):
        region = self.regions[16]
        rows = parse(region.payload).rows
        for serial in [2,55,62,70,79]:
            r = rows[serial-1]
            pos = region.payload.index(r.data, r.link, r.link_end) + len(r.data) - 1
            if serial == 2:
                pos -= 2
            i = region.offset+pos
            bad = self.raw[:i]+bytes([self.raw[i]^1])+self.raw[i+1:]
            with self.subTest(serial=serial), self.assertRaises((ValueError, KeyError, IndexError)):
                inspect(bad)

    def test_disagreeing_radius(self):
        region = self.regions[16]
        for tag in radius_slots(region.payload).values():
            i = region.offset + tag + 7
            with self.assertRaises(ValueError):
                inspect(self.raw[:i]+bytes([self.raw[i]^1])+self.raw[i+1:])

    def test_exclusive_output(self):
        with TemporaryDirectory() as td:
            out = Path(td)/'part.CATPart'
            write(RECT,out)
            before = out.read_bytes()
            with self.assertRaises(FileExistsError):
                write(CIRCLE,out)
            self.assertEqual(before,out.read_bytes())
