"""Measure cadmpeg check coverage on the H-020 public development sample only."""
import json
import shutil
import tempfile
from pathlib import Path
from audit_q2 import public_refs
from reader_check import checked

def survey():
    reader = shutil.which('cadmpeg')
    if not reader:
        raise RuntimeError('missing cadmpeg')
    out = {}
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / 'reference.CATPart'
        for digest, blob in sorted(public_refs().items()):
            path.write_bytes(blob)
            out[digest] = checked(path, reader)
    return out

if __name__ == '__main__':
    print(json.dumps(survey(), indent=2))
