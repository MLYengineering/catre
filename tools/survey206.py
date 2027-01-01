"""H-206. Count the relations of brep206 over a folder of development parts named by SHA-256.

    python3 -S -m tools.survey206 DEV MANIFEST.csv [--workers 4]

MANIFEST is corpus-manifest.csv of catpart-parser at the revision pinned in docs/REFERENCES.md. Only files it lists
in the split `dev` with a matching digest are opened, all others are counted and left closed.
Every volume of a stream counts, so tools and earlier results of one design count too. The
lines under `shown` count only what the history marks as the visible result.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from itertools import product
import json
from math import dist, log10
from multiprocessing import Pool
from pathlib import Path
import re
from struct import unpack_from

from tools import brep206
from tools.brep206 import NAMES, Open, WRAPPER

RELEASE = re.compile(rb'V5R(\d+)SP')


def bits(book, h, count):
    """Bits 1 and 2 against parameters that the file states, never against a span."""
    s = h.solid
    for f in (f for fs in s.shells.values() for f in fs):
        for q in f.loops:
            stored = -1 if q.reverse else 1
            for k, u in enumerate(q.uses):
                lo, hi, how = h.limits[q.tag, k]
                if how == 'corner':
                    continue
                a, b = s.edges[u.edge].stations
                wraps = [w for w in a if w in b and book.get(w).kind in WRAPPER]
                way = 1 if hi > lo else -1                          # along the loop
                grows = way if u.forward else -way                  # start of the edge to its end
                count['bit2', (1 if u.bits & 4 else -1) == way*stored] += 1
                if len(wraps) == 1:
                    space = 1 if b[wraps[0]][::-1] > a[wraps[0]][::-1] else -1
                    count['bit1', (1 if u.bits & 2 else -1) == grows*space] += 1


def differ(book, e):
    """Is the parameter on the second chart curve another number than in space? By its station, or else by the relation."""
    try:
        w, names = brep206.in_space(book, e)
        if len(names) != 2:
            return False
        a, b = e.stations
        if names[1] in a and names[1] in b:
            return not brep206.leading(book, e, 1)
        link, c = brep206.relation(book, w), brep206.pcurve(book, names[0])
        there = [c.parameter(*x[w]) for x in (a, b)]
        here = [link.other(names[0], t) for t in there] if link else [None]
        return None not in here and max(abs(p-q) for p, q in zip(there, here)) > .001
    except Open:
        return False


def slack(book, h, count, seen):
    """The two curves of an edge, lifted through their own surfaces, against the distance the edge allows itself."""
    cache = {}

    def lift(tag, t):
        if tag not in cache:
            c = brep206.pcurve(book, tag)
            cache[tag] = c, brep206.surface(book, c.support)
        c, face = cache[tag]
        return face.at(*c.at(t))
    for e in h.solid.edges.values():
        for w in (w for w in e.stations[0] if book.get(w).kind in WRAPPER):
            try:
                link = brep206.relation(book, w)
                if not link or link.form != 5:
                    continue
                far = max(dist(lift(link.first, a), lift(link.second, b)) for a, b in link.samples)
            except Open:
                continue
            count['sampled edge', 'within its tolerance'] += far <= link.slack+1e-12
            count['sampled edge', 'within 1 percent and 1e-9 mm more'] += far <= link.slack*1.01+1e-9
            count['sampled edge', 'all'] += 1
            if w not in seen:
                seen.add(w)
                count['distinct sampled edge', 'within its tolerance'] += far <= link.slack+1e-12
                count['distinct sampled edge', 'within 1 percent and 1e-9 mm more'] += far <= link.slack*1.01+1e-9
                count['distinct sampled edge', 'all'] += 1
                r = book.get(w)
                count['distinct sampled edge', 'stored with a minus sign first'] += unpack_from('<d', r.data, brep206.refs(r)[1]+19)[0] < 0


def volume(book, tag, count, shown, seen, memo):
    count['volumes'] += 1
    try:
        s = brep206.solid(book, tag)
    except Open as why:
        count['graph open', str(why)] += 1
        return
    count['graphs'] += 1
    pairs, member = {}, {}
    for shell, f in ((shell, f) for shell, fs in s.shells.items() for f in fs):
        member.setdefault(f.tag, []).append(f.member)
        for q in f.loops:
            ring = [(s.edges[u.edge].start, s.edges[u.edge].end)[::1 if u.forward else -1] for u in q.uses]
            count['loop closes', all(a[1] == b[0] for a, b in zip(ring, ring[1:]+ring[:1]))] += 1
            if len(ring) > 2:
                flip = ring[::-1]
                count['other order closes', all(a[1] == b[0] for a, b in zip(flip, flip[1:]+flip[:1]))] += 1
            for u in q.uses:
                count['bits', u.bits] += 1
                pairs.setdefault((shell, u.edge), []).append((u.forward, f.member < 0, f.sign < 0, q.turned, f.tag))
    for v in member.values():
        if len(v) > 1:
            count['face in two shells, opposite shell bits', sorted(v) == [-1, 1]] += 1
    count['shells', min(len(s.shells), 3)] += 1
    for uses in pairs.values():
        count['uses per edge and shell', len(uses)] += 1
        count['edge twice in one face of a shell'] += len({u[4] for u in uses}) < len(uses)
    count['edge starts and ends in one vertex'] += sum(e.start == e.end for e in s.edges.values())
    for shell_bit, sign, turned in product((0, 1), repeat=3):
        ok = all((a[0] ^ shell_bit*a[1] ^ sign*a[2] ^ turned*a[3]) != (b[0] ^ shell_bit*b[1] ^ sign*b[2] ^ turned*b[3])
                 for a, b in pairs.values()) if all(len(u) == 2 for u in pairs.values()) else False
        names = [n for n, on in (('shell bit', shell_bit), ('face sign', sign), ('loop sign', turned)) if on]
        count['each way once with', ' x '.join(['bit 0', *names]), ok] += 1
    if shown:
        count['shown', 'graphs'] += 1
    try:
        h = brep206.shape(book, s, memo=memo)
    except Open as why:
        count['place open', str(why)] += 1
        return
    count['placed'] += 1
    bits(book, h, count)
    slack(book, h, count, seen)
    for f in (f for fs in s.shells.values() for f in fs):
        count['face', NAMES[h.surfaces[f.tag].kind]] += 1
        if shown:
            count['shown face', NAMES[h.surfaces[f.tag].kind]] += 1
        for q in f.loops:
            size = brep206._ring_area(h, q)
            count['loop area has the face sign' if q.outer else 'inner loop area has the other sign',
                  (size > 0) == (f.sign*(1 if q.outer else -1) > 0)] += 1
            if h.surfaces[f.tag].kind in brep206.FREE:
                count['loop of a freeform face has its sign', (size > 0) == (f.sign*(1 if q.outer else -1) > 0)] += 1
    for e in s.edges.values():
        first, second = (brep206.leading(book, e, place) for place in (0, 1))
        for name, same in (('first', first), ('second', second)):
            if same is not None:
                count['parameter in space is that of the chart curve named', name, same] += 1
        if ('edge', e.tag) not in seen:             # once per stream. An edge tells only where the two numbers differ.
            seen.add(('edge', e.tag))
            count['distinct edge', 'all'] += 1
            count['distinct edge', 'parameter on the first curve stated too', str(first)] += 1
            count['distinct edge', 'first and second curve have different parameters', str(first)] += differ(book, e)
    for source, n in h.how.items():
        count['limits from', source] += n
    for f in (f for fs in s.shells.values() for f in fs):
        for q in f.loops:
            count['pole', NAMES[h.surfaces[f.tag].kind]] += len(h.jumps[q.tag])
    for name, far in (('corner gap', h.gap), ('chart gap', h.slack)):
        count[name+' below 1e', max(-9, int(log10(far))) if far > 0 else -9] += 1
    bad = brep206.check(h, book)
    for shell, v in h.integrate()['shells'].items():
        count['shell volume positive', v > 0] += 1
    count['findings', bool(bad)] += 1
    count['with a cavity'] += bool(s.inner)
    count['volume positive', h.integrate()['volume'] > 0] += 1
    if shown:
        count['shown', 'placed'] += 1
        count['shown', 'without finding'] += not bad
        if any(x.kind in brep206.FREE for x in h.surfaces.values()):
            count['shown', 'with freeform faces'] += 1
            count['shown', 'with freeform faces, without finding'] += not bad


def one(job):
    path, count = Path(job), Counter()
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != path.name:
        return Counter({('file', 'digest differs'): 1}), None
    found = RELEASE.search(raw)
    release = 'R'+found[1].decode() if found else 'unknown'
    try:
        stream, _, history = brep206.extents(raw)
        book = brep206.walk(stream)
    except Open as why:
        return Counter({('file', str(why)): 1, ('older or other form', release): 1}), None
    count['file', 'allocation stream'] += 1
    count['release', release] += 1
    count['stream read', 'all but the closing block' if len(stream)-book.end < 3000 or book.end/len(stream) > .99
          else 'stops early'] += 1
    try:
        visible = brep206.current(book, history)
    except Open as why:
        visible = []
        count['history', str(why)] += 1
    seen, memo = set(), {}
    for tag in brep206.solids(book):
        volume(book, tag, count, tag in visible, seen, memo)
    count['files with a visible body placed'] += count['shown', 'placed'] > 0
    return count, sha256(stream).hexdigest()


def survey(folder, manifest, workers=4):
    with open(manifest, encoding='utf8', newline='') as file:
        listed = {r['sha256']: r for r in csv.DictReader(file) if r['split'] == 'dev' and r['kind'] == 'part'}
    files = sorted(p for p in Path(folder).iterdir() if p.is_file())
    jobs = sorted((p for p in files if p.name in listed), key=lambda p: -p.stat().st_size)
    with Pool(workers) as pool:
        rows = pool.map(one, [str(p) for p in jobs], chunksize=1)
    total, files_with = Counter(), Counter()
    for count, _ in rows:
        total += count
        files_with.update(count.keys())
    streams = {digest for _, digest in rows if digest}
    used = [listed[p.name] for p, (_, digest) in zip(jobs, rows) if digest]
    tree = {}
    for key, n in total.items():
        key = key if isinstance(key, tuple) else (key,)
        node = tree
        for part in key[:-1]:
            node = node.setdefault(str(part), {})
        node[str(key[-1])] = n
    return dict(hypothesis='H-206', catia_tested=False,
                input=dict(opened=len(jobs), not_listed_left_closed=len(files)-len(jobs),
                           listed_parts_not_in_the_folder=len(set(listed)-{p.name for p in files}),
                           distinct_streams=len(streams), producers=len({r['repo'].split('/')[0].lower() for r in used}),
                           paths=len({(r['repo'], r['path']) for r in used})),
                counts=json.loads(json.dumps(tree, sort_keys=True)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('folder', type=Path)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    print(json.dumps(survey(args.folder, args.manifest, args.workers), indent=1))
