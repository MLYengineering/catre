"""The parts for a native session: written, read back, and in the form of public parts. Needs node."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import cad_cases, catalog151, constraints191, recipes194, rows172, table188

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'node builds the designs')
class Cases(unittest.TestCase):
    def test_every_case_is_written_as_public_parts_are(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run(['node', str(ROOT/'tools/cad/cases.mjs'), folder], check=True, capture_output=True)
            parts = cad_cases.write(folder)
            listed = json.loads((Path(folder)/'cases.json').read_text())
            self.assertEqual((len(parts), listed['catia_tested']), (7, False))
            table = table188.recorded()
            for case in listed['cases']:
                raw = (Path(folder)/f'{case["name"]}.CATPart').read_bytes()
                spec = rows172.specification(raw)
                self.assertEqual([found for *_, found in recipes194.check(raw) if found], [], case['name'])
                self.assertEqual([f for f in table188.judge(spec, table)[0] if f[0] == 'contradiction'], [], case['name'])
                self.assertEqual({r: v for r, v in constraints191.check(constraints191.Part(spec))[0].items() if v[0] != v[1]}, {}, case['name'])
                found = catalog151.inspect(raw)
                self.assertEqual((found['unresolved'], found['wrong_usage']), ([], []), case['name'])


if __name__ == '__main__':
    unittest.main()
