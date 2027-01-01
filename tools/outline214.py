"""H-214. Audit actual R21 rows, a same-size duplicate, two edits and both centered spans."""
import argparse
from hashlib import sha256
from itertools import product
import json
from math import pi, sin
from pathlib import Path

from catre import editor, machining, rounded_part, rounded_step, section_reader, step_import
from catre.check_document import read_regions
from catre.links import vector
from catre.product import Identity
from catre.scope import need
from catre.step_frame import transform
from tools import constraints191, k24, reader141, riser184, seen187, tangent185
from tools.controls180 import _rounded_box
from tools.transfer175 import _bore, _cut


def audit(raw):
    """Use Corpus's readers directly on CATPrtCont, without rounded_part.inspect."""
    spec = constraints191.specification(raw)
    part = constraints191.Part(spec)
    need(not part.unread, 'unread specification rows')
    rules, freedom = constraints191.check(part)
    fit, total, _ = rules['the geometry fits the constraint']
    inputs = list(seen187.inputs(seen187.read(spec)))
    # H-187 can compare only references with an actual target ID. Four
    # inherited Pad fields and four radius attributes point to zero IDs.
    absent = [o['serial'] for o, _, _, ids, _ in inputs if not max(ids)]
    need(all(number == max(ids) for _, _, number, ids, _ in inputs if max(ids)),
         'stale synchronized input')
    return dict(outline=freedom[15], members=len(part.constraints(15)),
                verified_inputs=len(inputs)-len(absent), zero_target_owners=absent,
                fitting=fit, total=total, exceptions={k:v[2] for k, v in rules.items() if v[2]})


def duplicate_width(square):
    """Replace the height operands only. A square needs no change to the scalar."""
    doc = tangent185.specification(square)
    data = bytearray(doc.spec)
    for key in ('elts', 'blocs'):
        start, stop = doc.links[104]['spans'][key]
        need(data[start:stop] == vector(43, 23), 'unexpected height targets')
        data[start:stop] = vector(41, 21)
    return k24.assemble(read_regions(square), {16: bytes(data)})


def _rust(exe, raw, spans):
    """Compare by physical entity records, including which point and which axis."""
    (design, _, _), findings = reader141._read(exe, raw)
    doc = tangent185.specification(raw)
    start = raw.index(doc.spec)

    def ref(serial):
        return f"catia:outer:entity-record#{start+doc.objects[serial]['at']:010}"

    entities = {e['id']: e for e in design['sketch_entities']}
    params = {p['id']: p for p in design['parameters']}
    constraints = {c['native_ref']: c for c in design['sketch_constraints']}
    need(not findings and len(constraints) == len(design['sketch_constraints']) == 36,
         'unexpected cadmpeg result')
    hits = tangent185.inspect(doc)
    need(tangent185.compare_rust(doc, raw, hits, design) == {'ordered_match': 8},
         'cadmpeg tangent references')
    directions = ['vertical', 'horizontal']*2
    for i, key in enumerate((97, 98, 99, 100, 102, 104, 106, 108)):
        c = constraints[ref(key)]
        rel = c['relation']
        need(rel['kind'] == (directions[i] if i < 4 else 'distance'), 'cadmpeg constraint kind')
        targets = doc.links[key]['links']['elts']
        value = rel['value']
        for field, ea in zip('a' if i < 4 else 'ab', targets):
            operand = value[field]
            if ea in (19, 20):
                need(operand == dict(kind='frame', value='x_axis' if ea == 19 else 'y_axis'),
                     'cadmpeg position axis')
            else:
                e = entities[operand['value']]
                need(operand['kind'] == 'entity' and e['sketch'] == c['sketch']
                     and e['native_ref'] == ref(ea), 'cadmpeg entity')
        if i >= 4:
            p = params[value['value']['value']]
            need(p['native_ref'] == ref(key-1) and p['value']['value'] == spans[i-4],
                 'cadmpeg distance binding')
    return dict(tangents=8, directions=4, distances=4, findings=0)


def _reference(width, length, radius, diameter):
    stock = _rounded_box(width, length, 0., 6., 2., corner_radii={(-1, -1): radius})
    return _cut(stock, *(_bore(x, y, diameter/2 if x == y == -10 else 1.6, 7.)
                         for x, y in product((-10, 10), repeat=2)))


def check(source=None, *, cadmpeg=None):
    shape = step_import.read_solid(source) if source else riser184._reference('before')
    plan, _ = section_reader.recognize(shape)
    uid = Identity(1600000000, 7211)
    legacy, _ = rounded_part.build(plan, identity=uid, tangencies=True)
    first, info = rounded_part.build(plan, identity=uid, constrain_outline=True)
    dims = info['editable_mm']
    need(len(dims) == 19 and dims['pad.width'] == 36.3 and dims['pad.length'] == 29.,
         'expected the four-bore riser')
    changes, states, raw = {}, {}, first
    for i, (name, field, target) in enumerate((
            ('initial', None, None), ('corner', 'round1.radius', 2.5), ('bore', 'bore1.diameter', 3.5),
            ('width', 'pad.width', 40.), ('length', 'pad.length', 32.))):
        if field:
            changes[field] = target
            raw, _ = editor._change(raw, field, target, uid=Identity(uid.epoch+i, uid.nonce+i))
            inverse, _ = editor._regenerate(raw, [(k, dims[k]) for k in changes], uid=uid)
            need(inverse == first, 'unrelated bytes changed on reversal')
        recovered, report = rounded_part.inspect(raw)
        wanted = {**dims, **changes}
        need(report['editable_mm'] == wanted and [b.center for b in recovered.bores] ==
             [b.center for b in plan.bores] and report['profile']['tangent_pairs'] ==
             info['profile']['tangent_pairs'], 'changed a different driver')
        width, length = wanted['pad.width'], wanted['pad.length']
        r, d = wanted['round1.radius'], wanted['bore1.diameter']
        solid = rounded_step.stored_solid(raw, report)
        material = machining.compare(solid, _reference(width, length, r, d))
        if not i:
            placement = machining.compare(shape, transform(solid, rounded_step._placement(plan)))
        # Six display chords per quadrant and 24 per Hole.
        area = width*length-(1-3*sin(pi/12))*(12+r*r)-12*sin(pi/12)*(3*1.6**2+(d/2)**2)
        mesh = report['display']
        error = abs(mesh['volume_mm3']-6*area)
        need(error < .001 and mesh['max_sag_mm'] < .022, 'unexpected display')
        checks = audit(raw)
        need(checks['outline']['free'] == 0 and checks['members'] == 28 and
             checks['fitting'] == checks['total'] == 36, 'incomplete constraints')
        row = dict(changes=changes.copy(), volume_mm3=material['volume_mm3'],
                   symmetric_difference_mm3=material['symmetric_difference_mm3'],
                   mesh_error_mm3=error, audit=checks)
        if cadmpeg:
            row['cadmpeg'] = _rust(cadmpeg, raw, (width, length, width/2, length/2))
        states[name] = row
        if name == 'bore':
            data, step = rounded_step.export(raw, source)
            back, _ = section_reader.recognize(step_import._load_step(data))
            returned, recheck = rounded_part.build(back, identity=uid, constrain_outline=True)
            need(recheck['editable_mm'] == wanted and audit(returned)['outline']['free'] == 0,
                 'STEP re-inference changed dimensions or lost rank')

    square, _ = editor._change(first, 'pad.length', 36.3, uid=Identity(1600000001, 7212))
    bad = duplicate_width(square)
    differences = [i for i, (a, b) in enumerate(zip(square, bad, strict=True)) if a != b]
    control = dict(before=audit(square), after=audit(bad), changed_file_bytes=differences)
    need(len(differences) == 4 and control['before']['outline']['free'] == 0 and
         control['after']['outline']['free'] == 1 and control['after']['fitting'] == 36,
         'duplicate width control')
    try:
        rounded_part.inspect(bad)
    except ValueError as exc:
        need('outline distance targets' in str(exc), 'unrelated rejection')
    else:
        raise ValueError('accepted duplicate width')
    return dict(hypothesis='H-214', native_edit_verified=False,
                source_sha256=sha256(source.read_bytes()).hexdigest() if source else None,
                initial_sha256=sha256(first).hexdigest(), placement=placement,
                previous_layout=audit(legacy), states=states, square_control=control,
                step_dimensions=len(dims), step_difference_mm3=step['step']['symmetric_difference_mm3'])


if __name__ == '__main__':
    from OCP.Message import Message, Message_Gravity
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('source', nargs='?', type=Path)
    args.add_argument('--cadmpeg')
    print(json.dumps(check(**vars(args.parse_args())), indent=2, allow_nan=False))
