"""Mine rules that hold across public native CATParts and test generated files against them.

Phase 0 acquisition and offline analysis. The corpus stays local. See formats/h097.md.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
import urllib.parse

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'examples/native'
EXAMPLES = ('K5_7.CATPart', 'K5_9.CATPart', 'K5_11.CATPart')
CAP = 40_000_000


def release_of(version):
    """V5R21SP0HF0 -> R21. An empty or foreign string is unknown."""
    hit = re.match(r'V5R(\d+)', version or '')
    return 'R'+hit.group(1) if hit else 'unknown'


def manifest_rows(text):
    """Development parts with a valid container magic. The held-out split is never selected."""
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r['split'] == 'dev' and r['kind'] == 'part' and r['magic_ok'] == 'yes':
            out.append(dict(sha256=r['sha256'], repo=r['repo'], bytes=int(r['size_bytes']),
                            release=release_of(r['detected_version']), version=r['detected_version'],
                            url=r['source_url']))
    return out


def acquire(target, skip=(), cap=CAP, workers=4, only=None):
    """Download the public development parts by digest. Verify each one."""
    from tools import fetch_manifest
    raw = fetch_manifest.get(fetch_manifest.BASE+'corpus-manifest.csv')
    if raw is None:
        raise SystemExit('cannot fetch the manifest')
    rows = [r for r in manifest_rows(raw.decode('utf8')) if r['repo'] not in skip]
    if only:
        rows = [r for r in rows if r['release'] in only]
    wanted = [r for r in rows if r['bytes'] <= cap]
    target.mkdir(parents=True, exist_ok=True)

    def one(r):
        url = urllib.parse.quote(r['url'], safe=':/%')
        return fetch_manifest.fetch(url, target/(r['sha256']+'.CATPart'), r['sha256'])
    with ThreadPoolExecutor(workers) as pool:
        states = list(pool.map(one, wanted))
    index = {r['sha256']: {k: r[k] for k in ('repo', 'release', 'version', 'bytes')}
             for r, state in zip(wanted, states) if state in ('ok', 'cached')}
    (target/'index.json').write_text(json.dumps(index, indent=1, sort_keys=True)+'\n', encoding='utf8')
    return dict(selected=len(rows), over_cap=len(rows)-len(wanted), outcome=dict(Counter(states)),
                skipped_repositories=sorted(skip))


class Unreadable(ValueError):
    """A fixed reason code. The file is counted and skipped."""


def need(ok, code):
    if not ok:
        raise Unreadable(code)


def be(b):
    return int.from_bytes(b, 'big')


def entries(data):
    """Walk the catalog of one CATPart. Accepts gaps, split streams and zero padding at the end.

    Returns name, kind (1 directory, 2 stream), payload, sequence number and parent in catalog order.
    """
    need(data[:8] == b'V5_CFV2\0', 'signature')
    end = data.rfind(b'CB__END\0')
    need(end > 0 and not data[end+8:].strip(b'\0'), 'trailer')
    off = be(data[8:12])
    tail = data[off:end+8]
    need(64 <= off < end and tail[:16] == b'CATIA_V5 CB0001\0' and len(tail) > 160, 'tail')
    p = 64+be(tail[64:68])+87
    out = []
    parent = 1
    while True:
        need(p+2 <= len(tail) and len(out) < 4096, 'name position')
        size = int.from_bytes(tail[p:p+2], 'little')
        field = tail[p+2:p+2+size]
        need(len(field) == size and size >= 4 and size % 2 == 0 and field[-2:] == b'\0\0', 'name')
        text = field[:-2].decode('utf-16le', 'replace')
        p += size+2
        rec = tail[p:]
        need(len(rec) >= 85, 'record')
        count = rec[84]
        length = be(rec[:3])
        need(length == 86+20*count and len(rec) >= 85+20*count, 'extent count')
        kind = be(rec[7:9])
        need(kind in (1, 2), 'entry kind')
        parts = []
        for j in range(count):
            pos, size = be(rec[85+20*j:89+20*j]), be(rec[89+20*j:93+20*j])
            need(64 <= pos and pos+size <= off, 'extent bounds')
            parts.append(data[pos:pos+size])
        out.append((text[1:] if text[:1] in '\x03\x05' else text, kind, b''.join(parts), be(rec[3:7]), parent))
        if p+length+11 == len(tail):
            return out
        parent = be(rec[85+20*count:89+20*count])
        p += length+78


def storage_type(payload):
    """The container type that a CATStorageProperty stream names."""
    hit = re.search(rb'CATUnicodeString.{0,24}?([A-Za-z][A-Za-z0-9_]{2,63})', payload, re.S)
    return hit.group(1).decode('ascii') if hit else None


def catalog(data):
    """Fixed streams and typed containers of one part, in catalog order."""
    rows = entries(data)
    name_of = {seq: name for name, kind, _, seq, _ in rows if kind == 1}
    children = defaultdict(list)
    for name, kind, payload, seq, parent in rows:
        children[parent].append((name, kind, payload, seq))
    containers, streams = [], {}
    for name, kind, payload, seq, parent in rows:
        inside = children.get(seq, ())
        body = [c for c in inside if c[0].startswith('Cont_')]
        if kind == 1 and body:
            kinds = [storage_type(c[2]) for c in inside if c[0] == 'CATStorageProperty']
            containers.append(dict(type=kinds[0] if kinds else None, payload=body[0][2],
                                   companions=sorted(c[0] for c in inside if not c[0].startswith('Cont_'))))
        elif kind == 2 and not name.startswith('Cont_') and not any(
                c[0].startswith('Cont_') for c in children.get(parent, ())):
            where = name_of.get(parent, 'root')
            where = where if where.isalnum() and not where[0].isdigit() else 'document'
            key = f'{where}/{name}'
            if name == 'CATStorageProperty':
                key += ':'+str(storage_type(payload))
            streams[key] = payload
    return containers, streams


def specification(payload):
    """Kinds, roles and decodable field names of every object section of one OSMX stream."""
    from catre.graph import tables
    from catre.lineage import serial_fields
    from catre.sections import section
    if payload[:4] != b'OSMX':
        return None
    found, seen = [], set()
    try:
        for lo, end, words in tables(payload):
            for mark in re.finditer(rb'\x7c\x04....\x7c\x05', payload[lo:end], re.S):
                try:
                    rows, _ = section(payload, lo+mark.start(), end, words)
                except (ValueError, IndexError):
                    continue
                fresh = [r for r in rows if r.offset not in seen]
                seen.update(r.offset for r in fresh)
                found += [(r, words) for r in fresh]
    except (ValueError, IndexError):
        return None
    if not found:
        return None
    kinds = Counter(r.kind for r, _ in found)
    # Role names are dropped from the words. User labels can remain. A rule keeps only words that
    # many files of several producers share.
    labels = {r.role for r, _ in found}
    words = sorted({w for _, vocabulary in found[:1] for w in vocabulary
                    if w not in labels and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{1,47}', w)})
    roles = sorted({f'{r.kind}.{r.role}' for r, _ in found if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{1,47}', r.role)})
    fields = {}
    for row, vocabulary in found:
        slot = fields.setdefault(row.kind, dict(decoded=0, has=Counter()))
        if not row.data:
            continue
        try:
            names = list(serial_fields(row, vocabulary))
        except (ValueError, IndexError, KeyError):
            continue
        slot['decoded'] += 1
        slot['has'].update(names)
    return dict(rows=len(found), kinds=dict(kinds), words=words, roles=roles,
                fields={k: dict(decoded=v['decoded'], has=dict(v['has'])) for k, v in fields.items() if v['decoded']})


HEAD = 16


def signature(data):
    """Everything the rules are mined from. Raises Unreadable below the catalog layer."""
    containers, streams = catalog(data)
    types = [c['type'] for c in containers]
    need(all(types) and len(set(types)) == len(types), 'container types')
    out = dict(containers=types, companions={c['type']: c['companions'] for c in containers},
               streams=sorted(streams),
               heads={key: [len(payload), payload[:HEAD].hex()] for key, payload in streams.items()})
    for c in containers:
        out['heads']['container/'+c['type']] = [len(c['payload']), c['payload'][:HEAD].hex()]
    for label, kind in (('part', 'CATPrtCont'), ('product', 'CATProdCont')):
        body = [c['payload'] for c in containers if c['type'] == kind]
        out[label] = specification(body[0]) if body else None
    return out


def tokens(sig):
    """Presence facts of one signature."""
    out = {'stream:'+s for s in sig['streams']}
    out |= {'container:'+t for t in sig['containers']}
    out |= {f'companion:{t}/{c}' for t, names in sig['companions'].items() for c in names}
    for label in ('part', 'product'):
        spec = sig.get(label)
        if spec:
            out.add(label+':readable')
            out |= {f'{label}.kind:{k}' for k in spec['kinds']}
            out |= {f'{label}.word:{w}' for w in spec.get('words', ())}
            out |= {f'{label}.role:{r}' for r in spec.get('roles', ())}
            out |= {f'{label}.field:{k}.{f}' for k, v in spec['fields'].items() for f in v['has']}
    return out


def before(sig):
    """Ordered pairs of container types."""
    order = sig['containers']
    return {(a, b) for i, a in enumerate(order) for b in order[i+1:]}


RATIOS = ((1, 1), (1, 2), (2, 1), (1, 3), (3, 1), (1, 4), (4, 1))


STRUCTURAL = ('container:', 'stream:', 'companion:', 'part.kind:', 'part.field:', 'part.role:',
              'product.kind:', 'product.field:', 'product.role:')


def mine(population, floor=10, groups=2, wide=3):
    """Rules without exception in a population of (group, signature) pairs.

    A numeric or positional rule needs `floor` supporting files from `groups` groups.
    A conditional rule needs twice the files and `wide` groups, because it is easier to fit by chance.
    """
    total = len(population)
    need(total >= floor, 'population too small')
    sets = [(group, tokens(sig)) for group, sig in population]
    count = Counter(t for _, ts in sets for t in ts)
    universal = sorted(t for t, n in count.items() if n == total)
    held = defaultdict(lambda: [0, set(), None])
    for group, ts in sets:
        for a in ts:
            if a.startswith(('part.kind:', 'container:', 'part:readable')) and count[a] < total:
                slot = held[a]
                slot[0] += 1
                slot[1].add(group)
                slot[2] = set(ts) if slot[2] is None else slot[2] & ts
    conditional = {a: dict(files=slot[0], groups=len(slot[1]),
                           then=sorted(t for t in slot[2] if count[t] < total and t != a))
                   for a, slot in held.items() if slot[0] >= 2*floor and len(slot[1]) >= wide}
    spread_of = defaultdict(set)
    for group, ts in sets:
        for t in ts:
            if t.startswith(STRUCTURAL):
                spread_of[t].add(group)
    vocabulary = sorted(t for t, seen_in in spread_of.items() if len(seen_in) >= groups)
    # Row level. A field that every decoded native row of a kind carries, and all fields ever seen.
    rows = defaultdict(lambda: [0, Counter(), set()])
    for group, sig in population:
        for label in ('part', 'product'):
            for kind, v in ((sig.get(label) or {}).get('fields') or {}).items():
                slot = rows[f'{label}.{kind}']
                slot[0] += v['decoded']
                slot[1].update(v['has'])
                slot[2].add(group)
    fields = {k: dict(rows=n, required=sorted(f for f, c in has.items() if c == n), seen=sorted(has))
              for k, (n, has, seen_in) in rows.items() if n >= 3*floor and len(seen_in) >= groups}
    # Catalog order.
    pair_count, pair_groups = Counter(), defaultdict(set)
    for group, sig in population:
        for pair in before(sig):
            pair_count[pair] += 1
            pair_groups[pair].add(group)
    order = sorted([a, b] for (a, b), n in pair_count.items()
                   if (b, a) not in pair_count and n >= floor and len(pair_groups[(a, b)]) >= groups)
    # Lengths and leading bytes that never vary.
    heads = {}
    for key in sorted({k for _, sig in population for k in sig['heads']}):
        seen = [(group, sig['heads'][key]) for group, sig in population if key in sig['heads']]
        if len(seen) < floor or len({g for g, _ in seen}) < groups:
            continue
        lengths = {v[0] for _, v in seen}
        fixed = {}
        for i in range(HEAD):
            values = {v[1][2*i:2*i+2] for _, v in seen}
            if len(values) == 1 and '' not in values:
                fixed[i] = values.pop()
        if len(lengths) == 1 or fixed:
            heads[key] = dict(files=len(seen), length=lengths.pop() if len(lengths) == 1 else None,
                              bytes={str(i): v for i, v in sorted(fixed.items())})
    # Counts of two kinds in a fixed small ratio.
    relations = []
    kinds = sorted({k for _, sig in population for k in ((sig.get('part') or {}).get('kinds') or {})})
    table = [(group, (sig.get('part') or {}).get('kinds') or {}) for group, sig in population]
    for i, a in enumerate(kinds):
        for b in kinds[i+1:]:
            both = [(g, k[a], k[b]) for g, k in table if a in k and b in k]
            either = sum(1 for _, k in table if a in k or b in k)
            if len(both) < floor or len({g for g, _, _ in both}) < groups or len(both) != either:
                continue
            if len({x for _, x, _ in both}) < 3:
                continue
            for p, q in RATIOS:
                if all(p*x == q*y for _, x, y in both):
                    relations.append(dict(a=a, b=b, a_times=p, b_times=q, files=len(both)))
                    break
    return dict(files=total, universal=universal, conditional=conditional, fields=fields, order=order,
                heads=heads, relations=relations, vocabulary=vocabulary)


def violations(rules, sig):
    """Where one signature leaves the mined rules. A list of [family, statement, support]."""
    mine_tokens = tokens(sig)
    out = [['universal', 'lacks '+t, rules['files']] for t in rules['universal'] if t not in mine_tokens]
    missing = {}
    for a, rule in sorted(rules['conditional'].items()):
        if a in mine_tokens:
            for t in rule['then']:
                if t not in mine_tokens and rule['files'] > missing.get(t, ('', 0))[1]:
                    missing[t] = (a, rule['files'])
    out += [['conditional', f'lacks {t}, present in every native with {a}', n] for t, (a, n) in sorted(missing.items())]
    for label in ('part', 'product'):
        for kind, v in ((sig.get(label) or {}).get('fields') or {}).items():
            rule = rules['fields'].get(f'{label}.{kind}')
            if not rule:
                continue
            for f in rule['required']:
                if v['has'].get(f, 0) < v['decoded']:
                    out.append(['field', f'{label}.{kind} row without {f}', rule['rows']])
            for f in sorted(set(v['has'])-set(rule['seen'])):
                out.append(['field', f'{label}.{kind} row with unseen {f}', rule['rows']])
    pairs = before(sig)
    out += [['order', f'{b} precedes {a}', rules['files']] for a, b in rules['order'] if (b, a) in pairs]
    for key, rule in rules['heads'].items():
        if key not in sig['heads']:
            continue
        length, head = sig['heads'][key]
        if rule['length'] is not None and length != rule['length']:
            out.append(['head', f'{key} has {length} bytes, natives {rule["length"]}', rule['files']])
        for i, value in rule['bytes'].items():
            got = head[2*int(i):2*int(i)+2]
            if got != value:
                out.append(['head', f'{key} byte {i} is {got or "absent"}, natives {value}', rule['files']])
    kinds = (sig.get('part') or {}).get('kinds') or {}
    for r in rules['relations']:
        a, b = kinds.get(r['a']), kinds.get(r['b'])
        if (a is None) != (b is None):
            out.append(['relation', f'{r["a"]} and {r["b"]} occur together in natives', r['files']])
        elif a is not None and r['a_times']*a != r['b_times']*b:
            out.append(['relation', f'{r["a_times"]} x {r["a"]} = {r["b_times"]} x {r["b"]} in natives, '
                        f'here {a} and {b}', r['files']])
    return out


def extract(folder):
    """Signatures of every indexed file. The cache is local and is never committed."""
    import struct
    index = json.loads((folder/'index.json').read_text(encoding='utf8'))
    out = {}
    for digest, meta in sorted(index.items()):
        try:
            sig = signature((folder/(digest+'.CATPart')).read_bytes())
        except Unreadable as exc:
            sig = dict(unreadable=str(exc))
        except (ValueError, IndexError, KeyError, struct.error, RecursionError):
            sig = dict(unreadable='reader_error')
        out[digest] = dict(repo=meta['repo'], release=meta['release'], signature=sig)
    (folder/'signatures.json').write_text(json.dumps(out), encoding='utf8')
    return out


def checked(rules, sig):
    """How many rules of each family apply to one signature. The denominators of `violations`."""
    mine_tokens = tokens(sig)
    out = Counter(universal=len(rules['universal']))
    out['conditional'] = len({t for a, rule in rules['conditional'].items() if a in mine_tokens for t in rule['then']})
    for label in ('part', 'product'):
        for kind, v in ((sig.get(label) or {}).get('fields') or {}).items():
            rule = rules['fields'].get(f'{label}.{kind}')
            if rule:
                out['field'] += len(rule['required'])+len(v['has'])
    pairs = before(sig)
    out['order'] = sum(1 for a, b in rules['order'] if (a, b) in pairs or (b, a) in pairs)
    for key, rule in rules['heads'].items():
        if key in sig['heads']:
            out['head'] += (rule['length'] is not None)+len(rule['bytes'])
    kinds = (sig.get('part') or {}).get('kinds') or {}
    out['relation'] = sum(1 for r in rules['relations'] if r['a'] in kinds or r['b'] in kinds)
    return dict(out)


def novel(rules, sig):
    """Structural facts of one file that fewer than two producers show. Information, not a violation."""
    known = set(rules['vocabulary'])
    return sorted(t for t in tokens(sig) if t.startswith(STRUCTURAL) and t not in known)


def kinds_of(sig):
    return set((sig.get('part') or {}).get('kinds') or ())


def neighbours(population, sig, k=10):
    """The k natives whose sets of object kinds are closest, and what all of them share beyond the file."""
    mine_kinds, mine_tokens = kinds_of(sig), tokens(sig)
    ranked = sorted(((len(mine_kinds ^ kinds_of(other)), i) for i, (_, other) in enumerate(population)
                     if kinds_of(other)))[:k]
    if len(ranked) < k:
        return None
    shared = None
    for _, i in ranked:
        ts = tokens(population[i][1])
        shared = ts if shared is None else shared & ts
    return dict(files=k, groups=len({population[i][0] for _, i in ranked}),
                kind_distance=[ranked[0][0], ranked[-1][0]],
                all_have=sorted(t for t in shared if t not in mine_tokens))


def tally(found):
    return dict(Counter(v[0] for v in found))


def spread(values):
    values = sorted(values)
    return dict(files=len(values), none=sum(v == 0 for v in values), median=values[len(values)//2],
                worst=values[-1]) if values else dict(files=0)


def profile(folder, release='R21'):
    """Mine one release, estimate how the rules carry to an unseen producer, test the shipped files."""
    data = json.loads((folder/'signatures.json').read_text(encoding='utf8'))
    usable = {d: v for d, v in data.items() if 'unreadable' not in v['signature']}
    cohort = [(v['repo'], v['signature']) for v in usable.values() if v['release'] == release]
    # Reports name producers by rank of size. The public manifest holds the repository names.
    size = Counter(g for g, _ in cohort)
    alias = {g: f'producer_{i}' for i, (g, _) in enumerate(sorted(size.items(), key=lambda x: (-x[1], x[0])), 1)}
    cohort = [(alias[g], sig) for g, sig in cohort]
    repos = sorted({g for g, _ in cohort})
    rules = mine(cohort)
    carry = {}
    for repo in repos:
        train = [(g, sig) for g, sig in cohort if g != repo]
        test = [sig for g, sig in cohort if g == repo]
        if len({g for g, _ in train}) < 2 or len(train) < 30:
            continue
        other = mine(train)
        found = [violations(other, sig) for sig in test]
        broken = Counter(v[1] for f in found for v in f)
        carry[repo] = dict(trained_on=len(train), **spread([len(f) for f in found]),
                           by_family=dict(Counter(v[0] for f in found for v in f)),
                           most_broken=[[text, n] for text, n in broken.most_common(5)])
    elsewhere = defaultdict(list)
    for v in usable.values():
        if v['release'] != release:
            elsewhere[v['release']].append(len(violations(rules, v['signature'])))
    examples = {}
    for name in EXAMPLES:
        sig = signature((NATIVE/name).read_bytes())
        found = violations(rules, sig)
        examples[name] = dict(violations=len(found), by_family=tally(found), checked=checked(rules, sig), list=found,
                              not_seen_in_two_producers=novel(rules, sig), nearest=neighbours(cohort, sig))
    readable = Counter(v['release'] for v in usable.values())
    listed = Counter(v['release'] for v in data.values())
    part = sum(1 for _, sig in cohort if sig.get('part'))
    return dict(
        hypothesis='H-097', status='candidate', catia_tested=False, release=release,
        corpus=dict(files=len(data), catalog_readable=len(usable),
                    by_release={k: [readable[k], listed[k]] for k in sorted(listed)},
                    repositories=len({v['repo'] for v in data.values()})),
        cohort=dict(files=len(cohort), repositories={r: sum(g == r for g, _ in cohort) for r in repos},
                    part_specification_readable=part),
        rules=dict(universal=rules['universal'], conditional_antecedents=len(rules['conditional']),
                   conditional_statements=sum(len(v['then']) for v in rules['conditional'].values()),
                   field_kinds=len(rules['fields']),
                   required_fields=sum(len(v['required']) for v in rules['fields'].values()),
                   order=rules['order'], heads=rules['heads'], relations=rules['relations']),
        carry_to_unseen_repository=carry,
        other_releases={k: spread(v) for k, v in sorted(elsewhere.items())},
        examples=examples), rules


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    f = sub.add_parser('fetch', help='phase 0: download public development parts into a local folder')
    f.add_argument('folder', type=Path)
    f.add_argument('--skip-repo', action='append', default=[])
    f.add_argument('--release', action='append', help='for example R21. Repeat for several.')
    f.add_argument('--cap', type=int, default=CAP, help='largest file in bytes')
    e = sub.add_parser('extract', help='compute the local signature cache of a fetched folder')
    e.add_argument('folder', type=Path)
    m = sub.add_parser('mine', help='print the rule report for one release')
    m.add_argument('folder', type=Path)
    m.add_argument('--release', default='R21')
    m.add_argument('--rules', type=Path, help='also write the complete local rule table to a new file')
    c = sub.add_parser('check', help='test one CATPart against the recorded rules, without the corpus')
    c.add_argument('file', type=Path)
    c.add_argument('--rules', type=Path, default=ROOT/'state/h097_rules.json')
    args = cli.parse_args(argv)
    if args.command == 'check':
        try:
            rules = json.loads(args.rules.read_text(encoding='utf8'))
            sig = signature(args.file.read_bytes())
        except (OSError, Unreadable) as exc:
            cli.error(str(exc) if isinstance(exc, Unreadable) else 'cannot read the file')
        found = violations(rules, sig)
        print(json.dumps(dict(release=rules.get('release'), native_files=rules['files'], violations=len(found),
                              by_family=tally(found), checked=checked(rules, sig), list=found,
                              not_seen_in_two_producers=novel(rules, sig), catia_tested=False), indent=1))
        return 0
    if args.command == 'fetch':
        print(json.dumps(acquire(args.folder, skip=tuple(args.skip_repo), cap=args.cap, only=args.release),
                         indent=2))
    elif args.command == 'extract':
        done = extract(args.folder)
        print(json.dumps(dict(files=len(done), unreadable=dict(Counter(
            v['signature']['unreadable'] for v in done.values() if 'unreadable' in v['signature']))), indent=2))
    else:
        report, rules = profile(args.folder, args.release)
        if args.rules:
            rules['release'] = args.release
            with args.rules.open('x', encoding='utf8') as f:
                json.dump(rules, f, indent=0, sort_keys=True)
                f.write('\n')
        print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
