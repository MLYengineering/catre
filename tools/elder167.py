"""H-167: a pending edit in a part before R18.

The older form of the specification holds the same marks as the framed one:
a synchronized bit in the marker of every reference and a stale bit in the
flag of every object. This module writes one edit of a length or angle the
way the framed form carries a pending edit: the value, the synchronized bit
of every reference on the way to the part, the stale bit of every object on
that way, and the stale bit of the product node.

It changes no number in the header of the parameter. The framed form gets a
new identifier and another second there. Which numbers of the older header
would correspond is not known, and no CATIA has been shown such a part.
Every copy this module makes is a candidate for a native test and nothing
more.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

from tools import links164, older162
from tools.links164 import Model, serial_of
from tools.older162 import INPUT, REFERENCES, STALE, SYNCED, Stop


ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h167.json'
OUTPUT = 0x08
DRIVER = 'Valby'


class Refused(ValueError):
    pass


def demand(ok, reason):
    if not ok:
        raise Refused(reason)


ERRORS = (Refused, Stop, struct.error)


class Missing(Exception):
    pass


def resolve(model, found, depth=0):
    """The serials a link leads to. A field of another object stands for what that field points to."""
    if depth > len(model.objects):
        raise Missing('cycle')
    if isinstance(found, int):
        return {found}
    if isinstance(found, list):
        return set().union(*(resolve(model, one, depth+1) for one in found)) if found else set()
    if isinstance(found, dict) and 'indirect' in found:
        serial = serial_of(found)
        further = model.record.get(serial, {}).get('links', {}).get(found['field'])
        if further is None:
            raise Missing((serial, found['field']))
        return resolve(model, further, depth+1)
    return set()


def references(model):
    """(serial, field name) -> (field, serials) for every filled reference that is an input or an output."""
    out, missing = {}, []
    for serial, o in model.objects.items():
        if o['lead'] == 3:
            continue
        links = model.record[serial]['links']
        for f in o['fields']:
            if f['type'] in REFERENCES and f['marker'] & (INPUT | OUTPUT) and f['name'] in links:
                try:
                    out[serial, f['name']] = f, resolve(model, links[f['name']])
                except Missing:
                    missing.append((serial, f['name']))
    return out, missing


def plan(model, starts, refs=None):
    """Cleared references and stale objects once the objects in `starts` have changed. The rule of H-102."""
    refs = references(model)[0] if refs is None else refs
    changed, cleared, stale = set(starts), {}, set()
    again = True
    while again:
        again = False
        for key, (f, targets) in refs.items():
            if key in cleared or not f['marker'] & SYNCED:
                continue
            if f['marker'] & INPUT:
                if not targets & changed:
                    continue
                stale.add(key[0])
                changed.add(key[0])
            elif key[0] in stale:
                changed |= targets
            else:
                continue
            cleared[key] = f
            again = True
    return cleared, stale


def consequences(model):
    """Two things the rule demands of any saved state, counted. Needs no plan and no pair.

    An object with an open input counts as changed. So no synchronized input may point at one,
    and none of its outputs may be synchronized.
    """
    refs, _ = references(model)
    open_objects = {k[0] for k, (f, _) in refs.items() if f['marker'] & INPUT and not f['marker'] & SYNCED}
    found = Counter()
    for (serial, _), (f, targets) in refs.items():
        if f['marker'] & INPUT and f['marker'] & SYNCED:
            found['synchronized_inputs'] += 1
            found['of_them_at_an_object_with_an_open_input'] += bool(targets & open_objects)
        if f['marker'] & OUTPUT and serial in open_objects:
            found['outputs_of_objects_with_an_open_input'] += 1
            found['of_them_synchronized'] += bool(f['marker'] & SYNCED)
    found['objects_with_an_open_input'] = len(open_objects)
    return dict(found)


class Part:
    def __init__(self, raw, split=None):
        self.raw = bytes(raw)
        self.split = split or links164.streams
        spec, product = self.split(self.raw)
        demand(spec is not None and spec[:4] in older162.MAGICS, 'not the older form')
        demand(product is not None and self.raw.count(spec) == 1 and self.raw.count(product) == 1, 'streams')
        self.spec_at, self.product_at = self.raw.find(spec), self.raw.find(product)
        self.model, self.product = Model(spec), Model(product)
        roots = self.product.roots()
        self.root = roots[0] if len(roots) == 1 else None
        self.part = self.model.part()
        self.refs, self.missing = references(self.model)


def parameters(raw, split=None):
    """Every length and angle of an older part, and whether this module would edit it."""
    part = raw if isinstance(raw, Part) else Part(raw, split)
    model = part.model
    pending = part.part is not None and model.stale(part.part)
    out = []
    for item in model.parameters():
        serial = item['serial']
        compact = model.reader.b[item['value_at']] != 0xe6
        item.update(set=not compact, compact=compact, editable=False, reason=None, on_the_way=None)
        links = model.record[serial]['links']
        if compact:
            item['reason'] = 'compact real has no fixed-width edit slot'
        elif DRIVER in links:
            item['reason'] = 'driven by a relation'
        elif part.part is None:
            item['reason'] = 'part object not found'
        elif part.root is None:
            item['reason'] = 'product node not found'
        elif pending or part.product.stale(part.root):
            item['reason'] = 'part is already pending'
        else:
            cleared, stale = plan(model, {serial}, part.refs)
            if not cleared:
                item['reason'] = 'nothing depends on it'
            elif part.part not in stale:
                item['reason'] = 'does not reach the part'
            elif any(model.stale(s) for s in stale):
                item['reason'] = 'something on the way is already stale'
            elif any(s in stale for s, _ in part.missing):
                item['reason'] = 'a link on the way is not resolved'
            else:
                item.update(editable=True, on_the_way=len(stale))
        out.append(item)
    return out


def edit(raw, serial, value, split=None):
    """A copy of the part with one length or angle changed and the edit marked as pending."""
    part = Part(raw, split)
    item = next((p for p in parameters(part) if p['serial'] == serial), None)
    demand(item is not None, 'no such parameter')
    demand(item['editable'], item['reason'])
    demand(value == value and abs(value) != float('inf') and value != item['value'], 'value')
    cleared, stale = plan(part.model, {serial}, part.refs)
    out = bytearray(part.raw)
    at = part.spec_at+item['value_at']
    demand(out[at] == 0xe6, 'value slot')
    out[at+1:at+9] = struct.pack('<d', value)
    for f in cleared.values():
        out[part.spec_at+f['marker_at']] &= ~SYNCED & 0xff
    for s in stale:
        out[part.spec_at+part.model.objects[s]['flag_at']] |= STALE
    out[part.product_at+part.product.objects[part.root]['flag_at']] |= STALE
    return bytes(out)


def verify(raw, made, serial, value, split=None):
    """Checks of an edited copy that do not ask the plan."""
    a, b = Part(raw, split), Part(made, split)
    x, y = a.model, b.model
    checks = {}
    checks['same_length_and_same_bytes_outside_the_two_streams'] = len(raw) == len(made) and all(
        raw[i] == made[i] for i in range(len(raw))
        if not a.spec_at <= i < a.spec_at+len(x.reader.b) and not a.product_at <= i < a.product_at+len(a.product.reader.b))
    checks['same_objects_and_links'] = [r for r in x.records] == [r for r in y.records] and \
        list(x.objects) == list(y.objects)
    # Every byte that differs, named by what the reader of the original finds at that place.
    markers = {f['marker_at']: (s, f) for s, o in x.objects.items() for f in o['fields']}
    flags = {o['flag_at']: s for s, o in x.objects.items() if o['lead'] != 3}
    value_at = x.objects[serial]['value_at']
    demand(x.reader.b[value_at] == 0xe6 and y.objects[serial].get('value_at') == value_at
           and y.reader.b[value_at] == 0xe6, 'value slot')
    lost, gained, other = set(), set(), []
    for i in (i for i in range(len(x.reader.b)) if x.reader.b[i] != y.reader.b[i]):
        old, new = x.reader.b[i], y.reader.b[i]
        if value_at < i <= value_at+8:
            continue
        if i in markers and old & SYNCED and new == old & ~SYNCED:
            lost.add((markers[i][0], markers[i][1]['name']))
        elif i in flags and not old & STALE and new == old | STALE:
            gained.add(flags[i])
        else:
            other.append(i)
    checks['every_changed_byte_is_a_value_a_marker_or_a_flag'] = not other
    checks['every_marker_lost_only_its_synchronized_bit_and_every_flag_gained_only_the_stale_bit'] = not other
    p, q = a.product.reader.b, b.product.reader.b
    differing = [i for i in range(len(p)) if p[i] != q[i]]
    checks['product_node_is_stale_and_nothing_else'] = differing == [a.product.objects[a.root]['flag_at']] and \
        q[differing[0]] == p[differing[0]] | STALE
    checks['value_is_the_new_number'] = y.objects[serial]['value'] == value
    checks['part_object_is_stale_with_the_product'] = y.stale(b.part) and b.product.stale(b.root)
    # The property of H-160 that needs no links, with the reader of H-162.
    before = older162.marks(x.reader)
    after = older162.marks(y.reader)
    checks['every_object_with_an_open_input_is_stale'] = None if before.get('not_stale_otherwise') else \
        not after.get('not_stale_otherwise') and after.get('not_stale_with_only_a_feature_list_open', 0) == \
        before.get('not_stale_with_only_a_feature_list_open', 0)
    # Each object that became stale lost the synchronized bit of an input, and each lost bit belongs to one.
    inputs = {s for s, n in lost if a.refs[s, n][0]['marker'] & INPUT}
    checks['every_new_stale_object_has_a_new_open_input_and_the_reverse'] = gained == inputs and \
        {s for s, _ in lost} <= gained
    # What CATIA's own pending saves show without exception: the marks are complete.
    old, new = consequences(x), consequences(y)
    complete = lambda c: not c.get('of_them_at_an_object_with_an_open_input') and not c.get('of_them_synchronized')
    checks['no_synchronized_reference_is_left_at_a_changed_object'] = None if not complete(old) else complete(new)
    restored = bytearray(made)
    restored[a.spec_at+value_at+1:a.spec_at+value_at+9] = raw[a.spec_at+value_at+1:a.spec_at+value_at+9]
    for s, n in lost:
        restored[a.spec_at+a.refs[s, n][0]['marker_at']] |= SYNCED
    for s in gained:
        restored[a.spec_at+x.objects[s]['flag_at']] &= ~STALE & 0xff
    restored[a.product_at+a.product.objects[a.root]['flag_at']] &= ~STALE & 0xff
    checks['undone_by_the_named_places'] = bytes(restored) == bytes(raw)
    return dict(ok=all(v is not False for v in checks.values()), checks=checks, markers=len(lost), flags=len(gained))


def new_value(value):
    return round(value*1.25+1.0, 6) if abs(value) < 1e6 else value/2


def pick(items, count):
    able = [p for p in items if p['editable']]
    seen, out = set(), []
    for p in able:
        key = p['role'], tuple(n for _, n in p['used_by'])
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out[:count] if len(out) >= count else (out+[p for p in able if p not in out])[:count]


def try_part(raw, count=3):
    try:
        part = Part(raw)
        items = parameters(part)
    except ERRORS as exc:
        return dict(read=False, reason=(exc.why if isinstance(exc, Stop) else str(exc))[:40])
    out = dict(read=True, version=part.model.reader.version, scalars=len(items), set=sum(p['set'] for p in items),
               editable=sum(p['editable'] for p in items),
               reasons=dict(Counter(p['reason'] for p in items if p['reason'])), edits=[])
    for p in pick(items, count):
        value = new_value(p['value'])
        row = dict(serial=p['serial'], role=p['role'], old=p['value'], new=value)
        try:
            row.update(verify(raw, edit(raw, p['serial'], value), p['serial'], value))
        except ERRORS as exc:
            row.update(ok=False, refused=str(exc)[:40])
        out['edits'].append(row)
    out['verified'] = sum(e['ok'] for e in out['edits'])
    return out


def survey(folder, count=3):
    total, by_version, reasons, failed, main, saved = Counter(), {}, Counter(), Counter(), Counter(), Counter()
    seen = set()
    for path in sorted(Path(folder).glob('*.CATPart')):
        if path.stat().st_size > older162.LIMIT:
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        try:
            spec, _ = links164.streams(raw)
        except Exception:
            continue
        if spec is None or spec[:4] not in older162.MAGICS:
            continue
        total['parts'] += 1
        found = try_part(raw, count)
        if not found['read']:
            reasons['part not read: '+found['reason']] += 1
            continue
        total['read'] += 1
        row = by_version.setdefault(str(found['version']), Counter())
        row['read'] += 1
        total['edits_tried'] += len(found['edits'])
        total['edits_verified'] += found['verified']
        if found['verified']:
            total['parts_with_a_verified_edit'] += 1
            row['parts_with_a_verified_edit'] += 1
            row['edits_verified'] += found['verified']
        else:
            main[max(found['reasons'], key=found['reasons'].get) if found['reasons'] else 'no length or angle'] += 1
        for e in found['edits']:
            for name, ok in e.get('checks', {}).items():
                failed[name] += ok is False
            if 'refused' in e:
                failed['refused: '+e['refused']] += 1
        reasons.update(found['reasons'])
        # The states CATIA saved itself.
        model = Part(raw).model
        if model.part() is not None:
            c = consequences(model)
            if c.get('objects_with_an_open_input'):
                tag = 'pending_parts' if model.stale(model.part()) else 'other_parts_with_an_open_input'
                saved[tag] += 1
                for k, v in c.items():
                    saved[tag+': '+k] += v
    return dict(all=dict(total), by_version={k: dict(v) for k, v in sorted(by_version.items(), key=lambda kv: int(kv[0]))},
                main_reason_of_parts_without_an_edit=dict(main.most_common()),
                parameters_not_edited=dict(reasons.most_common()), failed_checks={k: v for k, v in failed.items() if v},
                states_catia_saved=dict(saved))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    lst = sub.add_parser('list', help='the lengths and angles of an older part and whether they can be edited')
    lst.add_argument('part', type=Path)
    e = sub.add_parser('edit', help='write one pending edit into a copy. A candidate, not shown to any CATIA')
    e.add_argument('part', type=Path)
    e.add_argument('serial', type=int)
    e.add_argument('value', type=float)
    e.add_argument('output', type=Path)
    srv = sub.add_parser('survey', help='edit and verify up to three parameters of every older part in a folder')
    srv.add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'list':
            print(json.dumps(parameters(args.part.read_bytes()), indent=1))
        elif args.command == 'edit':
            raw = args.part.read_bytes()
            made = edit(raw, args.serial, args.value)
            found = verify(raw, made, args.serial, args.value)
            if not found['ok']:
                parser.exit(2, json.dumps(found, indent=1)+'\n')
            args.output.write_bytes(made)
            print(json.dumps(found, indent=1))
        else:
            print(json.dumps(survey(args.folder), indent=1))
    except ERRORS as exc:
        parser.exit(2, f'refused: {exc}\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
