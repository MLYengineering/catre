"""Read older CGMGeom object journals from the logical stream. No marker search."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import struct
from pathlib import Path

from tools import dev209, profile98
from tools.reach154 import release


def require(ok, message):
    if not ok:
        raise ValueError(message)


def word(data, p):
    require(0 <= p <= len(data)-4, 'word outside stream')
    return int.from_bytes(data[p:p+4], 'little')


def token(data, p):
    """E5 positional mask, also used in the older A8/B5 preface."""
    require(p < len(data), 'missing token')
    tag = data[p]
    p += 1
    if tag >= 128:
        return tag-128, p
    require(tag in range(8, 57, 8), 'unknown token')
    value = 0
    for i in range(3):
        if tag & (8 << i):
            require(p < len(data), 'short token')
            value |= data[p] << (8*i)
            p += 1
    return value, p


@dataclass(frozen=True)
class Journal:
    family: str
    versions: int
    count: int
    listed: tuple
    mode: int
    start: int
    end: int


def header(data):
    require(data[:1] == b'\x01' and word(data, 1) == len(data)-5, 'outer length')
    p = 5
    leads = (b'\x03\0', b'\x0b\0', b'\x01\0')
    first = word(data, p)
    require(0 < first <= len(data)-p-4, 'version length')
    p += 4+first
    # 01 00 can also begin the length of a second string. Test both
    # boundaries and refuse ambiguity instead of hunting for a marker.
    second = word(data, p)
    options = [(v, q) for v, q in ((1, p), (2, p+4+second))
               if (v == 1 or second > 0) and data[q:q+2] in leads
               and q+2 < len(data) and data[q+2] != 0]
    require(len(options) == 1, 'unsupported or ambiguous preface')
    versions, p = options[0]
    lead = data[p:p+2]
    e5 = lead == b'\x03\0'
    count, p = token(data, p+2)
    n, p = token(data, p)
    require(n <= len(data)-p, 'list size')
    ids = []
    for _ in range(n):
        tag, p = token(data, p)
        ids.append(tag)
    require(data[p:p+2] in (b'\x17\0', b'\x17\x01'), 'mode')
    mode = data[p+1]
    p += 2
    if e5:
        require(data[p:p+5] == bytes.fromhex('e50d060100'), 'E5 envelope')
        p += 13
    else:
        require(data[p:p+3] == bytes.fromhex('a8067a'), 'AB envelope')
        p += 11
    size = word(data, p-4)
    require(0 < count <= size//(13 if e5 else 8) and p+size <= len(data), 'journal bounds')
    return Journal('E5' if e5 else 'AB', versions, count, tuple(ids), mode, p, p+size)


def records(data, journal):
    """Yield start, payload start, end, object ID and class. Exhaust to validate."""
    p = journal.start
    seen = set()
    for _ in range(journal.count):
        require(p+8 <= journal.end, 'record header')
        lead, flags, kind = data[p:p+3]
        if journal.family == 'E5':
            width = flags
            require(lead == 0xe5 and (width, kind) in (
                (13, 3), (13, 0x13), (13, 0x43), (13, 0x53), (13, 0x83),
                (13, 0xc3), (15, 0x0b), (15, 0x4b)), 'E5 variant')
            kind = int.from_bytes(data[p+3:p+5], 'little')
            size, ident = word(data, p+5), word(data, p+9)
        else:
            require((lead in (0xb5, 0xa8) and flags in (3, 0x13, 0x83, 0x93))
                    or (lead == 0xb7 and flags == 11), 'AB variant')
            width = {0xb5: 8, 0xa8: 11, 0xb7: 10}[lead]
            size = word(data, p+3) if lead == 0xa8 else data[p+3]
            ident = word(data, p+(7 if lead == 0xa8 else 4))
        end = p+width+size
        require(end <= journal.end and ident not in seen, 'record extent or duplicate ID')
        seen.add(ident)
        yield p, p+width, end, ident, kind
        p = end
    require(p == journal.end, 'unconsumed journal bytes')


def result_tags(data):
    """Read only the result prefix of CATMFBRP versions 10 through 12."""
    def u16(p):
        require(0 <= p <= len(data)-2, 'short count')
        return struct.unpack_from('<H', data, p)[0]
    require(len(data) >= 11, 'short report')
    version = u16(0)
    require(version in (10, 11, 12) and data[2] == 1, 'naming version')
    p = 11
    tags = []
    for _ in range(word(data, 7)):
        require(u16(p) == 2, 'result kind')
        end = p+10+word(data, p+6)
        p += 10
        require(end <= len(data) and u16(p+9) == 4, 'result head')
        p += 16
        p += 2+4*u16(p) if version == 10 else 4+4*word(data, p)
        p += 2+4*u16(p)
        n = u16(p)
        p += 2
        for _ in range(n):
            key = u16(p)
            p += 2
            if key == 4:
                tags.append(word(data, p))
                p += 4
        if version == 12:
            p += 2+4*u16(p)
        require(p == end, 'result boundary')
    return tags


def inspect(data, report=None):
    journal = header(data)
    groups = {}
    counts = Counter(files=1, records=journal.count, journal_bytes=journal.end-journal.start,
                     suffix_bytes=len(data)-journal.end, listed=len(journal.listed))
    counts[f'versions_{journal.versions}'] += 1
    decreases = 0
    previous = None
    for start, payload, _, ident, kind in records(data, journal):
        counts['header_'+str(payload-start)] += 1
        if previous is not None and ident < previous:
            decreases += 1
        previous = ident
        groups[ident] = kind
    target = 0x1f4 if journal.family == 'E5' else 0x5b
    counts['groups'] = sum(k == target for k in groups.values())
    counts['decreases'] = decreases
    counts['files_with_decreases'] = int(decreases > 0)
    counts['resolved_groups'] = sum(groups.get(i) == target for i in journal.listed)
    counts['missing'] = sum(i not in groups for i in journal.listed)
    counts['wrong_class'] = counts['listed'] - counts['missing'] - counts['resolved_groups']
    counts['files_with_missing'] = int(counts['missing'] > 0)
    if report is not None:
        tags = result_tags(report)
        counts['naming_version_'+str(report[0])] += 1
        counts['result_tags'] = len(tags)
        counts['result_groups'] = sum(groups.get(t) == target for t in tags)
        counts['result_missing'] = sum(t not in groups for t in tags)
        counts['result_wrong_class'] = len(tags)-counts['result_groups']-counts['result_missing']
        tagset = set(tags)
        counts['listed_in_report'] = sum(t in tagset for t in journal.listed)
        counts['listed_presence_mismatch'] = sum(
            (groups.get(t) == target) != (t in tagset) for t in journal.listed)
    return journal.family, counts


def survey(group):
    sums = defaultdict(Counter)
    skipped = Counter()
    for path in group.values():
        entries = profile98.catalog(dev209.read(path))[0]
        spec, = [e['payload'] for e in entries if e['type'] == 'CATPrtCont']
        version = release(spec)
        if version not in ('R19', 'R20'):
            skipped[version] += 1
            continue
        data, = [e['payload'] for e in entries if e['type'] == 'CGMGeom']
        report, = [e['payload'] for e in entries if e['type'] == 'CATMFBRP']
        family, counts = inspect(data, report)
        sums[version+'_'+family].update(counts)
    return dict(digest_set=dev209.fingerprint(group), outside_scope=skipped, walks=sums)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    sub.add_parser('map').add_argument('part', type=Path)
    batch = sub.add_parser('survey')
    for key in ('manifest', 'initial', 'additional'):
        batch.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.operation == 'survey':
        a, b = dev209.selection(args.manifest, args.initial, args.additional)
        out = dict(hypothesis='H-210', catia_tested=False, initial=survey(a), additional=survey(b))
    else:
        data = dev209.stream(args.part.read_bytes(), 'CGMGeom')
        j = header(data)
        out = dict(header=vars(j), columns=['start', 'payload_start', 'end', 'id', 'class'],
                   records=list(records(data, j)))
    print(json.dumps(out, indent=2, sort_keys=True))
