"""Read-only local circle ordinal experiment on the H-083 development cohort."""
import argparse
from itertools import permutations
import json
from math import dist
from pathlib import Path

from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.scope import count, need, read_graph
from tools.ancestry105 import arc_key
from tools.audit83 import inputs
from tools.sketch_links94 import scan, wire_support


def inspect(raw, sketch):
    """Use cell tags directly. Neither wire nor cell sequence selects a circle."""
    circles = [(*c['xy'], c['radius']) for c in sketch['circles']]
    need(1 <= len(circles) <= 3 and not sketch['lines'], 'full circle scope')
    regions = read_regions(raw)
    region = regions[23]
    scopes, cells, _ = read_graph(region.payload)
    book = objects(regions[20].payload)
    matches = [s for s in scopes.values() if s.feature == sketch['ea']]
    need(len(matches) == 1, 'unique sketch scope')
    scope = matches[0]
    rows = []
    for key in scope.nodes:
        cell = cells[key]
        d = cell.details
        need(cell.owner == scope.serial and not cell.parents and len(d) == 22 and
             d[:7] == bytes.fromhex('00050001000000') and
             d[8:17] == bytes.fromhex('000000000001000400') and d[-1] == 0,
             'unsupported cell layout')
        digit = d[7] - 48
        need(1 <= digit <= len(circles), 'ordinal range')
        edge = count(d, 17)
        arc = arc_key(book, edge)
        hits = [i for i, circle in enumerate(circles, 1) if dist(circle, arc[:3]) < 1e-8]
        need(len(hits) == 1, 'ambiguous or missing circle')
        offset = region.offset + cell.offset + 10 + 6 + 7
        need(raw[offset] == d[7], 'label offset')
        rows.append((offset, edge, digit, hits[0]))
    expected = [n for n in range(1, len(circles)+1) for _ in range(2)]
    need(len({r[1] for r in rows}) == len(rows) and
         sorted(r[2] for r in rows) == sorted(r[3] for r in rows) == expected,
         'two distinct edges per circle')
    return sorted(rows)


def experiment(raw, sketch):
    rows = inspect(raw, sketch)
    wire = wire_support(raw, sketch)
    need(wire['matched'] and all(d == hit for _, _, d, hit in rows), 'baseline')
    labels = tuple(r[2] for r in rows)
    trials = 0
    for alt in sorted(set(permutations(labels)) - {labels}):
        buf = bytearray(raw)
        for (pos, _, _, _), digit in zip(rows, alt):
            buf[pos] = 48 + digit
        changed = bytes(buf)
        actual = {p for p, _, d, hit in inspect(changed, sketch) if d != hit}
        expected = {r[0] for r, d in zip(rows, alt) if r[2] != d}
        need(actual == expected and actual and wire_support(changed, sketch) == wire,
             'label control')
        trials += 1
    return dict(ea=sketch['ea'], edges=[r[1] for r in rows],
                offsets=[r[0] for r in rows], digits=''.join(map(str, labels)),
                alternatives=trials)


def report(folder):
    files = {}
    unsupported = []
    for digest, _, raw in inputs(folder):
        decoded = scan(raw)
        unsupported.extend([digest, item['ea'], item['reason']] for item in decoded['unsupported'])
        files[digest] = [experiment(raw, sk) for sk in decoded['sketches'] if sk['circles']]
    rows = [r for group in files.values() for r in group]
    return dict(documents=len(files), with_circles=sum(map(bool, files.values())),
                profiles=len(rows), edges=sum(len(r['edges']) for r in rows),
                alternatives=sum(r['alternatives'] for r in rows),
                unsupported=unsupported, files=files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    print(json.dumps(report(parser.parse_args().folder), indent=1))
