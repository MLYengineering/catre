"""H-184. Read the stored R21 specification independently of the rounded writer."""
from math import cos, dist, pi, sin, tau

from tools import report97
from tools.sketch_links94 import _Sketches, UNSUPPORTED

from .bore56 import PLANE, data_packet
from .centering import attrs
from .check_document import read_regions
from .feature_groups import read_chain
from .mixed_geometry import MAX_ROUNDED_HOLES
from .lineage import serial_fields
from .scope import need
from .spec_stream import ref
from .through63 import Through


_TOL = 1e-8


class _Rounded(_Sketches):
    """Reuse the R21 solver checks, allowing trimmed circles with center links."""

    def dimension(self, key, fields, targets, sketch):
        """The generated outline puts the point first. H-052 reads the opposite order."""
        if sketch != 15 or fields['ftype'] != 33:
            return super().dimension(key, fields, targets, sketch)
        need(set(fields) == {'ftype', 'suffix', '_FtrList', 'values', 'elts', 'blocs', 'father'}
             and fields['suffix'] == 133 and fields['father'] == sketch and len(targets) == 2
             and self.rows[targets[0]].kind == '2DPoint'
             and self.rows[targets[1]].kind in ('2DLine', '2DAxis_HDirection', '2DAxis_VDirection')
             and self.length_binding(key, fields), 'outline distance binding')
        length = fields['values'][0][0]
        node = self.nodes[length]
        need(length == key-1 and fields['_FtrList'] == [(length, 0)] and node.role == 'Offset'
             and not self.rows[length].data and node.payload is not None and node.value > 0,
             'outline distance parameter')
        self.terminal(key, 'values', node.ident, bytes.fromhex('e8f41737fefe'))
        return dict(constraint=key, type=33, targets=targets, length=length, mm=node.value)

    def tangent(self, rel, targets):
        need(set(rel) == {'ftype', 'suffix', 'elts', 'blocs', 'father'} and rel['suffix'] == 133
             and [self.rows[i].kind for i in targets] == ['2DCircle', '2DLine'],
             'expected a direct arc-first tangent')

    def circle(self, i, points, origin, bound):
        fields = serial_fields(self.rows[i], self.w)
        need(bound and set(fields) == {'StartPoint', 'EndPoint', 'Center'}, 'missing arc links')
        a, b, center = (fields[k] for k in ('StartPoint', 'EndPoint', 'Center'))
        need(len({a, b, center}) == 3 and {a, b, center} <= points.keys(), 'arc point ownership')
        self.packet(i, 'StartPoint', bytes.fromhex('d543e8c01737fefe'))
        self.packet(i, 'EndPoint', bytes.fromhex('d545e8c01737fefe'))
        self.packet(i, 'Center', bytes.fromhex('d547e8c01737fefe'))
        x, y, turn, radius, lo, hi = self.geometry(i, bound_circle=True)
        need(radius > 0 and turn == 0 and 0 <= lo < hi <= tau and abs(hi-lo-pi/2) < _TOL,
             'arc direction or extent')
        need(dist((x, y), points[center]) < _TOL, 'arc center disagreement')
        for t, point in ((lo, a), (hi, b)):
            need(dist((x+radius*cos(t), y+radius*sin(t)), points[point]) < _TOL,
                 'arc endpoint disagreement')
        return dict(ea=i, start=a, end=b, a=points[a], b=points[b], center=center,
                    xy=(x, y), radius=radius, angles=(lo, hi))


def _tangencies(edges, declared):
    """Derive ordered targets and forward directions independently from the mode ring."""
    expected = []
    for first, second in zip(edges, edges[1:]+edges[:1]):
        need(('center' in first) != ('center' in second), 'expected alternating lines and arcs')
        arc, line = (first, second) if 'center' in first else (second, first)
        t = arc['angles'][1 if arc is first else 0]
        need(dist(first['b'], second['a']) < _TOL and
             dist(line['coefficients'][2:4], (-sin(t), cos(t))) < _TOL,
             'non-smooth tangent junction')
        expected.append([arc['ea'], line['ea']])
    need(declared == expected, 'tangent targets do not follow the eight junctions')


def _outline_constraints(book, sketch, directions, offsets):
    """Resolve the four signed supports from geometry, independent of the first edge."""
    need(len(directions) == len(offsets) == 4 and len({d['length'] for d in offsets}) == 4,
         'incomplete outline constraints')
    _, h, v = sketch['axes']
    vertical = sorted((e for e in sketch['lines'] if e['a'][0] == e['b'][0]), key=lambda e: e['a'][0])
    horizontal = sorted((e for e in sketch['lines'] if e['a'][1] == e['b'][1]), key=lambda e: e['a'][1])
    need(len(vertical) == len(horizontal) == 2, 'outline support lines')
    left, right = vertical
    bottom, top = horizontal
    x0, x1 = left['a'][0], right['a'][0]
    y0, y1 = bottom['a'][1], top['a'][1]
    need(x0 < 0 < x1 and y0 < 0 < y1 and x0 == -x1 and y0 == -y1, 'outline signed bounds')
    need([(c['type'], c['targets']) for c in directions] ==
         [(50, [left['ea'], v]), (49, [bottom['ea'], h]),
          (50, [right['ea'], v]), (49, [top['ea'], h])], 'outline direction targets')
    # Equal coordinates at a tied join do not make the arc's handle interchangeable
    # with the line's handle. In a square, width and height also have equal values.
    need([d['targets'] for d in offsets] ==
         [[right['start'], left['ea']], [top['start'], bottom['ea']],
          [left['start'], v], [bottom['start'], h]], 'outline distance targets')
    need([d['mm'] for d in offsets] == [x1-x0, y1-y0, -x0, -y0], 'outline distance values')
    # A reference or inactive relation cannot constrain the sketch (H-191).
    mode = bytes.fromhex('d506e9d41c01') + ref(book.w, 'CstAttr_Mode') + b'\x82'
    for constraint in sketch['constraints']:
        book.packet(constraint['ea'], 'mode_integer', mode)
        book.packet(constraint['ea'], 'activity_boolean', bytes.fromhex('d508e9d408013782'))
    return dict(width_mm=x1-x0, height_mm=y1-y0, left_mm=-x0, bottom_mm=-y0, directions=4)


def _outline(book, wire):
    """Use the mode order and actual point handles, even at equal coordinates."""
    sketch = book.extract(15)
    tables = report97.compare(book)
    order = tables['geometry']
    need(tables['sketches'] == [15] and tables['supports'] == [17] and
         tables['counts'] == [8] and tables['ordinals'] == list(range(1, 9)), 'profile mode order')
    ring = {e['ea']: e for e in sketch['lines']+sketch['circles']}
    need(len(ring) == len(order) == len(wire) == 8 and set(order) == set(ring), 'profile membership')
    edges = [ring[s] for s in order]
    endpoints = {e[k] for e in edges for k in ('start', 'end')}
    centers = {e['center'] for e in sketch['circles']}
    need(len(endpoints) == 16 and len(centers) == 4 and len(centers | endpoints) == len(sketch['points']) == 20,
         'reused or unreferenced sketch point')
    pairs = sketch['coincidences']
    joins = {frozenset((edges[i-1]['end'], e['start'])) for i, e in enumerate(edges)}
    need(len(pairs) == 8 and set(map(frozenset, pairs)) == joins, 'disconnected endpoint cycle')
    radii = [d for d in sketch['dimensions'] if d['type'] == 44]
    offsets = [d for d in sketch['dimensions'] if d['type'] == 33]
    directions = [c for c in sketch['constraints'] if c['type'] in (49, 50)]
    tangents = [c['targets'] for c in sketch['constraints'] if c['type'] == 36]
    if tangents:
        need(sketch['indexed'], 'unindexed tangent solver')
        _tangencies(edges, tangents)
    need(len(radii) == 4 and len(sketch['constraints']) == 12+len(tangents)+len(directions)+len(offsets) and
         {d['targets'][0]: d['mm'] for d in radii} ==
         {e['ea']: e['radius'] for e in sketch['circles']},
         'radius constraint coverage')
    for edge, segment in zip(edges, wire, strict=True):
        book.packet(edge['ea'], 'Sense', bytes.fromhex('d368e8c01c3782fe'))
        need(dist(edge['a'], segment.start) < _TOL and dist(edge['b'], segment.end) < _TOL,
             'profile and wire endpoints differ')
        if 'center' in edge:
            need(segment.center is not None and dist(edge['xy'], segment.center) < _TOL
                 and edge['radius'] == segment.radius and
                 dist(edge['angles'], (segment.lo/segment.radius, segment.hi/segment.radius)) < _TOL,
                 'arc and wire disagree')
        else:
            need(segment.direction is not None and
                 dist(edge['coefficients'][2:4], segment.direction) < _TOL, 'line and wire disagree')
    result = dict(sketch=sketch['ea'], edges=len(edges), point_ties=len(pairs), radius_constraints=len(radii))
    if tangents:
        result['tangent_pairs'] = tangents
    if directions or offsets:
        need(len(tangents) == 8, 'incomplete outline constraints')
        result['outline_constraints'] = _outline_constraints(book, sketch, directions, offsets)
    return result


def check(raw, plan, wire):
    """Check R21 sketch and through Hole bindings against decoded CGM cut order."""
    try:
        book = _Rounded(read_regions(raw))
        groups, window = read_chain(book.data, max_through=MAX_ROUNDED_HOLES)
        need(window is None and 1 <= len(groups) == len(plan.bores) <= MAX_ROUNDED_HOLES,
             'expected one to thirteen through Holes')
        for (number, bore), ref_bore in zip(groups, plan.bores, strict=True):
            need(type(bore) is Through and ref_bore.axis == 2 and ref_bore.span is None and
                 (bore.x, bore.y, bore.diameter) == (*ref_bore.center, ref_bore.diameter),
                 f'Hole {number} and cut disagree')
        limit = serial_fields(book.rows[25], book.w)['EndLimit']
        height = book.nodes[serial_fields(book.rows[limit], book.w)['Length']].value
        need(height == plan.length, 'Pad height and body disagree')
        plane, _, _ = data_packet(attrs(book.data, book.rows[17]),
                                  ref(book.w, 'DataBloc')+b'\xd5\x40', PLANE, 9)
        need(plane == (1, 0, 0, 0, 1, 0, 0, 0, 0), 'Pad sketch support plane')
        return dict(**_outline(book, wire), holes=len(groups), height_mm=height)
    except ValueError:
        raise
    except UNSUPPORTED as exc:
        raise ValueError('incomplete rounded profile or Hole binding') from exc
