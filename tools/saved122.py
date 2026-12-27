"""H-122: what CATIA rewrites when it saves a generated part.

Compare a generated part with the copy that CATIA saved from it. The
specification is compared by object, attribute name and value, so that a
dictionary in another order does not count as a change. The other containers
are compared by type and byte.

The saved parts hold identifiers of the installation that wrote them. This
module reports names and counts, never a value. It never starts CATIA.
"""
import argparse
import collections
import json
from pathlib import Path
import re
import struct
import sys

from catre.spec_stream import section, tables
from tools import selector100
from tools.profile98 import catalog

SCHEMA = 'catre.saved/1'
SPLIT = re.compile(rb'\xfe(?=[\x34-\xfd]|\x32....)', re.S)
PAIRS = (('l1', 'L1_block.CATPart', 'ladder_l1.CATPart'), ('l2', 'L2_through.CATPart', 'ladder_l2.CATPart'),
         ('l3', 'L3_blind.CATPart', 'ladder_l3.CATPart'), ('k513', 'K5_13.CATPart', 'ladder_k513.CATPart'),
         ('k512', 'K5_12.CATPart', 'ladder_k512.CATPart'), ('k511', 'K5_11.CATPart', 'ladder_k511.CATPart'),
         ('k59', 'K5_9.CATPart', 'ladder_k59.CATPart'))


class Refused(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Refused(reason)


def containers(raw):
    """Payload of each typed container. A type that occurs twice is refused."""
    out = {}
    try:
        entries = catalog(raw)[0]
    except ValueError as exc:
        raise Refused('unreadable_part') from exc
    for entry in entries:
        need(entry['type'] not in out, 'repeated_container_type')
        out[entry['type']] = entry['payload']
    return out


def layout(payload):
    """Dictionary, object rows and value block of a specification, with their offsets."""
    (low, stop, words), = list(tables(payload))
    best, at = None, payload.find(b'\x7c\x04', low, stop)
    while at >= 0:
        if payload[at+6:at+8] == b'\x7c\x05':
            try:
                rows, last = section(payload, at, stop, words)
            except selector100.ERRORS:
                rows = None
            if rows and (best is None or len(rows) > len(best[0])):
                best = rows, last, at
        at = payload.find(b'\x7c\x04', at+1, stop)
    need(best is not None, 'no_object_rows')
    rows, last, first = best
    end = selector100.end_of(payload, last, stop, 11)
    groups, _ = selector100.groups(payload[last+6:end], len(rows))
    return dict(words=words, rows=rows, first=first, last=last, end=end, groups=groups)


def name(words, kind, number):
    index = number if kind == 'compact' else number-1
    need(0 <= index < len(words), 'selector_outside_dictionary')
    return words[index]


def frame(payload, row):
    """Offsets of the attribute frame of one object row."""
    at = row.offset+7+struct.unpack_from('<I', payload, row.offset+9)[0]
    need(payload[at:at+2] == b'\x7c\x07', 'attribute_frame')
    return at+6, at+struct.unpack_from('<I', payload, at+2)[0]


def items(payload, row, words):
    """Attributes of one row as (name, bytes). An item ends at FE before the next selector."""
    low, high = frame(payload, row)
    data, out, at = payload[low:high], [], 0
    for hit in SPLIT.finditer(data):
        out.append(data[at:hit.end()])
        at = hit.end()
    out.append(data[at:])
    named = []
    for item in out:
        if not item.rstrip(b'\xfe'):
            continue
        kind, number, begin = selector100.selector(item, 0)
        # The last item of a row carries the terminator of the frame as well.
        named.append((name(words, kind, number), item[begin:].rstrip(b'\xfe')))
    return named


def renumbered(a, b, remap):
    """True if two byte strings differ only where a one-byte selector follows the new dictionary."""
    return len(a) == len(b) and all(x == y or (0x34 <= x <= 0xfd and remap.get(x-0x34) == y-0x34)
                                    for x, y in zip(a, b))


def specification(before, after):
    """Compare two specification streams by object, attribute name and value."""
    a, b = layout(before), layout(after)
    wa, wb = a['words'], b['words']
    need(len(a['rows']) == len(b['rows']), 'object_count')
    need(len(set(wa)) == len(wa) and len(set(wb)) == len(wb), 'repeated_word')
    remap = {i: wb.index(w) for i, w in enumerate(wa) if w in wb}
    count = collections.Counter()
    changed, reordered, heads = collections.Counter(), collections.Counter(), collections.Counter()
    for ra, rb in zip(a['rows'], b['rows']):
        need((ra.serial, ra.kind, ra.role) == (rb.serial, rb.kind, rb.role), 'object_identity')
        ia, ib = items(before, ra, wa), items(after, rb, wb)
        (la, ha), (lb, hb) = frame(before, ra), frame(after, rb)
        for label, plural, x, y in (('header', 'headers', before[ra.offset:la], after[rb.offset:lb]),
                                    ('suffix', 'suffixes', before[ha:ra.end], after[hb:rb.end])):
            if x != y:
                same = renumbered(x, y, remap)
                heads[f'{plural} that follow the dictionary' if same else f'{plural} changed'] += 1
                if not same:
                    changed[f'{ra.kind}: {label}'] += 1
        left = collections.Counter(ia)
        right = collections.Counter(ib)
        count['attributes'] += len(ia)
        count['identical'] += sum((left & right).values())
        rest_a, rest_b = list((left-right).elements()), list((right-left).elements())
        for key, value in rest_a:
            twin = next((x for x in rest_b if x[0] == key and renumbered(value, x[1], remap)), None)
            if twin is not None:
                rest_b.remove(twin)
                count['identical but for dictionary indices'] += 1
                continue
            other = next((x for x in rest_b if x[0] == key), None)
            if other is not None:
                rest_b.remove(other)
                count['value changed'] += 1
                changed[f'{ra.kind}: {key}'] += 1
            else:
                count['removed'] += 1
                changed[f'{ra.kind}: {key} removed'] += 1
        for key, _ in rest_b:
            count['added'] += 1
            changed[f'{ra.kind}: {key} added'] += 1
        if [k for k, _ in ia] != [k for k, _ in ib] and sorted(k for k, _ in ia) == sorted(k for k, _ in ib):
            reordered[ra.kind] += 1
    block = collections.Counter()
    for ra, ga, gb in zip(a['rows'], a['groups'], b['groups']):
        na = [(name(wa, kind, number), value) for _, kind, number, value in ga]
        nb = [(name(wb, kind, number), value) for _, kind, number, value in gb]
        block['groups'] += 1
        if na == nb:
            block['identical'] += 1
        elif sorted(na) == sorted(nb):
            block['same pairs in another order'] += 1
        else:
            block['changed'] += 1
            for key in sorted({k for k, _ in na} | {k for k, _ in nb}):
                if dict(na).get(key) != dict(nb).get(key):
                    changed[f'{ra.kind}: display {key}'] += 1
    return dict(
        bytes=[len(before), len(after)], objects=len(a['rows']),
        dictionary=dict(words=[len(wa), len(wb)], only_in_input=sorted(set(wa)-set(wb)),
                        only_in_saved=sorted(set(wb)-set(wa)),
                        at_another_index=sum(1 for i, w in enumerate(wa) if remap.get(i, i) != i)),
        attributes=dict(count), heads=dict(heads), rows_with_another_attribute_order=dict(reordered),
        value_block=dict(block), changed=dict(sorted(changed.items())))


def streams(before, after):
    """Compare the typed containers byte by byte."""
    a, b = containers(before), containers(after)
    out = {}
    for kind in sorted(set(a) | set(b)):
        x, y = a.get(kind), b.get(kind)
        if x is None:
            out[kind] = dict(state='added', bytes=len(y))
        elif y is None:
            out[kind] = dict(state='removed', bytes=len(x))
        elif x == y:
            out[kind] = dict(state='identical', bytes=len(x))
        elif len(x) == len(y):
            out[kind] = dict(state='same length', bytes=len(x), bytes_changed=sum(p != q for p, q in zip(x, y)))
        else:
            out[kind] = dict(state='resized', bytes=[len(x), len(y)])
    return out


def compare(before, after):
    """Everything this module says about one pair of parts."""
    a, b = containers(before), containers(after)
    need('CATPrtCont' in a and 'CATPrtCont' in b, 'no_part_container')
    return dict(streams=streams(before, after), specification=specification(a['CATPrtCont'], b['CATPrtCont']))


def survey(folder):
    """Compare every ladder part in a returned folder with its saved copy."""
    folder = Path(folder)
    out = {}
    for key, source, saved in PAIRS:
        if (folder/source).is_file() and (folder/saved).is_file():
            out[key] = compare((folder/source).read_bytes(), (folder/saved).read_bytes())
    need(out, 'no_pair')
    return dict(schema=SCHEMA, pairs=out)


# Two saves of one part by CATIA itself. They show what changes without any difference in content.
NATIVE = (('twin_first_to_resave', 'step1_twin/twin_first.CATPart', 'step1_twin/twin_resave.CATPart'),
          ('edited_to_reopened', 'step3-4_accept/accept_edited.CATPart', 'step3-4_accept/accept_reopened.CATPart'),
          ('reopened_to_fresh', 'step3-4_accept/accept_reopened.CATPart', 'step3-4_accept/accept_fresh.CATPart'),
          ('two_sessions_same_edit', 'step2_ladder/ladder_k513.CATPart', 'step3-4_accept/accept_edited.CATPart'))


def record(root):
    """The measurements of H-122 from the unpacked return of the first native run."""
    root = Path(root)
    native = {key: compare((root/a).read_bytes(), (root/b).read_bytes()) for key, a, b in NATIVE}
    return dict(schema=SCHEMA, hypothesis='H-122', run='2026-12-27-r21sp0',
                generated_to_saved=survey(root/'step2_ladder')['pairs'], native_to_native=native)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    one = sub.add_parser('pair', help='compare one generated part with its saved copy')
    one.add_argument('generated', type=Path)
    one.add_argument('saved', type=Path)
    many = sub.add_parser('ladder', help='compare every pair of a returned ladder folder')
    many.add_argument('folder', type=Path)
    full = sub.add_parser('record', help='print the measurements kept in state/h122.json')
    full.add_argument('root', type=Path, help='the unpacked return, with step1_twin, step2_ladder and step3-4_accept')
    args = cli.parse_args(argv)
    try:
        if args.command == 'pair':
            found = dict(schema=SCHEMA, **compare(args.generated.read_bytes(), args.saved.read_bytes()))
        elif args.command == 'ladder':
            found = survey(args.folder)
        else:
            found = record(args.root)
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read the file')
    print(json.dumps(found, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
