"""H-262. Compare saved ordered support trees to the picks on their makers."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from tools import names190, profile98, reach154


def inputs(manifest, *folders):
    """The two development groups of H-209. Fail closed before parsing."""
    allowed = {r['sha256']: r['bytes'] for r in profile98.manifest_rows(Path(manifest).read_text(encoding='utf8'))
               if 0 < r['bytes'] <= profile98.CAP and re.fullmatch('[a-f0-9]{64}', r['sha256'])}
    seen = set()
    for folder in folders:
        paths = sorted(Path(folder).glob('*.CATPart'))
        if not paths:
            raise ValueError('empty group')
        for path in paths:
            digest = path.stem
            if digest not in allowed or digest in seen or path.stat().st_size != allowed[digest]:
                raise ValueError('unknown, repeated or wrong size')
            seen.add(digest)
            with path.open('rb') as stream:
                raw = stream.read(profile98.CAP+1)
            if sha256(raw).hexdigest() != digest:
                raise ValueError('wrong digest')
            spec, = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont']
            yield folder, digest, reach154.release(spec), raw


def maker(part, tree):
    """Only the binary result of a Chamfer or EdgeFillet. Do not commute other names."""
    if len(tree) == 5 and tree[0] == 'E' and tree[2] is None and part.kind(tree[1]) == 'Solid':
        feature = part.maker(tree[1])
        if part.kind(feature) in ('Chamfer', 'EdgeFillet'):
            return feature
    return None


def identity(part, tree):
    children = tuple(identity(part, t) for t in tree[3:])
    if maker(part, tree) is not None:
        children = tuple(sorted(children, key=repr))
    return tree[:3] + children


def match(pair, sources):
    """Match one source selection, keeping duplicate picks and equal children ambiguous."""
    matches = [(s, order) for s, q in sources.items()
               for order, candidate in (('same', q), ('reverse', q[::-1])) if pair == candidate]
    if len(matches) == 1:
        return matches[0]
    return None, 'ambiguous' if matches else 'missing'


def selections(p, pairs):
    """Index the edges named on actual ribbons. Ownership alone is insufficient."""
    picked = defaultdict(dict)
    for f in p.rows:
        if p.kind(f) in ('Chamfer', 'EdgeFillet'):
            for r in names190.listed(p.link(f, 'RibbonList')):
                for item in names190.listed(p.link(r, 'ObjectList')):
                    e = p.link(item, 'AreteInit') if p.kind(item) == names190.WRAP else item
                    if e in pairs:
                        picked[f][e] = pairs[e]
    return picked


def limits(p, edge):
    label = p.link(edge, 'Label')
    return tuple(tuple(names190.listed(p.link(label, field))) for field in ('_BeginLimits', '_EndLimits'))


def bounds(p, edge):
    return tuple(tuple(p.stored(s) for s in end) for end in limits(p, edge))


def by_limits(p, edge, pair, sources, side, opposite):
    """Tie-break only duplicate, co-directed pieces with a surviving face on the same side."""
    candidates = {s: q for s, q in sources.items() if q == pair or q == pair[::-1]}
    if len(candidates) < 2 or len(set(candidates.values())) != 1 or pair[0] == pair[1]:
        return None
    if next(iter(candidates.values()))[1-side] != opposite:
        return None
    try:
        wanted = bounds(p, edge)
        known = {s: bounds(p, s) for s in candidates}
    except (ValueError, KeyError, TypeError):
        return None
    if not any(wanted) or not all(any(b) for b in known.values()):
        return None
    matches = [s for s, b in known.items() if b == wanted]
    return matches[0] if len(matches) == 1 else None


def witness(p, edge):
    """Read the actual label and maker list, independently of names190.parse."""
    def fields(s):
        data = p.rows[s][0]['fields']
        i = next(i for i, f in enumerate(data) if f['name'] == '_Label')
        return (data[i]['value'], tuple(names190.listed(p.link(s, '_SpecList')))), (data[i]['at'], data[i+1]['at'])

    return tuple(tuple(fields(s) for s in end) for end in limits(p, edge))


def observe(p, spans=None, patterns=None):
    counts = Counter()
    pairs = {}
    wrappers = {p.link(s, 'AreteInit') for s in p.rows if p.kind(s) == names190.WRAP}
    for e in p.rows:
        if p.kind(e) != 'FeatureREDGE':
            continue
        counts['edge rows'] += 1
        try:
            a, b = p.faces_of(e)
        except (ValueError, KeyError, TypeError):
            counts['unreadable or not two faces'] += 1
            continue
        pairs[e] = a, b

    picks = selections(p, pairs)
    on = defaultdict(set)
    for feature, picked in picks.items():
        for edge in picked:
            on[edge].add(p.kind(feature))
    unique = set()
    canonical = {f: {s: tuple(identity(p, x) for x in q) for s, q in items.items()} for f, items in picks.items()}
    for e, pair in pairs.items():
        made = [maker(p, t) for t in pair]
        if not any(m is not None for m in made):
            continue
        counts['generated picks'] += 1
        wrap = 'wrapped' if e in wrappers else 'plain'
        counts['use / '+wrap+(' / ribbon' if e in on else ' / other')] += 1
        if None not in made:
            kinds = '+'.join(p.kind(f) for f in made)
            counts['both / '+kinds+(' / same maker' if made[0] == made[1] else ' / different makers')] += 1
        for j, (m, t) in enumerate(zip(made, pair)):
            if m is None:
                continue
            unique.add(t)
            counts['direct supports'] += 1
            kind = p.kind(m)
            src, order = match(t[3:], picks[m])
            counts[f'direct / {kind} / {wrap} / {order}'] += 1
            if order == 'ambiguous':
                same_orders = {q for q in picks[m].values() if q == t[3:] or q[::-1] == t[3:]}
                if len(same_orders) == 1 and t[3] != t[4]:
                    direction = 'same' if t[3:] in same_orders else 'reverse'
                    counts[f'duplicate order / {kind} / {direction}'] += 1
                chosen = by_limits(p, e, t[3:], picks[m], j, pair[1-j])
                if chosen is not None:
                    left, right = witness(p, chosen), witness(p, e)
                    unpack = lambda w, i: [[entry[i] for entry in end] for end in w]
                    if unpack(left, 0) != unpack(right, 0):
                        raise ValueError('decoded limits agree but label or maker list differs')
                    counts['duplicate resolved by limits'] += 1
                    if spans is not None:
                        spans.append(dict(source=unpack(left, 1), later=unpack(right, 1)))
            if src is not None and kind == 'EdgeFillet':
                counts[f'fillet / {wrap} / {("left", "right")[j]} / {order}'] += 1
            if src is not None and kind == 'Chamfer':
                consumer = '+'.join(sorted(on.get(e, ()))) or 'other'
                counts[f'chamfer use / {wrap} / {consumer} / {order}'] += 1

            children = tuple(identity(p, x) for x in t[3:])
            key, result = match(children, canonical.get(m, {}))
            if (src, order) != (key, result):
                counts[f'identity change / {order} to {result}'] += 1
            if key is not None:
                q = canonical[m][key]
                other = identity(p, pair[1-j])
                survivor = 'generated' if made[1-j] is not None else 'ordinary'
                at = 'kept' if other == q[1-j] else 'swapped' if other == q[j] else 'third face'
                counts[f'side / {survivor} / {at}'] += 1
                if at == 'swapped':
                    counts['swapped use / '+str(p.kind(p.rows[e][1]['owner']))] += 1

            for child in t[3:]:
                earlier = maker(p, child)
                if earlier is None:
                    continue
                inner, direction = match(child[3:], picks[earlier])
                context = 'ribbon' if e in on else 'other'
                label = f'{p.kind(earlier)} in {kind} / {wrap} / {context}'
                counts[f'nested / {label} / outer {order} / inner {direction}'] += 1
                if src is not None and inner is not None:
                    counts['two links resolved'] += 1
                    if patterns is not None:
                        patterns.add((e, src, inner, pair))
    if unique:
        counts['distinct direct trees within files'] = len(unique)
    return counts


def survey(manifest, *folders):
    groups = defaultdict(list)
    totals, files = defaultdict(Counter), defaultdict(Counter)
    spans, patterns = defaultdict(list), defaultdict(set)
    for folder, digest, version, raw in inputs(manifest, *folders):
        groups[folder].append(digest)
        counts = observe(names190.Part.read(raw), spans[version], patterns[version])
        counts['parts'] = 1
        totals[version].update(counts)
        files[version].update(counts.keys())
    return dict(groups=[dict(files=len(group), fingerprint=sha256('\n'.join(sorted(group)).encode()).hexdigest())
                        for group in groups.values()],
                releases={v: dict(counts={k: [n, files[v][k]] for k, n in totals[v].items()},
                                  linked_serial_patterns=len(patterns[v]), limit_label_spans=spans[v])
                          for v in totals})


if __name__ == '__main__':
    if len(sys.argv) != 4:
        sys.exit('python3 -S -m tools.order262 MANIFEST DEV EXTRA')
    print(json.dumps(survey(*sys.argv[1:]), sort_keys=True, indent=2))
