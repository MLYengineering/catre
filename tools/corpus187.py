"""H-187: the public parts as one local index. Nothing it writes is published.

    python3 -m tools.profile98 fetch work/public98 --skip-repo huanhuan233/CAAclean
    python3 -m tools.corpus187 fetch     the public revision pairs of N-504 -> work/n504
    python3 -m tools.corpus187 build     work/public98, work/n504 -> work/spec
    parts(), pairs(), spec(key)          for the surveys

A part is keyed by the SHA-256 of its specification, so a file that differs
only outside the specification counts once. Producers and designs are numbers
by size. Names of repositories and files stay in the local index.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
from multiprocessing import Pool
from pathlib import Path
import re
import struct
import urllib.parse

from tools import profile98, rows187

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT/'work'
SPEC = WORK/'spec'
CAP = 12_000_000
NOT_CATIA = {'mlyengineering', 'cadmpeg'}        # their parts are written by programs, not saved by CATIA
RELEASE = re.compile(rb'V5R(\d+)SP(\d+)')


LISTS = 'https://raw.githubusercontent.com/MadManJohnSmith/catpart-parser/d52fdc4ebe9beaf380eb5816eefb43ecec2cb131/'


def fetch(most=6_000_000):
    """Phase 0. Revision pairs of public parts, each file checked by its git blob. Held-out and reserved owners
    and files are left out before anything is downloaded, held-out digests once more after it."""
    from tools import fetch_manifest

    def table(path):
        raw = fetch_manifest.get(LISTS+path)
        if raw is None:
            raise SystemExit('cannot fetch '+path)
        return list(csv.DictReader(io.StringIO(raw.decode('utf8'))))
    second = table('manifests/heldout-v2-manifest.csv')
    closed = [r for r in table('manifests/corpus-manifest.csv') if r['split'] != 'dev']
    reserved = table('docs/evidence/data/n806-reserved-repos.csv')
    owners = {r['repo'].split('/')[0].lower() for r in second+closed+reserved}
    digests, blobs = {r['sha256'] for r in second+closed}, {r['blob_sha'] for r in second}
    pairs = [r for r in table('docs/evidence/data/n504-public-pairs.csv')
             if r['repo'].split('/')[0].lower() not in owners]
    wanted = {}
    for r in pairs:
        for side in 'ab':
            if r['blob_'+side] not in blobs and int(r['size_'+side] or 0) <= most:
                wanted.setdefault(r['blob_'+side], (r['repo'], r['commit_'+side], r['path']))
    target = WORK/'n504'
    target.mkdir(parents=True, exist_ok=True)

    def one(item):
        blob, (repo, commit, path) = item
        out = target/(blob+'.CATPart')
        if out.exists():
            return 'cached'
        raw = fetch_manifest.get(f'https://raw.githubusercontent.com/{repo}/{commit}/{urllib.parse.quote(path)}', 60)
        if raw is None:
            return 'failed'
        if hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() != blob:
            return 'other content'
        if hashlib.sha256(raw).hexdigest() in digests:
            return 'held out'
        out.write_bytes(raw)
        return 'ok'
    with ThreadPoolExecutor(8) as pool:
        states = Counter(pool.map(one, wanted.items()))
    (target/'pairs.json').write_text(json.dumps([dict(repo=r['repo'], path=r['path'], a=r['blob_a'], b=r['blob_b'],
                                                      date=r['date_b']) for r in pairs]), encoding='utf8')
    return dict(pairs=len(pairs), files=len(wanted), outcome=dict(states))


def release(spec):
    found = RELEASE.search(spec[:256])
    return f'R{int(found[1])}' if found else 'unknown'


def _cut(path):
    path = Path(path)
    raw = path.read_bytes()
    try:
        specs = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont']
    except (ValueError, IndexError, KeyError, struct.error):
        return path.name, None, None, len(raw)
    if len(specs) != 1:
        return path.name, None, None, len(raw)
    key = hashlib.sha256(specs[0]).hexdigest()
    (SPEC/(key+'.spec')).write_bytes(specs[0])
    return path.name, key, (specs[0][:4].decode('latin1'), release(specs[0]), len(specs[0])), len(raw)


def build():
    SPEC.mkdir(parents=True, exist_ok=True)
    where = {}                                          # file name -> (repository, path)
    public = WORK/'public98'
    for sha, row in json.loads((public/'index.json').read_text()).items():
        where[sha+'.CATPart'] = public, row['repo'], sha
    pairs = json.loads((WORK/'n504/pairs.json').read_text())
    for p in pairs:
        for side in 'ab':
            where[p[side]+'.CATPart'] = WORK/'n504', p['repo'], p['path']
    files = [str(f/n) for n, (f, _, _) in sorted(where.items()) if (f/n).exists() and (f/n).stat().st_size <= CAP]
    with Pool(4) as pool:
        cut = pool.map(_cut, files, chunksize=8)
    cut = [c for c in cut if where[c[0]][1].split('/')[0].lower() not in NOT_CATIA]
    of_file = {name: key for name, key, _, _ in cut if key}
    rows = {}
    for name, key, about, size in cut:
        if not key:
            continue
        folder, repo, path = where[name]
        row = rows.setdefault(key, dict(form=about[0], release=about[1], bytes=about[2], file=f'{folder.name}/{name}',
                                        owner=repo.split('/')[0].lower(), design=repo+'/'+path))
    owners = [o for o, _ in Counter(r['owner'] for r in rows.values()).most_common()]
    for r in rows.values():
        r['producer'] = owners.index(r['owner'])+1
    designs = sorted({r['design'] for r in rows.values()})
    number = {d: i+1 for i, d in enumerate(designs)}
    for r in rows.values():
        r['design_number'] = number[r['design']]
    chain = []
    for p in pairs:
        a, b = of_file.get(p['a']+'.CATPart'), of_file.get(p['b']+'.CATPart')
        if a and b and a != b:
            chain.append([a, b])
    (SPEC/'corpus.json').write_text(json.dumps(dict(parts=rows, pairs=chain)), encoding='utf8')
    return dict(files=len(cut), cut=len(of_file), parts=len(rows), pairs=len(chain), producers=len(owners),
                designs=len(designs), not_cut=len(cut)-len(of_file))


def _index():
    return json.loads((SPEC/'corpus.json').read_text())


def parts(releases=None, form='OSMX', most=600_000):
    """key -> release, producer, design_number, bytes, file. Framed parts up to `most` bytes of specification."""
    return {k: r for k, r in _index()['parts'].items() if (form is None or r['form'] == form) and r['bytes'] <= most
            and (releases is None or r['release'] in releases)}


def pairs(releases=None, most=600_000):
    """(before, after): two saves of one public part that follow each other in its history."""
    held = parts(releases, most=most)
    return [(a, b) for a, b in _index()['pairs'] if a in held and b in held]


def spec(key):
    return (SPEC/(key+'.spec')).read_bytes()


def rows(key):
    """[(object, link row)] of a part, rows that do not read left out, and how many those are."""
    doc = rows187.Spec(spec(key))
    out, bad = [], 0
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except (rows187.Stop, struct.error, IndexError, KeyError, ValueError):
            bad += 1
            continue
        if not o.get('opaque'):
            out.append((o, link))
    return doc, out, bad


def _census(key):
    try:
        doc, found, bad = rows(key)
    except (rows187.Stop, struct.error, IndexError, KeyError, ValueError) as stop:
        return key, None, str(getattr(stop, 'why', type(stop).__name__)), 0, 0
    return key, Counter(o['kind'] for o, _ in found), None, len(doc.spans), bad


def census():
    """Parts cut, rows read and the kinds met, per release."""
    held = parts()
    with Pool(4) as pool:
        got = pool.map(_census, sorted(held), chunksize=8)
    table, kinds, why = defaultdict(Counter), defaultdict(lambda: [0, set(), set()]), Counter()
    for key, seen, stop, n, bad in got:
        r = held[key]
        row = table[r['release']]
        row['parts'] += 1
        if stop:
            why[stop] += 1
            continue
        row['cut'] += 1
        row['rows'] += n
        row['rows_read'] += n-bad
        row['parts_read_to_the_last_byte'] += not bad
        for kind, c in seen.items():
            kinds[kind][0] += c
            kinds[kind][1].add(r['design_number'])
            kinds[kind][2].add(r['producer'])
    return dict(releases={k: dict(v) for k, v in sorted(table.items(), key=lambda kv: kv[0].zfill(4))},
                not_cut=dict(why), kinds={k: dict(rows=a, designs=len(b), producers=len(c)) for k, (a, b, c) in
                                          sorted(kinds.items(), key=lambda kv: -len(kv[1][1]))})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('fetch', 'build', 'census'))
    args = parser.parse_args(argv)
    print(json.dumps(dict(fetch=fetch, build=build, census=census)[args.command](), indent=1))


if __name__ == '__main__':
    main()
