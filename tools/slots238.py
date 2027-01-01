"""Measure the two slotted designs from H-221. Print numerical evidence only."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from math import dist, pi
from pathlib import Path

from catre import editor, machining, rounded_step, section_reader, slot_part, slot_reference
from catre import step_export, step_frame, step_import as step
from catre.scope import need
from tools import reader141, series228, transfer221


def _recut(source, plan, index, width):
    """Plug the actual source, then cut again. No generated face or sketch is used."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse

    pose = rounded_step._placement(plan)
    slot = plan.slots[index]

    def tool(profile, margin):
        return step_frame.transform(slot_reference.cutter(profile, plan.length, margin), pose)

    full = step._single(BRepAlgoAPI_Fuse(source, tool(slot, 0.)).Shape())
    cut = step._single(step._cut(full, tool(replace(slot, width=width), 1.)))
    gain = (slot.width-width)*(dist(slot.start, slot.end)+pi*(slot.width+width)/4)*plan.length
    need(abs(step._volume(cut)[0]-step._volume(source)[0]-gain) < 1e-6, 'masked source edit')
    return cut


def _other(source, plan, width):
    """Confuse two interchangeable dimensions while preserving volume and bounds."""
    i = next(i for i, s in reversed(list(enumerate(plan.slots))) if s.width == plan.slots[0].width)
    need(i > 0, 'no same-width control')
    width = width if i == len(plan.slots)-1 else round(plan.slots[0].width-.3, 8)
    a, b = [_recut(source, plan, k, width) for k in (0, i)]
    v, c = step._volume(a)
    w, d = step._volume(b)
    need(abs(v-w) < 1e-6 and step._same(step._bounds(a), step._bounds(b)), 'control mass or bounds')
    delta = [abs(step._volume(step._cut(p, q))[0]) for p, q in ((a, b), (b, a))]
    need(min(delta) > 1e-6, 'control did not move material')
    return dict(slots=[1, i+1], width_mm=width, volume_delta_mm3=abs(v-w),
                centroid_delta_mm=dist(c, d), one_way_mm3=delta)


def _third_party(exe, raw, plan):
    """Check the selected sketch and arc limits in the Rust reader's neutral design."""
    (design, _, _), findings = reader141._read(exe, raw)
    return _slot_picks(design, findings, plan)


def _slot_picks(design, findings, plan):
    ops = [f['definition']['operation'] for f in design['features'] if 'operation' in f['definition']]
    solids = [op for op in ops if op['kind'] in ('hole', 'extrude')]
    need([op['kind'] for op in solids] ==
         ['extrude']+['hole']*len(plan.bores)+['extrude']*len(plan.slots), 'cadmpeg operations')
    ids = set()
    for op, slot in zip(solids[1+len(plan.bores):], plan.slots, strict=True):
        cut = op['value']
        pick, = cut['profile']['picks']['value']
        key = pick['target']['value']
        sketch, = [s for s in design['sketches'] if s['id'] == key]
        need(key not in ids and sketch['solve']['status'] == 'current'
             and cut['output']['boolean']['op']['kind'] == 'cut', 'cadmpeg sketch selection')
        ids.add(key)
        elements = [r['definition']['value'] for r in design['sketch_entities'] if r['sketch'] == key]
        need(sum(e['kind'] == 'line' for e in elements) == 2, 'cadmpeg slot lines')
        arcs = [e['value'] for e in elements if e['kind'] == 'arc']
        for arc, center in zip(arcs, (slot.end, slot.start), strict=True):
            point = arc['center']
            need((point['u'], point['v']) == center and 2*arc['radius'] == slot.width
                 and abs(arc['end']-arc['start']-pi) < 1e-8, 'cadmpeg slot arcs')
    return dict(pocket_picks=len(ids), holes=len(plan.bores), semicircles=2*len(ids), findings=len(findings))


def _observe(raw, plan, report, saved, pose, expected, cadmpeg):
    world = step_frame.transform(saved, pose)
    result = machining.compare(expected, world)
    reread = step._load_step(step_export._write(world))
    check = machining.compare(expected, reread)
    display = report['display']
    result.update(step_difference_mm3=check['symmetric_difference_mm3'],
                  stage_differences_mm3=[r['symmetric_difference_mm3'] for r in report['stages']],
                  faces=report['history']['face_counts'], samples=display['samples'],
                  triangles=display['triangles'], max_sag_mm=display['max_sag_mm'],
                  rows=report['structure']['rows_checked'], scopes=report['history']['scope_count'])
    if cadmpeg:
        result['cadmpeg'] = _third_party(cadmpeg, raw, plan)
    return result


def measure(source, width, cadmpeg=None):
    original, _ = section_reader.recognize(source)
    raw, report, saved = slot_part._build(original)
    pose = rounded_step._placement(original)
    first = _observe(raw, original, report, saved, pose, source, cadmpeg)
    driver = f'slot{len(original.slots)}.width'
    # edit() must re-open from bytes and replay the reverse edit at the original identity.
    edited = editor.edit(raw, driver, width)
    plan, changed, updated = slot_part._inspect(edited)
    tags = report['history']['result_bodies']
    need(changed['history']['result_bodies'] == tags and
         changed['editable_mm'] == {**report['editable_mm'], driver: width}, 'unrelated change')
    target = _recut(source, original, -1, width)
    last = _observe(edited, plan, changed, updated, pose, target, cadmpeg)
    result = dict(original=first, edited=last, driver=driver, from_mm=original.slots[-1].width,
                  to_mm=width, unchanged_cgm_records=series228._prefix(raw, edited, tags),
                  wrong_slot=_other(source, original, width), native_edit_verified=False)
    if original.bores:
        bore = original.bores[-1]
        changes = {driver: width, f'bore{len(original.bores)}.diameter': 4.8}
        joint = editor.edit_many(raw, changes)
        reread, audit, body = slot_part._inspect(joint)
        need(audit['editable_mm'] == {**report['editable_mm'], **changes}, 'unrelated joint change')
        recut = transfer221._recut(target, pose, bore.center, original.length, bore.diameter, 4.8)
        row = _observe(joint, reread, audit, body, pose, recut, cadmpeg)
        result['joint'] = dict(changes_mm=changes, **row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('A27', type=Path)
    parser.add_argument('A18', type=Path)
    parser.add_argument('--cadmpeg')
    args = parser.parse_args()
    base = Path(__file__).resolve().parents[1]
    manifest = json.loads((base/'state/h221.json').read_text())
    hashes = {r['key']: r['sha256'] for r in manifest['inputs']}
    result = dict(hypothesis='H-238', native_edit_verified=False, inputs='H-221')
    with series228.quiet_step():
        for key, path, width in [('A27', args.A27, 5.), ('A18', args.A18, 2.8)]:
            data = path.read_bytes()
            need(sha256(data).hexdigest() == hashes[key], 'wrong H-221 input')
            result[key] = measure(step._load_step(data), width, args.cadmpeg)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
