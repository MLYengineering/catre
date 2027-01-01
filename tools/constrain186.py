"""H-186: horizontal, vertical and dimensions, written into a sketch.

A constraint is written by copying a row of its kind, with the parameter
it owns, from a part that has one, and leading it to the elements of the
target sketch. A dimension gets the value its geometry measures, which is
what CATIA stores: the length of a line, the radius of a circle, the
distance of two elements.

    measure    the dimensions of a part against their geometry
    add        one constraint: horizontal, vertical, length, radius or distance
    align      horizontal or vertical for every line that lies that way

Only the specification changes. The sketch and what is built on it are
marked for CATIA to build. Whether CATIA's solver accepts a constraint
made this way has not been tested.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from catre.check_document import read_regions
from tools import graft172, outline182, sketch178
from tools.graft172 import Refused, demand
from tools.outline182 import kind_of
from tools.sketch178 import CLOSE, Sketch, encode, find

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h186.json'
SPEC = graft172.SPEC
AXES = {'horizontal': '2DAxis_HDirection', 'vertical': '2DAxis_VDirection'}
DIMENSIONS = ('length', 'radius', 'distance')
KINDS = ('horizontal', 'vertical')+DIMENSIONS
AXIS_LINES = {'2DAxis_HDirection': dict(origin=(0.0, 0.0), direction=(1.0, 0.0)),
              '2DAxis_VDirection': dict(origin=(0.0, 0.0), direction=(0.0, 1.0))}


def axes_of(doc, sketch):
    """kind of axis element -> its serial, for one sketch."""
    return {doc.objects[s]['kind']: s for s in doc.below(sketch) if doc.objects[s]['kind'].startswith('2DAxis_')}


def as_line(doc, sketch, s):
    if s in sketch.lines:
        return sketch.lines[s]
    return AXIS_LINES.get(doc.objects[s]['kind'])


def as_point(doc, sketch, s):
    if s in sketch.points:
        return sketch.points[s]
    return (0.0, 0.0) if doc.objects[s]['kind'] == '2DAxis_Origin' else None


def from_line(p, line):
    o, d = line['origin'], line['direction']
    return abs((p[0]-o[0])*d[1]-(p[1]-o[1])*d[0])


def value_of(doc, sketch, kind, elements):
    """What the geometry measures for a dimension, or None where this does not measure it."""
    if kind == 'length' and len(elements) == 1 and elements[0] in sketch.lines:
        t = sketch.lines[elements[0]]['t']
        return abs(t[1]-t[0])
    if kind == 'radius' and len(elements) == 1 and elements[0] in sketch.circles:
        return sketch.circles[elements[0]]['radius']
    if kind == 'distance' and len(elements) == 2:
        points = [as_point(doc, sketch, s) for s in elements]
        lines = [as_line(doc, sketch, s) for s in elements]
        if points[0] and points[1]:
            return math.hypot(points[0][0]-points[1][0], points[0][1]-points[1][1])
        if points[0] and lines[1]:
            return from_line(points[0], lines[1])
        if points[1] and lines[0]:
            return from_line(points[1], lines[0])
        if lines[0] and lines[1]:
            d, e = lines[0]['direction'], lines[1]['direction']
            if abs(d[0]*e[1]-d[1]*e[0]) < CLOSE:
                return from_line(lines[0]['origin'], lines[1])
    return None


def measure(spec):
    """Counts for one part: its constraints by kind, and its dimensions against their geometry."""
    doc = graft172.Doc(spec)
    out = Counter()
    for serial in sketch178.sketches(doc):
        sketch = Sketch(doc, serial)
        for c, x in sketch.constraints.items():
            kind = kind_of(doc, c)
            if kind is None:
                continue
            out['constraints'] += 1
            link = doc.links[c]['links']
            out['blocs name what elts name'] += doc.serials(link.get('elts') or []) == doc.serials(link.get('blocs') or [])
            father = link.get('father')
            out['father is the sketch' if father == serial else 'father is an element it names' if father in x['names'] else 'father is something else'] += 1
            if kind not in DIMENSIONS:
                continue
            out['dimensions'] += 1
            owned = len(x['values']) == 1 and x['values'][0] in doc.kids.get(c, ())
            out['dimensions with one value that the constraint owns'] += owned
            stored = doc.objects[x['values'][0]].get('value') if owned else None
            wanted = value_of(doc, sketch, kind, x['names'])
            if stored is None or wanted is None:
                continue
            out[f'{kind} measured'] += 1
            out[f'{kind} is what the geometry measures'] += abs(stored-wanted) < 1e-3
    return dict(out)


def sources(doc, kind, kinds):
    """Constraints of a part to copy from: of this kind, naming elements of these kinds. (serial, its sketch)."""
    out = []
    for home in sketch178.sketches(doc):
        sketch = Sketch(doc, home)
        for c, x in sketch.constraints.items():
            if kind_of(doc, c) == kind and sorted(doc.objects[s]['kind'] for s in x['names']) == sorted(kinds) \
                    and outline182.kind_at(doc, c) is not None:
                out.append((c, home))
    return sorted(out)


def number(raw, parameter, value):
    """A part with another number in one parameter row. Nothing is marked."""
    from tools import k24
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    o = doc.objects[parameter]
    demand('value_at' in o and o.get('value_type') in (0x96, 0x88), 'this row holds no real number')
    at = o['value_at']
    size = 9 if doc.spec[at] == sketch178.LONG else 1
    a, b = doc.cut.spans[doc.index[parameter]]
    row = graft172.rewrite(doc.spec, a, b, [], o['frames'], None, [(at, at+size, encode(float(value)))])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, {doc.index[parameter]: row})})


def drive(raw, name, constraint, value):
    """Give a dimension of a sketch another value, and leave the geometry for CATIA to solve at Update.

    The state is the one CATIA saves when a dimension is changed and nothing is updated: the value says
    one thing and the geometry still another. Returns bytes and a report.
    """
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    demand(constraint in sketch.constraints and kind_of(doc, constraint) in DIMENSIONS, 'this is no dimension of the sketch')
    owned = sketch.constraints[constraint]['values']
    demand(len(owned) == 1 and value > 0, 'the dimension has no single value, or the new one is not positive')
    was = doc.objects[owned[0]].get('value')
    made = number(raw, owned[0], value)
    out, _, cleared, stale = graft172.mark(made, {owned[0]}, never_built={serial})
    return bytes(out), dict(sketch=name, constraint=constraint, parameter=owned[0], was=was, now=float(value), catia_tested=False,
                            state='the geometry still has the old size: CATIA has to solve the sketch at Update. Not tested in CATIA.')


def add(raw, name, kind, elements, donor=None):
    """One constraint on elements of a sketch. Returns bytes and a report.

    kind: horizontal or vertical for one line, length for one line, radius for one circle or arc,
    distance for two elements. An axis of the sketch is named 'H', 'V' or 'O' in a distance.
    The row is copied from this part, or from `donor`, where one of the kind exists.
    """
    demand(kind in KINDS, 'this kind of constraint is not written')
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    axes = axes_of(doc, serial)
    letters = {'H': '2DAxis_HDirection', 'V': '2DAxis_VDirection', 'O': '2DAxis_Origin'}
    elements = [axes[letters[e]] if e in letters else e for e in elements]
    inside = set(doc.below(serial))
    demand(all(e in inside for e in elements), 'an element is not of this sketch')
    if kind in AXES:
        demand(len(elements) == 1 and elements[0] in sketch.lines, 'horizontal and vertical are for one line')
        d = sketch.lines[elements[0]]['direction']
        demand(abs(d[1] if kind == 'horizontal' else d[0]) < CLOSE, f'the line is not {kind}')
        elements = [elements[0], axes[AXES[kind]]]
    value = value_of(doc, sketch, kind, elements) if kind in DIMENSIONS else None
    demand(kind not in DIMENSIONS or value is not None, 'this dimension is not measured for these elements')
    for c, x in sketch.constraints.items():
        demand(not (kind_of(doc, c) == kind and sorted(x['names']) == sorted(elements)), 'the sketch holds this constraint already')
    solve = doc.links[serial]['links'].get('SolveManager')

    wanted = [doc.objects[e]['kind'] for e in elements]
    other, other_raw = doc, raw
    found = sources(doc, kind, wanted)
    if not found and donor is not None:
        other_raw = donor
        other = graft172.Doc(read_regions(donor)[SPEC].payload)
        found = sources(other, kind, wanted)
    demand(found, f'no part at hand holds a {kind} constraint on such elements to copy')
    source, home = found[0]
    chosen = sorted(other.below(source))
    there = other.links[home]['links'].get('SolveManager')
    # What the copied rows lead to: the elements of the same kinds in the target, its sketch and its solver.
    bound, free = {home: serial, there: solve}, list(elements)
    for s in other.serials(other.links[source]['links'].get('elts') or []):
        match = next(e for e in free if doc.objects[e]['kind'] == other.objects[s]['kind'])
        free.remove(match)
        bound[s] = match
    for s in chosen:
        for link in other.links[s]['links'].values():
            for t in other.serials(link):
                if t not in chosen and t not in bound:
                    demand(other is doc, f'the row to copy leads to {other.objects[t]["kind"]} of its own part')
                    bound[t] = t
    made, numbers, _ = graft172.append(raw, regions, doc, other, chosen, bound, {}, {home: serial, there: solve})
    new = [numbers[s] for s in chosen]
    if value is not None:
        doc = graft172.Doc(read_regions(made)[SPEC].payload)
        owned = [s for s in doc.serials(doc.links[numbers[source]]['links'].get('values') or [])]
        demand(len(owned) == 1, 'the copied dimension has no number to set')
        made = number(made, owned[0], value)
    out, _, cleared, stale = graft172.mark(made, set(new), never_built={serial})
    after = graft172.Doc(read_regions(bytes(out))[SPEC].payload)
    demand(sketch178.built_on(after, serial), 'nothing that is built takes this sketch as an input, so nothing would be built anew')
    report = dict(sketch=name, kind=kind, constraint=numbers[source], rows_added=len(new), value=value,
                  copied_from='this part' if other is doc else 'the other part', catia_tested=False)
    return bytes(out), report


def align(raw, name, donor=None):
    """Horizontal or vertical for every line of a sketch that lies that way and is not held so yet."""
    doc = graft172.Doc(read_regions(raw)[SPEC].payload)
    serial = find(doc, name)
    sketch = Sketch(doc, serial)
    held = {(kind_of(doc, c), s) for c, x in sketch.constraints.items() for s in x['names']}
    todo = []
    for s, line in sorted(sketch.lines.items()):
        for kind, off in (('horizontal', line['direction'][1]), ('vertical', line['direction'][0])):
            if abs(off) < CLOSE and (kind, s) not in held:
                todo.append((kind, s))
    demand(todo, 'no line lies horizontal or vertical without being held so')
    current = raw
    for kind, s in todo:
        current, _ = add(current, serial, kind, [s], donor)
    return current, dict(sketch=name, horizontal=sum(k == 'horizontal' for k, _ in todo), vertical=sum(k == 'vertical' for k, _ in todo),
                         catia_tested=False)


def check(raw, made, name, kind, elements, constraint):
    """Checks of an added constraint that read the result anew."""
    before, after = read_regions(raw), read_regions(made)
    a, b = graft172.Doc(before[SPEC].payload), graft172.Doc(after[SPEC].payload)
    serial = find(b, name)
    sketch = Sketch(b, serial)
    axes = axes_of(b, serial)
    letters = {'H': '2DAxis_HDirection', 'V': '2DAxis_VDirection', 'O': '2DAxis_Origin'}
    elements = [axes[letters[e]] if e in letters else e for e in elements]
    if kind in AXES:
        elements = elements[:1]+[axes[AXES[kind]]]
    checks = {}
    new = sorted(set(b.objects)-set(a.objects))
    checks['the_new_rows_are_the_constraint_and_what_it_owns'] = new == sorted(b.below(constraint)) and set(a.objects) <= set(b.objects)
    checks['it_is_of_the_kind_asked_for'] = kind_of(b, constraint) == kind
    link = b.links[constraint]['links']
    named = b.serials(link.get('elts') or [])
    checks['it_names_the_elements_asked_for'] = sorted(named) == sorted(elements) and b.serials(link.get('blocs') or []) == named
    # The father of a constraint is its sketch, or the element it measures.
    checks['it_belongs_to_the_sketch'] = link.get('father') in [serial]+named \
        and b.owner[constraint] in (serial, b.links[serial]['links'].get('SolveManager'))
    values = b.serials(link.get('values') or [])
    if kind in DIMENSIONS:
        wanted = value_of(b, sketch, kind, named)
        checks['its_value_is_what_the_geometry_measures'] = len(values) == 1 and values[0] in b.kids.get(constraint, ()) \
            and wanted is not None and abs((b.objects[values[0]].get('value') or 0)-wanted) < 1e-9
    else:
        checks['it_has_no_value'] = not values
    listed = lambda owner, field: set(b.serials(b.links[owner]['links'].get(field) or []))
    solve = b.links[serial]['links'].get('SolveManager')
    checks['the_lists_of_the_sketch_name_it'] = constraint in listed(solve, 'Constraints') and constraint in listed(serial, '_FtrList')
    idents = [o['ident'] for o in b.objects.values() if o['ident']]
    was = [o['ident'] for o in a.objects.values() if o['ident']]
    checks['new_identifiers_are_new'] = len(idents)-len(set(idents)) == len(was)-len(set(was))
    checks['every_other_stream_is_unchanged'] = all(
        after[i].payload == r.payload or (i == graft172.PRODUCT and sum(x != y for x, y in zip(after[i].payload, r.payload)) == 1)
        for i, r in before.items() if i != SPEC and r.kind == 2)
    geometry = lambda doc, sk: {s: sketch178.bloc(doc, s)[0] for s in list(sk.points)+list(sk.lines)+list(sk.circles)}
    checks['the_geometry_is_as_it_was'] = geometry(a, Sketch(a, find(a, name))) == geometry(b, sketch)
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
    checks['the_sketch_and_what_is_built_on_it_are_pending'] = pending(serial) and pending(b.part()) and bool(sketch178.built_on(b, serial))
    return dict(ok=all(checks.values()), checks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    a = sub.add_parser('measure', help='the dimensions of a part against their geometry')
    a.add_argument('part', type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(measure(read_regions(args.part.read_bytes())[SPEC].payload), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
