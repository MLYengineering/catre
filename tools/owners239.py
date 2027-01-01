"""H-239. Read every shown result by key, including several volumes in one group."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct

from tools import faces215 as f, roots227, unbuilt193
from tools.faces215 import CHAINS, dev209, journal210, need

ERRORS = (ValueError, KeyError, IndexError, struct.error)


def compact(data):
    """Count from the preface. A backward allocation step skips its predecessor."""
    word, token = journal210.word, journal210.token
    need(data[:1] == b'\1' and word(data, 1) == len(data)-5, 'length')
    p = 5
    for _ in range(2):
        p += 4+word(data, p)
        need(p <= len(data), 'version')
    need(data[p:p+2] in (b'\xb5\x75', b'\xb5\x77', b'\xbf\x77'), 'preface')
    n, p = token(data, p+2)
    k, p = token(data, p)
    listed = []
    need(k <= len(data)-p, 'list')
    for _ in range(k):
        tag, p = token(data, p)
        listed.append(tag)
    need(data[p:p+2] in (b'\x17\0', b'\x17\1') and data[p+2:p+5] == b'\xa8\x06z', 'envelope')
    p += 13
    end = p+word(data, p-4)
    need(end <= len(data) and 0 < n <= (end-p)//5, 'extent')
    tag, out = 0, {}
    backward = extended = 0
    for _ in range(n):
        need(p+5 <= end, 'header')
        lead, flags, kind = data[p:p+3]
        need(flags in (3, 0x13, 0x83, 0x93, 0x0b), 'flags')
        if 0xb2 <= lead <= 0xb7:
            head, pos, size = lead-0xb1, p+4, data[p+3]
        else:
            need(0xa5 <= lead <= 0xaa and p+7 <= end, 'lead')
            head, pos, size = lead-0xa4, p+7, word(data, p+3)
        width = head-(2 if flags == 11 else 0)
        start = pos+head
        need(1 <= width <= 4 and start+size <= end, 'allocation')
        b = data[pos]
        if width == 1:
            need(b & 1, 'short_step')
            step = b >> 2
        else:
            need(b & ~2 == (width-1)*4, 'long_step')
            step = int.from_bytes(data[pos+1:pos+width], 'little')
        backward += bool(b & 2)
        extended += flags == 11
        tag += -step-1 if b & 2 else step
        need(0 < tag <= 0xffffffff and tag not in out, 'allocation_id')
        out[tag] = f.Record(kind, p, start, start+size)
        p = start+size
    need(p == end, 'count')
    return out, tuple(listed), backward, extended


class Document(f.Part):
    """Keep the geometry and report usable when the specification reader refuses a row."""
    def __init__(self, raw):
        streams = defaultdict(list)
        for entry in f.profile98.catalog(raw)[0]:
            streams[entry['type']].append(entry['payload'])
        spec, = streams['CATPrtCont']
        self.release = f.release(spec)
        need(self.release in ('R19', 'R20', 'R21'), 'outside')
        self.report, = streams['CATMFBRP']
        self.cgm, = streams['CGMGeom']
        self.backward = self.extended = 0
        if self.release == 'R21':
            self.family = 'compact'
            self.records, self.listed, self.backward, self.extended = compact(self.cgm)
        else:
            head = journal210.header(self.cgm)
            self.family, self.listed = head.family, head.listed
            self.records = {t: f.Record(k, a, p, b)
                            for a, p, b, t, k in journal210.records(self.cgm, head)}
        self.past = f.names190.history(self.report)
        self.tags = f.tags(self.report, self.past)
        self.members = {k: set(r['cells']) for k, r in self.past['results'].items()}
        self.part, self.layout, self.skipped = specification(spec, self.past)


class Sections(f.rows187.Spec):
    """Recover section boundaries when H-187 cannot locate the type table.

    The dictionary pointer and the frame boundaries identify it. Treat the
    type table body as opaque. Only consume kinds and links from complete rows.
    """
    def __post_init__(self):
        b = self.data
        need(b[:4] == b'OSMX', 'osmx')
        self.version = f.rows187.Row(b, 4, len(b), []).compact()
        need(self.version >= 31, 'version')
        self.early = False
        candidates = []
        for at in range(9, min(512, len(b)-5)):
            if b[at:at+2] not in (b'\x7c\x03', b'\x7c\x0c'):
                continue
            directory = journal210.word(b, at-4)
            end = at+journal210.word(b, at+2)
            if at+6 <= end < directory and b[directory:directory+2] == b'\x7c\x02':
                candidates.append((at, end, directory))
        need(len(candidates) == 1, 'table')
        at, end, self.directory = candidates[0]
        self.dictionary_end = self.directory+journal210.word(b, self.directory+2)
        need(self.dictionary_end <= len(b), 'dictionary')
        self.words = self._words()
        self.types, self.inline = [], b[at+1] == 3
        r = f.rows187.Row(b, end, len(b), self.words)
        self.count = r.compact()
        a = r.p
        r.p = r.frame(4)
        c = r.p
        r.p = r.frame(8)
        d = r.p
        r.p = r.frame(11)
        need(b[r.p:self.directory] == b'\xfe', 'sections')
        self.spans = self._spans(a, c, 5, True)
        self.link_spans = self._spans(c, d, 9, False)
        need(len(self.spans) == len(self.link_spans), 'row_count')
        self._before = []


def header_serial(doc, i):
    """Identify an otherwise skipped row so it cannot hide a duplicate serial."""
    a, b = doc.spans[i]
    r = f.rows187.Row(doc.data, a, b, doc.words)
    need(r.frame(5) == b, 'object_end')
    if r.byte() != 3:
        r.frame(6)
        need(r.byte() in (0, 1, 8), 'object_header')
        r.byte()
    r.word('kind')
    r.word('role')
    need(r.byte() == 0xea, 'serial_marker')
    return r.uint()


def specification(data, past):
    try:
        doc = f.rows187.Spec(data)
        layout = 'standard'
    except ERRORS:
        doc = Sections(data)
        layout = 'sections'
    live, serials, skipped = [], set(), 0
    for i in range(len(doc.spans)):
        try:
            o, links = doc.row(i)[:2]
        except ERRORS:
            serial = header_serial(doc, i)
            skipped += 1
        else:
            serial = o['serial']
            if not o.get('opaque'):
                live.append((o, links))
        need(serial not in serials, 'duplicate_serial')
        serials.add(serial)
    return f.names190.Part(live, past), layout, skipped


def children(x, tag):
    record = x.records[tag]
    data = x.cgm[record.payload:record.end]
    n, pos = journal210.token(data, 0)
    need(n <= len(data)-pos, 'references')
    if x.family == 'compact':
        return list(f.cgm_check.decode_targets(tag, data[pos:], n)[0])
    out = []
    for _ in range(n):
        t, pos = journal210.token(data, pos)
        out.append(t)
    return out


def groups(x, tags):
    """A preface can also list wire or sheet geometry. Select direct volume children only."""
    group, volume = CHAINS[x.family][:2]
    selected = {}
    for tag in tags:
        if tag in x.records and x.records[tag].kind == group:
            ids = children(x, tag)
            values = [t for t in ids if t in x.records and x.records[t].kind == volume]
            if values:
                need(len(values) == len(ids) == len(set(values)), 'mixed_group')
                selected[tag] = values
    return selected


def chain(part, serial):
    nodes, seen = [], set()
    while part and serial in part.rows:
        need(serial not in seen, 'owner_cycle')
        seen.add(serial)
        kind = part.kind(serial)
        nodes.append(dict(serial=serial, kind=kind))
        if kind == 'MechanicalPart':
            break
        serial = part.rows[serial][1]['owner']
    return nodes


def names(x, key, tag):
    """Match by tag, never by order. Leave unmatched faces unnamed."""
    paths = f.roster(x.cgm, x.family, x.records, tag)
    members = x.past['results'][key]['cells']
    faces = {}
    for cell in members:
        need(cell in x.past['cells'] and x.past['cells'][cell]['result'] in x.past['results'],
             'cell_owner')
        fields = x.tags[cell]
        need(len(fields) == 1 and fields[0][1] not in faces, 'cell_tag')
        faces[fields[0][1]] = cell
    ids = {path[-1] for path in paths}
    need(len(ids) == len(paths) and faces.keys() <= ids, 'face_join')
    mapped = defaultdict(list)
    for _, volume, region, shell, face in paths:
        mapped[volume].append(dict(region=region, shell=shell, face=face, cell=faces.get(face)))
    return dict(mapped)


def inspect(x):
    rows = roots227.report_rows(x.report)
    shown, empty = {}, 0
    for key, row in rows.items():
        need(row[25] in (0, 1), 'shown_flag')
        if row[25]:
            need(len(x.tags[key]) == 1, 'shown_tag')
            tag = x.tags[key][0][1]
            need(tag not in shown, 'shown_claim')
            shown[tag] = key
        else:
            empty += not x.tags[key]
    listed = groups(x, x.listed)
    selected = groups(x, shown)
    previous = set()
    out = []
    for tag, volumes in selected.items():
        key = shown[tag]
        serial = x.past['results'][key]['entity']
        owners = chain(x.part, serial)
        need(previous.isdisjoint(volumes), 'volume_claim')
        previous.update(volumes)
        mapped = names(x, key, tag)
        need(set(mapped) == set(volumes), 'volume_faces')
        out.append(dict(key=key, serial=serial, group=tag, owners=owners, volumes=mapped))
    expected = {v for values in listed.values() for v in values}
    last = next((listed[tag] for tag in reversed(x.listed) if tag in listed), [])
    return dict(family=x.family, shown=out, hidden_without_tag=empty,
                missing_owners=sum(not a['owners'] or a['owners'][-1]['kind'] != 'MechanicalPart'
                                   for a in out),
                skipped_rows=x.skipped, layout=x.layout,
                unresolved_listed=sum(t not in x.records for t in x.listed),
                unresolved_shown=sum(t not in x.records for t in shown),
                same_volumes=expected == previous, last_missing=len(previous-set(last)))


def tally(x, result):
    selected = result['shown']
    volumes = sum(len(a['volumes']) for a in selected)
    c = Counter(files=1, volumes=volumes, groups=len(selected), no_volumes=int(not volumes),
                multi_files=int(volumes > 1), multi_groups=sum(len(a['volumes']) > 1 for a in selected),
                last_missing=result['last_missing'], last_incomplete=int(bool(result['last_missing'])),
                equal=int(result['same_volumes']), unresolved_shown=result['unresolved_shown'],
                unresolved_files=int(bool(result['unresolved_listed'])), unresolved_ids=result['unresolved_listed'],
                negative_steps=x.backward, extended_headers=x.extended,
                hidden_tagless=result['hidden_without_tag'], skipped_rows=x.skipped,
                partial_specs=int(bool(x.skipped)), recovered_table=int(x.layout == 'sections'),
                missing_owners=result['missing_owners'])
    scopes = unbuilt193.history(x.report)
    if scopes is None:
        c['strict_refused'] += 1
        c['refused_with_tagless'] += bool(result['hidden_without_tag'])
    else:
        keys = {(entity, row['key'], row['body']) for entity, rows in scopes.items()
                for row in rows if row['shown']}
        need(all((a['serial'], a['key'], a['group']) in keys for a in selected), 'scope')
        c['strict_agree'] += 1
    for a in selected:
        ancestry = a['owners']
        if ancestry:
            row = ancestry[0]['kind']
            if row != 'Solid':
                role = 'feature'
            elif len(ancestry) >= 2 and ancestry[1]['kind'] in ('HybridBody', 'MechanicalTool'):
                role = 'body_solid'
            else:
                role = 'nested_solid'
            c[role] += len(a['volumes'])
        missing = 0
        for faces in a['volumes'].values():
            c['faces'] += len(faces)
            missing += sum(face['cell'] is None for face in faces)
        c['unnamed_faces'] += missing
        c['complete_groups'] += missing == 0
    return c


def survey(inputs, adapter=None):
    counts, stats, boxes = Counter(), defaultdict(Counter), defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            try:
                x = Document(raw)
                row = inspect(x)
                stats[x.family].update(tally(x, row))
            except ERRORS as exc:
                counts['open'] += 1
                if isinstance(exc, f.Open) and str(exc).isidentifier():
                    counts['open_'+str(exc)] += 1
                continue
            counts['read'] += 1
            if adapter is not None:
                from tools import allowance239
                allowance239.first(x, adapter, boxes)
    return dict(hypothesis='H-239', counts=counts, families=stats,
                boxes=boxes if adapter is not None else None,
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('inspect')
    part.add_argument('part', type=Path)
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    batch.add_argument('--bounds', action='store_true')
    args = parser.parse_args()
    if args.command == 'inspect':
        try:
            result = inspect(Document(args.part.read_bytes()))
        except ERRORS as exc:
            parser.error(str(exc))
    else:
        older233 = None
        if args.bounds:
            try:
                from tools import older233
            except ImportError:
                parser.error('Stage the H-233 modules as in formats/h239.md.')
        result = survey(dev209.selection(args.manifest, *args.directories), older233)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
