"""H-227. Encode two isolated first-Solid records in memory. Never insert them into a part."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import json
from math import isfinite
from pathlib import Path
import struct

from catre.cgm_pad import scalar
from tools import solid219 as s
from tools.faces215 import Open, Part, cgm_check, dev209, journal210, need, release


@dataclass(frozen=True)
class Feature:
    version: int
    key: int
    members: tuple
    has_inputs: bool
    family: str
    flags: int
    volumes: tuple
    short_count: bool


@dataclass(frozen=True)
class Destination:
    serial: int
    group: int
    previous: int  # preceding allocation tag, compact only
    shown: int
    stamp: tuple
    box: tuple | None
    terminal: bytes


def absolute(n):
    """Inverse of H-210's positional token, limited to three value bytes."""
    need(0 <= n < 1 << 24, 'absolute_range')
    if n < 128:
        return bytes([128+n])
    digits = n.to_bytes(3, 'little')
    return bytes([sum(8 << i for i, d in enumerate(digits) if d)]) + bytes(d for d in digits if d)


def reference(group, volume, family):
    need(volume != group and volume > 0, 'volume')
    if family != 'compact':
        return absolute(volume)
    return scalar(volume-group-1, True) if volume > group else scalar(group-volume)


def group_payload(family, group, volumes, short_count, box, terminal):
    """Fixed group contents shared by the H-227 encoder and H-244 replay."""
    m = len(volumes)
    need(1 <= m <= 3 and len(set(volumes)) == m, 'volumes')
    payload = absolute(m) + b''.join(reference(group, t, family) for t in volumes)
    payload += scalar(m) if short_count else struct.pack('<I', m)
    payload += bytes([box is not None])
    if box is not None:
        need(len(box) == 6 and all(isfinite(x) for x in box)
             and all(x <= y for x, y in zip(box[::2], box[1::2])), 'bounds')
        payload += struct.pack('<6f', *box)
    need(len(terminal) in ((1, 2) if short_count else (2,)), 'terminal')
    payload += terminal
    return payload


def encode(f, d):
    """No target record, member list, result key or references are supplied by the Solid."""
    v, n = f.version, len(f.members)
    need(v in (10, 11, 12, 13) and f.family in s.CHAINS, 'format')
    need(0 < n <= 65535 and 0 < f.key < 2**32-n-1, 'member_count')
    need(f.members == tuple(range(f.key+1, f.key+1+n)), 'member_run')
    need(d.shown in (0, 1) and 0 < d.serial < 2**32 and 0 < d.group < 2**32, 'destination')
    need(len(d.stamp) == 2 and all(0 <= t < 2**32 for t in d.stamp), 'stamp')
    body = struct.pack('<BIIHIB', 0, *d.stamp, 4, d.serial, d.shown)
    body += struct.pack('<H' if v == 10 else '<I', n) + struct.pack(f'<{n}I', *f.members)
    body += struct.pack('<HHHI', 0, 1, 4, d.group)
    if v >= 12:
        body += struct.pack('<HI', 1, f.key) if f.has_inputs else b'\0\0'
    if v == 13:
        body += bytes(4)
    row = struct.pack('<HII', 2, f.key+n+1, len(body)) + body

    payload = group_payload(f.family, d.group, f.volumes, f.short_count, d.box, d.terminal)
    if f.family == 'E5':
        need(f.flags in (0x13, 0x53), 'flags')
        header = struct.pack('<BBBHII', 0xe5, 13, f.flags, 0x1f4, len(payload), d.group)
    else:
        need(f.flags == 0x13, 'flags')
        if f.family == 'AB':
            tag = struct.pack('<I', d.group)
        else:
            need(0 < d.previous < d.group, 'previous')
            tag = scalar(d.group-d.previous)
        header = bytes([0xb1+len(tag), f.flags, 0x5b, len(payload)]) + tag
    return row, header+payload


def report_rows(report):
    """H-215 already checked the complete report. Retain the original row spans for comparison."""
    at = 11
    rows = {}
    for _ in range(journal210.word(report, 7)):
        kind, key, size = struct.unpack_from('<HII', report, at)
        end = at+10+size
        need(kind == 2 and key not in rows and size >= 16 and end <= len(report), 'row')
        rows[key] = report[at:end]
        at = end
    return rows


def group_data(x, tag):
    rec = x.records[tag]
    data = x.cgm[rec.payload:rec.end]
    m, pos = journal210.token(data, 0)
    need(1 <= m <= 3, 'volume_count')
    if x.family == 'compact':
        volumes, tail = cgm_check.decode_targets(tag, data[pos:], m)
    else:
        volumes = []
        for _ in range(m):
            t, pos = journal210.token(data, pos)
            volumes.append(t)
        tail = data[pos:]
    short = tail.startswith(scalar(m))
    need(short or tail.startswith(struct.pack('<I', m)), 'count_copy')
    at = 1 if short else 4
    need(at < len(tail) and tail[at] in (0, 1), 'box_flag')
    box = struct.unpack_from('<6f', tail, at+1) if tail[at] else None
    terminal = tail[at+1+24*tail[at]:]
    return tuple(volumes), short, box, terminal


def planar_box(cgm, volumes, geo, padding=.1):
    """Use only the feature's volume tags. A curved edge can extend beyond its vertices."""
    book = geo.walk(cgm)
    points = []
    for tag in volumes:
        h = geo.shape(book, geo.solid(book, tag))
        need(all(f.kind == geo.PLANE for f in h.surfaces.values()) and
             all(c.kind == geo.LINE for c in h.curves.values()), 'curved')
        need(not geo.check(h, book), 'shape_check')
        points.extend(h.places.values())
    need(points, 'no_vertices')
    return tuple(n for axis in zip(*points) for n in (min(axis)-padding, max(axis)+padding))


def compare(x, rows, i, geo=None):
    p = x.part
    serial = p.link(i, 'ResultOUT')
    need(p.kind(i) in s.KINDS and p.link(i, 'ResultIN') is None
         and p.kind(serial) == 'Solid', 'not_first')
    a = x.stage(i)
    key, tag = a['result'], a['group']
    src = x.past['results'][key]
    members = tuple(src['cells'])
    predicted = key+1+len(members)
    if not p.results_of.get(serial):
        need(all(r['entity'] != serial for r in x.past['results'].values()), 'serial_index')
        return dict(missing=True, occupied=predicted in rows or predicted in x.past['cells'])

    b = x.output(i)
    need(b['group'] != tag and s.signature(a) == s.signature(b), 'different_topology')
    group = b['group']
    first, target = x.records[tag], x.records[group]
    volumes, short, box, terminal = group_data(x, tag)
    source = Feature(x.past['version'], key, members, bool(src['sources']), x.family,
                     x.cgm[first.start+(2 if x.family == 'E5' else 1)], volumes, short)
    previous = 0
    if x.family == 'compact':
        previous, = [k for k, r in x.records.items() if r.end == target.start]
    actual = rows[b['result']]
    record = x.cgm[target.start:target.end]
    stamp = struct.unpack_from('<II', rows[key], 11)
    baseline = Destination(serial, group, previous, actual[25], stamp, box, terminal)
    row0, group0 = encode(source, baseline)

    # Conditional replay. Read only the explicitly reported metadata from the target.
    _, _, dest_box, dest_terminal = group_data(x, group)
    dest_stamp = struct.unpack_from('<II', actual, 11)
    dest = replace(baseline, stamp=dest_stamp, terminal=dest_terminal,
                   box=None if dest_box is None else box if box is not None else dest_box)
    row, encoded = encode(source, dest)
    cross = {}
    if geo and x.family == 'compact' and box is None and dest_box is not None:
        try:
            measured = planar_box(x.cgm, volumes, geo)
        except geo.Open:
            cross['geometry_open'] = True
        except Open as exc:
            cross[str(exc)] = True
        else:
            cross['measured'] = True
            cross['measured_exact'] = encode(source, replace(dest, box=measured)) == (actual, record)
            tighter = tuple(v+(.09 if j % 2 == 0 else -.09) for j, v in enumerate(measured))
            cross['tighter_exact'] = encode(source, replace(dest, box=tighter)) == (actual, record)
    return dict(missing=False, row_from_feature=row0 == actual, group_from_feature=group0 == record,
                both_from_feature=(row0, group0) == (actual, record),
                same_second=stamp[0] == dest_stamp[0], same_terminal=terminal == dest_terminal,
                source_box=box is not None, target_box=dest_box is not None,
                supplied_box=dest_box is not None and box is None,
                shared_box=box is not None and dest_box is not None and box == dest_box,
                short_count=short, multi_volume=len(volumes) > 1, inputs=source.has_inputs,
                next_key=predicted == b['result'], row_exact=row == actual,
                group_exact=encoded == record, both_exact=(row, encoded) == (actual, record),
                row_bytes=len(actual), group_bytes=len(record), **cross)


def survey(inputs, geo=None):
    totals = Counter()
    groups = defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            totals['selected'] += 1
            if release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                totals['outside'] += 1
                continue
            try:
                x = Part(raw)
            except (ValueError, KeyError, IndexError, struct.error):
                totals['unsupported'] += 1
                continue
            totals['read'] += 1
            p = x.part
            first = [i for i in p.rows if p.kind(i) in s.KINDS and p.link(i, 'ResultIN') is None
                     and p.kind(p.link(i, 'ResultOUT')) == 'Solid']
            if first:
                totals['files_with_first'] += 1
                rows = report_rows(dev209.stream(raw, 'CATMFBRP'))
            for i in first:
                result = compare(x, rows, i, geo)
                for label in ('all', p.kind(i), x.family, x.release):
                    groups[label]['features'] += 1
                    groups[label].update(result)
    return dict(hypothesis='H-227', files=totals, groups=groups,
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    inspect = commands.add_parser('inspect')
    inspect.add_argument('serial', type=int)
    inspect.add_argument('part', type=Path)
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    batch.add_argument('--geometry', action='store_true', help='also check compact boxes with H-206')
    args = parser.parse_args()
    if args.command == 'inspect':
        raw = args.part.read_bytes()
        result = compare(Part(raw), report_rows(dev209.stream(raw, 'CATMFBRP')), args.serial)
    else:
        geo = None
        if args.geometry:
            from tools import brep206 as geo
        result = survey(dev209.selection(args.manifest, *args.directories), geo)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
