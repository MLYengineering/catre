"""H-191: sketch constraints as CATIA writes them, read, checked against the geometry, and counted.

    check FILE        every rule below on the sketches of one part, and the freedom that is left
    recipe KIND       the row of one kind, field by field, as CATIA writes it most often in R21
    measure           the census over the local corpus -> state/h191.json

A constraint is a row of kind ConstraintDYS. Its link `ftype` leads to a
description that holds the number of the kind, in two forms:

    52 bytes, R19 to R23      byte 30 is the number
    65 bytes, R23 to R34      byte 46 is the number plus 3, or the number in a second catalogue

Each number is confirmed by the sketch itself: the two lines of a parallel
constraint are parallel, and so on. The freedom of a sketch is the number of
its unknowns less the rank of the equations its constraints stand for. From
R29 on CATIA writes its own verdict, SolvingStatus: 3 or 4.

It reads only. Nothing here ran in CATIA.
"""
import argparse
from collections import Counter
import json
import math
from multiprocessing import Pool
from pathlib import Path
import struct

from tools import profile98, rows187

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h191.json'
CLOSE = 1e-3                    # mm, and sine of an angle: what counts as fitting
SHORT = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
# The start of a description names the catalogue its number counts in: length, start, place of the number, what is added.
FORMS = ((52, bytes.fromhex('e52e000000110309dc64110000011e35dc47a1'), 30, 0, 0),
         (65, bytes.fromhex('e53b000000110309dc64110000011e35dc47a1'), 46, 3, 0),
         (65, bytes.fromhex('e53b0000001103b97f457600001bb04eca68e1'), 46, 0, 0x100))     # R28 on, a catalogue of its own
KINDS = {0x20: 'fixed', 0x21: 'distance', 0x22: 'coincidence', 0x23: 'concentricity', 0x24: 'tangency', 0x25: 'length',
         0x26: 'angle', 0x28: 'parallel', 0x2a: 'perpendicular', 0x2c: 'radius', 0x2d: 'symmetry', 0x2e: 'equidistance',
         0x31: 'horizontal', 0x32: 'vertical', 0x33: 'midpoint', 0x34: 'second radius of an ellipse',
         0x35: 'first radius of an ellipse', 0x131: 'equality'}
NUMBER = {name: number for number, name in KINDS.items()}
VALUED = {'distance': 'Offset', 'length': 'Length', 'radius': 'Radius', 'angle': 'Angle',
          'second radius of an ellipse': 'Radius', 'first radius of an ellipse': 'Radius'}
AXES = ['2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection']
DRIVING, REFERENCE = 1, 2
FREE, FULL = 3, 4               # SolvingStatus


# --- the row CATIA writes ------------------------------------------------------------------------------------

def _f(name, marker, kind, empty=False, value=None, tag=''):
    return dict(name=name, marker=marker, type=kind, mode=4 if empty else 1 if value is not None else None, tag=tag, value=value)


def recipe(kind, role=DRIVING):
    """The row of a constraint in R21: fields in order, links in order, and the rows it owns."""
    valued, size = VALUED.get(kind), kind in ('radius',) or 'ellipse' in kind
    attributes = ['CstAttr_Dimension', 'CstAttr_DimensionAxis'] if size else \
        ['CstAttr_Orientation', 'CstAttr_Side'] if kind == 'angle' else []
    fields = [_f('_FtrList', 0xe0, 0x1a), _f('ftype', 0xc0, 0x17), _f('elts', 0xe0, 0x17), _f('mode', 0xd4, 0x17, True),
              _f('blocs', 0xe0, 0x17), _f('values', 0xe0 if role == REFERENCE else 0xf4, 0x17, not valued)]
    if valued:
        fields.append(_f('display_parameter_mode', 0xc0, 0x08, value=0))
    fields += [_f('father', 0xc0, 0x17), _f('Activity', 0xd4, 0x17, not valued)]
    fields += [_f(name, 0xd4, 0x17) for name in attributes]
    fields += [_f('mode_integer', 0xd4, 0x1c, value=role, tag='CstAttr_Mode'), _f('activity_boolean', 0xd4, 0x08, value=1)]
    fields += [_f(name, 0xd4, 0x07, True, tag='ANGLE') for name in ('pos_rotx', 'pos_roty', 'pos_rotz')]
    fields += [_f(name, 0xd4, 0x07, True, tag='LENGTH') for name in ('pos_x', 'pos_y', 'pos_z')]
    owned = attributes+([valued] if valued else [])
    links = (['_FtrList'] if owned else [])+['ftype', 'elts', 'blocs']+(['values'] if valued else [])+['father']+attributes
    return dict(kind=kind, number=NUMBER[kind], mode=role, fields=fields, links=links, owned=owned,
                father='the element it measures' if kind == 'length' or size else 'the sketch')


def shape(row, links):
    """What of a row can be compared with a recipe."""
    return ([(f['name'], f['marker'], f['type'], f['mode'], f['tag'], f['value'] if f['mode'] == 1 else None) for f in row],
            list(links))


def wanted(kind, role=DRIVING):
    r = recipe(kind, role)
    return shape(r['fields'], r['links'])


# --- reading -------------------------------------------------------------------------------------------------

def specification(raw):
    return next((e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont'), None)


def kind_number(description):
    """(number of the kind, form) of the description behind `ftype`, or (None, None)."""
    for size, start, at, more, book in FORMS:
        if len(description) == size and description.startswith(start):
            return description[at]-more+book, size
    return None, None


class Part:
    """The sketches of one specification: every row of a sketch or below one, with its numbers."""
    def __init__(self, spec):
        doc = rows187.Spec(spec)
        rows, self.unread = [], 0
        for i in range(len(doc.spans)):
            try:
                o, link, _, _ = doc.row(i)
            except (rows187.Stop, struct.error, IndexError, KeyError, ValueError):
                self.unread += 1
                continue
            if not o.get('opaque'):
                rows.append((o, link))
        self._take(doc.data, rows)

    @classmethod
    def of_rows(cls, doc, rows, unread=0):
        self = cls.__new__(cls)
        self.unread = unread
        self._take(doc.data, rows)
        return self

    def _take(self, b, rows):
        owner = {o['serial']: link['owner'] for o, link in rows}
        self.sketches = [o['serial'] for o, _ in rows if o['kind'] == 'PRTSketch']
        roots = set(self.sketches)
        self.rows, self.members = {}, {s: [] for s in self.sketches}
        real = lambda at: struct.unpack_from('<d', b, at+1)[0] if b[at] == 0xe6 else SHORT[b[at]]
        for o, link in rows:
            top, steps = o['serial'], 0
            while top is not None and top not in roots and steps < 16:
                top, steps = owner.get(top), steps+1
            if top not in roots and o['kind'] != 'ConstraintDYS':
                continue
            fields = []
            for f in o['fields']:
                value = f['value']
                if f['type'] == 7 and f['places'] and f['mode'] != 1:
                    value = [real(at) for at in f['places']]
                fields.append(dict(name=f['name'], marker=f['marker'], type=f['type'], mode=f['mode'], tag=f['tag'], value=value))
            value = o.get('value')
            if value is None and 'value_at' in o:
                value = SHORT.get(b[o['value_at']])
            row = dict(serial=o['serial'], kind=o['kind'], role=o['role'], flag=o['flag'], owner=link['owner'], fields=fields,
                       links=link['links'], value=value, sketch=top if top in roots else None)
            if 'ftype' in link['spans']:
                start, stop = link['spans']['ftype']
                row['number'], row['form'] = kind_number(b[start:stop])
                row['description_at'] = (start, stop)
            self.rows[o['serial']] = row
            if link['owner'] in roots:
                self.members[link['owner']].append(o['serial'])
        self.on, self.projected = {}, {}
        for s, row in self.rows.items():
            held = {n: self.links(s, n) for n in ('StartPoint', 'EndPoint', 'Center')}
            self.on[s] = [t for n in ('StartPoint', 'EndPoint') for t in held[n] if t in self.rows]
            home = self.rows.get(row['owner'])
            if home and 'mported3D' in row['kind']:
                self.projected.setdefault(home['owner'], set()).update(t for found in held.values() for t in found)

    def value(self, serial, name):
        return next((f['value'] for f in self.rows[serial]['fields'] if f['name'] == name), None)

    def marker(self, serial, name):
        return next((f['marker'] for f in self.rows[serial]['fields'] if f['name'] == name), None)

    def links(self, serial, name):
        found = self.rows[serial]['links'].get(name)
        found = found if isinstance(found, list) else [] if found is None else [found]
        return [t[0] if isinstance(t, tuple) else t for t in found]

    def constraints(self, sketch):
        return [s for s in self.members[sketch] if self.rows[s]['kind'] == 'ConstraintDYS']

    def element(self, serial):
        """('P', x, y), ('L', x, y, dx, dy, t0, t1), ('C', x, y, r), ('E', x, y, turn, r1, r2), or None."""
        row = self.rows.get(serial)
        if row is None:
            return None
        if row['kind'] in AXES:
            return [('P', 0., 0.), ('L', 0., 0., 1., 0.), ('L', 0., 0., 0., 1.)][AXES.index(row['kind'])]
        d = self.value(serial, 'DataBloc')
        if not isinstance(d, list):
            return None
        sort = {'2DPoint': 1, '2DCstPoint': 1, '2DLine': 2, '2DCircle': 20, '2DEllipse': 21}.get(row['kind'],
                                                                                              self.value(serial, 'DataType'))
        if (sort, len(d)) == (1, 2):
            return ('P', *d)
        if (sort, len(d)) == (2, 7):
            return ('L', *d[:6])
        if (sort, len(d)) == (20, 7):
            return ('C', d[0], d[1], d[3])
        if (sort, len(d)) == (21, 8):
            return ('E', *d[:5])
        return None

    def turn(self, serial):
        return (self.value(serial, 'DataBloc') or [0]*3)[2]


# --- geometry ------------------------------------------------------------------------------------------------

def _off(p, l):
    return (p[1]-l[1])*l[4]-(p[2]-l[2])*l[3]


def _cross(a, b):
    return a[3]*b[4]-a[4]*b[3]


def _dot(a, b):
    return a[3]*b[3]+a[4]*b[4]


def _gap(a, b):
    return math.hypot(a[1]-b[1], a[2]-b[2])


def _mirror(p, l):
    o = _off(p, l)
    return p[1]-2*o*l[4], p[2]+2*o*l[3]


def angle(first, second, orientation, side):
    """Degrees CATIA measures between two lines: counted against the clock, or with it on side 2, from the
    direction of the first to that of the second, which orientation 2 takes the other way."""
    a = math.degrees(math.atan2(_cross(first, second), _dot(first, second)))+(180 if orientation == 2 else 0)
    return (-a if side == 2 else a) % 360


def residuals(name, e, value=None, attributes=None):
    """By how much the elements miss what the constraint says, or None if this operand list is not covered."""
    s = ''.join(x[0] for x in e)
    flip = lambda first: e if s[0] == first else e[::-1]
    if name == 'fixed':
        return []
    if name == 'coincidence':
        if s == 'PP':
            return [e[0][1]-e[1][1], e[0][2]-e[1][2]]
        if s in ('PL', 'LP'):
            return [_off(*flip('P'))]
        if s in ('PC', 'CP'):
            p, c = flip('P')
            return [_gap(p, c)-c[3]]
        if s == 'LL':
            return [_cross(*e), _off(*e)]
        if s == 'CC':
            return [_gap(*e), e[0][3]-e[1][3]]
    if name == 'concentricity' and len(s) == 2 and 'L' not in s:
        return [_gap(*e)]
    if name == 'tangency':
        if s in ('CL', 'LC'):
            c, l = flip('C')
            return [abs(_off(c, l))-c[3]]
        if s == 'CC':
            return [min(abs(_gap(*e)-abs(e[0][3]-e[1][3])), abs(_gap(*e)-e[0][3]-e[1][3]))]
    if s == 'LL' and name in ('parallel', 'horizontal', 'vertical'):
        return [_cross(*e)]
    if s == 'LL' and name == 'perpendicular':
        return [_dot(*e)]
    if name == 'midpoint' and s in ('PL', 'LP'):
        p, l = flip('P')
        if len(l) > 5:
            t = (l[5]+l[6])/2
            return [p[1]-l[1]-t*l[3], p[2]-l[2]-t*l[4]]
    if name == 'symmetry' and len(s) == 3 and s[2] == 'L' and s[0] == s[1]:
        x, y = _mirror(e[0], e[2])
        if s[0] == 'P':
            return [x-e[1][1], y-e[1][2]]
        if s[0] == 'C':
            return [x-e[1][1], y-e[1][2], e[0][3]-e[1][3]]
        if s[0] == 'L':
            t, l = _dot(e[0], e[2]), e[2]
            image = ('L', x, y, 2*t*l[3]-e[0][3], 2*t*l[4]-e[0][4])
            return [_cross(image, e[1]), _off(image, e[1])]
    if name == 'equidistance':
        if s == 'LLP':
            return [abs(_off(e[2], e[0]))-abs(_off(e[2], e[1]))]
        if s == 'PPP':
            return [_gap(e[2], e[0])-_gap(e[2], e[1])]
    if name == 'equality':
        if s == 'CC':
            return [e[0][3]-e[1][3]]
        if s == 'LL' and min(map(len, e)) > 5:
            return [abs(e[0][6]-e[0][5])-abs(e[1][6]-e[1][5])]
    if value is None:
        return None
    if name == 'distance':
        if s == 'PP':
            return [_gap(*e)-abs(value)]
        if s in ('PL', 'LP'):
            return [abs(_off(*flip('P')))-abs(value)]
        if s == 'LL':
            return [_cross(*e), abs(_off(*e))-abs(value)]
        if s == 'PPL':
            a, b, l = e
            return [abs((a[1]-b[1])*l[3]+(a[2]-b[2])*l[4])-abs(value)]
        if len(s) == 2 and 'C' in s and 'E' not in s:
            c, x = flip('C')
            x0 = abs(_off(c, x)) if x[0] == 'L' else _gap(c, x)
            far = x[3] if x[0] == 'C' else 0
            return [min((abs(abs(x0+i*c[3]+j*far)-abs(value)) for i in (-1, 0, 1) for j in (-1, 0, 1)))]
    if name == 'length' and s[:1] == 'L' and len(e[0]) > 5:
        size = abs(e[0][6]-e[0][5])
        if s == 'L':
            return [size-abs(value)]
        if s == 'LL':
            return [abs(size*_dot(*e))-abs(value)]
    if name == 'radius' and s == 'C':
        return [e[0][3]-value]
    if 'ellipse' in name and s == 'E':
        return [e[0][4 if name.startswith('first') else 5]-value]
    if name == 'angle' and s == 'LL' and attributes:
        return [math.radians((angle(*e, *attributes)-value+180) % 360-180)]
    return None


def fit(part, serial):
    """The residuals of one constraint of a part, or None where an operand or a value is not read."""
    row = part.rows[serial]
    name = KINDS.get(row.get('number'))
    e = [part.element(t) for t in part.links(serial, 'elts')]
    if not name or not e or None in e:
        return None
    held = [part.rows[t]['value'] for t in part.links(serial, 'values') if t in part.rows]
    attributes = None
    if name == 'angle':
        attributes = [part.rows[t]['value'] for n in ('CstAttr_Orientation', 'CstAttr_Side') for t in part.links(serial, n)
                      if t in part.rows]
        attributes = attributes if len(attributes) == 2 else None
    return residuals(name, e, held[0] if held else None, attributes)


# --- freedom -------------------------------------------------------------------------------------------------

class NotRead(Exception):
    pass


def rank(rows, tolerance=1e-6):
    """Rank of sparse rows {column: number} by full reduction."""
    pivots = {}
    for row in rows:
        r = dict(row)
        for i in [i for i in r if i in pivots]:
            c = r.get(i, 0)
            for j, y in pivots[i].items():
                r[j] = r.get(j, 0)-c*y
            r[i] = 0
        r = {j: y for j, y in r.items() if abs(y) > 1e-11}
        if not r:
            continue
        i = max(r, key=lambda j: abs(r[j]))
        if abs(r[i]) < tolerance:
            continue
        r = {j: y/r[i] for j, y in r.items()}
        for p in pivots.values():
            c = p.pop(i, 0)
            if c:
                for j, y in r.items():
                    if j != i:
                        z = p.get(j, 0)-c*y
                        if abs(z) < 1e-11:
                            p.pop(j, None)
                        else:
                            p[j] = z
        pivots[i] = r
    return len(pivots)


def _o(p, l):
    return p[0]*math.sin(l[0])-p[1]*math.cos(l[0])-l[1]


def _g(p, q):
    return math.hypot(p[0]-q[0], p[1]-q[1])


def freedom(part, sketch, without=()):
    """(unknowns, equations, rank) of a sketch. Unknowns less rank is what can still move.

    A point has two unknowns, a line two, a circle three, an ellipse five. The axes and what is projected from
    3D are given, and so are the end points of a projected curve. An end point lies on its line, arc or ellipse,
    and the point a circle names as its centre is its centre. A reference dimension says nothing. Two curves
    that are tangent at a shared end meet there: that adds the direction at this point, which the distance to
    the line does not show in first order.
    """
    rows, E = part.rows, {}
    members = part.members[sketch]
    for s in members:
        kind = rows[s]['kind']
        if kind in ('2DPoint', '2DLine', '2DCircle', '2DEllipse', '2DCstPoint'):
            E[s] = part.element(s)
            if E[s] is None:
                raise NotRead('an element without numbers')
        elif kind.startswith('2D'):
            raise NotRead('an element of kind '+kind)
    given = {t for t in part.projected.get(sketch, ()) if t in E and E[t][0] == 'P'}
    size = max([1.]+[abs(x) for e in E.values() for x in e[1:3]])

    def plain(e):
        if e[0] == 'P':
            return [e[1]/size, e[2]/size]
        if e[0] == 'L':
            return [math.atan2(e[4], e[3]), (e[1]*e[4]-e[2]*e[3])/size]
        if e[0] == 'C':
            return [x/size for x in e[1:4]]
        return [e[1]/size, e[2]/size, e[3], e[4]/size, e[5]/size]

    at, X = {}, []
    for s, e in E.items():
        if s not in given:
            at[s] = range(len(X), len(X)+len(plain(e)))
            X += plain(e)

    def operand(t):
        e = E.get(t) or part.element(t)
        if e is None:
            raise NotRead('an operand without numbers')
        return e[0], at.get(t, ()), plain(e)

    top, lies = {}, {}

    def root(t):
        while t in top:
            t = top[t]
        return t

    def ends(t):
        found = [x for n in ('StartPoint', 'EndPoint') for x in part.links(t, n)[:1] if x in rows]
        return found if len(found) == 2 else None
    live = [s for s in members if rows[s]['kind'] == 'ConstraintDYS' and part.value(s, 'mode_integer') != REFERENCE
            and part.value(s, 'activity_boolean') != 0]
    for s in live:
        pair = part.links(s, 'elts')
        if rows[s].get('number') == 0x22 and len(pair) == 2:
            a, b = ((part.element(t) or '?')[0] for t in pair)
            if a == b == 'P':
                if root(pair[0]) != root(pair[1]):
                    top[root(pair[0])] = root(pair[1])
            elif 'P' in (a, b):
                p, c = pair if a == 'P' else pair[::-1]
                lies.setdefault(c, []).append(p)
    on = lambda c: part.on.get(c, [])+lies.get(c, [])

    equations = []
    say = lambda f, *o: equations.append((o, f))
    for s in E:
        kind = E[s][0]
        if kind == 'P':
            continue
        me = operand(s)
        for n in ('StartPoint', 'EndPoint'):
            for t in part.links(s, n):
                if t in rows:
                    say({'L': lambda p, l: [_o(p, l)], 'C': lambda p, c: [_g(p, c)-c[2]], 'E': _on_ellipse}[kind], operand(t), me)
        for t in part.links(s, 'Center'):
            if t in rows and 'centre' not in without:
                say(lambda p, c: [p[0]-c[0], p[1]-c[1]], operand(t), me)
    for s in live:
        name = KINDS.get(rows[s].get('number'))
        if name is None:
            raise NotRead('a constraint without its kind')
        if name in without:
            continue
        elts = part.links(s, 'elts')
        o = [operand(t) for t in elts]
        f, o = _equation(name, o, elts, ends, operand, at)
        say(f, *o)
        if name == 'tangency':
            shared = {root(t): t for t in on(elts[0])}
            for t in [shared[root(t)] for t in on(elts[1]) if root(t) in shared][:2]:
                kinds = o[0][0]+o[1][0]
                if kinds == 'CC':
                    say(lambda p, a, b: [(p[0]-a[0])*(p[1]-b[1])-(p[1]-a[1])*(p[0]-b[0])], operand(t), *o)
                elif kinds in ('CL', 'LC'):
                    say(lambda p, c, l: [(p[0]-c[0])*math.cos(l[0])+(p[1]-c[1])*math.sin(l[0])], operand(t),
                        *(o if kinds == 'CL' else o[::-1]))
    jacobian, step = [], 1e-6
    for o, f in equations:
        x = [list(q[2]) for q in o]
        found = {}
        for j, q in enumerate(o):
            for m, column in enumerate(q[1]):
                keep = x[j][m]
                x[j][m] = keep+step
                up = f(*x)
                x[j][m] = keep-step
                down = f(*x)
                x[j][m] = keep
                for i, (a, b) in enumerate(zip(up, down)):
                    if abs(a-b) > 2e-15:
                        row = found.setdefault(i, {})
                        row[column] = row.get(column, 0)+(a-b)/(2*step)
        jacobian += [r for r in found.values() if r]
    return len(X), len(jacobian), rank(jacobian)


def _on_ellipse(p, e):
    x, y = p[0]-e[0], p[1]-e[1]
    return [math.hypot((x*math.cos(e[2])+y*math.sin(e[2]))/e[3], (y*math.cos(e[2])-x*math.sin(e[2]))/e[4])-1]


def _along(a, b, l):
    return [(a[0]-b[0])*math.cos(l[0])+(a[1]-b[1])*math.sin(l[0])]


def _equation(name, o, elts, ends, operand, at):
    """The equations of one constraint, without its value: only how they change with the unknowns counts."""
    s = ''.join(q[0] for q in o)
    turned = lambda first: o if s[0] == first else o[::-1]
    sign = lambda x: 1 if x >= 0 else -1
    same_line = lambda a, b: [a[0]-b[0], a[1]-b[1]*math.cos(a[0]-b[0])]
    if name == 'fixed':
        return (lambda p: list(p)), o
    if name == 'coincidence' or name == 'distance':
        if s == 'PP':
            return (lambda p, q: [p[0]-q[0], p[1]-q[1]]) if name == 'coincidence' else (lambda p, q: [_g(p, q)]), o
        if s in ('PL', 'LP'):
            return (lambda p, l: [_o(p, l)]), turned('P')
        if s in ('PC', 'CP'):
            return (lambda p, c: [_g(p, c)-c[2]]), turned('P')
        if s == 'LL':
            return same_line, o                     # a distance of two lines keeps them parallel
        if s == 'CC':
            return (lambda a, b: [a[i]-b[i] for i in range(3)]) if name == 'coincidence' else (lambda a, b: [_g(a, b)]), o
        if s in ('CL', 'LC'):
            return (lambda c, l: [abs(_o(c, l))-c[2]]), turned('C')
        if s == 'PPL':
            return _along, o
    if name == 'concentricity' and len(s) == 2:
        return (lambda a, b: [a[0]-b[0], a[1]-b[1]]), o
    if name == 'tangency':
        if s in ('CL', 'LC'):
            return (lambda c, l: [abs(_o(c, l))-c[2]]), turned('C')
        if s == 'CC':
            a, b = o[0][2], o[1][2]
            inner, way = abs(_g(a, b)-abs(a[2]-b[2])) < abs(_g(a, b)-a[2]-b[2]), sign(a[2]-b[2])
            return (lambda a, b: [_g(a, b)-way*(a[2]-b[2])]) if inner else (lambda a, b: [_g(a, b)-a[2]-b[2]]), o
    if s == 'LL' and name in ('angle', 'parallel', 'perpendicular', 'horizontal', 'vertical'):
        return (lambda a, b: [a[0]-b[0]]), o
    if name == 'radius' and s == 'C':
        return (lambda c: [c[2]]), o
    if 'ellipse' in name and s == 'E':
        k = 3 if name.startswith('first') else 4
        return (lambda e: [e[k]]), o
    if name == 'length' and s[:1] == 'L' and ends(elts[0]):
        p = [operand(t) for t in ends(elts[0])]
        return ((lambda a, b: [_g(a, b)]), p) if s == 'L' else (_along, p+o[1:])
    if name == 'midpoint' and s in ('PL', 'LP'):
        p, line = turned('P')[0], elts[s.index('L')]
        if ends(line):
            return (lambda p, a, b: [p[j]-(a[j]+b[j])/2 for j in (0, 1)]), [p]+[operand(t) for t in ends(line)]
        if line not in at:
            return (lambda p: list(p)), [p]
    if name == 'symmetry' and len(s) == 3 and s[2] == 'L' and s[0] == s[1]:
        def image(p, l):
            w = _o(p, l)
            return p[0]-2*w*math.sin(l[0]), p[1]+2*w*math.cos(l[0])
        if s[0] == 'P':
            return (lambda a, b, l: [image(a, l)[i]-b[i] for i in (0, 1)]), o
        if s[0] == 'C':
            return (lambda a, b, l: [image(a, l)[i]-b[i] for i in (0, 1)]+[a[2]-b[2]]), o
        if s[0] == 'L':
            def lines(a, b, l):
                p = image((a[1]*math.sin(a[0]), -a[1]*math.cos(a[0])), l)
                return [2*l[0]-a[0]-b[0], _o(p, b)]
            return lines, o
    if name == 'equidistance':
        if s == 'LLP':
            u, v = sign(_o(o[2][2], o[0][2])), sign(_o(o[2][2], o[1][2]))
            return (lambda a, b, p: [u*_o(p, a)-v*_o(p, b)]), o
        if s == 'PPP':
            return (lambda a, b, p: [_g(a, p)-_g(b, p)]), o
    if name == 'equality':
        if s == 'CC':
            return (lambda a, b: [a[2]-b[2]]), o
        if s == 'LL' and all(ends(t) for t in elts):
            return (lambda a, b, c, d: [_g(a, b)-_g(c, d)]), [operand(t) for line in elts for t in ends(line)]
    raise NotRead(f'a {name} of {s}')


# --- the rules -----------------------------------------------------------------------------------------------

def judge(part):
    """Every rule on every sketch: (rule, True or False, serial)."""
    for sketch in part.sketches:
        solver = (part.links(sketch, 'SolveManager') or [None])[0]
        own = part.constraints(sketch)
        if solver in part.rows:
            listed = part.links(solver, 'Constraints')
            yield 'the solver lists the constraints of the sketch in the order of the sketch', \
                listed == [t for t in part.links(sketch, '_FtrList') if t in own], sketch
            yield 'the constraints stand in the order of their serials', listed == sorted(listed), sketch
            out = [part.rows[t]['kind'] if t in part.rows else None for t in part.links(solver, 'OutputGeoms')]
            yield 'the solver gives out origin, H and V first', out[:3] == AXES, sketch
        for c in own:
            row = part.rows[c]
            name, elts = KINDS.get(row.get('number')), part.links(c, 'elts')
            if name is None:
                continue
            if not row['flag'] & 4:
                missed = fit(part, c)
                if missed:
                    yield 'the geometry fits the constraint', max(map(abs, missed)) < CLOSE, c
            yield '`blocs` repeats `elts`', part.links(c, 'blocs') == elts, c
            measured = name == 'length' and len(elts) == 1 or name == 'radius' or 'ellipse' in name
            yield 'father: the measured element of a length or radius, else the sketch', \
                part.links(c, 'father') == (elts[:1] if measured else [sketch]), c
            if name in ('horizontal', 'vertical') and len(elts) == 2 and elts[1] in part.rows and elts[0] in part.rows:
                axis = AXES[1 if name == 'horizontal' else 2]
                kinds = [part.rows[t]['kind'] for t in elts]
                if axis in kinds:
                    yield 'horizontal and vertical name the line, then the axis', kinds[1] == axis, c
            if name not in VALUED:
                continue
            mode = part.value(c, 'mode_integer')
            held = [t for t in part.links(c, 'values') if t in part.rows]
            if mode in (DRIVING, REFERENCE) and held:
                computed = part.links(held[0], 'Valby') == [c]
                yield 'a reference dimension computes its value, a driving one does not', computed == (mode == REFERENCE), c
                yield 'the mark of `values`: E0 on a reference, F4 or E4 on a driving one', \
                    (part.marker(c, 'values') == 0xe0) == (mode == REFERENCE), c
            if name == 'radius' and held and mode is not None and not part.links(held[0], 'Valby'):
                shown = [part.rows[t]['value'] for t in part.links(c, 'CstAttr_Dimension') if t in part.rows]
                extra = part.marker(held[0], 'Range') is not None
                if shown:
                    yield 'a radius with CstAttr_Dimension 1 has Tolerance and Range, with 2 it has not', extra == (shown[0] == 1), c


def check(part):
    """{rule: [held, asked, serials that break it]}, and the freedom of each sketch."""
    rules = {}
    for rule, good, serial in judge(part):
        r = rules.setdefault(rule, [0, 0, []])
        r[0] += good
        r[1] += 1
        if not good:
            r[2].append(serial)
    left = {}
    for sketch in part.sketches:
        try:
            n, equations, r = freedom(part, sketch)
            left[sketch] = dict(unknowns=n, equations=equations, rank=r, free=n-r, solving_status=part.value(sketch, 'SolvingStatus'))
        except NotRead as why:
            left[sketch] = dict(not_read=str(why))
    return rules, left


# --- profiles ------------------------------------------------------------------------------------------------

def _tips(part, s):
    d = part.value(s, 'DataBloc')
    if part.rows[s]['kind'] == '2DLine':
        return [(d[0]+t*d[2], d[1]+t*d[3]) for t in d[4:6]]
    return [(d[0]+d[3]*math.cos(a+d[2]), d[1]+d[3]*math.sin(a+d[2])) for a in d[4:6]]


def profile(part, sketch):
    """'rectangle', 'slot', 'rounded rectangle', 'circle', or None: what the edges that are not construction form."""
    edges = []
    for s in part.members[sketch]:
        kind = part.rows[s]['kind']
        if kind in ('2DSplineCurve', '2DEllipse', '2DPolyline'):
            return None
        if kind in ('2DLine', '2DCircle'):
            if part.element(s) is None:
                return None
            if not (part.value(s, 'MngFlgs') or b'\0')[0] & 3:
                edges.append(s)
    lines = [part.element(s) for s in edges if part.rows[s]['kind'] == '2DLine']
    arcs = [part.value(s, 'DataBloc') for s in edges if part.rows[s]['kind'] == '2DCircle']
    if any(abs(abs(a[5]-a[4])-2*math.pi) < 1e-6 for a in arcs):
        return 'circle' if len(edges) == 1 else None
    tips = [_tips(part, s) for s in edges]
    near = lambda p, q: max(abs(p[0]-q[0]), abs(p[1]-q[1])) < 1e-4
    if any(sum(near(p, q) for j, t in enumerate(tips) for q in t if j != i) != 1 for i, pair in enumerate(tips) for p in pair):
        return None
    square = len(lines) == 4 and sum(abs(_dot(lines[0], l)) < 1e-6 for l in lines[1:]) == 2
    if len(lines) == 2 == len(arcs) and abs(_cross(*lines)) < 1e-6 and abs(arcs[0][3]-arcs[1][3]) < 1e-6:
        return 'slot'
    return {0: 'rectangle', 4: 'rounded rectangle'}.get(len(arcs)) if square else None


NAMES = {'2DAxis_Origin': 'origin', '2DAxis_HDirection': 'H', '2DAxis_VDirection': 'V', '2DPoint': 'point', '2DLine': 'line',
         '2DCircle': 'circle', '2DEllipse': 'ellipse', '2DCstPoint': 'point of a spline', 'R7Imported3DGeometry': 'projected',
         'Imported3DGeometry': 'projected'}


def operands(part, c):
    return ', '.join(NAMES.get(part.rows[t]['kind'], 'other') if t in part.rows else 'not read' for t in part.links(c, 'elts'))


def holds(part, sketch):
    """What constrains a sketch, as sorted text: two sketches with the same text are dimensioned alike."""
    found = Counter()
    for c in part.constraints(sketch):
        name = KINDS.get(part.rows[c].get('number'), 'unknown')
        found[f'{name} ({operands(part, c)})'+(' reference' if part.value(c, 'mode_integer') == REFERENCE else '')] += 1
    centre = [NAMES.get(part.rows[t]['kind'], 'other') for s in part.members[sketch] if part.rows[s]['kind'] == '2DCircle'
              for t in part.links(s, 'Center') if t in part.rows]
    if profile(part, sketch) == 'circle' and centre:
        found[f'centre named: {centre[0]}'] += 1
    return ', '.join((f'{n} x ' if n > 1 else '')+t for t, n in sorted(found.items()))


# --- the census ----------------------------------------------------------------------------------------------

def _traits(part, sketch):
    """Everything short a sketch and its rows say, to look for a mark: field, state and small value of each."""
    out = set()
    rows = [('sketch', sketch)]+[(n, t) for n in ('SolveManager', 'AbsoluteAxis') for t in part.links(sketch, n)]
    for tag, s in rows+[(part.rows[s]['kind'], s) for s in part.members[sketch]]:
        row = part.rows.get(s)
        if row is None or tag.startswith('Feature'):
            continue
        out.add((tag, 'flag', row['flag']))
        for f in row['fields']:
            out |= {(tag, f['name'], 'there'), (tag, f['name'], 'mark', f['marker'], f['mode'])}
            if isinstance(f['value'], int) and f['name'] not in ('LastReportName', 'Version') or isinstance(f['value'], bytes) and len(f['value']) < 20:
                out.add((tag, f['name'], str(f['value'])))
    return out


def _count(key, chosen=False):
    """[(table, entry, ...)] of one part of the corpus, each to be counted once per row."""
    from tools import corpus187
    try:
        doc, rows, bad = corpus187.rows(key)
    except (rows187.Stop, struct.error, IndexError, KeyError, ValueError):
        return key, None, {}, []
    part, out = Part.of_rows(doc, rows, bad), Counter()
    orders, marks = {}, []
    for c, row in part.rows.items():
        if row['kind'] != 'ConstraintDYS':
            continue
        name = KINDS.get(row.get('number'))
        if 'description_at' not in row:
            out['form', 'no description'] += 1
            continue
        start, stop = row['description_at']
        out['form', f'{stop-start} bytes'] += 1
        out['catalogue', doc.data[stop-5:stop-1].hex()] += 1
        if name is None:
            out['form', 'number not known'] += 1
            continue
        out['kind', name] += 1
        out['operands', name, operands(part, c)] += 1
        missed = fit(part, c)
        state = 'stale' if row['flag'] & 4 else 'current'
        if missed is None:
            out['geometry', name, 'not covered'] += 1
        elif missed:
            out['geometry', name, state+(' fits' if max(map(abs, missed)) < CLOSE else ' off')] += 1
        mode = part.value(c, 'mode_integer')
        out['mode', {1: 'driving', 2: 'reference', None: 'as parameters, the older form'}.get(mode, 'other')] += 1
        if mode == DRIVING or mode == REFERENCE:
            group = ('valued' if name in VALUED else 'plain') if name not in ('radius', 'angle') else name
            have, want = shape(row['fields'], row['links']), orders.setdefault((name, mode), wanted(name, mode))
            out['row', group, 'rows'] += 1
            out['row', group, 'the recipe, field for field in order'] += have[0] == want[0]
            out['row', group, 'the fields of the recipe and no other, any order'] += sorted(f[0] for f in have[0]) == sorted(f[0] for f in want[0])
            out['row', group, 'the links of the recipe in order'] += have[1] == want[1]
        if name in VALUED and mode == DRIVING:
            by = [part.links(t, 'Valby') for t in part.links(c, 'values') if t in part.rows]
            out['driving value', 'from a relation' if by and by[0] else 'its own'] += 1
        if name == 'distance':
            named = operands(part, c).split(', ')
            if len(named) == 2 and named[0] not in ('H', 'V') and named[1] in ('H', 'V') or named[0] in ('H', 'V'):
                out['distance to an axis', *(('the axis second', named[0]) if named[1] in ('H', 'V') else ('the axis first', named[-1]))] += 1
        if name == 'distance' or name == 'tangency':
            e = [part.element(t) for t in part.links(c, 'elts')]
            pair = ''.join(x[0] for x in e if x)
            if name == 'distance' and pair == 'LL' == ''.join('L' for _ in e):
                out['two lines at a distance', 'parallel' if abs(_cross(*e)) < 1e-6 else 'not parallel'] += 1
            if name == 'tangency' and pair in ('CL', 'LC') and len(e) == 2:
                i = pair.index('C')
                own = [part.rows[t]['value'] for t in part.links(c, f'CstAttr_Crv{i+1}Param') if t in part.rows]
                if own and own[0] is not None:
                    w, l, o = own[0]+part.turn(part.links(c, 'elts')[i]), e[1-i], e[i]
                    away = _off(('P', o[1]+o[3]*math.cos(w), o[2]+o[3]*math.sin(w)), l)
                    out['tangency with a contact angle', 'the angle is where they touch' if abs(away) < CLOSE else 'it is not'] += 1
                else:
                    out['tangency with a contact angle', 'none given'] += 1
        if name == 'angle' and missed and state == 'current':
            e = [part.element(t) for t in part.links(c, 'elts')]
            value = part.rows[part.links(c, 'values')[0]]['value']
            out['angle', 'fits with its orientation and side'] += max(map(abs, missed)) < CLOSE
            out['angle', 'fits if both are left aside'] += abs((angle(*e, 0, 0)-value+180) % 360-180) < CLOSE
        if name == 'radius':
            t = [x for x in part.links(c, 'elts') if x in part.rows]
            d = part.value(t[0], 'DataBloc') if t else None
            shown = [part.rows[x]['value'] for x in part.links(c, 'CstAttr_Dimension') if x in part.rows]
            if d and len(d) == 7 and shown:
                out['radius shown as', 'full circle' if abs(abs(d[5]-d[4])-2*math.pi) < 1e-6 else 'arc', str(shown[0])] += 1
    for rule, good, _ in judge(part):
        out['rule', rule, 'held' if good else 'broken'] += 1
    for sketch in part.sketches:
        status = part.value(sketch, 'SolvingStatus')
        text = {FREE: '3', FULL: '4', None: 'none'}.get(status, 'other')
        out['sketch', 'constrained' if part.constraints(sketch) else 'without constraints'] += 1
        if sum(part.rows[s]['kind'] in ('2DPoint', '2DLine', '2DCircle') for s in part.members[sketch]) > 300:
            out['freedom', text, 'too large'] += 1
            continue
        try:
            n, _, r = freedom(part, sketch)
        except NotRead:
            out['freedom', text, 'not read'] += 1
            continue
        out['freedom', text, 'none left' if n == r else 'some left'] += 1
        named = list(dict.fromkeys(t for c in part.constraints(sketch) for t in part.links(c, 'elts')))
        if part.links(sketch, 'bloc_children'):
            out['bloc_children', 'in the order the constraints name them' if part.links(sketch, 'bloc_children') == named else 'otherwise'] += 1
        if chosen and status is None and named:
            marks.append((n == r, _traits(part, sketch)))
        refs = [c for c in part.constraints(sketch) if part.value(c, 'mode_integer') == REFERENCE]
        if refs:
            out['a sketch with a reference dimension', 'none left' if n == r else 'some left'] += 1
        for what in ('centre', 'distance', 'coincidence', 'radius', 'tangency', 'horizontal', 'vertical', 'symmetry', 'midpoint',
                     'concentricity', 'length', 'angle', 'perpendicular', 'equidistance', 'equality', 'fixed') if status == FULL and n == r else ():
            m, _, q = freedom(part, sketch, (what,))
            out['needed', what] += m != q
        what = profile(part, sketch)
        if what:
            out['profile', what, 'none left' if n == r else 'some left'] += 1
            kinds = {KINDS.get(part.rows[c].get('number')) for c in part.constraints(sketch)}
            for name in kinds if n == r else ():
                out['a full profile uses', what, str(name)] += 1
            out['held by', what, holds(part, sketch)+(' | none left' if n == r else f' | {n-r} left')] += 1
    return key, out, _lists(part), marks


def _lists(part):
    """{sketch: (its constraints as the solver lists them, its bloc_children)}"""
    out = {}
    for s in part.sketches:
        solver = (part.links(s, 'SolveManager') or [None])[0]
        out[s] = part.links(solver, 'Constraints') if solver in part.rows else [], part.links(s, 'bloc_children')
    return out


def grown(before, after):
    """What happened to a list between two saves: (the rest keeps its order, what is new stands at the end)."""
    stay = [t for t in before if t in after]
    return [t for t in after if t in before] == stay, after[:len(stay)] == stay


def measure(processes=2):
    from tools import corpus187
    held = {k: r for k, r in corpus187.parts().items() if int(r['release'][1:]) >= 19}
    table = {}
    per_release = {}
    newest = {}                     # one save per design, the largest, for what a sketch holds
    for k, r in held.items():
        d = r['design_number']
        if d not in newest or (r['bytes'], k) > (held[newest[d]]['bytes'], newest[d]):
            newest[d] = k
    one = set(newest.values())
    with Pool(processes) as pool:
        got = pool.starmap(_count, [(k, k in one) for k in sorted(held)], chunksize=16)
    lists = {key: l for key, _, l, _ in got}
    size, traits = Counter(), {True: Counter(), False: Counter()}
    for *_, marks in got:
        for full, found in marks:
            size[full] += 1
            traits[full].update(found)
    apart = sorted(((abs(traits[True][t]/size[True]-traits[False][t]/size[False]), str(t), traits[True][t], traits[False][t])
                    for t in set(traits[True]) | set(traits[False])), reverse=True)[:3]
    for key, found, _, _ in got:
        if found is None:
            continue
        r = held[key]
        for entry, n in found.items():
            if not n or (entry[0] in ('profile', 'held by', 'a full profile uses', 'bloc_children') and key not in one):
                continue
            for where, name in ((table, entry), (per_release, (r['release'],)+entry)):
                if where is per_release and entry[0] not in ('kind', 'form', 'catalogue'):
                    continue
                t = where.setdefault(name, [0, set(), set(), [0, 0]])
                t[0] += n
                t[1].add(r['design_number'])
                t[2].add(r['producer'])
                t[3][r['producer'] % 2] += n
    row = lambda t: dict(rows=t[0], designs=len(t[1]), producers=len(t[2]))
    pick = lambda *head: {k[len(head):]: t for k, t in table.items() if k[:len(head)] == head}
    tell = lambda d, most=None, least=0: {' | '.join(k): row(t) for k, t in sorted(d.items(), key=lambda kv: -kv[1][0])[:most]
                                          if len(t[2]) >= least}
    rules = {}
    for (rule, state), t in pick('rule').items():
        rules.setdefault(rule, {})[state] = dict(row(t), even_producers=t[3][0], odd_producers=t[3][1])
    kinds = {}
    for (name,), t in sorted(pick('kind').items(), key=lambda kv: -kv[1][0]):
        geometry = {k[0]: v[0] for k, v in pick('geometry', name).items()}
        kinds[name] = dict(row(t), number=f'{NUMBER[name] & 0xff:02x}', geometry=geometry,
                           operands={k: v['rows'] for k, v in tell(pick('operands', name), 6, 3).items()})
    forms = {}
    for (release, what, name), t in per_release.items():
        if what in ('form', 'catalogue'):
            forms.setdefault(release, {}).setdefault(what, {})[name] = t[0]
    saves = {}
    for a, b in corpus187.pairs():
        for s in set(lists.get(a) or ()) & set(lists.get(b) or ()):
            for what, x, y in zip(('Constraints', 'bloc_children'), lists[a][s], lists[b][s]):
                if x != y:
                    order, end = grown(x, y)
                    for name, good in (('changed', True), ('the entries that stay keep their order', order), ('new ones stand at the end', end)):
                        t = saves.setdefault((what, name), [0, set(), set()])
                        t[0] += good
                        if good:
                            t[1].add(held[a]['design_number'])
                            t[2].add(held[a]['producer'])
    return dict(
        schema='catre.constraints/1', hypothesis='H-191', status='candidate', catia_tested=False,
        note='Counts over public parts that CATIA wrote. Producers and designs are numbers. Nothing here ran in CATIA.',
        parts=len(held), parts_read=sum(g[1] is not None for g in got),
        description=dict(forms=tell(pick('form')), per_release=dict(sorted(forms.items()))),
        kinds=kinds, mode=tell(pick('mode')), driving_value=tell(pick('driving value')), rows=tell(pick('row')), rules=rules,
        radius_shown_as=tell(pick('radius shown as')), sketches=tell(pick('sketch')), freedom=tell(pick('freedom')),
        needed=tell(pick('needed')), references=tell(pick('a sketch with a reference dimension')),
        angle=tell(pick('angle')), distance_to_an_axis=tell(pick('distance to an axis')), between_two_saves=tell(saves),
        two_lines_at_a_distance=tell(pick('two lines at a distance')), contact_of_a_tangency=tell(pick('tangency with a contact angle')),
        bloc_children=tell(pick('bloc_children')), full_profiles_use=tell(pick('a full profile uses')),
        a_mark_before_R29=dict(full_sketches=size[True], free_sketches=size[False], best_to_tell_them_apart=[
            dict(trait=t, in_full=a, in_free=b, apart=round(d, 3)) for d, t, a, b in apart]), profiles=tell(pick('profile')),
        held_by={p: tell(pick('held by', p), 10, 3) for p in ('rectangle', 'circle', 'slot', 'rounded rectangle')})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check').add_argument('file')
    one = commands.add_parser('recipe')
    one.add_argument('kind', choices=sorted(NUMBER))
    one.add_argument('--reference', action='store_true')
    commands.add_parser('measure').add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'check':
        rules, left = check(Part(specification(Path(args.file).read_bytes())))
        for rule, (good, asked, bad) in rules.items():
            print(f'{good}/{asked}', rule, *(['broken by', bad[:12]] if bad else []))
        for sketch, found in left.items():
            print('sketch', sketch, found)
    elif args.command == 'recipe':
        r = recipe(args.kind, REFERENCE if args.reference else DRIVING)
        print(f"kind {r['number'] & 0xff:02x} {r['kind']}, father: {r['father']}, owns: {r['owned'] or 'nothing'}")
        for f in r['fields']:
            state = 'E9 %02X' % f['mode'] if f['mode'] is not None else 'E8'
            print(f"  {f['name']:24} {state:6} marker {f['marker']:02X} type {f['type']:02X} tag {f['tag'] or '-':13}", '' if f['value'] is None else f['value'])
        print('links:', ' '.join(r['links']))
    else:
        found = measure()
        text = json.dumps(found, indent=1, ensure_ascii=False)+'\n'
        if args.write:
            RECORD.write_text(text, encoding='utf8')
        print(text if not args.write else 'written')


if __name__ == '__main__':
    main()
