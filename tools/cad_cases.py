"""The CATParts of the designs in tools/cad/cases.mjs, for a native session.

    node tools/cad/cases.mjs FOLDER         documents, plans, macros and what CATIA should measure
    python3 -m tools.cad_cases FOLDER       NAME.CATPart beside them, read back, with the digest in cases.json

Nothing here ran in CATIA. A part is a tree marked as not built over a plain block. CATIA has to build it with Update.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from catre import studio


def write(folder):
    """Writes every part of the list. Returns {name: what was checked}."""
    folder = Path(folder)
    listed = json.loads((folder/'cases.json').read_text())
    for case in listed['cases']:
        raw, report = studio.write(json.loads((folder/f'{case["name"]}.plan.json').read_text()), 'specification')
        plan, notes = studio.read(raw)
        studio.demand(not notes and [op['name'] for op in plan['operations']] == case['features'], f'{case["name"]}: {notes}')
        (folder/f'{case["name"]}.CATPart').write_bytes(raw)
        case['part'] = dict(sha256=sha256(raw).hexdigest(), bytes=len(raw), route=report['route'], read_back=True)
        case['macro'] = dict(sha256=sha256((folder/f'{case["name"]}.CATScript').read_bytes()).hexdigest())
    (folder/'cases.json').write_text(json.dumps(listed, indent=1)+'\n')
    return {case['name']: case['part'] for case in listed['cases']}


def main(argv=None):
    folder, = argv if argv is not None else sys.argv[1:]
    for name, part in write(folder).items():
        print(name, part['bytes'], part['sha256'][:16])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
