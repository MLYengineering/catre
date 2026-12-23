"""Read-only R21 circular pocket observations on the H-105 controls."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import hypot
from pathlib import Path

from catre.cgm_check import face_cycles, objects, payload
from catre.check_document import read_regions
from catre.scope import count, need, read_graph, unpack
from tools.ancestry105 import NATIVE, PAIRS, errors, trace


def pattern(circles):
    """Predict entry and floor partitions from aligned, non-touching circles."""
    need(len(circles) in (1, 2), 'one or two circles')
    if len(circles) == 1:
        return 'single', [1], [1]
    (x, y, r), (u, v, s) = circles
    d = hypot(x-u, y-v)
    if d < abs(r-s) - 1e-8:
        return 'nested', [1, 1], [2]
    need(d > r+s+1e-8, 'ambiguous circles')
    return 'disjoint', [2], [1, 1]


def check(circles, entry, floor):
    kind, openings, bottoms = pattern(circles)
    need(sorted(entry) == openings, 'entry partition')
    if not floor:
        need(kind == 'single', 'unsupported multiple through cut')
        return 'through'
    need(sorted(floor) == bottoms, 'floor partition')
    return kind


def observe(history, book):
    scopes, cells, _ = read_graph(history)
    rows = trace(history, book)
    need(rows and not errors(rows, 4), 'arc ancestry')
    by_scope = defaultdict(list)
    for row in rows:
        by_scope[cells[row['cell']].owner].append(row)

    def tag(n):
        data = cells[n].details
        need(len(data) >= 5 and not data[-1], 'face tag')
        return count(data, len(data)-5)

    result = []
    for key, walls in by_scope.items():
        op = scopes[key]
        targets = [a for a in scopes.values() if key in a.inputs]
        need(len(targets) == 1, 'unique immediate result')
        solid = targets[0]
        owners = defaultdict(list)
        for w in walls:
            need(w['cell'] in solid.nodes, 'lost wall')
            circle = tuple(w['arc'][:3])
            for _, cycle in face_cycles(book, w['face']):
                for edge, *_ in cycle:
                    owners[edge].append((circle, w['cell']))
        # The two half-walls share their seams. Rim edges have only one wall.
        need(all(len(v) in (1, 2) for v in owners.values()), 'wall incidence')
        rims = {e:v[0] for e,v in owners.items() if len(v) == 1}
        circles = sorted({tuple(w['arc'][:3]) for w in walls})
        need(len(rims) == 4*len(circles) == 2*len(walls), 'rim count')
        used = set()
        planes = []
        incidence = Counter()
        for n in solid.nodes:
            if book[tag(n)][0] != 95:
                continue
            loops = []
            for surface, cycle in face_cycles(book, tag(n)):
                incidence.update(e for e,*_ in cycle)
                if book[surface][0] != 39:
                    continue
                edges = [e for e,*_ in cycle]
                if not set(edges).intersection(rims):
                    continue
                need(len(edges) == 2 and set(edges) <= rims.keys() and
                     not used.intersection(edges), 'split or repeated rim')
                pair = [rims[e] for e in edges]
                need(pair[0][0] == pair[1][0] and pair[0][1] != pair[1][1], 'mixed rim')
                used.update(edges)
                z, = unpack(payload(book, surface, 39), 16, 'd')
                loops.append(dict(circle=circles.index(pair[0][0]), edges=edges, z=z))
            if loops:
                planes.append(dict(cell=n, face=tag(n), retained=cells[n].owner == key,
                                   loops=loops))
        need(all(n == 2 for n in incidence.values()), 'result edge incidence')
        need(used == set(rims), 'missing rim')
        entry, floor, exit_faces = [], [], []
        for plane in planes:
            heights = {loop['z'] for loop in plane['loops']}
            need(len(heights) == 1, 'plane height')
            z = heights.pop()
            if abs(z) < 1e-8:
                need(not plane['retained'], 'intermediate cap at entry')
                entry.append(plane)
            else:
                need(z > 0, 'positive cut')
                (floor if plane['retained'] else exit_faces).append(plane)
        need(bool(floor) != bool(exit_faces), 'cut termination')
        for side in (entry, floor or exit_faces):
            need(sorted(loop['circle'] for p in side for loop in p['loops']) ==
                 list(range(len(circles))), 'incomplete plane coverage')
        kind = check(circles, [len(p['loops']) for p in entry],
                     [len(p['loops']) for p in floor])
        result.append(dict(operation=op.feature, result=solid.feature, kind=kind,
                           result_edges=len(incidence),
                           circles=circles, entry=entry, floor=floor, exit=exit_faces))
    return sorted(result, key=lambda a:a['operation'])


def inspect(raw):
    regions = read_regions(raw)
    return observe(regions[23].payload, objects(regions[20].payload))


def report(dev=None):
    files = {name:(NATIVE/name).read_bytes() for name in ('K5_9.CATPart','K5_11.CATPart')}
    if dev:
        for i, digest in enumerate(PAIRS['version'], 1):
            raw = (dev/digest).read_bytes()
            need(sha256(raw).hexdigest() == digest, 'input digest')
            files[f'v{i}'] = raw
    return {name:dict(sha256=sha256(raw).hexdigest(), cuts=inspect(raw))
            for name,raw in files.items()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dev', nargs='?', type=Path)
    print(json.dumps(report(parser.parse_args().dev), indent=2))
