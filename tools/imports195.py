"""Read-only H-195. Compare SolveManager stamps, ordered links and member IDs."""
import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import pairwise
import json
from pathlib import Path
import re

from catre.synchro import INPUT, SYNCED
from tools import audit165, complete169, pending149, records165, rows172, scalar165, sources195
from tools.profile98 import CAP, manifest_rows
from tools.reach154 import release

IMPORT = 'ImportedGeometries'
LISTS = {IMPORT, 'Constraints', 'OutputGeoms'}


def rosters(data, words, fields):
    """Consume the stripped 7C0A body. Keep absent, zero count and zero seen ID distinct."""
    r = rows172.Row(data, 0, len(data), words)
    found = {}
    while r.p < r.stop:
        key = r.word()
        if key in found:
            raise ValueError('duplicate key')
        f = fields.get(key)
        if key in LISTS:
            if f and (f.type != 0x17 or not f.marker & 0x20):
                raise ValueError('unexpected list type')
            count = r.compact()
            if count and r.compact() != 0:
                raise ValueError('unsupported offset')
            if count > (r.stop-r.p)//2:
                raise ValueError('short roster')
            pairs = [(r.compact(), r.compact()) for _ in range(count)]
            if any(j in (0, 0xffffffff) for j, _ in pairs):
                raise ValueError('missing member')
            found[key] = pairs
        elif f:
            found[key] = r.targets(f.marker & 0x20, f.type)
        elif key == 'AbsoluteAxis':
            found[key] = r.compact()
        else:
            raise ValueError('unknown field')
    return found


def compare(counts, field, roster, ids, index):
    """Keep member, list and field denominators separate."""
    if field.empty:
        counts['E9'] += 1
        counts['E9_with_members'] += bool(roster)
        return
    if not field.marker & SYNCED:
        counts['open'] += 1
        return
    stamp = field.operand
    if not roster:
        n = len(index.get(stamp, ()))
        kind = 'absent' if roster is None else 'zero_count'
        hit = 'zero' if not stamp else 'unknown' if not n else 'unique' if n == 1 else 'ambiguous'
        counts[kind+'_'+hit] += 1
        return
    serials, saved = zip(*roster)
    current = [ids[j] for j in serials]
    counts['lists'] += 1
    counts['members'] += len(current)
    counts['seen_zero'] += saved.count(0)
    counts['seen_equal_header'] += sum(a == b for a, b in zip(current, saved))
    counts['last_seen'] += stamp == saved[-1]
    counts['last_header'] += stamp == current[-1]
    counts['max_header'] += stamp == max(current)
    counts['outside_headers'] += stamp not in current
    counts['outside_equals_count'] += stamp not in current and stamp == len(roster)
    if len(roster) > 1:
        counts['multiple'] += 1
        counts['multiple_first'] += stamp == current[0]
        counts['multiple_last'] += stamp == current[-1]
    if current[-1] != max(current):
        counts['last_differs_from_max'] += 1
        counts['prefers_last'] += stamp == current[-1]
        counts['prefers_max'] += stamp == max(current)


def inspect(part, counts, ids, controls):
    for i, row in part.rows.items():
        if row.kind != 'SolveManager':
            continue
        counts['managers'] += 1
        fields = {f.name: f for f in part.state.fields[i]}
        try:
            links = rosters(row.data, part.words, fields)
        except ValueError:
            counts['unreadable_links'] += 1
            continue
        for key in ('Constraints', 'OutputGeoms'):
            if key in fields:
                if fields[key].empty and links.get(key):
                    controls[key]['E9_mode4_with_members'] += part.spec[fields[key].offset+2] == 4
                compare(controls[key], fields[key], links.get(key), ids, part.by_ident)
        if IMPORT not in fields:
            counts['no_field_read'] += 1
            counts['members_without_field'] += bool(links.get(IMPORT))
            continue
        f = fields[IMPORT]
        if f.empty and links.get(IMPORT):
            counts['E9_mode4_with_members'] += part.spec[f.offset+2] == 4
        if not f.empty:
            refs = records165.references(part.spec, row, part.words)
            if [(r.offset, r.marker, r.operand) for r in refs if r.name == IMPORT] != [
                    (f.offset, f.marker, f.operand)]:
                raise ValueError('independent field mismatch')
        compare(counts, f, links.get(IMPORT), ids, part.by_ident)


def conflicts(part):
    """Unique ID hits outside the H-170 plan's target set, before any scalar changes."""
    for i, fields in part.state.fields.items():
        for f in fields:
            if (f.empty or f.type not in pending149.REFERENCES
                    or f.marker & (SYNCED | INPUT) != (SYNCED | INPUT)):
                continue
            hits = complete169.by_identifier(part, i, f)
            if hits and not hits & part.reach(i, f):
                yield i, f, hits.pop()


def residual(part, counts):
    candidates = list(conflicts(part))
    if not candidates:
        return
    counts['parts_screened_in'] += 1
    counts['candidate_fields'] += len(candidates)
    affected = False
    for driver, _, _ in audit165.requests(part.raw):
        counts['plans'] += 1
        cleared, stale = pending149.plan(part, {driver}, follow=True)
        if any(part.state.stale(j) for j in stale):
            counts['already_stale'] += 1
            continue
        categories = set()
        for i, f, other in candidates:
            if other not in stale or (i, f.name) in cleared:
                continue
            target = part.state.links[i][f.name]
            category = 'other'
            if part.rows[i].kind == 'SolveManager' and f.name in LISTS:
                fields = {x.name: x for x in part.state.fields[i]}
                if rosters(part.rows[i].data, part.words, fields)[f.name] == []:
                    category = 'empty_'+f.name
            elif isinstance(target, int) and part.ids.get(target) == 0:
                src, _ = sources195.slots(part, target)
                category = 'source' if src is not None else 'target_id_zero'
            counts['fields_'+category] += 1
            categories.add(category)
        if categories:
            affected = True
            counts['plans_with_gap'] += 1
            counts['plans_' + '_and_'.join(sorted(categories))] += 1
    counts['parts_with_gap'] += affected


def paired_lists(part):
    """R19 control. Require agreement with both the field and the ordinary link reader."""
    ids = scalar165.identifiers(part.spec, part.rows, part.words)
    out = {}
    for i, row in part.rows.items():
        if row.kind != 'SolveManager':
            continue
        fields = {f.name: f for f in part.state.fields[i]}
        links = rosters(row.data, part.words, fields)
        for ref in records165.references(part.spec, row, part.words):
            name = ref.name
            if name not in LISTS or ref.type != 0x17 or ref.marker not in (0xf4, 0xf8):
                continue
            if (i, name) in out or i in part.state.opaque:
                raise ValueError('repeated or unreadable roster')
            roster = links.get(name, [])
            members = [j for j, _ in roster]
            if members != part.state.links[i].get(name, []) or any(ids[j] != seen for j, seen in roster):
                raise ValueError('member disagreement')
            out[i, name] = tuple(members), tuple(ids[j] for j in members), ref.operand
    return out


def revisions(folder, corpus_csv, revision_csv, wanted):
    """Compare consecutive eligible saves per path. Reject missing or corrupt bytes."""
    with open(corpus_csv, encoding='utf8', newline='') as source:
        allowed = {(r['repo'], r['sha256']) for r in csv.DictReader(source)
                   if r['split'] == 'dev' and r['kind'] == 'part' and r['magic_ok'] == 'yes'
                   and r['sha256'] in wanted}
    groups = defaultdict(list)
    with open(revision_csv, encoding='utf8', newline='') as source:
        for r in csv.DictReader(source):
            if (r['split'] == 'dev' and r['detected_version'].startswith('V5R19SP')
                    and (r['repo'], r['blob_sha256']) in allowed):
                groups[r['repo'], r['path']].append((r['commit_date'], r['blob_sha256']))
    tally = Counter(paths=len(groups), saves=0, pending=0, transitions=0)
    controls = defaultdict(Counter)
    for group in groups.values():
        roster = []
        for _, digest in sorted(group):
            part = pending149.Part(audit165.original(folder, digest))
            if release(part.spec) != 'R19' or part.product_flag_at is None:
                raise ValueError('unconfirmed R19 product')
            roots = [i for i, row in part.rows.items() if row.kind == 'MechanicalPart']
            if len(roots) != 1 or part.state.stale(roots[0]) != part.pending:
                raise ValueError('root and product disagree')
            tally['saves'] += 1
            tally['pending'] += part.pending
            roster.append(paired_lists(part))
        for before, after in pairwise(roster):
            tally['transitions'] += 1
            retained = 0
            for i in before.keys() & after.keys():
                members, ids, stamp = before[i]
                other, latest, new_stamp = after[i]
                if ids and latest:
                    c = controls[i[1]]
                    c['linked_pairs'] += 1
                    c['both_max'] += stamp == max(ids) and new_stamp == max(latest)
                    c['both_last'] += stamp == ids[-1] and new_stamp == latest[-1]
                    c['change_matches_max'] += new_stamp-stamp == max(latest)-max(ids)
                    c['change_matches_last'] += new_stamp-stamp == latest[-1]-ids[-1]
                    c['stamp_changed'] += stamp != new_stamp
                    c['roster_changed'] += members != other
                if i[1] != 'ImportedGeometries' or members != other:
                    continue
                if not members:
                    tally['retained_zero_unlinked'] += stamp == new_stamp == 0
                    continue
                retained += 1
                tally['retained_lists'] += 1
                tally['retained_members'] += len(ids)
                tally['changed_member_ids'] += sum(a != b for a, b in zip(ids, latest))
                tally['both_last'] += stamp == ids[-1] and new_stamp == latest[-1]
                tally['both_first'] += stamp == ids[0] and new_stamp == latest[0]
                tally['same_nonzero_delta'] += (stamp != new_stamp and all(
                    b-a == new_stamp-stamp for a, b in zip(ids, latest)))
            tally['transitions_with_retained_lists'] += bool(retained)
    return dict(tally, linked_pairs_by_field=dict(controls))


def additional(folder, dev):
    """Digest-disjoint manifest R21 development parts. Include every exclusion."""
    totals, sources = Counter(), Counter()
    controls = defaultdict(Counter)
    for digest, row in sorted(dev.items()):
        if row['release'] != 'R21' or row['bytes'] > CAP:
            continue
        totals['selected'] += 1
        try:
            with (folder/(digest+'.CATPart')).open('rb') as handle:
                raw = handle.read(CAP+1)
            if len(raw) != row['bytes'] or sha256(raw).hexdigest() != digest:
                raise ValueError('size or digest')
        except FileNotFoundError:
            totals['missing'] += 1
            continue
        except ValueError:
            totals['size_or_digest'] += 1
            continue
        try:
            part = pending149.Part(raw)
            if release(part.spec) != 'R21':
                totals['different_release'] += 1
                continue
            ids = scalar165.identifiers(part.spec, part.rows, part.words)
            counts = Counter()
            local = defaultdict(Counter)
            inspect(part, counts, ids, local)
            measured = sources195.measure(part)
        except audit165.ERRORS:
            totals['unsupported'] += 1
            continue
        for key, group in local.items():
            controls[key].update(group)
        totals['read'] += 1
        totals.update(counts)
        sources.update(measured)
    return dict(imports=totals, sources=sources, controls=controls)


def survey(folder, cohort, corpus_csv, revision_csv):
    wanted = cohort['survey']['sha256_of_the_originals_with_a_verified_edit']
    if not wanted or len(set(wanted)) != len(wanted) or any(
            not re.fullmatch('[a-f0-9]{64}', d) for d in wanted):
        raise ValueError('invalid cohort')
    dev = {r['sha256']: r for r in manifest_rows(corpus_csv.read_text(encoding='utf8'))
           if re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    if not set(wanted) <= dev.keys():
        raise ValueError('cohort outside development selection')
    totals, gaps, sources = Counter(), Counter(), Counter()
    groups, controls = defaultdict(Counter), defaultdict(Counter)
    for digest in sorted(wanted):
        part = pending149.Part(audit165.original(folder, digest))
        version = release(part.spec)
        ids = scalar165.identifiers(part.spec, part.rows, part.words)
        if any(ids[j] != value for j, value in part.ids.items()):
            raise ValueError('header mismatch')
        counts = Counter(parts=1, pending=int(part.pending))
        counts['extra_header_ids_165'] += len(ids)-len(part.ids)
        inspect(part, counts, ids, controls)
        groups[version].update(counts)
        totals.update(counts)
        sources.update(sources195.measure(part))
        residual(part, gaps)
    for digest in wanted:
        del dev[digest]
    return dict(hypothesis='H-195', status='negative' if totals['lists'] > totals['last_header'] else 'open',
                catia_tested=False, additional_r21=additional(folder, dev),
                imports=totals, controls=controls, by_release=groups, follow=gaps, sources=sources,
                r19=revisions(folder, corpus_csv, revision_csv, set(wanted)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('cohort', type=Path)
    parser.add_argument('corpus_csv', type=Path)
    parser.add_argument('revision_csv', type=Path)
    args = parser.parse_args()
    output = survey(args.folder, json.loads(args.cohort.read_text()), args.corpus_csv, args.revision_csv)
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
