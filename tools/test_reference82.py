"""The recorded digest and a supplied archive must agree independently."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from tools import reference82


class HistoricalReferences(TestCase):
    def test_present_and_absent(self):
        for name in reference82.REFERENCES:
            with self.subTest(name=name),TemporaryDirectory() as folder:
                root = Path(folder)
                raw,report = reference82.reference(name,root)
                self.assertFalse(report['archive_checked'])
                path = root/('CATIA-'+name.replace('_','.')+'-Skizzentest.zip')
                with ZipFile(path,'x') as out:
                    out.writestr(name+'.CATPart',raw)
                data,report = reference82.reference(name,root)
                self.assertTrue(report['archive_checked'])
                self.assertEqual(raw,data)

    def test_independent_failures(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            raw = reference82.rebuild('K5_5')
            bad = raw[:-1]+bytes([raw[-1]^1])
            with patch.object(reference82,'rebuild',return_value=bad):
                with self.assertRaisesRegex(ValueError,'reference drift'):
                    reference82.reference('K5_5',root)
            with ZipFile(root/'CATIA-K5.5-Skizzentest.zip','x') as out:
                out.writestr('K5_5.CATPart',bad)
            with self.assertRaisesRegex(ValueError,'archive drift'):
                reference82.reference('K5_5',root)
