"""H-240. Every stored volume of every form in a set of parts, counted. Nothing is written but counts.

    python3 -S -m tools.survey240 DEV MANIFEST [BELOW_BYTES [PART OF]]

DEV holds the files by their SHA-256, MANIFEST is a corpus list with the columns sha256 and split. Only `dev` is opened.
PART OF splits the work."""
from collections import Counter
from csv import DictReader
from hashlib import sha256
from json import dumps
from multiprocessing import Pool
from pathlib import Path
import re
import sys

from tools import brep206 as b, older233


def family(stream):
    try:
        b.walk(stream)
        return 'compact'
    except b.Open:
        return 'E5' if older233.journal(stream)[2] else 'A8/B5'


def count(raw):
    """Counts of one part. `shown` are the volumes of the groups that the preface lists."""
    out = Counter()
    try:
        stream = b.extents(raw)[0]
    except b.Open:
        return Counter({'no geometry': 1})
    try:
        form, book = family(stream), b.read(stream)
    except b.Open:
        return Counter({'closed': 1})
    memo = {}
    try:
        shown = set(b.visible(book))
    except b.Open:
        shown = set()
        out[form, 'files', 'list no group'] += 1
    out[form, 'files', 'all'] += 1
    out[form, 'files', 'show a volume'] += bool(shown)
    for tag in b.solids(book):
        def add(what):
            for who in ('all', 'shown')[:1+(tag in shown)]:
                out[form, who, what] += 1
        add('volumes')
        try:
            s = b.solid(book, tag)
        except b.Open as error:
            add('no boundary: '+re.sub(r'\d+', '#', str(error)))
            continue
        add('product holds' if all(sum(w for w, _ in v) == 0 for v in b.circulation(s).values()) else 'product breaks')
        try:
            h = b.shape(book, s, memo=memo)
        except b.Open as error:
            add('not placed: '+re.sub(r'[\d.]+', '#', str(error)))
            continue
        add('placed')
        size = h.integrate()
        if abs(size['volume']) <= .001*size['area']:
            add('scrap')
        elif size['volume'] < 0:
            add('negative')
        found = b.check(h, book)
        add('finding at 0.001 mm' if found else 'clean at 0.001 mm')
        add('finding at 0.01 mm' if found and b.check(h, book, .01) else 'clean at 0.01 mm')
    return out


def _one(job):
    path, name = job
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != name:
        raise ValueError('a file is not the one of the list')
    return count(raw)


def survey(dev, manifest, below=None, part=0, of=1):
    with open(manifest, encoding='utf-8') as f:
        names = sorted({r['sha256'] for r in DictReader(f) if r['split'] == 'dev'})
    jobs = [(Path(dev)/n, n) for n in names if (Path(dev)/n).is_file() and (below is None or (Path(dev)/n).stat().st_size < below)]
    total = Counter(opened=len(jobs[part::of]))
    with Pool() as pool:
        for c in pool.imap_unordered(_one, jobs[part::of]):
            total.update(c)
    return total


def table(total):
    out = {}
    for key, n in sorted(total.items(), key=str):
        here = out
        for k in (key if isinstance(key, tuple) else (key,))[:-1]:
            here = here.setdefault(k, {})
        here[key[-1] if isinstance(key, tuple) else key] = n
    return out


if __name__ == '__main__':
    args = sys.argv[1:]
    if not 2 <= len(args) <= 5:
        sys.exit(__doc__)
    print(dumps(table(survey(args[0], args[1], *map(int, args[2:]))), indent=1))
