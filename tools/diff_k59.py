"""Read-only, bounded CATPrtCont comparison for one R21 Pad and one Pocket."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct
from catre.assembly import indexed
from catre.graph import tables, word
from catre.lineage import serial_fields
from catre.radius import parse_radius, TYPE44
from catre.scope import named_stream, need
from catre.sections import compact_at, section
from tools.catia_k59 import REFERENCE

ERRORS = (ValueError, KeyError, IndexError, TypeError, struct.error, OverflowError)


def payload(buf):
    need(buf[:8] == b'V5_CFV2\0' and buf[-8:] == b'CB__END\0', 'container')
    tail = buf[int.from_bytes(buf[8:12], 'big'):]
    need(0 < len(tail) < 2**21, 'catalog size')
    candidates = []
    # Enumerate catalog entries, never assume region 16 or a fixed physical offset.
    labels = re.findall(rb'C\0o\0n\0t\0_\0((?:(?:[a-f0-9]\x00){1,8}_\x00){3}(?:[a-f0-9]\x00){1,8})\0\0', tail)
    need(0 < len(labels) <= 256, 'catalog entries')
    for label in labels:
        uid = struct.pack('>4I', *(int(x, 16) for x in label.decode('utf-16le').split('_')))
        data, _ = named_stream(buf, uid)
        if data.startswith(b'OSMX') and b'PRTSketch' in data and b'V5R21' in data[:200]:
            candidates.append(data)
    need(len(candidates) == 1, 'unique R21 specification required')
    return candidates[0]


def rows_of(p):
    choices = []
    for lo, end, words in tables(p):
        for marker in re.finditer(rb'\x7c\x04....\x7c\x05', p[lo:end], re.S):
            try:
                rows, _ = section(p, lo + marker.start(), end, words)
            except ERRORS:
                continue
            if {'Pad', 'Pocket', 'PRTSketch'} <= {r.kind for r in rows}:
                need(len(rows) == len({r.serial for r in rows}), 'duplicate serial')
                choices.append(({r.serial: r for r in rows}, words))
    need(len(choices) == 1, 'unique feature graph required')
    return choices[0]


def constraint(row, words):
    raw = row.data
    i, ctype, refs = 0, None, {}
    while i < len(raw):
        name, i = word(raw, i, words)
        if name == 'ftype':
            need(ctype is None and raw[i:i+30] == TYPE44[:30] and i+52 <= len(raw), 'descriptor')
            ctype = int.from_bytes(raw[i+30:i+34], 'little')
            i += 52
        elif name in ('_FtrList', 'elts', 'blocs', 'values'):
            count, i = compact_at(raw, i)
            need(name not in refs and count <= 32 and raw[i] == 129, 'arity')
            i += 1
            refs[name] = []
            for _ in range(count):
                serial, i = compact_at(raw, i)
                _, i = compact_at(raw, i)
                refs[name].append(serial)
        else:
            need(name in ('father','CstAttr_Dimension','CstAttr_DimensionAxis'), 'constraint field')
            _, i = compact_at(raw, i)
    need(ctype is not None, 'type missing')
    return ctype, refs.get('elts', [])


def profile(p, rows, words, feature):
    fs = [r for r in rows.values() if r.kind == feature]
    need(len(fs) == 1, 'one feature required')
    f = fs[0]
    pr = rows[serial_fields(f, words)['Profile']]
    need(pr.kind == 'Profile', 'profile')
    links, rest = indexed(pr.data, words, 'ProfileList')
    need(len(links) == 1 and not rest, 'single profile')
    sk = rows[links[0][0]]
    need(sk.kind == 'PRTSketch', 'sketch')
    fields = serial_fields(sk, words)
    members = fields['_FtrList']
    need(len(members) == len(set(members)), 'duplicate member')
    names, snapshots, unresolved = {}, {}, []
    counts = Counter()

    def register(key, serial):
        r = rows[serial]
        names[serial] = key
        snapshots[key] = dict(serial=serial, object_span=[r.offset, r.end],
                              link_span=[r.link, r.link_end], kind=r.kind)
    for name, r in [('feature', f), ('profile', pr), ('sketch', sk)]:
        register(name, r.serial)
    for serial in members:
        kind = rows[serial].kind
        counts[kind] += 1
        register(f'{kind}.{counts[kind]}', serial)
    axis = rows[fields['AbsoluteAxis']]
    need(axis.kind == 'SketchSupport', 'support')
    for serial in serial_fields(axis, words)['_FtrList']:
        kind = rows[serial].kind
        counts[kind] += 1
        register(f'{kind}.{counts[kind]}', serial)
    solver = rows[fields['SolveManager']]
    order, _ = indexed(solver.data, words, 'Constraints')
    for serial, _ in order:
        if serial not in names:
            counts['solver_only'] += 1
            register('solver_only.' + str(counts['solver_only']), serial)

    def label(i):
        if i not in names:
            unresolved.append('external_reference')
            return 'external.' + (rows[i].kind if i in rows else 'missing')
        return names[i]

    facts = {'members': [label(i) for i in members],
             'solver': [label(i) for i, _ in order],
             'support': label(axis.serial)}
    for serial, name in list(names.items()):
        r = rows[serial]
        try:
            if r.kind == '2DLine':
                d = serial_fields(r, words)
                facts[name] = [label(d['StartPoint']), label(d['EndPoint'])]
            elif r.kind == '2DCircle':
                facts[name] = {'center': label(serial_fields(r, words)['Center'])}
            elif r.kind == 'ConstraintDYS':
                ctype, refs = constraint(r, words)
                facts[name] = dict(type=ctype, elements=[label(j) for j in refs])
                if ctype == 44:
                    info = parse_radius(p, rows, words, serial)
                    facts[name].update({k:info[k] for k in ('center','radius','stored','matches','numeric_code')})
                    for key in ('length','dimension','axis'):
                        register(name + '.' + key, info[key])
                    snapshots[name]['value_span'] = info['value_span']
        except ERRORS:
            unresolved.append(name)
    return dict(observed=facts, objects=snapshots, unresolved=unresolved)


def inspect(buf):
    p = payload(buf)
    rows, words = rows_of(p)
    return {k:profile(p, rows, words, k) for k in ('Pad','Pocket')}


def compare(left, right):
    a, b = inspect(left), inspect(right)
    delta = {}
    for key in a:
        x, y = a[key]['observed'], b[key]['observed']
        delta[key] = {k:[x.get(k), y.get(k)] for k in sorted(x.keys() | y.keys())
                      if x.get(k) != y.get(k)}
    return dict(schema='catre.sketch-diff/1', generated=a, control=b, differences=delta,
                incomplete=any(s['unresolved'] for graph in (a,b) for s in graph.values()),
                scope='selected_links_only', native_edit_verified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('control', type=Path)
    parser.add_argument('--generated', type=Path, default=REFERENCE)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.suffix.lower() != '.json':
        parser.error('Choose a new JSON file.')
    try:
        for path in (args.generated, args.control):
            need(path.stat().st_size <= 16*1024*1024, 'size cap')
        report = compare(args.generated.read_bytes(), args.control.read_bytes())
        status = 0
    except (OSError, *ERRORS):
        report = dict(schema='catre.sketch-diff/1', result='unsupported_or_unreadable',
                      native_edit_verified=False)
        status = 2
    with args.out.open('x', encoding='utf8') as f:
        json.dump(report, f, indent=2, allow_nan=False)
    return status


if __name__ == '__main__':
    raise SystemExit(main())
