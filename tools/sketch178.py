"""H-178: read a sketch as geometry, and write its geometry anew.

A sketch stores its points, lines and circles as short lists of reals.
Three one-byte codes stand for the numbers 1, 0 and -1. With that, a line
is a point and a direction with two parameters, and both of its end
points follow from the list:

    line    [x, y, dx, dy, t0, t1, s]    start = (x, y) + t0 (dx, dy),  end = (x, y) + t1 (dx, dy)
    circle  [x, y, turn, r, a0, a1, s]   a point at angle a is (x, y) + r (cos(a + turn), sin(a + turn))
    point   [x, y]

    measure    how many lines and circles of a part agree with their points
    resize     scale and move the geometry of one sketch, and mark what depends on it
    polygon    give a profile of lines other corners and more edges

Writing changes the specification only. The solid and the display stay
as they were, and what depends on the sketch is marked for CATIA to
build. Whether CATIA does has not been tested.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from struct import pack, unpack_from

from catre.check_document import read_regions
from tools import graft172, rows172
from tools.graft172 import Refused, demand

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h178.json'
LONG, ONE, ZERO, MINUS = 0xe6, 0xe7, 0xe8, 0xe9
SHORT = {ONE: 1.0, ZERO: 0.0, MINUS: -1.0}
AXIS = ('2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection')
CLOSE = 1e-6


def number(spec, at):
    """The real that stands at a position."""
    return unpack_from('<d', spec, at+1)[0] if spec[at] == LONG else SHORT[spec[at]]


def encode(x):
    """A real as CATIA writes it: one byte for 1, 0 and -1, nine otherwise."""
    for code, value in SHORT.items():
        if x == value:
            return bytes([code])
    return bytes([LONG])+pack('<d', x)


def bloc(doc, serial):
    """The numbers of an element and where each stands, or (None, None)."""
    for f in doc.objects[serial]['fields']:
        if f['name'] == 'DataBloc' and f['type'] == rows172.older162.REAL and f['places']:
            return [number(doc.spec, at) for at in f['places']], f['places']
    return None, None


def find(doc, name):
    """A sketch by its name in the tree, or by its serial where it has none."""
    if isinstance(name, int):
        demand(name in doc.objects and doc.objects[name]['kind'] == 'PRTSketch', f'object {name} is no sketch')
        return name
    return doc.find(name)


def sketches(doc):
    return [s for s, o in doc.objects.items() if o['kind'] == 'PRTSketch']


class Sketch:
    """The geometry of one sketch: points, lines, circles, and what constrains them."""
    def __init__(self, doc, serial):
        self.doc, self.serial = doc, serial
        self.points, self.lines, self.circles, self.other, self.constraints = {}, {}, {}, {}, {}
        self.places = {}
        for s in doc.below(serial):
            o, link = doc.objects[s], doc.links[s]['links']
            values, places = bloc(doc, s)
            only = lambda name: link[name] if isinstance(link.get(name), int) else None
            if o['kind'] == '2DPoint' and values and len(values) == 2:
                self.points[s] = tuple(values)
            elif o['kind'] == '2DLine' and values and len(values) == 7:
                self.lines[s] = dict(origin=tuple(values[:2]), direction=tuple(values[2:4]), t=tuple(values[4:6]),
                                     sense=values[6], start=only('StartPoint'), end=only('EndPoint'))
            elif o['kind'] == '2DCircle' and values and len(values) == 7:
                self.circles[s] = dict(center=tuple(values[:2]), turn=values[2], radius=values[3], angle=tuple(values[4:6]),
                                       sense=values[6], point=only('Center'), start=only('StartPoint'), end=only('EndPoint'))
            elif o['kind'] == 'ConstraintDYS':
                flat = lambda found: doc.serials(found) if found is not None else []
                self.constraints[s] = dict(names=flat(link.get('elts')), values=flat(link.get('values')))
                continue
            elif values is not None and o['kind'] not in AXIS and o['kind'] != 'SketchSupport':
                self.other[s] = o['kind']
                continue
            else:
                continue
            self.places[s] = places

    def end_points(self, s):
        """Start and end of a line as its own numbers give them."""
        line = self.lines[s]
        return tuple(tuple(line['origin'][i]+t*line['direction'][i] for i in (0, 1)) for t in line['t'])

    def at_angle(self, s, a):
        c = self.circles[s]
        return (c['center'][0]+c['radius']*math.cos(a+c['turn']), c['center'][1]+c['radius']*math.sin(a+c['turn']))


def near(a, b):
    return a is not None and b is not None and max(abs(a[0]-b[0]), abs(a[1]-b[1])) < CLOSE


def measure(spec):
    """Counts for one part: how many lines and circles agree with the points they name."""
    doc = graft172.Doc(spec)
    out = Counter()
    for serial in sketches(doc):
        sketch = Sketch(doc, serial)
        out['sketches'] += 1
        out['points'] += len(sketch.points)
        out['other elements'] += len(sketch.other)
        for s, line in sketch.lines.items():
            out['lines'] += 1
            if line['start'] not in sketch.points or line['end'] not in sketch.points:
                continue
            out['lines with both end points'] += 1
            a, b = sketch.end_points(s)
            out['lines that give their end points'] += near(a, sketch.points[line['start']]) and near(b, sketch.points[line['end']])
            out['lines of unit direction'] += abs(math.hypot(*line['direction'])-1) < CLOSE
        for s, c in sketch.circles.items():
            out['circles'] += 1
            if c['point'] in sketch.points:
                out['circles with a centre point'] += 1
                out['circles whose centre is that point'] += near(c['center'], sketch.points[c['point']])
            if c['start'] in sketch.points and c['end'] in sketch.points:
                out['arcs with both end points'] += 1
                out['arcs that give their end points'] += near(sketch.at_angle(s, c['angle'][0]), sketch.points[c['start']]) \
                    and near(sketch.at_angle(s, c['angle'][1]), sketch.points[c['end']])
    return dict(out)


def built_on(doc, sketch):
    """Objects outside a sketch that refer into it and are pending."""
    inside = set(doc.below(sketch))
    return [s for s, o in doc.objects.items() if s not in inside and o['flag'] & graft172.STALE
            and o['kind'] != 'MechanicalPart' and doc.owner[s] not in inside
            and any(t in inside for found in doc.links[s]['links'].values() for t in doc.serials(found))]


def settle(made, serial, changed, constraints=True):
    """Mark a sketch that was written, and what depends on it. Returns bytes, references opened, objects marked.

    The sketch counts as never built. Where its constraints changed, its solver is marked too and the
    reference to its list of constraints is opened, keeping the identifier it last saw: that is what CATIA
    saves when a dimension of a sketch is changed and nothing is updated (H-186).
    """
    from catre.synchro import flag_at
    out, part, cleared, stale = graft172.mark(made, changed, never_built={serial})
    if constraints:
        doc = graft172.Doc(read_regions(bytes(out))[graft172.SPEC].payload)
        solve = doc.links[serial]['links'].get('SolveManager')
        if isinstance(solve, int):
            out[part.spec_at+flag_at(part.rows[solve])] |= graft172.STALE
            for f in doc.objects[solve]['fields']:
                if f['name'] == 'Constraints':
                    out[part.spec_at+f['marker_at']] &= ~graft172.SYNCED & 0xff
    return out, cleared, stale


def replace_rows(doc, rows):
    """A specification with some object rows written anew: index of the row -> bytes."""
    cut, spec = doc.cut, doc.spec
    payload, at = bytearray(), cut.objects_at+6
    for i in sorted(rows):
        a, b = cut.spans[i]
        payload += spec[at:a]+rows[i]
        at = b
    payload += spec[at:cut.objects_end]
    frame = graft172.framed(4, bytes(payload))
    grown = len(frame)-(cut.objects_end-cut.objects_at)
    return spec[:cut.types_at-4]+pack('<I', cut.directory+grown)+spec[cut.types_at:cut.objects_at]+frame+spec[cut.objects_end:]


def resize(raw, name, scale=(1.0, 1.0), shift=(0.0, 0.0)):
    """Scale the geometry of a sketch about its origin, then move it. Returns the new part and a report.

    Refused where the result could contradict the sketch itself: a circle with unequal scales, an
    element that is not understood, a dimension when the scales are unequal, or any constraint that
    names the axes of the sketch while the geometry moves away from them.
    """
    from tools import k24
    regions = read_regions(raw)
    doc = graft172.Doc(regions[graft172.SPEC].payload)
    sketch = Sketch(doc, find(doc, name))
    sx, sy = scale
    dx, dy = shift
    demand(sx > 0 and sy > 0, 'a scale has to be positive')
    demand(not sketch.other, 'the sketch holds '+', '.join(sorted(set(sketch.other.values())))+', which is not understood')
    uniform = abs(sx-sy) < 1e-12
    demand(uniform or not sketch.circles, 'a circle cannot take two different scales')
    lengths = {}
    for c in sketch.constraints.values():
        on_axis = [s for s in c['names'] if doc.objects[s]['kind'] in AXIS]
        demand(not on_axis or (dx == 0 and dy == 0), 'a constraint names the axes of the sketch, so the geometry cannot move')
        demand(not c['values'] or not on_axis or uniform, 'a dimension to an axis cannot take two different scales')
        for v in c['values']:
            o = doc.objects[v]
            demand(uniform, 'a dimension cannot take two different scales')
            demand(o.get('magnitude') in ('LENGTH', 'ANGLE'), f'a dimension of magnitude {o.get("magnitude")} is not understood')
            if o.get('magnitude') == 'LENGTH' and sx != 1:
                lengths[v] = o
    demand(not lengths, 'the sketch holds a dimension of length. Change it with the editor of dimensions, not by scaling')
    move = lambda p: (p[0]*sx+dx, p[1]*sy+dy)

    new = {}
    for s, p in sketch.points.items():
        new[s] = list(move(p))
    for s, line in sketch.lines.items():
        a, b = (move(p) for p in sketch.end_points(s))
        if abs(line['t'][1]-line['t'][0]) < CLOSE:
            raise Refused('a line without length is not understood')
        new[s] = line_values(a, b, line['sense'], backwards=line['t'][1] < line['t'][0])
    for s, c in sketch.circles.items():
        x, y = move(c['center'])
        new[s] = [x, y, c['turn'], c['radius']*sx, c['angle'][0], c['angle'][1], c['sense']]

    made = k24.assemble(regions, {graft172.SPEC: write_rows(doc, sketch, new)})
    # Nothing in a sketch says that its geometry was changed by hand. The sketch itself is marked as never
    # built, and the marks spread from it the way they do from a changed dimension.
    out, cleared, stale = settle(made, sketch.serial, set(new), constraints=False)
    after = graft172.Doc(read_regions(bytes(out))[graft172.SPEC].payload)
    demand(built_on(after, sketch.serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    report = dict(sketch=name, scale=list(scale), shift=list(shift), points=len(sketch.points), lines=len(sketch.lines),
                  circles=len(sketch.circles), constraints=len(sketch.constraints), rows_written=len(new),
                  references_marked=len(cleared), objects_marked=len(stale), catia_tested=False,
                  state='what depends on the sketch is pending: CATIA has to build it at Update. Not tested in CATIA.')
    return bytes(out), report


def line_values(a, b, sense, backwards=False):
    """The seven numbers of the line from a to b: the point nearest the origin, the direction, two distances."""
    length = math.hypot(b[0]-a[0], b[1]-a[1])
    demand(length > CLOSE, 'a line would have no length')
    d = ((b[0]-a[0])/length, (b[1]-a[1])/length)
    if backwards:
        d = (-d[0], -d[1])
    along = lambda p: p[0]*d[0]+p[1]*d[1]
    foot = (a[0]-along(a)*d[0], a[1]-along(a)*d[1])
    return [clean(foot[0]), clean(foot[1]), clean(d[0]), clean(d[1]), clean(along(a)), clean(along(b)), sense]


def write_rows(doc, sketch, new, pieces=None):
    """Object rows of a sketch with new numbers: serial -> values. pieces: serial -> other replacements."""
    rows = {}
    for s in set(new) | set(pieces or {}):
        place = dict(zip(sketch.places[s], new[s])) if s in new else {}
        i = doc.index[s]
        o, _, tokens, _ = doc.rows[i]
        a, b = doc.cut.spans[i]
        rows[i] = graft172.rewrite(doc.spec, a, b, tokens, o['frames'],
                                   lambda t, place=place: encode(place[t.start]) if t.kind == 'real' and t.start in place else None,
                                   (pieces or {}).get(s, ()))
    return replace_rows(doc, rows)


def ring(sketch):
    """The lines of a closed profile in order, and point -> (the point it is tied to, the constraint)."""
    demand(not sketch.circles and not sketch.other, 'the profile holds more than lines')
    demand(len(sketch.lines) >= 3 and all(x['start'] in sketch.points and x['end'] in sketch.points for x in sketch.lines.values()),
           'a line of the profile names no end points')
    ties = {}
    for c, x in sketch.constraints.items():
        demand(len(x['names']) == 2 and not x['values'] and all(n in sketch.points for n in x['names']),
               'the sketch holds a constraint that does not tie two points')
        p, q = x['names']
        demand(p not in ties and q not in ties, 'a point is tied twice')
        ties[p], ties[q] = (q, c), (p, c)
    start_of = {x['start']: s for s, x in sketch.lines.items()}
    order = [min(sketch.lines)]
    while True:
        end = sketch.lines[order[-1]]['end']
        demand(end in ties and ties[end][0] in start_of, 'the profile is not closed by ties from end to start')
        following = start_of[ties[end][0]]
        if following == order[0]:
            break
        demand(following not in order, 'the profile crosses itself in its ties')
        order.append(following)
    demand(len(order) == len(sketch.lines), 'the lines form more than one ring')
    return order, ties


def compact_piece(spec, at, value):
    """The replacement of the number that stands at a position."""
    size = 5 if spec[at] == 0x80 else 2 if spec[at] >= 0xd1 else 1
    return at, at+size, graft172.compact(value)


def report_numbers(doc, sketch):
    """serial -> (position, number) for every element of a sketch that carries one report number."""
    out = {}
    for s in doc.below(sketch):
        for f in doc.objects[s]['fields']:
            if f['name'] == 'ReportName' and isinstance(f['value'], list) and len(f['value']) == 1 and isinstance(f['value'][0], int):
                out[s] = (f['places'][0], f['value'][0])
    return out


def polygon(raw, name, vertices):
    """Give a closed profile of lines these corners, with as many more edges as they need. Returns bytes and a report.

    The sketch has to be one ring of lines, each with its own two points, closed by ties between an end
    and the next start, and nothing else. A new edge is a copy of the rows of the last one: the line, its
    two points and its tie. Taking edges out is not written.
    """
    from tools import k24
    vertices = [(float(x), float(y)) for x, y in vertices]
    doc = graft172.Doc(read_regions(raw)[graft172.SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    order, ties = ring(sketch)
    more = len(vertices)-len(order)
    demand(len(vertices) >= 3, 'a profile needs three corners')
    demand(more >= 0, 'fewer corners than the profile has edges: taking rows out is not written')
    solve = doc.links[serial]['links'].get('SolveManager')
    demand(isinstance(solve, int), 'the sketch has no solve manager')
    last, first_start = order[-1], sketch.lines[order[0]]['start']
    start, end = sketch.lines[last]['start'], sketch.lines[last]['end']
    tie = ties[end][1]
    chosen = sorted((last, start, end, tie))
    head, added, current = first_start, [], raw
    for j in range(more):
        regions = read_regions(current)
        doc = graft172.Doc(regions[graft172.SPEC].payload)
        bound = {serial: serial, solve: solve}
        for s in chosen:
            for found in doc.links[s]['links'].values():
                for t in doc.serials(found):
                    if t not in chosen:
                        bound[t] = t
        bound[first_start] = head       # the copy of the tie leads to the edge made before it
        relink = {(tie, first_start): start} if j == more-1 else None
        current, numbers, _ = graft172.append(current, regions, doc, doc, chosen, bound, {}, {serial: serial, solve: solve}, relink)
        head = numbers[start]
        added.append(numbers[last])
    regions = read_regions(current)
    doc = graft172.Doc(regions[graft172.SPEC].payload)
    sketch = Sketch(doc, serial)
    order, _ = ring(sketch)
    demand(len(order) == len(vertices), 'the ring did not grow as planned')
    new = {}
    for i, line in enumerate(order):
        a, b = vertices[i], vertices[(i+1) % len(vertices)]
        new[sketch.lines[line]['start']], new[sketch.lines[line]['end']] = list(a), list(b)
        new[line] = line_values(a, b, sketch.lines[line]['sense'])
    # Every element keeps a report number of its own.
    numbers, pieces, seen = report_numbers(doc, serial), {}, set()
    top = max([n for _, n in numbers.values()], default=0)
    for s in sorted(numbers):
        at, n = numbers[s]
        if n in seen:
            top += 1
            pieces[s] = [compact_piece(doc.spec, at, top)]
        seen.add(n)
    for f in doc.objects[serial]['fields']:
        if f['name'] == 'LastReportName' and isinstance(f['value'], int) and pieces:
            pieces[serial] = [compact_piece(doc.spec, f['places'][0], top)]
    sketch.places.setdefault(serial, [])
    made = k24.assemble(regions, {graft172.SPEC: write_rows(doc, sketch, new, pieces)})
    fresh = [s for s in doc.below(serial) if s > max(graft172.Doc(read_regions(raw)[graft172.SPEC].payload).objects)]
    out, cleared, stale = settle(made, serial, set(new) | set(fresh))
    after = graft172.Doc(read_regions(bytes(out))[graft172.SPEC].payload)
    demand(built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    report = dict(sketch=name, corners=len(vertices), edges_added=more, rows_added=4*more, references_marked=len(cleared),
                  objects_marked=len(stale), catia_tested=False,
                  state='what depends on the sketch is pending: CATIA has to build it at Update. Not tested in CATIA.')
    return bytes(out), report


def check_polygon(raw, made, name, vertices):
    """Checks of a profile with new corners that read the result anew."""
    vertices = [(float(x), float(y)) for x, y in vertices]
    before, after = read_regions(raw), read_regions(made)
    a, b = graft172.Doc(before[graft172.SPEC].payload), graft172.Doc(after[graft172.SPEC].payload)
    old, new = Sketch(a, find(a, name)), Sketch(b, find(b, name))
    serial = find(b, name)
    checks = {}
    grown = len(vertices)-len(old.lines)
    checks['four_rows_for_each_new_edge'] = len(b.objects) == len(a.objects)+4*grown and len(new.lines) == len(vertices)
    checks['every_other_stream_is_unchanged'] = all(
        after[i].payload == r.payload or (i == graft172.PRODUCT and sum(x != y for x, y in zip(after[i].payload, r.payload)) == 1)
        for i, r in before.items() if i != graft172.SPEC and r.kind == 2)
    try:
        order, ties = ring(new)
    except Refused:
        order, ties = [], {}
    edges = [(new.points[new.lines[s]['start']], new.points[new.lines[s]['end']]) for s in order]
    wanted = [(vertices[i], vertices[(i+1) % len(vertices)]) for i in range(len(vertices))]
    checks['one_closed_ring_through_the_corners_in_order'] = len(edges) == len(wanted) and all(
        near(e[0], w[0]) and near(e[1], w[1]) for e, w in zip(edges, wanted))
    checks['every_line_gives_its_end_points'] = all(
        near(new.end_points(s)[0], new.points[x['start']]) and near(new.end_points(s)[1], new.points[x['end']])
        for s, x in new.lines.items())
    checks['every_tie_joins_two_points_at_one_place'] = bool(ties) and all(near(new.points[p], new.points[q]) for p, (q, _) in ties.items())
    numbers = [n for _, n in report_numbers(b, serial).values()]
    checks['every_report_number_is_its_own'] = len(numbers) == len(set(numbers))
    link = b.links[serial]['links']
    listed = lambda owner, field: set(b.serials(b.links[owner]['links'].get(field) or []))
    kids = set(b.kids.get(serial, ()))
    solve = link.get('SolveManager')
    checks['the_lists_of_the_sketch_name_every_new_row'] = kids <= listed(serial, '_FtrList')         and set(new.points) <= listed(serial, 'bloc_children') and set(new.constraints) <= listed(solve, 'Constraints')
    idents = [o['ident'] for o in b.objects.values() if o['ident']]
    was = [o['ident'] for o in a.objects.values() if o['ident']]
    checks['new_identifiers_are_new'] = len(idents)-len(set(idents)) == len(was)-len(set(was))
    inside = set(a.below(find(a, name)))
    same = True
    for s in a.objects:
        if s in inside:
            continue
        p, q = a.cut.spans[a.index[s]]
        r, t = b.cut.spans[b.index[s]]
        x, y = a.spec[p:q], b.spec[r:t]
        same = same and len(x) == len(y) and all(u == v or (u ^ v) in (graft172.STALE, graft172.SYNCED) for u, v in zip(x, y))
    checks['objects_outside_the_sketch_differ_in_marks_only'] = same
    pending = lambda s: bool(b.objects[s]['flag'] & graft172.STALE)
    checks['the_sketch_and_what_is_built_on_it_are_pending'] = pending(serial) and pending(b.part()) and bool(built_on(b, serial))
    return dict(ok=all(checks.values()), checks=checks)


def clean(x):
    """A number a hair from 0, 1 or -1 is that number: CATIA writes those in one byte."""
    for value in (0.0, 1.0, -1.0):
        if abs(x-value) < 1e-12:
            return value
    return x


def check(raw, made, name, scale=(1.0, 1.0), shift=(0.0, 0.0)):
    """Checks of a resized sketch that read the result anew."""
    before, after = read_regions(raw), read_regions(made)
    a, b = graft172.Doc(before[graft172.SPEC].payload), graft172.Doc(after[graft172.SPEC].payload)
    old, new = Sketch(a, find(a, name)), Sketch(b, find(b, name))
    checks = {}
    checks['every_row_reads_and_none_is_lost'] = list(a.objects) == list(b.objects)
    checks['every_other_stream_is_unchanged'] = all(
        after[i].payload == r.payload or (i == graft172.PRODUCT and sum(x != y for x, y in zip(after[i].payload, r.payload)) == 1)
        for i, r in before.items() if i != graft172.SPEC and r.kind == 2)
    move = lambda p: (p[0]*scale[0]+shift[0], p[1]*scale[1]+shift[1])
    checks['every_point_is_where_it_was_sent'] = all(near(move(p), new.points[s]) for s, p in old.points.items())
    checks['every_line_gives_its_end_points'] = all(
        near(new.end_points(s)[0], new.points.get(line['start'])) and near(new.end_points(s)[1], new.points.get(line['end']))
        for s, line in new.lines.items() if line['start'] in new.points and line['end'] in new.points)
    checks['every_line_has_a_unit_direction'] = all(abs(math.hypot(*line['direction'])-1) < CLOSE for line in new.lines.values())
    checks['every_circle_is_where_it_was_sent'] = all(
        near(move(c['center']), new.circles[s]['center']) and abs(new.circles[s]['radius']-c['radius']*scale[0]) < CLOSE
        and (c['point'] not in new.points or near(new.circles[s]['center'], new.points[c['point']]))
        for s, c in old.circles.items())
    # Points that lay on one another still do.
    together = lambda sk: {frozenset(t for t, q in sk.points.items() if near(p, q)) for p in sk.points.values()}
    checks['points_that_met_still_meet'] = together(old) == together(new)
    outside = [s for s in a.objects if s not in set(a.below(find(a, name)))]
    same = True
    for s in outside:
        p, q = a.cut.spans[a.index[s]]
        r, t = b.cut.spans[b.index[s]]
        x, y = a.spec[p:q], b.spec[r:t]
        same = same and len(x) == len(y) and all(u == v or (u ^ v) in (graft172.STALE, graft172.SYNCED) for u, v in zip(x, y))
    checks['objects_outside_the_sketch_differ_in_marks_only'] = same
    pending = lambda s: bool(b.objects[s]['flag'] & graft172.STALE)
    checks['the_sketch_and_what_is_built_on_it_are_pending'] = pending(find(b, name)) and pending(b.part()) \
        and bool(built_on(b, find(b, name)))
    return dict(ok=all(checks.values()), checks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    a = sub.add_parser('measure', help='lines and circles of a part against their points')
    a.add_argument('part', type=Path)
    c = sub.add_parser('polygon', help='give a profile of lines other corners and more edges')
    c.add_argument('part', type=Path)
    c.add_argument('sketch')
    c.add_argument('output', type=Path)
    c.add_argument('corners', nargs='+', help='X,Y for each corner, in order')
    b = sub.add_parser('resize', help='scale and move the geometry of one sketch')
    b.add_argument('part', type=Path)
    b.add_argument('sketch')
    b.add_argument('output', type=Path)
    b.add_argument('--scale', type=float, nargs=2, default=(1.0, 1.0), metavar=('X', 'Y'))
    b.add_argument('--shift', type=float, nargs=2, default=(0.0, 0.0), metavar=('X', 'Y'))
    args = parser.parse_args(argv)
    raw = args.part.read_bytes()
    if args.command == 'measure':
        print(json.dumps(measure(read_regions(raw)[graft172.SPEC].payload), indent=1))
        return 0
    demand(not args.output.exists(), 'the output exists')
    if args.command == 'polygon':
        corners = [tuple(float(x) for x in corner.split(',')) for corner in args.corners]
        made, report = polygon(raw, args.sketch, corners)
        report['checks'] = check_polygon(raw, made, args.sketch, corners)
        args.output.write_bytes(made)
        print(json.dumps(report, indent=1))
        return 0 if report['checks']['ok'] else 1
    made, report = resize(raw, args.sketch, tuple(args.scale), tuple(args.shift))
    report['checks'] = check(raw, made, args.sketch, tuple(args.scale), tuple(args.shift))
    args.output.write_bytes(made)
    print(json.dumps(report, indent=1))
    return 0 if report['checks']['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
