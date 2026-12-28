"""Independent design, stored display and integrated volume checks with cadmpeg 3f7773e."""
import json
from math import pi
import subprocess

from catre.scope import need
from tools import reader138


def normalize(design, stock, depth):
    """Check both owners and expressions before masking the two varying numbers."""
    operations = [(f['id'], f['definition']['operation']) for f in design['features']]
    pad, = [(i, o['value']) for i, o in operations if o['kind'] == 'extrude'
            and o['value']['output']['boolean']['kind'] == 'new_body']
    hole, = [i for i, o in operations if o['kind'] == 'hole' and o['value']['extent'] == {'kind': 'last'}]
    for owner, name, value in ((pad[0], 'Length', stock), (hole, 'Depth', depth)):
        p, = [p for p in design['parameters'] if p['name'] == name and
              p['owner'] == {'kind': 'feature', 'value': owner}]
        if name == 'Length':
            need(pad[1]['span']['end'] == {'kind': 'amount', 'value':
                 {'kind': 'parameter', 'value': p['id']}}, 'extrusion binding')
        expr = p['definition']['value']['value']
        need(p['value'] == {'kind': 'number', 'value': value} and
             expr['text'] == f'{value:g}[mm]', 'incorrect stored length')
        p['value']['value'] = expr['text'] = None
    return design


def _volume(executable, raw, height):
    proc = subprocess.run([executable, 'measure', '--mesh', '--json', '--from', 'catia',
                           '--limits', 'service', '-'], input=raw, capture_output=True, timeout=60)
    need(proc.returncode == 0, 'measure failed')
    data = json.loads(proc.stdout)
    result = data['measure']
    body, = result['bodies']
    shell, = body['shells']
    faces = result['mesh']['faces']
    volume = body['volume']
    need(data['status'] == 'ok' and body['status'] == 'measured' and
         body['kind'] == 'solid' and shell['closed'] and body['orientation']['consistent']
         and body['faces'] == len(faces) == len({f['face'] for f in faces}) == 26 and
         all(f['status'] == 'meshed' for f in faces) and volume['status'] == 'measured'
         and volume['unit'] == 'mm3' and body['bbox']['unit'] == 'mm'
         and body['bbox']['min']['z'] == 0 and body['bbox']['max']['z'] == height,
         'unconfirmed independent solid')
    return volume['value']


def compare(executable, before, after, alternative, thread):
    """The detached-only difference must survive in the input, outside neutral CADIR."""
    old, _, left = reader138._read(executable, before, [thread, 10])
    raised = reader138._read(executable, after, [thread, 10])
    need(alternative != after and reader138._read(executable, alternative, [thread, 10]) == raised,
         'detached depth affects the decoded model')
    new, _, right = raised
    need(normalize(old, 25, 25) == normalize(new, 27, 27), 'other design change')
    a, = left['tessellations']
    b, = right['tessellations']
    va, vb = a['mesh']['vertices'], b['mesh']['vertices']
    need(a['mesh']['triangles'] == b['mesh']['triangles'] and
         sum(p['z'] == 25 for p in va) == 16 and
         [dict(p, z=27) if p['z'] == 25 else p for p in va] == vb, 'stored display drift')
    first = _volume(executable, before, 25)
    last = _volume(executable, after, 27)
    need(abs(last-first-(36000-50*pi)) < .001, 'independent increment')
    return dict(parameters=len(old['parameters']), detached_variants_distinguished=False,
                display_vertices=len(va), triangles=len(a['mesh']['triangles']),
                volume_mm3=round(last, 6), gain_mm3=round(last-first, 6))
