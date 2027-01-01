"""H-188: what CATIA writes for every kind of object, from public parts of many producers.

The table of H-176 stands on 28 designs of one macro. This one is made from
the public parts of tools.corpus187, per release, kind and role. A rule counts
the producers behind it, and its false alarms are measured by leaving a whole
producer out.

    judge PART         the findings of one part, by the recorded table. Needs no corpus
    show KIND          what the table holds for a kind, as a writer needs it
    shipped            every shipped generated part against the table
    build              the table and its measurements from the local corpus

Three classes, as in H-176. A contradiction: enough producers hold the kind and
field, they all agree, or agree on a closed set, and the part differs. Weak: the
set is open, or few producers stand behind it. Unknown: not in the table. A
finding is a lead. Only CATIA decides.
"""
import argparse
from collections import Counter, defaultdict
import json
from multiprocessing import Pool
from pathlib import Path
import re
import struct

from catre.synchro import STALE, SYNCED
from tools import rows172, rows187
from tools.older162 import LIST

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h188.json'
ERRORS = (rows187.Stop, struct.error, IndexError, KeyError, ValueError)
RELEASE = re.compile(rb'V5R(\d+)SP')
GROUPS = ('R19', 'R20', 'R21', 'R23+')
NAMED = 3               # producers that must share a name or a value before it is published
PRODUCERS = 5           # producers behind a rule before it may contradict
SHARED = .3             # a part with this share of its stamps in a part of another producer is a copy
NUMBERED = re.compile(r'\.\d+$')
SHIPPED = ('native', 'features', 'ladder', 'ablate')


def group(release):
    """R19, R20 and R21 stand alone. Later releases have few designs each and are pooled."""
    return 'R23+' if int(release[1:]) >= 23 else release


def key(o):
    """Kind, and the role where it says something. A part number or `Length.1` is a name a person gave."""
    kind, role = o['kind'], o['role']
    if kind == role:
        return kind
    return kind+'|*' if kind == 'MechanicalPart' or NUMBERED.search(role) else kind+'|'+role


def target(found, kinds, me):
    if found is None:
        return 'nothing'
    if isinstance(found, tuple):
        return ('own' if found[0] == me else target(found[0], kinds, me))+'.'+found[1]
    if isinstance(found, dict):
        return 'described' if 'described' in found else 'document'
    return kinds.get(found, 'no object')


def behind(o):
    if 'value_type' in o:
        return f'value {o["value_type"]:02x} {o.get("magnitude")}'
    return 'stamp' if 'closing' in o else 'plain'


def filled(f, links):
    """Where the value of a field stands: behind it, in the link row, or nowhere."""
    if links.get(f['name'], []) != []:
        return 'link'
    return 'empty' if f['value'] is None or isinstance(f['value'], (list, bytes)) and not len(f['value']) else 'value'


def state_byte(f, links):
    return filled(f, links)+(' E8' if f['mode'] is None else f' E9 {f["mode"]:02d}')


def main_body(rows, kinds):
    return next((kinds.get(link['links'].get('MainTool')) for o, link in rows if o['kind'] == 'MechanicalPart'), None)


def beside(o, names, links, main, kinds):
    """Two things that are only right together: what a fact is worth depends on another row."""
    if o['kind'] == 'MechanicalPartProperties' and main:
        return f'main body {main}, ResultIN {target(links.get("ResultIN"), kinds, o["serial"])}'
    if o['kind'] == 'PRTSketch':
        return ('LastReportName' if 'LastReportName' in names else 'no LastReportName')+(
            ', geometry' if links.get('bloc_children') else ', no geometry')
    return None


def rows_of(spec):
    doc = rows187.Spec(spec)
    out, bad = [], 0
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except ERRORS:
            bad += 1
            continue
        if not o.get('opaque'):
            out.append((o, link))
    return doc, out, bad


def facts(spec):
    """(key, check, field, value) -> rows, for one part. Also its rows, and the stamps its objects were made at."""
    doc, rows, bad = rows_of(spec)
    kinds = {o['serial']: o['kind'] for o, _ in rows}
    found, stamps, orders = Counter(), set(), Counter()
    main = main_body(rows, kinds)
    for o, link in rows:
        q, links = key(o), link['links']
        if (o.get('third') or 0) > 10**8:
            stamps.add((o['serial'], o['third']))
        found[q, 'rows', '', ''] += 1
        found[q, 'owner', '', 'no owner' if link['owner'] is None else kinds.get(link['owner'], 'no object')] += 1
        found[q, 'behind', '', behind(o)] += 1
        found[q, 'flag', '', o['flag'] & ~STALE] += 1
        found[q, 'position', '', 'position' in link] += 1
        found[q, 'model', '', 'model' in link] += 1
        tag = o.get('tag', 0)
        if 1 <= tag <= len(doc.types):
            found[q, 'record', '', doc.types[tag-1][1].hex()] += 1
        names = tuple(f['name'] for f in o['fields'])
        if 'model' not in link:
            orders[q, names] += 1           # a copy may list only what differs from its original
        context = beside(o, names, links, main, kinds)
        if context:
            found[q, 'with', '', context] += 1
        for f in o['fields']:
            name = f['name']
            found[q, 'type', name, f['type']] += 1
            found[q, 'tag', name, f['tag']] += 1
            found[q, 'marker', name, f['marker'] & ~SYNCED] += 1
            found[q, 'state', name, state_byte(f, links)] += 1
            if f['value'] is not None and not isinstance(f['value'], (list, bytes, tuple)):
                found[q, 'value', name, f['value']] += 1
        for name, leads in links.items():
            for one in leads if isinstance(leads, list) else [leads]:
                found[q, 'target', name, target(one, kinds, o['serial'])] += 1
    many = Counter((q, name) for q, check, name, _ in found if check == 'value')
    for k in [k for k in found if k[1] == 'value' and many[k[0], k[2]] > 4]:
        found[k[0], 'value', k[2], '*many*'] += found.pop(k)
    return found, orders, len(rows), bad, stamps


def catalogues(doc):
    """Catalogue -> the numbers the types of one part give it (H-151: a place in the symbols of the document)."""
    out = defaultdict(set)
    for number, body in doc.types:
        out[body[2:18]].add(number)
    return out


class Table:
    """release -> check of a key and field -> value -> producer -> [rows, designs]."""
    def __init__(self):
        self.held = {}          # group -> (key, check, field) -> value -> producer -> [rows, designs]
        self.orders = {}        # group -> key -> names of a row -> producer -> [rows, designs]
        self.rows = {}          # group -> key -> producer -> [rows, designs]
        self._present = True

    def add(self, release, producer, design, found, orders):
        g = group(release)
        held, shapes, rows = (d.setdefault(g, {}) for d in (self.held, self.orders, self.rows))

        def put(table, at, n):
            e = table.setdefault(at, [0, set()])
            e[0] += n
            e[1].add(design)

        for (q, check, field, value), n in found.items():
            for k in self._keys(q):
                if check == 'rows':
                    put(rows.setdefault(k, {}), producer, n)
                else:
                    put(held.setdefault((k, check, field), {}).setdefault(value, {}), producer, n)
        for (q, names), n in orders.items():
            for k in self._keys(q):
                put(shapes.setdefault(k, {}).setdefault(names, {}), producer, n)
        self._present = False
        return self

    @staticmethod
    def _keys(q):
        """A role also counts for its kind with any role, which stands in for a role the table does not hold."""
        kind = q.split('|')[0]
        return (q,) if q == kind or q.endswith('|*') else (q, kind+'|*')

    def finish(self):
        """Presence of a field follows from the sets of fields."""
        if self._present:
            return self
        for g, shapes in self.orders.items():
            held = self.held[g]
            for k in [k for k in held if k[1] == 'present']:
                del held[k]
            for q, sets in shapes.items():
                names = {n for s in sets for n in s}
                for s, who in sets.items():
                    for producer, (n, designs) in who.items():
                        for name in names:
                            e = held.setdefault((q, 'present', name), {}).setdefault(name in s, {}).setdefault(producer, [0, set()])
                            e[0] += n
                            e[1] |= designs
        self._present = True
        return self

    def plain(self, least=NAMED, without=None):
        """The table as data. Only keys, fields and values that `least` producers share are named.

        without: leave out this producer, to judge its parts by what the others wrote.
        """
        self.finish()
        out = {}
        for g, rows in self.rows.items():
            by_key, table = defaultdict(list), {}
            for (q, check, field), values in self.held[g].items():
                by_key[q].append((check, field, values))
            for q, who in sorted(rows.items()):
                if len(set(who)-{without}) < least:
                    continue
                places = defaultdict(list)
                for names, by in self.orders[g].get(q, {}).items():
                    for i, name in enumerate(names):
                        places[name].append((i, sum(n for n, _ in by.values())))
                e = table[q] = dict(rows=sum(n for p, (n, _) in who.items() if p != without), support=self._size([who], without), fields={})
                shared = {f for check, f, values in by_key[q] if check == 'present' and len(set(values.get(True, ()))-{without}) >= least}
                e['other_fields'] = sum(check == 'present' and f not in shared for check, f, _ in by_key[q])
                for check, field, values in by_key[q]:
                    if field and field not in shared or check == 'value' and ('*many*' in values or len(values) > 4):
                        continue
                    told, rare = {}, []
                    for v, w in values.items():
                        n = len(set(w)-{without})
                        if n >= least:
                            told[self.text(check, v)] = self._size([w], without)
                        elif n:
                            rare.append(w)
                    if rare:
                        told['rare'] = self._size(rare, without)
                    if told:
                        (e['fields'].setdefault(field, {}) if field else e)[check] = told
                e['order'] = sorted(e['fields'], key=lambda f: (sum(i*n for i, n in places[f])/max(1, sum(n for _, n in places[f])), f))
            out[g] = table
        return out

    @staticmethod
    def _size(held, without=None):
        """How many designs and producers."""
        return [len(set().union(*(d for w in held for p, (_, d) in w.items() if p != without))), len({p for w in held for p in w}-{without})]

    @staticmethod
    def text(check, value):
        if check in ('type', 'marker', 'flag'):
            return f'{value:02x}'
        return 'yes' if value is True else 'no' if value is False else repr(value) if check == 'value' else str(value)


def packed(table):
    """The same table, shorter: a check that holds one value wherever it is asked is that value, and a kind
    with one role is written once."""
    def pack(checks, full, skip=()):
        out = {}
        for check, values in checks.items():
            only = next(iter(values)) if len(values) == 1 else None
            if only is None or values[only] != full or only == 'rare':
                out[check] = values
            elif (check, only) not in skip:
                out[check] = only
        return out

    out = {}
    for g, keys in table.items():
        out[g] = {}
        for q, e in keys.items():
            plain = ('rows', 'support', 'fields', 'order', 'other_fields')
            out[g][q] = dict({k: e[k] for k in ('rows', 'support', 'other_fields')},
                             **pack({k: v for k, v in e.items() if k not in plain}, e['support']),
                             fields={f: pack(e['fields'][f], e['support'] if set(e['fields'][f]['present']) == {'yes'} else
                                             e['fields'][f]['present']['yes'], (('present', 'yes'), ('tag', ''))) for f in e['order']})
        for q in [q for q in out[g] if q.endswith('|*')]:
            same = [o for o, e in out[g].items() if o.split('|')[0] == q[:-2] and o != q and e == out[g][q]]
            if same:
                out[g][q] = same[0]
    return out


def unpacked(table):
    def unpack(checks, full):
        return {check: values if isinstance(values, (dict, list, int)) else {values: full} for check, values in checks.items()}

    out = {}
    for g, keys in table.items():
        out[g] = {}
        for q, e in keys.items():
            e = keys[e] if isinstance(e, str) else e
            fields = {}
            for f, x in e['fields'].items():
                present = x.get('present', {'yes': e['support']})
                fields[f] = dict(dict(tag={'': present['yes']}), **unpack(x, present['yes']))
                fields[f]['present'] = present
            out[g][q] = dict(unpack({k: v for k, v in e.items() if k != 'fields'}, e['support']), fields=fields, order=list(e['fields']))
    return out


def judge(spec, table, producers=PRODUCERS):
    """Findings of one part: (class, key, check, field, what it has, what was seen). `table`: as plain() gives it."""
    doc, rows, _ = rows_of(spec)
    found = []
    release = RELEASE.search(spec[:256])
    g = release and group(f'R{int(release[1])}')
    if g not in table:
        return [('unknown', '', 'release', '', str(release and release[0].decode()), 'not in the table')], len(rows)
    known = table[g]
    kinds = {o['serial']: o['kind'] for o, _ in rows}
    main = main_body(rows, kinds)
    held = {q.split('|')[0] for q in known} | {'own', 'no owner', 'no object', 'nothing', 'described', 'document'}
    for numbers in catalogues(doc).values():
        if len(numbers) > 1:
            found.append(('contradiction', '', 'catalogue', '', f'{len(numbers)} numbers for one catalogue', 'one'))
    for o, link in rows:
        q = key(o)
        sure = q in known and (not q.endswith('|*') or q == 'MechanicalPart|*')      # else a mixture of roles: a hint at most
        e = known.get(q) or known.get(q.split('|')[0]+'|*')
        if e is None:
            found.append(('unknown', q, 'kind', '', 'kind', 'not in the table'))
            continue

        def say(check, field, value, values, about=None):
            value = Table.text(check, value)
            if not values or value in values:
                return
            behind_it = max([n for v, (_, n) in values.items() if v != 'rare'], default=0)
            closed = sure and 'rare' not in values and behind_it >= producers
            seen = ', '.join(f'{v} ({d} designs, {n} producers)' for v, (d, n) in
                             sorted(values.items(), key=lambda kv: -kv[1][1])[:4])
            new = about is not None and about.split('.')[0] not in held
            found.append(('unknown' if new else 'contradiction' if closed else 'weak', q, check, field, value, seen))

        links = link['links']
        owner = 'no owner' if link['owner'] is None else kinds.get(link['owner'], 'no object')
        say('owner', '', owner, e['owner'], owner)
        say('behind', '', behind(o), e['behind'])
        say('flag', '', o['flag'] & ~STALE, e['flag'])
        say('position', '', 'position' in link, e['position'])
        if 1 <= o.get('tag', 0) <= len(doc.types):
            say('record', '', doc.types[o['tag']-1][1].hex(), e.get('record', {}))
        names = [f['name'] for f in o['fields']]
        context = beside(o, names, links, main, kinds)
        if context:
            say('with', '', context, e.get('with', {}))
        if 'model' not in link:
            for name, x in e['fields'].items():
                if name not in names:
                    say('present', name, False, x['present'])
        for f in o['fields']:
            x = e['fields'].get(f['name'])
            if x is None:
                found.append(('unknown', q, 'present', f['name'], 'yes', f'no field that {NAMED} of {e["support"][1]} producers share'))
                continue
            say('type', f['name'], f['type'], x.get('type'))
            say('tag', f['name'], f['tag'], x.get('tag'))
            say('marker', f['name'], f['marker'] & ~SYNCED, x.get('marker'))
            say('state', f['name'], state_byte(f, links), x.get('state'))
            if f['value'] is not None and not isinstance(f['value'], (list, bytes, tuple)):
                say('value', f['name'], f['value'], x.get('value'))
        for name, leads in links.items():
            x = e['fields'].get(name)
            for one in (leads if isinstance(leads, list) else [leads]) if x else ():
                t = target(one, kinds, o['serial'])
                say('target', name, t, x.get('target'), t)
    return found, len(rows)


def summary(found, rows):
    classes = Counter(f[0] for f in found)
    stage = ('contradiction', 'weak', 'unknown')
    detail = Counter(found)
    return dict(rows=rows, **{s: classes[s] for s in stage},
                detail=[dict(found=c, object=q, check=check, field=field, here=here, seen=seen, rows=n)
                        for (c, q, check, field, here, seen), n in
                        sorted(detail.items(), key=lambda kv: (stage.index(kv[0][0]), -kv[1], kv[0][1:4]))])


# the measurement of false alarms

def left_out(table, producers=(1, 2, 3, 4, 5, 6, 8, 10), closed=(1, NAMED)):
    """Every producer against the table of all others, counted from the sets alone.

    A value that only one producer wrote is a false alarm of a check that `n` other producers hold. closed: how
    many of the others must share each value they wrote before the set of values counts as closed. 1 is no
    demotion at all. The producer left out takes no part in that decision.
    """
    table.finish()
    out = {}
    for g, held in table.held.items():
        rows, worst, kinds = Counter(), {}, defaultdict(set)
        for q, who in table.rows[g].items():
            if not q.endswith('|*') or q == 'MechanicalPart|*':
                rows.update({p: n for p, (n, _) in who.items()})
            if '|' not in q or q.endswith('|*'):
                kinds[q.split('|')[0]] |= set(who)
        alarms, per, checks, never = defaultdict(Counter), defaultdict(Counter), defaultdict(set), Counter()
        for (q, check, field), values in held.items():
            if check == 'model' or '*many*' in values or q.endswith('|*') and q != 'MechanicalPart|*':
                continue
            for value, who in values.items():
                if len(who) != 1:
                    continue
                (p, (n, _)), = who.items()
                lead = value.split('.')[0] if check in ('owner', 'target') else None
                if lead in kinds and len(kinds[lead]-{p}) < NAMED:
                    continue                    # a kind the others do not hold is unknown, not wrong
                others = [len(set(w)-{p}) for v, w in values.items() if set(w)-{p}]
                for t in producers:
                    for c in closed:
                        if not others or max(others) < t or min(others) < c:
                            continue
                        if check == 'present' and value is True:
                            never[t, c] += n
                            continue
                        alarms[t, c][check] += n
                        per[t, c][p] += n
                        checks[t, c].add((q, check, field))
                        if (t, c) == (PRODUCERS, NAMED):
                            worst[q, check, field, p] = n
        total = sum(rows.values())
        out[g] = dict(rows=total, producers=len(rows), grid=[])
        for t, c in sorted(alarms):
            rate = sorted(1000*per[t, c][p]/rows[p] for p in rows)
            out[g]['grid'].append(dict(
                producers=t, closed=c, contradictions=sum(alarms[t, c].values()),
                per_1000_rows=round(1000*sum(alarms[t, c].values())/total, 2), median_producer=round(rate[len(rate)//2], 2),
                producers_without=sum(r == 0 for r in rate), checks=len(checks[t, c]),
                by_check=dict(alarms[t, c].most_common()), fields_never_seen=never[t, c]))
        most = Counter()
        for (q, check, field, p), n in worst.items():
            if len(table.rows[g][q]) >= NAMED and (not field or len(held[q, 'present', field].get(True, ())) >= NAMED):
                most[q, check, field] += n
        out[g]['most'] = [[*k, n] for k, n in most.most_common(12)]
    return out


def beside_session(table, session=None):
    """The table against what CATIA wrote in our own session (H-176, 28 designs): a producer nobody derived it from."""
    session = session or json.loads((ROOT/'state/h176.json').read_text(encoding='utf8'))['table']['R21']
    asked, off, detail = Counter(), Counter(), []

    def say(q, check, field, here, values):
        if not values or 'rare' in values or max(n for _, n in values.values()) < PRODUCERS:
            return
        asked[check] += 1
        if set(here)-set(values):
            off[check] += 1
            detail.append([q, check, field, sorted(set(here)-set(values))])

    for q, s in session.items():
        kind, _, role = q.partition('|')
        name = key(dict(kind=kind, role=role or kind))
        e = table['R21'].get(name) or table['R21'].get(kind+'|*')
        if e is None:
            continue
        say(q, 'owner', '', s['owned_by'], e['owner'])
        mine = {f['name']: f for f in s['fields']}
        for f, x in e['fields'].items():
            m = mine.get(f)
            say(q, 'present', f, ['no'] if m is None else ['yes']+['no']*bool(m['missing_rows']), x['present'])
            if m:
                say(q, 'type', f, m['type'], x.get('type'))
                say(q, 'tag', f, [t for t in m['tag']], x.get('tag'))
                say(q, 'marker', f, {f'{int(v, 16) & ~SYNCED:02x}' for by in m['marker'].values() for v in by}, x.get('marker'))
                say(q, 'target', f, [t for t in m['leads_to'] if not t.startswith('field ')], x.get('target'))
    return dict(rules_asked=dict(asked), rules_broken=dict(off), detail=detail)


def differ(table, a, b):
    """What two releases do differently where the sets of both are closed: [key, check, field, in a, in b]."""
    out = []
    for q in sorted(set(table[a]) & set(table[b])):
        x, y = table[a][q], table[b][q]
        if min(x['support'][1], y['support'][1]) < NAMED:
            continue
        for f in sorted(set(x['fields']) ^ set(y['fields'])):
            there, other = (x, y) if f in x['fields'] else (y, x)
            if not other['other_fields'] and set(there['fields'][f]['present']) == {'yes'}:
                out.append([q, 'field', f, 'always' if there is x else 'never', 'never' if there is x else 'always'])
        pairs = [('', c, x.get(c), y.get(c)) for c in ('owner', 'behind', 'record', 'flag', 'with')]
        pairs += [(f, c, x['fields'][f].get(c), y['fields'][f].get(c)) for f in sorted(set(x['fields']) & set(y['fields']))
                  for c in ('type', 'tag', 'marker', 'value')]
        for f, check, left, right in pairs:
            if left and right and 'rare' not in left and 'rare' not in right and not set(left) & set(right):
                out.append([q, check, f, sorted(left), sorted(right)])
    return out


def compared(table, a, b):
    """How much two releases agree: type, tag and marker of every field that both hold with a closed set."""
    keys = [q for q in table[a] if q in table[b] and (not q.endswith('|*') or q == 'MechanicalPart|*')]
    asked = same = always = 0
    for q in keys:
        x, y = table[a][q]['fields'], table[b][q]['fields']
        for f in set(x) & set(y):
            always += set(x[f]['present']) == set(y[f]['present']) == {'yes'}
            for check in ('type', 'tag', 'marker'):
                left, right = x[f].get(check), y[f].get(check)
                if left and right and 'rare' not in left and 'rare' not in right:
                    asked += 1
                    same += set(left) == set(right)
    return dict(keys=len(keys), compared=asked, same=same, always_in_both=always)


# the corpus

def _facts(k):
    from tools import corpus187
    try:
        spec = corpus187.spec(k)
        numbers = catalogues(rows187.Spec(spec)) if spec[:4] == b'OSMX' else {}
        return k, facts(spec), numbers
    except ERRORS:
        return k, None, None


def owners(read, held):
    """Producer of every part, where a copy of another producer's part counts for the lower number."""
    where = defaultdict(set)
    for k, (_, _, _, _, stamps) in read.items():
        for s in stamps:
            where[s].add(held[k]['producer'])
    out = {}
    for k, (_, _, _, _, stamps) in read.items():
        shared = Counter(p for s in stamps for p in where[s])
        out[k] = min([p for p, n in shared.items() if n >= SHARED*len(stamps)]+[held[k]['producer']])
    return out


def gather(processes=2):
    """The table of every public part of R19 and later that reads, its scope, and the producer of each part."""
    from tools import corpus187
    held = {k: r for k, r in corpus187.parts().items() if r['release'] not in ('R17', 'R18')}
    with Pool(processes) as pool:
        got = pool.map(_facts, sorted(held), chunksize=8)
    read = {k: f for k, f, _ in got if f}
    who, table, scope = owners(read, held), Table(), defaultdict(lambda: [0, set(), set(), 0, 0])
    numbers, seen = Counter(), defaultdict(Counter)
    for k, f, cats in got:
        if not f:
            continue
        r = held[k]
        table.add(r['release'], who[k], r['design_number'], f[0], f[1])
        s = scope[group(r['release'])]
        s[0] += 1
        s[1].add(r['design_number'])
        s[2].add(who[k])
        s[3] += f[2]
        s[4] += f[3]
        numbers[all(len(n) == 1 for n in cats.values()) and len({min(n) for n in cats.values()}) == len(cats)] += 1
        if group(r['release']) == 'R21':
            for catalogue, n in cats.items():
                seen[catalogue.hex()][min(n)] += 1
    return table, dict(parts_read=len(read), parts_not_cut=len(held)-len(read), parts_counted_under_another_producer=sum(
        who[k] != held[k]['producer'] for k in read), one_number_per_catalogue=[numbers[True], sum(numbers.values())],
        numbers_in_r21={c: {str(n): parts for n, parts in by.most_common()} for c, by in seen.items() if sum(by.values()) >= 300},
        scope={g: dict(parts=a, designs=len(b), producers=len(c), rows=d, rows_not_read=e) for g, (a, b, c, d, e) in
               sorted(scope.items())}), who, held


def build():
    table, scope, who, held = gather()
    plain = table.plain()
    return dict(
        schema='catre.table/2', hypothesis='H-188', status='candidate', catia_tested=False, scope=scope,
        left_out=left_out(table), left_out_again=left_out_again(table, who, held),
        beside_session=beside_session(plain), reordered=reordered(who, held),
        differ={f'{a} {b}': differ(plain, a, b) for a, b in (('R19', 'R21'), ('R20', 'R21'), ('R21', 'R23+'))},
        shipped={name: {k: v for k, v in summary(*judge(spec, plain)).items() if k != 'detail'} for name, spec in shipped()},
        table=packed(plain))


def _again(job):
    from tools import corpus187
    k, without = job
    found, rows = judge(corpus187.spec(k), _again.tables[without])
    return rows, Counter(f[2] for f in found if f[0] == 'contradiction')


def left_out_again(table, who, held, g='R20', processes=2):
    """The same false alarms by another way: a table written without the producer, and judge() on each of its parts."""
    keep = [k for k in sorted(who) if group(held[k]['release']) == g]
    table.finish()
    part = Table()
    part.held, part.orders, part.rows = ({g: d[g]} for d in (table.held, table.orders, table.rows))
    _again.tables = {p: part.plain(without=p) for p in {who[k] for k in keep}}
    with Pool(processes) as pool:
        got = pool.map(_again, [(k, who[k]) for k in keep], chunksize=8)
    total = sum((c for _, c in got), Counter())
    return dict(release=g, parts=len(keep), rows=sum(n for n, _ in got), contradictions=sum(total.values()),
                parts_without=sum(not c for _, c in got), by_check=dict(total.most_common()))


def _order(pair):
    from tools import corpus187
    try:
        before, after = ({o['serial']: (key(o), [f['name'] for f in o['fields']]) for o, _ in rows_of(corpus187.spec(k))[1]} for k in pair)
    except ERRORS:
        return None
    out = Counter()
    for serial, (q, names) in after.items():
        was = before.get(serial)
        if was and was[0] == q and len(names) > 1 and sorted(was[1]) == sorted(names):
            out['another order' if was[1] != names else 'same order'] += 1
    return out


def reordered(who, held, processes=2):
    """Objects that hold the same fields in two saves of one public part: does CATIA keep their order?"""
    from tools import corpus187
    pairs = [p for p in corpus187.pairs() if p[0] in who and p[1] in who]
    with Pool(processes) as pool:
        got = pool.map(_order, pairs, chunksize=8)
    total, where = Counter(), [0, set(), set()]
    for (_, b), found in zip(pairs, got):
        if found:
            total += found
            if found['another order']:
                where[0] += 1
                where[1].add(held[b]['design_number'])
                where[2].add(who[b])
    return dict(pairs=sum(g is not None for g in got), objects=sum(total.values()), in_another_order=total['another order'],
                pairs_with_one=where[0], designs=len(where[1]), producers=len(where[2]))


def shipped():
    for folder in SHIPPED:
        for path in sorted((ROOT/'examples'/folder).glob('*.CATPart')):
            try:
                yield f'{folder}/{path.stem}', rows172.specification(path.read_bytes())
            except (Exception,):
                continue


def recorded():
    record = json.loads(RECORD.read_text(encoding='ascii'))
    record['table'] = unpacked(record['table'])
    return record


def shown(q, e):
    """An entry as lines: one for the object, one per field."""
    def say(values):
        return ' or '.join(f'{v or "-"} ({d}/{n})' if len(values) > 1 else str(v or '-') for v, (d, n) in
                           sorted(values.items(), key=lambda kv: (kv[0] == 'rare', -kv[1][0])))

    yield f'{q}: {e["rows"]} rows, {e["support"][0]} designs, {e["support"][1]} producers. Where several, (designs/producers)'
    for check in ('owner', 'behind', 'record', 'flag', 'position', 'model', 'with'):
        if check in e:
            yield f'  {check:9s} {say(e[check])}'
    for f in e['order']:
        x = e['fields'][f]
        yield f'  .{f}  {"always" if set(x["present"]) == {"yes"} else "there "+say(x["present"])}  type {say(x["type"])}  marker {say(x["marker"])}'
        for check in ('tag', 'state', 'value', 'target'):
            if check in x and x[check] != {'': x['present']['yes']}:
                yield f'      {check:7s} {say(x[check])}'
    if e['other_fields']:
        yield f'  and {e["other_fields"]} fields of fewer than {NAMED} producers'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('judge', help='one part against the recorded table')
    p.add_argument('part', type=Path)
    p.add_argument('--producers', type=int, default=PRODUCERS, help='producers behind a rule before it may contradict')
    p.add_argument('--all', action='store_true', help='weak and unknown findings too')
    p = sub.add_parser('show', help='what the table holds for a kind')
    p.add_argument('kind', help='Pad, or LENGTH|Depth')
    p.add_argument('--release', default='R21', choices=GROUPS)
    sub.add_parser('shipped', help='every shipped generated part against the table')
    sub.add_parser('build', help='the table from the local corpus, as JSON')
    args = parser.parse_args(argv)
    if args.command == 'build':
        record = build()
        lines = [json.dumps(g)+':{\n'+',\n'.join(json.dumps(q)+':'+json.dumps(e, separators=(',', ':')) for q, e in keys.items())+'}'
                 for g, keys in record.pop('table').items()]
        print(json.dumps(record, indent=1)[:-2]+',\n "table": {\n'+',\n'.join(lines)+'}\n}')
        return
    table = recorded()['table']
    if args.command == 'show':
        found = table[args.release].get(args.kind)
        if found is None:
            parser.exit(1, f'{args.kind} is not in the table of {args.release}\n')
        print('\n'.join(shown(args.kind, found)))
    elif args.command == 'shipped':
        for name, spec in shipped():
            found, rows = judge(spec, table)
            s = summary(found, rows)
            print(f'{name:24s} {rows:4d} rows  {s["contradiction"]:3d} contradictions  {s["weak"]:3d} weak  {s["unknown"]:3d} unknown')
    else:
        spec = rows172.specification(args.part.read_bytes())
        if spec is None:
            parser.exit(2, 'no specification in this file\n')
        s = summary(*judge(spec, table, args.producers))
        if not args.all:
            s['detail'] = [d for d in s['detail'] if d['found'] == 'contradiction']
        print(json.dumps(s, indent=1))


if __name__ == '__main__':
    main()
