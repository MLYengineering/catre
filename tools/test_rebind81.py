"""Regenerate named controls and check the exact scope of the rebind."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from catre.check_document import read_regions
from tools import key80,rebind81


class RebindTests(TestCase):
    def test_matrix(self):
        corrections = trials = 0
        for family,(module,names) in rebind81.TRIALS.items():
            for case in names:
                with self.subTest(family=family,case=case):
                    previous = module.build(case)
                    raw,report = rebind81.build(family,case)
                    self.assertTrue(report['legacy_reader_error'])
                    self.assertEqual(len(raw),len(previous))
                    self.assertEqual(len(key80.inspect(raw)),report['bindings_checked'])
                    first,last = read_regions(previous),read_regions(raw)
                    self.assertEqual([k for k in first if first[k]!=last[k]],[16])
                    undo = bytearray(raw)
                    for item in report['changes']:
                        lo,hi = item['file_span']
                        self.assertEqual(previous[lo:hi],b'\xe1')
                        self.assertEqual(raw[lo:hi],b'\xcd')
                        undo[lo:hi] = previous[lo:hi]
                        corrections += 1
                    self.assertEqual(undo,previous)
                    trials += 1
        self.assertEqual((trials,corrections),(37,112))

    def test_reject_unknown_and_incomplete(self):
        for args in [('k17','base'),('k20','base'),('k18','input.CATPart')]:
            with self.assertRaises(ValueError):
                rebind81.build(*args)
        module = rebind81.TRIALS['k13'][0]
        rows = key80.inspect(module.build('base'),strict=False)
        last = rows[-1]
        for wrong in (rows[:-1],rows+[last],rows[:-1]+[dict(last,target=29)],
                      rows[:-1]+[dict(last,span=rows[0]['span'])]):
            with patch.object(key80,'inspect',return_value=wrong),self.assertRaises(ValueError):
                rebind81.build('k13','base')

    def test_cli_writes_exclusively(self):
        with TemporaryDirectory() as folder,redirect_stdout(StringIO()):
            target = Path(folder)/'corrected.CATPart'
            with patch.object(sys,'argv',['rebind81','k13','base',str(target)]):
                rebind81.main()
                self.assertEqual(target.read_bytes(),rebind81.build('k13','base')[0])
                with self.assertRaises(FileExistsError):
                    rebind81.main()
            with patch.object(sys,'argv',['rebind81','k13','base',str(target.with_suffix('.txt'))]):
                with self.assertRaises(ValueError):
                    rebind81.main()
            self.assertEqual(list(target.parent.iterdir()),[target])
