"""Tests for whole specification framing and the two independent clock coordinates."""
import json
import os
from pathlib import Path
from unittest import TestCase, skipUnless

from catre.check_document import read_regions
from catre.construct import scalar
from catre.spec_stream import parse
from tools import revisions85 as rev, spec91
from tools.mixed55 import Experiment

DEV = os.environ.get('CATRE_DEV48')
PAIR = rev.PAIRS['version']
HERE = Path(__file__).resolve().parents[1]


class ClockTests(TestCase):
    def test_rollover(self):
        save = spec91.Save(7200,75)
        self.assertEqual(save.tick(20),55)
        self.assertEqual(spec91.Save.from_root(save.label('.'+'0'*31)),save)

    def test_reject_ambiguous_clock(self):
        for name in ('.'+'0'*31,'.'+'1'*30,'x'+'1'*31):
            with self.assertRaises(ValueError):
                spec91.Save.from_root(name)


@skipUnless(DEV and all((Path(DEV)/k).is_file() for k in PAIR),'local version pair')
class VersionTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first,cls.second = [spec91.checked(Path(DEV),d) for d in PAIR]
        cls.save = spec91.Save.from_root(read_regions(cls.second)[2].name)

    def test_every_frame(self):
        stream = spec91.predict(self.first,self.save)
        self.assertEqual(stream,read_regions(self.second)[16].payload)
        design = parse(stream)
        self.assertEqual([r.kind for r in design.rows[-2:]],['String','ParameterSet'])
        self.assertEqual(len(design.attrs),len(design.rows))
        self.assertEqual(spec91.ranges(stream)['dictionary'][-1],len(stream))

    def test_reject_stale_clock_and_altered_height(self):
        e = Experiment(self.first)
        _,_,p = rev.height(e)
        q = e.base+e.rows[2].end-5
        for bad in (self.first[:p]+scalar(24)[1:]+self.first[p+8:],
                    self.first[:q]+bytes([self.first[q]^1])+self.first[q+1:]):
            with self.assertRaises(ValueError):
                spec91.predict(bad,self.save)
        with self.assertRaises(ValueError):
            spec91.predict(self.first,spec91.Save.from_root(read_regions(self.first)[2].name))

    def test_counter_does_not_change_fields(self):
        actual = read_regions(self.second)[16].payload
        altered = spec91.predict(self.first,spec91.Save(self.save.epoch,self.save.slot+1))
        self.assertNotEqual(altered,actual)
        for part,(start,end) in spec91.ranges(actual).items():
            if part!='objects':
                self.assertEqual(altered[start:end],actual[start:end])

    def test_snapshot(self):
        names = json.loads((HERE/'state/h083.json').read_text())['files']
        if not all((Path(DEV)/k).is_file() for k in names):
            self.skipTest('H-083 development inputs')
        self.assertEqual(spec91.measure(Path(DEV)),json.loads((HERE/'state/h091.json').read_text()))
