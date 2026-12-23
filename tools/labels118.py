"""Offline R21 mixed-slot label and immediate wall checks on the H-097 fixture."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
from math import dist
from pathlib import Path
from struct import pack_into

from catre.cgm_check import counted, objects, payload
from catre.check_document import read_regions
from catre.scope import count, need, read_graph, unpack
from tools import slot97
from tools.ancestry105 import wall_key

ROOT = Path(__file__).resolve().parents[1]
SLOT, = json.loads((ROOT/'state/h097.json').read_text())['slots']


def wall_matches(book, face, row):
    """Bounded to the horizontal lines and aligned half cylinders of this slot."""
    refs, _ = counted(face, payload(book, face, 95))
    surface = refs[0]
    kind, data = book[surface]
    if row['kind'] == 'arc':
        expected = (*row['center'], row['radius'], row['stored_rad'][0]*row['radius'])
        return kind == 40 and dist(wall_key(book, face), expected) < slot97.TOL
    if kind != 39:
        return False
    need(len(data) == 73 and data[24] == 94, 'unsupported plane')
    x, y, z = unpack(data, 0, '3d')
    dx, dy, lo, hi = unpack(data, 25, '4d')
    need(dx in (-1, 1) and dy == 1 and z == lo == 0 and hi > 0, 'horizontal plane')
    return dist((x, y), row['a']) < slot97.TOL and dist((x+dx*hi, y), row['b']) < slot97.TOL


def observe(raw):
    sketch = SLOT['spec']['sketch']
    original = slot97.inspect(raw, sketch)
    spec = original['spec']
    order = slot97.cycle(spec['rows'], spec['pairs'])
    regs = read_regions(raw)
    region = regs[23]
    scopes, cells, _ = read_graph(region.payload)
    book = objects(regs[20].payload)
    scope, = [s for s in scopes.values() if s.feature == sketch]
    edges = {}
    for key in scope.nodes:
        cell = cells[key]
        d = cell.details
        need(not cell.parents and len(d) == 22 and 49 <= d[7] <= 52, 'slot digit')
        edges[count(d, 17)] = cell
    need(len(edges) == 4, 'four sketch edges')
    op, = [s for s in scopes.values() if scope.serial in s.inputs and
           sum(len(cells[k].parents) == 1 and cells[k].owner == s.serial
               for k in s.nodes) == 4]
    walls = []
    for k in op.nodes:
        c = cells[k]
        if c.owner == op.serial and len(c.parents) == 1:
            walls.append((c, count(c.details, len(c.details)-5)))
    rows = []
    for i, row in enumerate(spec['rows']):
        edge, = [e['edge'] for e in original['wire']['edges'] if row['kind'] == e['kind']
                 and all(dist(row[p], e[p]) < slot97.TOL for p in ('a', 'mid', 'b'))]
        cell = edges[edge]
        wall, face = next_unique([(c, f) for c, f in walls if wall_matches(book, f, row)])
        rows.append(dict(ea=row['ea'], kind=row['kind'], edge=edge, cell=cell.serial,
                         rank=order.index(i)+1, label=cell.details[7]-48,
                         label_offset=region.offset+cell.offset+23,
                         parent=wall.parents[0], parent_offset=region.offset+wall.offset+16,
                         face=face))
    need(len({r['face'] for r in rows}) == len({r['cell'] for r in rows}) == 4,
         'one-to-one mapping')
    return rows


def next_unique(items):
    need(len(items) == 1, 'ambiguous or missing wall')
    return items[0]


def trials(raw, rows, mode):
    """For paired edits let the wrong parent point to a compensating digit."""
    checked = 0
    for perm in permutations(range(4)):
        moved = [r['ea'] for i, r in enumerate(rows) if perm[i] != i]
        if not moved:
            continue
        buf = bytearray(raw)
        for i, j in enumerate(perm):
            if mode in ('label', 'paired'):
                buf[rows[j]['label_offset']] = 48+rows[i]['label']
            if mode in ('parent', 'paired'):
                pack_into('<I', buf, rows[i]['parent_offset'], rows[j]['cell'])
        result = observe(bytes(buf))
        for key in ('label', 'parent'):
            need(errors(result, key) == (moved if mode in (key, 'paired') else []),
                 'wrong localization')
        if mode == 'paired':
            lookup = {r['cell']: r['label'] for r in result}
            need(all(lookup[r['parent']] == r['rank'] for r in result),
                 'compensating substitution')
        checked += 1
    return checked


def errors(rows, key):
    target = {'label': 'rank', 'parent': 'cell'}[key]
    return [r['ea'] for r in rows if r[key] != r[target]]


def report(folder):
    raw = (folder/SLOT['digest']).read_bytes()
    need(sha256(raw).hexdigest() == SLOT['digest'], 'H-097 digest')
    rows = observe(raw)
    need(not errors(rows, 'label') and not errors(rows, 'parent'), 'baseline')
    return dict(digest=SLOT['digest'], rows=rows,
                roster_disagreements=[r['ea'] for i, r in enumerate(rows, 1) if r['label'] != i],
                controls={key: trials(raw, rows, key) for key in ('label', 'parent', 'paired')})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    print(json.dumps(report(parser.parse_args().folder), indent=2))
