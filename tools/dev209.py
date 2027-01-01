"""Common offline inputs for H-209–211. Only digest-verified development parts."""
from hashlib import sha256
from pathlib import Path
import re

from tools import profile98


def selection(manifest, *folders):
    allowed = {r['sha256']: r['bytes'] for r in profile98.manifest_rows(
        Path(manifest).read_text(encoding='utf8')) if 0 < r['bytes'] <= profile98.CAP
        and re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    seen = set()
    groups = []
    for folder in folders:
        group = {}
        for path in sorted(Path(folder).glob('*.CATPart')):
            h = path.stem
            if h in seen or h not in allowed or path.stat().st_size != allowed[h]:
                raise ValueError('repeated, unknown or wrong size')
            seen.add(h)
            group[h] = path
        if not group:
            raise ValueError('empty selection')
        groups.append(group)
    return groups


def read(path):
    with path.open('rb') as stream:
        raw = stream.read(profile98.CAP+1)
    if len(raw) > profile98.CAP or sha256(raw).hexdigest() != path.stem:
        raise ValueError('size or digest')
    return raw


def fingerprint(group):
    return sha256('\n'.join(sorted(group)).encode('ascii')).hexdigest()


def stream(raw, kind):
    result, = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == kind]
    return result
