"""Read-only Pad, Pocket and Hole to Solid face comparison, in logical stream offsets."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import struct

from catre import cgm_check, scope
from tools import dev209, journal210, names190, profile98, rows187
from tools.reach154 import release

KINDS = ('Pad', 'Pocket', 'Hole')
CHAINS = {'E5': (0x1f4, 0x20d, 0x201, 0x208, 0x200),
          'AB': (0x5b, 0x65, 0x60, 0x61, 0x5f)}
CHAINS['compact'] = CHAINS['AB']


class Open(ValueError):
    """The evidence is insufficient to identify one set of faces."""


def need(ok, reason):
    if not ok:
        raise Open(reason)


@dataclass(frozen=True)
class Record:
    kind: int
    start: int
    payload: int
    end: int


def book(data, version):
    """Separate object IDs in older streams from allocation addresses in compact ones."""
    if version in ('R19', 'R20'):
        h = journal210.header(data)
        records = {t: Record(k, a, p, b) for a, p, b, t, k in journal210.records(data, h)}
        return h.family, records, frozenset(h.listed)
    need(version == 'R21', 'release')
    out = {}
    stop = None
    for f in scope.allocations(data):
        if stop is None:
            stop = f.start+journal210.word(data, f.start-4)
        if f.start == stop:
            break
        need(f.end <= stop and f.tag not in out, 'compact_extent')
        lead = data[f.start]
        head = 4+lead-0xb1 if lead >= 0xb2 else 7+lead-0xa4
        out[f.tag] = Record(f.kind, f.start, f.start+head, f.end)
    need(out and out[next(reversed(out))].end == stop, 'compact_incomplete')
    return 'compact', out, None


def tags(data, past):
    """Recover type-4 tag positions omitted by H-190. Check every owner, row and byte end."""
    v = past['version']
    need(10 <= v <= 13, 'report_version')
    p = 7
    end = len(data)

    def number(n):
        nonlocal p
        need(p+n <= end, 'report_extent')
        p += n
        return int.from_bytes(data[p-n:p], 'little')

    tagged = {}
    for typ, name in ((2, 'results'), (3, 'cells')):
        table = past[name]
        need(number(4) == len(table), 'report_count')
        for key, row in table.items():
            need(number(2) == typ and number(4) == key and key not in tagged, 'report_identity')
            length = number(4)
            end = p+length
            need(end <= len(data), 'report_length')
            if typ == 2:
                p += 9
                need(number(2) == 4 and number(4) == row['entity'], 'feature_serial')
                p += 1
                n = number(2 if v == 10 else 4)
                need(n == len(row['cells']), 'member_count')
                p += 4*n
            else:
                need(number(4) == row['result'], 'member_owner')
                n = number(2)
                p += 4*n+1
                for _ in range(2):
                    size = number(2)
                    p += size
                p += 1
            extras = number(2)
            p += 4*extras
            fields = []
            for _ in range(number(2)):
                if number(2) == 4:
                    fields.append((p, number(4)))
            tagged[key] = fields
            if typ == 2:
                if v >= 12:
                    n = number(2)
                    p += 4*n
                if v == 13:
                    p += 4
                need(p == end, 'result_end')
            else:
                need(0 <= end-p <= 1, 'cell_end')
            p, end = end, len(data)
    return tagged


def roster(data, family, records, group):
    """Count every occurrence. Keep distinct paths to a repeated face."""
    path = CHAINS[family]
    out = []
    remaining = len(records)*8

    def visit(t, parents):
        nonlocal remaining
        remaining -= 1
        need(remaining >= 0, 'work_bound')
        need(t in records, 'unresolved_record')
        rec = records[t]
        need(rec.kind == path[len(parents)], 'wrong_class')
        if len(parents) == len(path)-1:
            out.append(parents+(t,))
            return
        payload = data[rec.payload:rec.end]
        n, pos = journal210.token(payload, 0)
        need(0 < n <= len(payload)-pos, 'count')
        if family == 'compact':
            children, _ = cgm_check.decode_targets(t, payload[pos:], n)
        else:
            children = []
            for _ in range(n):
                child, pos = journal210.token(payload, pos)
                children.append(child)
        for child in children:
            visit(child, parents+(t,))
    visit(group, ())
    return out


class Part:
    def __init__(self, raw):
        streams = defaultdict(list)
        for e in profile98.catalog(raw)[0]:
            streams[e['type']].append(e['payload'])
        spec, = streams['CATPrtCont']
        report, = streams['CATMFBRP']
        self.cgm, = streams['CGMGeom']
        self.release = release(spec)
        self.family, self.records, self.listed = book(self.cgm, self.release)
        self.past = names190.history(report)
        self.members = {k: set(r['cells']) for k, r in self.past['results'].items()}
        self.tags = tags(report, self.past)
        doc = rows187.Spec(spec)
        rows = [doc.row(i)[:2] for i in range(len(doc.spans))]
        self.part = names190.Part([(o, link) for o, link in rows if not o.get('opaque')], self.past)
        need(len(self.part.rows) == sum(not o.get('opaque') for o, _ in rows), 'duplicate_serial')

    def group(self, serial):
        ids = self.part.results_of.get(serial, ())
        need(ids, 'no_result')
        live = []
        for key in ids:
            fields = self.tags[key]
            need(len(fields) == 1, 'result_tags')
            pos, t = fields[0]
            if t in self.records:
                need(self.records[t].kind == CHAINS[self.family][0], 'group_class')
                live.append((key, pos, t))
        need(live, 'no_group')
        need(len(live) == 1, 'ambiguous_group')
        return live[0]

    def stage(self, serial):
        key, pos, group = self.group(serial)
        members = self.past['results'][key]['cells']
        need(members and len(set(members)) == len(members), 'member_list')
        cells = {}
        for m in members:
            cell = self.past['cells'].get(m)
            need(cell is not None and cell['result'] in self.past['results'], 'cell_owner')
            need(len(self.tags[m]) == 1, 'cell_tags')
            offset, t = self.tags[m][0]
            need(t not in cells, 'repeated_cell_tag')
            cells[t] = (m, offset)
        paths = roster(self.cgm, self.family, self.records, group)
        faces = [p[-1] for p in paths]
        need(len(set(faces)) == len(faces), 'repeated_face')
        need(set(faces) == cells.keys(), 'face_mismatch')
        return dict(serial=serial, result=key, result_tag_offset=pos, group=group,
                    history_rows=len(self.part.results_of[serial]), ordered=faces == list(cells),
                    faces=[dict(path=p, cell=cells[p[-1]][0], cell_tag_offset=cells[p[-1]][1],
                                defined_by=self.past['cells'][cells[p[-1]][0]]['result'],
                                sources=self.past['cells'][cells[p[-1]][0]]['sources'],
                                span=[self.records[p[-1]].start, self.records[p[-1]].end])
                           for p in paths])

    def output(self, i):
        s = self.part.link(i, 'ResultOUT')
        need(self.part.kind(s) == 'Solid', 'no_direct_solid')
        return self.stage(s)

    def previous(self, i):
        link = self.part.link(i, 'ResultIN')
        need(isinstance(link, tuple) and len(link) == 2 and link[1] == 'ResultOUT'
             and link[0] != i and self.part.kind(link[0]) in KINDS, 'no_previous')
        return self.output(link[0])

    def trace(self, i):
        need(self.part.kind(i) in KINDS, 'unsupported_feature')
        out = dict(feature=i, kind=self.part.kind(i), family=self.family, release=self.release)
        for name, read in [('output', self.output), ('feature_group', self.stage), ('previous', self.previous)]:
            try:
                out[name] = read(i)
            except Open as exc:
                out[name] = dict(open=str(exc))
        solid = self.part.link(i, 'ResultOUT')
        out['solid_serial'] = solid if self.part.kind(solid) == 'Solid' else None
        if 'faces' in out['output']:
            self.lineage(out)
        return out

    def lineage(self, row):
        parents = {}
        for label in ('feature_group', 'previous'):
            stage = row[label]
            if 'faces' in stage:
                parents[label] = {f['cell'] for f in stage['faces']}
        for f in row['output']['faces']:
            f['defining_serial'] = self.past['results'][f['defined_by']]['entity']
            f['held_by_definition'] = f['cell'] in self.members[f['defined_by']]
            f['reused_from'] = [k for k, members in parents.items() if f['cell'] in members]
            f['sources_from'] = {k: sorted(members.intersection(f['sources']))
                                 for k, members in parents.items() if members.intersection(f['sources'])}


def face_ids(stage):
    return {f['path'][-1] for f in stage['faces']}


def measure(item):
    c = Counter(files=1)
    if item.listed is not None:
        missing = item.listed - item.records.keys()
        c['missing_list_ids'] = len(missing)
        c['missing_as_result'] = sum(t in missing for k in item.past['results'] for _, t in item.tags[k])
    for i in item.part.rows:
        kind = item.part.kind(i)
        if kind not in KINDS:
            continue
        c['features'] += 1
        c['features.'+kind] += 1
        row = item.trace(i)
        output = row['output']
        if 'open' in output:
            c['open.'+output['open']] += 1
            c['open_with_feature_faces'] += 'faces' in row['feature_group']
            c['open_without_input'] += item.part.link(i, 'ResultIN') is None
            c['open_switched_off'] += item.part.value(i, 'NewActivity') == 0
            continue
        ids = face_ids(output)
        c['verified'] += 1
        c['verified.'+kind] += 1
        c['faces'] += len(ids)
        c['same_order'] += output['ordered']
        c['all_cells_self_owned'] += all(
            f['defined_by'] == output['result'] for f in output['faces'])
        for f in output['faces']:
            c['held_by_definition'] += f['held_by_definition']
        if 'faces' in row['previous'] and 'faces' in row['feature_group']:
            c['triples'] += 1
            categories = Counter()
            for f in output['faces']:
                reuse = f['reused_from']
                if reuse:
                    label = '+'.join(reuse)
                elif f['sources_from']:
                    label = 'sourced'
                else:
                    label = 'unexplained'
                categories[label] += 1
            for name, count in categories.items():
                c['origin.'+name] += count
            c['all_related'] += not categories['unexplained']
        c['multiple_history_rows'] += output['history_rows'] > 1
        if item.listed is not None:
            c['output_listed'] += output['group'] in item.listed
        for label in ('feature_group', 'previous'):
            alt = row[label]
            if 'open' in alt:
                c[label+'.open.'+alt['open']] += 1
                continue
            other = face_ids(alt)
            c[label+'.compared'] += 1
            c[label+'.equal_set'] += ids == other
            c[label+'.equal_count_wrong_set'] += len(ids) == len(other) and ids != other
            c[label+'.different_count'] += len(ids) != len(other)
            c[label+'.equal_group'] += output['group'] == alt['group']
    c['with_features'] = int(bool(c['features']))
    c['with_verified_output'] = int(bool(c['verified']))
    return c


def survey(group):
    table = defaultdict(Counter)
    skipped = Counter()
    for path in group.values():
        raw = dev209.read(path)
        v = release(dev209.stream(raw, 'CATPrtCont'))
        if v not in ('R19', 'R20', 'R21'):
            skipped['outside_scope'] += 1
            continue
        try:
            part = Part(raw)
            counts = measure(part)
        except Open as exc:
            skipped[v+'.'+str(exc)] += 1
        except (ValueError, KeyError, IndexError, struct.error) as exc:
            reason = 'no_compact_start' if str(exc) == 'CGM allocation start' else 'unsupported'
            skipped[v+'.'+reason] += 1
        else:
            table[v+'_'+part.family].update(counts)
    return dict(selected=len(group), digest_set=dev209.fingerprint(group), skipped=skipped, groups=table)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    trace = sub.add_parser('trace')
    trace.add_argument('part', type=Path)
    trace.add_argument('serial', type=int)
    batch = sub.add_parser('survey')
    for key in ('manifest', 'initial', 'additional'):
        batch.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.operation == 'survey':
        a, b = dev209.selection(args.manifest, args.initial, args.additional)
        out = dict(hypothesis='H-215', catia_tested=False, initial=survey(a), additional=survey(b))
    else:
        out = Part(args.part.read_bytes()).trace(args.serial)
    print(json.dumps(out, indent=2, sort_keys=True))
