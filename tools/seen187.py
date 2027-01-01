"""H-187: what stands in front of a synchronized input of an up-to-date object.

    python3 -m tools.seen187 [STEP]      every STEP-th public part, default 12
    python3 -m tools.seen187 PART ...    the inputs of these parts that leave the rule

Rule: the number in front of a synchronized input is the highest identifier
among the objects it names. For one object that is its identifier, for a field
of another object the number in front of that field. An object that was never
changed has identifier 0, and the number in front is then mostly 1.
"""
from collections import Counter, defaultdict
import json
from pathlib import Path
import struct
import sys

from catre.synchro import INPUT, STALE, SYNCED
from tools import corpus187, rows172, rows187
from tools.older162 import LIST, REFERENCES


def inputs(rows):
    """(object, field name, number in front, numbers of what it names) where owner and targets are up to date, and
    whether it names a field."""
    known = {o['serial']: (o['ident'], o['flag']) for o, _ in rows}
    numbers = {(o['serial'], f['name']): f['operand'] for o, _ in rows for f in o['fields']}
    for o, link in rows:
        if o['flag'] & STALE:
            continue
        fields = {f['name']: f for f in o['fields']}
        for name, found in link['links'].items():
            f = fields.get(name)
            if not f or f['marker'] & (INPUT | SYNCED) != INPUT | SYNCED or not found:
                continue
            if not f['marker'] & LIST and (f['type'] not in REFERENCES or not f['operand']):
                continue
            named = found if isinstance(found, list) else [found]
            plain = [t[0] if isinstance(t, tuple) else t for t in named]
            if not all(isinstance(s, int) and s in known and not known[s][1] & STALE for s in plain):
                continue
            # A field of another object has a number of its own, in front of that field.
            idents = [numbers.get(t) if isinstance(t, tuple) else known[t][0] for t in named]
            if None not in idents:
                yield o, name, f['operand'], idents, any(isinstance(t, tuple) for t in named)


def verdict(number, idents):
    top = max(idents)
    if number == top:
        return 'highest'
    return 'no identifier to hold' if not top and number else 'later' if number > top else 'earlier'


def read(spec):
    doc = rows187.Spec(spec)
    return [doc.row(i)[:2] for i in range(len(doc.spans))]


def survey(step=12, most=150_000):
    held = corpus187.parts(most=most)
    out = {}
    for shape in ('one object', 'a field of one object', 'list', 'list whose highest is not its last'):
        out[shape] = dict(Counter(), producers=set())
    fields = defaultdict(Counter)
    parts, early = Counter(), Counter()
    for key in sorted(held)[::step]:
        try:
            doc, rows, bad = corpus187.rows(key)
        except (rows187.Stop, struct.error, IndexError, ValueError):
            continue
        if held[key]['release'] in ('R17', 'R18'):
            continue
        parts[held[key]['release']] += 1
        for o, name, number, idents, via in inputs([r for r in rows if not r[0].get('opaque')]):
            v = verdict(number, idents)
            many = len(idents) > 1
            shape = out['list' if many else 'a field of one object' if via else 'one object']
            shape[v] = shape.get(v, 0)+1
            shape['producers'].add(held[key]['producer'])
            if many and idents[-1] != max(idents):
                shape = out['list whose highest is not its last']
                w = v if v != 'earlier' else 'last' if number == idents[-1] else 'earlier'
                shape[w] = shape.get(w, 0)+1
                shape['producers'].add(held[key]['producer'])
            early[held[key]['release'], held[key]['producer']] += v == 'earlier'
            if v == 'no identifier to hold':
                fields[name][held[key]['producer']] += 1
    for shape in out.values():
        shape['producers'] = len(shape['producers'])
    return dict(parts=dict(sorted(parts.items())), shapes=out,
                earlier_by_release_and_producer={f'{r} producer {p}': n for (r, p), n in early.items() if n},
                no_identifier_in={n: sum(c.values()) for n, c in sorted(fields.items(), key=lambda kv: -sum(kv[1].values()))
                          if len(c) >= 3})


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and not argv[0].isdigit():
        for path in argv:
            rows = read(rows172.specification(Path(path).read_bytes()))
            found = [(o['kind'], o['serial'], name, number, max(idents)) for o, name, number, idents, _ in
                     inputs(rows) if verdict(number, idents) in ('later', 'earlier')]
            total = sum(1 for _ in inputs(rows))
            print(json.dumps(dict(part=Path(path).name, inputs=total, leave_the_rule=found)))
        return
    print(json.dumps(survey(*map(int, argv)), indent=1))


if __name__ == '__main__':
    main()
