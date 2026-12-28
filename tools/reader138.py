"""Optional independent cadmpeg 3f7773e check. All CAD and CADIR stay in memory."""
import json
import subprocess

from catre.scope import need


def _read(executable, raw, expected):
    proc = subprocess.run([executable, 'dump', '--from', 'catia', '--limits', 'service', '-'],
                          input=raw, capture_output=True, timeout=60)
    need(proc.returncode == 0, 'cadmpeg dump failed')
    data = json.loads(proc.stdout)
    design = data['design']
    features, params = design['features'], design['parameters']
    need(len({p['id'] for p in features + params}) == len(features) + len(params), 'duplicate id')
    holes = {f['id']: f['definition']['operation']['value'] for f in features
             if f['definition']['operation']['kind'] == 'hole'}
    need(len(holes) == (1 if len(expected) == 1 else 5), 'Hole count')
    owner, = [i for i, h in holes.items() if 'thread' in h]
    h = holes[owner]
    t = h['thread']
    need(t['standard'] == {'standard': 'Metric_Thick_Pitch', 'size': {'kind': 'literal', 'value': 'M10'}}
         and t['length']['kind'] == 'blind' and t['hand'] == 'right', 'M10 standard')

    def owned(i, key):
        p, = [p for p in params if p['owner'] == {'kind': 'feature', 'value': i} and p['name'] == key]
        return p

    for key, link, value in [('ThreadingDepth', t['length']['value'], expected[0]),
                             ('DiameterThread', t['major_diameter'], 10),
                             ('Pas', t['pitch'], 1.5),
                             ('Diameter', h['shape']['diameter'], 8.376),
                             ('Depth', h['extent']['value'], 15)]:
        p = owned(owner, key)
        need(link == {'kind': 'parameter', 'value': p['id']}
             and p['value'] == {'kind': 'number', 'value': value}, 'wrong cadmpeg ' + key)
    owners = [owner]
    if len(expected) == 2:
        smooth, = [i for i in holes if i != owner and owned(i, 'Pas')['value']['value'] == 1.5
                   and owned(i, 'DiameterThread')['value']['value'] == 10]
        owners.append(smooth)
    # Normalize just the two readings for each validated variable before comparison.
    for i, depth in zip(owners, expected, strict=True):
        p = owned(i, 'ThreadingDepth')
        expr = p['definition']['value']['value']
        need(p['value'] == {'kind': 'number', 'value': depth}
             and expr['text'] == f'{depth:g}[mm]', 'cadmpeg thread depth or owner')
        p['value']['value'] = expr['text'] = None
    return design, data['geometry'], data['model']


def compare(executable, source, edited, wrong=None):
    """Use a smooth-Hole edit for the CAAclean plate. Omit it for generated K16."""
    want = [[10], [12]] if wrong is None else [[10, 10], [12, 10], [10, 12]]
    before = _read(executable, source, want[0])
    trials = [edited] if wrong is None else [edited, wrong]
    for raw, expected in zip(trials, want[1:], strict=True):
        need(_read(executable, raw, expected) == before, 'cadmpeg design, solid or display difference')
    design, _, model = before
    mesh, = model['tessellations']
    return dict(thread_depths_mm=want, parameters=len(design['parameters']),
                triangles=len(mesh['mesh']['triangles']))
