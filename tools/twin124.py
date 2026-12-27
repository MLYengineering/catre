"""Score H-096 F1–F8 on a local R21 twin folder. Emit only derived observations."""
import argparse
from collections import Counter
import json
from pathlib import Path

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.lineage import serial_fields
from catre.scope import need
from catre.synchro import State
from tools import (audit84, audit103, diff_k59, floors109, identity117, metadata92,
                   profile98, rebuild92, renewal87, returned, revisions85, state102, twin96)
from tools.mixed55 import Experiment


def initial(first, reference):
    """The original prediction required both comparisons to be empty."""
    diff = diff_k59.compare(reference, first)
    paths = returned.comparison(first, reference)
    equal = all(row['same_ordered_geometry'] and not row['changed_dependencies']
                for row in paths.values())
    different = {key: len(rows) for key, rows in diff['differences'].items()}
    codes = [d['Pocket']['observed']['ConstraintDYS.1']['numeric_code']
             for d in (diff['generated'], diff['control'])]
    return dict(holds=equal and not any(different.values()) and not diff['incomplete'],
                ordered_geometry_and_dependencies_equal=equal, changed_link_entries=different,
                numeric_codes=codes)


def camera(raw):
    containers, _ = profile98.catalog(raw)
    return sum(c['type'] == 'CameraStartupContainer' for c in containers) == 1


def order(raw):
    e = Experiment(raw)
    pairs, _ = indexed(e.rows[3].data, e.w, '_FtrList')
    roster = [i for i, _ in pairs]
    headers = revisions85.headers(e)
    need(len(roster) == len(set(roster)) and all(headers[i] == oid for i, oid in pairs),
         'direct member IDs')
    mode = audit84.members(audit84.vectors(read_regions(raw)[30].payload))
    need(roster and mode and e.rows[3].kind in ('HybridBody', 'MechanicalTool'), 'body layout')
    return dict(holds=roster == mode, body=e.rows[3].kind, direct_members=len(roster),
                mode_members=len(mode), projected_order=[i for i in mode if i in roster] == roster)


def resave(first, second):
    a, b = map(read_regions, (first, second))
    times = [rebuild92.decode_time(r[2].times[:8])//1000-11644473600 for r in (a, b)]
    expected = metadata92.resave(a, *times)
    same = sorted(i for i, data in expected.items() if b[i].payload == data)
    spec = audit103.compare(first, second)
    cgm, history = (a[i].payload == b[i].payload for i in (20, 23))
    return dict(holds=len(same) == 5 and not spec and cgm and history,
                matched_save_regions=same, normalized_records_changed=len(spec),
                cgm_equal=cgm, history_equal=history)


def renewal(before, after):
    """Compare both channels without assuming that sketch body tags are stable."""
    a, b = map(Experiment, (before, after))
    need([s.kind for s in a.chain] == ['Pad', 'Pocket'] and
         [(s.kind, s.operation, s.result, s.sketch) for s in a.chain] ==
         [(s.kind, s.operation, s.result, s.sketch) for s in b.chain], 'different chain')
    old, new = map(revisions85.headers, (a, b))
    left, right = map(renewal87.tags, (before, after))
    out = {}
    for step in a.chain:
        pair = step.operation, step.result
        out[step.kind] = dict(ids=[old[i] != new[i] for i in pair],
                              body_tags=[left[i] != right[i] for i in pair],
                              sketch_tag_changed=left[step.sketch] != right[step.sketch])
    return out


def cut(raw):
    result, = floors109.inspect(raw)
    (x, y, radius), = result['circles']
    levels = [[loop['z'] for plane in result[key] for loop in plane['loops']]
              for key in ('entry', 'floor')]
    need([x, y] == [0, 0] and levels == [[0], [10]], 'unexpected cut')
    return radius


def pending(resaved, changed):
    links = returned.links(changed, resaved, returned.TARGETS['pending'])
    radius = cut(changed)
    moved = renewal(resaved, changed)
    stable = all(not any(item[key]) for item in moved.values() for key in ('ids', 'body_tags'))
    states = [State(e.s, e.rows, e.w) for e in map(Experiment, (resaved, changed))]
    markers, flags = state102.observed(*states)
    references = sum((i, f.name) in markers and f.reference
                     for i, fields in states[0].fields.items() for f in fields)
    return dict(holds=links['dimension_mm'] == 18 and radius == 15 and stable and references > 0,
                dimension_mm=links['dimension_mm'], cut_radius_mm=radius, changes=moved,
                reference_markers_changed=references, flags_changed=len(flags),
                strict_binding=links['length_binding_agrees'],
                retained_operands_and_spread=returned.pending_length_matches_resave(resaved, changed))


def update(changed, updated):
    moved = renewal(changed, updated)
    ok = all(row[key] == [kind == 'Pocket']*2
             for kind, row in moved.items() for key in ('ids', 'body_tags'))
    # F6 concerns only renewal. Check the actual rebuilt cut independently.
    radius = cut(updated)
    return dict(holds=ok, changes=moved, cut_radius_mm=radius, updated_cut_matches=radius == 18)


def stage(raw):
    _, sk = returned.sketches(raw)
    circle, = sk['circles']
    e = Experiment(raw)
    fields = serial_fields(e.rows[sk['ea']], e.w)
    solver = State(e.s, e.rows, e.w)
    need(sk['solver'] not in solver.opaque, 'unknown solver list')
    constraints = solver.links[sk['solver']].get('Constraints', [])
    need(constraints == [row['ea'] for row in sk['constraints']], 'solver membership')
    need(all(r['type'] == 44 and r['targets'] == [circle['ea']] for r in sk['constraints']),
         'circle target')
    return dict(center=circle['center'] == sk['axes'][0] if circle['center'] is not None else None,
                current_axis=fields.get('CurrentAxis') == fields['AbsoluteAxis']
                if 'CurrentAxis' in fields else None,
                constraints=[c['type'] for c in sk['constraints']],
                dimensions=[d['mm'] for d in sk['dimensions']], records=len(e.rows))


def binding_steps(free, radius, centre):
    a, b, c = map(stage, (free, radius, centre))
    x, y = returned.comparison(radius, free), returned.comparison(centre, radius)
    counts = [Counter(r.kind for r in Experiment(raw).rows.values()) for raw in (free, radius, centre)]
    expected = Counter(ConstraintDYS=1, LENGTH=1, CstAttr_Dimension=1, CstAttr_DimensionAxis=1)
    added = counts[1]-counts[0] == expected and not counts[0]-counts[1]
    shapes = all(r['same_ordered_geometry'] for d in (x, y) for r in d.values())
    bound = (a['constraints'] == [] and b['constraints'] == c['constraints'] == [44] and
             b['dimensions'] == c['dimensions'] == [15] and b['center'] is None and
             c['center'] is True and counts[1] == counts[2] and
             y['circle']['changed_dependencies'] == ['centers'])
    # sketch95 compares a selected projection. Check additional links that
    # appear on the sketch itself when the circle acquires a Center.
    def fields(raw):
        book = Experiment(raw)
        sketch = book.chain[-1].sketch
        return serial_fields(book.rows[sketch], book.w)

    before, after = fields(radius), fields(centre)
    return dict(holds=shapes and added and bound and before == after,
                sketch_links_unchanged=before == after,
                ordered_geometry_equal=shapes, four_expected_additions=added,
                radius_then_center=bound, stages=[a, b, c])


def audit(folder):
    """Fixed names only. Missing or unsupported inputs never count as a pass."""
    reference = (twin96.NATIVE/'K5_11.CATPart').read_bytes()
    parts = {}
    for name, state in returned.TWIN.items():
        data = None if folder.is_symlink() else returned.read(folder/name, twin96.LIMIT)
        try:
            if isinstance(data, bytes) and read_regions(data)[16].payload[83:88] == b'V5R21':
                parts[state] = data
                continue
        except returned.ERRORS:
            pass
        parts[state] = None

    def check(test, *names):
        if not all(isinstance(parts[name], bytes) for name in names):
            return dict(holds=None)
        try:
            return test(*(parts[name] for name in names))
        except returned.ERRORS:
            return dict(holds=None)

    def unbound(raw):
        f = stage(raw)
        return dict(holds=f['center'] is None and not f['constraints'] and not f['dimensions'])

    predictions = dict(
        F1=check(lambda raw: initial(raw, reference), 'first'),
        F2=check(lambda raw: dict(holds=camera(raw)), 'first'),
        F3=check(order, 'first'), F4=check(resave, 'first', 'resave'),
        F5=check(pending, 'resave', 'pending'), F6=check(update, 'pending', 'updated'),
        F7=check(unbound, 'stage_free'), F8=check(binding_steps, *twin96.STAGES))

    def identity(raw):
        ops = identity117.inspect(raw)
        need([r['kind'] for r in ops] == ['Pad', 'Pocket'], 'operation set')
        return dict(copies=[len(r['ids']) for r in ops],
                    agreeing=sum(len(set(r['ids'].values())) == 1 and
                                 r['ids'].get('member') not in identity117.MISSING for r in ops),
                    picks=sum(r['sketch_pick'] is not None for r in ops))

    return dict(predictions=predictions, sketch_ids={s: check(identity, s) for s in parts},
                native_edit_verified=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path, help='local step1_twin folder')
    result = audit(cli.parse_args().folder)
    print(json.dumps(result, indent=2, allow_nan=False))
    observations = [*result['predictions'].values(), *result['sketch_ids'].values()]
    raise SystemExit(2 if any(row.get('holds', True) is None for row in observations) else 0)
