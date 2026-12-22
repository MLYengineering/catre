"""H-100: which ordinal base do fixed-width keys of the value block use?

The value block is the 7C0B section behind the object rows of a specification
stream. Each group of it names attributes by dictionary keys. A key is one
byte below dictionary index 202 and ``32`` with a 32-bit ordinal from there on.
This tool counts both forms across parts without assuming a base.
"""
import argparse
import collections
import json
import re
import struct
import sys
from pathlib import Path

from catre.graph import tables
from catre.sections import end_of, section
from tools.profile98 import catalog

NAME = 'VPGlobal'
COMPACT = 202
# The value program that follows the recurring key: 8E, a 2- or 3-byte integer, 00.
VALUE = rb'\x8e(?:\xea...|\xe9..)\x00'
OPEN = re.compile(rb'\x7c\x04....\x7c\x05', re.S)
FIXED = re.compile(rb'(?=\x32(....))', re.S)


def fixed(ordinal):
    return b'\x32' + struct.pack('<I', ordinal)


def split(payload):
    """Return the dictionary, the object rows and the value block of a stream."""
    (low, stop, words), = list(tables(payload))
    best = None
    for mark in OPEN.finditer(payload, low, stop):
        try:
            rows, last = section(payload, mark.start(), stop, words)
        except (ValueError, IndexError, struct.error):
            continue
        if best is None or len(rows) > len(best[0]):
            best = rows, last
    if best is None:
        raise ValueError('no object rows')
    rows, last = best
    return words, payload[low:last], payload[last + 6:end_of(payload, last, stop, 11)], len(rows)


def stream(raw):
    for entry in catalog(raw)[0]:
        if entry['type'] == 'CATPrtCont':
            return entry['payload']
    raise ValueError('no part container')


def tokens(body, key):
    return len(re.findall(re.escape(key) + VALUE, body, re.S))


def survey(words, rows, body):
    """Count the key forms of one value block. Nothing here assumes a base."""
    if NAME not in words:
        raise ValueError('no ' + NAME)
    index, population = words.index(NAME), len(words)
    found = collections.Counter()
    first = {}
    for match in FIXED.finditer(body):
        value = struct.unpack('<I', match.group(1))[0]
        if COMPACT <= value <= population + 1:
            found[value] += 1
            first.setdefault(value, match.start())
    order = sorted(first, key=first.get)
    record = {
        'population': population,
        'index': index,
        'form': 'compact' if index < COMPACT else 'fixed',
        'compact': tokens(body, bytes((0x34 + index,))) if index < COMPACT else 0,
        'plus_one': tokens(body, fixed(index + 1)),
        'same': tokens(body, fixed(index)),
        'fixed_values': len(found),
        'lowest': min(found) if found else None,
        'highest': max(found) if found else None,
        'value_202': found[COMPACT],
        'beyond': found[population + 1],
        'at_population': found[population],
        'gapless': bool(found) and sorted(found) == list(range(min(found), max(found) + 1)),
        'first_use_order': order == sorted(order),
        'in_rows': rows.count(fixed(index + 1)) if index >= COMPACT else None,
        'lowest_in_rows': rows.count(fixed(min(found))) if found else None,
        'after': words[index + 1] if index + 1 < population else None,
        'last': words[-1],
    }
    record['reading'] = reading(record)
    return record


def reading(record):
    """Name the base that the recurring fixed-width key supports."""
    if record['form'] == 'compact':
        return 'compact'
    if record['plus_one'] > record['same']:
        return 'one-based'
    if record['same'] > record['plus_one']:
        return 'zero-based'
    return 'undecided'


def part(path):
    return survey(*split(stream(Path(path).read_bytes()))[:3])


def population(folder):
    """Summarise every readable part of a folder that has the attribute."""
    folder = Path(folder)
    releases = json.loads((folder / 'index.json').read_text()) if (folder / 'index.json').exists() else {}
    records = []
    for path in sorted(folder.glob('*.CATPart')):
        try:
            record = part(path)
        except (ValueError, IndexError, KeyError, struct.error):
            continue
        record['digest'] = path.stem[:8]
        record['release'] = releases.get(path.stem, {}).get('release', 'unknown')
        records.append(record)
    return records


def summary(records):
    compact = [r for r in records if r['form'] == 'compact']
    wide = [r for r in records if r['form'] == 'fixed']
    edge = sorted((r for r in records if COMPACT - 1 <= r['index'] <= COMPACT + 1),
                  key=lambda r: (r['index'], r['digest']))
    with_fixed = [r for r in records if r['fixed_values']]
    return {
        'schema': 'catre.h100.selector/1',
        'attribute': NAME,
        'parts': len(records),
        'releases': dict(sorted(collections.Counter(r['release'] for r in records).items())),
        'compact_form': {
            'parts': len(compact),
            'parts_with_the_compact_key': sum(r['compact'] > 0 for r in compact),
            'tokens': sum(r['compact'] for r in compact),
        },
        'fixed_form': {
            'parts': len(wide),
            'parts_where_index_plus_one_leads': sum(r['reading'] == 'one-based' for r in wide),
            'parts_where_index_leads': sum(r['reading'] == 'zero-based' for r in wide),
            'undecided': sum(r['reading'] == 'undecided' for r in wide),
            'tokens_index_plus_one': sum(r['plus_one'] for r in wide),
            'tokens_index': sum(r['same'] for r in wide),
            'parts_with_the_key_in_object_rows': sum(bool(r['in_rows']) for r in wide),
            'word_after_the_attribute': dict(collections.Counter(
                str(r['after']) for r in wide).most_common()),
        },
        'fixed_values_in_blocks': {
            'parts': len(with_fixed),
            'lowest_value': min((r['lowest'] for r in with_fixed), default=None),
            'tokens_with_value_202': sum(r['value_202'] for r in records),
            'parts_with_a_value_beyond_the_population': sum(r['beyond'] > 0 for r in records),
            'parts_whose_highest_value_is_the_population': sum(
                r['highest'] == r['population'] for r in with_fixed),
            'parts_without_a_gap': sum(r['gapless'] for r in with_fixed),
            'parts_in_first_use_order': sum(r['first_use_order'] for r in with_fixed),
            'parts_whose_lowest_value_is_in_object_rows': sum(bool(r['lowest_in_rows']) for r in with_fixed),
            'last_word_where_the_population_is_a_key': dict(collections.Counter(
                r['last'] for r in with_fixed if r['at_population']).most_common()),
        },
        'boundary': [{key: r[key] for key in (
            'digest', 'release', 'index', 'population', 'compact', 'plus_one', 'same')} for r in edge],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('path', help='a CATPart, or with --folder a directory of them')
    parser.add_argument('--folder', action='store_true')
    args = parser.parse_args(argv)
    result = summary(population(args.path)) if args.folder else part(args.path)
    json.dump(result, sys.stdout, indent=1)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
