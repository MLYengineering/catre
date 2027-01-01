"""Verify the standalone R21 streams of a rounded mounting block, in memory."""
import argparse
import json
from math import cos, dist, pi, sin
from pathlib import Path

from catre import cgm_check, machining, section_profile, section_reader, section_result
from catre import section_solid, section_wire, step_frame, step_import
from catre.check_document import read_regions
from catre.scope import allocations, need
from tools.riser180 import control
from tools.transfer175 import _bore


def _measure(pair, reference, radius, diameter, parser):
    cgm, display = pair
    result = section_result.decode(cgm, display)
    restored = section_solid.solid_from_readback(result.body)
    measured = machining.compare(restored, reference)
    expected = 6*(36.3*29-(1-pi/4)*(12+radius**2)-pi*(3*1.6**2+(diameter/2)**2))
    need(abs(measured['volume_mm3']-expected) < 1e-6, 'analytic volume')
    need(len(result.stages) == 5, 'expected Pad and four bore states')
    frames = {f.tag: f for f in allocations(cgm)}
    info = dict(cgm_bytes=len(cgm), display_bytes=len(display), allocations=len(frames),
                body_spans=[[frames[i].start, frames[i].end] for i in result.stages],
                sketch_span=[frames[result.sketch].start, frames[result.sketch].end],
                body={k: result.body[k] for k in ('vertices', 'edges', 'faces')},
                material=measured, display=result.mesh)
    if parser:
        from catre.display_check import check
        regions = read_regions(display)
        read = check(regions[12].payload, regions[13].payload)
        need(read['normal_matches'] == result.mesh['normals'] and
             read['vertex_count'] == result.body['vertices'], 'external display check')
        info['checked_normals'] = read['normal_matches']
    return restored, info


def _wire_matches(outline, sketch, pair):
    """Compare actual stored edges on the two paths, including the side of each arc."""
    state = section_result.decode(*pair)
    wire = section_wire.read_wire(cgm_check.objects(pair[0]), state.sketch)
    order, _ = outline.loop(sketch)
    edges = outline.edges_of(sketch)
    need(len(order) == len(wire), 'profile length')
    matches = 0
    for serial, segment in zip(order, wire):
        kind, start, end = edges[serial]
        if dist(sketch.points[start], segment.start) > 1e-8 or dist(sketch.points[end], segment.end) > 1e-8:
            continue
        if segment.center is None:
            if kind != 'line':
                continue
            a, b = sketch.end_points(serial)
            matches += int(dist(a, segment.start) < 1e-8 and dist(b, segment.end) < 1e-8)
        elif kind == 'arc':
            circle = sketch.circles[serial]
            angle = (segment.lo+segment.hi)/(2*segment.radius)
            mid = tuple(x+segment.radius*t for x, t in zip(segment.center, (cos(angle), sin(angle))))
            matches += int(circle['sense'] == 1 and abs(circle['radius']-segment.radius) < 1e-8
                           and dist(circle['center'], segment.center) < 1e-8
                           and dist(outline.middle(circle), mid) < 1e-8)
    return matches


def _sketch_check(plan, base, left, right):
    """Optional H-182 cross-check. The host part is for sketch rows only."""
    from tools import outline182 as outline
    from catre.links import CORNER_TYPE

    examples = Path(__file__).resolve().parents[1]/'examples'
    host = (examples/'features/K14_through.CATPart').read_bytes()
    donor = (examples/'native/K5_13.CATPart').read_bytes()
    out = {}
    for name, changes, pair in (('before', {}, base), ('lower_left', {'round1.radius': 2.5}, left),
                                ('same_endpoints', {}, base)):
        ring = section_profile.indexed_ring((plan.edit(changes) if changes else plan).section)
        if name == 'same_endpoints':
            # Keep all eight junctions. Only change the point the first arc passes through.
            arc = ring['edges'][1]
            arc['via'] = tuple(v+.1 for v in arc['via'])
        args = ('Sketch_Block', ring['points'], ring['edges'])
        made, report = outline.outline(host, *args, donor)
        audit = outline.check(host, made, *args)
        need(audit['ok'], 'H-182 profile checks')
        doc = outline.graft172.Doc(read_regions(made)[outline.SPEC].payload)
        sketch = outline.Sketch(doc, doc.find(args[0]))
        matches = _wire_matches(outline, sketch, pair)
        order, _ = outline.loop(sketch)
        line, circle = sketch.lines[order[0]], sketch.circles[order[1]]
        start = sketch.points[circle['start']]
        dot = abs(sum(d*(p-c) for d, p, c in zip(line['direction'], start, circle['center'])))/circle['radius']
        for serial, tie in sketch.constraints.items():
            a, b = doc.links[serial]['spans']['ftype']
            need(doc.spec[a:b] == CORNER_TYPE and
                 [doc.objects[p]['kind'] for p in tie['names']] == ['2DPoint', '2DPoint'], 'unexpected join')
        need(len(sketch.constraints) == 8, 'expected eight point ties')
        if name == 'same_endpoints':
            need(matches == 7 and dot > .17, 'missed non-tangent arc')
        else:
            need(matches == 8 and dot < 1e-8, 'sketch differs from wire')
        if name == 'lower_left':
            out['wrong_corner_matching_edges'] = _wire_matches(outline, sketch, right)
        out[name] = dict(rows_added=report['rows_added'], checks=len(audit['checks']),
                         point_ties_34=len(sketch.constraints), matching_edges=matches, radial_dot=dot)
        host, donor = made, None
    need(out['wrong_corner_matching_edges'] < 8, 'accepted the other corner sketch')
    return out


def check(source=None, *, parser=False, sketch=False):
    """Compare against STEP in the source frame, then edit only the two streams."""
    from OCP.gp import gp_Trsf

    original = control(2.) if source is None else step_import.read_solid(source)
    plan, _ = section_reader.recognize(original)
    pose = gp_Trsf()
    pose.SetValues(*(item for row in plan.pose for item in row))
    pair = section_result.build(plan)
    body, base = _measure(pair, control(2.), 2., 3.2, parser)
    baseline = machining.compare(original, step_frame.transform(body, pose))
    states = {'before': base}
    pairs, solids = {}, {}
    for name, changes, target in (
            ('lower_left', {'round1.radius': 2.5}, control(2.5)),
            ('lower_right', {'round3.radius': 2.5}, control(2.5, side=1)),
            ('corner_and_bore', {'round1.radius': 2.5, 'bore1.diameter': 3.5},
             step_import._single(step_import._cut(control(2.5), _bore(-10, -10, 1.75, 7.))))):
        edited = section_result.edit(*pair, changes)
        diameter = changes.get('bore1.diameter', 3.2)
        solids[name], states[name] = _measure(edited, target, 2.5, diameter, parser)
        pairs[name] = edited
        inverse = {k: 2. if k.startswith('round') else 3.2 for k in changes}
        need(section_result.edit(*edited, inverse) == pair, 'inverse edit differs')
    left, right = solids['lower_left'], solids['lower_right']
    a, b = (states[k]['material'] for k in ('lower_left', 'lower_right'))
    need(abs(a['volume_mm3']-b['volume_mm3']) < 1e-6
         and a['centroid_mm'][0] > 0 > b['centroid_mm'][0], 'ineffective corner control')
    residuals = [step_import._volume(step_import._cut(i, j))[0] for i, j in ((left, right), (right, left))]
    need(all(abs(v-2.897125) < 1e-6 for v in residuals), 'wrong-corner residual')
    try:
        section_result.decode(pairs['lower_left'][0], pairs['lower_right'][1])
    except ValueError as exc:
        need('stale section display' in str(exc), 'unexpected display refusal')
    else:
        raise ValueError('accepted the other corner display')
    result = dict(input='synthetic' if source is None else 'STEP', source_pose=baseline, states=states,
                  byte_exact_reversals=len(pairs), wrong_corner_residuals_mm3=residuals,
                  wrong_display_rejected=True, catpart_written=False, native_edit_verified=False)
    if sketch:
        result['sketch_only'] = _sketch_check(plan, pair, pairs['lower_left'], pairs['lower_right'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path)
    parser.add_argument('--parser', action='store_true', help='also check the display with the pinned reader')
    parser.add_argument('--sketch', action='store_true', help='compare separate H-182 sketch rows (requires tools.outline182)')
    args = parser.parse_args()
    print(json.dumps(check(args.source, parser=args.parser, sketch=args.sketch), indent=2, allow_nan=False))
