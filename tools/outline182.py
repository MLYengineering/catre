"""H-182: a profile of lines and arcs, written into a sketch.

An arc is a row of the kind of a circle with two more fields, a start
point and an end point, the way a line has them. Its numbers are those of
the circle, `[x, y, turn, r, a0, a1, s]`: the start is the point at angle
a0, the end the point at a1, and `s` says which way round: 1 against the
clock, -1 with it.

    measure    the arcs of a part against that reading
    outline    give a sketch a closed profile of lines and arcs

A new edge is made of rows that exist: a line with its two points and
its tie from the sketch itself, a circle with its centre from a part
that has one. The circle becomes an arc by two fields and two links that
are copied from a line. Edges can be added, not taken out.

Only the specification changes. What is built on the sketch is marked
for CATIA to build. Whether CATIA does has not been tested.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from tools import graft172, sketch178
from tools.graft172 import Refused, demand
from tools.sketch178 import CLOSE, Sketch, clean, find, near

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h182.json'
TURN = 2*math.pi
SPEC = graft172.SPEC


# H-185: the kind of a constraint is one byte of the description in its `ftype`.
KIND_AT, DESCRIPTION = 30, 52
KINDS = {0x22: 'coincidence', 0x24: 'tangency', 0x31: 'horizontal', 0x32: 'vertical', 0x25: 'length', 0x21: 'distance',
         0x2c: 'radius', 0x26: 'angle', 0x2d: 'symmetry about a line', 0x2e: 'equidistance from a point',
         # The next five as Corpus reads them in H-191, from what they name in 155,951 public constraints.
         0x23: 'concentric', 0x28: 'parallel', 0x2a: 'perpendicular', 0x33: 'midpoint', 0x20: 'fix'}
# The names follow the cadmpeg reader and Astra's centering check. Between two lines, 22 can mean collinear.
# catre/studio.py matches the words of some refusals below: keep them.
COINCIDENCE, TANGENCY = 0x22, 0x24


def kind_at(doc, constraint):
    """Where the kind of a constraint stands in the specification, or None where the description has another form."""
    span = doc.links[constraint].get('spans', {}).get('ftype')
    if span is None or span[1]-span[0] != DESCRIPTION or doc.spec[span[0]] != 0xe5:
        return None
    return span[0]+KIND_AT


def kind_of(doc, constraint):
    """The kind of a constraint as a word, or None."""
    at = kind_at(doc, constraint)
    return KINDS.get(doc.spec[at]) if at is not None else None


def is_arc(sketch, s):
    c = sketch.circles[s]
    return c['start'] in sketch.points and c['end'] in sketch.points


def edges_of(sketch):
    """serial -> ('line' | 'arc', start point, end point) for what can stand in a profile."""
    out = {s: ('line', x['start'], x['end']) for s, x in sketch.lines.items()}
    out.update({s: ('arc', sketch.circles[s]['start'], sketch.circles[s]['end']) for s in sketch.circles if is_arc(sketch, s)})
    return out


def loop(sketch, only_ties=True):
    """The edges of a closed profile in order, and point -> (the point it is tied to, the constraint).

    The end of an edge is the start of the next: the same point, or two points joined by a tie.
    Beside the edges the sketch may hold the centre points of its arcs and nothing else.
    only_ties: refuse a sketch that holds other constraints than ties and tangencies, as a writer of
    geometry has to. A reader passes False and gets the ring whatever else holds it.
    """
    demand(not sketch.other, 'the profile holds an element that is not read')
    edges = edges_of(sketch)
    demand(len(edges) == len(sketch.lines)+len(sketch.circles), 'the profile holds a full circle')
    demand(len(edges) >= 2 and all(a in sketch.points and b in sketch.points for _, a, b in edges.values()),
           'an edge of the profile names no end points')
    ties = {}
    for c, x in sketch.constraints.items():
        kind = kind_of(sketch.doc, c)
        if kind == 'tangency' and len(x['names']) == 2 and not x['values'] and all(n in edges for n in x['names']):
            continue                            # a tangency between two edges leaves the ring as it is
        tie = len(x['names']) == 2 and not x['values'] and all(n in sketch.points for n in x['names']) \
            and kind in (None, 'coincidence')
        demand(tie or not only_ties, 'the sketch holds a constraint that does not tie two points')
        if not tie:
            continue
        p, q = x['names']
        demand(p not in ties and q not in ties, 'a point is tied twice')
        ties[p], ties[q] = (q, c), (p, c)
    start_of = {a: s for s, (_, a, _) in edges.items()}
    order = [min(sketch.lines or edges)]                 # a profile of arcs alone starts with the first of them
    while True:
        end = edges[order[-1]][2]
        demand(end in start_of or (end in ties and ties[end][0] in start_of), 'the profile is not closed from end to start')
        following = start_of[end] if end in start_of else start_of[ties[end][0]]
        if following == order[0]:
            break
        demand(following not in order, 'the profile crosses itself in its ties')
        order.append(following)
    demand(len(order) == len(edges), 'the edges form more than one ring')
    return order, ties


def arc_values(start, via, end):
    """The seven numbers of the arc from start to end that passes through via."""
    (ax, ay), (bx, by), (cx, cy) = start, via, end
    d = 2*(ax*(by-cy)+bx*(cy-ay)+cx*(ay-by))
    demand(abs(d) > CLOSE, 'the three points of an arc lie on a line')
    ux = ((ax*ax+ay*ay)*(by-cy)+(bx*bx+by*by)*(cy-ay)+(cx*cx+cy*cy)*(ay-by))/d
    uy = ((ax*ax+ay*ay)*(cx-bx)+(bx*bx+by*by)*(ax-cx)+(cx*cx+cy*cy)*(bx-ax))/d
    r = math.hypot(ax-ux, ay-uy)
    a0 = math.atan2(ay-uy, ax-ux) % TURN
    if TURN-a0 < 1e-12:
        a0 = 0.0                                # and starts one at zero, not at a full turn
    a1 = math.atan2(cy-uy, cx-ux) % TURN
    if a1 < 1e-12:
        a1 = TURN                               # CATIA ends an arc at a full turn, not at zero
    against_the_clock = (bx-ax)*(cy-by)-(by-ay)*(cx-bx) > 0
    return [clean(ux), clean(uy), 0.0, r, clean(a0), clean(a1), 1.0 if against_the_clock else -1.0]


def on_arc(c, p):
    """Does a point lie on the arc, between its ends on the side its sense says?"""
    if abs(math.hypot(p[0]-c['center'][0], p[1]-c['center'][1])-c['radius']) > CLOSE:
        return False
    a = (math.atan2(p[1]-c['center'][1], p[0]-c['center'][0])-c['turn']) % TURN
    a0, a1 = c['angle']
    swept = (a1-a0) % TURN if c['sense'] > 0 else (a0-a1) % TURN
    gone = (a-a0) % TURN if c['sense'] > 0 else (a0-a) % TURN
    return gone <= swept+CLOSE


def middle(c):
    """A point halfway along an arc."""
    a0, a1 = c['angle']
    swept = (a1-a0) % TURN if c['sense'] > 0 else -((a0-a1) % TURN)
    a = a0+swept/2+c['turn']
    return (c['center'][0]+c['radius']*math.cos(a), c['center'][1]+c['radius']*math.sin(a))


def measure(spec):
    """Counts for one part: arcs, and how many carry the numbers the writer gives an arc through the same points."""
    doc = graft172.Doc(spec)
    out = Counter()
    for serial in sketch178.sketches(doc):
        sketch = Sketch(doc, serial)
        for s, c in sketch.circles.items():
            if not is_arc(sketch, s):
                continue
            out['arcs'] += 1
            a, b = sketch.points[c['start']], sketch.points[c['end']]
            reads = near(a, (c['center'][0]+c['radius']*math.cos(c['angle'][0]+c['turn']),
                             c['center'][1]+c['radius']*math.sin(c['angle'][0]+c['turn'])))
            out['arcs that start at their first angle'] += reads
            out['arcs with sense 1' if c['sense'] > 0 else 'arcs with sense -1'] += 1
            swept = (c['angle'][1]-c['angle'][0]) % TURN if c['sense'] > 0 else (c['angle'][0]-c['angle'][1]) % TURN
            out['arcs of half a turn or less by their sense'] += swept <= math.pi+CLOSE
            out['arcs of half a turn or less against their sense'] += (TURN-swept) <= math.pi+CLOSE
            if c['turn'] != 0 or near(a, b):
                continue
            out['arcs without a turn'] += 1
            try:
                mine = arc_values(a, middle(c), b)
            except Refused:
                continue
            have = [*c['center'], c['turn'], c['radius'], *c['angle'], c['sense']]
            out['arcs as the writer would write them'] += all(abs(x-y) < 1e-6 for x, y in zip(mine, have))
    return dict(out)


def rebuild(doc, objects=None, links=None):
    """A specification with some object rows and link rows written anew: index of the row -> bytes."""
    cut, spec = doc.cut, doc.spec

    def section(at, end, spans, rows, code):
        payload, p = bytearray(), at+6
        for i in sorted(rows or {}):
            a, b = spans[i]
            payload += spec[p:a]+rows[i]
            p = b
        payload += spec[p:end]
        return graft172.framed(code, bytes(payload))

    first = section(cut.objects_at, cut.objects_end, cut.spans, objects, 4)
    second = section(cut.links_at, cut.links_end, cut.link_spans, links, 8)
    grown = len(first)+len(second)-(cut.links_end-cut.objects_at)
    return spec[:cut.types_at-4]+pack('<I', cut.directory+grown)+spec[cut.types_at:cut.objects_at]+first+second+spec[cut.links_end:]


def field_bytes(doc, serial, name):
    """A field of a row as it stands: from its name to the field behind it."""
    fields = doc.objects[serial]['fields']
    i = next(k for k, f in enumerate(fields) if f['name'] == name)
    demand(i+1 < len(fields), f'{name} is the last field of its row')
    return doc.spec[fields[i]['at']:fields[i+1]['at']]


def name_token(doc, serial, name):
    """The word that names a link in a link row."""
    _, link, _, tokens = doc.rows[doc.index[serial]]
    a, _ = link['spans'][name]
    return max((t for t in tokens if t.kind == 'word' and t.end <= a), key=lambda t: t.end)


def as_arc(doc, circle, start, end, line):
    """A circle row and its link row with a start and an end point, copied from a line. Returns the two rows."""
    o, link, tokens, ltokens = doc.rows[doc.index[circle]]
    at = {f['name']: f['at'] for f in o['fields']}
    demand('Center' in at and 'Sense' in at and 'StartPoint' not in at and 'Center' in link['links'],
           'the circle to make an arc of has no centre point, or is an arc already')
    a, b = doc.cut.spans[doc.index[circle]]
    row = graft172.rewrite(doc.spec, a, b, [], o['frames'], None,
                           [(at['Center'], at['Center'], field_bytes(doc, line, 'StartPoint')),
                            (at['Sense'], at['Sense'], field_bytes(doc, line, 'EndPoint'))])
    word = lambda name: (lambda t: doc.spec[t.start:t.end])(name_token(doc, line, name))
    centre = name_token(doc, circle, 'Center')
    a, b = doc.cut.link_spans[doc.index[circle]]
    behind = link['spans']['Center'][1]
    links = graft172.rewrite(doc.spec, a, b, [], link['frames'], None,
                             [(centre.start, centre.start, word('StartPoint')+graft172.compact(start)),
                              (behind, behind, word('EndPoint')+graft172.compact(end))])
    return row, links


def insert(raw, serial, after, kind, donor=None):
    """One more edge behind an edge of the profile. Returns the part and the serial of the new edge."""
    from tools import k24
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    sketch = Sketch(doc, serial)
    order, ties = loop(sketch)
    edges = edges_of(sketch)
    solve = doc.links[serial]['links'].get('SolveManager')
    demand(isinstance(solve, int), 'the sketch has no solve manager')
    line = min(sketch.lines)
    last = edges[after][2]
    if last not in ties:
        return insert_shared(raw, serial, after, kind, donor)
    following, tie = ties[last]
    # A copy of the tie joins the end of the new edge to what followed. The tie itself is led to its start.
    if kind == 'line':
        # The line to copy: the edge before if it is one, else any line that does not touch what follows.
        fit = [s for s in sorted(sketch.lines) if following not in (sketch.lines[s]['start'], sketch.lines[s]['end'])]
        demand(fit, 'the profile has no line to copy')
        line = after if after in sketch.lines else fit[0]
        begin, finish = sketch.lines[line]['start'], sketch.lines[line]['end']
        chosen = {line, begin, finish, tie}
        centre = None
    else:
        # Three points to copy: the end before becomes the new end, two others the new start and the centre.
        spare = [p for p in sorted(sketch.points) if p not in (last, following)]
        demand(len(spare) >= 2, 'the profile is too short to copy points from')
        begin, centre, finish = spare[0], spare[1], last
        chosen = {begin, centre, finish, tie}
    bound = {serial: serial, solve: solve, following: following}
    for s in chosen:
        for found in doc.links[s]['links'].values():
            for t in doc.serials(found):
                if t not in chosen:
                    bound[t] = t
    made, numbers, _ = graft172.append(raw, regions, doc, doc, sorted(chosen), bound, {}, {serial: serial, solve: solve},
                                       {(tie, following): begin})
    if finish != last:
        # The copy of the tie still names the end of the edge before. It has to name the end of the new one.
        regions = read_regions(made)
        doc = graft172.Doc(regions[SPEC].payload)
        i = doc.index[numbers[tie]]
        _, link, _, tokens = doc.rows[i]
        a, b = doc.cut.link_spans[i]
        found = [(t.start, t.end, graft172.compact(numbers[finish])) for t in tokens
                 if t.kind == 'serial' and t.role == 'target' and t.value == last]
        demand(found, 'the copy of the tie does not name the end it was copied with')
        made = k24.assemble(regions, {SPEC: rebuild(doc, links={i: graft172.rewrite(doc.spec, a, b, [], link['frames'], None, found)})})
    if kind == 'line':
        return made, numbers[line]
    return add_circle(made, serial, donor, numbers[begin], numbers[centre], numbers[finish])


def add_circle(made, serial, donor, new_start, new_centre, new_end):
    """An arc between two points of the sketch, about a third. The circle comes from a part that has one."""
    from tools import k24
    demand(donor is not None, 'an arc needs a part to take a circle from')
    regions = read_regions(made)
    doc = graft172.Doc(regions[SPEC].payload)
    other = graft172.Doc(read_regions(donor)[SPEC].payload)
    found = [s for s, o in other.objects.items() if o['kind'] == '2DCircle' and isinstance(other.links[s]['links'].get('Center'), int)
             and list(other.links[s]['links']) == ['Center'] and other.objects[other.owner[s]]['kind'] == 'PRTSketch']
    demand(found, 'the other part has no full circle that leads to its centre and to nothing else')
    circle = found[0]
    home = other.owner[circle]
    made, numbers, _ = graft172.append(made, regions, doc, other, [circle],
                                       {home: serial, other.links[circle]['links']['Center']: new_centre}, {}, {home: serial})
    regions = read_regions(made)
    doc = graft172.Doc(regions[SPEC].payload)
    row, links = as_arc(doc, numbers[circle], new_start, new_end, min(Sketch(doc, serial).lines))
    i = doc.index[numbers[circle]]
    return k24.assemble(regions, {SPEC: rebuild(doc, {i: row}, {i: links})}), numbers[circle]


def insert_shared(raw, serial, after, kind, donor=None):
    """One more edge behind an edge that shares its end point with the next.

    The new edge starts at that point and ends at a new one, and the next edge starts there in its place.
    """
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    sketch = Sketch(doc, serial)
    edges = edges_of(sketch)
    solve = doc.links[serial]['links'].get('SolveManager')
    joint = edges[after][2]
    following = [s for s, (_, a, _) in edges.items() if a == joint]
    demand(len(following) == 1, 'a shared point is not the start of exactly one edge')
    speak = {serial: serial, solve: solve}
    if kind == 'line':
        free = [s for s in sorted(sketch.lines) if joint not in (sketch.lines[s]['start'], sketch.lines[s]['end'])]
        line = after if after in sketch.lines else (free[0] if free else None)
        demand(line is not None, 'the profile has no line to copy')
        begin, finish = sketch.lines[line]['start'], sketch.lines[line]['end']
        chosen, bound = {line, finish}, {serial: serial, solve: solve}
        for s in chosen:
            for found in doc.links[s]['links'].values():
                for t in doc.serials(found):
                    if t not in chosen:
                        bound[t] = t
        bound[begin] = joint                    # the copy starts where the edge before ends
        made, numbers, _ = graft172.append(raw, regions, doc, doc, sorted(chosen), bound, {}, speak, {(following[0], joint): finish})
        return made, numbers[line]
    spare = [p for p in sorted(sketch.points) if p != joint]
    demand(len(spare) >= 2, 'the profile is too short to copy points from')
    finish, centre = spare[0], spare[1]
    made, numbers, _ = graft172.append(raw, regions, doc, doc, [finish, centre], {serial: serial, solve: solve}, {}, speak,
                                       {(following[0], joint): finish})
    return add_circle(made, serial, donor, joint, numbers[centre], numbers[finish])


def drop(raw, serial, edge):
    """The profile without one of its edges: the edge, its centre, what tied it, and what was tangent to it go."""
    from tools import remove183
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    sketch = Sketch(doc, serial)
    order, ties = loop(sketch)
    found = edges_of(sketch)
    _, start, end = found[edge]
    gone = {edge}
    if edge in sketch.circles and sketch.circles[edge]['point'] in sketch.points:
        gone.add(sketch.circles[edge]['point'])
    for c, names in tangencies(sketch).items():
        if edge in names:
            gone |= set(doc.below(c))
    if start in ties and end in ties:
        before, first = ties[start]             # the end of the edge before, and the tie that joins it to this one
        following, second = ties[end]
        made, _ = remove183.remove(raw, gone | {start, end, second}, {(first, start): following})
        return made
    demand(start not in ties and end not in ties, 'an edge with one point tied and one shared cannot be taken out')
    following = [s for s, (_, a, _) in found.items() if a == end]
    demand(len(following) == 1 and following[0] != edge, 'a shared point is not the start of exactly one other edge')
    # The next edge starts where this one started, and the point between them goes.
    made, _ = remove183.remove(raw, gone | {end}, {(following[0], end): start})
    return made


def tangencies(sketch):
    """The tangencies a sketch holds between two of its edges: constraint -> (first, second)."""
    edges = edges_of(sketch)
    return {c: tuple(x['names']) for c, x in sketch.constraints.items()
            if kind_of(sketch.doc, c) == 'tangency' and len(x['names']) == 2 and all(n in edges for n in x['names'])}


def smooth(sketch, order):
    """The places where a line and an arc of the profile meet in one direction: (arc, line) for each."""
    out = []
    for a, b in zip(order, order[1:]+order[:1]):
        if (a in sketch.lines) == (b in sketch.lines):
            continue
        arc, line = (a, b) if a in sketch.circles else (b, a)
        joint = sketch.points[edges_of(sketch)[a][2]]
        c, d = sketch.circles[arc]['center'], sketch.lines[line]['direction']
        if abs((joint[0]-c[0])*d[0]+(joint[1]-c[1])*d[1]) < CLOSE*max(1.0, sketch.circles[arc]['radius']):
            out.append((arc, line))
    return out


def tangent(raw, name):
    """A tangency for every place where a line and an arc of the profile meet in one direction.

    A tangency is the row of a tie with another kind, naming the arc and the line in place of two points.
    Returns bytes and a report.
    """
    from tools import k24
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    order, ties = loop(sketch)
    have = {frozenset(pair) for pair in tangencies(sketch).values()}
    wanted = [pair for pair in smooth(sketch, order) if frozenset(pair) not in have]
    demand(wanted, 'no line meets an arc in one direction without a tangency')
    solve = doc.links[serial]['links']['SolveManager']
    # The row to copy: a constraint of two elements without a value, in this sketch or in another of the part.
    plain = [(c, home) for home in sketch178.sketches(doc) for c, x in Sketch(doc, home).constraints.items()
             if len(x['names']) == 2 and not x['values'] and kind_at(doc, c) is not None and len(doc.below(c)) == 1]
    plain.sort(key=lambda found: (found[1] != serial, found[0]))
    demand(plain, 'a tangency is copied from a constraint of two elements, and the part has none')
    tie, home = plain[0]
    first, second = doc.serials(doc.links[tie]['links']['elts'])
    there = doc.links[home]['links']['SolveManager']
    current, new = raw, []
    for arc, line in wanted:
        regions = read_regions(current)
        doc = graft172.Doc(regions[SPEC].payload)
        bound = {}
        for found in doc.links[tie]['links'].values():
            for t in doc.serials(found):
                bound[t] = t
        bound.update({home: serial, there: solve, first: arc, second: line})
        current, numbers, _ = graft172.append(current, regions, doc, doc, [tie], bound, {}, {home: serial, there: solve})
        regions = read_regions(current)
        doc = graft172.Doc(regions[SPEC].payload)
        spec = bytearray(doc.spec)
        spec[kind_at(doc, numbers[tie])] = TANGENCY
        current = k24.assemble(regions, {SPEC: bytes(spec)})
        new.append(numbers[tie])
    out, cleared, stale = sketch178.settle(current, serial, set(new))
    after = graft172.Doc(read_regions(bytes(out))[SPEC].payload)
    demand(sketch178.built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    return bytes(out), dict(sketch=name, tangencies_added=len(new), rows_added=len(new), catia_tested=False)


def strip(raw, name):
    """A sketch without its dimensions and other constraints. Ties between two points and tangencies stay.

    Its geometry then holds by its numbers alone and can be given any outline. Returns bytes and a report.
    """
    from tools import remove183
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    edges, gone, kinds = edges_of(sketch), set(), {}
    for c, x in sketch.constraints.items():
        kind = kind_of(doc, c)
        tie = len(x['names']) == 2 and not x['values'] and all(n in sketch.points for n in x['names']) and kind in (None, 'coincidence')
        smooth_one = kind == 'tangency' and len(x['names']) == 2 and all(n in edges for n in x['names'])
        if not tie and not smooth_one:
            gone |= set(doc.below(c))
            kinds[kind or 'not read'] = kinds.get(kind or 'not read', 0)+1
    demand(gone, 'the sketch holds nothing but ties and tangencies')
    made, removed = remove183.remove(raw, gone)
    out, cleared, stale = sketch178.settle(made, serial, set())
    after = graft172.Doc(read_regions(bytes(out))[SPEC].payload)
    demand(sketch178.built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    return bytes(out), dict(sketch=name, constraints_removed=sum(kinds.values()), kinds=kinds, rows_removed=removed['rows_removed'],
                            catia_tested=False)


def share(raw, name):
    """Every junction of a profile as one point: the next edge starts at the end of the one before.

    The start point of the next edge and the tie go. Returns bytes and a report.
    """
    from tools import remove183
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    order, ties = loop(sketch)
    found = edges_of(sketch)
    start_of = {a: s for s, (_, a, _) in found.items()}
    gone, relink = set(), {}
    for edge in order:
        end = found[edge][2]
        if end in ties:
            start, tie = ties[end]
            gone |= {start, tie}
            relink[start_of[start], start] = end
    demand(gone, 'every junction of the profile is one point already')
    made, removed = remove183.remove(raw, gone, relink)
    out, cleared, stale = sketch178.settle(made, serial, {s for s, _ in relink})
    after = graft172.Doc(read_regions(bytes(out))[SPEC].payload)
    demand(sketch178.built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    return bytes(out), dict(sketch=name, junctions_joined=len(relink), rows_removed=removed['rows_removed'],
                            lists_made_shorter=removed['lists_made_shorter'], catia_tested=False)


def outline(raw, name, points, edges, donor=None, shared=False, tangent_too=False):
    """Give a sketch the closed profile through these points. Returns bytes and a report.

    points: (x, y) for each junction. edges: for each edge in order `start` and `end` as indices of
    points, `kind` 'line' or 'arc', and for an arc `via`, a point it passes through. The last edge ends
    where the first starts. Every junction becomes two points with a tie, the end of one edge and the
    start of the next.
    """
    from tools import k24
    points = [(float(x), float(y)) for x, y in points]
    demand(len(edges) >= 2 and all(e['kind'] in ('line', 'arc') for e in edges), 'an edge is a line or an arc')
    demand(all(edges[i]['end'] == edges[(i+1) % len(edges)]['start'] for i in range(len(edges))), 'the edges do not form one ring')
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    rows_before = set(doc.objects)
    sketch = Sketch(doc, serial)
    order, _ = loop(sketch)
    have = [edges_of(sketch)[s][0] for s in order]
    round_ = all(e['kind'] == 'arc' for e in edges)      # then every line of the sketch goes, once the arcs stand behind it
    demand(round_ and have[0] == 'line' or have[0] == edges[0]['kind'], 'the profile has to start with the kind of edge the sketch starts with')
    # Which edges the sketch has, and which have to be made: behind the edge before them.
    current, i, placed, surplus = raw, 0, [], []
    if round_:
        surplus, i = [s for s, kind in zip(order, have)], len(order)
    for k, e in enumerate(edges):
        # An edge of the sketch of another kind goes, if one of the wanted kind comes behind it.
        while i < len(order) and have[i] != e['kind'] and e['kind'] in have[i:]:
            surplus.append(order[i])
            i += 1
        if i < len(order) and have[i] == e['kind']:
            placed.append(order[i])
            i += 1
            continue
        current, new = insert(current, serial, placed[-1] if placed else order[0], e['kind'], donor)
        placed.append(new)
    surplus += order[i:]
    for edge in surplus:
        current = drop(current, serial, edge)

    regions = read_regions(current)
    doc = graft172.Doc(regions[SPEC].payload)
    sketch = Sketch(doc, serial)
    order, _ = loop(sketch)
    at = order.index(placed[0])
    demand(order[at:]+order[:at] == placed, 'the ring did not grow as planned')
    new = {}
    for s, e in zip(placed, edges):
        a, b = points[e['start']], points[e['end']]
        _, start, end = edges_of(sketch)[s]
        new[start], new[end] = list(a), list(b)
        if e['kind'] == 'line':
            new[s] = sketch178.line_values(a, b, sketch.lines[s]['sense'])
        else:
            new[s] = arc_values(a, tuple(map(float, e['via'])), b)
            new[sketch.circles[s]['point']] = new[s][:2]
    numbers, pieces, seen = sketch178.report_numbers(doc, serial), {}, set()
    top = max([n for _, n in numbers.values()], default=0)
    for s in sorted(numbers):
        place, n = numbers[s]
        if n in seen:
            top += 1
            pieces[s] = [sketch178.compact_piece(doc.spec, place, top)]
        seen.add(n)
    for f in doc.objects[serial]['fields']:
        if f['name'] == 'LastReportName' and isinstance(f['value'], int) and pieces:
            pieces[serial] = [sketch178.compact_piece(doc.spec, f['places'][0], top)]
    sketch.places.setdefault(serial, [])
    made = k24.assemble(regions, {SPEC: sketch178.write_rows(doc, sketch, new, pieces)})
    fresh = [s for s in doc.below(serial) if s not in rows_before]
    out, cleared, stale = sketch178.settle(made, serial, set(new) | set(fresh))
    after = graft172.Doc(read_regions(bytes(out))[SPEC].payload)
    demand(sketch178.built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    joined = added = 0
    if tangent_too:
        out, found = tangent(bytes(out), serial)
        added = found['tangencies_added']
    if shared:
        out, joined = share(bytes(out), serial)
        joined = joined['junctions_joined']
        after = graft172.Doc(read_regions(out)[SPEC].payload)
    report = dict(sketch=name, edges=len(edges), lines=sum(e['kind'] == 'line' for e in edges),
                  arcs=sum(e['kind'] == 'arc' for e in edges), rows_added=len(fresh),
                  rows_removed=len(rows_before-set(after.objects)), junctions_joined=joined, tangencies_added=added,
                  references_marked=len(cleared),
                  objects_marked=len(stale), catia_tested=False,
                  state='what depends on the sketch is pending: CATIA has to build it at Update. Not tested in CATIA.')
    return bytes(out), report


def check(raw, made, name, points, edges):
    """Checks of a written profile that read the result anew."""
    points = [(float(x), float(y)) for x, y in points]
    before, after = read_regions(raw), read_regions(made)
    a, b = graft172.Doc(before[SPEC].payload), graft172.Doc(after[SPEC].payload)
    serial = find(b, name)
    old, new = Sketch(a, find(a, name)), Sketch(b, serial)
    checks = {}
    checks['every_other_stream_is_unchanged'] = all(
        after[i].payload == r.payload or (i == graft172.PRODUCT and sum(x != y for x, y in zip(after[i].payload, r.payload)) == 1)
        for i, r in before.items() if i != SPEC and r.kind == 2)
    try:
        order, ties = loop(new)
    except Refused:
        order, ties = [], {}
    found = edges_of(new)
    start = [k for k, s in enumerate(order) if near(new.points[found[s][1]], points[edges[0]['start']]) and found[s][0] == edges[0]['kind']]
    order = order[start[0]:]+order[:start[0]] if start else order
    checks['one_closed_ring_of_these_edges_in_order'] = len(order) == len(edges) and all(
        found[s][0] == e['kind'] and near(new.points[found[s][1]], points[e['start']]) and near(new.points[found[s][2]], points[e['end']])
        for s, e in zip(order, edges))
    checks['every_line_gives_its_end_points'] = all(
        near(new.end_points(s)[0], new.points[x['start']]) and near(new.end_points(s)[1], new.points[x['end']])
        for s, x in new.lines.items())
    arcs = [s for s in new.circles if is_arc(new, s)]
    checks['every_arc_gives_its_end_points'] = all(
        near(new.at_angle(s, new.circles[s]['angle'][0]), new.points[new.circles[s]['start']])
        and near(new.at_angle(s, new.circles[s]['angle'][1]), new.points[new.circles[s]['end']]) for s in arcs)
    wanted = {s: e for s, e in zip(order, edges) if e['kind'] == 'arc'} if checks['one_closed_ring_of_these_edges_in_order'] else None
    checks['every_arc_passes_where_it_was_told_to'] = wanted is not None and all(
        on_arc(new.circles[s], tuple(map(float, e['via']))) for s, e in wanted.items())
    checks['every_arc_has_its_centre_point_at_its_centre'] = all(
        new.circles[s]['point'] in new.points and near(new.circles[s]['center'], new.points[new.circles[s]['point']]) for s in arcs)
    checks['every_tie_joins_two_points_at_one_place'] = all(near(new.points[p], new.points[q]) for p, (q, _) in ties.items())
    numbers = [n for _, n in sketch178.report_numbers(b, serial).values()]
    checks['every_report_number_is_its_own'] = len(numbers) == len(set(numbers))
    listed = lambda owner, field: set(b.serials(b.links[owner]['links'].get(field) or []))
    solve = b.links[serial]['links'].get('SolveManager')
    checks['the_lists_of_the_sketch_name_every_new_row'] = set(b.kids.get(serial, ())) <= listed(serial, '_FtrList') \
        and set(new.constraints) <= listed(solve, 'Constraints')
    idents = [o['ident'] for o in b.objects.values() if o['ident']]
    was = [o['ident'] for o in a.objects.values() if o['ident']]
    checks['new_identifiers_are_new'] = len(idents)-len(set(idents)) == len(was)-len(set(was))
    # An arc row holds what the commonest arc row of CATIA holds, in that order.
    shape = ['_FtrList', 'StartPoint', 'Center', 'DataBloc', 'EndPoint', 'Sense', 'ReportName']
    checks['every_arc_row_has_the_fields_of_an_arc'] = all(
        [f['name'] for f in b.objects[s]['fields']] == shape and list(b.links[s]['links']) == ['StartPoint', 'Center', 'EndPoint']
        for s in arcs)
    inside = set(a.below(find(a, name)))
    same = set(a.objects)-inside <= set(b.objects)
    for s in a.objects:
        if s in inside or s not in b.objects:
            continue
        p, q = a.cut.spans[a.index[s]]
        r, t = b.cut.spans[b.index[s]]
        x, y = a.spec[p:q], b.spec[r:t]
        same = same and len(x) == len(y) and all(u == v or (u ^ v) in (graft172.STALE, graft172.SYNCED) for u, v in zip(x, y))
    checks['objects_outside_the_sketch_differ_in_marks_only'] = same
    pending = lambda s: bool(b.objects[s]['flag'] & graft172.STALE)
    checks['the_sketch_and_what_is_built_on_it_are_pending'] = pending(serial) and pending(b.part()) \
        and bool(sketch178.built_on(b, serial))
    return dict(ok=all(checks.values()), checks=checks)


def rounded(width, height, radius):
    """Points and edges of a rectangle about the origin with four equal round corners, against the clock."""
    w, h, r = width/2, height/2, radius
    demand(0 < r < min(w, h), 'the radius does not fit')
    k = r*(1-math.sqrt(0.5))
    points = [(-w, h-r), (-w, -h+r), (-w+r, -h), (w-r, -h), (w, -h+r), (w, h-r), (w-r, h), (-w+r, h)]
    via = [(-w+k, -h+k), (w-k, -h+k), (w-k, h-k), (-w+k, h-k)]
    edges = []
    for i in range(8):
        e = dict(start=i, end=(i+1) % 8, kind='line' if i % 2 == 0 else 'arc')
        if i % 2:
            e['via'] = via[i//2]
        edges.append(e)
    return points, edges


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    a = sub.add_parser('measure', help='the arcs of a part')
    a.add_argument('part', type=Path)
    b = sub.add_parser('outline', help='give a sketch a profile from a file with points and edges')
    b.add_argument('part', type=Path)
    b.add_argument('sketch')
    b.add_argument('profile', type=Path, help='JSON with "points" and "edges"')
    b.add_argument('output', type=Path)
    b.add_argument('--circle-from', type=Path, help='a part with a full circle that has a centre point')
    b.add_argument('--shared', action='store_true', help='one point for each junction, in place of two with a tie')
    b.add_argument('--tangent', action='store_true', help='a tangency where a line meets an arc in one direction')
    args = parser.parse_args(argv)
    raw = args.part.read_bytes()
    if args.command == 'measure':
        print(json.dumps(measure(read_regions(raw)[SPEC].payload), indent=1))
        return 0
    demand(not args.output.exists(), 'the output exists')
    profile = json.loads(args.profile.read_text())
    donor = args.circle_from.read_bytes() if args.circle_from else None
    made, report = outline(raw, args.sketch, profile['points'], profile['edges'], donor, args.shared, args.tangent)
    report['checks'] = check(raw, made, args.sketch, profile['points'], profile['edges'])
    args.output.write_bytes(made)
    print(json.dumps(report, indent=1))
    return 0 if report['checks']['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
