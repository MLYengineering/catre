"""H-218. Bind a stepped or sharp convex Pad to its directed sketch and through Holes."""
from math import dist

from . import rounded_history, section_wire
from .bore56 import LINE, data_packet
from .centering import attrs, local_point
from .cgm_check import objects
from .lineage import serial_fields
from .scope import need
from .section_profile import SHARP_SIDES
from .sections import compact_at
from .spec_stream import parse, ref


_SIZES = (12, 16)
_TOL = 1e-8


def history(cgm, spec, identity, j, *, polygon=False):
    """Keep the per-cut scopes and allocate one parent cell per Pad wall."""
    n = sum(name.startswith('outer') for name in j.ids)
    need(n in (SHARP_SIDES if polygon else _SIZES), 'unexpected Pad perimeter')
    return rounded_history._history(cgm, spec, identity, j, n, polygon=polygon)


def _check_profile(spec, sketch, wire):
    """Match the sketch roster and ReportName to the ordered CGM wire.

    The circle chart always increases. A re-entrant turn enters at the high
    parameter and leaves at the low one, with negative DataBloc sense.
    """
    stream = parse(spec)
    rows = {r.serial: r for r in stream.rows}
    words = stream.words
    members = serial_fields(rows[sketch], words)['_FtrList']
    need(len(set(members)) == len(members) and set(members) <= rows.keys(), 'Pad sketch roster')
    edges = [rows[k] for k in members if rows[k].kind in ('2DLine', '2DCircle')]
    points = {k: local_point(spec, rows[k]) for k in members if rows[k].kind == '2DPoint'}
    need(len(edges) == len(wire), 'profile edge count')
    # H-192: in a reference-plane R21 sketch, the count tracks the last
    # report rank. Copying the four-edge count leaves a stale operand.
    ranks = b'\xfe' + ref(words, 'LastReportName')
    data = attrs(spec, rows[sketch])
    need(data.count(ranks) == 1, 'LastReportName field')
    count, pos = compact_at(data, data.index(ranks)+len(ranks))
    need(data[pos:pos+4] == bytes.fromhex('e8c01c37'), 'LastReportName descriptor')
    last, stop = compact_at(data, pos+4)
    need(data[stop:stop+1] == b'\xfe' and last == len(edges) and count == 619+last,
         'LastReportName count or rank')
    sense = ref(words, 'Sense') + bytes.fromhex('d368e8c01c3782fe')
    report = ref(words, 'ReportName') + bytes.fromhex('d593e8e01c378281')
    handles = []
    for label, (row, edge) in enumerate(zip(edges, wire, strict=True), 1):
        data = attrs(spec, row)
        need(data.count(report) == 1 and b'\xfe'+sense+report in data, 'profile Sense and ReportName')
        rank, stop = compact_at(data, data.index(report)+len(report))
        need(rank == label and data[stop:] == b'\xfe\xfe', 'profile rank differs from history')
        links = serial_fields(row, words)
        expected = {'StartPoint': edge.start, 'EndPoint': edge.end}
        if edge.center is not None:
            expected['Center'] = edge.center
        need(links.keys() == expected.keys() and all(links[k] in points and
             dist(points[links[k]], xy) < _TOL for k, xy in expected.items()), 'profile point binding')
        handles.extend(links.values())
        values, _, _ = data_packet(data, ref(words, 'DataBloc')+b'\xd5\x3d', LINE, 7)
        if edge.center is None:
            x, y, dx, dy, lo, hi, sign = values
            need(row.kind == '2DLine' and sign == 1 and (dx, dy) == edge.direction
                 and dist((lo, hi), (edge.lo, edge.hi)) < _TOL
                 and dist((x+dx*lo, y+dy*lo), edge.start) < _TOL
                 and dist((x+dx*hi, y+dy*hi), edge.end) < _TOL, 'line differs from wire')
        else:
            x, y, turn, radius, start, end, sign = values
            limits = (edge.hi, edge.lo) if edge.reverse else (edge.lo, edge.hi)
            need(row.kind == '2DCircle' and turn == 0 and radius == edge.radius
                 and sign == (-1 if edge.reverse else 1) and dist((x, y), edge.center) < _TOL
                 and dist((start*radius, end*radius), limits) < _TOL, 'directed arc differs from wire')
    # Coincident endpoints remain separate handles in this sketch family.
    need(len(handles) == len(set(handles)) == len(points), 'reused or unbound sketch point')
    return tuple(row.serial for row in edges)


def verify(cgm, spec, graph, *, polygon=False):
    """Trace saved scopes, cell labels, profile carriers and all intermediate shells."""
    book = objects(cgm)
    sizes = SHARP_SIDES if polygon else _SIZES
    result, profile = rounded_history._verify(book, spec, graph, sizes, polygon=polygon)
    wire = section_wire.read_wire(book, profile.body)
    result['profile_serials'] = _check_profile(spec, profile.feature, wire)
    result['reentrant_labels'] = tuple(i for i, edge in enumerate(wire, 1) if edge.reverse)
    return result
