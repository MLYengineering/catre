"""H-244. Screen other loop occurrences independently of their result groups."""
import argparse
from collections import Counter, defaultdict
import json
import struct

from tools import rebound243 as r, window244 as w
from tools.faces215 import dev209


def rectangle(s, curves):
    """Check all four chart sides using the actual start and end of each line."""
    a, b, c, d = s.domain
    corners = ((a, c), (b, c), (b, d), (a, d))
    sides = set()
    for line in curves:
        if line.b[0]*line.b[1]:
            return False
        pair = []
        for t in line.span:
            u, v = line.at(t)
            keys = [i for i, (x, y) in enumerate(corners) if max(abs(x-u), abs(y-v)) <= 1e-8]
            if len(keys) != 1:
                return False
            pair.append(keys[0])
        sides.add(frozenset(pair))
    return len(curves) == 4 and sides == {frozenset((i, (i+1) % 4)) for i in range(4)}


def other(x, excluded, adapter, stats):
    book = None
    cache, keys = {}, set()
    for tag, record in x.records.items():
        if record.kind != 0x62 or tag in excluded:
            continue
        links = r.o.children(x, tag)
        if not links or x.records[links[-1]].kind != 0x2e:
            continue
        stats['other_alias_loops'] += 1
        if len(links) != 9 or any(x.records[t].kind != 0x18 for t in links[:-1:2]):
            continue
        stats['four_lines'] += 1
        try:
            actual = r.saved.patch_box(x, tag)
        except r.o.ERRORS:
            stats['other_layout'] += 1
            continue
        if book is None:
            book = r.geometry_book(x, adapter)
        s = adapter.b.surface(book, links[-1])
        if s.kind != 0x34 or s.degree not in ((5, 2), (5, 4), (5, 5)):
            stats['other_surface'] += 1
            continue
        curves = [adapter.b.pcurve(book, t) for t in links[:-1:2]]
        if not rectangle(s, curves):
            stats['other_trim'] += 1
            continue
        if s.tag not in cache:
            pred = w.pack(w.estimate(s, s.domain))
            old = w.pack(w.lim.estimate(s, s.domain))
            cache[s.tag] = pred, old
        pred, old = cache[s.tag]
        stored = struct.pack('<6f', *actual)
        stats['occurrences'] += 1
        stats['exact'] += pred == stored
        stats['support_only_exact'] += old == stored
        stats['v_degree_'+str(s.degree[1])] += 1
        keys.add(s.tag)
    if keys:
        stats['files'] += 1
        stats['carriers'] += len(keys)


def survey(inputs, adapter):
    counts, wider = Counter(), defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if r.o.f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            x = r.o.Document(raw)
            if x.family == 'E5':
                counts['E5'] += 1
                continue
            excluded = {loop for v, _ in r.selected(x) for region in r.o.children(x, v)
                        for shell in r.o.children(x, region) for face in r.o.children(x, shell)
                        for loop in r.o.children(x, face)[1:]}
            other(x, excluded, adapter, wider['same_documents' if excluded else 'other_documents'])
    return dict(hypothesis='H-244', counts=counts, wider=wider,
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest')
    parser.add_argument('directories', nargs='+')
    args = parser.parse_args()
    from tools import older233
    result = survey(dev209.selection(args.manifest, *args.directories), older233)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
