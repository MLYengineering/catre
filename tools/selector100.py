"""H-100: which ordinal base do fixed-width keys of the value block use?

The value block is the 7C0B section behind the object rows of a specification
stream. It holds one group per object row. Each group names attributes by
dictionary keys. A key is one byte below dictionary index 202 and ``32`` with a
32-bit ordinal from there on. This tool walks every group and compares both key
forms without assuming a base.

The group grammar follows section 7.4 of the cadmpeg CATIA V5 specification
(CC BY 4.0, see docs/REFERENCES.md). Two forms are wider here than documented
there: the third byte of an inline value is 80 through 84, and 8D opens a
counted list of values.
"""
import argparse
import collections
import json
import struct
import sys
from pathlib import Path

from catre.graph import tables
from catre.sections import end_of, section
from tools.profile98 import catalog

NAME = 'VPGlobal'
COMPACT = 202
INLINE = range(0x80, 0x85)
ERRORS = (ValueError, IndexError, KeyError, struct.error)
STATE = Path(__file__).resolve().parents[1] / 'state' / 'h100.json'
PRIVATE = ('short_forms', 'wide_forms', 'words')


def fixed(ordinal):
    return b'\x32' + struct.pack('<I', ordinal)


def integer(data, at):
    lead = data[at]
    if lead == 0x80:
        return struct.unpack_from('<I', data, at + 1)[0], at + 5
    if 0x81 <= lead <= 0xd0:
        return lead - 0x80, at + 1
    if 0xd1 <= lead <= 0xe4:
        return (lead - 0xd1) * 256 + data[at + 1] + 1, at + 2
    raise ValueError(f'integer {lead:02x}')


# The one-byte form ends at index 201. The fixed form counts from one.
LAST_COMPACT = 0x34 + 201


def selector(data, at):
    """Return the form of a key, its stored number and the next offset."""
    lead = data[at]
    if lead == 0x32:
        number = struct.unpack_from('<I', data, at + 1)[0]
        if not number:
            raise ValueError('fixed key without an ordinal')
        return 'fixed', number, at + 5
    if 0x34 <= lead <= LAST_COMPACT:
        return 'compact', lead - 0x34, at + 1
    raise ValueError(f'key {lead:02x}')


def value(data, at, inner):
    """Return the offset behind one value packet. Collect selectors inside it."""
    lead = data[at]
    if lead == 0x81:
        return at + 1
    if 0x83 <= lead <= 0x86:
        return integer(data, at + 1)[1]
    if lead == 0x87 and data[at + 1] == 0xe6:
        return at + 10
    if lead == 0x87 and 0xe7 <= data[at + 1] <= 0xe9:
        return at + 2
    if lead in (0x8c, 0x8f):
        kind, number, end = selector(data, at + 1)
        inner.append((at + 1, kind, number))
        return end
    if lead == 0x8d:
        members, at = integer(data, at + 1)
        for _ in range(members - 1):
            at = value(data, at, inner)
        return at
    if lead == 0x8e:
        code = data[at + 1]
        if 0xe8 <= code <= 0xef and data[at + 2] in INLINE:
            return at + 3 + code - 0xe7
        if code == 0xee:
            return at + 10
        if code == 0xe5:
            return at + 6 + struct.unpack_from('<I', data, at + 2)[0]
    if lead == 0xe5:
        return at + 5 + struct.unpack_from('<I', data, at + 1)[0]
    raise ValueError(f'value {lead:02x}')


def shape(packet):
    """Name the form of a value packet without its content."""
    lead = packet[0]
    if lead == 0x8e and 0xe8 <= packet[1] <= 0xef and packet[2] in INLINE:
        return f'8E {packet[1]:02X} inline'
    if lead in (0x87, 0x8e):
        return f'{lead:02X} {packet[1]:02X}'
    return f'{lead:02X}'


def groups(body, count):
    """Walk the block.

    Return one list of (offset, form, number, value) per object row and the
    selectors found inside values as (offset, form, number).
    """
    at, found, inner = 0, [], []
    for _ in range(count):
        pairs, at = integer(body, at)
        keys = []
        for _ in range(pairs - 1):
            kind, number, begin = selector(body, at)
            end = value(body, begin, inner)
            if end > len(body):
                raise ValueError('value exceeds the block')
            keys.append((at, kind, number, body[begin:end]))
            at = end
        found.append(keys)
    if at != len(body):
        raise ValueError('groups do not close the block')
    return found, inner


def split(payload):
    """Return the dictionary, the object rows, the value block and the row count."""
    (low, stop, words), = list(tables(payload))
    best = None
    at = payload.find(b'\x7c\x04', low, stop)
    while at >= 0:
        if payload[at + 6:at + 8] == b'\x7c\x05':
            try:
                rows, last = section(payload, at, stop, words)
            except ERRORS:
                rows = None
            if rows and (best is None or len(rows) > len(best[0])):
                best = rows, last
        at = payload.find(b'\x7c\x04', at + 1, stop)
    if best is None:
        raise ValueError('no object rows')
    rows, last = best
    return words, payload[low:last], payload[last + 6:end_of(payload, last, stop, 11)], len(rows)


def stream(raw):
    for entry in catalog(raw)[0]:
        if entry['type'] == 'CATPrtCont':
            return entry['payload']
    raise ValueError('no part container')


def survey(words, rows, body, count):
    """Count the key forms of one value block. Nothing here assumes a base."""
    if NAME not in words:
        raise ValueError('no ' + NAME)
    index, population = words.index(NAME), len(words)
    found, inner = groups(body, count)
    keys = [key for group in found for key in group]
    wide = collections.Counter(number for _, kind, number, _ in keys if kind == 'fixed')
    short = collections.Counter(number for _, kind, number, _ in keys if kind == 'compact')
    nested = collections.Counter(number for _, kind, number in inner if kind == 'fixed')
    used = wide + nested
    first = {}
    for offset, kind, number in sorted([key[:3] for key in keys] + inner):
        if kind == 'fixed':
            first.setdefault(number, offset)
    order = sorted(first, key=first.get)
    markers = collections.Counter(
        f'{packet[2]:02X}' for *_, packet in keys if shape(packet).endswith('inline'))
    short_forms, wide_forms = {}, {}
    for _, kind, number, packet in keys:
        if kind == 'compact':
            short_forms.setdefault(words[number], collections.Counter())[shape(packet)] += 1
        else:
            wide_forms.setdefault(number, collections.Counter())[shape(packet)] += 1
    return {
        'population': population,
        'index': index,
        'form': 'compact' if index < COMPACT else 'fixed',
        'groups': count,
        'keys': len(keys),
        'compact_keys': sum(short.values()),
        'fixed_keys': sum(wide.values()),
        'fixed_selectors_inside_values': sum(nested.values()),
        'compact': short[index] if index < COMPACT else 0,
        'plus_one': wide[index + 1],
        'same': wide[index],
        'fixed_ordinals': len(used),
        'lowest': min(used) if used else None,
        'highest': max(used) if used else None,
        'highest_compact': max(short) if short else None,
        'compact_keys_from_80': sum(n for number, n in short.items() if number + 0x34 >= 0x80),
        'ordinal_202': used[COMPACT],
        'beyond': sum(n for number, n in used.items() if number > population),
        'at_population': used[population],
        'gapless': bool(used) and sorted(used) == list(range(min(used), max(used) + 1)),
        'first_use_order': order == sorted(order),
        'in_rows': rows.count(fixed(index + 1)) if index >= COMPACT else None,
        'lowest_in_rows': rows.count(fixed(min(used))) if used else None,
        'inline_markers': dict(sorted(markers.items())),
        'value_forms': dict(sorted(collections.Counter(shape(packet) for *_, packet in keys).items())),
        'after': words[index + 1] if index + 1 < population else None,
        'last': words[-1],
        'short_forms': {name: dict(forms) for name, forms in sorted(short_forms.items())},
        'wide_forms': {number: dict(forms) for number, forms in sorted(wide_forms.items())},
        'words': words,
    }


def learn(records):
    """Collect the value forms that each name carries behind a one byte key."""
    table = {}
    for record in records:
        for name, forms in record['short_forms'].items():
            table.setdefault(name, collections.Counter()).update(forms)
    return {name: dict(sorted(forms.items())) for name, forms in sorted(table.items())}


def score(record, table):
    """Compare each fixed key with the forms its name has behind one byte keys.

    A fixed ordinal is read once as index plus one and once as the index. A key
    counts as known when the selected name has a one byte record, and as agreeing
    when that record holds the value form of the key.
    """
    words, result = record['words'], {}
    for base, label in ((1, 'one_based'), (0, 'zero_based')):
        known = agree = 0
        for number, forms in record['wide_forms'].items():
            index = number - base
            name = words[index] if 0 <= index < len(words) else None
            if name in table:
                known += sum(forms.values())
                agree += sum(n for kind, n in forms.items() if kind in table[name])
        result[label] = {'known': known, 'agree': agree}
    return result


def reading(scores, fixed_keys):
    """Name the base under which more fixed keys carry a form of their name."""
    if not fixed_keys:
        return 'compact'
    one, zero = scores['one_based']['agree'], scores['zero_based']['agree']
    return 'one-based' if one > zero else 'zero-based' if zero > one else 'undecided'


def judged(record, table):
    result = {key: item for key, item in record.items() if key not in PRIVATE}
    result['scores'] = score(record, table)
    result['reading'] = reading(result['scores'], record['fixed_keys'])
    return result


def recorded():
    return json.loads(STATE.read_text())['population']['forms_behind_one_byte_keys']


def part(path, table=None):
    """Survey one part against the recorded forms, or against a given table."""
    record = survey(*split(stream(Path(path).read_bytes())))
    return judged(record, recorded() if table is None else table)


def population(folder):
    """Survey every part of a folder that has a value block and the attribute."""
    folder = Path(folder)
    listed = folder / 'index.json'
    releases = json.loads(listed.read_text()) if listed.exists() else {}
    records, open_blocks = [], 0
    for path in sorted(folder.glob('*.CATPart')):
        try:
            pieces = split(stream(path.read_bytes()))
        except ERRORS:
            continue
        if NAME not in pieces[0]:
            continue
        try:
            record = survey(*pieces)
        except ERRORS:
            open_blocks += 1
            continue
        record['digest'] = path.stem[:8]
        record['release'] = releases.get(path.stem, {}).get('release', 'unknown')
        records.append(record)
    table = learn(records)
    return [judged(record, table) for record in records], table, open_blocks


def summary(records, table, open_blocks=0):
    compact = [r for r in records if r['form'] == 'compact']
    wide = [r for r in records if r['form'] == 'fixed']
    keyed = [r for r in records if r['fixed_keys']]
    used = [r for r in records if r['fixed_ordinals']]
    edge = sorted((r for r in records if COMPACT - 1 <= r['index'] <= COMPACT + 1),
                  key=lambda r: (r['index'], r['digest']))
    markers, shapes = collections.Counter(), collections.Counter()
    for r in records:
        markers.update(r['inline_markers'])
        shapes.update(r['value_forms'])

    def total(base, field):
        return sum(r['scores'][base][field] for r in keyed)

    return {
        'schema': 'catre.h100.selector/3',
        'attribute': NAME,
        'parts_with_a_block_and_the_attribute': len(records) + open_blocks,
        'parts_whose_groups_close_the_block': len(records),
        'releases': dict(sorted(collections.Counter(r['release'] for r in records).items())),
        'groups': sum(r['groups'] for r in records),
        'keys': sum(r['keys'] for r in records),
        'compact_keys': sum(r['compact_keys'] for r in records),
        'fixed_keys': sum(r['fixed_keys'] for r in records),
        'fixed_selectors_inside_values': sum(r['fixed_selectors_inside_values'] for r in records),
        'highest_compact_index': max((r['highest_compact'] for r in records
                                      if r['highest_compact'] is not None), default=None),
        # A one byte key is 34 plus the index, so it reaches FD. Half of them lie above 7F.
        'compact_keys_with_byte_80_or_above': sum(r['compact_keys_from_80'] for r in records),
        'parts_with_such_keys': sum(r['compact_keys_from_80'] > 0 for r in records),
        'inline_markers': dict(sorted(markers.items())),
        'parts_with_an_inline_marker_other_than_84': sum(
            any(marker != '84' for marker in r['inline_markers']) for r in records),
        'value_forms_of_all_keys': dict(sorted(shapes.items())),
        'attribute_below_202': {
            'parts': len(compact),
            'parts_with_its_one_byte_key': sum(r['compact'] > 0 for r in compact),
            'keys': sum(r['compact'] for r in compact),
        },
        'attribute_at_202_or_above': {
            'parts': len(wide),
            'parts_with_a_key_of_index_plus_one': sum(r['plus_one'] > 0 for r in wide),
            'parts_with_a_key_of_the_index': sum(r['same'] > 0 for r in wide),
            'parts_with_its_key_in_object_rows': sum(bool(r['in_rows']) for r in wide),
            'word_after_the_attribute': dict(collections.Counter(
                str(r['after']) for r in wide).most_common()),
        },
        'value_forms': {
            'names_with_a_one_byte_record': len(table),
            'parts_with_fixed_keys': len(keyed),
            'one_based': {'known': total('one_based', 'known'), 'agree': total('one_based', 'agree')},
            'zero_based': {'known': total('zero_based', 'known'), 'agree': total('zero_based', 'agree')},
            'parts_reading_one_based': sum(r['reading'] == 'one-based' for r in keyed),
            'parts_reading_zero_based': sum(r['reading'] == 'zero-based' for r in keyed),
            'parts_undecided': sum(r['reading'] == 'undecided' for r in keyed),
        },
        'fixed_ordinals': {
            'parts': len(used),
            'lowest': min((r['lowest'] for r in used), default=None),
            'with_ordinal_202': sum(r['ordinal_202'] for r in records),
            'beyond_the_population': sum(r['beyond'] for r in records),
            'at_the_population': sum(r['at_population'] for r in records),
            'parts_whose_highest_is_the_population': sum(r['highest'] == r['population'] for r in used),
            'parts_without_a_gap': sum(r['gapless'] for r in used),
            'parts_in_first_use_order': sum(r['first_use_order'] for r in used),
            'parts_whose_lowest_is_in_object_rows': sum(bool(r['lowest_in_rows']) for r in used),
            'parts_with_one_byte_keys_up_to_201_and_fixed_from_203': sum(
                r['highest_compact'] == COMPACT - 1 and r['lowest'] == COMPACT + 1 for r in used),
            'last_word_where_the_population_is_used': dict(collections.Counter(
                r['last'] for r in used if r['at_population']).most_common()),
        },
        'boundary': [{key: r[key] for key in (
            'digest', 'release', 'index', 'population', 'compact', 'plus_one', 'same')} for r in edge],
        'forms_behind_one_byte_keys': table,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('path', help='a CATPart, or with --folder a directory of them')
    parser.add_argument('--folder', action='store_true')
    args = parser.parse_args(argv)
    result = summary(*population(args.path)) if args.folder else part(args.path)
    json.dump(result, sys.stdout, indent=1)
    sys.stdout.write('\n')


if __name__ == '__main__':
    main()
