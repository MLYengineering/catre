"""Read-only R21 Pad/Pocket diagnostics. Retain the Profile when a sketch ID conflicts."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.construct import integer
from catre.foundation import compact
from catre.graph import compact_at, header_id, uint, word
from catre.lineage import attribute, serial_fields
from catre.scope import need
from catre.sections import end_of
from tools import audit83, audit84, di54, profile107, revisions85
from tools.mixed55 import UNSUPPORTED

SPEC = ('member', 'roster', 'header', 'value')
ALL = (*SPEC, 'mode')
NESTED = ('member', 'header', 'value', 'mode')
MISSING = (None, 0, 0xffffffff)


def _members(row, words, key, base):
    """Keep the original ID operands, including nulls, until the comparison."""
    data = row.data
    name, p = word(data, 0, words)
    size, p = compact_at(data, p)
    need(name == key and 0 < size <= (len(data)-p-1)//2 and data[p:p+1] == b'\x81', 'list header')
    p += 1
    start = base + row.link_end - 1 - len(data)
    result = {}
    for _ in range(size):
        ea, p = compact_at(data, p)
        need(ea not in MISSING and ea not in result, 'ambiguous member')
        oid, q = compact_at(data, p)
        result[ea] = (oid, [start+p, start+q])
        p = q
    if key == 'ProfileList':
        need(len(result) == 1 and p == len(data), 'single complete ProfileList')
    return result


def _headers(spec, rows, words):
    ids, spans = {}, {}
    for i, row in rows.items():
        if row.kind == 'CATCatalogManager':
            continue
        start = row.offset + 13
        h = spec.payload[start:end_of(spec.payload, row.offset+7, row.end, 6)]
        ids[i] = header_id(h, words, extended=True)
        if row.kind == 'PRTSketch':
            _, p = word(h, 2, words)
            _, p = word(h, p, words)
            need(uint(h, p+1) == i and h[p+5] == 128, 'R21 sketch stamp')
            p += 11
            if h[1] & 8:
                _, p = compact_at(h, p)
            value, q = compact_at(h, p)
            need(value == ids[i], 'sketch ID location')
            spans[i] = [spec.offset+start+p, spec.offset+start+q]
    return ids, spans


def _modes(region):
    """The object vector includes the roots. The serial and owner vectors do not."""
    v = audit84.vectors(region.payload)
    offsets = {}
    start = region.offset
    for key in audit84.NAMES[:8]:
        offsets[key] = start + 4
        start += 4 + 4*len(v[key])
    slots = defaultdict(list)
    for k, (ea, owner) in enumerate(zip(v['serials'], v['owners'], strict=True)):
        if ea > 0:
            j = len(v['roots']) + k
            a = offsets['objects'] + 4*j
            pos = offsets['owners'] + 4*k
            slots[ea].append((owner, v['objects'][j] & 0xffffffff, [a, a+4], [pos, pos+4]))
    objects = Counter(x & 0xffffffff for x in v['objects'])
    return slots, Counter(v['roots']), Counter(v['sketches']), objects


def conflicts(ids, keys=ALL):
    """Report differences, without voting for an authoritative ID."""
    problems = [f'missing {k}' for k in keys if ids[k] in MISSING]
    if ids['member'] not in MISSING:
        problems.extend(f'member != {k}' for k in keys[1:]
                        if ids[k] not in MISSING and ids[k] != ids['member'])
    return problems


def inspect(raw):
    """Return absolute byte ranges. Malformed framing is outside local ID recovery."""
    regions = read_regions(raw)
    spec = regions[16]
    data = spec.payload
    need(data[83:88] == b'V5R21', 'expected R21 specification')
    rows, words, groups, owners, _, _ = di54.graph(data)
    ids, headers = _headers(spec, rows, words)
    population = Counter(ids.values())
    slots, roots, sketches, mode_ids = _modes(regions[30])
    rosters, paths = {}, []
    for i, op in rows.items():
        if op.kind not in profile107.OPERATIONS:
            continue
        body = owners.get(i)
        item = dict(operation=i, kind=op.kind, body=body, profile=None,
                    member_serial=None, sketch_pick=None, ids={}, spans={}, problems=[])
        paths.append(item)
        problems = item['problems']
        try:
            fields = serial_fields(op, words)
            p = item['profile'] = fields['Profile']
            profile107._profile_key(op, words)
            prior = fields.get('ResultIN')
            need(prior is None or (isinstance(prior, tuple) and prior[1] == 'ResultOUT'),
                 'prior result link')
            need(rows[body].kind in ('MechanicalTool', 'HybridBody') and rows[p].kind == 'Profile'
                 and owners[p] == i and not groups[p] and fields['_FtrList'].count(p) == 1
                 and sorted(fields['_FtrList']) == sorted(groups[i]), 'Profile owner')
            need(attribute(data, op, words, 'Profile')[0] == ids[p] not in MISSING
                 and population[ids[p]] == 1, 'operation Profile ID')
            (sk, pair), = _members(rows[p], words, 'ProfileList', spec.offset).items()
            item['member_serial'] = sk
            if body not in rosters:
                rosters[body] = _members(rows[body], words, '_FtrList', spec.offset)
            roster = rosters[body]
            need(set(roster) == set(groups[body]), 'body membership')
            need(roster[i][0] == ids[i] not in MISSING and population[ids[i]] == 1, 'operation ID')
            nested = profile107._nested_sketch(rows, words, owners, body, roster, i, sk, fields)
            copies = dict(member=pair)
            if nested:
                # The operation list records the serial with a zero separator.
                # There is no independent sketch ID in the body roster.
                item['nested_sketch'] = True
            else:
                copies['roster'] = roster[sk]
            value, span = profile107._profile_value(data, rows[p], words)
            copies.update(header=(ids[sk], headers[sk]),
                          value=(value, [spec.offset + pos for pos in span]), mode=(None, None))
            if len(slots[sk]) == 1:
                owner, oid, span, location = slots[sk][0]
                copies['mode'] = (oid, span)
                item.update(mode_owner=owner, mode_owner_span=location)
                if owner != body:
                    problems.append('mode owner')
                if oid not in MISSING and mode_ids[oid] != 1:
                    problems.append('ambiguous mode ID')
            elif slots[sk]:
                problems.append('ambiguous mode serial')
            if roots[body] != 1 or sketches[sk] != 1:
                problems.append('mode membership')
            item['ids'] = {key: value for key, (value, _) in copies.items()}
            item['spans'] = {key: span for key, (_, span) in copies.items()}
            problems.extend(conflicts(item['ids'], NESTED if nested else ALL))
            if population[ids[sk]] != 1:
                problems.append('ambiguous sketch header')
        except UNSUPPORTED as exc:
            problems.append(str(exc) if isinstance(exc, ValueError) else 'unsupported profile')
    # A conflicting reference must not suppress a valid sibling.
    uses = Counter(item['member_serial'] for item in paths if not item['problems'])
    for item in paths:
        if item['problems']:
            continue
        i, sk = item['operation'], item['member_serial']
        try:
            need(uses[sk] == 1, 'shared sketch')
            result = serial_fields(rows[i], words)['ResultOUT']
            need(rows[result].kind == 'Solid' and owners[result] == i, 'result owner')
            path = dict(operation=i, sketch=sk, result=result)
            scopes, cells = profile107._history(regions[23].payload, rows, words, owners, [path])
            profile107._wire(regions[20].payload, rows, scopes, cells, [path])
            item['sketch_pick'] = sk
        except UNSUPPORTED as exc:
            item['problems'].append(str(exc) if isinstance(exc, ValueError) else 'unsupported history')
    return paths


def _replace(raw, item, keys, new):
    """Fixed-width in-memory control. Verify both the base and the operand width."""
    data = bytearray(raw)
    for key in keys:
        a, b = item['spans'][key]
        old = item['ids'][key]
        if key == 'mode':
            source, replacement = pack('<I', old), pack('<I', new)
        else:
            # K5.7 and K5.9 use five bytes even below 5120.
            encode = integer if b-a == 5 else compact
            source, replacement = encode(old), encode(new)
        need(raw[a:b] == source and len(replacement) == b-a, 'incompatible control ID')
        data[a:b] = replacement
    return bytes(data)


def measure(raw):
    """Keep each damaged trial independent. Reparse every output from its bytes."""
    original = inspect(raw)
    baseline = profile107.inspect(raw)['paths']
    need([(r['operation'], r['profile'], r['sketch_pick']) for r in original] ==
         [(p['operation'], p['profile'], p['sketch']) for p in baseline], 'clean pick disagreement')
    counts = Counter(paths=len(original), documents=int(bool(original)))
    if not original:
        return counts, []
    spec = read_regions(raw)[16]
    rows, words, *_ = di54.graph(spec.payload)
    taken = set(_headers(spec, rows, words)[0].values())
    candidates = {1: range(79, 1, -1), 2: range(5119, 79, -1), 5: range(0x70000001, 0x7fffffff)}
    counts['bodies'] = len({item['body'] for item in original})
    examples = []
    for j, item in enumerate(original):
        need(set(item['ids'].values()) == {baseline[j]['sketch_id']}, 'clean ID disagreement')
        keys_present = NESTED if item.get('nested_sketch') else ALL
        width, = {item['spans'][k][1]-item['spans'][k][0] for k in keys_present[:-1]}
        other = next(x for x in candidates[width] if x not in taken)
        counts[item['kind']] += 1
        counts[f'width_{width}'] += 1
        counts['secondary_body'] += item['body'] != 3
        # Exercise every nonempty subset of the four or five physical copies.
        trials = (keys for n in range(1, len(keys_present)+1) for keys in combinations(keys_present, n))
        for keys in trials:
            changed = _replace(raw, item, keys, other)
            result = inspect(changed)
            row = result[j]
            need(row['profile'] == item['profile'] and row['member_serial'] == item['member_serial']
                 and row['ids'] == {k: other if k in keys else v for k, v in item['ids'].items()},
                 'lost original reference or ID evidence')
            need(result[:j]+result[j+1:] == original[:j]+original[j+1:], 'collateral change')
            if keys == keys_present:
                need(row['sketch_pick'] == item['sketch_pick'] and not row['problems'],
                     'consistent rename changed selection')
                counts['all_five_consistent' if keys_present == ALL else 'all_four_consistent'] += 1
                continue
            need(row['sketch_pick'] is None and row['problems'], 'conflicting pick released')
            counts['conflicts_withheld'] += 1
            counts['unaffected_picks'] += len(result)-1
            for n in range(2, len(keys_present)):
                if len({row['ids'][k] for k in keys_present[:n]}) == 1:
                    counts[f'agree_on_first_{n}'] += 1
            if keys in (('member', 'roster'), ('member', 'roster', 'value')):
                counts['matching_wrong_pair_withheld'] += 1
                need(row['ids']['member'] == row['ids']['roster'] != row['ids']['header']
                     and 'member != header' in row['problems'], 'missed header disagreement')
            if keys == SPEC:
                older = profile107.inspect(changed)['paths'][j]
                need(older['sketch_id'] == other and older['sketch'] == item['sketch_pick']
                     and row['problems'] == ['member != mode'], 'mode isolation')
                counts['four_pass_h107'] += 1
                examples.append(dict(operation=item['operation'], body=item['body'],
                                     profile=item['profile'], sketch=item['member_serial'],
                                     original=item['ids']['member'], replacement=other,
                                     spans=item['spans'], owner=item['mode_owner_span']))
    return counts, examples


def audit(folder):
    total, examples, synthetic = Counter(), {}, Counter()
    for digest, _, raw in audit83.inputs(folder):
        try:
            read_regions(raw)
        except ValueError as exc:
            if str(exc) != 'sequence':
                raise
            total['unsupported_files'] += 1
            continue
        total['readable_files'] += 1
        counts, rows = measure(raw)
        total.update(counts)
        if digest in revisions85.PAIRS['version']:
            examples[digest] = rows[0]
        elif counts['secondary_body']:
            examples[digest] = next(r for r in rows if r['body'] != 3)
    for name in ('K5_7', 'K5_9', 'K5_11', 'K5_12', 'K5_13'):
        raw = (profile107.ROOT/'examples/native'/f'{name}.CATPart').read_bytes()
        counts, _ = measure(raw)
        synthetic.update(counts)
    return dict(catia_tested=False, caaclean=dict(total), examples=examples, synthetic=dict(synthetic))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('path', type=Path)
    cli.add_argument('--audit', action='store_true', help='use the frozen H-083 directory')
    args = cli.parse_args()
    try:
        result = audit(args.path) if args.audit else inspect(args.path.read_bytes())
    except (OSError, *UNSUPPORTED):
        cli.error('unreadable input or unsupported R21 layout')
    print(json.dumps(result, indent=1, allow_nan=False))
