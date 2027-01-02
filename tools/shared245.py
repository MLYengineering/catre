"""H-245. Replay one full face shared by several stored solids in a detached buffer."""
from math import isclose

from tools import impact245 as impact, writer244 as w
from tools.faces215 import need


def plan(index, patch):
    """Refuse extra faces, construction inputs and secondary result contacts."""
    direct, contact = index.isolated(patch)
    faces = [t for t in direct if index.kind[t] == 0x5f]
    volumes = sorted(t for t in direct if index.kind[t] == 0x65)
    groups = sorted(t for t in direct if index.kind[t] == 0x5b)
    need(len(faces) == 1 and len(volumes) > 1, 'shared_face')
    face, = faces
    support, *loops = index.forward[face]
    need(len(loops) == 1 and {t for t in contact if index.kind[t] == 0x2e} == {support}, 'alias')
    need({t for t in contact if index.kind[t] == 0x62 and index.forward[t][-1] == support}
         == set(loops), 'other_trim')
    need(all(len(index.forward[t]) == 1 for t in groups) and
         {index.forward[t][0] for t in groups} == set(volumes), 'volume_groups')
    for t in groups:
        rows = index.results.get(t, [])
        need(len(rows) == 1 and rows[0]['owners']
             and rows[0]['owners'][-1]['kind'] == 'MechanicalPart', 'result_owner')
    return face, loops[0], volumes, groups


def restore(x, adapter, targets):
    """Mask every participating volume first. Overlapping loop writes must agree."""
    face, loop, volumes, groups = targets
    blank = x
    for v in volumes:
        blank = w.r.masked(blank, v)
    out = blank
    shapes, boxes, fields, present = {}, {}, {}, set()
    for v in volumes:
        h = w.r.shape(blank, v, adapter)
        s = h.surfaces[face]
        found = [f for fs in h.solid.shells.values() for f in fs if f.tag == face]
        need(len(found) == 1 and w.r.saved.z.rectangle(h, found[0], s, adapter.b.LINE) == s.domain,
             'full_face')
        loops, group = w.volume_boxes(h, adapter.b)
        need(loop in loops, 'missing_loop')
        for t, raw in loops.items():
            need(fields.setdefault(t, raw) == raw, 'loop_conflict')
        out, tags = w.render(out, v, loops, group, require_box=False)
        present.update(tags)
        boxes[v] = group
        shapes[v] = h
    expected = set()
    for t in groups:
        vs, short, box, terminal = w.roots227.group_data(x, t)
        if box is not None:
            expected.add(t)
        else:
            rec = x.records[t]
            raw = w.roots227.group_payload(x.family, t, vs, short, None, terminal)
            need(x.cgm[rec.payload:rec.end] == raw == out.cgm[rec.payload:rec.end], 'absent_box')
    need(present and present == expected, 'destinations')
    return out, shapes, fields, boxes, present


def orientation(h, face):
    f, = [f for fs in h.solid.shells.values() for f in fs if f.tag == face]
    return f.sign*f.member


def trial(x, volume, patch, adapter, change=None, stress=False):
    """Only CGMGeom in memory. Change defaults to a one mm interior Z move."""
    need(volume in dict(w.r.selected(x, comparison=False)), 'selection')
    targets = plan(impact.Index(x), patch)
    face, loop, volumes, groups = targets
    need(volume in volumes, 'volume')
    original, before, previous, old, present = restore(x, adapter, targets)
    need(original.cgm == x.cgm, 'baseline_mismatch')
    if change is None:
        change = w.motion(before[volume].surfaces[face], w.unpack(old[volume])[5] if stress else None)
    i, j, delta = change
    s = before[volume].surfaces[face]
    need(s.tag == patch, 'patch')
    edited, expected = w.change_pole(x, s, i, j, delta)
    out, after, fields, boxes, again = restore(edited, adapter, targets)
    need(previous.keys() == fields.keys() and present == again and
         all(fields[k] == previous[k] for k in fields if k != loop), 'other_fields')
    changes = []
    for v in volumes:
        point = after[v].surfaces[face].poles[i][j]
        need(point == expected != before[v].surfaces[face].poles[i][j], 'pole_readback')
        change_v = after[v].integrate()['volume']-before[v].integrate()['volume']
        changes.append(change_v*orientation(after[v], face))
    need(all(isclose(c, changes[0], abs_tol=1e-6, rel_tol=1e-8) for c in changes), 'volume_delta')
    repeated, _, _, _, _ = restore(out, adapter, targets)
    need(repeated.cgm == out.cgm, 'repeat')
    stats = dict(volumes=len(volumes), groups=len(groups), absent=len(groups)-len(present),
                 opposite=int(len({orientation(before[v], face) for v in volumes}) > 1),
                 loop_changed=int(previous[loop] != fields[loop]),
                 boxes_changed=sum(boxes[q] != old[q] for q in volumes),
                 stored_changed=sum(w.roots227.group_data(x, t)[2] != w.roots227.group_data(out, t)[2]
                                    for t in present),
                 volume_changes=sum(abs(c) > 1e-6 for c in changes))
    return out.cgm, stats
