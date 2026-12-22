"""H-097. Resolve a four-edge slot from R21 history and CGM alone.

All ranges are half-open offsets in CGMGeom. The only inputs from the
caller besides the document are the sketch and support feature serials.
"""
from math import cos, dist, hypot, isfinite, pi, sin

from catre.cgm_check import counted, decode_targets, objects, payload
from catre.check_document import read_regions
from catre.scope import allocations, count, need, read_graph, unpack

TOL = 1e-8


def _curve(book, key, support, span):
    need(key in book and book[key][0] in (24, 25), 'slot curve class')
    (plane,), data = decode_targets(key, book[key][1], 1)
    need(plane == support, 'slot curve support')
    if book[key][0] == 25:
        need(len(data) == 49, 'slot arc layout')
        x, y, r, lo, hi, sign, tail = unpack(data, 0, '5dBd')
        need(all(map(isfinite, (x, y, r, lo, hi, tail))) and r > 0 and sign == 1
             and abs((hi-lo)/r - pi) < TOL, 'slot half turn')
        # This observed field agrees on the two trims. It is not added
        # to their angles. The two limits are arc lengths, in millimetres.
        need(abs(tail - ((lo+hi)/2 - pi*r)) < TOL, 'slot arc trailer')

        def point(t):
            return [x + r*cos(t/r), y + r*sin(t/r)]

        result = dict(kind='arc', center=[x, y], radius=r, angles=[lo/r, hi/r])
        end = span[1]-9
    else:
        mode, = unpack(data, 0, 'H')
        if mode == 0 and len(data) == 50:
            x, y, dx, dy, lo, hi = unpack(data, 2, '6d')
        else:
            need(mode == 2 and len(data) == 26, 'slot line layout')
            y, lo, hi = unpack(data, 2, '3d')
            x, dx, dy = 0., 1., 0.
        need(all(map(isfinite, (x, y, dx, dy, lo, hi))) and lo < hi
             and abs(hypot(dx, dy)-1) < TOL, 'slot line domain')

        def point(t):
            return [x + t*dx, y + t*dy]

        result = dict(kind='line')
        end = span[1]
    return dict(**result, curve=key, span=span, trim_span=[end-16, end], trim_mm=[lo, hi],
                a=point(lo), b=point(hi), mid=point((lo+hi)/2))


def _incidence(book, key):
    (mapping, curve), data = counted(key, payload(book, key, 6))
    value, mode = unpack(data, 0, 'dI')
    need(mode == 1 and data[:12] == data[12:], 'slot parameter copies')
    return mapping, curve, value


def read_wire(raw, sketch_ea, axis_ea):
    """Read the directed stored wire, independently of sketch coordinates."""
    regions = read_regions(raw)
    scopes, cells, _ = read_graph(regions[23].payload)
    sketch, = [s for s in scopes.values() if s.feature == sketch_ea]
    axis, = [s for s in scopes.values() if s.feature == axis_ea]
    cgm = regions[20].payload
    book = objects(cgm)
    spans = {item.tag: [item.start, item.end] for item in allocations(cgm)}

    def targets(key, kind):
        return counted(key, payload(book, key, kind))[0]

    def tag(key, owner):
        cell = cells[key]
        data = cell.details
        need(cell.owner == owner and data[-9:-5] == b'\1\0\4\0' and data[-1] == 0,
             'slot cell owner or layout')
        return count(data, len(data)-5)

    shell, = targets(axis.body, 91)
    face, = targets(shell, 97)
    need(axis.nodes and tag(axis.nodes[0], axis.serial) == face, 'slot support face')
    support, _ = targets(face, 95)
    frame = payload(book, support, 39)
    need(len(frame) == 41 and unpack(frame, 0, '3dB2d') == (0, 0, 0, 238, 1, 1),
         'slot requires unit XY support')
    wire, = targets(sketch.body, 91)
    edges, flags = counted(wire, payload(book, wire, 92))
    need(len(flags) == 21 and flags[0] == 132 and
         unpack(flags, 1, '10H') == (1,)*9 + (3,), 'slot wire flags')
    need(len(edges) == len(set(edges)) == 4 and
         edges == [tag(i, sketch.serial) for i in sketch.nodes], 'slot wire edge order')

    rows, uses = [], {}
    for edge in edges:
        (a, b, left, right), trailer = decode_targets(edge, payload(book, edge, 94), 4)
        need(a != b and left != right and trailer == b'\1', 'slot directed edge')
        for vertex, key in ((a, left), (b, right)):
            uses.setdefault(vertex, []).append(key)
        mapping, curve, lo = _incidence(book, left)
        other, second, hi = _incidence(book, right)
        need((mapping, curve) == (other, second), 'slot incidence pair')
        (mapped,), domain = counted(mapping, payload(book, mapping, 36))
        need(mapped == curve and len(domain) == 17 and domain[0] == 15
             and unpack(domain, 1, '2d') == (lo, hi), 'slot mapping interval')
        need(curve in spans, 'missing slot curve')
        row = _curve(book, curve, support, spans[curve])
        need(row['trim_mm'] == [lo, hi], 'slot incidence limits')
        rows.append(dict(edge=edge, vertices=[a, b], **row))

    need(len(uses) == len({r['curve'] for r in rows}) == 4, 'slot vertex or curve count')
    for vertex, keys in uses.items():
        (point,), _ = decode_targets(vertex, payload(book, vertex, 93), 1)
        need(len(set(keys)) == 2 and sorted(targets(point, 5)) == sorted(keys),
             'slot vertex incidence')
    for a, b in zip(rows, rows[1:]+rows[:1]):
        need(a['kind'] != b['kind'] and a['vertices'][1] == b['vertices'][0]
             and dist(a['b'], b['a']) < TOL, 'slot wire closure')
    return dict(support=support, wire=wire, edges=rows)
