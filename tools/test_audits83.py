"""K21 development regression. The synthetic and selection checks require no CAD software."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from tools import audit83, audit84

ROOT = Path(__file__).resolve().parents[1]
DEV = os.getenv('CATRE_DEV83')


class AuditTests(TestCase):
    def test_require_complete_development_selection(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root/'manifest.csv'
            manifest.write_text('sha256,split,repo,path,kind\n', encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'incomplete development manifest'):
                list(audit83.inputs(root,manifest))
            digest = next(iter(json.loads(audit83.BEFORE.read_text())['files']))
            (root/digest).write_bytes(b'wrong input')
            with self.assertRaisesRegex(ValueError,'development digest mismatch'):
                list(audit83.inputs(root))

    def test_root_count_shifts_the_parallel_identifier_vector(self):
        v = dict(roots=[2,67,3], serials=[9,11,13,-1,-1,15,-1,26,-1,25,-1],
                 owners=[-1]*3+[-1,-1,3,3]*2,
                 objects=[100,200,300,109,111,113,-1,-1,115,-1,126,-1,125,-1])
        self.assertEqual(audit84.member_pairs(v),[(15,115),(25,125)])
        v['owners'][-2:] = [67,67]
        self.assertEqual(audit84.member_pairs(v),[(15,115)])

    def test_malformed_vector_length(self):
        with self.assertRaisesRegex(ValueError,'mode vector length'):
            audit84.vectors(bytes.fromhex('ffffffff'))


class DevelopmentTests(TestCase):
    @skipUnless(DEV,'set CATRE_DEV83 to the 40 digest-named development inputs')
    def test_native_development_regression(self):
        for run, filename in ((audit83.audit,'h083.json'),(audit84.audit,'h084.json')):
            with self.subTest(filename=filename):
                expected = json.loads((ROOT/'state'/filename).read_text(encoding='utf-8'))
                self.assertEqual(run(Path(DEV)),expected)
