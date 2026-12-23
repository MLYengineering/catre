"""Offline R21 study of aligned circular cuts. No writer or CATIA calls."""
import argparse
from hashlib import sha256
from itertools import combinations
import json
from math import isclose, isfinite, pi
from pathlib import Path
from struct import pack_into

from catre.cgm_check import counted, decode_targets, objects, payload
from catre.check_document import read_regions
from catre.scope import count, need, read_graph, unpack
from tools.revisions85 import PAIRS

NATIVE = Path(__file__).resolve().parents[1] / 'examples' / 'native'


def arc_key(book, edge):
    refs, _ = decode_targets(edge, payload(book, edge, 94), 4)
    ends = []
    for point in refs[2:]:
        sources, tail = counted(point, payload(book, point, 6))
        need(len(sources) == 2, 'point support count')
        _, circle = decode_targets(sources[-1], payload(book, sources[-1], 25), 1)
        ends.append((*unpack(circle, 0, '3d'), *unpack(tail, 0, 'd')))
    first, last = ends
    need(first[:3] == last[:3] and first[2] > 0 and
         abs(last[3] - first[3] - pi * first[2]) < 1e-8, 'expected half arc')
    return first


def wall_key(book, face):
    refs, _ = counted(face, payload(book, face, 95))
    need(len(refs) == 2, 'single loop')
    cylinder, loop = refs
    surface = payload(book, cylinder, 40)
    need(len(surface) >= 49 and surface[24] == 46, 'aligned cylinder')
    curves, _ = counted(loop, payload(book, loop, 98))
    need(len(curves) == 9 and curves[-1] == cylinder, 'four-edge loop')
    trim = curves[0]
    support, data = decode_targets(trim, payload(book, trim, 24), 1)
    need(support == [cylinder] and data[:2] == bytes([1, 0]), 'axial trim')
    return (*unpack(surface, 0, '2d'), *unpack(surface, 41, 'd'), *unpack(data, 2, 'd'))


def trace(history, book):
    scopes, cells, _ = read_graph(history)

    def tag(cell):
        data = cell.details
        need(len(data) >= 5 and not data[-1], 'cell tag')
        return count(data, len(data) - 5)

    rows = []
    for scope in scopes.values():
        for number in scope.nodes:
            cell = cells[number]
            if cell.owner != scope.serial or len(cell.parents) != 1:
                continue
            face = tag(cell)
            if book[face][0] != 95:
                continue
            refs, _ = counted(face, book[face][1])
            if not refs or book[refs[0]][0] != 40:
                continue
            parent = cells[cell.parents[0]]
            edge = tag(parent)
            wall, arc = wall_key(book, face), arc_key(book, edge)
            need(all(map(isfinite, wall + arc)), 'nonfinite chart')
            rows.append(dict(operation=scope.feature, cell=number, parent=parent.serial,
                             sketch=scopes[parent.owner].feature, face=face, edge=edge,
                             offset=cell.offset + 16, wall=wall, arc=arc))
    return sorted(rows, key=lambda row: row['cell'])


def errors(rows, dimensions):
    return [row['cell'] for row in rows if any(
        not isclose(x, y, rel_tol=0, abs_tol=1e-8)
        for x, y in zip(row['wall'][:dimensions], row['arc'][:dimensions]))]


def trial(raw):
    regions = read_regions(raw)
    book = objects(regions[20].payload)
    history = regions[23].payload
    rows = trace(history, book)
    need(len(rows) >= 2 and not errors(rows, 4), 'baseline')
    swaps = xyz = full = 0
    for a, b in combinations(rows, 2):
        changed = bytearray(history)
        for dest, src in ((a, b), (b, a)):
            need(count(history, dest['offset']) == dest['parent'], 'parent location')
            pack_into('<I', changed, dest['offset'], src['parent'])
        after = trace(changed, book)
        swaps += 1
        xyz += bool(errors(after, 3))
        full += errors(after, 4) == [a['cell'], b['cell']]
    return dict(sha256=sha256(raw).hexdigest(), history_base=regions[23].offset,
                rows=rows, swaps=swaps, center_radius=xyz, with_start=full)


def report(dev=None):
    results = {name: trial((NATIVE / name).read_bytes())
               for name in ('K5_9.CATPart', 'K5_11.CATPart')}
    if dev:
        for i, digest in enumerate(PAIRS['version'], 1):
            raw = (dev / digest).read_bytes()
            need(sha256(raw).hexdigest() == digest, 'revision digest')
            results[f'v{i}'] = trial(raw)
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dev', nargs='?', type=Path)
    print(json.dumps(report(parser.parse_args().dev), indent=2))
