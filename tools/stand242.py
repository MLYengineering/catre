"""Reconstruct A19 and check five complete states against the source in its own frame."""
import argparse
from hashlib import sha256
import json
from math import dist, pi
from pathlib import Path

from catre import cgm_check, editor, rounded_step, section_reader, slot_part, step_frame, step_import as step
from catre.check_document import read_regions
from catre.scope import need
from tools import brep206, built226, constraints191, display232, graft172, reader141, series228, slots238, transfer221


def _reader(exe, raw, plan):
    """Match the Rust reader's selected point and diameter owner for every drill."""
    (design, _, _), findings = reader141._read(exe, raw)
    result = slots238._slot_picks(design, findings, plan)
    spec = read_regions(raw)[16].payload
    doc = graft172.Doc(spec)
    start = raw.index(spec)

    def serial(key):
        return int(key.rsplit('-', 1)[1])

    params = {p['id']: p for p in design['parameters']}
    picks, profiles, drivers = set(), set(), set()
    holes = [f for f in design['features'] if f['definition'].get('operation', {}).get('kind') == 'hole']
    for feature, bore in zip(holes, plan.bores, strict=True):
        fields = doc.links[serial(feature['id'])]['links']
        op = feature['definition']['operation']['value']
        pos, = op['positions']['value']['points']['picks']['value']
        sketch = pos['target']['value']
        point, = [e for e in design['sketch_entities'] if e['sketch'] == sketch]
        section, = op['native_options']['catia:Profile']['value']['picks']['value']
        diameter = params[op['shape']['diameter']['value']]
        at = start+doc.objects[fields['Diameter']]['at']
        need(serial(sketch) == fields['Sketch'] and serial(section['target']['value']) == fields['Profile']
             and diameter['native_ref'] == f'catia:outer:entity-record#{at:010}', 'cadmpeg drill target')
        need(point['definition']['value'] == dict(kind='point', value=dict(u=bore.center[0], v=bore.center[1]))
             and op['extent'] == dict(kind='last') and op['direction']['resolved'] == dict(x=0, y=0, z=1)
             and diameter['owner'] == dict(kind='feature', value=feature['id']) and diameter['name'] == 'Diameter'
             and diameter['value'] == dict(kind='number', value=bore.diameter), 'cadmpeg drill binding')
        picks.add(sketch)
        profiles.add(section['target']['value'])
        drivers.add(diameter['id'])
    need(len(picks) == len(profiles) == len(drivers) == len(plan.bores) and not picks & profiles,
         'cadmpeg shared Hole references')
    return dict(result, positions=len(picks), sections=len(profiles), diameter_drivers=len(drivers))


def _observe(raw, plan, report, saved, pose, expected, cadmpeg):
    row = slots238._observe(raw, plan, report, saved, pose, expected, None)
    if cadmpeg:
        row['cadmpeg'] = _reader(cadmpeg, raw, plan)
    need(row['faces'] == [*range(8, 31, 2), 34, 38, 42, 46, 50], 'incomplete results')
    regions = read_regions(raw)
    (view,), _ = display232.read(display232.unpacked(regions[36].payload))
    issues = display232.check(view, brep206.shown(raw)[1], view.tags.group)
    links = built226.check(raw)
    need(not issues and links['verdict'] == built226.FINE and len(links['features']) == 17,
         'display or history gap')
    checks, _ = constraints191.check(constraints191.Part(regions[16].payload))
    fitted, total, failures = checks['the geometry fits the constraint']
    need(fitted == total == 110 and not failures, 'sketch fit')
    row.update(constraints_fitted=fitted, history=links['verdict'], side_issues=len(issues))
    return row


def _propagation(raw, changed, report, after, plan, width):
    """The third Pocket changes. The next two must keep its walls with the new size."""
    tags = report['history']['result_bodies']
    prefix = series228._prefix(raw, changed, tags[:15])
    old, new = [cgm_check.objects(read_regions(doc)[20].payload) for doc in (raw, changed)]
    need(old.keys() == new.keys(), 'allocation set changed')
    differences = [k for k in old if old[k] != new[k]]
    need(differences and all(tags[13] < k <= tags[14] for k in differences), 'unrelated CGM edit')
    cut = plan.slots[2]
    gain = (cut.width-width)*(dist(cut.start, cut.end)+pi*(cut.width+width)/4)*plan.length
    deltas = [b['stored_mm3']-a['stored_mm3'] for a, b in zip(report['stages'], after['stages'], strict=True)]
    need(all(abs(v-(0 if i < 14 else gain)) < 1e-6 for i, v in enumerate(deltas)), 'stale cut')
    return dict(cgm_records=len(old), unchanged_prefix=prefix, changed_records=len(differences),
                predicted_gain_mm3=gain, stored_gains_mm3=deltas)


def _wrong(a, b):
    """Use the two *stored* solids. Scalar comparisons alone cannot reject the wrong diagonal."""
    v, c = step._volume(a)
    w, d = step._volume(b)
    need(abs(v-w) < 1e-6 and dist(c, d) < 1e-6 and step._same(step._bounds(a), step._bounds(b)),
         'diagonal control not matched')
    delta = [abs(step._volume(step._cut(p, q))[0]) for p, q in ((a, b), (b, a))]
    need(min(delta) > 1e-6, 'same material on both diagonals')
    return dict(volume_delta_mm3=abs(v-w), centroid_delta_mm=dist(c, d), same_bounds=True, one_way_mm3=delta)


def measure(source, cadmpeg=None):
    original, _ = section_reader.recognize(source)
    raw, report, saved = slot_part._build(original)
    pose = rounded_step._placement(original)
    states = dict(original=_observe(raw, original, report, saved, pose, source, cadmpeg))
    middle = {'slot3.width': 37.2}
    control = slots238._recut(source, original, 2, middle['slot3.width'])
    bore = original.bores[10]
    joint = transfer221._recut(control, pose, bore.center, original.length, bore.diameter, 3.8)
    diagonals = []
    for key, changes, target in [
            ('middle', middle, control),
            ('joint', {**middle, 'bore11.diameter': 3.8}, joint),
            ('diagonal_15', {'slot1.width': 4.6, 'slot5.width': 4.6}, None),
            ('diagonal_24', {'slot2.width': 4.6, 'slot4.width': 4.6}, None)]:
        updated = editor.edit_many(raw, changes)
        plan, after, body = slot_part._inspect(updated)
        need(after['editable_mm'] == {**report['editable_mm'], **changes}
             and after['history'] == report['history'], 'driver or operation change')
        if key == 'middle':
            propagation = _propagation(raw, updated, report, after, original, changes['slot3.width'])
        if target is None:
            diagonals.append(step_frame.transform(body, pose))
            target = source
            for name, width in changes.items():
                index = int(name.split('.')[0].removeprefix('slot'))-1
                target = slots238._recut(target, original, index, width)
        states[key] = dict(changes_mm=changes, **_observe(updated, plan, after, body, pose, target, cadmpeg))
    return dict(hypothesis='H-242', input='H-221 A19', native_edit_verified=False,
                states=states, middle_edit=propagation, wrong_diagonal=_wrong(*diagonals))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('A19', type=Path)
    parser.add_argument('--cadmpeg')
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    manifest = json.loads((base/'state/h221.json').read_text())
    data = args.A19.read_bytes()
    need(sha256(data).hexdigest() == next(r['sha256'] for r in manifest['inputs'] if r['key'] == 'A19'),
         'wrong H-221 input')
    with series228.quiet_step():
        result = measure(step._load_step(data), args.cadmpeg)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
