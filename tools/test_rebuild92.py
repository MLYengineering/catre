"""Whole-document controls. Keep the two real revisions off the public test path."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import shutil
import subprocess
from unittest import TestCase, skipUnless

from catre.archive import Entry, pack
from catre.check_document import read_regions
from tools import history89, interop92, metadata92, rebuild92 as r, revisions85, spec91

HERE = Path(__file__).resolve().parents[1]
DEV = os.environ.get('CATRE_DEV48')
PAIR = revisions85.PAIRS['version']
HAS_PAIR = DEV and all((Path(DEV)/k).is_file() for k in PAIR)
EXTRAS = find_spec('catpart') and find_spec('PIL')


class SyntheticTests(TestCase):
    def test_clock_round_trip_and_precision(self):
        for ms in (0,1,1<<32,13209112010001):
            self.assertEqual(r.decode_time(r.encode_time(ms)),ms)
        with self.assertRaises(ValueError):
            r.decode_time(b'\0\0\0\1'+bytes(4))

    def test_compare_length_and_payload(self):
        self.assertIsNone(r.difference(b'foo',b'foo'))
        self.assertEqual(r.difference(b'foo',b'food'),3)
        self.assertEqual(r.difference(b'abc',b'axc'),1)

    def test_repack_and_reject_directory_replacement(self):
        name = spec91.Save(7200,75).label('.'+'0'*31)
        entries = [Entry(name,1), Entry('CATIA1',2), Entry('Body',3,b'abc'),Entry('Tail',2,b'xyz')]
        raw = pack(entries,name,120000)
        regions = read_regions(raw)
        catalog = r.Catalog.read(regions)
        self.assertEqual(r.assemble(regions,catalog,{}),raw)
        changed = r.assemble(regions,catalog,{4:b'abcdef'})
        self.assertEqual(r.comparison(changed,raw)['regions']['4'][-1],3)
        with self.assertRaises(ValueError):
            r.assemble(regions,catalog,{3:b'x'})

    def test_broken_lookup(self):
        with self.assertRaises(ValueError):
            metadata92.rotate(bytes(32),bytes(64))


@skipUnless(HAS_PAIR and EXTRAS,'local version pair, catpart-parser and Pillow')
class DevelopmentTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = spec91.checked(Path(DEV),PAIR[0])
        cls.generated = r.build(cls.first)
        cls.regions = read_regions(cls.generated)
        cls.catalog = r.Catalog.read(cls.regions)
        cls.target = spec91.checked(Path(DEV),PAIR[1])

    def test_local_edit(self):
        result = r.validate(self.first,self.generated)
        self.assertEqual((result['mm'],result['records']),([25,31],[145,147]))
        self.assertEqual((result['vertices'],result['triangles']),(220,440))
        self.assertEqual(r.comparison(self.generated,self.target)['exact_regions'],37)
        picture = r.thumbnail(self.generated,self.target)
        self.assertGreater(picture['intersection']/picture['union'],.9)
        self.assertNotEqual(self.regions[45].payload,read_regions(self.first)[45].payload)

    def test_stale_components(self):
        old = read_regions(self.first)
        for i in [16,20,23,26,30,36]:
            with self.subTest(region=i):
                stale = r.assemble(self.regions,self.catalog,{i:old[i].payload})
                with self.assertRaises(ValueError):
                    r.validate(self.first,stale)

    def test_replay_boundary(self):
        native = read_regions(self.target)
        context = r.Catalog.read(native)
        layout = history89.measured_layout(self.first,self.target)
        output = r.build(self.first,catalog=context,layout=layout)
        audit = r.comparison(output,self.target)
        self.assertEqual([k for k,v in audit['regions'].items() if v[-1] is not None],['45'])
        self.assertEqual(r.assemble(read_regions(output),context,{45:native[45].payload}),self.target)

    def test_resaves(self):
        if not all((Path(DEV)/d).is_file() for pair in r.renewal87.PAIRS.values() for d in pair):
            self.skipTest('three local pairs')
        self.assertEqual(r.resaves(Path(DEV)),{k:[6,7,33,39,44] for k in r.renewal87.PAIRS})

    @skipUnless(shutil.which('cadmpeg'),'optional cadmpeg CLI')
    def test_optional_reader(self):
        version = subprocess.check_output(['cadmpeg','--version'],text=True).strip()
        if version!='cadmpeg 0.7.12':
            self.skipTest('cadmpeg 0.7.12 comparison')
        result = interop92.audit(Path(DEV))
        self.assertEqual(result,json.loads((HERE/'state/h092_interop.json').read_text()))
        self.assertEqual(result['profiles']['v2'],result['profiles']['candidate'])
        self.assertEqual(result['against_candidate']['v1']['geometry'],'disagree')
        self.assertEqual(result['against_candidate']['v2']['geometry'],'agree')
