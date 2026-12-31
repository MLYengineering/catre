"""H-177: does a transplant give what CATIA writes when it adds the feature itself?

CATIA built a plate, and it built the same plate with one more feature.
Move that feature from the second part into the first and compare the
result with the second part, object by object. Objects are matched by
their path of names from the part, not by serial. Compared are kind, flag,
fields with type and marker, values and every link.

Left out of the comparison: serials, identifiers, stamps, and the marks of
a pending state, which are compared apart against a pending save.

    compare   a made part against the part CATIA wrote for the same design
    marks     the marks of a made part against a pending save of CATIA
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from catre.check_document import read_regions
from catre.synchro import INPUT, OUTPUT, STALE, SYNCED
from tools import graft172

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h177.json'
STAMPS = ('ShowNoShowStamp',)


def spec_of(raw):
    return read_regions(raw)[graft172.SPEC].payload


def keys(doc):
    """serial -> path of names from the root, numbered among equals in the order of the rows."""
    out, seen = {}, Counter()

    def path(s):
        if s not in out:
            owner = doc.owner[s]
            base = (path(owner) if owner in doc.objects else ())+(re.sub(r'\.\d+$', '', doc.called(s)),)
            seen[base] += 1
            out[s] = base+(seen[base],)
        return out[s]

    for s in sorted(doc.objects):
        path(s)
    return out


def shape(doc):
    """path -> what the object holds, with every reference as a path."""
    k = keys(doc)

    def value(found):
        if isinstance(found, list):
            return [value(one) for one in found]
        if isinstance(found, tuple):
            return (value(found[0]), found[1])
        return k.get(found, 'no object') if isinstance(found, int) else 'described'

    rows = {}
    for s, o in doc.objects.items():
        rows[k[s]] = dict(
            kind=o['kind'], flag=o['flag'] & ~STALE, stale=bool(o['flag'] & STALE),
            fields=[(f['name'], f['type'], f['marker'] & ~SYNCED) for f in o['fields']],
            synced={f['name']: bool(f['marker'] & SYNCED) for f in o['fields'] if f['marker'] & (INPUT | OUTPUT)},
            values={f['name']: f['value'] for f in o['fields']
                    if isinstance(f['value'], (int, float, str)) and f['name'] not in STAMPS},
            value=o.get('value'), links={n: value(v) for n, v in doc.links[s]['links'].items()})
    return rows


def compare(made, native):
    """Counts, and the differences as (kind, what) -> objects. Both arguments are specifications."""
    a, b = shape(graft172.Doc(made)), shape(graft172.Doc(native))
    both = [key for key in a if key in b]
    structure, values = Counter(), Counter()
    for key in both:
        x, y = a[key], b[key]
        for what in ('kind', 'flag'):
            if x[what] != y[what]:
                structure[x['kind'], what] += 1
        if x['fields'] != y['fields']:
            missing = [f[0] for f in y['fields'] if f[0] not in {g[0] for g in x['fields']}]
            structure[x['kind'], f'fields, {len(missing)} only in the native part' if missing else 'fields'] += 1
        for name in sorted(set(x['links']) | set(y['links'])):
            if x['links'].get(name) != y['links'].get(name):
                structure[x['kind'], f'link {name}'] += 1
        if x['value'] != y['value']:
            values[x['kind'], 'value'] += 1
        for name in set(x['values']) & set(y['values']):
            if x['values'][name] != y['values'][name]:
                values[x['kind'], f'value of {name}'] += 1
    return dict(rows_made=len(a), rows_native=len(b), matched=len(both), only_native=len(b)-len(both),
                only_made=len(a)-len(both), structure=structure, values=values)


def marks(made, pending):
    """A pending save of CATIA marks some objects and references. Does the made part mark them too?"""
    a, b = shape(graft172.Doc(made)), shape(graft172.Doc(pending))
    out = Counter()
    for key in a:
        if key not in b:
            continue
        x, y = a[key], b[key]
        if y['stale']:
            out['objects CATIA marked'] += 1
            out['of them marked here'] += x['stale']
        for name, synced in y['synced'].items():
            if not synced and name in x['synced']:
                out['references CATIA opened'] += 1
                out['of them open here'] += not x['synced'][name]
    return dict(out)


def one(host_raw, donor_raw):
    """Move what the donor has and the host lacks, in order. Returns the made part and the names moved."""
    made, new = host_raw, []
    for name, kind in graft172.features(spec_of(donor_raw)):
        # A sketch that stands in the body beside its feature has moved with it.
        if kind == 'PRTSketch' or name in dict(graft172.features(spec_of(made))):
            continue
        made, _ = graft172.transplant(made, donor_raw, name)
        new.append(name)
    return made, new


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('host', type=Path, help='the part without the feature')
    parser.add_argument('native', type=Path, help='the part CATIA wrote with the feature')
    args = parser.parse_args(argv)
    made, new = one(args.host.read_bytes(), args.native.read_bytes())
    found = compare(spec_of(made), spec_of(args.native.read_bytes()))
    found.update(moved=new, structure=[[*k, n] for k, n in found['structure'].most_common()],
                 values=[[*k, n] for k, n in found['values'].most_common()])
    print(json.dumps(found, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
