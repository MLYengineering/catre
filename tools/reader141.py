"""H-141. Compare K20 positions and constraint warnings with cadmpeg 1fed334."""
import json
import subprocess

from catre.scope import need


def _read(exe, raw):
    def command(*args):
        p = subprocess.run([exe, *args, '--limits', 'service', '--from', 'catia', '-'],
                           input=raw, timeout=60, capture_output=True, check=True)
        return json.loads(p.stdout)

    doc = command('dump')
    report = command('check', '--json')
    need(report['status'] == 'ok', 'cadmpeg check')
    return (doc['design'], doc['geometry'], doc['model']), [
        (f['severity'], f['rule']) for f in report['check_report']['findings']]


def _normalize(design, xy, height, y_distance, *, blind_depth=None):
    """Match the sketch via the Hole pick, and both dimensions via their targets."""
    ops = [(f['id'], f['definition']['operation']) for f in design['features']]
    pad, = [i for i, t in ops if t['kind'] == 'extrude'
            and t['value']['output']['boolean']['kind'] == 'new_body']
    (hole, op), = [(i, t['value']) for i, t in ops if t['kind'] == 'hole']
    pick, = op['positions']['value']['points']['picks']['value']
    sketch = pick['target']['value']
    owner, = [i for i, t in ops if t == {'kind': 'sketch', 'value': sketch}]
    selected, = [s for s in design['sketches'] if s['id'] == sketch]
    depth = height if blind_depth is None else blind_depth
    expected_extent = {'kind': 'last'}
    if blind_depth is not None:
        driver, = [p for p in design['parameters'] if p['name'] == 'Depth' and
                   p['owner'] == {'kind': 'feature', 'value': hole}]
        expected_extent = {'kind': 'amount', 'value': {'kind': 'parameter', 'value': driver['id']}}
    need(op['extent'] == expected_extent and selected['solve']['status'] == 'current',
         'Hole extent or sketch status')
    pt, = [p for p in design['sketch_entities'] if p['sketch'] == sketch]
    need(pt['definition']['value'] == {'kind': 'point', 'value': {'u': xy[0], 'v': xy[1]}},
         'cadmpeg signed point')
    distances = [c['relation'] for c in design['sketch_constraints'] if c['sketch'] == sketch]
    need(len(distances) == 2, 'constraint count')
    offset_ids = {}
    for parent, key, mm in ((pad, 'Length', height), (hole, 'Depth', depth),
                            (owner, 'Offset', abs(xy[0])), (owner, 'Offset#1', y_distance)):
        p, = [p for p in design['parameters'] if p['name'] == key and
              p['owner'] == {'kind': 'feature', 'value': parent}]
        expression = p['definition']['value']['value']
        need(p['value'] == {'kind': 'number', 'value': mm} and expression['text'] == f'{mm:g}[mm]',
             'cadmpeg bound value')
        if parent != owner:
            p['value']['value'] = expression['text'] = None
        else:
            offset_ids[key] = p['id']
    need(len(set(offset_ids.values())) == 2, 'aliased offsets')
    for axis, key in (('y_axis', 'Offset'), ('x_axis', 'Offset#1')):
        relation, = [c['value'] for c in distances if c['kind'] == 'distance'
                     and c['value']['a'] == {'kind': 'frame', 'value': axis}]
        need(relation['b'] == {'kind': 'entity', 'value': pt['id']}
             and relation['along'] == {'kind': 'aligned'}
             and relation['value'] == {'kind': 'parameter', 'value': offset_ids[key]},
             'cadmpeg offset target')


def compare(exe, before, after, xy, *, controls=None):
    old, first = _read(exe, before)
    new, last = _read(exe, after)
    need(not first and not last, 'unexpected cadmpeg finding')
    result = dict(parameters=len(old[0]['parameters']), constraints=len(old[0]['sketch_constraints']))
    if controls:
        crossed, offset = controls
        swapped, findings = _read(exe, crossed)
        need(crossed != after and swapped == new and not findings, 'changed crossing diagnostic')
        wrong, findings = _read(exe, offset)
        need(wrong[1:] == new[1:] and findings == [
            ('warning', 'design.solved-sketch-geometry-misses-constraint')], 'offset diagnostic')
        _normalize(wrong[0], xy, 27, 27)
        result.update(crossed_findings=0, offset_warning=findings[0][1], offset_solve='current')
    for height, doc in ((25, old), (27, new)):
        _normalize(doc[0], xy, height, abs(xy[1]))
    need(old[0] == new[0], 'unexpected design difference')
    a, b = [m['tessellations'][0]['mesh'] for _, _, m in (old, new)]
    need(a['triangles'] == b['triangles'] and sum(p['z'] == 25 for p in a['vertices']) == 52
         and [dict(p, z=27) if p['z'] == 25 else p for p in a['vertices']] == b['vertices'],
         'cadmpeg display')
    return result
