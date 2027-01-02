"""Reopen the A20 gantry plate for two edits. Print measurements only."""
import argparse
from hashlib import sha256
import json
from math import dist, pi
from pathlib import Path

from catre import editor, rounded_part, rounded_step, section_reader, signed_reference
from catre import machining, step_export, step_frame, step_import as step
from catre.check_document import read_regions
from catre.scope import need
from tools import brep206, built226, constraints191, display232, graft172
from tools import series228, slots238, stand242, transfer221


def _bindings(raw, count):
    """Check the selected sketch, profile and driver independently of the editor."""
    spec = read_regions(raw)[16].payload
    doc = graft172.Doc(spec)
    _, pad, *holes = doc.links[3]['links']['_FtrList']
    need(len(holes) == count, 'Hole roster')
    selected = set()
    part = constraints191.Part(spec)
    checks, ranks = constraints191.check(part)
    total = 28+2*count
    need(not part.unread and checks['the geometry fits the constraint'] == [total, total, []],
         'sketch fit')
    prior = pad
    for hole in holes:
        op = doc.links[hole]['links']
        sketch = op['Sketch']
        targets = sketch, op['Profile'], op['Diameter']
        need(op['ResultIN'] == (prior, 'ResultOUT') and all(doc.owner[t] == hole for t in targets)
             and ranks[sketch]['rank'] == 2 and ranks[sketch]['free'] == 0, 'Hole binding')
        selected.update(targets)
        prior = hole
    need(len(selected) == 3*count, 'shared private row')
    return dict(distinct_targets=len(selected), fitted_constraints=total)


def _observe(raw, plan, report, pose, expected, cadmpeg):
    tags = report['history']['result_bodies']
    stages = signed_reference.compare_stages(raw, plan, tags)
    stored = rounded_step.stored_solid(raw, report)
    row = slots238._observe(raw, plan, dict(report, stages=stages), stored, pose, expected, None)
    need(tuple(row['faces']) == tuple(range(10, 37, 2)), 'incomplete results')
    (view,), failures = display232.read(display232.unpacked(read_regions(raw)[36].payload))
    need(not failures, 'display decoding failed')
    issues = display232.check(view, brep206.shown(raw)[1], tags[-1])
    links = built226.check(raw)
    need(not issues and links['verdict'] == built226.FINE and len(links['features']) == len(tags),
         'display or history gap')
    row.update(_bindings(raw, len(plan.bores)), history=links['verdict'], side_issues=len(issues))
    row['stage_mm3'] = [s['stored_mm3'] for s in stages]
    if cadmpeg:
        row['cadmpeg'] = stand242._reader(cadmpeg, raw, plan)
    return row, step_frame.transform(stored, pose)


def _propagation(before, after, gains):
    """The Pad has index zero. Every cut inherits earlier changes."""
    gain = 0.
    for index, (old, new) in enumerate(zip(before, after, strict=True)):
        gain += gains.get(index, 0.)
        need(abs(new-old-gain) < 1e-6, 'stale or misdirected stored stage')
    return gain


def _swapped(a, b, height, first, last):
    """Equal stock and volume, with an annulus of material in the wrong place."""
    va, ca = step._volume(a)
    vb, cb = step._volume(b)
    expected = pi*height*abs(first**2-last**2)/4
    need(abs(va-vb) < 1e-6 and step._same(step._bounds(a), step._bounds(b)), 'wrong control mass')
    delta = [abs(step._volume(step._cut(p, q))[0]) for p, q in ((a, b), (b, a))]
    need(expected > 1e-6 and all(abs(v-expected) < 1e-6 for v in delta), 'wrong annulus')
    return dict(volume_delta_mm3=abs(va-vb), centroid_delta_mm=dist(ca, cb),
                predicted_one_way_mm3=expected, one_way_mm3=delta)


def _reimport(world, sequential, last, expected, cadmpeg):
    """Only geometry goes through STEP. Require a fresh inference and a new edit."""
    source = step._load_step(step_export._write(world))
    inferred, _ = section_reader.recognize(source)
    raw, report = rounded_part.build(inferred, constrain_outline=True)
    pose = rounded_step._placement(inferred)
    stored = rounded_step.stored_solid(raw, report)
    comparison = machining.compare(world, step_frame.transform(stored, pose))
    need(report['editable_mm'] == sequential['editable_mm']
         and report['history'] == sequential['history'], 'STEP reimport changed driver or order')
    # Do not let a cached shape or the earlier CATPart supply the answer.
    key = 'bore7.diameter'
    restored = editor.edit(raw, key, last['editable_mm'][key])
    plan, after = rounded_part.inspect(restored)
    need(after['editable_mm'] == last['editable_mm']
         and after['history'] == last['history'], 'STEP reimport changed the other edit')
    final, _ = _observe(restored, plan, after, pose, expected, cadmpeg)
    return dict(history_transferred=False, recovered_drivers=len(report['editable_mm']),
                difference_mm3=comparison['symmetric_difference_mm3'], restored_key=key,
                after_restore=final)


def measure(source, cadmpeg=None):
    original, _ = section_reader.recognize(source)
    need(len(original.bores) == 13 and original.bores[6].diameter == original.bores[12].diameter,
         'expected two equal diameters in a 13-Hole plate')
    pose = rounded_step._placement(original)
    raw, report = rounded_part.build(original, constrain_outline=True)
    records = {'original': (raw, report, source)}
    initial, _ = _observe(raw, original, report, pose, source, cadmpeg)
    states = dict(original=initial)
    solids = {}
    for name, previous, cuts in [
            ('middle', 'original', {7: 4.8}),
            ('last', 'original', {13: 4.2}),
            ('sequential', 'middle', {13: 4.2}),
            ('swapped', 'original', {7: 4.2, 13: 4.8})]:
        old, prior, reference = records[previous]
        changes = {f'bore{i}.diameter': d for i, d in cuts.items()}
        # edit_many reopens bytes and requires the reverse render at the
        # previous identity to recover all original bytes.
        changed = editor.edit_many(old, changes)
        plan, after = rounded_part.inspect(changed)
        need(after['editable_mm'] == {**prior['editable_mm'], **changes}
             and after['history'] == prior['history'], 'other driver or operation changed')
        tags = after['history']['result_bodies']
        prefix = series228._prefix(old, changed, tags[:min(cuts)+1])
        gains = {}
        for index, target in cuts.items():
            bore = original.bores[index-1]
            reference = transfer221._recut(reference, pose, bore.center, original.length,
                                            bore.diameter, target)
            gains[index] = pi*original.length*(bore.diameter**2-target**2)/4
        row, solids[name] = _observe(changed, plan, after, pose, reference, cadmpeg)
        gain = _propagation(states[previous]['stage_mm3'], row['stage_mm3'], gains)
        states[name] = dict(from_state=previous, edits_mm=changes, unchanged_prefix=prefix,
                            predicted_gain_mm3=gain, **row)
        records[name] = changed, after, reference
    wrong = _swapped(solids['sequential'], solids['swapped'], original.length, 4.8, 4.2)
    cycle = _reimport(solids['sequential'], records['sequential'][1], records['last'][1],
                      records['last'][2], cadmpeg)
    return dict(hypothesis='H-252', input='H-221 A20', native_edit_verified=False,
                states=states, wrong_selection=wrong, step_reimport=cycle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('A20', type=Path)
    parser.add_argument('--cadmpeg', help='optional cadmpeg 1fed334 executable')
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    manifest = json.loads((base/'state/h221.json').read_text())
    data = args.A20.read_bytes()
    need(sha256(data).hexdigest() == next(r['sha256'] for r in manifest['inputs'] if r['key'] == 'A20'),
         'wrong H-221 input')
    with series228.quiet_step():
        result = measure(step._load_step(data), args.cadmpeg)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
