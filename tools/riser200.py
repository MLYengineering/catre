"""H-200. Check one complete riser against a separate build, an edit and a false pair."""
import argparse
from hashlib import sha256
import json
from math import pi, sin
from pathlib import Path

from catre import editor, machining, rounded_part, rounded_step, section_reader, step_import
from catre.check_document import read_regions
from catre.links import indexed, vector
from catre.product import Identity
from catre.scope import need
from catre.step_frame import transform
from tools import k24, outline182, reader141, riser184, tangent185


def duplicate(raw, fields=('elts', 'blocs')):
    """Repeat the preceding smooth pair in place of the closing one. Only mutate a copy."""
    doc = tangent185.specification(raw)
    hits = tangent185.inspect(doc)
    need(len(hits) == 8, 'expected eight relations')
    last = doc.links[hits[-1]['serial']]
    old, new = (vector(*h['operands']) for h in hits[-1:-3:-1])
    need(len(old) == len(new) and old != new, 'ambiguous control')
    spec = bytearray(doc.spec)
    for field in fields:
        start, stop = last['spans'][field]
        need(spec[start:stop] == old, 'wrong target span')
        spec[start:stop] = new
    return k24.assemble(read_regions(raw), {16: bytes(spec)})


def reorder(raw):
    """Keep the maximum ID but put it first. Leave the sketch roster alone."""
    doc = tangent185.specification(raw)
    summary = tangent185.solver_summary(doc, 15)
    pairs = summary['ordered_pairs']
    solver = doc.links[15]['links']['SolveManager']
    a, b = doc.links[solver]['spans']['Constraints']
    need(doc.spec[a:b] == indexed(pairs) and pairs[-1][1] == summary['maximum_id'],
         'expected an ascending generated list')
    spec = doc.spec[:a]+indexed(pairs[-1:]+pairs[:-1])+doc.spec[b:]
    return k24.assemble(read_regions(raw), {16:spec})


def writer_control(legacy, expected):
    """Use a disposable H-184 copy for the pending writer. Never edit its output."""
    try:
        outline182.tangent(legacy, 15)
    except ValueError as exc:
        need('does not tie two points' in str(exc), 'unrelated pending refusal')
    else:
        raise ValueError('revisit the comparison with the dimension-aware pending writer')
    stripped, removed = outline182.strip(legacy, 15)
    need(removed['kinds'] == {'radius': 4}, 'expected four discarded radius bindings')
    pending, report = outline182.tangent(stripped, 15)
    # #116 opens the list once. Adding the tangencies must not advance
    # its operand to the largest surviving tie or a new tangent ID.
    before = tangent185.solver_summary(tangent185.specification(legacy), 15)
    need(before['synced_bit'] and not before['solver_stale'] and before['operand_in_list'],
         'expected the synchronized H-184 host')
    after = tangent185.specification(pending)
    for doc in (tangent185.specification(stripped), after):
        state = tangent185.solver_summary(doc, 15)
        need(not state['synced_bit'] and state['solver_stale']
             and state['operand'] == before['operand'] and not state['operand_in_part'],
             'pending list lost its last seen radius ID')
    hits = tangent185.inspect(after)
    need(report['tangencies_added'] == 8 and
         [list(h['operands']) for h in hits] == expected, 'pending writer pair order')
    return len(hits)


def _mesh(info, name, parser, raw):
    mesh = info['display']
    # Six chords per corner, 24 per bore. Unlike the solid these areas use
    # inscribed polygons. This prediction uses no decoded mesh coordinates.
    r = 2 if name == 'before' else 2.5
    b = 1.75 if name == 'corner_and_bore' else 1.6
    area = 36.3*29 - (1-3*sin(pi/12))*(12+r*r) - 12*sin(pi/12)*(3*1.6**2+b*b)
    error = abs(mesh['volume_mm3']-6*area)
    need(error < .001 and mesh['max_sag_mm'] < .022 and mesh['triangles'] == 508
         and mesh['samples'] == mesh['normals'] == 248, 'display geometry')
    if name in ('lower_left', 'other_corner'):
        need(mesh['centroid_mm'][0]*(1 if name == 'lower_left' else -1) > 0 and
             mesh['centroid_mm'][1] > 0, 'wrong display corner')
    result = dict(volume_mm3=mesh['volume_mm3'], prediction_error_mm3=error,
                  sag_mm=mesh['max_sag_mm'], triangles=mesh['triangles'])
    if parser:
        from catre.display_check import check
        nest = read_regions(read_regions(raw)[36].payload)
        result['normal_matches'] = check(nest[12].payload, nest[13].payload)['normal_matches']
        need(result['normal_matches'] == 248, 'external normal coverage')
    return result


def _reject(raw, reason):
    try:
        rounded_part.inspect(raw)
    except ValueError as exc:
        need(reason in str(exc), 'unrelated rejection: '+str(exc))
        return str(exc)
    raise ValueError('accepted '+reason)


def check(source=None, *, cadmpeg=None, parser=False):
    """No file is emitted. All comparisons use local data or synthetic dimensions."""
    shape = step_import.read_solid(source) if source else riser184._reference('before')
    plan, _ = section_reader.recognize(shape)
    uid = Identity(1600000000, 7211)
    first, info = rounded_part.build(plan, identity=uid, tangencies=True)
    initial = info['editable_mm']
    pairs = info['profile']['tangent_pairs']
    need(len(initial) == 17 and len(pairs) == 8, 'expected the four-bore riser')
    # Keep both alternative single edits at the SAME new identity. Otherwise
    # swapping their displays can fail on the identity alone.
    alternative = Identity(1600000001, 7212)
    left, _ = editor._change(first, 'round1.radius', 2.5, uid=alternative)
    both, _ = editor._change(left, 'bore1.diameter', 3.5, uid=Identity(1600000002, 7213))
    right, _ = editor._change(first, 'round3.radius', 2.5, uid=alternative)
    states, bodies, summaries = {}, {}, []
    for name, raw, changes in (
            ('before', first, {}),
            ('lower_left', left, {'round1.radius': 2.5}),
            ('corner_and_bore', both, {'round1.radius': 2.5, 'bore1.diameter': 3.5}),
            ('other_corner', right, {'round3.radius': 2.5})):
        recovered, report = rounded_part.inspect(raw)
        body = bodies[name] = rounded_step.stored_solid(raw, report)
        material = machining.compare(body, riser184._reference(name))
        need(report['editable_mm'] == {**initial, **changes}
             and [b.center for b in recovered.bores] == [b.center for b in plan.bores],
             'driver or signed center moved')
        need(report['profile']['tangent_pairs'] == pairs and report['profile']['point_ties'] == 8
             and report['profile']['radius_constraints'] == 4, 'relation coverage changed')
        if changes:
            restored, _ = editor._regenerate(raw, [(k, initial[k]) for k in changes], uid=uid)
            need(restored == first, 'fixed-identity reversal')
        doc = tangent185.specification(raw)
        hits = tangent185.inspect(doc)
        need(len(hits) == 8 and all(h['contact'] == 'smooth_join' for h in hits), 'stored contact')
        summary = tangent185.solver_summary(doc, 15)
        ids = summary['header_ids']
        need(len(set(ids)) == len(ids) == 20 and summary['marker'] == 0xf4
             and summary['operand'] == ids[-1] == max(ids) and summary['roster_order']
             and ids == [seen for _, seen in summary['ordered_pairs']]
             and not summary['solver_stale'] and not summary['stale_members'], 'solver summary')
        summaries.append(summary)
        legacy = rounded_part._render(recovered, uid)
        state = states[name] = dict(changed=changes, material=material,
                                    matched_pending_pairs=writer_control(legacy, pairs),
                                    display=_mesh(report, name, parser, raw))
        if cadmpeg:
            state['cadmpeg'] = riser184._rust(cadmpeg, raw, recovered, tangents=(doc, hits))
    pose = rounded_step._placement(plan)
    placement = machining.compare(shape, transform(bodies['before'], pose))
    data, exported = rounded_step.export(both, source)
    again, _ = section_reader.recognize(step_import._load_step(data))
    returned, rebuilt = rounded_part.build(again, tangencies=True)
    need(rebuilt['editable_mm'] == {**initial, 'round1.radius': 2.5, 'bore1.diameter': 3.5}
         and rebuilt['profile']['tangent_pairs'] == pairs, 'STEP reinference')
    machining.compare(rounded_step.stored_solid(returned, rebuilt), bodies['corner_and_bore'])
    a, b = bodies['lower_left'], bodies['other_corner']
    residual = [abs(step_import._volume(step_import._cut(x, y))[0]) for x, y in ((a, b), (b, a))]
    need(all(abs(v-2.897125) < 1e-6 for v in residual), 'wrong-corner control')
    left_regions, right_regions = read_regions(left), read_regions(right)
    need(left_regions[2].name == right_regions[2].name and
         k24.assemble(left_regions, {36:left_regions[36].payload}) == left, 'display control identity')
    stale = k24.assemble(left_regions, {36:right_regions[36].payload})
    need(all(s == summaries[0] for s in summaries), 'solver list changed on edit')
    moved = reorder(first)
    moved_doc = tangent185.specification(moved)
    reordered = tangent185.solver_summary(moved_doc, 15)
    need(reordered['maximum_id'] == reordered['operand'] != reordered['last_id']
         and not reordered['roster_order'] and tangent185.inspect(moved_doc) ==
         tangent185.inspect(tangent185.specification(first)), 'order control')
    bad = duplicate(first)
    need(tangent185.solver_summary(tangent185.specification(bad), 15) == summaries[0],
         'pair substitution changed the solver list')
    false_hits = tangent185.inspect(tangent185.specification(bad))
    need(len(false_hits) == 8 and len({h['operands'] for h in false_hits}) == 7
         and all(h['contact'] == 'smooth_join' for h in false_hits), 'duplicate control')
    need(len(bad) == len(first), 'control changed size')
    differences = [i for i, (x, y) in enumerate(zip(first, bad)) if x != y]
    need(len(differences) == 2, 'expected two changed operand bytes')
    controls = dict(wrong_corner_residual_mm3=residual, same_display_identity=True,
                    stale_display=_reject(stale, 'stale display'),
                    maximum_first=reordered, rejected_reorder=_reject(moved, 'solver membership'),
                    duplicate_pair=_reject(bad, 'tangent targets'), changed_bytes=differences)
    if cadmpeg:
        (_, _, _), controls['duplicate_findings'] = reader141._read(cadmpeg, bad)
    spec = read_regions(first)[16]
    return dict(hypothesis='H-200', release='R21', native_edit_verified=False,
                source_sha256=sha256(source.read_bytes()).hexdigest() if source else None,
                placement=placement, initial_bytes=len(first), specification=[spec.offset, spec.offset+len(spec.payload)],
                pairs=pairs, signed_centers=[b.center for b in plan.bores], drivers=len(initial),
                states=states, shared_solver_summary=summaries[0], reversed=3,
                step_difference_mm3=exported['step']['symmetric_difference_mm3'],
                controls=controls)


if __name__ == '__main__':
    from OCP.Message import Message, Message_Gravity
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('source', nargs='?', type=Path)
    args.add_argument('--cadmpeg')
    args.add_argument('--parser', action='store_true')
    print(json.dumps(check(**vars(args.parse_args())), indent=2, allow_nan=False))
