"""H-120. Recompute the H-077 shaft sketch and its wire in memory only."""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
from math import dist, fsum, hypot, isfinite, tau
from pathlib import Path
from struct import pack_into

from catre.axis_constraints import line_operands
from catre.bore56 import LINE, POINT
from catre.centering import attrs, local_point
from catre.cgm_check import counted, decode_targets, objects, payload
from catre.lineage import serial_fields
from catre.radius import numbers
from catre.scope import allocations, need, read_graph, unpack
from catre.sections import end_of
from tools import dependencies113 as wires, loops116, solver77, spread114

EPS = 1e-8
CASES = ({17: 1}, {18: 1}, {19: 1}, {20: 1}, {17: 6}, {17: 3, 19: -6}, {18: 1, 20: 1})


@dataclass(frozen=True)
class Edit:
    owner: int
    field: str
    start: int
    value: float
    fmt: str = 'd'

    @property
    def stop(self):
        return self.start + (8 if self.fmt == 'd' else 4)


def apply(data, edits):
    buf = bytearray(data)
    end = 0
    for e in sorted(edits, key=lambda x: x.start):
        need(end <= e.start and e.stop <= len(data) and isfinite(e.value), 'invalid scalar edit')
        try:
            pack_into('<'+e.fmt, buf, e.start, e.value)
        except OverflowError as exc:
            raise ValueError('scalar out of range') from exc
        end = e.stop
    return bytes(buf)


def _operands(book, i, values):
    """Preserve compact constants and the line trailer. Only change existing doubles."""
    row = book.rows[i]
    packet = attrs(book.data, row)
    header = POINT if row.kind == '2DPoint' else LINE
    need(packet.count(header) == 1, 'geometry packet')
    p = packet.index(header)+len(header)
    base = end_of(book.data, row.offset+7, row.end, 6)+6
    fields = ('x', 'y') if header == POINT else ('x', 'y', 'u', 'v', 'low', 'high')
    for field, new in zip(fields, values, strict=True):
        (old,), q = numbers(packet, p, 1)
        if abs(old-new) > 1e-10:
            need(packet[p] == 230 and q == p+9, 'variable width operand')
            yield Edit(i, field, base+p+1, new)
        p = q
    need(packet.startswith(b'\xfe' if header == POINT else b'\xe7\xfe', p), 'geometry trailer')


def line(values, da, db, *, keep_high=False):
    """Move the supporting line and its trims, retaining the original direction branch."""
    x, y, u, v, lo, hi = values
    if da == db:
        return x+da[0], y+da[1], u, v, lo, hi
    if u == 0:
        need(da[0] == db[0] and abs(v) == 1, 'vertical line')
        return x+da[0], y, u, v, lo+v*da[1], hi+v*db[1]
    if v == 0:
        need(da[1] == db[1] and abs(u) == 1, 'horizontal line')
        return x, y+da[1], u, v, lo+u*da[0], hi+u*db[0]
    dx, dy = u*(hi-lo)+db[0]-da[0], v*(hi-lo)+db[1]-da[1]
    length = hypot(dx, dy)
    need(length > EPS and u*dx > 0 and v*dy > 0, 'taper branch')
    du, dv = dx/length, dy/length
    t, delta = (hi, db) if keep_high else (lo, da)
    return (x+delta[0]+(u-du)*t, y+delta[1]+(v-dv)*t, du, dv,
            hi-length if keep_high else lo, hi if keep_high else lo+length)


def _coordinates(book, path):
    return {i: local_point(book.data, book.rows[i]) for i in path['points']}


def _section(book, sketch, path, center, delta):
    """Closed form for a cylinder, shoulder and taper. Cross-check H-113 propagation."""
    tip, _, _, barrel, base = path['lines']
    origin, outer, corner, inner, end, foot = reversed(path['points'])
    need(origin == sketch['axes'][0] and not path['closed'], 'open section at origin')
    dimensions = {tuple(d['targets']): d['length'] for d in sketch['dimensions']}
    keys = [(base,), (barrel,), (center, inner), (tip,), (center,)]
    need(set(dimensions) == set(keys) and len(dimensions) == 5, 'section dimensions')
    dr, dw, ds, dt, dl = (delta[dimensions[key]] for key in keys)
    moves = dict(zip((origin, outer, corner, inner, end, foot),
                     [(0, 0), (0, dr), (dw, dr), (dw, ds), (dl, dt), (dl, 0)], strict=True))
    ends = {}
    for i in [*path['lines'], center]:
        fields = serial_fields(book.rows[i], book.w)
        ends[i] = fields['StartPoint'], fields['EndPoint']
    route = path['points']
    need(ends[center] == (foot, origin) and
         all(ends[i] == (b, a) for i, a, b in zip(path['lines'], route[:-1], route[1:], strict=True)),
         'section orientation')
    predicted = wires._solve(book, sketch, ends, delta)
    need(sorted(i for i, d in moves.items() if hypot(*d) > EPS) == predicted, 'solver disagreement')
    old = _coordinates(book, path)
    xy = {i: (x+moves[i][0], y+moves[i][1]) for i, (x, y) in old.items()}
    for points in (old, xy):
        radius, width, step, small, length = [points[k][j] for k, j in
            ((outer, 1), (corner, 0), (inner, 1), (end, 1), (foot, 0))]
        need(radius > step+EPS and step > small+EPS and small > EPS
             and length > width+EPS and width > EPS, 'invalid shoulder or taper')
    return ends, moves, xy


def specification(book, sketch, path, center, increments, *, keep_high=False):
    terms = wires._coefficients(book, sketch['dimensions'])
    sources = {i for pairs in terms.values() for i, _ in pairs}
    need(all(type(i) is int and i in sources and type(v) in (float, int) and isfinite(v)
             and (v == 0 or abs(v) > EPS) for i, v in increments.items()), 'source edit')
    delta = {i: fsum(w*increments.get(k, 0) for k, w in pairs) for i, pairs in terms.items()}
    # A nonzero change below the float32 box comparison resolution is inconclusive.
    need(all(dx == 0 or abs(dx) > 2e-5 for dx in delta.values()), 'unresolved dimension change')
    ends, moves, points = _section(book, sketch, path, center, delta)
    edits = []
    for i, dx in {**increments, **delta}.items():
        if dx:
            node = book.nodes[i]
            need(node.payload and book.data[node.payload-1] == 230 and node.value+dx > EPS,
                 'length operand')
            edits.append(Edit(i, 'length', node.payload, node.value+dx))
    for i, xy in points.items():
        if i != sketch['axes'][0]:
            edits.extend(_operands(book, i, xy))
    for i, (a, b) in ends.items():
        values = line_operands(book.data, book.rows[i], 6)
        result = line(values, moves[a], moves[b], keep_high=keep_high)
        edits.extend(_operands(book, i, result))
    return edits, ends, points


def _segments(book, edge):
    """Bound the R21 map and both incidence parameters, including repeated copies."""
    (_, _, high, low), _ = decode_targets(edge, payload(book, edge, 94), 4)
    (mapping, curve), first = counted(high, payload(book, high, 6))
    _, last = counted(low, payload(book, low, 6))
    need(high != low and first[8::9] == last[8::9] == b'\x05\x05', 'incidence mode')
    (plane,), data = decode_targets(curve, payload(book, curve, 24), 1)
    need(unpack(payload(book, plane, 39), 0, '3dB3d') == (0, 0, 0, 206, -1, 0, 1),
         'shaft placement')
    (target,), extent = counted(mapping, payload(book, mapping, 36))
    need(target == curve and extent == b'\x0f'+data[-16:], 'map interval')
    # H-113 checks both endpoint lists, both duplicate values, domain and sense.
    a, b = wires._segment(book, edge, False)
    return curve, data, mapping, low, high, a, b


def _bounds(points):
    x, y = zip(*points.values(), strict=True)
    return (-max(x)-.001, .001, -.001, .001, -.001, max(y)+.001)


def wire(cgm, path, body, ends, points):
    """Derive a second parameterization from solved endpoints, independent of line trims."""
    book = objects(cgm)
    end = {f.tag: f.end for f in allocations(cgm)}
    edits = []

    def replace(tag, label, start, values):
        for j, value in enumerate(values):
            pos = start+8*j
            if abs(unpack(cgm, pos, 'd')[0]-value) > 1e-10:
                edits.append(Edit(tag, label, pos, value))

    for i, edge in zip(path['lines'], path['edges'], strict=True):
        curve, data, mapping, low, high, a, b = _segments(book, edge)
        p, q = (points[k] for k in ends[i])
        if max(dist(a, p), dist(b, q)) < EPS:
            continue
        if data[0] == 1:
            length = dist(p, q)
            need(length > EPS, 'collapsed wire')
            values = [(p[0]+q[0])/2, (p[1]+q[1])/2, (q[0]-p[0])/length,
                      (q[1]-p[1])/length, -length/2, length/2]
        elif data[0] == 5:
            values = [p[0], p[1], q[1]]
        else:
            need(data[0] == 9, 'unknown chart')
            values = [p[1], p[0], q[0]]
        replace(curve, 'curve', end[curve]-len(data)+1, values)
        lo, hi = values[-2:]
        replace(mapping, 'map', end[mapping]-16, [lo, hi])
        for tag, value in ((low, lo), (high, hi)):
            for offset in (18, 9):
                replace(tag, 'incidence', end[tag]-offset, [value])
    for j, value in enumerate(_bounds(points)):
        pos = end[body]-25+4*j
        if abs(unpack(cgm, pos, 'f')[0]-value) > 1e-5:
            edits.append(Edit(body, 'bounds', pos, value, 'f'))
    return edits


def check_wire(cgm, path, body, ends, points):
    book = objects(cgm)
    (_,), tail = counted(body, payload(book, body, 91))
    need(len(tail) == 27 and tail[:2] == b'\x05\x01' and tail[-1] == 3 and
         all(abs(a-b) < 1e-5 for a, b in zip(unpack(tail, 2, '6f'), _bounds(points))),
         'wire bounds')
    for i, edge in zip(path['lines'], path['edges'], strict=True):
        *_, a, b = _segments(book, edge)
        start, stop = ends[i]
        need(max(dist(a, points[start]), dist(b, points[stop])) < EPS, 'wire endpoints')


def _read(streams):
    book = solver77.Sketches(streams['CATPrtCont'], 0)
    sketch, = book.all()
    need(sketch['role'] == 'Shaft' and book.data[83:88] == b'V5R21', 'R21 shaft required')
    ea = sketch['sketch']
    history, cgm = streams['CATMFBRP'], streams['CGMGeom']
    plan = loops116.predict(book, ea)
    path, = loops116.match(book, plan, history, cgm)
    member = wires.membership(book, streams, ea)
    center, = plan['omitted']
    need(member['excluded']['center'] and member['excluded']['line'] == center, 'axis membership')
    scope, = [s for s in read_graph(history)[0].values() if s.feature == ea]
    return book, sketch, path, center, scope.body


def revised(streams, increments, *, keep_high=False):
    """Return logical streams only. The saved solid deliberately stays at its original size."""
    book, sketch, path, center, body = _read(streams)
    spec, ends, points = specification(book, sketch, path, center, increments, keep_high=keep_high)
    cgm = streams['CGMGeom']
    check_wire(cgm, path, body, ends, _coordinates(book, path))
    geometry = wire(cgm, path, body, ends, points)
    result = dict(streams, CATPrtCont=apply(book.data, spec), CGMGeom=apply(cgm, geometry))
    updated, _, route, axis, tag = _read(result)
    need((route, axis, tag) == (path, center, body), 'unexpected topology change')
    xy = _coordinates(updated, path)
    need(all(dist(points[i], xy[i]) < EPS for i in xy), 'incorrect placement')
    check_wire(result['CGMGeom'], path, body, ends, xy)
    return result, spec, geometry


def _rims(streams, book, sketch):
    """Read the three planar faces of the actual result separately from the wire."""
    tags = objects(streams['CGMGeom'])
    op = sketch['operation']
    result = serial_fields(book.rows[op], book.w)['ResultOUT']
    scope, = [s for s in read_graph(streams['CATMFBRP'])[0].values() if s.feature == result]
    tag = scope.body
    for kind in (91, 101, 96):
        (tag,), _ = counted(tag, payload(tags, tag, kind))
    faces, _ = counted(tag, payload(tags, tag, 97))
    rings = []
    for face in faces:
        (plane, *loops), _ = counted(face, payload(tags, face, 95))
        if tags[plane][0] != 39:
            continue
        x, y, z, direction, u, v = unpack(payload(tags, plane, 39), 0, '3dB2d')
        need((y, direction, u, v) == (0, 93, 1, 1), 'result plane')
        for loop in loops:
            (curve, e, other, f, support), _ = counted(loop, payload(tags, loop, 98))
            (surface,), data = decode_targets(curve, payload(tags, curve, 25), 1)
            cx, cy, r, lo, hi, sense, phase = unpack(data, 0, '5dBd')
            need(surface == support == plane and e != f and curve == other and
                 cx == 0 and cy == -z and r > 0 and sense == 1 and phase == lo
                 and abs(hi-lo-tau*r) < EPS, 'result rim')
            rings.append((-x, r))
    need(len(rings) == len(set(rings)) == 4, 'four distinct rims')
    return rings


def _missing(points, samples, tolerance):
    return sorted(i for i, p in points.items() if p[1] > EPS and
                  not any(dist(p, sample) < tolerance for sample in samples))


def _omissions(old, new, edits, check):
    rejected = Counter()
    for e in edits:
        stale = new[:e.start]+old[e.start:e.stop]+new[e.stop:]
        try:
            check(stale)
        except ValueError as exc:
            rejected[str(exc)] += 1
        else:
            raise AssertionError(f'missed {e.owner} {e.field} at {e.start}')
    return dict(rejected)


def _spans(edits):
    return [[e.owner, e.field, e.start, e.stop] for e in sorted(edits, key=lambda x: x.start)]


def trial(streams, increments, mesh):
    book, sketch, path, center, body = _read(streams)
    before = _coordinates(book, path)
    result, spec, geo = revised(streams, increments)
    updated = solver77.Sketches(result['CATPrtCont'], 0)
    points = _coordinates(updated, path)
    ends = {i: (a, b) for i, a, b in zip(path['lines'], path['points'][1:],
                                        path['points'][:-1], strict=True)}
    ends[center] = path['points'][0], path['points'][-1]
    moved = sorted(i for i in points if dist(points[i], before[i]) > EPS)
    lines = sorted(i for i, pair in ends.items() if set(pair).intersection(moved))
    affected = sorted({e.owner for e in spec if e.field != 'length'})
    need(affected == sorted(moved+lines), 'geometry records')
    projection = spread114.project(book, sketch)
    reached = {i for k in increments for i in spread114.trace(projection, k)['reached']}
    tags = objects(streams['CGMGeom'])
    stale = []
    for i, edge in zip(path['lines'], path['edges'], strict=True):
        a, b = wires._segment(tags, edge, False)
        start, stop = ends[i]
        if max(dist(a, points[start]), dist(b, points[stop])) > EPS:
            stale.append(i)
    need(sorted(stale) == sorted(set(lines)-{center}), 'wire change set')
    rings = _rims(result, updated, sketch)
    missing = _missing(points, rings, EPS)
    need(rings == _rims(streams, book, sketch) and not _missing(before, rings, EPS)
         and missing == _missing(points, mesh, 1e-4)
         and missing == [i for i in moved if before[i][1] > EPS], 'saved rim disagreement')
    spec_bad = _omissions(book.data, result['CATPrtCont'], spec,
                          lambda data: solver77.Sketches(data, 0).all())
    wire_bad = _omissions(streams['CGMGeom'], result['CGMGeom'], geo,
                          lambda data: check_wire(data, path, body, ends, points))
    alternate, alt_spec, _ = revised(streams, increments, keep_high=True)
    need(alternate['CGMGeom'] == result['CGMGeom'], 'trim choice changed wire')
    inverse, _, _ = revised(result, {k: -dx for k, dx in increments.items()})
    restored = _coordinates(solver77.Sketches(inverse['CATPrtCont'], 0), path)
    need(all(dist(restored[i], before[i]) < EPS for i in before), 'inverse geometry')
    residue = {k: sum(x != y for x, y in zip(streams[k], inverse[k], strict=True))
               for k in ('CATPrtCont', 'CGMGeom')}
    return dict(increments_mm={str(k): v for k, v in increments.items()},
                changed_lengths=sorted(e.owner for e in spec if e.field == 'length'
                                       and e.owner not in increments),
                moved_points=moved, moved_lines=lines, stale_wire=sorted(stale),
                outside_marker_path=sorted(set(affected)-reached),
                stale_rim_points=missing, spec_omissions=spec_bad, wire_omissions=wire_bad,
                spec_scalars=len(spec), wire_scalars=len(geo),
                map_scalars=sum(e.field == 'map' for e in geo),
                alternate_trim_offsets=sorted({e.start for e in alt_spec} ^ {e.start for e in spec}),
                inverse_differing_bytes=residue)


def audit(folder):
    from catpart.geometry.export import export_mesh_with_faces
    digest, release, _ = solver77.DEV[1]
    raw = spread114.checked(folder, digest)
    streams = wires.streams(raw)
    book, sketch, path, _, _ = _read(streams)
    rings = _rims(streams, book, sketch)
    _, vertices, triangles, groups = export_mesh_with_faces(raw)
    mesh = [(-x, hypot(y, z)) for x, y, z in vertices]
    need(mesh and all(sum(dist(p, q) < 1e-4 for q in rings) == 1 for p in mesh)
         and not _missing(_coordinates(book, path), mesh, 1e-4), 'mesh rims')
    need(revised(streams, {})[0] == streams, 'no-op changed bytes')
    _, spec, geo = revised(streams, {18: 1})
    return dict(catia_tested=False, sha256=digest, release=release,
                observed=dict(solver=sketch['solver'], sketch=sketch['sketch'],
                              wire=path['edges'], solid_rims_mm=[list(p) for p in rings],
                              display_vertices=len(mesh), triangles=len(triangles), groups=len(groups)),
                span_columns=['owner', 'field', 'start', 'stop'],
                input18_plus1=dict(CATPrtCont=_spans(spec), CGMGeom=_spans(geo)),
                trials=[trial(streams, case, mesh) for case in CASES])


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('dev', type=Path, help='local SHA-named H-048 inputs')
    print(json.dumps(audit(cli.parse_args().dev), indent=1, allow_nan=False))
