"""Offline R21 study of center lines, reported contours and saved revolution surfaces."""
import argparse
from collections import Counter
import json
from math import dist, hypot
from pathlib import Path
from struct import pack, pack_into

from catre.assembly import indexed
from catre.centering import local_point
from catre.cgm_check import counted, decode_targets, objects, payload
from catre.check_document import read_regions
from catre.foundation import compact
from catre.lineage import serial_fields
from catre.scope import count, need, read_graph, unpack
from catre.spec_stream import ref
from tools import audit83, audit97, native94, report97, sketch_links94, slot97, solver77, wire97

ROOT = Path(__file__).resolve().parents[1]
FLAGS = bytes.fromhex('82e8e00a37828101fe')
TOL = 1e-8


class _Revolution(sketch_links94._Sketches):
    """Retain H-077 endpoint checks on every line except a positively identified axis."""

    def __init__(self, regions):
        need(regions[16].payload[83:88] == b'V5R21', 'unsupported specification')
        super().__init__(regions)

    def line_endpoints(self, sketch, origin, i):
        if i != serial_fields(self.rows[sketch], self.w).get('CurrentCenterLine'):
            return super().line_endpoints(sketch, origin, i)
        need(self.owners[i] == sketch and not self.rows[i].data, 'center line links')
        self.packet(i, 'MngFlgs', FLAGS)
        need(report97.report(self, i) is None, 'reported center line')


def specification(book, ea):
    """Predict contour membership using the sketch and constraint links only."""
    fields = serial_fields(book.rows[ea], book.w)
    center = fields['CurrentCenterLine']
    members = fields['_FtrList']
    lines = [i for i in members if book.rows[i].kind == '2DLine']
    need(center in lines and len(lines) == 5, 'local center line')
    book.packet(ea, 'CurrentCenterLine', bytes.fromhex('82e8c01737fefe'))
    book.oid(center, '2DLine')
    info = book.inspect(ea)
    book.roster(ea)
    need(info['types'] == [34]*4, 'four point coincidences')
    points = {i: list(local_point(book.data, book.rows[i])) for i in members
              if book.rows[i].kind == '2DPoint'}
    need(len(points) == 8 and all(not book.rows[i].data for i in points), 'profile points')
    expected = [info['support'], info['solver'], *lines, *points, *info['constraints']]
    need(sorted(expected) == sorted(members), 'unexpected sketch members')
    contour = [book.line(i, points) for i in lines if i != center]
    pairs = []
    for key in info['constraints']:
        links = solver77.constraint(book.rows[key].data, book.w)
        pairs.append([i for i, _ in links['elts']])
    order = slot97.cycle(contour, pairs)
    ranks = [order.index(i)+1 for i in range(len(order))]
    x, y, u, v, lo, hi = book.geometry(center)
    need((u, v) == (0, 1) and lo < hi, 'expected vertical center line')
    axis = dict(ea=center, a=[x, y+lo], b=[x, y+hi])
    by_ea = {row['ea']: row for row in [*contour, axis]}
    return dict(sketch=ea, support=info['support'], center=axis, contour=contour,
                ranks=ranks, lines=[by_ea[i] for i in lines])


def _mode(book, spec):
    tables = report97.compare(book)
    j = tables['sketches'].index(spec['sketch'])
    start = sum(tables['counts'][:j])
    section = slice(start, start+tables['counts'][j])
    need(tables['geometry'][section] == [r['ea'] for r in spec['contour']]
         and tables['ordinals'][section] == spec['ranks'], 'contour membership or rank')
    # The final two tables are the parallel ID and serial vectors.
    serials = len(book.regions[30].payload)-4*len(tables['geometry'])
    ids = serials-4-4*len(tables['geometry_ids'])
    return {key: [base+4*section.start, base+4*section.stop]
            for key, base in [('ids', ids), ('serials', serials)]}


def _tag(cell):
    data = cell.details
    need(data[-9:-5] == b'\1\0\4\0' and data[-1] == 0, 'edge tag')
    return count(data, len(data)-5)


def _line(cgm, edge, support):
    """Decode a directed local type 24 line from both point incidences."""
    (a, b, left, right), tail = decode_targets(edge, payload(cgm, edge, 94), 4)
    need(a != b and tail == b'\1', 'directed edge')
    mapping, curve, lo = wire97._incidence(cgm, left)
    other, second, hi = wire97._incidence(cgm, right)
    need((mapping, curve) == (other, second) and lo < hi, 'line incidence pair')
    (mapped,), domain = counted(mapping, payload(cgm, mapping, 36))
    need(mapped == curve and domain == pack('<B2d', 15, lo, hi), 'line mapping')
    (plane,), data = decode_targets(curve, payload(cgm, curve, 24), 1)
    mode, = unpack(data, 0, 'H')
    need(plane == support and data[-16:] == pack('<2d', lo, hi), 'line support or limits')
    if mode == 0:
        need(len(data) == 50, 'general line')
        x, y, u, v = unpack(data, 2, '4d')
    else:
        need(mode in (1, 2) and len(data) == 26, 'axis-aligned line')
        value, = unpack(data, 2, 'd')
        x, y, u, v = (value, 0, 0, 1) if mode == 1 else (0, value, 1, 0)
    need(abs(hypot(u, v)-1) < TOL, 'line direction')
    return a, b, [x+lo*u, y+lo*v], [x+hi*u, y+hi*v]


def _wire(cgm, cells, sketch, support, contour):
    def targets(key, kind):
        return counted(key, payload(cgm, key, kind))[0]

    shell, = targets(support.body, 91)
    face, = targets(shell, 97)
    plane, _ = targets(face, 95)
    need(payload(cgm, plane, 39) == pack('<3dB2d', 0, 0, 0, 0xf3, 1, 1), 'ZX support')
    wire, = targets(sketch.body, 91)
    edges = targets(wire, 92)
    need(len(set(edges)) == 4 and edges == [_tag(cells[i]) for i in sketch.nodes]
         and all(cells[i].owner == sketch.serial for i in sketch.nodes), 'wire membership')
    decoded = [_line(cgm, edge, plane) for edge in edges]
    for row, (a, b, p, q), nxt in zip(contour, decoded, decoded[1:]+decoded[:1], strict=True):
        need(b == nxt[0] and dist(row['a'], p) < TOL and dist(row['b'], q) < TOL,
             'directed wire disagreement')
    return edges


def _surfaces(cgm, cells, sketch, operation, spec, inherited):
    """Only direct descendants of this sketch. Preserve two uses of a cylinder."""
    x = spec['center']['a'][0]
    parents = dict(zip(sketch.nodes, spec['contour'], strict=True))
    uses, radii = Counter(), {}
    for i in operation.nodes:
        cell = cells[i]
        need(cell.owner == operation.serial, 'operation cell')
        parent, = cell.parents
        if parent not in parents:
            need(parent in inherited, 'foreign face parent')
            continue
        row = parents[parent]
        face = _tag(cell)
        refs, _ = counted(face, payload(cgm, face, 95))
        a, b = row['a'], row['b']
        if a[0] == b[0]:
            surface = payload(cgm, refs[0], 40)
            radius, = unpack(surface, 41, 'd')
            need(surface[24] == 0x1d and radius > 0, 'cylinder frame')
            pair = dict(line=row['ea'], predicted=abs(a[0]-x), saved=radius)
            need(radii.setdefault(parent, pair) == pair, 'inconsistent half cylinders')
        else:
            surface = payload(cgm, refs[0], 39)
            level, = unpack(surface, 0, 'd')
            need(a[1] == b[1] and surface[24] == 0x5d and abs(level-a[1]) < TOL, 'plane level')
        uses[parent] += 1
    need(set(uses) == set(parents), 'missing contour ancestry')
    need(len(radii) == 2, 'expected two cylinder parents')
    return [uses[i] for i in sketch.nodes], sorted(radii.values(), key=lambda r: r['saved'])


def observe(book, op):
    """Check one R21 Shaft or Groove. No script data enter these checks."""
    need(op in book.rows, 'unknown operation')
    row = book.rows[op]
    need(row.kind in ('Shaft', 'Groove'), 'operation type')
    profile = serial_fields(row, book.w)['Profile']
    need(book.rows[profile].kind == 'Profile' and book.owners[profile] == op, 'profile owner')
    members, tail = indexed(book.rows[profile].data, book.w, 'ProfileList')
    (ea, oid), = members
    need(not tail and book.owners[ea] == book.owners[op] and oid == book.oid(ea, 'PRTSketch'),
         'profile identity')
    spec = specification(book, ea)
    mode = _mode(book, spec)
    scopes, cells, _ = read_graph(book.regions[23].payload)

    def scope(feature):
        item, = [s for s in scopes.values() if s.feature == feature]
        return item

    sketch, operation = scope(ea), scope(op)
    inherited, prior = (), ()
    if row.kind == 'Groove':
        shaft, field = serial_fields(row, book.w)['ResultIN']
        need(field == 'ResultOUT' and book.rows[shaft].kind == 'Shaft', 'groove input')
        solid = scope(serial_fields(book.rows[shaft], book.w)['ResultOUT'])
        need(solid.inputs == (scope(shaft).serial,), 'shaft result')
        prior, inherited = (solid.serial,), scope(shaft).nodes
    need(operation.inputs == (*prior, sketch.serial), 'operation sketch input')
    cgm = objects(book.regions[20].payload)
    edges = _wire(cgm, cells, sketch, scope(spec['support']), spec['contour'])
    uses, radii = _surfaces(cgm, cells, sketch, operation, spec, inherited)
    return dict(**spec, mode=mode, edges=edges, uses=uses, radii=radii)


def inspect(raw, op):
    try:
        result = observe(_Revolution(read_regions(raw)), op)
    except sketch_links94.UNSUPPORTED as exc:
        if isinstance(exc, ValueError):
            raise
        raise ValueError('unsupported revolution layout') from exc
    need(all(abs(r['predicted']-r['saved']) < TOL for r in result['radii']), 'revolution radius')
    return result


def _operand(book, ea, field, target):
    """Absolute span for an already decoded direct link in these controls."""
    data = book.rows[ea].data
    key, value = ref(book.w, field), compact(target)
    need(data.count(key+value) == 1, 'ambiguous control operand')
    start = book.link(ea)[0] + data.index(key+value) + len(key)
    return [start, start+len(value)]


def _reject(data, op, reason):
    try:
        inspect(bytes(data), op)
    except ValueError as exc:
        if str(exc) != reason:
            raise
        return reason
    raise AssertionError('unexpected acceptance of '+reason)


def controls(raw, book, op, result, other):
    """Each counterexample starts from the original in memory. Return derived data only."""
    ea, axis = result['sketch'], result['center']['ea']
    a, b = _operand(book, ea, 'CurrentCenterLine', axis)
    x = book.packet(axis, 'DataBloc', bytes.fromhex('d53de8e407378881'))[1]
    flag = book.packet(axis, 'MngFlgs', FLAGS)
    checks = {}

    def replace(start, stop, value):
        need(len(value) == stop-start and value != raw[start:stop], 'fixed-width change')
        return raw[:start]+value+raw[stop:]

    checks['foreign_axis'] = _reject(replace(a, b, compact(other)), op, 'local center line')
    first, second = result['contour'][:2]
    checks['reported_axis'] = _reject(replace(a, b, compact(first['ea'])), op, 'center line links')
    checks['missing_flag'] = _reject(replace(flag[1]-2, flag[1]-1, b'\0'), op, 'MngFlgs value')
    start, stop = _operand(book, first['ea'], 'EndPoint', first['end'])
    need(first['b'] == second['a'], 'expected coincident points')
    checks['borrowed_point'] = _reject(replace(start, stop, compact(second['start'])),
                                       op, 'expected eight distinct endpoints')

    data = bytearray(raw)
    for table, value in [('ids', book.oid(axis, '2DLine')), ('serials', axis)]:
        offset = book.regions[30].offset + result['mode'][table][0]
        pack_into('<I', data, offset, value)
    checks['mode_axis'] = _reject(data, op, 'mode geometry disagreement')

    need(raw[x] == 232, 'expected compact zero')
    shifted = replace(x, x+1, bytes([231]))
    trial = observe(_Revolution(read_regions(shifted)), op)
    need(trial['edges'] == result['edges'] and trial['contour'] == result['contour']
         and all(r['saved']-r['predicted'] == 1 for r in trial['radii']), 'axis displacement')
    checks['shifted_axis'] = _reject(shifted, op, 'revolution radius')
    # A shorter drawing of the same infinite axis does not change these radii.
    lo = book.geometry(axis)[4]
    need(raw[x+4:x+13] == b'\xe6'+pack('<d', lo), 'axis lower limit layout')
    shorter = inspect(replace(x+5, x+13, pack('<d', lo+1)), op)
    need(shorter['center'] != result['center'] and shorter['radii'] == result['radii'],
         'axis extent control')
    return dict(checks=checks, shifted_radii=trial['radii'], center_link=[a, b],
                flags=flag, axis_x=[x, x+1], shortened_at=[x+5, x+13],
                shorter_axis_passes=True)


def audit(folder):
    """Recompute H-097 first. Match scripts by aliases before comparing geometry."""
    baseline = audit97.audit(folder)
    plans = json.loads((ROOT/'state/h093.json').read_text())['plans']
    pending = {(r['digest'], r['ea']) for r in baseline['remaining']}
    counts, results = Counter(), []
    for digest, name, raw in audit83.inputs(folder):
        try:
            book = _Revolution(read_regions(raw))
        except ValueError as exc:
            if str(exc) != 'sequence':
                raise
            counts['unreadable'] += 1
            continue
        sketches = [i for i, row in book.rows.items() if row.kind == 'PRTSketch']
        centers = {}
        for i in sketches:
            fields = serial_fields(book.rows[i], book.w)
            if 'CurrentCenterLine' in fields:
                centers[i] = fields['CurrentCenterLine']
        counts.update(sketches=len(sketches), centers=len(centers))
        for i, row in book.rows.items():
            if row.kind == '2DLine':
                counts['linked' if row.data else 'unlinked'] += 1
                if 'MngFlgs' in book.w and audit83.attempt(book.packet, i, 'MngFlgs', FLAGS):
                    counts['flagged'] += 1
        if not centers:
            continue
        keys, plan, _ = native94.select(plans, name, [book.nodes[i].alias for i in sketches])
        producer, = keys
        for op, row in book.rows.items():
            if row.kind not in ('Shaft', 'Groove'):
                continue
            result = inspect(raw, op)
            ea = result['sketch']
            pending.remove((digest, ea))
            script, = [s for s in plan if s['alias'] == book.nodes[ea].alias]
            calls = [('Line', *line['a'], *line['b']) for line in result['lines']]
            need(native94.matches(script['geometry'], calls), 'script geometry')
            other, = [j for i, j in centers.items() if i != ea]
            need(book.geometry(other) == book.geometry(centers[ea]), 'different control axes')
            trial = controls(raw, book, op, result, other)
            results.append(dict(digest=digest, producer=producer, script_line=script['line'],
                                operation=op, kind=row.kind, sketch=ea, axis=centers[ea],
                                contour=[line['ea'] for line in result['contour']],
                                **{k: result[k] for k in ('ranks', 'mode', 'edges', 'uses', 'radii')},
                                **trial))
    need(not pending, 'unresolved H-097 profiles')
    named = baseline['named']
    return dict(catia_tested=False, counts=dict(counts), results=results,
                named=dict(**named, with_axes=named['with_slot']+len(results)))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('path', type=Path, help='H-083 directory or a single file with --operation')
    cli.add_argument('--operation', type=int, help='Shaft or Groove serial in a local R21 file')
    args = cli.parse_args()
    report = audit(args.path) if args.operation is None else inspect(args.path.read_bytes(), args.operation)
    print(json.dumps(report, indent=1, allow_nan=False))
