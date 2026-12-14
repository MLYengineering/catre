"""Offline R21 development comparison. No input bytes are passed to the encoder."""
import csv
from hashlib import sha256
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from catre.construct import Block, Context, WORDS, LINK_WORDS, records, specification
from catre.graph import groups, tables, uint

BASE = '99d71f79e7c1cd11f8f44e5be468812c2ea93292a4347bf28a1628c26acc0152'
OTHER = '1ffad5964894f1ff041f5862903798feaf04519a05ad25d4228cb0787e5e02fc'
STALE = '512987185a249a6ec74bbfe18378b56f495bc6e89387af8e4c0670b1aac41bb7'
CASES = [(BASE, 'Pad_Base', Block(180, 100, 25), True),
         (OTHER, 'Pad_Rectangular', Block(120, 70, 12), True),
         (OTHER, 'Pad_MultiLevel_4', Block(36, 24, 34), False)]


def compare(b, alias, block, first, *, stale=False):
    (hi, nodes, idx, pad), = [(h, ns, j, n) for h, ns in groups(b)
                             for j, n in enumerate(ns) if n.kind == 'Pad' and n.alias == alias]
    words, = [w for _, h, w in tables(b) if h == hi]
    def follow(n, key, kind):
        target, = [x for x in nodes if x.ident == n.refs[key] and x.kind == kind]
        return target
    sketch = follow(follow(pad, 'Profile', 'Profile'), 'ProfileList', 'PRTSketch')
    # Negative control has no resolved EndLimit. Compare by frame order only.
    length = None if stale else follow(follow(pad, 'EndLimit', 'Limit'), 'Length', 'LENGTH')
    lines = nodes[idx-4:idx]
    if len(lines) != 4 or any(n.kind != '2DLine' for n in lines):
        raise ValueError('Unexpected profile')
    def header(node):
        return b[node.offset+13:node.offset+46]
    def stamp(h):
        return int.from_bytes(h[10:15], 'little')
    a, s = header(lines[0]), header(sketch)
    names = WORDS + (LINK_WORDS + (sketch.alias, alias) if first else ())
    ctx = Context(uint(a, 5), stamp(a), uint(a, 17), uint(a, 22),
                  {name: 52 + words.index(name) for name in names})
    if first:
        outputs = specification(block, ctx, sketch.alias, alias, stamp(s), uint(s, 27))
        stop = next(x.offset for x in nodes[idx:] if x.kind == 'PRTSketch')
        cursor = sketch.offset
        offsets = {}
        for key in outputs:
            if b[cursor:cursor+2] != b'|\x05':
                raise ValueError('Missing record')
            offsets[key] = cursor
            cursor += uint(b, cursor+2)
        if cursor != stop or offsets['pad'] != pad.offset or (length and offsets['length'] != length.offset):
            raise ValueError('Wrong sequence boundaries')
    else:
        outputs = records(block, ctx)
        points = [n for n in nodes[idx:] if n.kind == '2DPoint'][:8]
        offsets = {f'line_{i}': n.offset for i, n in enumerate(lines)}
        offsets.update({f'point_{i}': n.offset for i, n in enumerate(points)})
        offsets['length'] = length.offset
    for name, encoded in outputs.items():
        start = offsets[name]
        end = start + uint(b, start+2)
        yield alias, name, start, end, int(encoded == b[start:end])


def main():
    rows = []
    for digest, alias, block, first in CASES:
        path = ROOT / ('work/h002' if digest == BASE else 'work/extra') / (digest+'.CATPart')
        b = path.read_bytes()
        if sha256(b).hexdigest() != digest:
            raise ValueError('Reference hash mismatch')
        data = list(compare(b, alias, block, first))
        print(alias, sum(row[-1] for row in data), '/', len(data), 'records,',
              sum(row[3]-row[2] for row in data), 'bytes compared')
        rows.extend([(digest, *row) for row in data])
    b = (ROOT / 'work/h002' / (STALE+'.CATPart')).read_bytes()
    if sha256(b).hexdigest() != STALE:
        raise ValueError('Stale reference hash mismatch')
    control = list(compare(b, 'Pad_Base', Block(180, 100, 27), True, stale=True))
    print('Stale control', sum(row[-1] for row in control), '/', len(control),
          'differences', [row[1] for row in control if not row[-1]])
    with (ROOT/'state/h010.csv').open('w', newline='') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow(('sha256', 'pad', 'record', 'start', 'end_exclusive', 'equal'))
        out.writerows(rows)
        out.writerows((STALE, *row) for row in control)
    if len(rows) != 89 or not all(row[-1] for row in rows):
        raise SystemExit('Mismatch')


if __name__ == '__main__':
    main()
