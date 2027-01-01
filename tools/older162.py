"""H-162: read the specification of parts written before the framed form.

The specification stream of a CATPart starts with four letters and a version
number. `OSMX`, version 28 and later, is the framed form the other readers
of this repository handle. `SPEC` (versions 8 to 21), `OSMN` (22 to 24) and
`OSMB` (24 to 26) are one older form: the same objects, fields and markers,
written one after the other without frames and without a dictionary. A name
stands in the text where it is first used and is a one-byte index after that.

The read-only grammar lives in catre._older_records. The link table is
read separately by catre._older_links and surveyed by tools.links164.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

# Existing tools import this grammar from here. The runtime has no tools dependency.
from catre._older_records import (
    BYTES, CLOSED_FROM, END, EXTRA, INPUT, LIMIT, LINK, LIST, MAGICS, NAMES_FROM, NUMBERS,
    RAW_FROM, REAL, REFERENCES, Reader, SCALARS, STALE, STRINGS, SYNCED, Stop, THREE_FROM,
    UNIT_FROM, VALUE_NUMBER, VALUE_REAL, VALUE_STRING, WIDE_FROM, scalars,
)
from tools import profile98


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h162.json'


def specification(raw):
    """The specification stream of a CATPart."""
    streams = {entry['type']: entry['payload'] for entry in profile98.catalog(raw)[0]}
    return streams.get('CATPrtCont')


def open_inputs(o):
    """Names of the filled reference fields of an object that are inputs and not synchronized."""
    return [f['name'] for f in o['fields'] if f['type'] in REFERENCES and f['marker'] & INPUT
            and not f['marker'] & SYNCED and f['operand']]


def marks(reader):
    """The property of H-160 that needs no links: an object with an open input is stale."""
    found = Counter()
    for o in reader.objects:
        if o['lead'] == 3:
            continue
        names = open_inputs(o)
        if not names:
            continue
        found['objects_with_an_open_input'] += 1
        if o['flag'] & STALE:
            found['of_them_stale'] += 1
        elif set(names) == {'_FtrList'}:
            found['not_stale_with_only_a_feature_list_open'] += 1
        else:
            found['not_stale_otherwise'] += 1
    return dict(found)


def survey(folder):
    by_version, reasons, seen = {}, Counter(), set()
    for path in sorted(Path(folder).glob('*.CATPart')):
        if path.stat().st_size > LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            spec = specification(raw)
        except Exception:
            continue
        if spec is None or spec[:4] not in MAGICS:
            continue
        reader = Reader(spec)
        try:
            reader.read()
        except Stop as stop:
            row = by_version.setdefault(str(reader.version), Counter())
            row['parts'] += 1
            reasons[stop.why] += 1
            continue
        row = by_version.setdefault(str(reader.version), Counter())
        row['parts'] += 1
        row['read'] += 1
        row[spec[:4].decode()] += 1
        row['objects'] += len(reader.objects)
        # Replay the original survey's "set" count of binary64 payloads.
        items = scalars(reader)
        for item in items:
            key = 'lengths_and_angles_set' if spec[item['value_at']] == 0xe6 else 'lengths_and_angles_unset'
            row[key] += 1
        row['parts_with_a_set_length_or_angle'] += any(spec[i['value_at']] == 0xe6 for i in items)
        row.update(marks(reader))
    total = Counter()
    for row in by_version.values():
        total.update(row)
    return dict(by_version={k: dict(v) for k, v in sorted(by_version.items(), key=lambda kv: (kv[0] == 'None', kv[0].zfill(3)))},
                all=dict(total), not_read=dict(reasons.most_common()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    lst = sub.add_parser('list', help='the lengths and angles of one part in the older form')
    lst.add_argument('part', type=Path)
    srv = sub.add_parser('survey', help='read every part of the older form in a folder')
    srv.add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'list':
            spec = specification(args.part.read_bytes())
            if spec is None or spec[:4] not in MAGICS:
                parser.exit(2, 'not a part in the older form\n')
            reader = Reader(spec).read()
            print(json.dumps(dict(form=spec[:4].decode(), version=reader.version, objects=len(reader.objects),
                                  parameters=scalars(reader)), indent=1))
        else:
            print(json.dumps(survey(args.folder), indent=1))
    except Stop as stop:
        parser.exit(2, f'not read: {stop.why}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
