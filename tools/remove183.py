"""H-183: take rows out of a part, the way CATIA does.

CATIA does not renumber. Where it removed rows, the serials of the other
rows stay, the count of the part stays at the highest serial ever given,
and a later row gets a serial above it. Lists that named a removed row
hold the rest in the same order. No link leads to a missing row.

    measure    the gaps in the serials of a part
    remove     rows out of a part: their object rows, link rows and display entries

A row can go when nothing that stays leads to it by a single link. A
list loses its entry. A link that has to lead elsewhere is given with
`relink`. Nothing is marked here: the caller knows what changed.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from tools import graft172, rows172
from tools.graft172 import Refused, compact, demand, framed

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h183.json'
SPEC = graft172.SPEC
REFERENCE = 0x17


def measure(spec):
    """How the serials of a part stand: rows, highest serial, count, missing, and links to a missing row."""
    cut = rows172.Spec(spec)
    rows = [cut.row(i) for i in range(len(cut.spans))]
    serials = [o['serial'] for o, _, _, _ in rows]
    have = set(serials)

    def missing(found):
        if isinstance(found, list):
            return sum(missing(one) for one in found)
        if isinstance(found, tuple):
            return missing(found[0])
        return int(isinstance(found, int) and found not in have)

    return dict(rows=len(serials), highest=max(serials), count=cut.count, missing=max(serials)-len(serials),
                rising=serials == sorted(serials),
                links_to_a_missing_row=sum(missing(f) for _, link, _, _ in rows for f in link['links'].values())
                + sum(link['owner'] is not None and link['owner'] not in have for _, link, _, _ in rows))


def entries(tokens, a, b):
    """The entries of a list that stands in [a, b): its count token and (serial, start, end) for each."""
    inside = [t for t in tokens if a <= t.start < b]
    demand(inside and inside[0].kind == 'number', 'a list without a count')
    targets = [t for t in inside if t.kind == 'serial' and t.role == 'target']
    demand(len(targets) == inside[0].value, 'a list holds more than plain references')
    ends = [t.start for t in targets[1:]]+[b]
    return inside[0], [(t.value, t.start, end) for t, end in zip(targets, ends)]


def respec(doc, objects, links, gone):
    """The specification with rows written anew (index -> bytes) and the rows at the indices in `gone` left out."""
    cut, spec = doc.cut, doc.spec

    def section(at, end, spans, rows, code, tail=b''):
        payload, p = bytearray(), at+6
        for i, (a, b) in enumerate(spans):
            if i in gone:
                payload += spec[p:a]
                p = b
            elif i in rows:
                payload += spec[p:a]+rows[i]
                p = b
        payload += spec[p:end]
        return framed(code, bytes(payload))

    first = section(cut.objects_at, cut.objects_end, cut.spans, objects, 4)
    second = section(cut.links_at, cut.links_end, cut.link_spans, links, 8)
    third = spec[cut.visual_at:cut.visual_end]
    if gone:
        try:
            visual = cut.visual()
        except rows172.Stop as exc:
            raise Refused('the display attributes of the rows are not read') from exc
        third = section(cut.visual_at, cut.visual_end, [(a, b) for a, b, _ in visual], {}, 11)
    grown = len(first)+len(second)+len(third)-(cut.visual_end-cut.objects_at)
    return spec[:cut.types_at-4]+pack('<I', cut.directory+grown)+spec[cut.types_at:cut.objects_at]+first+second+third+spec[cut.visual_end:]


def remove(raw, serials, relink=None):
    """A part without these rows. relink: (row, old target) -> new target, for links that have to lead elsewhere.

    Returns the bytes and a report. Serials and the count of the part stay as they are.
    """
    from tools import k24
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    gone, relink = set(serials), dict(relink or {})
    demand(gone <= set(doc.objects), 'a row to take out is not there')
    for s in gone:
        demand(set(doc.below(s)) <= gone, f'{doc.called(s)} owns a row that would stay')
        demand(doc.objects[s]['kind'] not in ('MechanicalPart',) and not doc.objects[s].get('opaque'), 'this row cannot be taken out')
    for (row, old), new in relink.items():
        demand(row in doc.objects and row not in gone and new in doc.objects and new not in gone, 'a link is led to a row that is not there')
    links, objects, shorter, led, emptied = {}, {}, 0, 0, 0
    for s, o in doc.objects.items():
        if s in gone:
            continue
        i = doc.index[s]
        _, link, _, tokens = doc.rows[i]
        pieces, fields = [], []
        for name, found in link['links'].items():
            a, b = link['spans'][name]
            named = doc.serials(found)
            swap = {old: new for (row, old), new in relink.items() if row == s and old in named}
            if swap:
                pieces += [(t.start, t.end, compact(swap[t.value])) for t in tokens
                           if a <= t.start < b and t.kind == 'serial' and t.role == 'target' and t.value in swap]
                led += len(swap)
            left = [t for t in named if t in gone and t not in swap]
            if not left:
                continue
            demand(isinstance(found, list), f'{doc.called(s)}.{name} leads to a row that is taken out')
            count, items = entries(tokens, a, b)
            if count.value == len(left):
                # A list without entries is not written: its name goes too.
                word = max((t for t in tokens if t.kind == 'word' and t.end <= a), key=lambda t: t.end)
                pieces.append((word.start, b, b''))
                # A list of references says in its field that it is empty: E9 and a 4 where a filled one has E8.
                f = next(f for f in o['fields'] if f['name'] == name)
                if f['type'] == REFERENCE and f['mode'] is None:
                    demand(doc.spec[f['marker_at']-1] == 0xe8, 'the field of a list is not in its plain form')
                    fields += [(f['marker_at']-1, f['marker_at'], b'\xe9'), (f['marker_at']+2, f['marker_at']+2, b'\x04')]
                    emptied += 1
            else:
                pieces.append((count.start, count.end, compact(count.value-len(left))))
                pieces += [(p, q, b'') for target, p, q in items if target in gone and target not in swap]
            shorter += 1
        if pieces:
            a, b = doc.cut.link_spans[i]
            links[i] = graft172.rewrite(doc.spec, a, b, [], link['frames'], None, pieces)
        if fields:
            a, b = doc.cut.spans[i]
            objects[i] = graft172.rewrite(doc.spec, a, b, [], o['frames'], None, fields)
    made = k24.assemble(regions, {SPEC: respec(doc, objects, links, {doc.index[s] for s in gone})})
    report = dict(rows_removed=len(gone), kinds=dict(Counter(doc.objects[s]['kind'] for s in gone).most_common()),
                  lists_made_shorter=shorter, lists_left_empty=emptied, links_led_elsewhere=led, rows_before=len(doc.objects),
                  rows_after=len(doc.objects)-len(gone), count=doc.cut.count, catia_tested=False)
    return made, report


def check(raw, made, serials):
    """Checks of a part with rows taken out that read the result anew."""
    before, after = read_regions(raw), read_regions(made)
    a, b = graft172.Doc(before[SPEC].payload), graft172.Doc(after[SPEC].payload)
    gone = set(serials)
    checks = {}
    checks['the_rows_are_gone_and_no_other'] = set(a.objects)-set(b.objects) == gone and set(b.objects) <= set(a.objects)
    checks['the_count_of_the_part_stays'] = b.cut.count == a.cut.count
    found = measure(b.spec)
    checks['serials_rise_and_no_link_leads_to_a_missing_row'] = found['rising'] and found['links_to_a_missing_row'] == 0
    checks['every_other_stream_is_unchanged'] = all(after[i].payload == r.payload for i, r in before.items() if i != SPEC and r.kind == 2)
    same_rows = same_lists = True
    for s in b.objects:
        p, q = a.cut.spans[a.index[s]]
        r, t = b.cut.spans[b.index[s]]
        # A list of references that lost every entry says so in its field, in one byte more.
        empty = [f['name'] for f, g in zip(a.objects[s]['fields'], b.objects[s]['fields'])
                 if f['name'] == g['name'] and f['type'] == REFERENCE and f['mode'] is None and g['mode'] == 4
                 and f['name'] in a.links[s]['links'] and g['name'] not in b.links[s]['links']]
        plain = lambda o: [(f['name'], f['operand'], f['marker'], f['type'], f['tag']) for f in o['fields']]
        same_rows = same_rows and (a.spec[p:q] == b.spec[r:t] if not empty else
                                   (t-r == q-p+len(empty) and plain(a.objects[s]) == plain(b.objects[s])))
        for name, was in a.links[s]['links'].items():
            now = b.links[s]['links'].get(name)
            if isinstance(was, list):
                rest = [x for x in a.serials(was) if x not in gone or (now is not None and x in b.serials(now))]
                same_lists = same_lists and (b.serials(now) if now is not None else []) == rest
    checks['every_object_row_that_stays_is_the_same_but_for_a_list_left_empty'] = same_rows
    checks['every_list_holds_the_rest_in_the_same_order'] = same_lists
    try:
        checks['one_display_entry_for_each_row'] = len(b.cut.visual()) == len(b.objects)
    except rows172.Stop:
        checks['one_display_entry_for_each_row'] = False
    return dict(ok=all(checks.values()), checks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    a = sub.add_parser('measure', help='the gaps in the serials of a part')
    a.add_argument('part', type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(measure(rows172.specification(args.part.read_bytes())), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
