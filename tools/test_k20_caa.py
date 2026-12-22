"""Check the read-only, standard-library R21 Hole report and its privacy boundary."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
from struct import pack
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

from examples.interop.k20_caa import observe
from tools import k20,solver77
from tools.roster48 import DEV

ROOT = Path(__file__).resolve().parents[1]
FOLDER = os.environ.get('CATRE_DEV48')


def cli(path):
    return subprocess.run([sys.executable,'-E','-S','-m','examples.interop.k20_caa',str(path)],
                          cwd=ROOT,text=True,capture_output=True,check=False)


class ReportTests(TestCase):
    def test_no_error_disclosure(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'private.CATPart'
            for data in (None,b'private CAD text'):
                if data:
                    path.write_bytes(data)
                result = cli(path)
                self.assertEqual((result.returncode,result.stdout),(1,''))
                self.assertNotIn('private',result.stderr)
                self.assertNotIn(folder,result.stderr)

    @skipUnless(FOLDER,'local CAAclean plate saves')
    def test_native_pair(self):
        reports = []
        for digest,_,_ in DEV[3:5]:
            result = cli(Path(FOLDER)/digest)
            self.assertEqual(result.returncode,0,result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['driving_mode'],'unverified')
            rows = report['holes']
            self.assertEqual([r['hole'] for r in rows],[64,101,136,182,228])
            self.assertEqual([r['position']['xy_mm'] for r in rows],
                             [[-65,-25],[-30,-25],[5,-25],[40,-25],[70,20]])
            for row in rows:
                self.assertNotEqual(row['position']['sketch'],row['section']['sketch'])
                for role in ('position','section'):
                    self.assertEqual(row[role]['constraints'],[])
            reports.append(report)
        self.assertEqual(*reports)

    @skipUnless(find_spec('scipy'),'K20 display generation requires SciPy')
    def test_k20(self):
        raw = k20.build('base')
        with TemporaryDirectory() as folder:
            path = Path(folder)/'private.CATPart'
            path.write_bytes(raw)
            result = cli(path)
            self.assertEqual(path.read_bytes(),raw)
        self.assertEqual((result.returncode,result.stderr),(0,''))
        self.assertNotIn('private',result.stdout)
        self.assertNotIn('Bore_Through',result.stdout)
        hole, = json.loads(result.stdout)['holes']
        p = hole['position']
        self.assertEqual([hole['hole'],p['sketch'],p['solver'],p['support'],p['point']],
                         [93,82,83,84,88])
        self.assertEqual(p['axes'],dict(H=86,V=87))
        self.assertEqual(p['xy_mm'],[-55,-25])
        self.assertEqual(p['constraints'],[
            dict(constraint=118,type=33,axis='V',coordinate='X',length=117,offset_mm=55),
            dict(constraint=120,type=33,axis='H',coordinate='Y',length=119,offset_mm=25)])
        self.assertEqual(hole['section']['constraints'],[])
        mirrored = observe(k20.build('mirror'))['holes'][0]['position']
        self.assertEqual(mirrored['constraints'],p['constraints'])
        self.assertEqual(mirrored['xy_mm'],[55,-25])
        position, = [s for s in solver77.trace(raw) if s['role']=='position']
        a,b = position['dimensions'][0]['span']
        with self.assertRaises(ValueError):
            observe(raw[:a]+pack('<d',54)+raw[b:])
