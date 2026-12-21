"""One-byte synthetic depth control for catpart-parser. No catre import or CAD output."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from catpart.diff.version_diff import diff_versions

BASE = 'f70f6445ece83f8a276eedbabcd95ba637c0aff8323cde16ff184d4f5a99fee9'


def run():
    source = (Path(__file__).resolve().parents[1]/'native'/'K5_9.CATPart').read_bytes()
    if sha256(source).hexdigest() != BASE or source[14756:14765] != b'\xe6'+pack('<d',10):
        raise ValueError('This fixed-offset control requires the unmodified CC0 K5.9 plate')
    modified = source[:14757]+pack('<d',12)+source[14765:]
    diff = diff_versions(source,modified).to_dict()
    return dict(sha256=sha256(modified).hexdigest(),
                differing_offsets=[i for i,(a,b) in enumerate(zip(source,modified,strict=True)) if a!=b],
                changed_bytes=diff['file']['changed_bytes'],parameters=diff['parameters'],
                mesh_status=diff['geometry']['status'],volume_delta=diff['geometry']['volume_delta'])


if __name__ == '__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
