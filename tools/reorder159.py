"""Remove a preceding Pocket, edit the second Hole and reinsert the Pocket."""
import argparse
import json
from math import isclose, pi

from catre import editor, generator
from catre.foundation import compact
from catre.position import relationship
from catre.scope import need
from catre.spec_stream import ref
from tools import plate_reference, reader141, repeat158
from tools.mixed55 import Experiment


def bindings(raw, *, count=2, include_limit=False):
    """Recover serials and persistent object IDs along actual operation links."""
    e = Experiment(raw)
    holes = []
    for step in e.chain:
        if step.kind != 'Hole':
            continue
        op = step.operation
        sketch = e.link(op, 'Sketch', 'PRTSketch')
        axis = e.fields(sketch)['_FtrList'][-2:]
        values = [relationship(e.rows[i].data, e.w)['values'][0] for i in axis]
        members = [op, step.result, sketch, step.sketch, e.link(op, 'Diameter', 'LENGTH'),
                   *axis, *values]
        if include_limit:
            limit = e.link(op, 'StartLimit', 'HoleLimit')
            # The through limit has no live Length ID. Its owned depth
            # record only tracks the stock height in the serial roster.
            if 'Length' in e.nodes[limit].refs:
                depth = e.link(limit, 'Length', 'LENGTH')
            else:
                _, details = e.hole(op, step.sketch)
                need(details['length'].get('evidence') == 'roster only', 'missing depth link')
                depth = e.fields(limit)['Length']
            members.extend((limit, depth))
        holes.append(dict(serials=members, ids=[e.key(i)['oid'] for i in members]))
    size = 11 if include_limit else 9
    need(len(holes) == count and len({k for h in holes for k in h['ids']}) == size*count,
         'missing or shared Hole member')
    return holes


def stale(raw, previous=140):
    """Restore a pre-removal serial in the Diameter field. Leave the ID and mesh alone."""
    e = Experiment(raw)
    last = e.chain[-1].operation
    row = e.rows[last]
    current = compact(e.link(last, 'Diameter', 'LENGTH'))
    key = ref(e.w, 'Diameter')
    wrong = compact(previous)
    need(row.data.count(key+current) == 1 and current[:-1] == wrong[:-1]
         and current != wrong, 'expected single-byte control')
    offset = e.base+row.link_end-1-len(row.data)+row.data.index(key+current)+len(key+current)-1
    need(raw[offset] == current[-1], 'serial source byte')
    return raw[:offset]+wrong[-1:]+raw[offset+1:], offset


def reader_control(exe, raw):
    def diameters(d):
        ops = [f['definition']['operation'] for f in d['features']]
        return ['diameter' in op['value']['shape'] for op in ops if op['kind'] == 'hole']

    (original, _, model), findings = reader141._read(exe, raw)
    need(not findings and diameters(original) == [True, True], 'baseline reader')
    results = []
    for serial in (101, 140):
        bad, offset = stale(raw, serial)
        try:
            generator.inspect(bad)
        except ValueError:
            pass
        else:
            raise ValueError('accepted stale serial')
        (design, _, changed), issues = reader141._read(exe, bad)
        results.append(dict(stale=serial, byte=offset, diameters=diameters(design), findings=issues,
                            same_mesh=model['tessellations'] == changed['tessellations']))
    return results


def survey(*, kernel=False, cadmpeg=None):
    """Each edit order starts from the same source. Only source dimensions set expectations."""
    rows, rust, version = [], 0, None
    original, next_id = repeat158.UID, repeat158.NEXT
    bindings_before = bindings_after = faults = None
    for case in repeat158.CASES:
        (w, l, h), pocket, a, b, d, larger = case
        raw, start = repeat158.design(case).build(identity=original)
        pair = generator.inspect(raw)[0].without_pocket()
        bare, removed = pair.build(identity=original)
        need(generator.inspect(bare)[0].insert_pocket(*pocket).build(identity=original)[0] == raw,
             'restoring the Pocket changed the source')
        wide = editor._change(raw, 'hole2.diameter', larger, uid=next_id)[0]
        changed = editor._change(bare, 'hole2.diameter', larger, uid=next_id)[0]
        drop_last = generator.inspect(wide)[0].without_pocket()
        restore = generator.inspect(changed)[0].insert_pocket(*pocket)
        need(drop_last.build(identity=next_id)[0] == changed and restore.build(identity=next_id)[0] == wide,
             'edit order changed document')
        need(editor._change(changed, 'hole2.diameter', d, uid=original)[0] == bare, 'bare reversal')
        preserved = repeat158.preserved(pair._render(next_id), changed,
                                        expected=(113, 124, 125, 126), first_result=67)
        before, after = bindings(raw), bindings(bare)
        need([v['ids'] for v in before] == [v['ids'] for v in after]
             and after == bindings(changed), 'owner or driver changed')
        if not rows:
            bindings_before, bindings_after = before, after
            if cadmpeg:
                faults = reader_control(cadmpeg, changed)
        need((before, after) == (bindings_before, bindings_after), 'inconsistent allocation')
        states = [(raw, start, pocket, d), (bare, removed, None, d),
                  (wide, generator.inspect(wide)[1], pocket, larger),
                  (changed, generator.inspect(changed)[1], None, larger)]
        volumes = []
        for part, report, cut, diameter in states:
            dims = dict(width=w, length=l, height=h, pocket=cut, hole=(*a, d), second=(*b, diameter))
            need(report['design_mm'] == dims and not report['native_edit_verified'], 'recovery')
            volumes.append(report['solid']['volume_mm3'])
            if kernel:
                version = plate_reference.check(report, **dims)['version']
            if cadmpeg:
                picked, problems, _ = repeat158.reader(cadmpeg, part)
                need(picked == [[*a, d, True], [*b, diameter, True]] and not problems,
                     'cadmpeg Hole owner, diameter or location')
                rust += 1
        delta = pi*pocket[0]**2*pocket[1]
        need(all(isclose(volumes[i+1]-volumes[i], delta, abs_tol=1e-6) for i in (0, 2)),
             'wrong added volume')
        rows.append(dict(case=len(rows)+1, volume_mm3=[round(v, 6) for v in volumes], **preserved,
                         restored=True, edit_orders_equal=True))
    return dict(cases=rows, with_pocket=bindings_before, without_pocket=bindings_after,
                ocp=version, cadmpeg_states=rust, controls=faults, native_edit_verified=False)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--kernel', action='store_true', help='check against separate Open CASCADE solids')
    args.add_argument('--cadmpeg', help='cadmpeg executable to check both owners and signed positions')
    print(json.dumps(survey(**vars(args.parse_args())), indent=2))
