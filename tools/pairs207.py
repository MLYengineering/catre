"""H-207. What changed in the stored visible body between two saves of one public part?

    python3 -S -m tools.corpus187 fetch          the public revision pairs -> work/n504
    python3 -S -m tools.pairs207 work/n504       some minutes, counts only

Every pair is two saves of one path that follow each other. Held-out and reserved owners are
left out by the fetch. A part that does not read or place is counted with the reason.
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path
import sys

from tools import brep206, radius207
from tools.brep206 import Open, need


def design(job):
    """All pairs of one path. Each save is read once."""
    folder, pairs = job
    kept, out = {}, []

    def body(blob):
        if blob not in kept:
            path = Path(folder)/(blob+'.CATPart')
            try:
                need(path.exists(), 'not fetched')
                stream, _, history = brep206.extents(path.read_bytes())
                book = brep206.walk(stream)
                shown = brep206.current(book, history)
                need(len(shown) == 1, f'{"no" if not shown else "several"} shown volumes')
                kept[blob] = brep206.shape(book, brep206.solid(book, shown[0])), sha256(stream).hexdigest()
            except Open as why:
                kept[blob] = str(why)
        return kept[blob]
    for a, b in pairs:
        first, second = body(a), body(b)
        if isinstance(first, str) or isinstance(second, str):
            out.append(('not placed', first if isinstance(first, str) else second))
        elif first[1] == second[1]:
            out.append(('same stream', ''))
        else:
            try:
                row = radius207.compare(first[0], second[0])
            except Open as why:
                out.append(('not matched', str(why)))
                continue
            if not row['same_boundary']:
                out.append(('another boundary', ''))
            elif row['untouched'] == row['faces']:
                out.append(('same boundary', 'same body'))
            elif row['radius_changed'] and not row['carrier_moved']:
                out.append(('same boundary', 'only radii'))
            elif row['carrier_moved'] and not row['radius_changed']:
                out.append(('same boundary', 'only carriers that moved'))
            else:
                out.append(('same boundary', 'both or only a trim'))
    return out


def survey(folder, workers=4):
    groups = defaultdict(list)
    for p in json.loads((Path(folder)/'pairs.json').read_text()):
        groups[p['repo'], p['path']].append((p['a'], p['b']))
    jobs = [(str(folder), g) for g in sorted(groups.values(), key=lambda g: -len(g))]
    with Pool(workers) as pool:
        rows = [r for part in pool.imap_unordered(design, jobs, chunksize=1) for r in part]
    tree = defaultdict(dict)
    for (kind, detail), n in sorted(Counter(rows).items()):
        tree[kind][detail or 'all'] = n
    return dict(pairs=len(rows), paths=len(groups), counts=dict(tree))


if __name__ == '__main__':
    print(json.dumps(survey(sys.argv[1]), indent=1))
