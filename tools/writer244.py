"""H-244. Write spline loop and group boxes in a detached CGMGeom buffer only."""
import argparse
from collections import Counter, defaultdict
from copy import copy
import json
from pathlib import Path
import struct

from tools import rebound243 as r, roots227, window244 as w
from tools.faces215 import Open, dev209, need


def unpack(raw):
    return struct.unpack('<6f', raw)


def checked(candidate, measured):
    """The spectral tail is empirical. Check the packed limits against the geometric enclosure."""
    raw = w.pack(candidate)
    need(w.lim.combine((unpack(raw), measured)) == unpack(raw), 'underbound')
    return raw


def volume_boxes(h, g, stats=None):
    """No record bytes, target fields or destination metadata enter the prediction."""
    loops, estimates, measured, planes = {}, [], [], []
    for fs in h.solid.shells.values():
        for face in fs:
            s = h.surfaces[face.tag]
            if s.kind == g.PLANE:
                planes.append(r.saved.plane(h, face, s, g, True, True))
                measured.append(r.end_extent(h, face, s, g))
                continue
            need(s.kind == 0x34, 'carrier')
            d = r.saved.z.rectangle(h, face, s, g.LINE)
            tag = face.loops[0].tag
            need(tag not in loops, 'repeat_loop')
            extent = w.lim.measure(s, d)
            estimate = w.estimate(s, d)
            loops[tag] = checked(estimate, extent.outer)
            measured.append(extent.outer)
            estimates.append(estimate)
            if stats is not None:
                for key, options in [('no_tail', dict(double_tail=False)), ('elevated', dict(reduce=False)),
                                     ('early', dict(rate=.0015)), ('late', dict(rate=.0005))]:
                    alt = w.pack(w.estimate(s, d, **options))
                    stats[key+'_changed'] += sum(alt[i:i+4] != loops[tag][i:i+4] for i in range(0, 24, 4))
    need(loops and len(planes) == 2, 'ends')
    return loops, checked(w.lim.combine(estimates+planes), w.lim.combine(measured))


def render(x, volume, loops, group, *, require_box=True):
    """Replace only the selected 24-byte fields. Preserve all absent boxes."""
    buf = bytearray(x.cgm)
    for tag, raw in loops.items():
        r.saved.patch_box(x, tag)  # validate the original framing
        end = x.records[tag].end
        need(len(raw) == 24, 'size')
        buf[end-24:end] = raw
    groups = []
    for tag, record in x.records.items():
        if record.kind != 0x5b or volume not in r.o.children(x, tag):
            continue
        vs, short, old, tail = roots227.group_data(x, tag)
        need(vs == (volume,), 'shared_group')
        if old is None:
            continue
        new = roots227.group_payload(x.family, tag, vs, short, unpack(group), tail)
        start, end = record.payload, record.end
        at = len(new)-len(tail)-24
        need(len(new) == end-start and buf[start:start+at] == new[:at]
             and buf[start+at+24:end] == new[at+24:], 'group_framing')
        buf[start:end] = new
        groups.append(tag)
    need((groups or not require_box) and len(buf) == len(x.cgm), 'destination')
    out = copy(x)
    out.cgm = bytes(buf)
    for tag, raw in loops.items():
        need(r.saved.patch_box(out, tag) == unpack(raw), 'loop_readback')
    for tag in groups:
        need(roots227.group_data(out, tag)[2] == unpack(group), 'group_readback')
    return out, groups


def baseline(x, volume, adapter, stats=None):
    """Restore a zeroed copy and require the complete logical stream to match."""
    blank = r.masked(x, volume)
    h = r.shape(blank, volume, adapter)
    loops, group = volume_boxes(h, adapter.b, stats)
    out, tags = render(blank, volume, loops, group)
    need(out.cgm == x.cgm, 'baseline_mismatch')
    if stats is not None:
        stats.update(volumes=1, loops=len(loops), boxed_groups=len(tags),
                     fields=6*(len(loops)+1), restored_bytes=24*(len(loops)+len(tags)))
    return h, loops, group, out.cgm


def change_pole(x, s, i, j, delta):
    """Fixed-width Cartesian pole edit. Only full-domain faces are eligible in trial()."""
    from tools import freeform216
    need(len(delta) == 3 and 0 < i < len(s.poles)-1 and 0 < j < len(s.poles[0])-1, 'interior')
    record = x.records[s.tag]
    data = x.cgm[record.payload:record.end]
    if x.family == 'compact':
        _, _, _, at, _, _ = freeform216.axis(data, 0)
        _, _, _, at, wide, _ = freeform216.axis(data, at)
    else:
        from tools import older233
        need(data[:1] == b'\x80', 'prefix')
        *_, at, _ = older233.axis(data, 1)
        *_, at, wide = older233.axis(data, at)
    pos = at+(2 if wide else 1)+24*(i*len(s.poles[0])+j)
    xyz = struct.unpack_from('<3d', data, pos)
    p = s.poles[i][j]
    need(tuple(y*p[3] for y in xyz) == p[:3], 'pole_offset')
    updated = tuple(a+b for a, b in zip(xyz, delta))
    need(all(abs(v) < 1e7 for v in updated) and updated != xyz, 'pole_value')
    out = copy(x)
    start = record.payload+pos
    out.cgm = x.cgm[:start]+struct.pack('<3d', *updated)+x.cgm[start+24:]
    return out, (*(a*p[3] for a in updated), p[3])


def direct_owners(x, adapter):
    """Cover every class 65 solid, including results outside the preface."""
    book = r.geometry_book(x, adapter)
    faces, volumes = defaultdict(set), defaultdict(set)
    for tag, record in x.records.items():
        if record.kind == 0x65:
            for region in r.o.children(x, tag):
                for shell in r.o.children(x, region):
                    for face in r.o.children(x, shell):
                        volumes[face].add(tag)
        elif record.kind == 0x5f:
            support = r.o.children(x, tag)[0]
            seen = set()
            while x.records[support].kind == 0x2e:
                need(support not in seen, 'alias_cycle')
                seen.add(support)
                support = adapter.b.refs(book.get(support), 1)[0][0]
            if x.records[support].kind == 0x34:
                faces[support].add(tag)
    return faces, volumes


def sharing(owners, volume, face, patch):
    faces, volumes = owners
    need(face in faces[patch] and volume in volumes[face], 'owner')
    related = set().union(*(volumes[f] for f in faces[patch]))
    return len(faces[patch]) > 1, len(related) > 1


def trial(x, volume, adapter, change=None, stats=None):
    """Return a detached logical stream. No container, display, feature update or native save."""
    need(volume in dict(r.selected(x, comparison=False)), 'selection')
    base = baseline(x, volume, adapter, stats)
    if change is None:
        return base[3]
    return _edit(x, volume, adapter, base, change, stats, direct_owners(x, adapter))


def _edit(x, volume, adapter, base, change, stats, owners, *, measure_only=False):
    h, original, old_group, _ = base
    tag, i, j, delta = change
    need(tag in original, 'loop')
    face, = [f for fs in h.solid.shells.values() for f in fs if f.loops[0].tag == tag]
    s = h.surfaces[face.tag]
    need(r.saved.z.rectangle(h, face, s, adapter.b.LINE) == s.domain, 'clipped_change')
    need(sum(a.tag == s.tag for a in h.surfaces.values()) == 1, 'shared_patch')
    shared = any(sharing(owners, volume, face.tag, s.tag))
    if not measure_only:
        need(not shared, 'shared_owner')
        from tools.impact245 import Index
        Index(x).isolated(s.tag)
    edited, expected = change_pole(r.masked(x, volume), s, i, j, delta)
    changed = r.shape(edited, volume, adapter)
    need(changed.surfaces[face.tag].poles[i][j] == expected != s.poles[i][j], 'pole_readback')
    loops, group = volume_boxes(changed, adapter.b)
    need(loops.keys() == original.keys() and all(loops[k] == original[k] for k in loops if k != tag),
         'other_loop')
    out, _ = render(edited, volume, loops, group)
    # Rebuild from the new stream and require the same patch and group bytes again.
    _, again, repeat, _ = baseline(out, volume, adapter)
    need(again == loops and repeat == group, 'repeat')
    if stats is not None:
        stats.update(pole_trials=1, changed_loops=int(loops[tag] != original[tag]),
                     changed_volumes=int(group != old_group))
        stats['eligible_after_ownership_check'] += int(not shared)
    if not measure_only:
        return out.cgm


def motion(s, high=None):
    """Move a central interior pole by one mm, or raise the midpoint above high."""
    a, b, c, d = s.domain
    u, v = (a+b)/2, (c+d)/2
    i, j = (start+values.index(max(values)) for start, values, _ in
            (s.basis(flat, degree, t) for flat, degree, t in zip(s.flat, s.degree, (u, v))))
    dz = 1.
    if high is not None:
        before = s.at(u, v)[2]
        response = r.move(s, i, j, (0, 0, 1)).at(u, v)[2]-before
        need(response > 0, 'response')
        dz = (high+1-before)/response
    return i, j, (0., 0., dz)


def stimulus(h, g, high):
    """Raise a full patch midpoint above the modeled group. Sensitivity test only."""
    for fs in h.solid.shells.values():
        for face in fs:
            s = h.surfaces[face.tag]
            if s.kind != 0x34 or r.saved.z.rectangle(h, face, s, g.LINE) != s.domain:
                continue
            return face.loops[0].tag, *motion(s, high)


def survey(inputs, adapter):
    counts = Counter()
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if r.o.f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            x = r.o.Document(raw)
            rows = list(r.selected(x))
            if rows:
                counts['files'] += 1
                owners = direct_owners(x, adapter)
                counts['scanned_volumes'] += sum(rec.kind == 0x65 for rec in x.records.values())
            for v, _ in rows:
                base = baseline(x, v, adapter, counts)
                change = stimulus(base[0], adapter.b, unpack(base[2])[5])
                h = base[0]
                for fs in h.solid.shells.values():
                    for face in fs:
                        s = h.surfaces[face.tag]
                        if s.kind != 0x34:
                            continue
                        more, other = sharing(owners, v, face.tag, s.tag)
                        counts['another_face'] += more
                        counts['another_volume'] += other
                        if change and change[0] == face.loops[0].tag:
                            counts['shared_targets'] += more or other
                if change is None:
                    counts['clipped_only'] += 1
                    continue
                for name, move in [('one_mm', (*change[:3], (0, 0, 1.))), ('stress', change)]:
                    result = Counter()
                    try:
                        _edit(x, v, adapter, base, move, result, owners, measure_only=True)
                    except Open as exc:
                        if str(exc) != 'shape':
                            raise
                        result['shape_refused'] += 1
                    counts.update({name+'_'+k: n for k, n in result.items()})
    return dict(hypothesis='H-244', counts=counts, selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('trial')
    part.add_argument('part', type=Path)
    part.add_argument('volume', type=int)
    part.add_argument('--move', nargs=6, metavar=('LOOP', 'I', 'J', 'DX', 'DY', 'DZ'))
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    args = parser.parse_args()
    from tools import older233
    if args.command == 'survey':
        result = survey(dev209.selection(args.manifest, *args.directories), older233)
    else:
        x = r.o.Document(args.part.read_bytes())
        change = None
        if args.move:
            t, i, j, *delta = args.move
            change = (int(t), int(i), int(j), tuple(map(float, delta)))
        result = Counter()
        out = trial(x, args.volume, older233, change, result)
        result['changed_bytes'] = sum(a != b for a, b in zip(x.cgm, out, strict=True))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
