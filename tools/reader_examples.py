"""Reproduce the own-file benchmark from existing local project releases."""
from pathlib import Path
from zipfile import ZipFile
from tempfile import TemporaryDirectory
import json
import shutil
from reader_lab import audit
from reader_check import screen

ROOT = Path(__file__).resolve().parents[1]
def main():
    archives = ['CATIA-K5.1-Anzeigetest.zip', 'CATIA-K5.2-Skizzentest.zip',
                'CATIA-K6-K7-Testpaket.zip', 'CATIA-K8-Testpaket.zip',
                'CATIA-R21-K1.2-K6.2-K8.1-Testpaket.zip']
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in archives:
            with ZipFile(ROOT.parent/name) as z:
                for key in z.namelist():
                    if (key.endswith('.CATPart') and key.startswith(('CATPart/', 'K'))) or key.endswith('.step'):
                        dest = folder/Path(key).name
                        if dest.exists():
                            raise ValueError('ambiguous input')
                        dest.write_bytes(z.read(key))
        series = ROOT/'work/k52'
        result = audit(folder, series)
        if len(result['parts']) != 16:
            raise ValueError('unexpected benchmark size')
        for stem, row in result['parts'].items():
            if row['geometry'] == 'unverified':
                continue
            root = series if stem.startswith('ref_') else folder
            ref = folder/(stem+'.step')
            if stem == 'K5_1':
                ref = folder/'K5-Kontrolle.step'
            if not ref.exists():
                ref = series/(stem+'.step')
            test = screen(root/(stem+'.CATPart'), shutil.which('cadmpeg'), reference=ref)
            if test.get('sha256') != row['sha256'] or 'reference' not in test:
                raise RuntimeError([stem, test.get('error')])
            row['reference'] = test['reference']
        return result

if __name__ == '__main__':
    print(json.dumps(main(), indent=2, allow_nan=False))
