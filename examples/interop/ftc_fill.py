"""Check cadmpeg #5302 on the pinned FTC-07 Fill. Pass each input through stdin."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

from examples.interop import ftc60
from tools import di54

SCALAR = 231766
OPTION = 'catia:Continuity'
WARNING = 'design.surface-reading-assumed'


def continuity(raw, fill):
    """The packet immediately follows the corroborated H-054 Boundary value."""
    start = fill['boundary']['value_packet'][1]
    key, p = ftc60.key(raw, start)
    ftc60.require(start == 231755 and key == 611 and
                  ftc60.catalog(raw)[key] == ('Continuity', 455155, 455166), 'Continuity key')
    ftc60.require(raw[p:SCALAR] == bytes.fromhex('81 e9 d4 1c 04 37') and
                  raw[SCALAR+1:SCALAR+2] == b'\xfe', 'Continuity framing')
    if raw[SCALAR] == 0xfe:
        return None
    value, end = ftc60.atom(raw, SCALAR)
    ftc60.require(end == SCALAR+1, 'expected single-byte scalar')
    return value


def assumed_records(report):
    """The CLI groups all surface assumptions in one note and can truncate its list."""
    ftc60.require(report['status'] == 'ok', 'cadmpeg check failed')
    decode = report['decode_report']
    ftc60.require(decode['transfer']['kind'] == 'design', 'design transfer required')
    records = set()
    for loss in decode['losses']:
        code = loss['code']['value']
        if code.get('namespace') != 'catia' or code.get('code') != WARNING:
            continue
        message = loss['message']
        names = re.findall(r'catia:outer:object-record#(\d+)\b', message)
        count = int(message.split()[0])
        ftc60.require(count > 0 and len(set(names)) == len(names) == count,
                      'incomplete surface warning')
        records.update(map(int, names))
    return records


def patch_options(design, graph, fill):
    """Require the selected Patch and its direct sketch pick before using a warning."""
    prefix = f"catia:outer:feature#{graph['graph']:010d}-"
    feature, = [f for f in design['features'] if f['id'] == prefix + f"{fill['ea']:010d}"]
    op = feature['definition']['operation']
    ftc60.require(op['kind'] == 'patch', 'unresolved Fill')
    bounds = op['value']['bounds']
    ftc60.require(bounds['kind'] == 'loops' and not bounds['inner'], 'unexpected Patch bounds')
    edge, = bounds['outer']
    ftc60.require(edge.get('condition') is None, 'supported Patch boundary')
    picks = edge['curve']['picks']
    pick, = picks['value']
    sketch = fill['boundary']['target_ea']
    target = f"catia:outer:sketch#{graph['graph']:010d}-{sketch:010d}"
    ftc60.require(picks['kind'] == 'named' and pick['target'] == dict(kind='sketch', value=target),
                  'wrong Patch boundary')
    return op['value']['native_options']


def cadmpeg(executable, raw, command):
    args = [executable, command, '-', '--from', 'catia']
    if command == 'check':
        args.append('--json')
    run = subprocess.run(args, input=raw,
                         capture_output=True, check=True, timeout=180)
    return json.loads(run.stdout)


def compare(raw, executable):
    ftc60.require(sha256(raw).hexdigest() == ftc60.SOURCE, 'expected pinned FTC-07')
    from catpart.geometry.export import export_mesh_with_faces

    reference = ftc60.inspect(raw)
    graph = di54.observe(raw)['comparison']
    fill, = [r for r in graph['candidates'] if r['kind'] == 'GSMFill']
    ftc60.require(not graph['triples'] and fill['ea'] == 2167 and
                  fill['boundary']['target_ea'] == reference['boundary'][0] == 2110, 'Fill control')
    mesh = export_mesh_with_faces(raw)[1:]
    ftc60.require(len(mesh[1]) == 17974, 'unexpected mesh')
    cases = []
    for byte in (0xfe, 0x81, 0x82, 0x83):
        trial = raw[:SCALAR] + bytes([byte]) + raw[SCALAR+1:]
        ftc60.require(ftc60.inspect(trial) == reference and di54.observe(trial)['comparison'] == graph,
                      'changed boundary')
        ftc60.require(export_mesh_with_faces(trial)[1:] == mesh, 'changed mesh or face groups')
        value = continuity(trial, fill)
        ir = cadmpeg(executable, trial, 'dump')
        ftc60.require(ir['geometry']['surfaces'], 'missing stored surfaces')
        options = patch_options(ir['design'], graph, fill)
        # Compare the rest of the transferred design after removing just this option.
        if value is None:
            ftc60.require(OPTION not in options, 'unexpected option for null')
        else:
            ftc60.require(options.pop(OPTION) == dict(kind='integer', value=dict(kind='literal', value=value)),
                          'different Rust Continuity')
        report = cadmpeg(executable, trial, 'check')
        records = assumed_records(report)
        if not cases:
            baseline = ir['design'], ir['geometry']
        cases.append(dict(byte=f'{byte:02X}', continuity=value, fill_assumed=fill['field'] in records,
                          assumed_fields=sorted(records), same_geometry=ir['geometry'] == baseline[1],
                          same_other_design=ir['design'] == baseline[0]))
    return dict(source=ftc60.SOURCE, span=[SCALAR, SCALAR+1], fill_field=fill['field'],
                mesh_counts=list(map(len, mesh)), cases=cases)


if __name__ == '__main__':
    print(json.dumps(compare(Path(sys.argv[1]).read_bytes(), sys.argv[2]), indent=2))
