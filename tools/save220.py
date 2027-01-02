"""Offline save and regeneration observations. Never start CATIA or write a part."""
import argparse
from collections import Counter
import json
from math import isclose, isfinite
from pathlib import Path
import struct

from tools import solid219 as s
from tools.faces215 import Part, cgm_check, dev209, journal210, need, profile98

ROOT = Path(__file__).resolve().parents[1]
STREAMS = ('CATPrtCont', 'CATMFBRP', 'CGMGeom', 'CATCGRCont')


def dot(a, b):
    return sum(u*v for u, v in zip(a, b))


def plane(data, family):
    """Origin and normal of a directly referenced plane in model millimetres."""
    old = family in ('E5', 'AB')
    need(old or family == 'compact', 'plane_family')
    if old:
        need(data[:1] == b'\x80', 'plane_prefix')
        data = data[1:]
    need(len(data) >= 25, 'plane_header')
    origin = struct.unpack_from('<3d', data)
    if family == 'AB':
        need(len(data) == 120, 'unmasked_size')
        mask, pos = 0, 24
    else:
        mask, pos = data[24], 25
    components = []
    for bit in range(6):
        if mask & (1 << bit):
            components.append(0.)
        else:
            need(pos+8 <= len(data), 'plane_axis')
            components.append(struct.unpack_from('<d', data, pos)[0])
            pos += 8
    if old:
        need(mask >> 6 == 0 and len(data) == pos+48 and
             struct.unpack_from('<2d', data, pos) == (1., 1.), 'plane_tail')
    else:
        need((mask >> 6, len(data)-pos) in ((3, 0), (1, 32)), 'plane_tail')
    u, v = components[:3], components[3:]
    need(all(map(isfinite, [*origin, *components])) and abs(dot(u, v)) < 1e-9 and
         abs(dot(u, u)-1) < 1e-9 and abs(dot(v, v)-1) < 1e-9, 'plane_frame')
    normal = tuple(u[i-2]*v[i-1]-v[i-2]*u[i-1] for i in range(3))
    return origin, normal


def cap(x, face):
    tag = face['path'][-1]
    record = x.records[tag]
    data = x.cgm[record.payload:record.end]
    count, at = journal210.token(data, 0)
    need(0 < count <= len(data)-at, 'face_refs')
    if x.family == 'compact':
        refs, _ = cgm_check.decode_targets(tag, data[at:], count)
        support = refs[0]
    else:
        support, _ = journal210.token(data, at)
    carrier = x.records.get(support)
    need(carrier and carrier.kind == (0xc8 if x.family == 'E5' else 0x27), 'cap_carrier')
    return plane(x.cgm[carrier.payload:carrier.end], x.family)


def thickness(x, tool):
    caps = {}
    for f in tool['faces']:
        key = x.past['cells'][f['cell']]['key']
        if key in ('1', '2'):
            need(key not in caps, 'ambiguous_cap')
            caps[key] = cap(x, f)
    need(len(caps) == 2, 'missing_cap')
    (a, u), (b, v) = caps['1'], caps['2']
    need(abs(abs(dot(u, v))-1) < 1e-9, 'nonparallel')
    span = abs(dot([j-i for i, j in zip(a, b)], u))
    need(isfinite(span) and span > 0, 'cap_spacing')
    return span


def near(a, b):
    return isclose(a, b, rel_tol=1e-10, abs_tol=1e-6)


def dimensions(spec, p, pad):
    """E8 in the second length contributes zero only in the tested straight Pad form."""
    need(p.limit_types(pad) == (0, 0), 'limit_types')
    rows = []
    for side in ('EndLimit', 'StartLimit'):
        limit = p.link(pad, side)
        length = p.link(limit, 'Length')
        need(p.kind(limit) == 'Limit' and p.kind(length) == 'LENGTH' and
             p.rows[limit][1]['owner'] == pad and p.rows[length][1]['owner'] == limit, 'limit_path')
        obj = p.rows[length][0]
        need(obj['value_type'] == 0x96 and obj['magnitude'] == 'LENGTH', 'limit_value')
        at = obj['value_at']
        if spec[at] == 0xe6:
            value = struct.unpack_from('<d', spec, at+1)[0]
            need(value == obj['value'] and isfinite(value), 'length')
        else:
            need(side == 'StartLimit' and spec[at] == 0xe8 and obj['value'] is None, 'length_tag')
            value = 0.
        rows.append((limit, length, p.link(length, 'Valby') is not None, value))
    return rows


class Snapshot:
    def __init__(self, raw, pad, part=None):
        x = Part(raw) if part is None else part
        p = x.part
        need(p.kind(pad) == 'Pad', 'not_pad')
        self.streams = {kind: dev209.stream(raw, kind) for kind in STREAMS[:3]}
        display = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == STREAMS[3]]
        if len(display) == 1:
            self.streams[STREAMS[3]] = display[0]
        history = s.unbuilt193.history(self.streams['CATMFBRP'])
        obs = s.examine(x, pad, s.index(x), history)
        if obs['missing']:
            need(obs['candidate'], 'unverified_single_group')
        else:
            need(obs['distinct'] and obs['same_below'], 'different_solid')
        self.separate = not obs['missing']
        self.release = x.release
        self.tool = x.stage(pad)
        self.solid = x.output(pad) if self.separate else None
        solid = p.link(pad, 'ResultOUT')
        self.span = thickness(x, self.tool)
        lengths = dimensions(self.streams['CATPrtCont'], p, pad)
        self.limits = tuple(r[3] for r in lengths)
        self.driven = tuple(r[2] for r in lengths)
        related = [pad, solid, p.rows[pad][1]['owner'], p.link(pad, 'Profile'), p.sketch_of(pad)]
        related.extend(n for r in lengths for n in r[:2])
        self.keys = tuple((j, p.kind(j), p.rows[j][0]['role']) for j in related)
        self.sketch = {j: (p.kind(j), p.value(j, 'DataBloc')) for j in p.owned[p.sketch_of(pad)]
                       if p.kind(j).startswith('2D') and p.value(j, 'DataBloc') is not None}
        self.marked = any(p.rows[j][0]['flag'] & 4 or
                          any(f['name'] == '__UpdateError' for f in p.rows[j][0]['fields'])
                          for j in (pad, solid))
        link = [f for f in p.rows[pad][0]['fields'] if f['name'] == 'ResultOUT']
        self.link_ok = (len(link) == 1 and link[0]['marker'] == 0xd8 and link[0]['type'] == 0x17
                        and link[0]['operand'] == p.rows[solid][0]['ident'] != 0
                        and p.rows[solid][1]['owner'] == pad)
        self.current = self.link_ok and not self.marked and near(sum(self.limits), self.span)

    def report(self):
        return dict(release=self.release, separate_solid=self.separate, lengths_mm=self.limits,
                    driven=self.driven, cap_spacing_mm=self.span, pad_or_solid_marked=self.marked,
                    output_link_checked=self.link_ok,
                    length_sum_matches_spacing=near(sum(self.limits), self.span),
                    pad_faces=len(self.tool['faces']))


def locate(raw):
    """List local Pad serials for review, without parts, paths or names in the survey."""
    x = Part(raw)
    p = x.part
    entries = []
    for pad in p.rows:
        if p.kind(pad) != 'Pad' or p.link(pad, 'ResultIN') is not None:
            continue
        solid = p.link(pad, 'ResultOUT')
        if p.kind(solid) != 'Solid' or p.results_of.get(solid):
            continue
        owner = p.rows[pad][1]['owner']
        state = Snapshot(raw, pad, x)
        entries.append(dict(pad=pad, direct_owner_output=p.link(owner, 'ResultOUT') == (pad, 'ResultOUT'),
                            **state.report()))
    return entries


def compare(a, b):
    need(a.keys == b.keys and a.driven == b.driven, 'identity_or_driver')
    shared = a.sketch.keys() & b.sketch.keys()
    return dict(shared_sketch_elements=len(shared),
                changed_sketch_elements=dict(Counter(a.sketch[j][0] for j in shared
                                                     if a.sketch[j] != b.sketch[j])),
                changed={k: a.streams[k] != b.streams[k] for k in STREAMS
                         if k in a.streams and k in b.streams},
                same_limits=all(near(m, n) for m, n in zip(a.limits, b.limits)),
                same_spacing=near(a.span, b.span),
                same_sketch_data=bool(a.sketch) and a.sketch == b.sketch,
                same_tool_tuple_ids=s.signature(a.tool) == s.signature(b.tool),
                same_solid_tuple_ids=(s.signature(a.solid) == s.signature(b.solid)
                                      if a.solid and b.solid else None),
                same_pad_result=a.tool['result'] == b.tool['result'],
                same_pad_group=a.tool['group'] == b.tool['group'],
                separate_solid_before=a.separate, separate_solid_after=b.separate)


def trial(base, saved, updated, changed, restored):
    """Branch names are supplied by the operator. Files alone cannot attest to actions."""
    states = dict(original=base, save=saved, update=updated, changed=changed, restored=restored)
    deltas = {key: compare(base, item) for key, item in states.items() if key != 'original'}
    need(len({saved.release, updated.release, changed.release, restored.release}) == 1, 'mixed_returns')
    need(all(row['same_sketch_data'] for row in deltas.values()), 'sketch_changed')
    need(all(item.current for item in states.values()), 'stale_or_spacing_mismatch')
    for key in ('save', 'update', 'restored'):
        need(deltas[key]['same_limits'] and deltas[key]['same_spacing'], 'control_changed')
    need(not deltas['changed']['same_limits'] and not deltas['changed']['same_spacing'],
         'no_geometric_witness')
    need(near(base.limits[1], changed.limits[1]), 'second_limit_changed')
    need(all(len(a.tool['faces']) == len(base.tool['faces']) for a in states.values()), 'face_count')
    return dict(action_provenance='operator supplied', native_verified=False,
                states={key: item.report() for key, item in states.items()}, versus_original=deltas,
                separate_group_appears_in=[k for k in deltas if not base.separate and states[k].separate],
                first_observed_in_edit_branch=next((k for k in ('original', 'changed', 'restored')
                                                    if states[k].separate), None))


def archive():
    """Summarize already returned observations. No private CATParts needed."""
    native = ROOT/'state/native'
    sessions = native/'2026-12-29-r21sp0-session2'
    marks = json.loads((sessions/'pending_marks.json').read_text())
    twin = json.loads((ROOT/'state/h122.json').read_text())['native_to_native']
    values = {}
    for line in (sessions/'session2_report.txt').read_text().splitlines():
        key, _, value = line.partition('=')
        if key.startswith('h_') and key.endswith(('.volume', '.shape1.up_to_date')):
            need(key not in values, 'duplicate_measurement')
            values[key] = value
    cases = {}
    for name, row in marks.items():
        if row['family'] != 'pad':
            continue
        keys = ['h_'+name+'.'+stage for stage in ('built', 'pending', 'updated', 'reopened')]
        cases[name] = dict(report_identical=row['results_identical'], solid_identical=row['solid_identical'],
                           volume_mm3=[round(float(values[k+'.volume'])*1e9, 6) for k in keys],
                           first_up_to_date=[values[k+'.shape1.up_to_date'] for k in keys])
    return dict(first_to_resave={k: twin['twin_first_to_resave']['streams'][k] for k in STREAMS},
                edited_to_reopened={k: twin['edited_to_reopened']['streams'][k] for k in STREAMS},
                stages=['built', 'pending', 'updated', 'reopened'], pad_controls=cases)


def survey(manifest, revisions, inputs):
    paths = {h: p for group in inputs for h, p in group.items()}
    adjacent = list(s.lifecycle209.adjacent(manifest, revisions, paths))
    ends = {d for pair in adjacent for d in pair}
    snapshots = {}
    controls = {}
    gaps = {}
    cases = Counter()
    for digest, path in paths.items():
        raw = dev209.read(path)
        v = s.release(dev209.stream(raw, 'CATPrtCont'))
        if v not in ('R19', 'R20', 'R21'):
            cases['outside'] += 1
            continue
        try:
            x = Part(raw)
        except (ValueError, KeyError, IndexError, struct.error):
            cases['unsupported'] += 1
            continue
        cases['read'] += 1
        p = x.part
        for pad in p.rows:
            if p.kind(pad) != 'Pad' or p.link(pad, 'ResultIN') is not None:
                continue
            solid = p.link(pad, 'ResultOUT')
            if p.kind(solid) != 'Solid':
                continue
            cases['initial_pads'] += 1
            key = (pad, p.rows[pad][0]['third'])
            if p.results_of.get(solid):
                controls.setdefault(key, []).append(digest)
            if p.results_of.get(solid) and digest not in ends:
                continue
            item = Snapshot(raw, pad, x)
            if digest in ends:
                need(digest not in snapshots, 'ambiguous_pair')
                snapshots[digest] = item
            if not item.separate:
                need(digest not in gaps, 'ambiguous_gap')
                gaps[digest] = (key, item)
                cases['gaps'] += 1
                cases[v] += 1
                cases['link_and_span_current'] += item.current
                cases['span_matches'] += near(sum(item.limits), item.span)
                cases['both_driven'] += all(item.driven)
                cases['first_direct'] += not item.driven[0]
                cases['pad_faces'] += len(item.tool['faces'])
                owner = p.rows[pad][1]['owner']
                if not item.driven[0] and p.link(owner, 'ResultOUT') == (pad, 'ResultOUT'):
                    cases['direct_owner_output'] += 1
    pairs = [dict(release=snapshots[a].release, **compare(snapshots[a], snapshots[b]))
             for a, b in adjacent]
    related = []
    for digest, (key, item) in gaps.items():
        for other in controls.get(key, ()):
            if other != digest:
                control = Snapshot(dev209.read(paths[other]), key[0])
                related.append(dict(gap=item.release, control=control.release,
                                    **compare(item, control)))
    return dict(hypothesis='H-220', related_unknown_actions=related, new_catia_run=False, digest_sets=[dev209.fingerprint(g) for g in inputs],
                cases=cases, adjacent_unknown_actions=pairs, archived_controls=archive())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    local = sub.add_parser('locate')
    local.add_argument('part', type=Path)
    for name, files in [('inspect', ['original']), ('pair', ['original', 'other']),
                        ('trial', ['original', 'save', 'update', 'changed', 'restored'])]:
        command = sub.add_parser(name)
        command.add_argument('pad', type=int)
        command.add_argument('files', nargs=len(files), type=Path, help=' '.join(files))
    batch = sub.add_parser('survey')
    for key in ('manifest', 'revisions', 'initial', 'additional'):
        batch.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.operation == 'survey':
        output = survey(args.manifest, args.revisions,
                        dev209.selection(args.manifest, args.initial, args.additional))
    elif args.operation == 'locate':
        output = locate(args.part.read_bytes())
    else:
        entries = [Snapshot(path.read_bytes(), args.pad) for path in args.files]
        if args.operation == 'inspect':
            output = entries[0].report()
        elif args.operation == 'pair':
            output = dict(before=entries[0].report(), after=entries[1].report(), delta=compare(*entries))
        else:
            output = trial(*entries)
    print(json.dumps(output, indent=2, sort_keys=True))
