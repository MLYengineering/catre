"""Audit one complete R21 riser, two edits and a same-volume wrong-corner control."""
import argparse
import json
from math import dist, pi
from pathlib import Path

from catre import display, editor, machining, rounded_part, rounded_step, section_reader, step_import
from catre.check_document import read_regions
from catre.product import Identity
from catre.scope import need
from catre.through63 import Through
from tools import axis178, k24, reader141, riser180
from tools.transfer175 import _bore


def _rust(exe, raw, plan, *, tangents=None):
    """Match the neutral Pad pick, four actual arc targets, constraints and cylinder positions."""
    (design, geometry, model), issues = reader141._read(exe, raw)
    need(not issues, 'unexpected cadmpeg finding')
    holes = [Through(*b.center, b.diameter) for b in plan.bores]
    result = axis178.check_holes(design, holes)
    feature, = [f for f in design['features'] if f['definition']['operation']['kind'] == 'extrude']
    pad = feature['definition']['operation']['value']
    pick, = pad['profile']['picks']['value']
    sketch = pick['target']['value']
    sketch_row, = [s for s in design['sketches'] if s['id'] == sketch]
    need(pick['target']['kind'] == 'sketch' and sketch_row['solve']['status'] == 'current',
         'sketch pick or state')
    params = {p['id']:p for p in design['parameters']}

    def length(link, owner):
        p = params[link['value']]
        need(link['kind'] == 'parameter' and p['owner'] == {'kind':'feature', 'value':owner}
             and p['value']['kind'] == 'number', 'parameter ownership')
        return p['value']['value']

    need(length(pad['span']['end']['value'], feature['id']) == plan.length, 'Pad height')
    items = {e['id']:e['definition']['value'] for e in design['sketch_entities'] if e['sketch'] == sketch}
    arcs = {key:v['value'] for key, v in items.items() if v['kind'] == 'arc'}
    relations = [c['relation'] for c in design['sketch_constraints'] if c['sketch'] == sketch]
    if tangents is not None:
        from tools import tangent185
        doc, hits = tangents
        matches = tangent185.compare_rust(doc, raw, hits, design)
        need(len(hits) == sum(r['kind'] == 'tangent' for r in relations) == 8
             and matches == {'ordered_match': 8}, 'cadmpeg tangent targets')
        result['ordered_tangent_matches'] = len(hits)
    radial = [r['value'] for r in relations if r['kind'] == 'radial']
    pairs = [r['value'] for r in relations if r['kind'] == 'coincident']
    need(len(radial) == len(arcs) == 4 and len(pairs) == 8 and
         {r['of'] for r in radial} == set(arcs) and len({r['value']['value'] for r in radial}) == 4,
         'missing or duplicated arc dimension')
    for pair in pairs:
        a, b = [items[pair[k]['value']] for k in ('a', 'b')]
        need(a == b and a['kind'] == 'point', 'disconnected junction')
    expected = []
    for c in plan.section:
        x, y = c.xy
        expected.append((x-c.radius*(1 if x > 0 else -1), y-c.radius*(1 if y > 0 else -1), c.radius))
    actual = []
    for r in radial:
        arc = arcs[r['of']]
        need(r['measure'] == 'radius' and length(r['value'], sketch_row['owner']) == arc['radius']
             and abs(arc['end']-arc['start']-pi/2) < 1e-8, 'arc parameter or sweep')
        actual.append((arc['center']['u'], arc['center']['v'], arc['radius']))
    need(all(dist(a, b) < 1e-8 for a, b in zip(sorted(actual), sorted(expected), strict=True)),
         'incorrect corner placement')
    cylinders = [s['geometry']['value'] for s in geometry['surfaces']
                 if s['geometry']['value']['kind'] == 'cylinder']
    expected += [(b.x, b.y, b.diameter/2) for b in holes for _ in range(2)]
    actual = [(s['origin']['x'], s['origin']['y'], s['radius']) for s in cylinders]
    need(all(dist(a, b) < 1e-5 for a, b in zip(sorted(actual), sorted(expected), strict=True)),
         'surface origin or radius')
    facets, = model['tessellations']
    mesh = facets['mesh']
    return dict(**result, arcs=len(arcs), radial=len(radial), ties=len(pairs), cylinders=len(cylinders),
                faces=len(geometry['faces']), triangles=len(mesh['triangles']), findings=len(issues))


def _reference(name):
    if name == 'before':
        return riser180.control(2.)
    if name == 'other_corner':
        return riser180.control(2.5, side=1)
    base = riser180.control(2.5)
    if name == 'corner_and_bore':
        return step_import._single(step_import._cut(base, _bore(-10, -10, 1.75, 7.)))
    return base


def check(source=None, *, cadmpeg=None, parser=False):
    """The editor sees only document bytes. Controls use independently filleted stock."""
    shape = step_import.read_solid(source) if source else _reference('before')
    plan, _ = section_reader.recognize(shape)
    uid = Identity(1600000000, 7211)
    initial, _ = rounded_part.build(plan, identity=uid)
    left = editor.edit(initial, 'round1.radius', 2.5)
    final = editor.edit(left, 'bore1.diameter', 3.5)
    other = editor.edit(initial, 'round3.radius', 2.5)
    originals = editor.inspect(initial)['editable_mm']
    states, bodies = {}, {}
    for name, raw in (('before', initial), ('lower_left', left), ('corner_and_bore', final), ('other_corner', other)):
        recovered, report = rounded_part.inspect(raw)
        body = bodies[name] = rounded_step.stored_solid(raw, report)
        compared = machining.compare(body, _reference(name))
        expected = 6*(36.3*29-(1-pi/4)*(12+(2 if name == 'before' else 2.5)**2)
                      -pi*(3*1.6**2+(1.75 if name == 'corner_and_bore' else 1.6)**2))
        need(abs(compared['volume_mm3']-expected) < 1e-6, 'volume prediction')
        values = report['editable_mm']
        changed = {k:v for k, v in values.items() if originals[k] != v}
        need(rounded_part._render(rounded_part._with_values(recovered, originals), uid) == initial,
             'fixed identity reversal')
        regions = read_regions(raw)
        state = states[name] = dict(changed=changed, bytes=len(raw), material=compared,
                                    mesh_mm3=report['display']['volume_mm3'])
        if parser:
            from catre.display_check import check as external
            nested = read_regions(regions[36].payload)
            state['checked_normals'] = external(nested[12].payload, nested[13].payload)['normal_matches']
        if cadmpeg:
            state['cadmpeg'] = _rust(cadmpeg, raw, recovered)
        if name == 'before':
            common = {k:report[k] for k in ('topology', 'history', 'structure', 'profile', 'operations')}
            spans = {name: len(regions[i].payload) for i, name in (
                (16, 'CATPrtCont'), (20, 'CGMGeom'), (23, 'CATMFBRP'),
                (30, 'CATBRepModeContainer'), (36, 'CATCGRCont'))}
    from catre.step_frame import transform
    pose = rounded_step._placement(plan)
    source_check = machining.compare(shape, transform(bodies['before'], pose))
    a, b = bodies['lower_left'], bodies['other_corner']
    # Unlike a matching pair, these cuts must retain actual material.
    residuals = [abs(step_import._volume(step_import._cut(u, v))[0]) for u, v in ((a, b), (b, a))]
    need(all(abs(v-2.897125) < 1e-6 for v in residuals), 'wrong-corner control')
    stale = k24.assemble(read_regions(left), {36:read_regions(other)[36].payload})
    try:
        rounded_part.inspect(stale)
    except ValueError:
        pass
    else:
        raise ValueError('accepted the other corner display')
    diagnostics = {}
    if cadmpeg:
        for label, probe in (('other_display', stale), ('without_display', display.uncached(read_regions(left)))):
            (d, g, m), issues = reader141._read(cadmpeg, probe)
            arcs = [t['definition']['value']['value'] for t in d['sketch_entities']
                    if t['definition']['value']['kind'] == 'arc']
            walls = [s['geometry']['value'] for s in g['surfaces']
                     if s['geometry']['value']['kind'] == 'cylinder']
            diagnostics[label] = dict(findings=len(issues), faces=len(g['faces']), meshes=len(m['tessellations']),
                r25_sketch_x=[v['center']['u'] for v in arcs if v['radius'] == 2.5],
                r25_surface_x=[v['origin']['x'] for v in walls if v['radius'] == 2.5])
    return dict(input='STEP' if source else 'synthetic', native_edit_verified=False,
                tangent_constraint_verified=False, source_pose=source_check, states=states,
                fixed_identity_reversals=3, wrong_corner_residuals_mm3=residuals,
                wrong_display_rejected=True, stream_bytes=spans, cadmpeg_controls=diagnostics, **common)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('source', nargs='?', type=Path)
    args.add_argument('--cadmpeg')
    args.add_argument('--parser', action='store_true')
    print(json.dumps(check(**vars(args.parse_args())), indent=2, allow_nan=False))
