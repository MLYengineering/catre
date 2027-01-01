"""H-204. Predict the operand of a direct input whose owned target has ID zero."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from catre.graph import compact_at
from catre.synchro import INPUT, SYNCED
from tools import pending149, profile98, records165, scalar165
from tools.reach154 import release


def source(head):
    """Bounded H-195 source and owner, between the 7C09 prefix and 7C0A."""
    if not head or head[0] not in (0x14, 0x54, 0x16, 0x56):
        return None, None
    if head[0] & 2:
        _, p = compact_at(head, 1)
    elif head[1:2] == b'\x00':
        p = 2
    else:
        return None, None
    src, p = compact_at(head, p)
    owner, p = compact_at(head, p)
    if head[0] & 0x40:
        _, p = compact_at(head, p)
    if p != len(head):
        raise ValueError('source extent')
    return src, owner


def slots(part, i):
    row = part.rows[i]
    end = row.link_end - len(row.data) - 7
    if part.spec[end:end+2] != b'|\x0a':
        raise ValueError('relationship frame')
    return source(part.spec[row.link+6:end])


def pair(part, i):
    """Read the pair after the object ID, checking the full header with H-165."""
    ident, _, p = part.header_ident(i)
    x, p = compact_at(part.spec, p)
    y, _ = compact_at(part.spec, p)
    row = part.rows[i]
    header = scalar165._header(part.spec, row)
    def read_at(pos):
        return compact_at(part.spec, pos)[0]
    if (read_at(header.start('ident')), read_at(header.start('clock')),
            read_at(header.end('clock'))) != (ident, x, y):
        raise ValueError('header mismatch')
    return x, y


def operand(part, i, name):
    """Check the ordinary field walk against H-165's backward scan."""
    def matching(fields):
        return [(f.operand, f.marker, f.offset) for f in fields if f.name == name]
    values = matching(part.state.fields[i])
    if len(values) > 1 or values != matching(records165.references(part.spec, part.rows[i], part.words)):
        raise ValueError('field mismatch')
    return values[0][0] if values else None


def predict(version, sender, target, prior):
    if version not in ('R19', 'R20', 'R21'):
        return None
    if version == 'R19' or target[0] == target[1] != sender[1]:
        return 0
    return prior + 1 if prior is not None else None


def measure(part):
    version = release(part.spec)
    counts, first = Counter(), None
    seen = defaultdict(set)
    for i, fields in part.state.fields.items():
        for f in fields:
            if (f.empty or f.type not in pending149.REFERENCES or f.marker & 0x20
                    or f.marker & (SYNCED | INPUT) != SYNCED | INPUT):
                continue
            j = part.state.links[i].get(f.name)
            if not isinstance(j, int) or part.ids.get(j) != 0:
                continue
            b, owner = slots(part, j)
            if b is None:
                continue
            a, _ = slots(part, i)
            if not (owner == i and a and a < i and b < j and part.state.links[a].get(f.name) == b):
                raise ValueError('source links')
            actual = operand(part, i, f.name)
            prior = operand(part, a, f.name)
            sender, target = pair(part, i), pair(part, j)
            plus = None if prior is None else prior + 1
            seen[a, b, f.name].add(actual == 0)
            counts['inputs'] += 1
            counts['zero'] += actual == 0
            counts['missing_prior'] += prior is None
            counts['release_match'] += actual == (0 if version == 'R19' else plus)
            counts['target_match'] += actual == (0 if target[0] == target[1] else plus)
            counts['sender_match'] += actual == (0 if sender[0] == sender[1] else plus)
            counts['refined_match'] += actual == predict(version, sender, target, prior)
            if first is None:
                first = actual == 0
            else:
                counts['later'] += 1
                counts['first_match'] += actual == (0 if first else plus)
    if first is not None:
        counts['parts'] = 1
        counts['mixed_parts'] = int(0 < counts['zero'] < counts['inputs'])
        counts['mixed_source_fields'] = sum(len(s) > 1 for s in seen.values())
    return counts


def survey(folder, cohort, manifest, check=None):
    original = cohort['survey']['sha256_of_the_originals_with_a_verified_edit']
    wanted = set(original)
    dev = {r['sha256']: r for r in profile98.manifest_rows(manifest)
           if re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    if not wanted or len(wanted) != len(original) or not wanted <= dev.keys():
        raise ValueError('invalid development cohort')
    totals = defaultdict(Counter)
    groups = defaultdict(Counter)
    for digest, row in sorted(dev.items()):
        if digest in wanted:
            group = 'original'
        elif row['bytes'] > profile98.CAP:
            continue
        elif row['release'] == 'R21':
            group = 'additional'
        elif check and row['release'] in ('R19', 'R20'):
            group = 'check'
        else:
            continue
        totals[group]['selected'] += 1
        path = (check if group == 'check' else folder)/(digest+'.CATPart')
        if not path.exists():
            totals[group]['missing'] += 1
            continue
        with path.open('rb') as stream:
            raw = stream.read(profile98.CAP+1)
        if len(raw) != row['bytes'] or sha256(raw).hexdigest() != digest:
            totals[group]['invalid'] += 1
            continue
        try:
            part = pending149.Part(raw)
        except (ValueError, KeyError, IndexError, struct.error):
            totals[group]['unsupported_part'] += 1
            continue
        try:
            counts = measure(part)
        except (ValueError, KeyError, IndexError, struct.error):
            totals[group]['unsupported_comparison'] += 1
            continue
        totals[group]['read'] += 1
        totals[group].update(counts)
        if counts:
            groups[group+'_'+release(part.spec)].update(counts)
    rejected = any(c['later'] > c['first_match'] or c['mixed_parts'] for c in totals.values())
    return dict(hypothesis='H-204', status='negative' if rejected else 'open', catia_tested=False,
                cohorts=totals, eligible=groups)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('cohort', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--check', type=Path)
    args = parser.parse_args()
    print(json.dumps(survey(args.folder, json.loads(args.cohort.read_text()),
                            args.manifest.read_text(encoding='utf8'), args.check), indent=2, sort_keys=True))
