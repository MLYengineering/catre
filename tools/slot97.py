"""Read-only R21 round-ended slot. Cross-check joins, report ranks and saved wire."""
import argparse
import json
from math import cos, dist, fsum, pi, sin, tau
from pathlib import Path

from catre.check_document import read_regions
from catre.scope import need
from tools import report97
from tools.sketch_links94 import _Sketches, _reason, UNSUPPORTED
from tools.wire97 import read_wire

TOL = 1e-8


def arc(row):
    """Read a positive half turn. A decreasing upper limit crosses zero."""
    x, y, rotation, r, lo, hi = row['coefficients']
    sweep = (hi-lo) % tau
    need(rotation == 0 and r > TOL and 0 <= lo < tau and 0 <= hi < tau
         and abs(sweep-pi) < TOL, 'slot half turn')

    def point(t):
        return [x+r*cos(t), y+r*sin(t)]

    need(dist(point(lo), row['a']) < TOL and dist(point(hi), row['b']) < TOL,
         'arc endpoint disagreement')
    return dict(**row, kind='arc', center=[x, y], radius=r, stored_rad=[lo, hi],
                sweep_rad=sweep, mid=point(lo+sweep/2))


class _Slot(_Sketches):
    def circle(self, i, points, origin):
        # Both trimmed circles and lines carry the same endpoint descriptors.
        # The parent has already checked line coefficients only on 2DLine.
        return arc(self.line(i, points))


def cycle(rows, pairs):
    """Infer traversal from directed point references, without using ranks or XY."""
    need(len(rows) == len(pairs) == 4, 'slot cardinality')
    starts = {r['start']: i for i, r in enumerate(rows)}
    ends = {r['end'] for r in rows}
    need(len(ends | starts.keys()) == 8, 'expected eight distinct endpoints')
    successor = {}
    for a, b in pairs:
        if a in starts:
            a, b = b, a
        need(a in ends and b in starts and a not in successor, 'slot coincidence direction')
        successor[a] = starts[b]
    order, i = [], 0
    while i not in order:
        order.append(i)
        i = successor[rows[i]['end']]
    need(len(order) == 4 and i == 0, 'one directed slot cycle')
    return order


def profile(rows, pairs, ranks):
    """Check the two tangent half turns and integrate the oriented boundary."""
    order = cycle(rows, pairs)
    expected = [order.index(i)+1 for i in range(4)]
    need(ranks == expected, 'report order contradicts endpoint cycle')
    path = [rows[i] for i in order]
    need([r['kind'] for r in path] == ['line','arc']*2, 'alternating line and arc')
    for prev, nxt in zip(path, path[1:]+path[:1]):
        need(dist(prev['b'], nxt['a']) < TOL, 'slot endpoint gap')
    need(abs(path[1]['radius']-path[3]['radius']) < TOL, 'unequal slot radii')
    for line, turn in zip(path[::2], path[1::2]):
        a, b = line['a'], line['b']
        length = dist(a, b)
        need(length > TOL, 'zero slot length')
        # The midpoint of the outgoing arc extends the incoming line direction.
        xy = [c + turn['radius']*(v-u)/length for c,u,v in zip(turn['center'],a,b)]
        need(dist(xy, turn['mid']) < TOL, 'wrong slot side')
    chords = fsum(r['a'][0]*r['b'][1]-r['a'][1]*r['b'][0] for r in path)
    segments = fsum(r['radius']**2*(r['sweep_rad']-sin(r['sweep_rad'])) for r in path[1::2])
    area = (chords + segments)/2
    need(area > 0, 'slot winding')
    return dict(traversal=[i+1 for i in order], ranks=expected, area_mm2=area)


def specification(book, ea):
    s = book.extract(ea)
    need(len(s['lines']) == len(s['circles']) == 2 and len(s['points']) == 8
         and len(s['constraints']) == len(s['coincidences']) == 4, 'slot sketch members')
    by = {r['ea']: r for r in s['circles']}
    for r in s['lines']:
        mid = [(a+b)/2 for a,b in zip(r['a'], r['b'])]
        by[r['ea']] = dict(**r, kind='line', mid=mid)
    rows = [by[i] for i in s['roster'] if i in by]
    reports = [report97.report(book, r['ea']) for r in rows]
    need(all(reports), 'slot missing ReportName')
    ranks, spans = zip(*reports)
    result = profile(rows, s['coincidences'], list(ranks))
    return dict(**result, sketch=ea, support_ea=s['axis'], solver=s['solver'],
                pairs=s['coincidences'], rows=rows, report_spans=list(spans))


def compare_wire(spec, wire):
    for ordinal, edge in zip(spec['traversal'], wire['edges'], strict=True):
        r = spec['rows'][ordinal-1]
        need(r['kind'] == edge['kind'] and
             all(dist(r[k], edge[k]) < TOL for k in ('a','b','mid')), 'slot wire geometry')
        if r['kind'] == 'arc':
            lo = r['stored_rad'][0]
            need(dist(r['center'], edge['center']) < TOL and abs(r['radius']-edge['radius']) < TOL
                 and dist([lo, lo+r['sweep_rad']], edge['angles']) < TOL, 'slot wire interval')


def inspect(raw, ea):
    try:
        regions = read_regions(raw)
        need(regions[16].payload[83:88] == b'V5R21', 'unsupported specification')
        book = _Slot(regions)
        spec = specification(book, ea)
        tables = report97.compare(book)
        need(ea in tables['sketches'], 'slot missing from mode tables')
        j = tables['sketches'].index(ea)
        start = sum(tables['counts'][:j])
        need(tables['counts'][j] == 4 and
             tables['geometry'][start:start+4] == [r['ea'] for r in spec['rows']],
             'slot mode membership')
        wire = read_wire(raw, ea, spec['support_ea'])
        compare_wire(spec, wire)
        full = report97.vectors(regions[30].payload)
        return dict(spec=spec, mode_span=report97.ordinal_span(full, ea), wire=wire)
    except UNSUPPORTED as exc:
        raise ValueError(_reason(exc)) from exc


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file', type=Path)
    cli.add_argument('--sketch', type=int, required=True)
    args = cli.parse_args()
    try:
        print(json.dumps(inspect(args.file.read_bytes(), args.sketch), indent=1, allow_nan=False))
    except (ValueError, OSError) as exc:
        cli.error(str(exc))
