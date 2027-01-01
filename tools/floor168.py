"""H-168. Rebuild a through wall on a moving Pocket floor. Generated R21 only."""
import argparse
import json
from math import isclose, pi
from struct import pack

from catre import display_mesh, editor, generator, plate_measure
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.scope import need
from tools import bore56, k24, lineage70, mounting166, reader141, repeat158
from tools.reorder159 import bindings


BEFORE = dict(mounting166.BEFORE, third=(10, 4, 10))
AFTER = dict(mounting166.AFTER, third=BEFORE['third'])
DEEPER = dict(BEFORE, pocket=AFTER['pocket'])
# Order matters. Isolate the moving entrance before testing the joint edit.
STATES = (
    (BEFORE, (384251.106428, (0.17067159, -0.11446238, 10.17448174))),
    (DEEPER, (379986.725877, (0.17878767, -0.11326664, 10.20449596))),
    (AFTER, (458558.407346, (0.18583391, -0.11304182, 12.23381760))),
)


def plate(d):
    base = generator.pad(d['width'], d['length'], d['height']).rectangular_pocket(*d['pocket'])
    return base.blind_hole(*d['hole'], number=1).blind_hole(*d['second']).floor_hole(*d['third'])


def stale_chart(raw):
    """Set just the inner cylinder's axial chart to [0,H], keeping every lookup and trim curve."""
    regions = read_regions(raw)
    cgm = regions[20].payload
    wall, = [w for w in bore56.trims(raw) if w['xy'] == [10, 4]]
    start, height = wall['trim_z']
    chart = objects(cgm)[wall['tag']][1]
    need(0 < start < height and len(chart) == 82 and cgm.count(chart) == 1, 'expected one raised chart')
    bad = bytearray(chart)
    bad[16:24] = pack('<d', height/2)
    bad[65:81] = pack('<2d', -height/2, height/2)
    offset = regions[20].offset+cgm.index(chart)
    need(raw[offset:offset+82] == chart, 'chart offset')
    return raw[:offset]+bytes(bad)+raw[offset+82:]


def wrong_parent(raw):
    """Let the new floor name the intact stock entrance as its parent, with both shapes unaltered."""
    stages = lineage70.trace(raw, after_pocket=True)['stages']
    final = stages[-1]
    old = final['floor_entry']['old']
    replacement, = [r for r in final['replacements'] if r['old'] == old]
    outer, = stages[-2]['replacements']
    target = outer['new']
    start, end = replacement['parent_span']
    need(target in final['carried'] and raw[start:end] == pack('<I', old), 'expected unchanged stock entry')
    return raw[:start]+pack('<I', target)+raw[end:]


def refused(check, reason):
    try:
        check()
    except ValueError as exc:
        need(reason in str(exc), 'unexpected rejection: '+str(exc))
        return str(exc)
    raise ValueError('control accepted: '+reason)


def parent_names(design):
    """Resolve the Rust face names back to feature aliases, without assuming any name-list order."""
    features = {f['id']: f.get('name') for f in design['features']}
    parents = {}
    for entity, item in design['names']:
        name = item['name']
        if (entity['kind'] == 'face' and name['kind'] == 'modified' and
                features[name['value']['feature']] == 'Bore_Through_3'):
            source = name['value']['from']
            value = source['value']
            parents[entity['value']] = (source['kind'], features[value['feature']], value.get('role', {}).get('kind'))
    need(len(parents) == 2, 'expected Rust entrance and exit names')
    return parents


def controls(raw, dims, cadmpeg=None):
    """An old chart and a false parent are two distinct errors behind the same stored display."""
    chart, parent = stale_chart(raw), wrong_parent(raw)
    regions = read_regions(chart)
    reason = refused(lambda: display_mesh.shell(regions[20].payload, regions[23].payload),
                     'rim outside horizontal plane')
    history = refused(lambda: lineage70.trace(parent, after_pocket=True), 'cap lineage')
    # A history-only mistake escapes a comparison of the two saved shapes.
    need(plate_measure.check(parent, **dims) == plate_measure.check(raw, **dims), 'geometry control')
    result = {}
    if cadmpeg:
        original, findings = reader141._read(cadmpeg, raw)
        need(not findings, 'unexpected findings on source')
    for key, changed, rejection in [('chart', chart, reason), ('parent', parent, history)]:
        row = dict(changed_bytes=sum(a != b for a, b in zip(raw, changed, strict=True)), rejection=rejection)
        if cadmpeg:
            other, findings = reader141._read(cadmpeg, changed)
            row['cadmpeg'] = dict(findings=findings, **{k+'_unchanged': u == v for k, u, v in zip(
                ('design', 'geometry', 'model'), original, other, strict=True)})
            if key == 'parent':
                before, after = parent_names(original[0]), parent_names(other[0])
                need(before.keys() == after.keys(), 'different Rust face set')
                face, = [k for k in before if before[k] != after[k]]
                need(before[face] == ('generated', 'Pocket_Rect', 'end'), 'Rust floor role')
                row['cadmpeg'].update(original_parent=before[face], changed_parent=after[face])
        result[key] = row
    return result


def compare(raw, dims, prediction, kernel, cadmpeg):
    report = mounting166.measure(raw, dims, prediction, kernel=kernel, cadmpeg=cadmpeg)
    floor, exit_z = dims['pocket'][2], dims['height']
    need([v[3] for v in report['rims'] if v[:3] == [10, 4, 5]] == [floor, exit_z], 'wrong rim levels')
    # Check sketch frames and position packets at Z=0, separately from the wall limits.
    bore56.inspect(raw)
    stages = lineage70.trace(raw, after_pocket=True)['stages']
    end = stages[-1]
    cut = end['floor_entry']
    need(cut['z'] == floor and cut['exit_z'] == exit_z and
         stages[-2]['replacements'][0]['new'] in end['carried'], 'wrong floor or stock entry')
    report.update(wall_z_mm=[floor, exit_z], replaced_floor=[cut['old'], cut['new']],
                  stock_entry_carried=True)
    return report


def run(*, kernel=False, cadmpeg=None):
    first, last = repeat158.UID, repeat158.NEXT
    source = plate(BEFORE)._render(first)
    deeper = editor._change(source, 'pocket.depth', 9, uid=last)[0]
    target, model = editor._regenerate(source, mounting166.CHANGES, uid=last)
    need(model.family == 'M5.9' and len(model.values) == 15 and
         target == plate(AFTER)._render(last) and deeper == plate(DEEPER)._render(last),
         'different fresh build')
    reports = [compare(raw, d, goal, kernel, cadmpeg)
               for raw, (d, goal) in zip((source, deeper, target), STATES, strict=True)]
    original = bindings(source, count=3, include_limit=True)
    need(all(bindings(raw, count=3, include_limit=True) == original for raw in (deeper, target)),
         'Hole owner changed')
    delta = reports[0]['volume_mm3']-reports[1]['volume_mm3']
    need(isclose(delta, 3*(50*30-pi*25), rel_tol=0, abs_tol=1e-6), 'removed empty space twice')
    undo = [('pad.height', 20), ('pocket.depth', 6), ('hole1.depth', 8)]
    need(editor._regenerate(target, undo, uid=first)[0] == source and
         editor._change(deeper, 'pocket.depth', 6, uid=first)[0] == source, 'byte reversal')
    rejected = {}
    for slot, layer in ((20, 'CGM'), (36, 'display')):
        crossed = k24.assemble(read_regions(deeper), {slot: read_regions(source)[slot].payload})
        rejected[layer] = refused(lambda: plate_measure.check(crossed, **DEEPER), layer)
    return dict(source=reports[0], pocket_only=reports[1], joint=reports[2],
                single_removed_mm3=round(delta, 6), stable_hole_ids=sum(len(b['ids']) for b in original),
                byte_reversals=2, stale_layers=rejected, controls=controls(source, BEFORE, cadmpeg),
                native_edit_verified=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', action='store_true', help='compare separate Open CASCADE cuts')
    parser.add_argument('--cadmpeg', help='optional Rust executable')
    args = parser.parse_args()
    print(json.dumps(run(kernel=args.kernel, cadmpeg=args.cadmpeg), indent=2))
