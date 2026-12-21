"""Offline R21 evidence and synthetic independence tests. No native CAD output."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sys

from catre.bore56 import Blind
from catre.scope import need
from tools.bore56 import inspect
from tools.roster48 import DEV
from tools.update57 import evidence


def synthetic():
    # Deliberately new coordinates, distinct from all development observations.
    part = Blind(-22,13,14,9)
    original = part.packets()
    changes = {}
    for key, value in [('x',-18),('y',16),('diameter',16),('depth',11)]:
        other = replace(part, **{key:value}).packets()
        changes[key] = sorted(k for k in original if original[k]!=other[k])
    return dict(inputs_mm=vars(part), programs={k:v.hex() for k,v in original.items()},
                changed_fields=changes)


def run(directory):
    data = {}
    for digest,_,_ in DEV[3:]:
        raw = (directory/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest, 'development input hash')
        data[digest] = dict(**inspect(raw), relationships=evidence(raw))
    return dict(schema='catre-bore-v1', synthetic=synthetic(), revisions=data)


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
