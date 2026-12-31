"""H-176: what CATIA writes, as a table a writer can be checked against.

Keyed by release, kind and role of an object. For each field: type, marker,
tag, one value or a list, whether it takes part in an update, the kinds it
leads to, and how many distinct designs stand behind it. States are kept
apart: up to date, pending, a feature switched off. Saves of one design
count as one design.

    build     the table from saves of native designs
    judge     one part against the table, in three classes:
                contradiction  seen without exception in several designs, different here
                weak           the same, but few designs stand behind it
                unknown        a kind, role or field the table does not hold

Only a contradiction is a reason to stop a writer, and only CATIA decides.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from catre.synchro import INPUT, OUTPUT, STALE, SYNCED
from tools import rows172
from tools.older162 import LIST
from tools.schema173 import ERRORS, rows_of, tail_of, target_kind

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h176.json'
ENOUGH = 3                      # designs behind a finding before it may contradict
STATES = ('up to date', 'pending', 'off')
RELEASE = re.compile(rb'V5R(\d+)SP')


def release(spec):
    found = RELEASE.search(spec[:256])
    return f'R{int(found[1])}' if found else 'unknown'


def key(o):
    return f'{o["kind"]}|{o["role"]}' if o['role'] != o['kind'] else o['kind']


class Table:
    def __init__(self):
        self.rows = {}          # release -> key -> entry
        self.designs = set()

    def add(self, design, state, spec):
        """One save of a design. state: 'up to date', 'pending' or 'off'."""
        assert state in STATES
        self.designs.add(design)
        rows, _ = rows_of(spec)
        kinds = {o['serial']: o['kind'] for o, _, _ in rows}
        table = self.rows.setdefault(release(spec), {})
        for o, link, record in rows:
            e = table.setdefault(key(o), dict(rows=0, designs=set(), fields={}, links={}, owners={}, behind={},
                                              records={}, sets={}))
            e['rows'] += 1
            e['designs'].add(design)
            e['owners'].setdefault(kinds.get(link['owner'], 'no owner'), set()).add(design)
            e['behind'].setdefault(tail_of(o), set()).add(design)
            e['records'].setdefault(record, set()).add(design)
            e['sets'].setdefault(tuple(f['name'] for f in o['fields']), set()).add(design)
            for position, f in enumerate(o['fields']):
                x = e['fields'].setdefault(f['name'], dict(rows=0, designs=set(), types={}, tags={}, modes={},
                                                           markers={s: {} for s in STATES}, lists=set(), lengths=set(),
                                                           with_value=0, positions=Counter()))
                x['rows'] += 1
                x['designs'].add(design)
                x['types'].setdefault(f['type'], set()).add(design)
                x['tags'].setdefault(f['tag'], set()).add(design)
                x['markers'][state].setdefault(f['marker'], set()).add(design)
                x['lists'].add(bool(f['marker'] & LIST))
                x['with_value'] += f['value'] is not None
                x['positions'][position] += 1
            for name, found in link['links'].items():
                x = e['links'].setdefault(name, dict(rows=0, designs=set(), targets={}, lengths=set()))
                x['rows'] += 1
                x['designs'].add(design)
                many = found if isinstance(found, list) else [found]
                if isinstance(found, list):
                    x['lengths'].add(len(found))
                for one in many:
                    x['targets'].setdefault(target_kind(one, kinds), set()).add(design)
        return self

    def plain(self):
        """The table as data: sets of designs become their sizes."""
        size = lambda d: {str(k): len(v) for k, v in sorted(d.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))}
        out = {}
        for rel, table in self.rows.items():
            out[rel] = {}
            for name, e in sorted(table.items()):
                fields = []
                for field, x in sorted(e['fields'].items(), key=lambda kv: kv[1]['positions'].most_common(1)[0][0]):
                    seen = set().union(*(set(m) for m in x['markers'].values()))
                    fields.append(dict(
                        name=field, type=[f'{t:02x}' for t in sorted(x['types'])], tag=sorted(map(str, x['tags'])),
                        multiplicity='list' if True in x['lists'] else 'one',
                        takes_part_in_update=any(m & (INPUT | OUTPUT) for m in seen),
                        direction=sorted({'input' if m & INPUT else 'output' if m & OUTPUT else 'stored only' for m in seen}),
                        marker={s: sorted(f'{m:02x}' for m in x['markers'][s]) for s in STATES if x['markers'][s]},
                        designs=len(x['designs']), rows=x['rows'], missing_rows=e['rows']-x['rows'],
                        missing_designs=len(e['designs']-x['designs']), with_a_value=x['with_value'],
                        leads_to=size(e['links'][field]['targets']) if field in e['links'] else {}))
                out[rel][name] = dict(designs=len(e['designs']), rows=e['rows'], owned_by=size(e['owners']),
                                      behind_the_fields=size(e['behind']), type_records=len(e['records']),
                                      sets_of_fields=len(e['sets']), fields=fields)
        return out


def judge(spec, table, state='up to date', alarms=None):
    """Findings for one part: (class, key, check, field, text). Classes: contradiction, weak, unknown.

    alarms: (key, check, field) that fired when a native design was judged by the others. Such a check
    is open for that field, a list of features can lead to any feature, and never contradicts.
    """
    out = []
    rows, _ = rows_of(spec)
    kinds = {o['serial']: o['kind'] for o, _, _ in rows}
    known = table.rows.get(release(spec))
    if known is None:
        return [('unknown', '', 'release', '', f'no part of {release(spec)} in the table')], len(rows)
    held = {name.split('|')[0] for name in known} | {'no owner'}
    alarms = alarms or ()

    def say(designs, where, check, field, what, about=None):
        if about is not None and about not in held and not about.startswith(('field ', 'described', 'document', 'no object')):
            out.append(('unknown', where, check, field, what+', a kind the table does not hold'))
        elif (where, check, field) in alarms:
            out.append(('weak', where, check, field, what+'. This check fired on native designs too'))
        else:
            out.append(('contradiction' if len(designs) >= ENOUGH else 'weak', where, check, field, what))

    for o, link, record in rows:
        k = key(o)
        e = known.get(k)
        if e is None:
            out.append(('unknown', k, 'kind', '', 'kind and role not in the table'))
            continue
        owner = kinds.get(link['owner'], 'no owner')
        if owner not in e['owners']:
            say(e['designs'], k, 'owner', '', f'owned by {owner}, seen under {", ".join(sorted(e["owners"]))}', owner)
        if tail_of(o) not in e['behind']:
            say(e['designs'], k, 'behind', '', f'behind the fields: {tail_of(o)}')
        names = [f['name'] for f in o['fields']]
        for name, x in e['fields'].items():
            if name not in names and x['rows'] == e['rows']:
                say(x['designs'], k, 'missing', name, f'{name} is always there and missing here')
        for f in o['fields']:
            x = e['fields'].get(f['name'])
            if x is None:
                out.append(('unknown', k, 'field', f['name'], f'field {f["name"]} not in the table'))
                continue
            if f['type'] not in x['types']:
                say(x['designs'], k, 'type', f['name'],
                    f'{f["name"]} has type {f["type"]:02x}, seen {", ".join(f"{t:02x}" for t in sorted(x["types"]))}')
            if bool(f['marker'] & LIST) not in x['lists']:
                say(x['designs'], k, 'multiplicity', f['name'], f'{f["name"]} is {"a list" if f["marker"] & LIST else "one value"} here')
            seen = x['markers'][state] or {m: d for s in STATES for m, d in x['markers'][s].items()}
            # The synchronized bit follows the state of the part and is not a property of the field.
            if f['marker'] | SYNCED not in {m | SYNCED for m in seen}:
                say(x['designs'], k, 'marker', f['name'],
                    f'{f["name"]} has marker {f["marker"]:02x}, seen {", ".join(f"{m:02x}" for m in sorted(seen))}')
            if f['tag'] not in x['tags']:
                say(x['designs'], k, 'tag', f['name'], f'{f["name"]} has tag {f["tag"]!r}')
        for name, found in link['links'].items():
            x = e['links'].get(name)
            if x is None:
                out.append(('unknown', k, 'link', name, f'link {name} not in the table'))
                continue
            for one in found if isinstance(found, list) else [found]:
                t = target_kind(one, kinds)
                if t not in x['targets']:
                    say(x['designs'], k, 'target', name, f'{name} leads to {t}, seen {", ".join(sorted(x["targets"]))[:80]}', t)
        for name, x in e['links'].items():
            if name not in link['links'] and x['rows'] == e['rows']:
                say(x['designs'], k, 'missing link', name, f'link {name} is always there and missing here')
    return out, len(rows)


STAGE = ('contradiction', 'weak', 'unknown')


def summary(found, rows):
    by = Counter(f[0] for f in found)
    detail = Counter((c, k, text) for c, k, _, _, text in found)
    return dict(rows=rows, contradictions=by['contradiction'], weak=by['weak'], unknown=by['unknown'],
                detail=[dict(found=c, object=k, what=w, rows=n) for (c, k, w), n in
                        sorted(detail.items(), key=lambda kv: (STAGE.index(kv[0][0]), -kv[1], kv[0][1]))])


def leave_one_out(entries):
    """entries: design -> [(state, spec)]. Each design is judged by the table of all others.

    Returns the counts and the checks that fired: (key, check, field) -> rows. Those are false alarms.
    """
    total, rows, alarms = Counter(), 0, Counter()
    for design, saves in entries.items():
        table = Table()
        for other, more in entries.items():
            if other != design:
                for state, spec in more:
                    table.add(other, state, spec)
        for state, spec in saves:
            found, n = judge(spec, table, state)
            rows += n
            total.update(f[0] for f in found)
            alarms.update((k, check, field) for c, k, check, field, _ in found if c != 'unknown')
    return dict(rows=rows, **{c: total[c] for c in STAGE}), alarms


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('part', type=Path, help='a part to judge against the recorded table')
    parser.add_argument('--state', choices=STATES, default='up to date')
    args = parser.parse_args(argv)
    parser.exit(2, 'the recorded table holds counts, not the sets a judgement needs. Build one with Table() '
                   'from saves of native designs and call judge().\n')


if __name__ == '__main__':
    raise SystemExit(main())
