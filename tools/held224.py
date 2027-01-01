"""H-224: the constraints of a sketch, written one by one.

The generators give each sketch constraints of their own. An operation with `ties` gets those and no others, so that a sketch is as
free or as fixed in CATIA as it was drawn. `aids` are elements that no outline takes: construction lines, points and circles.

    ties    [kind, element, ..., value]      the value for a kind that has one
    aids    ['line', x, y, x, y], ['point', x, y] or ['circle', x, y, radius]

An element is 'O', 'H' or 'V', an edge `e2`, a corner `p2` or the centre of an arc or circle `c2` of the outline, `1e2` the same of
the first outline inside it, or `a0` of the aids, whose points are `a0p`, `a0q` and `a0c`.

What a row holds is H-191: its fields in order, the rows it owns, its father, and the order of the lists that name it. 155,951 of
155,973 public constraints fit that reading. Constraints that say the same twice are refused by CATIA, so the program leaves those
out before they come here. No CATIA has solved a sketch made this way.
"""
from copy import deepcopy
from math import hypot
import re

from tools.native212 import LINK, LIST, SYNCED, demand

NEAR = 1e-4                     # mm, where an element is looked for
FITS = 1e-3                     # what a constraint may miss, as in H-191
RECORD = '110309dc64110000011e35dc47a10000000107000000050009{:02x}000000000c000000000000000000000400000000'
DRAWN = {k: f'110309dc6411000000eb35dc4800000000010700000005000{n}000000000c00000000000000000000041b883d3c' for k, n in (('2DPoint', '90c'), ('2DLine', '90d'), ('2DCircle', '90e'))}
ATTRIBUTES = {'CstAttr_Dimension': 0x3b, 'CstAttr_DimensionAxis': 0x3c, 'CstAttr_Orientation': 0x38, 'CstAttr_Side': 0x37}
#           its name in H-191, what it takes
KINDS = dict(
    coincident=('coincidence', 'PP PL PC'), concentric=('concentricity', 'PC CC'), tangent=('tangency', 'CL LC CC'), parallel=('parallel', 'LL'),
    perpendicular=('perpendicular', 'LL'), horizontal=('horizontal', 'L'), vertical=('vertical', 'L'), midpoint=('midpoint', 'PL'),
    symmetric=('symmetry', 'PPL LLL CCL'), equidistant=('equidistance', 'LLP PPP'), fix=('fixed', 'P L C'), length=('length', 'L'),
    distance=('distance', 'PP PL LP LL CC CL LC CP PC PPL'), radius=('radius', 'C'), diameter=('radius', 'C'), angle=('angle', 'LL'))
VALUED = ('length', 'distance', 'radius', 'diameter', 'angle')
NAMES = re.compile(r'(?:(\d*)([epc])|a)(\d+)([pqc]?)$')


def checked(op, new, name):
    """`ties` and `aids` of an operation in their plain form. `new` is the operation with its outlines as they are written."""
    from catre import studio
    say, number = studio.demand, lambda v: studio._number(v, f'{name}, a constraint')
    aids, rings = [], [new['profile'], *new.get('inner', [])]
    was = [op['profile'], *(op.get('inner') or [])]
    demand(len(was) == len(rings), f'{name}: an outline is gone')

    def there(ref):
        """The same element in an outline that runs the other way now."""
        m = NAMES.match(ref) if type(ref) is str else None
        if not m or not m[2] or int(m[1] or 0) >= len(rings) or 'points' not in rings[int(m[1] or 0)]:
            return ref
        a, b = (p[int(m[1] or 0)]['points'] for p in (was, rings))
        n, i = len(b), int(m[3])
        say(len(a) == n and i < n, f'{name}: a constraint names an element that is not there')
        if hypot(a[1][0]-b[1][0], a[1][1]-b[1][1]) < NEAR and (n > 2 or was[int(m[1] or 0)]['edges'][0][0] == rings[int(m[1] or 0)]['edges'][0][0]):
            return ref
        return f'{m[1]}{m[2]}{-i % n if m[2] == "p" else n-1-i}'
    for a in op.get('aids') or ():
        kind, *v = a
        say(kind in ('line', 'point', 'circle') and len(v) == dict(line=4, point=2, circle=3)[kind], f'{name}: {kind!r} is no help line, point or circle')
        aids.append([kind, *map(number, v)])
        say(kind != 'line' or hypot(v[2]-v[0], v[3]-v[1]) > NEAR, f'{name}: a help line without length')
    out = []
    for kind, *refs in op.get('ties') or ():
        say(kind in KINDS, f'{name}: {kind!r} is no constraint that is written')
        value = [number(refs.pop())] if kind in VALUED and refs else []
        refs = [there(r) for r in refs]
        say(not value or value[0] > 0, f'{name}: a dimension is above zero')
        sorts = ''.join(_sort(r, rings, aids, name) for r in refs)
        say(sorts in KINDS[kind][1].split() and len(set(refs)) == len(refs), f'{name}: {kind} does not take these elements')
        say(sorts != 'PPL' or kind != 'distance' or refs[2] in ('H', 'V'), f'{name}: a distance is measured along an axis of the sketch')
        out.append([kind, *refs, *value])
    return dict(ties=out, **({'aids': aids} if aids else {}))


def _sort(ref, rings, aids, name):
    """P, L or C for an element. One that is not there is refused."""
    from catre import studio
    if ref in ('O', 'H', 'V'):
        return 'P' if ref == 'O' else 'L'
    m = NAMES.match(ref) if type(ref) is str else None
    studio.demand(m, f'{name}: a constraint names an element that is not there')
    ring, what, i, end = m.groups()
    i = int(i)
    if what is None:
        kind = aids[i][0] if i < len(aids) else None
        good = {'': 'PLC'[('point', 'line', 'circle').index(kind)] if kind else None, 'p': 'P' if kind == 'line' else None, 'q': 'P' if kind == 'line' else None, 'c': 'P' if kind == 'circle' else None}[end]
    else:
        p = rings[int(ring or 0)] if int(ring or 0) < len(rings) else {}
        edge = ['circle'] if 'circle' in p else p['edges'][i] if i < len(p.get('edges', ())) else None
        good = None if end or edge is None or 'circle' in p and i else dict(e={'line': 'L', 'arc': 'C', 'circle': 'C'}.get(edge[0]), p=None if 'circle' in p else 'P', c='P' if edge[0] in ('arc', 'circle') else None)[what]
    studio.demand(good, f'{name}: a constraint names an element that is not there')
    return good


def add(rows, ops):
    """The constraints of every operation that says which it has."""
    for op in ops:
        if 'ties' in op:
            _sketch(rows, rows.link(rows.link(rows.find(op['name']), 'Profile'), 'ProfileList')[0], op)


def _pattern():
    """A row with a value and one without, of a part whose like CATIA has opened."""
    from catre import studio
    from tools import native212
    key = 'rows of constraints'
    if key not in studio._CACHE:
        rows = native212.Rows(studio._donor('window'))
        mine = [o for o in rows.rows.values() if o['kind'] == 'ConstraintDYS']
        studio._CACHE[key] = {bool(rows.link(o['serial'], 'values')): deepcopy(o) for o in mine}
    return studio._CACHE[key]


def _sketch(rows, sketch, op):
    from tools import native212
    from tools.constraints191 import NUMBER, angle
    name, kept = op['name'], _corners(rows, sketch)
    native212.data()['types'].update(DRAWN)
    native212.data()['types'].update({k: RECORD.format(n) for k, n in ATTRIBUTES.items()}, ConstraintDYS=RECORD.format(0x1e)[:-8]+'d3a00e39')
    for s in [s for s, o in rows.rows.items() if o['kind'] == 'ConstraintDYS' and o['link']['owner'] == sketch and s not in kept]:
        rows.drop(s)
    found = _elements(rows, sketch, op)
    _listed(rows, sketch)
    for n, (kind, *refs) in enumerate(op['ties']):
        value = refs.pop() if kind in VALUED else None
        refs += {'horizontal': ['H'], 'vertical': ['V']}.get(kind, [])
        on = [found(r) for r in refs]
        called, owned, drawn = KINDS[kind][0], [], [_numbers(rows, s) for s in on]
        if called == 'radius':
            owned = [('CstAttr_Dimension', 1 if kind == 'diameter' else 2), ('CstAttr_DimensionAxis', 0)]
            value = value/2 if kind == 'diameter' else value
        if kind == 'angle':
            ways = [(o, s) for s in (1, 2) for o in (1, 2) if abs((angle(*drawn, o, s)-value+180) % 360-180) < 0.1]
            demand(ways, f'{name}: an angle is not what its lines are at')
            owned = [('CstAttr_Orientation', ways[0][0]), ('CstAttr_Side', ways[0][1])]
        _true(called, drawn, value, [v for _, v in owned], name)
        made = _row(rows, sketch, NUMBER[called], called, on, value, owned)
        if value is not None:                       # for a formula that drives it, see tools.params224
            rows.tied = {**getattr(rows, 'tied', {}), (name, n): rows.link(made, 'values')[0]}
    _listed(rows, sketch)


def _true(called, drawn, value, attributes, name):
    """What is written fits the drawing, by the reader of H-191, which shares nothing with this."""
    from tools.constraints191 import residuals
    miss = residuals(called, drawn, value, attributes if called == 'angle' else None)
    demand(miss is not None and all(abs(m) < FITS for m in miss), f'{name}: a constraint ({called}) does not fit what is drawn')


def _numbers(rows, s):
    from tools.constraints191 import AXES
    kind = rows.kind(s)
    if kind in AXES:
        return [('P', 0., 0.), ('L', 0., 0., 1., 0.), ('L', 0., 0., 0., 1.)][AXES.index(kind)]
    v = rows.field(s, 'DataBloc')['value']
    return ('P', *v) if kind == '2DPoint' else ('L', *v[:6]) if kind == '2DLine' else ('C', v[0], v[1], v[3])


def _corners(rows, sketch):
    """Ties of two points that lie on one another. Without them the outline would come apart, and no plan names them."""
    from tools.constraints191 import NUMBER
    out = []
    for s, o in rows.rows.items():
        if o['kind'] == 'ConstraintDYS' and o['link']['owner'] == sketch:
            on = rows.link(s, 'elts')
            number = int(dict(o['link']['links'])['ftype']['described'][50:52], 16)
            if number == NUMBER['coincidence'] and len(on) == 2 and all(rows.kind(t) == '2DPoint' for t in on):
                out.append(s)
    return out


def _elements(rows, sketch, op):
    """ref -> the serial of its row. The aids are drawn here."""
    from tools import sketch197
    rings, aids = [op['profile'], *op.get('inner', [])], op.get('aids', [])
    mine = lambda kind: [s for s, o in rows.rows.items() if o['kind'] == kind and o['link'].get('owner') == sketch]
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < NEAR
    axes = {rows.kind(s): s for s, o in rows.rows.items() if o['kind'].startswith('2DAxis_') and rows.rows[o['link']['owner']]['link'].get('owner') == sketch}
    place = rows.rows[mine('2DPoint')[0]]['link'].get('position') if mine('2DPoint') else 2
    spot = lambda s: rows.field(s, 'DataBloc')['value'] if rows.kind(s) == '2DPoint' else [0.0, 0.0]
    made = {}

    def drawn(kind, role, links, numbers):
        s = rows.add(kind, sketch, role, position=place)
        if kind != '2DPoint':
            rows.put(s, '_FtrList', LIST, 0xe0, '', 'empty E8', None)
        for n, t in links:
            rows.put(s, n, LINK, 0xc0, '', 'link E8', ('to', t))
        if kind != '2DPoint':
            rows.put(s, 'MngFlgs', 10, 0xe0, '', 'value E8', dict(hex=f'{sketch197.CONSTRUCTION:02x}'))
        rows.put(s, 'DataBloc', 7, 0xe4, '', 'value E8', [float(v) for v in numbers])
        return s

    def point(q):
        if near(q, (0, 0)):
            return axes['2DAxis_Origin']
        return next((s for s in mine('2DPoint') if near(spot(s), q)), None) or drawn('2DPoint', 'Point', [], q)
    for i, (kind, *v) in enumerate(aids):
        if kind == 'point':
            made[f'a{i}'] = point(v)
        elif kind == 'line':
            (a, b), l = (v[:2], v[2:]), hypot(v[2]-v[0], v[3]-v[1])
            d = [(b[k]-a[k])/l for k in (0, 1)]
            p, q, t = point(a), point(b), a[0]*d[0]+a[1]*d[1]
            # The point of a line that is nearest to the origin, and its ends from there, as in every public row.
            made.update({f'a{i}p': p, f'a{i}q': q, f'a{i}': drawn('2DLine', 'Line', [('StartPoint', p), ('EndPoint', q)], [a[0]-t*d[0], a[1]-t*d[1], *d, t, t+l, 1])})
        else:
            c = point(v[:2])
            made.update({f'a{i}c': c, f'a{i}': drawn('2DCircle', 'Circle', [('Center', c)], [*v[:2], 0, v[2], 0, 6.283185307179586, 1])})

    def one(ref):
        if ref in ('O', 'H', 'V'):
            return axes[dict(O='2DAxis_Origin', H='2DAxis_HDirection', V='2DAxis_VDirection')[ref]]
        if ref in made:
            return made[ref]
        ring, what, i, _ = NAMES.match(ref).groups()
        p, i = rings[int(ring or 0)], int(i)
        if 'circle' in p:
            x, y, r = p['circle']
            hit = [s for s in mine('2DCircle') for v in [rows.field(s, 'DataBloc')['value']] if near(v, (x, y)) and abs(v[3]-r) < NEAR and sketch197.whole(v)]
        else:
            a, b = p['points'][i], p['points'][(i+1) % len(p['points'])]
            if what == 'p':
                hit = [s for s in mine('2DPoint') if near(spot(s), a)][:1] or [axes['2DAxis_Origin']]*near(a, (0, 0))
                demand(hit, f'{op["name"]}: a corner is not found again')
                return hit[0]
            line = p['edges'][i][0] == 'line'
            ends = lambda s: [sketch197.place('line' if line else 'circle', v, v[k]) for v in [rows.field(s, 'DataBloc')['value']] for k in (4, 5)]
            hit = [s for s in mine('2DLine' if line else '2DCircle') if s not in made.values() for u, w in [ends(s)] if near(u, a) and near(w, b) or near(u, b) and near(w, a)]
            if not line and len(hit) > 1:
                from catre import studio
                hit = [s for s in hit if near(rows.field(s, 'DataBloc')['value'], studio.arc(a, p['edges'][i][1:], b)[:2])]
        demand(len(hit) == 1, f'{op["name"]}: {len(hit)} rows are one of its edges')
        if what == 'e':
            return hit[0]
        held = rows.link(hit[0], 'Center')
        demand(held is not None, f'{op["name"]}: an arc names no centre')
        return held
    return one


def _row(rows, sketch, number, called, on, value, owned):
    """One constraint with what it owns, by `constraints191.recipe`. The value has the serial before it, the attributes those behind."""
    like = _pattern()[value is not None]
    place, kid = like['link']['position'], None
    if value is not None:
        kid = rows.size('ANGLE' if called == 'angle' else 'LENGTH', None, dict(length='Length', distance='Offset', radius='Radius', angle='Angle')[called], float(value))
    s = rows.add('ConstraintDYS', sketch, position=place)
    at = {name: rows.size(name, s, name, v, live=False) for name, v in owned}
    if kid:
        rows.rows[kid]['link']['owner'] = s
    o = rows.rows[s]
    o['fields'] = [dict(f) for f in deepcopy(like['fields']) if f['name'] not in ATTRIBUTES]
    kids = [*at.values(), *([kid] if kid else [])]
    many = lambda found, live=False: dict(place=0, entries=[dict(to=t, seen=rows.ident(t) if live else 0) for t in found])
    kind = dict(like['link']['links'])['ftype']
    links = [['ftype', dict(kind, described=f'{kind["described"][:50]}{number:02x}{kind["described"][52:]}')], ['elts', many(on)], ['blocs', many(on)]]
    father = on[0] if called in ('length', 'radius') else sketch
    o['link']['links'] = ([['_FtrList', many(kids)]] if kids else [])+links+([['values', many([kid], True)]] if kid else [])+[['father', father]]+[[n, t] for n, t in at.items()]
    for f in o['fields']:
        if f['name'] in ('_FtrList', 'elts', 'blocs'):
            f['seen'] = dict(_FtrList=len(kids), elts=len(on), blocs=len(on))[f['name']]
        if f['name'] == 'values' and kid:
            f['seen'] = rows.ident(kid)
    if at:                                          # behind Activity, as in public rows
        k = next(i for i, f in enumerate(o['fields']) if f['name'] == 'Activity')+1
        o['fields'][k:k] = [dict(name=n, seen=rows.ident(t) or 1, marker=0xd4, type=LINK, tag='') for n, t in at.items()]
    return s


def _listed(rows, sketch):
    """The lists of the sketch and its solver, in the orders of public parts (H-191)."""
    solver = rows.link(sketch, 'SolveManager')
    mine = [s for s, o in sorted(rows.rows.items()) if o['kind'] == 'ConstraintDYS' and o['link']['owner'] == sketch]
    was = [s for s in rows.link(sketch, '_FtrList') if s in rows.rows and s not in mine]
    new = [s for s, o in sorted(rows.rows.items()) if o['link'].get('owner') == sketch and s not in was and s not in mine]
    named = list(dict.fromkeys(t for s in mine for t in rows.link(s, 'elts')))
    for s, field, held in ((sketch, '_FtrList', was+new+mine), (solver, 'Constraints', mine), (sketch, 'bloc_children', named)):
        f = rows.field(s, field)
        if f:
            rows.put(s, field, f['type'], f['marker'] & ~SYNCED, f['tag'], 'link E8' if held else 'empty E8', [('to', t) for t in held] or None)
