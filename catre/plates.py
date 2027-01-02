"""Complete parts for plates of a plan: specification, every stored solid, history and display together.

The writers are those of the M5 studies. Each takes a pad about the origin of XY with holes, and slots behind them, right
through it. What they take: four rounded corners (rounded_part), five to eight straight sides (polygon_part), six or eight
rounded turns, some of them inward (signed_part), and straight slots in a rectangle (slot_part). A writer that is not in
this checkout is passed over. Nothing but this module decides which one a plan fits.

    build(plan)     the bytes of the part, or ValueError with what stands against it

No part of these families was opened in CATIA through this way.
"""
from inspect import signature
import json
from math import hypot, pi, sqrt
from secrets import randbelow
from time import time

from . import machining, rounded_part
from .product import Identity
from .section_profile import Corner
try:
    from . import polygon_part, signed_part
except ImportError:
    polygon_part = signed_part = None
try:
    from . import slot_part
except ImportError:
    slot_part = None

CLOSE, POSE = 1e-6, ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.))


def demand(ok, why):
    if not ok:
        raise ValueError(why)


def build(plan):
    try:
        raw = confirmed(plan)
    except ValueError:
        raw = _written(machined(plan))
    _weighed(raw, plan)
    return raw


def free_blind(design):
    """The free blind Hole layouts on plain stock, after the generator checked the cuts."""
    from . import k13, k18, plate_measure
    from .bore56 import Blind
    from .through63 import Through
    kinds = tuple(type(h) for h in design.holes)
    if kinds not in ((Blind,), (Blind, Through)):
        return None
    create = k13.create if len(kinds) == 1 else k18.create
    raw = create(design.stock, *design.holes, Identity(int(time()), 4096+randbelow(61440)))
    plate_measure.check(raw, **design.geometry())
    return raw


def confirmed(plan):
    """A plate of one of the layouts that CATIA opened, edited and saved in the second native session, beside those of
    catre.generator: one blind hole with a counterbore (K15) or a metric thread (K16), or a centred rectangular pocket with one to
    six round ones behind it (K9, K11, K12). Every layout stood on one installation. The bytes, or ValueError."""
    from . import studio
    from .construct import Block
    pad, *rest = plan['operations']
    demand(pad['kind'] == 'pad' and pad['plane'] == 'XY' and pad['from'] == 0 and rest, 'the part does not start with a pad on XY')
    size = studio.centred(pad['profile'])
    demand(size and all(op['kind'] in ('hole', 'pocket') and op.get('plane', 'XY') == 'XY' for op in rest), 'a feature beside holes and pockets of a centred rectangle')
    uid, block = Identity(int(time()), 4096+randbelow(61440)), Block(*size, pad['to'])
    if rest[0]['kind'] == 'hole':
        op = rest[0]
        demand(len(rest) == 1 and op['depth'] is not None and not {'countersink', 'counterdrill', 'taper', 'bottom', 'next'} & set(op), 'a single blind hole is wanted')
        at = op['x'], op['y'], op['diameter'], op['depth']
        if 'counterbore' in op and 'thread' not in op:
            from . import counterbore
            return counterbore.create(block, counterbore.Counterbore(*at, *op['counterbore']), uid)
        demand('thread' in op and 'counterbore' not in op, 'a hole that is neither counterbored nor threaded')
        from . import thread65
        row = next((r for r in thread65.METRIC.values() if abs(r[0]-op['thread']['diameter']) < CLOSE and abs(r[1]-op['thread']['pitch']) < CLOSE and abs(r[2]-op['diameter']) < CLOSE), None)
        demand(row, 'a thread other than M8, M10 and M12 in its measured bore')
        return thread65.create(block, thread65.Tapped(op['x'], op['y'], row[2], op['depth'], op['thread']['depth']), uid)
    from . import mounting
    window, *bores = rest
    inner = studio.centred(window['profile'])
    demand(inner and 1 <= len(bores) <= 6 and all(op['kind'] == 'pocket' and op['from'] == 0 for op in rest) and all('circle' in op['profile'] for op in bores), 'no centred rectangular pocket with one to six round ones')
    draw = lambda name, shape, dims, **at: dict(name=name, shape=shape, dimensions=dims, **at)
    sketches, operations = [draw('outline', 'rectangle', list(size))], [dict(name='base', kind='Pad', sketch='outline', previous=None, length=pad['to'])]
    for n, op in enumerate(rest):
        name, before = f's{n}', operations[-1]['name']
        x, y, *r = op['profile'].get('circle', (0, 0))
        sketches.append(draw(name, 'circle', r, x=x, y=y) if n else draw(name, 'rectangle', list(inner)))
        operations.append(dict(name=f'cut{n}', kind='Pocket', sketch=name, previous=f'{before}.ResultOUT', length=op['to']))
    design = mounting.parse_design(json.dumps(dict(unit='mm', plane='XY', sketches=sketches, operations=operations)))
    why = None
    for held in (True, False):                      # round pockets placed by dimensions (K12), else free ones (K11)
        try:
            return mounting.compile_design(design, uid, radial_chain=True, positioned=held)[0]
        except ValueError as exc:
            why = exc
    raise why


def machined(plan):
    """The plan as a machining.Plan."""
    pad, *rest = plan['operations']
    demand(pad['kind'] == 'pad' and pad['plane'] == 'XY' and pad['from'] == 0, 'the part does not start with a pad on XY')
    demand(all(op['kind'] in ('hole', 'pocket') and op.get('plane', 'XY') == 'XY' for op in rest), 'a feature other than holes and slots from XY')
    section = corners(pad['profile'])
    for k in (0, 1):
        low, high = (f(c.xy[k] for c in section) for f in (min, max))
        demand(abs(low+high) < CLOSE, 'the plate does not stand about the origin')
    bores, slots = [], []
    for op in rest:
        if op['kind'] == 'hole':
            demand(not slots, 'a hole behind a slot')
            demand(op['depth'] is None and not any(k in op for k in ('counterbore', 'countersink', 'counterdrill', 'taper', 'thread', 'bottom', 'next')), 'a hole that is not plain and right through')
            bores.append(machining.Bore(2, (_plus(op['x']), _plus(op['y'])), float(op['diameter'])))
        else:
            demand(op.get('through') or op['from'] <= 0 and op['to'] >= pad['to'], 'a pocket that is not right through')
            slots.append(slot(op['profile']))
    return machining.Plan(float(pad['to']), section, (), tuple(bores), tuple(slots), POSE)


def _plus(x):
    return float(x)+0.0 if x else 0.0


def corners(profile):
    """The outline as corners with a radius, against the clock: lines, and arcs that run into both of them without a bend."""
    from .studio import arc
    demand('points' in profile, 'the plate is no outline of lines and arcs')
    pts, eds = [tuple(map(float, p)) for p in profile['points']], profile['edges']
    demand(all(e[0] in ('line', 'arc') for e in eds), 'the plate is no outline of lines and arcs')
    n = len(pts)
    if sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(pts, pts[1:]+pts[:1])) < 0:
        pts, eds = [pts[-i % n] for i in range(n)], eds[::-1]
    out = []
    for i in range(n):
        if eds[i][0] == 'arc':
            continue
        at, j = pts[(i+1) % n], (i+1) % n
        if eds[j][0] == 'line':
            out.append(Corner((_plus(at[0]), _plus(at[1]))))
            continue
        demand(eds[(j+1) % n][0] == 'line', 'two arcs beside each other')
        a, b, far = pts[i], pts[(j+1) % n], pts[(j+2) % n]
        r, sweep = arc(at, eds[j][1:], b)[2], arc(at, eds[j][1:], b)[4]
        u, v = [(at[k]-a[k])/hypot(at[0]-a[0], at[1]-a[1]) for k in (0, 1)], [(far[k]-b[k])/hypot(far[0]-b[0], far[1]-b[1]) for k in (0, 1)]
        bend = u[0]*v[1]-u[1]*v[0]
        demand(abs(bend) > 1e-9 and abs(sweep) < pi-1e-9, 'an arc that is no rounded corner')
        t = ((b[0]-at[0])*v[1]-(b[1]-at[1])*v[0])/bend
        corner = at[0]+t*u[0], at[1]+t*u[1]
        # Both trims are as far from the corner as a rounding of this radius puts them, and the arc turns that way.
        reach = r*sqrt(max(0., (1-(u[0]*v[0]+u[1]*v[1]))/(1+(u[0]*v[0]+u[1]*v[1]))))
        demand((sweep > 0) == (bend > 0) and all(abs(hypot(p[0]-corner[0], p[1]-corner[1])-reach) < CLOSE for p in (at, b)), 'an arc that meets a side at an angle')
        out.append(Corner((_near(corner[0]), _near(corner[1])), _near(r)))
    return tuple(out)


def _near(x):
    """A corner is computed. Where it is a short number but for rounding, it is that number."""
    short = round(x, 9)
    return _plus(short if abs(short-x) < 1e-11 else x)


def slot(profile):
    """Two sides of one length and two half circles."""
    from .studio import arc
    demand('points' in profile and len(profile['points']) == 4 and sorted(e[0] for e in profile['edges']) == ['arc', 'arc', 'line', 'line'], 'a pocket that is no straight slot')
    pts, eds = profile['points'], profile['edges']
    rounds = [arc(pts[i], e[1:], pts[(i+1) % 4]) for i, e in enumerate(eds) if e[0] == 'arc']
    demand(eds[0][0] != eds[1][0] and all(abs(abs(q[4])-pi) < CLOSE for q in rounds) and abs(rounds[0][2]-rounds[1][2]) < CLOSE, 'a pocket that is no straight slot')
    one, two = sorted((_near(q[0]), _near(q[1])) for q in rounds)
    return machining.Slot(one, two, _near(2*rounds[0][2]))


def _written(design):
    section, radii = design.section, [c.radius for c in design.section]
    fresh = lambda **more: Identity(int(time()), 4096+randbelow(61440), **more)
    if design.slots:
        demand(slot_part, 'slots are not in this checkout')
        return slot_part._render(slot_part._local(design), fresh(line_id=5120))
    demand(design.bores, 'a plate without holes')
    if len(section) == 4:
        demand(all(radii), 'a corner that is not rounded')
        demand(_upright(section), 'a plate that is no rectangle with rounded corners')
        # With the outline driven by its dimensions, where this checkout can, else with its eight tangencies, else plain.
        for option in ('constrain_outline', 'tangencies', None):
            if option is None or option in signature(rounded_part.build).parameters:
                try:
                    return rounded_part.build(design, **({option: True} if option else {}))[0]
                except ValueError:
                    if option is None:
                        raise
    demand(signed_part, 'an outline of more than four corners is not in this checkout')
    demand(len(design.bores) <= (7 if not any(radii) else 4), 'more holes than this outline takes')
    if not any(radii):
        demand(5 <= len(section) <= 8 and all(_bend(section, i) > 0 for i in range(len(section))), 'an outline that is not convex, or has other than five to eight sides')
        return signed_part._render(design, fresh(line_id=5120), polygon=True)
    demand(all(radii) and len(section) in (6, 8), 'some corners are rounded and others not, or there are not six or eight')
    return signed_part._render(design, fresh(line_id=5120))


def _bend(section, i):
    a, b, c = (section[(i+k) % len(section)].xy for k in (-1, 0, 1))
    return (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])


def _upright(section):
    return all(min(abs(a.xy[0]-b.xy[0]), abs(a.xy[1]-b.xy[1])) < CLOSE for a, b in zip(section, section[1:]+section[:1]))


def _weighed(raw, plan):
    """The stored solid holds the volume that the plan gives by its outlines, and its middle. Read by tools.brep206, which no
    writer here uses."""
    from tools import solid224
    pad, *rest = plan['operations']
    high, parts = pad['to'], []                     # (volume, middle) of each piece, cuts below zero. Cuts do not meet each other
    for op in (pad, *rest):
        area, at = size(op['profile']) if 'profile' in op else (pi*op['diameter']**2/4, (op['x'], op['y']))
        deep = min(high, op['to'] if 'to' in op else high if op['depth'] is None else op['depth'])
        sign = 1 if op is pad else -1
        parts.append((sign*area*deep, (*at, deep/2)))
        if 'counterbore' in op:
            wide, head = op['counterbore']
            parts.append((-pi*(wide**2-op['diameter']**2)/4*head, (*at, head/2)))
    whole = sum(v for v, _ in parts)
    want = whole, *(sum(v*at[k] for v, at in parts)/whole for k in (0, 1, 2))
    held = solid224.stored(raw).shown()
    demand(abs(held['volume']-want[0]) < 1e-9*want[0]+1e-6 and all(abs(a-b) < 1e-6 for a, b in zip(held['centroid'], want[1:])), 'the stored solid is not that of the plan')


def size(profile):
    """Area and middle of an outline of lines and arcs, or of a circle."""
    from math import cos, sin
    from .studio import arc
    if 'circle' in profile:
        x, y, r = profile['circle']
        return pi*r*r, (x, y)
    pts, total, mx, my = profile['points'], 0., 0., 0.
    for i, e in enumerate(profile['edges']):
        a, b = pts[i], pts[(i+1) % len(pts)]
        c = a[0]*b[1]-b[0]*a[1]
        total, mx, my = total+c/2, mx+c*(a[0]+b[0])/6, my+c*(a[1]+b[1])/6
        if e[0] == 'arc':                           # and the piece between the arc and its chord
            cx, cy, r, start, sweep = arc(a, e[1:], b)
            piece = r*r*(sweep-sin(sweep))/2
            reach = 4*r*sin(abs(sweep)/2)**3/3/(abs(sweep)-sin(abs(sweep)))
            total, mx, my = total+piece, mx+piece*(cx+reach*cos(start+sweep/2)), my+piece*(cy+reach*sin(start+sweep/2))
    return abs(total), (mx/total, my/total)
