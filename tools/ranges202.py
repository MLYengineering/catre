"""Read-only CATPart range inventory. No path, name or input bytes in reports."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import struct

from catre import scope
from catre.synchro import parts
from tools import pending149, profile98, records165, scalar165

ERRORS = (ValueError, KeyError, IndexError, struct.error)
KINDS = {'CATPrtCont', 'CATProdCont', 'CGMGeom', 'CATMFBRP', 'CATCGRCont'}
EXTENT = struct.Struct('>5I')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def partition(start, stop, spans, missing):
    """Cover [start, stop) once. A named span must be nonempty and cannot overlap."""
    cursor = start
    for a, b, label in sorted(spans):
        require(cursor <= a < b <= stop, 'overlap or out of bounds')
        if a > cursor:
            yield cursor, a, missing
        yield a, b, label
        cursor = b
    if cursor < stop:
        yield cursor, stop, missing


def check_first(tail, gaps):
    """Compare the first record with gaps inferred independently from live descriptors."""
    length, seq = struct.unpack_from('>II', tail, 64)
    count = struct.unpack_from('>I', tail, 64+82)[0]
    require(seq == 1 and length == 86+20*count and count == len(gaps), 'first record shape')
    entries = [EXTENT.unpack_from(tail, 64+86+20*i) for i in range(count)]
    expected = [(a, b-a, b-a, 0, 0) for a, b in gaps]
    require(sorted(entries) == expected, 'first record disagrees with gaps')
    return entries == expected


def layout(data):
    """Cross-check H-098 payloads against logical offsets. Refuse shared physical bytes."""
    catalog, size = struct.unpack_from('>II', data, 8)
    end = catalog+size
    require(64 <= catalog and end <= len(data) and size >= 160, 'catalog bounds')
    tail = data[catalog:end]
    require(tail[-8:] == b'CB__END\0' and profile98.be(tail[-12:-8]) == size
            and profile98.be(tail[31:35]) == end and not data[end:].strip(b'\0'), 'catalog extent')
    rows = profile98.entries(data)
    p = 64+profile98.be(tail[64:68])+87
    active, streams = [], {}
    kinds = {parent: profile98.storage_type(body) for name, _, body, _, parent in rows
             if name == 'CATStorageProperty'}
    for name, kind, body, seq, parent in rows:
        p += 2+int.from_bytes(tail[p:p+2], 'little')
        require(seq not in streams and len(body) == profile98.be(tail[p+13:p+17]), 'stream length or ID')
        extents = []
        for j in range(tail[p+84]):
            a, n, width, pos, _ = EXTENT.unpack_from(tail, p+85+20*j)
            require(n == width and n > 0 and a >= 64 and a+n <= catalog, 'extent length or position')
            active.append((a, a+n, seq))
            extents.append((pos, pos+n, a))
        ordered = sorted(extents)
        cursor = 0
        for lo, hi, a in ordered:
            require(lo == cursor and body[lo:hi] == data[a:a+hi-lo], 'logical extent mismatch')
            cursor = hi
        require(cursor == len(body), 'incomplete stream')
        label = 'directory' if kind == 1 else 'other'
        if name.startswith('Cont_') and kinds.get(parent) in KINDS:
            label = kinds[parent]
        elif name == 'CATPreview':
            label = 'preview'
        streams[seq] = label, body, ordered
        p += profile98.be(tail[p:p+3])+78
    gaps = [(a, b) for a, b, seq in partition(64, catalog, active, None) if seq is None]
    ordered = check_first(tail, gaps)
    return catalog, end, streams, gaps, ordered


def specification(body, totals):
    """Only mark bytes with independently located typed roles. Keep all other bytes opaque."""
    rows, words = pending149.objects(body)
    spans = []
    for row in rows.values():
        if body[row.offset+6] == 3 or row.kind == 'CATCatalogManager':
            totals['short_or_catalog'] += 1
            continue
        totals['ordinary_rows'] += 1
        try:
            head = scalar165._header(body, row)
            refs = records165.references(body, row, words)
            start, _, _ = parts(body, row)
        except ERRORS:
            totals['unsupported_rows'] += 1
            continue
        lo, hi = head.span('ident')
        spans.extend([(start+1, start+2, 'flag'), (lo, hi, 'identifier')])
        for ref in refs:
            spans.append((ref.offset-1, ref.offset+2, 'reference_marker'))
        totals['reference_markers'] += len(refs)
    return list(partition(0, len(body), spans, 'unmapped'))


def chunks(ranges, extents):
    """Translate a complete logical map to physical file offsets even across split fields."""
    k = 0
    for lo, hi, label in ranges:
        while lo < hi:
            start, stop, base = extents[k]
            require(start <= lo < stop, 'logical position')
            cut = min(hi, stop)
            yield base+lo-start, base+cut-start, label, lo
            lo = cut
            if cut == stop:
                k += 1


def inventory(data):
    catalog, end, streams, gaps, ordered = layout(data)
    counts = Counter(files=1, file_bytes=len(data), gaps=len(gaps), files_with_gaps=int(bool(gaps)),
                     unordered_first_records=int(not ordered), nonzero_gaps=sum(any(data[a:b]) for a, b in gaps))
    ranges = [(0, 64, 'header', None, None), (catalog, end, 'catalog', None, None)]
    if end < len(data):
        ranges.append((end, len(data), 'padding', None, None))
    for a, b in gaps:
        ranges.append((a, b, 'inactive', None, None))
    for seq, (label, body, extents) in streams.items():
        counts['split_streams'] += len(extents) > 1
        counts['reverse_physical_order'] += any(a[2] > b[2] for a, b in zip(extents, extents[1:]))
        detail = None
        if label == 'CATPrtCont':
            counts['specifications'] += 1
            local = Counter()
            try:
                detail = specification(body, local)
            except ERRORS:
                counts['unsupported_specifications'] += 1
            else:
                counts.update(local)
        elif label == 'CGMGeom':
            counts['geometry_streams'] += 1
            try:
                frames = [(f.start, f.end, 'framed') for f in scope.allocations(body)]
                detail = list(partition(0, len(body), frames, 'unmapped'))
                counts['geometry_with_frames'] += bool(frames)
                counts['geometry_frames'] += len(frames)
            except ERRORS:
                counts['unsupported_geometry'] += 1
        if detail is None:
            detail = [(0, len(body), 'unmapped')]
        for a, b, tag, logical in chunks(detail, extents):
            ranges.append((a, b, label+'.'+tag, seq, logical))
    counts['files_with_splits'] = int(bool(counts['split_streams']))
    counts['gaps_without_splits_files'] = int(bool(gaps) and not counts['split_streams'])
    ranges.sort()
    cursor = 0
    for a, b, tag, _, _ in ranges:
        require(a == cursor and a < b, 'bad partition')
        counts['bytes.'+tag] += b-a
        cursor = b
    require(cursor == len(data), 'missing bytes')
    return counts, ranges


def survey(folder, manifest):
    allowed = {r['sha256']: r['bytes'] for r in profile98.manifest_rows(manifest.read_text(encoding='utf8'))
               if r['bytes'] <= profile98.CAP and re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    totals = Counter()
    paths = sorted(folder.glob('*.CATPart'))
    for path in paths:
        require(path.stem in allowed and path.stat().st_size == allowed[path.stem],
                'outside development set or size mismatch')
        data = path.read_bytes()
        require(sha256(data).hexdigest() == path.stem, 'digest')
        totals['selected'] += 1
        try:
            counts, _ = inventory(data)
        except ERRORS:
            totals['rejected_files'] += 1
            totals['rejected_bytes'] += len(data)
        else:
            totals.update(counts)
    require(totals['selected'], 'empty input')
    fingerprint = sha256('\n'.join(p.stem for p in paths).encode('ascii')).hexdigest()
    return dict(totals, digest_set=fingerprint)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    one = sub.add_parser('map')
    one.add_argument('part', type=Path)
    batch = sub.add_parser('survey')
    for key in ('manifest', 'initial', 'additional'):
        batch.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.operation == 'map':
        counts, intervals = inventory(args.part.read_bytes())
        result = dict(counts=counts, columns=['start', 'stop', 'class', 'entry', 'logical_start'],
                      ranges=intervals)
    else:
        require(not ({p.stem for p in args.initial.glob('*.CATPart')} &
                     {p.stem for p in args.additional.glob('*.CATPart')}), 'repeated files')
        result = dict(hypothesis='H-202', catia_tested=False, initial=survey(args.initial, args.manifest),
                      additional=survey(args.additional, args.manifest))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
