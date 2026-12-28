"""H-142. Compare the signed sketch, stored cylinder and cadmpeg 1fed334 rims."""
from math import dist

from catre.check_document import read_regions
from catre.scope import need
from tools import bore56, reader141


def mixed(before, after):
    """Two in-memory controls. Keep the container of the desired display size."""
    left, right = read_regions(before), read_regions(after)
    need({k for k in left if left[k].payload != right[k].payload} == {16, 20, 36},
         'expected position-only change')

    def replace(data, old, new, key):
        p, payload = old[key].offset, new[key].payload
        need(len(old[key].payload) == len(payload), 'model size')
        return data[:p]+payload+data[p+len(payload):]

    stale = replace(before, left, right, 16)
    return replace(stale, left, right, 20), replace(after, right, left, 20)


def _design(design, xy, height, index):
    """Check both frame-to-point bindings before masking only the edited axis."""
    reader141._normalize(design, xy, height, abs(xy[1]))
    hole, = [f for f in design['features'] if f['definition']['operation']['kind'] == 'hole']
    op = hole['definition']['operation']['value']
    pick, = op['positions']['value']['points']['picks']['value']
    profile, = op['native_options']['catia:Profile']['value']['picks']['value']
    sketch = pick['target']['value']
    section, = [s for s in design['sketches'] if s['id'] == profile['target']['value']]
    origin = section['plane']['resolved']['origin']
    need(section['owner'] == hole['id'] and origin == dict(x=xy[0], y=xy[1], z=0),
         'cadmpeg section')
    point, = [p for p in design['sketch_entities'] if p['sketch'] == sketch]
    origin['xy'[index]] = point['definition']['value']['value']['uv'[index]] = None
    driver, = [p for p in design['parameters'] if p['name'] == ('Offset', 'Offset#1')[index]]
    driver['value']['value'] = driver['definition']['value']['value']['text'] = None
    return design


def _geometry(raw, geometry, model, height):
    """Measure which observations follow region 20 and which follow region 36."""
    wall, = [w for w in bore56.trims(raw) if w['radius'] == 5]
    stored = wall['xy']
    frames = [c['geometry']['value']['origin'] for c in geometry['curves']
              if c['source_object']['object_id'].startswith('cgm-b2-03-0e-frame:')]
    need(wall['trim_z'] == [0, height] and frames.count(dict(x=stored[0], y=stored[1], z=0)) == 2,
         'cadmpeg profile frames vs stored CGM')
    halves = {s['id']: s['geometry']['value']['origin'] for s in geometry['surfaces']
              if s['geometry']['kind'] == 'solved'
              and s['geometry']['value']['kind'] == 'cylinder'
              and s['geometry']['value']['radius'] == 5}
    faces = {f['id'] for f in geometry['faces'] if f['surface'] in halves}
    tess, = model['tessellations']
    mesh = tess['mesh']
    groups = [g for g in tess['triangle_groups'] if g['face'] in faces]
    triangles = {i for g in groups for i in g['triangles']}
    need(len(halves) == len(faces) == len(groups) == 2 and len(triangles) == 96,
         'cadmpeg split cylinder')
    points = [mesh['vertices'][j] for i in triangles for j in mesh['triangles'][i]]
    rings = [{(p['x'], p['y']) for p in points if p['z'] == z} for z in (0, height)]
    need({p['z'] for p in points} == {0, height} and len(rings[0]) == 48
         and rings[0] == rings[1], 'cadmpeg entry and exit')
    center = [(min(a)+max(a))/2 for a in zip(*rings[0])]
    need(all(abs(dist(p, center)-5) < 1e-5 for p in rings[0]) and
         all(dist((v['x'], v['y'], v['z']), (*center, height/2)) < 1e-5 for v in halves.values()),
         'cadmpeg cylinder vs display')
    return stored, center


def compare(exe, before, after, start, end, height, *, controls=False):
    index, = [k for k in (0, 1) if start[k] != end[k]]
    need(start[index]*end[index] > 0, 'expected a distance change on the same side')

    def read(raw, xy):
        (design, geometry, model), findings = reader141._read(exe, raw)
        need(not findings, 'changed cadmpeg diagnostics')
        return _design(design, xy, height, index), _geometry(raw, geometry, model, height)

    valid = [read(before, start), read(after, end)]
    need(valid[0][0] == valid[1][0], 'unexpected cadmpeg design change')
    for (_, (stored, center)), xy in zip(valid, (start, end)):
        need(tuple(stored) == tuple(xy) and dist(center, xy) < 1e-5, 'displaced CGM or display')
    result = dict(driver=('Offset', 'Offset#1')[index], rim_xy_mm=valid[1][1][1])
    if controls:
        for name, trial, expected in zip(('old_display', 'old_cgm'), mixed(before, after),
                                         ((end, start), (start, end)), strict=True):
            sketch, (stored, center) = read(trial, end)
            need(sketch == valid[1][0] and tuple(stored) == tuple(expected[0])
                 and dist(center, expected[1]) < 1e-5 and dist(center, stored) > 1e-5,
                 'mixed geometry diagnostic')
            result[name] = dict(sketch_xy_mm=list(end), cgm_and_frame_xy_mm=stored,
                                cylinder_and_rim_xy_mm=center, findings=0)
    return result
