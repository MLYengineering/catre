"""Whole prismatic designs as CATParts, and back.

A plan is plain data: pads, pockets and holes, each with its own closed
profile, on the three origin planes. `write` turns a plan into a V5R21
CATPart, `read` turns a part into a plan. catre CAD runs this module in
the browser. Nothing here needs CATIA, a template or a network.

Two routes write a plan, and the report says which one was taken:

    complete         specification, solid and display agree. For a plate
                     with a centred pocket and holes (catre.generator), and
                     the plates of catre.plates.
    specification    the feature tree is complete and every feature is
                     marked as not built. The part stores no solid
                     (H-229). CATIA has to build it at Update.

No CATIA has been shown a part of the second route. See docs/CAD.md.
"""
from hashlib import sha256
from math import atan2, cos, hypot, isfinite, pi, radians, sin, tan
import json
import re
from struct import error as StructError

SCHEMA = 'catre.plan/1'
SPEC = 16
# Horizontal and vertical direction of a sketch on each origin plane, as CATIA lays them.
FRAMES = {
    'XY': ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    'YZ': ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    'ZX': ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
}
ROLES = {'XY': 'xy-plane', 'YZ': 'yz-plane', 'ZX': 'zx-plane'}
CLOSE = 1e-6
LIMIT = 10000.0
# Names the tree already holds inside features.
TAKEN = {'FirstLimit', 'SecondLimit', 'Direction', 'PartBody', 'Part1', 'Position_Bore'}
EVIDENCE = {
    'complete': 'specification, solid and display agree and were read again. Plates with a round pocket, with one or two '
                'holes, with a round pocket and one hole, with one counterbored or metric blind hole, or with a centred rectangular '
                'pocket and round ones behind it were opened, edited and saved by CATIA V5R21 SP0 on one '
                'installation. Other combinations and this file were not.',
    'specification': 'every row was read again and the design came back. CATIA has to build it at Update. '
                     'No CATIA has been shown a part written this way.',
}


class Refused(ValueError):
    """The plan or the part is outside what this module writes or reads."""


def demand(ok, why):
    if not ok:
        raise Refused(why)


# ---------------------------------------------------------------- the plan

def _number(x, what, low=-LIMIT, high=LIMIT):
    demand(type(x) in (int, float) and isfinite(x) and low <= x <= high, f'{what}: {x!r} is not a number between {low} and {high}')
    return float(x)


def _unit(v, what):
    v = [_number(x, what, -2, 2) for x in v]
    demand(len(v) == 3 and abs(hypot(*v)-1) < 1e-9, f'{what}: a direction has the length 1')
    return v


def _place(op, what):
    """The plane of a sketch: one of the three of the origin, or a frame of origin, horizontal and vertical."""
    if op.get('plane', 'XY') != 'frame':
        demand(op.get('plane', 'XY') in FRAMES, f'{what}: a sketch lies on XY, YZ, ZX or in a frame')
        return dict(plane=op.get('plane', 'XY'))
    demand(len(op.get('frame') or ()) == 3, f'{what}: a frame is an origin and two directions')
    o, h, v = op['frame']
    o, h, v = [_number(x, what) for x in o], _unit(h, what), _unit(v, what)
    demand(abs(sum(a*b for a, b in zip(h, v))) < 1e-9, f'{what}: the directions of a frame are at right angles')
    for plane, (a, b) in FRAMES.items():
        if max(abs(x-y) for p, q in zip((o, h, v), ((0, 0, 0), a, b)) for x, y in zip(p, q)) < 1e-9:
            return dict(plane=plane)
    return dict(plane='frame', frame=[o, h, v])


def _cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


KEPT = ('horizontal', 'vertical', 'length', 'radius', 'distance')


def _constraints(found, n, what):
    """Constraints of an outline. An edge is its number, a corner 'p' and the number, a centre 'c' and the number."""
    out = []
    for c in found or ():
        kind, *refs = c
        demand(kind in KEPT and len(refs) == (2 if kind == 'distance' else 1), f'{what}: {kind!r} is no constraint that is written')
        edge = lambda r: type(r) is int and 0 <= r < n
        good = edge(refs[0]) if kind != 'distance' else (type(refs[0]) is str and refs[0][:1] in 'pc' and refs[0][1:].isdigit()
                                                         and int(refs[0][1:]) < n and refs[1] in ('H', 'V'))
        demand(good, f'{what}: a constraint names an element that is not there')
        out.append([kind, *refs])
    return out


def _profile(p, what, path=False):
    demand(type(p) is dict, f'{what}: no profile')
    demand(path or not p.get('open'), f'{what}: an open outline is read, not written')
    opened = bool(p.get('open'))                    # a path may end anywhere. It has a point more than edges
    if 'circle' in p:
        demand(len(p['circle']) == 3, f'{what}: a circle is x, y and radius')
        x, y, r = (_number(v, what) for v in p['circle'])
        demand(r >= 0.005, f'{what}: radius below 0.005 mm')
        return dict(circle=[x, y, r])
    if 'ellipse' in p:
        return dict(ellipse=_oval(p['ellipse'], what))
    points = [[_number(v, what) for v in q] for q in p.get('points', ())]
    edges = p.get('edges') or [['line']]*(len(points)-opened)
    demand(len(points)-opened == len(edges) >= 2-opened, f'{what}: one edge per point')
    demand(len(points) <= 200, f'{what}: more than 200 edges')
    out = []
    for i, e in enumerate(edges):
        a, b = points[i], points[(i+1) % len(points)]
        demand(hypot(a[0]-b[0], a[1]-b[1]) >= 0.001, f'{what}: an edge is shorter than 0.001 mm')
        if e[0] == 'line':
            out.append(['line'])
        elif e[0] == 'spline':
            on = [[_number(v, what) for v in q] for q in e[1:]]
            demand(1 <= len(on) <= 200, f'{what}: a spline has 1 to 200 points between its ends')
            demand(all(hypot(p[0]-q[0], p[1]-q[1]) >= 0.001 for p, q in zip([a, *on], [*on, b])), f'{what}: two points of a spline are one')
            out.append(['spline', *on])
        elif e[0] == 'ellipse':
            demand(len(e) == 5, f'{what}: an arc of an ellipse is a point on the way, its middle and the ends of its half axes')
            new = ['ellipse', [_number(v, what) for v in e[1]], *_oval(e[2:], what)]
            held, a0, sweep = oval(a, new, b)
            demand(all(hypot(p[0]-q[0], p[1]-q[1]) < 1e-4 for p, q in ((a, _on(held, a0)), (b, _on(held, a0+sweep)))), f'{what}: an arc of an ellipse ends beside it')
            out.append(new)
        else:
            demand(e[0] == 'arc' and len(e) == 3, f'{what}: an edge is a line, an arc with a point on it, a spline or an arc of an ellipse')
            out.append(['arc', _number(e[1], what), _number(e[2], what)])
    if opened:
        return dict(points=points, edges=out, open=True)
    demand(len(points) > 2 or any(e[0] != 'line' for e in out), f'{what}: two lines enclose nothing')
    # Nothing holds a corner between two splines or ellipses, because its point is that of the curves.
    bent = lambda i: out[i][0] in ('spline', 'ellipse')
    kept = [c for c in _constraints(p.get('constraints'), len(points), what)
            if not (bent(c[1]) if type(c[1]) is int else c[1][0] == 'p' and bent(int(c[1][1:])) and bent(int(c[1][1:])-1))]
    return _against_the_clock(dict(points=points, edges=out, **({'constraints': kept} if kept else {})))


def _limits(op, kind, what, a, b, called):
    """What says that a pad or pocket ends at geometry: `through` to the last face, `next` at the next one, `upto` a plane or face."""
    out = {}
    if op.get('through') and max(-a, b) >= LIMIT/2:
        demand(kind == 'pocket', f'{what}: no five public parts show a pad up to the last face')
        out['through'] = True
    if op.get('next'):
        demand(op['next'] in ('from', 'to') and kind in ('pad', 'pocket'), f'{what}: next is from or to')
        demand(abs(a if op['next'] == 'from' else b) >= LIMIT/2, f'{what}: a limit at the next face has no number')
        out['next'] = op['next']
    demand(out or max(abs(a), abs(b)) < LIMIT/2, f'{what}: it is longer than a part can be')
    for side, at in (op.get('upto') or {}).items():
        demand(side in ('from', 'to') and type(at) is dict and ('face' in at) != ('plane' in at), f'{what}: a limit is a plane or a flat face with a name')
        if 'face' in at:
            new = dict(face=_wall(at['face'], called, what))
            made = next(o for o in called.values() if o and o['name'] == new['face']['feature'])
            demand(new['face']['face'] != 'side' or 'at' in new['face'], f'{what}: a limit at a round face is not written')
            demand(made and (made['kind'] != 'solid' or made['solid']['faces'][new['face']['tag']-1][0]['kind'] == 'plane'), f'{what}: a limit at a round face is not written')
            demand(made, f'{what}: its limit is not there')
        else:
            there = called.get(at['plane']) if isinstance(at['plane'], str) else None
            demand(at['plane'] in FRAMES or there and there['kind'] == 'plane', f'{what}: its limit is no plane of the origin and no earlier plane')
            # 24 public designs lead the first limit of a Pad to a plane. Of every other limit all that were counted lead to a face.
            demand(kind == 'pad' and side == 'to', f'{what}: only the first limit of a pad was seen to end at a plane. The others end at a face')
            new = dict(plane=at['plane'] if at['plane'] in FRAMES else there['name'])
        out.setdefault('upto', {})[side] = new
    demand(not out.get('next') or out['next'] not in out.get('upto', ()), f'{what}: one limit cannot end twice')
    return out


def _openings(found, outer, what):
    """Outlines within the outline, in the same sketch. They hold by their numbers alone."""
    demand(type(found) is list and len(found) <= 100, f'{what}: up to 100 outlines within another')
    made = [_profile({k: v for k, v in p.items() if k != 'constraints'} if type(p) is dict else p, f'{what}, opening {n}') for n, p in enumerate(found, 1)]
    demand(all(_inside(p, outer) for p in made), f'{what}: an opening lies within the outline')
    demand(not any(_inside(p, q) for p in made for q in made if p is not q), f'{what}: an opening within another is an outline of its own')
    return made


def _oval(held, what):
    """The middle of an ellipse and the ends of its two half axes."""
    demand(len(held) == 3, f'{what}: an ellipse is its middle and an end of each half axis')
    c, a, b = [[_number(v, what) for v in q] for q in held]
    (ax, ay), (bx, by) = ((q[0]-c[0], q[1]-c[1]) for q in (a, b))
    demand(min(hypot(ax, ay), hypot(bx, by)) >= 0.005, f'{what}: a half axis below 0.005 mm')
    demand(abs(ax*bx+ay*by) < 1e-6*hypot(ax, ay)*hypot(bx, by), f'{what}: the axes of an ellipse are at right angles')
    return [c, a, b]


def _against_the_clock(p):
    """The outline as CATIA runs through it: against the clock, 6,526 of 6,588 in public parts (H-197)."""
    ring = traced(p)
    if sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(ring, ring[1:]+ring[:1])) >= 0:
        return p
    n = len(p['points'])
    edge = lambda r: n-1-r if type(r) is int else f'p{-int(r[1:]) % n}' if r[0] == 'p' else f'c{n-1-int(r[1:])}' if r[0] == 'c' else r
    return dict(p, points=[p['points'][-i % n] for i in range(n)], edges=[[e[0], *e[:0:-1]] if e[0] == 'spline' else e for e in p['edges'][::-1]], **({'constraints': [[c[0], *map(edge, c[1:])] for c in p['constraints']]} if 'constraints' in p else {}))


# Features added row by row after the recipes of H-194 (tools.native212).
NATIVE = ('shaft', 'groove', 'rib', 'slot', 'fillet', 'chamfer', 'mirror', 'rectpattern', 'circpattern', 'thread', 'shell')


def _with_side(made, ref):
    """The outline of a feature that has this side: the outer one, or one within it."""
    inner = made.get('inner')
    if not inner:
        return made['profile']
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
    def has(p):
        if 'at' not in ref:                         # a round one is told by its middle where there are several
            try:
                return 'circle' in p and 'ellipse' not in ref and ('circle' not in ref or near(p['circle'], ref['circle']) and abs(p['circle'][2]-ref['circle'][2]) < CLOSE) \
                    or 'ellipse' in p and 'circle' not in ref and ('ellipse' not in ref or near(p['ellipse'][0], ref['ellipse']))
            except (TypeError, IndexError):
                return False
        try:
            a, b = ref['at']
            return any(near(x, a) and near(y, b) or near(x, b) and near(y, a) for x, y in zip(p.get('points', ()), p.get('points', ())[1:]+p.get('points', ())[:1]))
        except (TypeError, ValueError, IndexError):
            return False
    found = [p for p in (made['profile'], *inner) if has(p)]
    demand(len(found) < 2, 'more than one round side, and nothing says which')
    return found[0] if found else made['profile']


BORE = ('wall', 'head', 'sink', 'seat', 'bottom')
EDGE = ('end', 'start', 'side', *BORE)           # what an edge can lie beside


def _wall(ref, called, what, words=('end', 'start', 'side')):
    """A face of an earlier pad or pocket: its end, its start, or the side between two corners of its outline.

    `called` leads from the name a feature has in the plan to the feature, or to None where two have that name.
    """
    if 'wall' in words and type(ref) is dict and 'between' in ref:
        # The new face of a round or a chamfer, between two others (H-190).
        name, two = str(ref.get('feature')), ref['between']
        demand(name not in called or called[name], f'{what}: more than one feature is called {name}')
        demand(called.get(name) and called[name]['kind'] in ('fillet', 'chamfer'), f'{what}: {name} is no earlier fillet or chamfer')
        demand(type(two) in (list, tuple) and len(two) == 2, f'{what}: a round or a chamfer lies between two faces')
        demand(not set(ref)-{'feature', 'between'}, f'{what}: a face of a round or a chamfer that goes by further names is read, not written')
        return dict(feature=called[name]['name'], between=[_wall(q, called, what, words) for q in two])
    name = str(ref.get('feature')) if type(ref) is dict else ''
    demand(type(ref) is dict and (ref.get('face') in words or (called.get(name) or {}).get('kind') == 'solid'), f'{what}: a face is one of {", ".join(words)}')
    demand(name not in called or called[name], f'{what}: more than one feature is called {name}')
    made = called.get(name)
    if made and made['kind'] == 'solid':
        from tools import solid256
        return _with_names(solid256.face_of(ref, made, what), ref, called, what, words)
    # The sides of a Shaft are named like those of a Pad, 438 of 438 in R21 (Codex, 2 January 2027). Of its two ends one design tells, so they are not.
    # Beside an edge those of a Groove are taken the same, and those of a Hole by the line of its section that makes them, as public parts are read.
    turned = made and made['kind'] in ('shaft', 'groove')
    if made and made['kind'] == 'hole' and 'wall' in words:
        demand(ref['face'] in BORE, f'{what}: a face of a hole is one of {", ".join(BORE)}')
        demand(not ref.get('more') and 'copy' not in ref and not ref.get('also'), f'{what}: a face of a hole that goes by further names is read, not written')
        return dict(feature=made['name'], face=ref['face'])
    demand(made and (made['kind'] in ('pad', 'pocket') or turned and 'wall' in words), f'{what}: {name} is no earlier pad, pocket or shaft')
    demand(ref['face'] not in BORE, f'{what}: {name} is no hole')
    demand(not turned or ref['face'] == 'side', f'{what}: the flat ends of a part of a turn have names that are read, not written')
    demand(not ref.get('more'), f'{what}: a face that goes by further names is read, not written')
    demand('copy' not in ref, f'{what}: a face of a copy has a name that is read, not written')
    new = dict(feature=made['name'], face=ref['face'])
    if ref['face'] == 'side':
        outline = _with_side(made, ref)
        demand(('at' in ref) == ('points' in outline), f'{what}: a side is given by its two ends, or is that of a circle or an ellipse')
        if 'ellipse' in outline:
            new['ellipse'] = outline['ellipse'][0]
        elif 'circle' in outline and made.get('inner'):
            new['circle'] = outline['circle']
        if 'at' in ref:
            demand(type(ref['at']) in (list, tuple) and len(ref['at']) == 2 and all(type(q) in (list, tuple) and len(q) == 2 for q in ref['at']), f'{what}: a side is given by two points')
            ends = [[_number(v, what) for v in q] for q in ref['at']]
            points = outline['points']
            near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
            found = [i for i, a in enumerate(points) for b in [points[(i+1) % len(points)]]
                     if near(a, ends[0]) and near(b, ends[1]) or near(a, ends[1]) and near(b, ends[0])]
            demand(found, f'{what}: the outline has no such side')
            demand(len(found) == 1, f'{what}: two sides of the outline have these ends')
            i = found[0]
            edge = outline['edges'][i]
            demand(edge[0] != 'arc' or abs(arc(points[i], edge[1:], points[(i+1) % len(points)])[4]) <= pi+1e-9,
                   f'{what}: an arc of more than half a turn is stored as two sides')
            new['at'] = ends
    return _with_names(new, ref, called, what, words)


def _with_names(new, ref, called, what, words):
    """One face that several features share has the names of all, one behind the other (132 edges of R21, Corpus)."""
    if ref.get('also'):
        demand(type(ref['also']) is list and len(ref['also']) <= 20 and not any(type(q) is dict and q.get('also') for q in ref['also']), f'{what}: further names of a face are a list of faces')
        new['also'] = [_wall(q, called, what, words) for q in ref['also']]
        demand(len(_faces([new, *new['also']])) == 1+len(new['also']), f'{what}: a face has one name twice')
    return new


KEYS = dict(rib=('plane', 'frame', 'profile', 'path'), slot=('plane', 'frame', 'profile', 'path'), shaft=('plane', 'frame', 'profile', 'axis', 'angles'), groove=('plane', 'frame', 'profile', 'axis', 'angles'), fillet=('radius', 'edges', 'pieces'), chamfer=('length', 'length2', 'angle', 'first', 'edges', 'pieces'),
            mirror=('plane',), rectpattern=('features', 'axis', 'sense', 'count', 'step', 'dir2', 'count2', 'step2', 'anew'), circpattern=('features', 'axis', 'count', 'step', 'anew'), shell=('inside', 'outside', 'faces'), thread=('face', 'limit', 'diameter', 'pitch', 'depth', 'left', 'length', 'support'))


def _native(op, name, before, called):
    kind = op['kind']
    more = set(op)-{'kind', 'name', *KEYS[kind], *(('inner',) if kind in ('shaft', 'groove', 'rib', 'slot') else ())}
    demand(not more, f'{name}: {", ".join(sorted(map(str, more)))} cannot be written for a {kind}')
    if kind in ('rib', 'slot'):
        path = op.get('path')
        demand(type(path) is dict and 'space' not in path, f'{name}: its path is the curve of one sketch')
        where = {k: v for k, v in path.items() if k in ('plane', 'frame')}
        demand(set(path) <= {'plane', 'frame', 'circle', 'ellipse', 'points', 'edges', 'open', 'constraints'}, f'{name}: its path holds more than a plane and a curve')
        outline = _profile(op.get('profile'), name)
        return dict(kind=kind, name=name, **_place(op, name), profile=outline, **({'inner': _openings(op['inner'], outline, name)} if op.get('inner') else {}),
                    path=dict(_place(where, f'{name}, path'), **_profile({k: v for k, v in path.items() if k != 'constraints'}, f'{name}, path', True)))
    if kind in ('shaft', 'groove'):
        axis = op.get('axis', 'V')
        demand(axis in ('H', 'V'), f'{name}: the axis is H or V of the sketch')
        outline = _profile(op.get('profile'), name)
        x0, y0, x1, y1 = bounds(outline)
        low, high = (y0, y1) if axis == 'H' else (x0, x1)
        demand(low > -CLOSE or high < CLOSE, f'{name}: the outline crosses the axis')
        angles = op.get('angles', (360, 0))
        demand(type(angles) in (list, tuple) and len(angles) == 2, f'{name}: a first and a second angle are needed')
        angles = [_number(v, f'{name}, angle', 0, 360) for v in angles]
        demand(0 < sum(angles) <= 360, f'{name}: the angles add up to more than a full turn')
        return dict(kind=kind, name=name, **_place(op, name), profile=outline, **({'inner': _openings(op['inner'], outline, name)} if op.get('inner') else {}), axis=axis, angles=angles)
    demand(before, f'{name}: there is nothing to work on')
    if kind in ('fillet', 'chamfer'):
        size = 'radius' if kind == 'fillet' else 'length'
        edges = op.get('edges')
        demand(type(edges) is list and 1 <= len(edges) <= 100 and all(type(e) is list and len(e) in (1, 2) for e in edges), f'{name}: an edge is two faces, and one face stands for all its edges')
        given = [[_wall(f, called, name, EDGE) for f in e] for e in edges]
        edges = [sorted(e, key=lambda t: (t['feature'], str(t.get('face')), str(t.get('at') or t.get('between')), t.get('tag', 0))) for e in given]
        # Two faces can meet in several edges. Then the faces at its begin and its end say which one is meant, as it runs with its first face on the left (H-190).
        pieces = op.get('pieces') or [None]*len(edges)
        demand(type(pieces) is list and len(pieces) == len(edges), f'{name}: pieces go with the edges, one for each')
        for i, (p, g, e) in enumerate(zip(pieces, given, edges)):
            demand(p is None or len(e) == 2 and type(p) in (list, tuple) and len(p) == 2 and all(type(q) is list and len(q) < 9 for q in p) and any(p), f'{name}: a piece of an edge ends at faces, those at its begin and those at its end')
            if p:
                pieces = [*pieces[:i], [[_wall(f, called, name, EDGE) for f in q] for q in (p if e[0] == g[0] else p[::-1])], *pieces[i+1:]]
        demand(len({(frozenset(_faces(e)), p and tuple(frozenset(_faces(q)) for q in p)) for e, p in zip(edges, pieces)}) == len(edges), f'{name}: an edge is named twice')
        demand(all(len(_faces(e)) == len(e) for e in edges), f'{name}: an edge lies between two different faces')
        for e, p in zip(edges, pieces):
            if len(e) == 2 and all(t.get('face') == 'stored' and not t.get('also') for t in e) and e[0]['feature'] == e[1]['feature']:
                from tools import solid256
                solid256.meant(next(o for o in before if o['name'] == e[0]['feature']), *(t['tag'] for t in e), p, name)
        new = {'kind': kind, 'name': name, size: _number(op.get(size), name, 0.001), 'edges': edges, **({'pieces': pieces} if any(pieces) else {})}
        if kind == 'fillet':
            return new
        demand(op.get('length2') is None or op.get('angle') is None, f'{name}: a second length or an angle, not both')
        two = None if op.get('length2') is None else _number(op['length2'], name, 0.001)
        angle = None if op.get('angle') is None else _number(op['angle'], f'{name}, angle', 0.1, 89.9)
        even = (two is None or abs(two-new['length']) < 1e-9) and (angle is None or abs(angle-45) < 1e-9)
        if even and not op.get('first'):
            # Equal legs meet at half the turn. Only on a square edge is that 45 degrees.
            return dict(new, length2=two) if two is not None else new
        # Of an uneven one each edge says on which of its two faces the first length lies (H-199).
        first = op.get('first')
        demand(all(len(e) == 2 for e in edges), f'{name}: for all edges of one face no five public parts show where the first length lies. Name the edges')
        demand(type(first) is list and len(first) == len(edges) and all(type(k) is int and k in (0, 1) for k in first), f'{name}: an uneven chamfer says for each edge on which face its length lies')
        new.update({} if even and two is None else dict(length2=two) if angle is None else dict(angle=angle), first=[e.index(g[k]) for e, g, k in zip(edges, given, first)])
        return new
    if kind == 'mirror':
        # A plane of the origin, or another one of the plan: public parts mirror at 17 designs' own planes (H-194).
        at = op.get('plane')
        made = called.get(at) if isinstance(at, str) else None
        demand(at in FRAMES or made and made['kind'] == 'plane', f'{name}: a mirror needs a plane of the origin or an earlier plane')
        return dict(kind=kind, name=name, plane=at if at in FRAMES else made['name'])
    if kind in ('rectpattern', 'circpattern'):
        from tools import pattern224
        return pattern224.checked(op, name, before, called)
    if kind == 'shell':
        faces = op.get('faces')
        demand(type(faces) is list and 1 <= len(faces) <= 50, f'{name}: a shell opens at least one face')
        new = dict(kind=kind, name=name, inside=_number(op.get('inside', 0), name, 0), outside=_number(op.get('outside', 0), name, 0), faces=[_wall(f, called, name) for f in faces])
        demand(new['inside']+new['outside'] > 0, f'{name}: the wall has no thickness')
        return new
    face = _wall(op.get('face'), called, name, ('side',))
    demand(face['face'] != 'stored', f'{name}: a thread on a wall of an imported solid is read, not written')
    made = next(o for o in before if o['name'] == face['feature'])
    demand('circle' in made['profile'], f'{name}: a thread needs the wall of a round pad or pocket')
    limit = _wall(op.get('limit'), called, name, ('end', 'start'))
    length, support = made['to']-made['from'], 2*made['profile']['circle'][2]
    new = dict(kind=kind, name=name, face=face, limit=limit, length=length, support=support, **{k: _number(op.get(k), f'{name}, {k}', 0.01) for k in ('diameter', 'pitch', 'depth')})
    # It can be longer than its wall, in 16 public designs by up to 3 mm. Why is not known.
    demand(new['depth'] <= length+3+CLOSE, f'{name}: the thread is longer than its face')
    demand(new['diameter'] > support if made['kind'] == 'pocket' else abs(new['diameter']-support) < CLOSE, f'{name}: a thread is as wide as its shaft and wider than its bore')
    demand(not op.get('left'), f'{name}: no public part shows how a left-hand thread is stored')
    return new


def checked(plan):
    """The plan in its plain form, or a refusal that says what is wrong with it."""
    demand(type(plan) is dict and plan.get('schema') == SCHEMA, f'expected a plan with schema {SCHEMA}')
    from tools import plane224
    ops = plan.get('operations')
    demand(type(ops) is list and 1 <= len(ops) <= 200, 'a plan holds 1 to 200 operations')
    demand(not plan.get('left_out'), 'features that are switched off and not read cannot be written')
    demand(all(type(op) is dict for op in ops), 'an operation is an object')
    # The PartBody can be empty, or start with a body that is taken over.
    solid = [op for op in ops if op.get('kind') != 'plane']
    first = (solid[1:] if solid and solid[0].get('kind') == 'body' else solid or [{}])[:1] or [{}]
    first = first[0]
    demand(first.get('kind') in ('pad', 'shaft', 'rib', 'solid'), 'the first operation has to be a pad, a shaft, a rib or an imported solid')
    demand(not any(p and p.get('one') for found in (plan.get('places') or {}).values() for p in found), 'one piece of a divided edge has a name that is read, not written')
    from tools import body224, held224, params224, solid256
    out, used, called = [], set(), {}
    parameters, names = params224.checked(plan.get('parameters') or [])
    for n, op in enumerate(ops, 1):
        kind = op.get('kind')
        for k in ('either', 'check', 'features', *(() if op.get('kind') in body224.KINDS else ('into',))):
            demand(k not in op or k == 'features' and kind in ('rectpattern', 'circpattern') and type(op[k]) is list and len(op[k]) < 2, f'operation {n}: {k!r} is read, not written')
        demand('thin' not in op or kind in ('pad', 'pocket'), f'operation {n}: only a pad or pocket is written as a thin wall')
        demand('inner' not in op or kind in ('pad', 'pocket', 'shaft', 'groove', 'rib', 'slot'), f'operation {n}: only what has an outline is written with outlines inside it')
        demand(kind in ('plane', 'pad', 'pocket', 'hole', 'solid', *NATIVE, *body224.KINDS), f'operation {n}: {kind!r} cannot be written')
        name = re.sub(r'[^A-Za-z0-9._ -]', '_', str(op.get('name') or f'{kind.title()}.{n}'))[:60]
        demand(not (op.get('next') or op.get('upto')) or kind in ('pad', 'pocket') or kind == 'hole' and op.get('next') is True and op.get('depth') is None, f'{name}: only a pad, pocket or hole ends at geometry')
        base, k = name, 2
        while name in used or 'Sketch.'+name in used or name in TAKEN or name == 'Solid' == kind.title():      # so the result of a feature is called
            name, k = f'{base}_{k}', k+1
        used |= {name, 'Sketch.'+name}
        given = str(op.get('name') or name)
        before = [o for o in body224.reach(op, name, out, called) if o['kind'] != 'plane']
        op, stand = plane224.stands(op, name, called)
        if kind in body224.KINDS:
            new = body224.step(op, name, out, called)
        elif kind == 'plane':
            new = plane224.checked(op, name, called)
        elif kind == 'solid':
            at, held = body224.split(out)
            new = solid256.checked(op, name, held[at])
        elif kind in NATIVE:
            new = _native({k: v for k, v in op.items() if k not in ('off', 'ties', 'aids', 'formulas')}, name, before, called)
        elif kind == 'hole':
            new = dict(kind='hole', name=name, x=_number(op.get('x'), name), y=_number(op.get('y'), name),
                       diameter=_number(op.get('diameter'), name, 0.01),
                       depth=None if op.get('depth') is None else _number(op['depth'], name, 0.01))
            if op.get('next'):
                new['next'] = True
            if op.get('free'):
                new['free'] = True                  # no dimension holds its place
            if op.get('plane', 'XY') != 'XY':
                new.update(_place(op, name))
            if op.get('counterbore'):
                d, t = (_number(v, name, 0.01) for v in op['counterbore'])
                demand(d > new['diameter'] and (new['depth'] is None or t < new['depth']),
                       f'{name}: a counterbore is wider and shorter than its hole')
                new['counterbore'] = [d, t]
            if op.get('countersink'):
                demand('counterbore' not in new, f'{name}: one head at a time')
                d, w = op['countersink']
                new['countersink'] = [_number(d, name, 0.01), _number(w, f'{name}, angle of the head', 1, 179)]
                demand(new['depth'] is None or new['countersink'][0] < new['depth'], f'{name}: the head is deeper than the hole')
            if op.get('counterdrill'):
                demand(not {'counterbore', 'countersink'} & set(new), f'{name}: one head at a time')
                d, t, w = op['counterdrill']
                new['counterdrill'] = [_number(d, name, 0.01), _number(t, name, 0.01), _number(w, f'{name}, angle of the head', 1, 179)]
                cone = (d-new['diameter'])/2/tan(radians(w/2))
                demand(cone > 0 and (new['depth'] is None or t+cone < new['depth']), f'{name}: a counterdrilled head is wider and shorter than its hole')
            if op.get('taper'):
                demand(not {'counterbore', 'countersink', 'counterdrill'} & set(new), f'{name}: one head at a time')
                demand(new['depth'] is not None, f'{name}: a tapered hole has its diameter at the bottom, so it needs a depth')
                demand(not op.get('thread'), f'{name}: no part shows a thread in a tapered hole')
                new['taper'] = _number(op['taper'], f'{name}, its angle', .01, 179)
            if op.get('bottom') is not None:
                demand(new['depth'] is not None, f'{name}: a hole that runs through has no bottom')
                new['bottom'] = _number(op['bottom'], f'{name}, angle of the bottom', 1, 179)
            if op.get('thread'):
                t = op['thread']
                demand(not t.get('left'), f'{name}: no public part shows how a left-hand thread is stored')
                new['thread'] = {k: _number(t.get(k), f'{name}, thread {k}', 0.01) for k in ('diameter', 'pitch', 'depth')}
                demand(new['thread']['diameter'] > new['diameter'], f'{name}: a thread is wider than its hole')
                demand(new['depth'] is None or new['thread']['depth'] <= new['depth'], f'{name}: the thread is longer than the hole')
        else:
            a, b = _number(op.get('from', 0), name), _number(op.get('to'), name)
            ends = _limits(op, kind, name, a, b, called)
            a, b = (max(-LIMIT, min(LIMIT, z)) if ends.get('through') or ends.get('next') else z for z in (a, b))
            demand(b-a >= 0.001, f'{name}: it has no thickness')
            new = {'kind': kind, 'name': name, **_place(op, name), 'from': a, 'to': b, 'profile': _profile(op.get('profile'), name)}
            if op.get('inner'):
                new['inner'] = _openings(op['inner'], new['profile'], name)
            if op.get('outside'):
                demand(kind == 'pocket', f'{name}: only a pocket takes away what lies outside its outline')
                new['outside'] = True
            if op.get('thin'):
                demand(not {'inner', 'outside'} & set(new) and not op.get('next') and not op.get('upto'), f'{name}: a thin wall is written along one outline and between two lengths')
                demand(type(op['thin']) in (list, tuple) and len(op['thin']) == 2, f'{name}: a thin wall has a thickness inside and one outside')
                new['thin'] = [_number(v, f'{name}, thickness', 0) for v in op['thin']]
                demand(sum(new['thin']) > 0.001, f'{name}: a thin wall without thickness')
            if op.get('mirrored'):
                demand(abs(a+b) < CLOSE and not ends, f'{name}: a mirrored extent is as long to both sides')
                new['mirrored'] = True
            new.update(ends)
        if op.get('ties') is not None and 'profile' in new:
            new.update(held224.checked(op, new, name))
            for p in (new['profile'], *new.get('inner', [])):
                p.pop('constraints', None)           # said once
        new.update(stand)
        if op.get('formulas'):
            new['formulas'] = params224.dimensions(dict(op, kind=kind), names, name)
        if op.get('off'):
            demand(kind not in ('plane', 'body') and len(out) > 0, f'{name}: it cannot be switched off')
            new['off'] = True
        out.append(new)
        called[given] = None if given in called else new
    body224.finished(out)
    return dict(schema=SCHEMA, name=str(plan.get('name') or 'Part')[:60], operations=out, **({'parameters': parameters} if parameters else {}), **_working(plan.get('current'), called, out))


def _working(name, called, ops):
    """The feature CATIA works on, where others follow it. The part then shows the solid up to there (H-196). None for the last one."""
    if name is None:
        return {}
    demand(type(name) is str and name in called and called[name], f'{name}: the work object is one operation of the plan')
    op = called[name]
    home = None
    for q in ops:
        home = q['name'] if q['kind'] == 'body' else None if q.get('body') and not q.get('into') else q['into'] if q.get('body') else home
        if q is op:
            break
    demand(op['kind'] not in ('plane', 'body') and home is None, f'{name}: the work object is a feature of the PartBody')
    demand(not op.get('off'), f'{name}: the work object is switched off')
    return {} if all(q['kind'] == 'plane' for q in ops[ops.index(op)+1:]) else dict(current=op['name'])


def centred(profile):
    """Width and height where the profile is a rectangle about the origin along the axes, else None."""
    if 'points' not in profile or len(profile['points']) != 4 or any(e[0] != 'line' for e in profile['edges']):
        return None
    w, h = (2*max(abs(p[i]) for p in profile['points']) for i in (0, 1))
    corners = {(round(p[0]*2/w), round(p[1]*2/h)) for p in profile['points']} if w and h else set()
    flat = all(abs(abs(p[0])-w/2) < 1e-9 and abs(abs(p[1])-h/2) < 1e-9 for p in profile['points'])
    return (w, h) if flat and len(corners) == 4 else None


def bounds(profile):
    if 'circle' in profile:
        x, y, r = profile['circle']
        return x-r, y-r, x+r, y+r
    if 'ellipse' in profile:
        (x, y), *ends = profile['ellipse']
        w, h = (hypot(*(q[i]-c for q in ends)) for i, c in enumerate((x, y)))
        return x-w, y-h, x+w, y+h
    xs, ys = zip(*traced(profile, 24))
    return min(xs), min(ys), max(xs), max(ys)


def traced(profile, n=16):
    """Points along an outline: its corners, and n for each arc and each piece of a spline. An open one ends with its last point."""
    if 'circle' in profile:
        x, y, r = profile['circle']
        return [(x+r*cos(pi*k/n), y+r*sin(pi*k/n)) for k in range(2*n)]
    if 'ellipse' in profile:
        return [_on(profile['ellipse'], pi*k/n) for k in range(2*n)]
    out = []
    for i, e in enumerate(profile['edges']):
        a, b = profile['points'][i], profile['points'][(i+1) % len(profile['points'])]
        out.append(tuple(a))
        if e[0] == 'arc':
            cx, cy, r, a0, sweep = arc(a, e[1:], b)
            out += [(cx+r*cos(a0+sweep*k/n), cy+r*sin(a0+sweep*k/n)) for k in range(1, n)]
        elif e[0] == 'spline':
            from tools import sketch197
            out += [tuple(sketch197.along(z, k/n)) for z in sketch197.beziers([tuple(a), *map(tuple, e[1:]), tuple(b)]) for k in range(n)][1:]
        elif e[0] == 'ellipse':
            held, a0, sweep = oval(a, e, b)
            out += [_on(held, a0+sweep*k/n) for k in range(1, n)]
    return out+([tuple(profile['points'][-1])] if profile.get('open') else [])


def _on(held, t):
    """The point of an ellipse at the angle t. It is held by its middle and the ends of its two half axes."""
    (x, y), (a, b), (c, d) = held
    return x+(a-x)*cos(t)+(c-x)*sin(t), y+(b-y)*cos(t)+(d-y)*sin(t)


def oval(a, edge, b):
    """The ellipse of an edge ['ellipse', point on the way, middle, end, end], the angle it starts at and its signed sweep."""
    via, *held = edge[1:]
    (x, y), *ends = held
    at = lambda q: atan2(*reversed([((q[0]-x)*(p[0]-x)+(q[1]-y)*(p[1]-y))/((p[0]-x)**2+(p[1]-y)**2) for p in ends]))
    a0, am, a1 = map(at, (a, via, b))
    sweep = (a1-a0) % (2*pi)
    return held, a0, sweep-2*pi if (am-a0) % (2*pi) > sweep else sweep


def led(profile, to):
    """An outline with each of its points taken elsewhere by `to`, which keeps lengths and may mirror."""
    if 'circle' in profile:
        return dict(circle=[*to(profile['circle']), profile['circle'][2]])
    if 'ellipse' in profile:
        return dict(ellipse=[to(q) for q in profile['ellipse']])
    return dict(points=[to(q) for q in profile['points']], edges=[['arc', *to(e[1:])] if e[0] == 'arc' else [e[0], *map(to, e[1:])] for e in profile['edges']],
                **({'open': True} if profile.get('open') else {}))


def arc(a, via, b):
    """Centre, radius, first angle and signed sweep of the arc from a through via to b."""
    (ax, ay), (mx, my), (bx, by) = a, via, b
    d = 2*(ax*(my-by)+mx*(by-ay)+bx*(ay-my))
    demand(abs(d) > 1e-12, 'the three points of an arc lie on a line')
    sa, sm, sb = ax*ax+ay*ay, mx*mx+my*my, bx*bx+by*by
    cx = (sa*(my-by)+sm*(by-ay)+sb*(ay-my))/d
    cy = (sa*(bx-mx)+sm*(ax-bx)+sb*(mx-ax))/d
    a0, am, a1 = (atan2(y-cy, x-cx) for x, y in ((ax, ay), (mx, my), (bx, by)))
    sweep = (a1-a0) % (2*pi)
    if (am-a0) % (2*pi) > sweep:
        sweep -= 2*pi
    return cx, cy, hypot(ax-cx, ay-cy), a0, sweep


def _halved(profile):
    """The same outline with no arc longer than half a turn. A circle becomes two arcs."""
    if 'circle' in profile:
        x, y, r = profile['circle']
        return dict(points=[[x-r, y], [x+r, y]], edges=[['arc', x, y-r], ['arc', x, y+r]])
    points, edges = [], []
    for i, e in enumerate(profile['edges']):
        a, b = profile['points'][i], profile['points'][(i+1) % len(profile['points'])]
        points.append(a)
        if e[0] != 'arc':
            edges.append(e)
            continue
        cx, cy, r, a0, sweep = arc(a, e[1:], b)
        at = lambda k: [cx+r*cos(a0+sweep*k), cy+r*sin(a0+sweep*k)]
        if abs(sweep) <= pi+1e-9:
            edges.append(['arc', *at(.5)])
        else:
            edges += [['arc', *at(.25)], ['arc', *at(.75)]]
            points.append(at(.5))
    kept = profile.get('constraints') if len(points) == len(profile['points']) else None
    return dict(points=points, edges=edges, **({'constraints': kept} if kept else {}))


# ---------------------------------------------------------------- the complete route

def _design(plan):
    """The same design for catre.generator, or the reason why it has no such form."""
    from . import generator
    pad, *rest = plan['operations']
    demand(pad['kind'] == 'pad', 'the part does not start with a pad')
    demand(not any(op['kind'] == 'body' for op in rest), 'a further body')
    demand(pad['plane'] == 'XY' and pad['from'] == 0, 'the plate does not start on XY')
    demand(all(op.get('plane', 'XY') == 'XY' for op in rest), 'a feature from another side')
    size = centred(pad['profile'])
    demand(size is not None, 'the plate is not a centred rectangle')
    height = pad['to']
    design = generator.pad(*size, height)
    demand(all(op['kind'] == 'hole' for op in rest[1:]), 'more than one pocket')
    if rest and rest[0]['kind'] == 'pocket':
        op = rest[0]
        demand(op['plane'] == 'XY' and op['from'] == 0 and op['to'] < height, 'the pocket is not blind from XY')
        window = centred(op['profile'])
        if window:
            design = design.rectangular_pocket(*window, op['to'])
        else:
            demand('circle' in op['profile'] and op['profile']['circle'][:2] == [0, 0], 'the pocket is not centred')
            design = design.pocket(op['profile']['circle'][2], op['to'])
    elif rest:
        demand(rest[0]['kind'] == 'hole', 'a second pad')
    holes = [op for op in rest if op['kind'] == 'hole']
    demand(not any('counterbore' in op for op in holes), 'a counterbored hole')
    demand(not any({'countersink', 'counterdrill', 'taper'} & set(op) for op in holes), 'a hole with a head that is not built here')
    demand(not any('thread' in op for op in holes), 'a threaded hole')
    demand(not any('bottom' in op for op in holes), 'a pointed hole')
    if (len(holes) == 1 and holes[0].get('free') and holes[0]['depth'] is None
            and (len(rest) == 1 or 'circle' in rest[0]['profile'])):
        # K14 on a plain Pad, K19 after a round Pocket. A Pocket otherwise implies offsets.
        op = holes[0]
        design = design.hole(op['x'], op['y'], op['diameter'], positioned=False)
    elif len(holes) > 3 or any(op['x'] == 0 or op['y'] == 0 for op in holes):
        demand(len(holes) == len(rest) and all(op['depth'] is None for op in holes), 'these holes go with a plain plate only')
        design = design.through_pattern([(op['x'], op['y'], op['diameter']) for op in holes])
    else:
        for n, op in enumerate(holes, 1):
            design = (design.hole(op['x'], op['y'], op['diameter'], number=n) if op['depth'] is None
                      else design.blind_hole(op['x'], op['y'], op['diameter'], op['depth'], number=n))
    return design


# ---------------------------------------------------------------- the specification route

def _doc(raw):
    from tools import graft172
    from .check_document import read_regions
    return graft172.Doc(read_regions(raw)[SPEC].payload)


def _opened(raw):
    """A part that is only read: also one that was saved many times and has gaps, and the rows of R19 to R34 (H-187)."""
    from tools import body224, graft172, profile98, rows187
    found = [c['payload'] for c in profile98.catalog(raw)[0] if c['type'] == 'CATPrtCont']
    demand(len(found) == 1, 'it holds no specification of a part')
    doc = graft172.Doc(bytes(found[0]), rows187.Spec)
    from tools import early_names                   # names of faces in the short rows of parts first written long ago (H-190)
    for o, link in early_names.rows([r[:2] for r in doc.rows if r[0].get('opaque')], doc.spec):
        s = o['serial']
        doc.objects[s].pop('opaque')
        doc.objects[s].update(kind=o['kind'], role=o['role'], fields=o['fields'])
        doc.links[s].update(links=link['links'], owner=link['owner'])
        doc.owner[s] = link['owner']
    # Two features of a part can have one name, or none. A plan needs one for each, or a face is taken from the wrong one.
    names, used = {}, {}
    for s, o in doc.objects.items():
        # A solid without a feature stands in the list of a body like one.
        if 'ResultOUT' not in doc.links[s]['links'] and o['kind'] not in body224.MOVES and not (o['kind'] == 'Solid' and doc.objects.get(doc.owner[s], {}).get('kind') in ('MechanicalTool', 'HybridBody')):
            continue
        # The name of a solid without a feature stands in its row, as it is (H-256).
        name = base = doc.alias(s) or (o['role'] if o['kind'] == 'Solid' != o['role'] else f'{o["role"]}.{o.get("extra") or 1}')
        while name in used:
            used[base] += 1
            name = f'{base}_{used[base]}'
        used[name] = 1
        names[s] = name
    plain = doc.called
    doc.called = lambda s: names.get(s) or plain(s)
    return doc


def _value(doc, serial, value, ident):
    """Replacements that give a length a number. An unset length also gets an identifier and a time.

    A length that stands at its default says so with a 1 before its magnitude, a given one with a 3.
    """
    from tools.graft172 import compact
    from tools.sketch178 import encode
    o, _, tokens, _ = doc.rows[doc.index[serial]]
    at = o['value_at']
    if _length(doc, serial) is not None:
        size = 9 if doc.spec[at] == 0xe6 else 1
        pieces = [(at, at+size, encode(value))]
        if o['value_flag'] == 1:
            word = next(t for t in tokens if t.kind == 'word' and t.role == 'magnitude')
            number = next(t for t in tokens if t.kind == 'number' and t.end == word.start-2)
            demand(doc.spec[number.start] == 0x82, 'the default of a length is not in its known form')
            pieces.append((number.start, number.end, compact(3)))
        return pieces, None
    demand(doc.spec[at] == 0xe8 and o['ident'] == 0 and o['value_number'] == 0, 'an unset length is not in its known form')
    own = next(t for t in tokens if t.kind == 'ident' and t.role == 'own')
    second = next(t for t in tokens if t.start == own.end)
    flag = next(t for t in tokens if t.end == at-1)
    made = compact(max(o['second'] for o in doc.objects.values() if isinstance(o.get('second'), int)))
    return [(own.start, own.end, compact(ident)), (second.start, second.end, made),
            (flag.start, flag.end, compact(1)), (at, at+1, encode(value))], ident


def _reals(doc, serial, values):
    from tools.sketch178 import bloc, encode
    _, places = bloc(doc, serial)
    demand(places is not None and len(places) == len(values), 'an element does not hold the numbers of its kind')
    return [(at, at+(9 if doc.spec[at] == 0xe6 else 1), encode(v)) for at, v in zip(places, values)]


def _target(doc, row, name, new):
    """Replacements that lead a link to another object: in the link row, and the identifier the field last saw."""
    from tools.graft172 import compact
    o, link, tokens, ltokens = doc.rows[doc.index[row]]
    a, b = link['spans'][name]
    found = [t for t in ltokens if t.kind == 'serial' and t.role == 'target' and a <= t.start < b]
    demand(len(found) == 1, f'{name} does not lead to one object')
    field = next(f for f in o['fields'] if f['name'] == name)
    pieces = []
    if field['operand'] == doc.objects[found[0].value]['ident'] and field['operand']:
        seen = [t for t in tokens if t.kind == 'ident' and t.role == 'operand' and t.value == field['operand']
                and field['at'] < t.start < field['marker_at']]
        demand(len(seen) == 1, f'the identifier of {name} is not found')
        pieces = [(seen[0].start, seen[0].end, compact(doc.objects[new]['ident']))]
    ends = [(found[0].start, found[0].end, compact(new))]
    # An entry of a list carries the identifier last seen there.
    seen = [t for t in ltokens if t.kind == 'ident' and t.role == 'seen' and t.start == found[0].end]
    if seen and seen[0].value:
        ends.append((seen[0].start, seen[0].end, compact(doc.objects[new]['ident'])))
    return pieces, ends


def _adapt(raw, feature, op, sketch, behind=None):
    """A feature with the limits, plane and sketch of an operation. Returns bytes and the changed rows.

    behind: a feature of the same part whose result this one shall take, for a pad that is not the first.
    """
    from tools import graft172, k24, outline182
    from .check_document import read_regions
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    rows, links = {}, {}
    me = doc.find(feature)
    own = doc.links[me]['links']

    first, second = own['EndLimit'], own['StartLimit']
    put = lambda s, new: rows.setdefault(s, []).extend(new)
    fresh = max(o['ident'] for o in doc.objects.values())+1
    for limit, value in ((first, op['to']), (second, -op['from'])):
        length = doc.links[limit]['links']['Length']
        if value == 0 and _length(doc, length) is None:
            continue
        pieces, ident = _value(doc, length, value, fresh)
        put(length, pieces)
        if ident is not None:
            field = next(f for f in doc.objects[limit]['fields'] if f['name'] == 'Length')
            _, _, tokens, _ = doc.rows[doc.index[limit]]
            seen = next(t for t in tokens if t.kind == 'ident' and field['at'] < t.start < field['marker_at'])
            put(limit, [(seen.start, seen.end, graft172.compact(ident))])
            fresh += 1

    home = doc.find(sketch)
    if op['plane'] not in ('XY', 'frame'):
        support = doc.links[home]['links']['AbsoluteAxis']
        h, v = FRAMES[op['plane']]
        put(support, _reals(doc, support, [*h, *v, 0.0, 0.0, 0.0]))
        plane = next(s for s, o in doc.objects.items() if o['kind'] == 'GSMPlane' and o['role'] == ROLES[op['plane']])
        a, b = _target(doc, support, 'GenerElts', plane)
        put(support, a)
        links.setdefault(support, []).extend(b)

    profile = own['Profile']
    if doc.links[profile]['links']['ProfileList'] != [home]:
        a, b = _target(doc, profile, 'ProfileList', home)
        put(profile, a)
        links.setdefault(profile, []).extend(b)

    if 'circle' in op['profile']:
        x, y, r = op['profile']['circle']
        for s in doc.below(home):
            o = doc.objects[s]
            if o['kind'] == '2DCircle':
                put(s, _reals(doc, s, [x, y, 0.0, r, 0.0, 2*pi, 1.0]))
            elif o['kind'] == '2DPoint':
                put(s, _reals(doc, s, [x, y]))
            elif o['kind'] == 'LENGTH' and o['role'] == 'Radius':
                put(s, _value(doc, s, r, None)[0])
            elif o['kind'] == 'LENGTH' and o['role'] == 'Offset':
                axis = {doc.objects[t]['kind'] for t in doc.serials(doc.links[doc.owner[s]]['links']['elts'])}
                put(s, _value(doc, s, abs(x) if '2DAxis_VDirection' in axis else abs(y), None)[0])

    if behind is not None:
        other = doc.find(behind)
        demand('ResultIN' not in own and 'ResultIN' in doc.links[other]['links'], 'the pad has an input already')
        # The input is the result of the other feature, written as a pocket writes its own input.
        field = next(f for f in doc.objects[me]['fields'] if f['name'] == 'ResultIN')
        data = bytearray(outline182.field_bytes(doc, other, 'ResultIN'))
        theirs = next(f for f in doc.objects[other]['fields'] if f['name'] == 'ResultIN')
        result = next(f for f in doc.objects[other]['fields'] if f['name'] == 'ResultOUT')
        old, new = graft172.compact(theirs['operand'], 5), graft172.compact(result['operand'], 5)
        demand(data.count(old) == 1, 'the input of the pocket is not in its known form')
        put(me, [(field['at'], field['at']+len(outline182.field_bytes(doc, me, 'ResultIN')), bytes(data).replace(old, new))])
        _, link, _, ltokens = doc.rows[doc.index[other]]
        word = outline182.name_token(doc, other, 'ResultIN')
        a, b = link['spans']['ResultIN']
        target = next(t for t in ltokens if t.kind == 'serial' and t.role == 'target' and a <= t.start < b)
        text = doc.spec[word.start:target.start]+graft172.compact(other)+doc.spec[target.end:b]
        behind_out = doc.links[me]['spans']['ResultOUT'][1]
        links.setdefault(me, []).append((behind_out, behind_out, text))

    def made(serial, pieces, spans):
        i = doc.index[serial]
        a, b = spans[i]
        frames = doc.objects[serial]['frames'] if spans is doc.cut.spans else doc.links[serial]['frames']
        return i, graft172.rewrite(doc.spec, a, b, [], frames, None, pieces)

    spec = outline182.rebuild(doc, dict(made(s, p, doc.cut.spans) for s, p in rows.items()),
                              dict(made(s, p, doc.cut.link_spans) for s, p in links.items()))
    return k24.assemble(regions, {SPEC: spec}), set(rows) | set(links)


# The fields of SketchSupport where a sketch stands by its numbers alone, as the section sketch of every Hole does.
ALONE = {'GenerElts': 'e9c0170437', 'SupportElts': 'e9f4170437', 'SupportMode': 'e8d41c3786', 'OriginElts': 'e9f4170437', 'OriginMode': 'e9d41c0437',
         'OrientElts': 'e9f4170437', 'OrientMode': 'e9d41c0437', 'OrientDirection': 'e9d41c0437'}


def _placed(raw, sketch, frame):
    """A sketch led away from its origin plane into a frame: origin, horizontal and vertical direction."""
    from tools import graft172, k24, outline182
    from .check_document import read_regions
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    support = doc.links[sketch]['links']['AbsoluteAxis']
    i = doc.index[support]
    o, link, tokens, _ = doc.rows[i]
    demand('GenerElts' in link['links'] and len(link['frames']) == 2, 'the sketch does not stand on a plane')
    origin, h, v = frame
    pieces = _reals(doc, support, [*h, *v, *origin])
    for f, after in zip(o['fields'], o['fields'][1:]):
        if f['name'] == 'GenerElts':
            # No plane is seen any more. A section sketch has this number here.
            seen = next(t for t in tokens if t.kind == 'ident' and f['at'] < t.start < f['marker_at'])
            pieces.append((seen.start, seen.end, graft172.compact(833)))
        if f['name'] == 'DataBloc':
            at = f['marker_at']
            demand(doc.spec[at] == 0xe0, 'the numbers of the sketch are not in their known form')
            pieces.append((at, at+1, b'\xf4'))
        elif f['name'] in ALONE:
            start = f['marker_at']-1
            stop = after['at']
            # A field ends with one FE, a reference or a list with two.
            tail = b'\xfe' if f['name'] == 'SupportMode' else b'\xfe\xfe'
            pieces.append((start, stop, bytes.fromhex(ALONE[f['name']])+tail))
    a, b = doc.cut.spans[i]
    row = graft172.rewrite(doc.spec, a, b, [], o['frames'], None, pieces)
    word = outline182.name_token(doc, support, 'GenerElts')
    a, b = doc.cut.link_spans[i]
    links = graft172.rewrite(doc.spec, a, b, [], link['frames'], None, [(word.start, link['spans']['GenerElts'][1], b'')])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, {i: row}, {i: links})})


def _drilled(raw, feature, op):
    """A hole led into a frame. Its axis is the normal of the frame, its section sketch stands on the axis."""
    o, h, v = op['frame']
    n = _cross(h, v)
    doc = _doc(raw)
    me = doc.find(feature)
    own = doc.links[me]['links']
    raw = _placed(raw, own['Sketch'], op['frame'])
    at = [o[k]+op['x']*h[k]+op['y']*v[k] for k in range(3)]
    doc = _doc(raw)
    support = doc.links[own['Profile']]['links']['AbsoluteAxis']
    return _rewritten(raw, {support: _reals(doc, support, [*n, *h, *at])})


def _rewritten(raw, rows):
    """A part with pieces of its object rows replaced: serial -> [(start, end, bytes)]."""
    from tools import graft172, k24, outline182
    from .check_document import read_regions
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    new = {doc.index[s]: graft172.rewrite(doc.spec, *doc.cut.spans[doc.index[s]], [], doc.objects[s]['frames'], None, pieces)
           for s, pieces in rows.items()}
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, new)})


def _threaded(raw, feature, thread):
    """A hole with a thread of its own sizes, without a table of standards.

    The same fields as in a smooth hole with other numbers, and its depth and diameter listed as parameters
    of the feature, as in the shipped K16.
    """
    from tools import graft172
    from .check_document import read_regions
    doc = _doc(raw)
    me = doc.find(feature)
    own = doc.links[me]['links']
    kind = next(f for f in doc.objects[me]['fields'] if f['name'] == 'ThreadType')
    demand(kind['value'] == 0 and len(kind['places']) == 1, 'the thread of the hole is not in its known form')
    at = kind['places'][0]
    rows = {me: [(at, at+1, graft172.compact(1))]}
    for name, key in (('ThreadDepth', 'depth'), ('DiameterThread', 'diameter'), ('Pas', 'pitch')):
        rows[own[name]] = _value(doc, own[name], thread[key], None)[0]
    raw = _rewritten(raw, rows)
    for name in ('ThreadDepth', 'DiameterThread'):
        regions = read_regions(raw)
        doc = graft172.Doc(regions[SPEC].payload)
        own = doc.links[me]['links']
        sample = next(s for s in doc.below(me) if doc.objects[s]['kind'] == 'MFparameter' and doc.links[s]['links'].get('MAvalue') == own['Diameter'])
        raw, _, _ = graft172.append(raw, regions, doc, doc, [sample], {me: me, own['Diameter']: own[name]}, {}, {me: me})
    return bytes(raw)


_CACHE = {}


def _donor(kind):
    """A generated part to take a feature from. The same for every call."""
    if kind not in _CACHE:
        from . import generator, mounting
        from .product import Identity
        uid = Identity(1798797137, 5001)
        plate = generator.pad(120, 80, 20)
        if kind == 'window':
            raw = plate.rectangular_pocket(30, 20, 8).build(identity=uid)[0]
        elif kind == 'centre':
            raw = plate.pocket(15, 8).build(identity=uid)[0]
        else:
            x, y = {'free': (50, 35), '++': (50, 35), '+-': (50, -35), '-+': (-50, 35), '--': (-50, -35)}[kind]
            sketch = lambda name, shape, size, **at: dict(name=name, shape=shape, dimensions=size, **at)
            raw = mounting.compile_design(mounting.parse_design(json.dumps(dict(
                unit='mm', plane='XY',
                sketches=[sketch('outline', 'rectangle', [200, 120]), sketch('window', 'rectangle', [20, 16]),
                          sketch('circleA', 'circle', [7], x=x, y=y)],
                operations=[dict(name='base', kind='Pad', sketch='outline', previous=None, length=20),
                            dict(name='recess', kind='Pocket', sketch='window', previous='base.ResultOUT', length=6),
                            dict(name='cutA', kind='Pocket', sketch='circleA', previous='recess.ResultOUT', length=9)]))),
                uid, radial_chain=True, positioned=kind != 'free')[0]
        _CACHE[kind] = raw
    return _CACHE[kind]


def _round(x, y):
    """Which generated circle has the constraints for a centre: on the origin, on an axis, or in a quadrant."""
    if x == y == 0:
        return 'centre'
    return 'free' if x == 0 or y == 0 else ('+' if x > 0 else '-')+('+' if y > 0 else '-')


def _outlined(raw, sketch, profile, smooth=True):
    """The sketch with a closed outline of lines and arcs, and a tangency where one runs smoothly into the other."""
    from tools import graft172, outline182
    shape = _halved(profile)
    n = len(shape['points'])
    first = next((i for i, e in enumerate(shape['edges']) if e[0] == 'line'), 0)           # arcs alone start with the first of them
    kept = [[k, *(r if r in ('H', 'V') else (r-first) % n if type(r) is int else f'{r[0]}{(int(r[1:])-first) % n}' for r in refs)]
            for k, *refs in shape.pop('constraints', ())]
    shape = {k: v[first:]+v[:first] for k, v in shape.items()}
    edges = [dict(kind=e[0], start=i, end=(i+1) % n, **({'via': tuple(e[1:])} if e[0] == 'arc' else {}))
             for i, e in enumerate(shape['edges'])]
    try:
        raw = outline182.strip(raw, sketch)[0]
    except graft172.Refused as exc:
        demand('nothing but ties' in str(exc), str(exc))
    raw = outline182.outline(raw, sketch, [tuple(p) for p in shape['points']], edges, _donor('centre'))[0]
    if smooth:
        try:
            raw = outline182.tangent(raw, sketch)[0]
        except graft172.Refused as exc:
            demand('without a tangency' in str(exc), str(exc))
    return _held(_settled(raw, sketch), sketch, shape, kept)


def _held(raw, sketch, shape, kept):
    """The outline with its constraints. One that no row at hand fits is left out: the geometry stays where it is."""
    from tools import constrain186, graft172
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
    for kind, *refs in kept:
        doc = _doc(raw)
        drawn = constrain186.Sketch(doc, doc.find(sketch))
        i = refs[0] if type(refs[0]) is int else int(refs[0][1:])
        a, b = shape['points'][i], shape['points'][(i+1) % len(shape['points'])]
        ends = {s: drawn.end_points(s) for s in drawn.lines}
        ends.update({s: (drawn.points[c['start']], drawn.points[c['end']]) for s, c in drawn.circles.items()})
        edge = next((s for s, (p, q) in ends.items() if (near(p, a) and near(q, b) or near(p, b) and near(q, a))
                     and (s in drawn.lines) == (shape['edges'][i][0] == 'line')), None)
        demand(edge is not None, 'an edge of the outline is not found again')
        if kind == 'distance':
            point = drawn.circles[edge]['point'] if refs[0][0] == 'c' and edge in drawn.circles else \
                next((s for s, p in sorted(drawn.points.items()) if near(p, a)), None)
            named = [point, refs[1]]
            source = '++'
        else:
            named, source = [edge], 'centre' if kind == 'radius' else 'window'
        try:
            raw = constrain186.add(raw, sketch, kind, named, _donor(source))[0]
        except graft172.Refused:
            continue
    return raw

def _settled(raw, sketch):
    """The list of constraints holds the highest identifier it names (H-187), or nothing where it is empty.

    Taking constraints out leaves the identifier of one that is gone. It could be given to another object.
    """
    from tools import graft172, k24, outline182
    from .check_document import read_regions
    regions = read_regions(raw)
    doc = graft172.Doc(regions[SPEC].payload)
    solve = doc.links[doc.find(sketch)]['links']['SolveManager']
    i = doc.index[solve]
    o, link, tokens, _ = doc.rows[i]
    left = doc.serials(link['links'].get('Constraints', []))
    field = next(f for f in o['fields'] if f['name'] == 'Constraints')
    highest = max((doc.objects[c]['ident'] for c in left), default=0)
    if field['operand'] == highest:
        return raw
    seen = next(t for t in tokens if t.kind == 'ident' and field['at'] < t.start < field['marker_at'])
    a, b = doc.cut.spans[i]
    row = graft172.rewrite(doc.spec, a, b, [], o['frames'], None,
                           [(seen.start, seen.end, graft172.compact(highest))])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, {i: row})})


def _hole(op, height):
    """A generated part with the hole at its place -> (bytes, name of the feature)."""
    from . import counterbore, generator
    from .construct import Block
    from .product import Identity
    x, y, d, depth = op['x'], op['y'], op['diameter'], op['depth']
    side = 4*(max(abs(x), abs(y))+d)+1
    if 'counterbore' in op:
        wide, deep = op['counterbore']
        long = depth or max(height, 2*deep)
        raw = counterbore.create(Block(side+4*wide, side+4*wide, long+1), counterbore.Counterbore(x, y, d, long, wide, deep), Identity(1798797137, 5002))
        name = 'Bore_Counterbored'
        if depth is None:
            raw = _ended(raw, name, None)
    elif depth is not None and x and y:
        raw = generator.pad(side, side, max(height, depth+1)).blind_hole(x, y, d, depth, number=1).build()[0]
        name = 'Bore_Blind'
    else:
        stock = generator.pad(side, side, height)
        design = stock.axis_hole(x, y, d) if x == 0 or y == 0 else stock.hole(x, y, d, positioned=True)
        raw, name = design.build()[0], 'Bore_Through'
        if depth is not None:
            raw = _ended(raw, name, depth)
    return raw, name


def _dimensioned(raw, feature):
    """The place of a hole held by its distances to both axes, where the part it was made from left it free."""
    from tools import constrain186, graft172, sketch178
    doc = _doc(raw)
    home = doc.links[doc.find(feature)]['links']['Sketch']
    found = sketch178.Sketch(doc, home)
    if found.constraints or len(found.points) != 1:
        return raw
    made, name = raw, doc.alias(home)
    try:
        for axis in ('V', 'H'):
            made = constrain186.add(made, name, 'distance', [*found.points, axis], _donor('++'))[0]
    except graft172.Refused:
        return raw                                  # it stays where it is, and the report says that nothing holds it
    return made


def _placed_by(doc, home):
    """`free` where nothing holds the place of a hole, `held` where its distances to both axes of its sketch do, else None."""
    from tools import sketch178
    try:
        found = sketch178.Sketch(doc, home)
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    if not found.constraints:
        return 'free'
    axes = {doc.objects[n]['kind'][7:8] for c in found.constraints.values() if c['values'] for n in c['names'] if doc.objects.get(n, {}).get('kind', '').startswith('2DAxis_')}
    return 'held' if axes == {'H', 'V'} else None


def _with_bottom(raw, feature):
    """The kind of bottom of the thread as 0. The generated holes leave it empty, no Hole in 771 public parts does (H-188)."""
    doc = _doc(raw)
    me = doc.find(feature)
    fields = doc.objects[me]['fields']
    i = next(i for i, f in enumerate(fields) if f['name'] == 'ThdBottomType')
    if fields[i]['value'] is not None:
        return raw
    form = next(i for i, f in enumerate(fields) if f['name'] == 'BottomType')
    # Behind its name the field takes the form of BottomType, which is a 0 of the same kind.
    after = lambda i: doc.spec[fields[i]['marker_at']-1:fields[i+1]['at']]
    demand(after(i)[:1] == b'\xe9' and after(form)[:1] == b'\xe8', 'the bottom of the thread is not in its known form')
    return _rewritten(raw, {me: [(fields[i]['marker_at']-2, fields[i+1]['at'], b'\x82'+after(form))]})


def _ended(raw, feature, depth):
    """A hole with another end: a depth, or up to the last face where there is none."""
    from tools.graft172 import compact
    doc = _doc(raw)
    limit = doc.links[doc.links[doc.find(feature)]['links']['StartLimit']]['links']
    kind, now = limit['Type'], doc.objects[limit['Type']]['value']
    a, b = doc.cut.spans[doc.index[kind]]
    demand(doc.spec[b-3:b] == compact(now)+b'\x81\x49' and now in (0, 1, 3), 'the kind of end of the hole is not in its known form')
    rows = {kind: [(b-3, b-2, compact(3 if depth is None else 0))]}
    if depth is not None:
        rows[limit['Length']] = _value(doc, limit['Length'], depth, None)[0]
    return _rewritten(raw, rows)


def _pointed(raw, feature, angle):
    """A hole with a V bottom of this angle. Its depth reaches the shoulder, as CATIA measures it (H-201)."""
    from tools.graft172 import compact
    doc = _doc(raw)
    me = doc.find(feature)
    form = next(f for f in doc.objects[me]['fields'] if f['name'] == 'BottomType')
    demand(form['value'] == 0 and len(form['places']) == 1, 'the bottom of the hole is not in its known form')
    at = form['places'][0]
    turn = doc.links[doc.links[me]['links']['StartLimit']]['links']['BottomAngle']
    return _rewritten(raw, {me: [(at, at+1, compact(1))], turn: _value(doc, turn, angle, None)[0]})


def _feature(op, height):
    """A part that holds the operation as one feature -> (bytes, name of the feature, name of its sketch)."""
    from . import generator
    if op['kind'] == 'hole':
        raw, name = _hole(op, height)
        raw = _with_bottom(raw, name)
        if not op.get('free') and op['x'] and op['y']:
            raw = _dimensioned(raw, name)
        if 'bottom' in op:
            raw = _pointed(raw, name, op['bottom'])
        if op.get('plane', 'XY') != 'XY':
            raw = _drilled(raw, name, op if 'frame' in op else dict(op, frame=[[0.0]*3, *map(list, FRAMES[op['plane']])]))
        return (_threaded(raw, name, op['thread']) if 'thread' in op else raw), name, None
    circle = op['profile'].get('circle')
    if circle:
        raw, sketch, pocket = _donor(_round(*circle[:2])), 'Sketch_Circle', 'Pocket_Circle'
        if op.get('bare'):                          # nothing holds the circle, which becomes an ellipse
            from tools import outline182
            raw = _settled(outline182.strip(raw, sketch)[0], sketch)
    else:
        size = None if op.get('bare') else centred(op['profile'])
        pocket = 'Pocket_Rect'
        sketch = 'Sketch_Rect'
        raw = _donor('window')
        if size and min(size) >= 0.02:
            raw = generator.pad(3*size[0], 3*size[1], 20).rectangular_pocket(*size, 8).build()[0]
        else:
            raw = _outlined(raw, sketch, op['profile'], not op.get('bare'))
    if op['kind'] == 'pocket':
        raw, _ = _adapt(raw, pocket, op, sketch)
    else:
        raw, _ = _adapt(raw, 'Pad_Block', op, sketch, behind=pocket)
        pocket = 'Pad_Block'
    if 'frame' in op:
        raw = _placed(raw, _doc(raw).find(sketch), op['frame'])
    return raw, pocket, sketch


def _moved(raw, donor, feature, names):
    """A transplant with every check of its own, or a refusal."""
    from tools import graft172
    made, _ = graft172.transplant(raw, donor, feature, names)
    found = graft172.check(raw, donor, made, feature, names)
    wrong = [k for k, v in found['checks'].items() if not v]
    demand(not wrong, 'the written feature fails a check: '+', '.join(wrong))
    return bytes(made)


def _base(op):
    """A plain block whose pad is given the first operation. Its stored solid is taken out at the end, by _agreed.

    The sketch comes from a donor, with its constraints, and takes the place of the sketch of the block.
    """
    from . import generator
    from tools import graft172, remove183
    a, b, c, d = bounds(op['profile'])
    size = (max(2*max(abs(a), abs(c)), 0.1), max(2*max(abs(b), abs(d)), 0.1)) if op['plane'] == 'XY' else (100, 100)
    raw = generator.pad(*size, max(op['to'], 0.1) if op['plane'] == 'XY' else 20).build()[0]
    donor, _, sketch = _feature(dict(op, kind='pocket'), 20)
    raw = _moved(raw, donor, sketch, {sketch: 'Profile_1'})
    raw, changed = _adapt(raw, 'Pad_Block', dict(op, plane='XY') if 'frame' in op else op, 'Profile_1')
    doc = _doc(raw)
    raw, _ = remove183.remove(raw, doc.below(doc.find('Sketch_Block')))
    me = _doc(raw).find('Pad_Block')
    return bytes(graft172.mark(raw, changed | {me}, never_built={me})[0])


def _renamed(raw, names):
    """Other names for objects of the tree: old -> new."""
    from tools import graft172, k24, outline182
    from .check_document import read_regions
    regions = read_regions(raw)
    spec = regions[SPEC].payload
    known = set(graft172.Doc(spec).words)
    fresh = [n for n in names.values() if n not in known]
    if fresh:
        spec = _with_words(spec, fresh)
    doc = graft172.Doc(spec)
    rows = {}
    for old, new in names.items():
        i = doc.index[doc.find(old)]
        o, _, tokens, _ = doc.rows[i]
        field = next(f for f in o['fields'] if f['name'] == 'MMAlias')
        word = next(t for t in tokens if t.kind == 'word' and t.start == field['places'][0])
        a, b = doc.cut.spans[i]
        rows[i] = graft172.rewrite(spec, a, b, [], o['frames'], None,
                                   [(word.start, word.end, graft172.word_ref(doc.words.index(new)))])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, rows)})


def _with_words(spec, words):
    """The specification with words added to its dictionary."""
    from tools import graft172, rows172
    doc = graft172.Doc(spec)
    cut = doc.cut
    after = rows172.Row(spec, cut.directory+6, cut.dictionary_end, [])
    rows172.older162.Reader.compact(after)
    body = graft172.compact(len(cut.words)+len(words))+spec[after.p:cut.dictionary_end]+b''.join(map(graft172.entry, words))
    return spec[:cut.directory]+graft172.framed(2, body)+spec[cut.dictionary_end:]


BLOCK = 8                          # features that move into a large part together, or the root of their number


def _specification(plan, told=None):
    told = [] if told is None else told
    from tools import graft172
    from tools import body224, curve224, held224, limits224, native212, params224, plane224, solid256
    # Sketches on planes and faces of the plan are written on XY and led there at the end.
    whole, placed = plane224.split(plan['operations'])
    # A shaft is first written as a pad with the same outline. It lends the sketch and gives way at the end.
    lent = ('shaft', 'groove', 'rib', 'slot')
    stand = lambda op: dict(kind='pad' if op['kind'] in ('shaft', 'rib') else 'pocket', name=op['name'], profile=op['profile'], **{'from': 0.0, 'to': 1.0}, **{k: op[k] for k in ('plane', 'frame') if k in op})
    ops = [curve224.plain(limits224.numbers(new)) for op in whole if op['kind'] not in (*NATIVE, 'add', 'remove', 'intersect') or op['kind'] in lent
           for new in ([stand(op)] if op['kind'] in lent else [solid256.stand(op)] if op['kind'] == 'solid' else [op])+([curve224.lent(op)] if 'path' in op else [])+curve224.within(op)]
    if ops[0]['kind'] == 'body':                # the block the part begins with is its first pad, which goes to its body at the end
        ops[:2] = ops[1::-1]
    top = max([1.0]+[op['to'] for op in ops if op['kind'] not in ('hole', 'body') and op['plane'] == 'XY'])
    step = None
    try:
        # Plain running names while building: the checks of a transplant compare names without their numbers.
        step = ops[0]['name']
        raw = _base(ops[0])
        names = {'Pad_Block': ops[0]['name'], 'Profile_1': 'Sketch.'+ops[0]['name']}
        # Each step reads all that is there, several times. So in a large part the features come in blocks: each block is built
        # behind the first feature alone, and then moves into the part as one.
        start, block, behind = raw, [], []
        size = max(BLOCK, int(len(ops)**.5)) if len(ops) > 2*BLOCK else 1

        def home():
            nonlocal raw, block
            if behind:
                raw = _moved(raw, block, list(behind), {})
                behind.clear()
            block = start
        home()
        for n, op in enumerate(ops[1:], 2):
            step = op['name']
            if op['kind'] == 'body':
                home()
                raw = body224.begin(raw, f'Body_{n}')
                names[f'Body_{n}'] = op['name']
                continue
            donor, feature, sketch = _feature(op, top)
            called = {feature: f'Step_{n}', **({sketch: f'Profile_{n}'} if sketch else {})}
            if size == 1:
                raw = _moved(raw, donor, feature, called)
            else:
                block = _moved(block, donor, feature, called)
                behind.append(f'Step_{n}')
                if len(behind) == size:
                    home()
            names[f'Step_{n}'] = op['name']
            if sketch:
                names[f'Profile_{n}'] = 'Sketch.'+op['name']
        home()
        step = None
        raw = _renamed(raw, names)
        raw = native212.extend(raw, placed, current=plan.get('current'), more=lambda rows: (plane224.add(rows, plan['operations']), curve224.settle(rows, placed), held224.add(rows, placed), told.extend(params224.add(rows, plan)), told.append(dict(unsure=len(rows.unsure)))))
    except (ValueError, KeyError, StopIteration, graft172.Stop) as exc:
        raise Refused((f'{step}: ' if step else '')+str(exc)) from exc
    return raw



# ---------------------------------------------------------------- reading

def read(raw):
    """The plan of a part, and what of it could not be expressed: (plan, notes).

    A feature that is switched off in the part stays one (`off`). Where it is not read, `left_out` of the plan names it:
    it changes no solid. `current` is the operation the work object stands at, where more follows. `places` says for each face or
    edge that an operation works on where it lay when it was picked, and `after` which operation, if the solid was moved since.
    """
    from tools import graft172
    try:
        doc = _opened(raw)
    except (ValueError, KeyError, IndexError, StructError) as exc:
        raise Refused(f'this part does not read: {exc}') from exc
    main = doc.links[doc.part()]['links'].get('MainTool')
    demand(isinstance(main, int), 'the part has no main body')
    from tools import body224, plane224
    chain, marks, bodies, notes, last = body224.layout(doc, main)
    out, left, current = [], [], None
    extra, why, owner, homes, moves = {}, {}, {}, {}, {}

    def changed(how, start):
        """Operations in another form. What is kept beside them goes along."""
        for k in range(start, len(out)):
            old, out[k] = out[k], how(out[k])
            if id(old) in moves:
                moves[id(out[k])] = moves.pop(id(old))
    from tools import forms224, native212
    doc.places = native212.Places(raw, doc.spec)
    if any(doc.objects[s]['kind'] not in ('Pad', 'Pocket', 'Solid', *body224.MOVES) for s in chain if s not in marks):
        try:
            extra, why = native212.read(raw, bodies, doc.spec, doc.called, doc)
        except (ValueError, KeyError, StopIteration, TypeError, IndexError, StructError) as exc:
            notes.append(f'features other than pads, pockets and holes are not read: {exc}')
    count, taken, turned, sketched, parts = [], {doc.called(s) for s in chain}, set(), [], {}
    features = []
    for s in chain:
        if s in marks:
            out.append(marks[s])
            current = out[-1]['name'] if s == last else current
            continue
        before = len(out)
        kind, name = doc.objects[s]['kind'], doc.called(s)
        idle = body224.off(doc, s)
        said = left if idle is True else notes              # what is off and not read changes nothing
        try:
            if kind == 'Solid':
                out.append(_imported(raw, s, name))
            elif kind in ('Pad', 'Pocket'):
                out += _read_prism(doc, s, kind.lower(), name)
            elif kind == 'Hole':
                out += _read_hole(doc, s, name, extra.get(s))
            elif kind in body224.MOVES:
                out += body224.moved(doc, s, name)
            elif s in extra:
                new = extra[s]
                if 'items' in (new[0] if isinstance(new, list) else new):
                    new = _repeated(new[0] if isinstance(new, list) else new, out, homes, chain.index(s) and chain[chain.index(s)-1], idle)
                if kind in ('Shaft', 'Groove'):
                    new, to = forms224.turned(doc, s, new, name)
                    moves.update({id(op): to for op in new})
                    for op in new if not any('either' in op or 'thin' in op for op in new) else ():
                        op.update(forms224.doubt([(q['profile'], q.get('inner', ())) for q in new]))
                out += new if isinstance(new, list) else [new]
            else:
                said.append(f'{name}: {why.get(s) or kind+" is not read yet"}')
        except (Refused, graft172.Refused, native212.Refused) as exc:
            said.append(f'{name}: {exc}')
        except (ValueError, KeyError, StopIteration, TypeError, IndexError, AttributeError, ArithmeticError, StructError):
            said.append(f'{name}: its rows are not read')
        if len(out) > before and kind != 'Solid' and forms224.short(doc, s):
            changed(lambda op: forms224.either(op, [{}]), before)      # what its short row says is missing
        if any(map(body224.shifts, out[:before])):
            changed(lambda op: body224.behind(op, kind == 'Hole' and _ends(doc, s, 4, 5)), before)
        if idle is not False:
            changed(lambda op: body224.idle(op, idle), before)
        # A sketch with several outlines gives several operations. The further ones take names no feature has.
        for op in out[before+1:]:
            base, k = name, 2
            while op['name'] in taken:
                op['name'], k = f'{base}_{k}', k+1
            taken.add(op['name'])
        for op in out[before:]:
            if op.pop('turned', None):
                turned.add(op['name'])
            if 'domain' in op:
                parts[op['name']] = op.pop('domain')
        if len(out) > before:
            if kind in ('Pocket', 'Hole') and idle is not True and _ends(doc, s, 6) and not all('next' in op for op in out[before:]):
                notes.append(f'{name}: it ends up through next in the part. Here it cuts through everything. The stored solid decides')
            count.append((s, len(out)-before))
            if kind in ('Pad', 'Pocket', 'Shaft', 'Groove', 'Hole'):
                sketched.append((s, kind, [op['name'] for op in out[before:]]))
            features.append((s, kind, [op['name'] for op in out[before:]]))
            owner.update({id(op): name for op in out[before:]})
            homes.update({id(op): s for op in out[before:]})
        if s == last and out:
            current = out[-1]['name']
    _since(doc, out, {**{s: op['name'] for s, op in marks.items() if op['kind'] != 'body'}, **{homes[id(op)]: op['name'] for op in out if id(op) in homes}})
    out, lost = _related(out, owner, moves, left, turned, parts)
    out, empty = body224.tidy(plane224.standing(raw, doc, out, homes, owner, turned))
    more = dict(left_out=left) if left else {}
    # A result that is not marked as up to date waits for an Update (H-149). Then the stored solid is not that of the features.
    if any(f['name'] == 'ResultOUT' and f['marker'] & native212.OUTPUT and not f['marker'] & native212.SYNCED for s in chain if marks.get(s, {}).get('kind') not in ('body', 'plane') and body224.off(doc, s) is not True for f in doc.objects[s]['fields']):
        more['pending'] = True
    if current and any(op['name'] == current for op in out):
        more['current'] = current
    # Where the faces and edges of an operation lay when they were picked. Beside the operations, because it says nothing new of them.
    for op in out:
        if op['kind'] == 'chamfer' and len(op['places']) == len(op['edges']) and all(at and 'first' in at for at in op['places']):
            op['first'] = [at.pop('first') for at in op['places']]      # both faces keep their order from here on
        elif op['kind'] == 'chamfer' and 'either' not in op:
            [at.pop('first', None) for at in op['places'] if at]
            op['places'] = [at or None for at in op['places']]
    more.update(_sketches(doc, sketched, {op['name'] for op in out}))
    # Formulas stand beside the operations, which hold the numbers they give. `formulas` counts those that have no counterpart here.
    from tools import params224
    planes = [(s, 'GSMPlane', [op['name']]) for s, op in marks.items() if op['kind'] == 'plane']
    try:
        given, unsaid = params224.read(doc, features+planes, more.get('sketches', {}))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        # They stand beside the features, and a part opens without them. All of its formulas are counted as not read.
        given, unsaid = {}, max(1, sum(o['kind'] == 'RelationExpFct' for o in doc.objects.values()))
    more.update(given, **({'formulas': unsaid} if unsaid else {}))
    places = {op['name']: found for op in out for found in [op.pop('places', None)] if found and any(found)}
    if places:
        more['places'] = places
    notes += forms224.told(out)+lost+empty
    if not out and not notes and not left:
        out = _other_shown(raw, doc, notes)
    return dict(schema=SCHEMA, name=doc.called(doc.part()), operations=out, **more), notes if out or notes or left else [_bare(raw, doc)]


def _since(doc, ops, made):
    """Each place gets `after`, the operation that gave the solid it lay in, where the plan moves a solid or has several bodies. What
    moved it since takes the points along. Where that solid belongs to nothing that is read, the place is none. made: serial -> name."""
    from tools import body224
    several = any(body224.shifts(op) or op['kind'] == 'body' for op in ops)
    for op in ops:
        for n, spot in enumerate(op.get('places') or ()):
            if spot and 'result' in spot:
                s, rest = spot['result'], {k: v for k, v in spot.items() if k != 'result'}
                name = made.get(s) or made.get(doc.owner.get(s))
                op['places'][n] = rest if not several else dict(rest, after=name) if name else {k: v for k, v in rest.items() if k != 'on'} or None


def _sketches(doc, features, names):
    """`sketches` holds the sketches that have constraints, as the part draws them, and `drawn` the one of each operation.

    Beside the operations, as `places` is: an outline is the same solid with them and without."""
    from tools import ties224
    sketches, drawn = {}, {}
    for s, kind, made in features:
        own = doc.links[s]['links']
        try:
            home = [own['Sketch']] if kind == 'Hole' else doc.serials(doc.links[own['Profile']]['links'].get('ProfileList'))
            if len(home) != 1 or doc.objects[home[0]]['kind'] not in ('PRTSketch', 'Sketch'):
                continue
            key = str(home[0])
            if key not in sketches:
                _curves(doc, home[0])                       # reads the rows of all sketches, once
                sketches[key] = ties224.of(doc.curves, home[0])
        except (ValueError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, StructError):
            continue
        if sketches[key]:
            drawn.update({name: key for name in made if name in names})
    held = {k: v for k, v in sketches.items() if v and k in drawn.values()}
    return dict(sketches=held, drawn=drawn) if held else {}


def _other_shown(raw, doc, notes):
    """The solid of a row of another workbench, such as a loft, a cable or a ship plate, where no body holds a feature or a
    solid. The history says which row it belongs to. Nothing in it can be edited here, so it is a solid like an imported one."""
    from tools import solid224
    stored = solid224.stored(raw)
    rows = stored.rows_shown()
    if not rows:
        return []
    o = doc.objects.get(rows[0], {})
    name = doc.alias(rows[0]) if o else None
    name = name or (f'{o["role"]}.{o.get("extra") or 1}' if o else 'Solid.1')
    try:
        return [dict(kind='solid', name=name, solid=stored.shown())]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        notes.append(f'{name}: a solid without features, which is not read: {exc}')
        return []


def _bare(raw, doc):
    """What a part holds that has neither a feature nor a solid in its bodies."""
    from tools import solid224
    if solid224.stored(raw).holds():
        return 'the part shows a solid that none of its bodies names, and it holds no feature that is read'
    sketches = sum(o['kind'] in ('PRTSketch', 'Sketch') for o in doc.objects.values())
    others = any(o['kind'].startswith('GSM') and o['role'] not in ROLES.values() for o in doc.objects.values() if o['kind'] not in ('GSMTool', 'GSMInternal'))
    held = [f'{sketches} sketch{"es" if sketches > 1 else ""}']*bool(sketches)+['wireframe or surfaces']*others
    return 'the part holds no solid and no feature'+(f', only {" and ".join(held)}' if held else '. It is empty')


def _imported(raw, s, name):
    """A solid without a feature, with its faces as `solid` gives them. It has no history in CATIA either."""
    from tools import solid224
    try:
        return dict(kind='solid', name=name, solid=solid224.stored(raw).of(s))
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise Refused(f'a solid without features, which is not read: {exc}') from exc


def _repeated(op, out, homes, before, idle=False):
    """What a pattern or mirror repeats, by name. The one feature right before it needs no name. None at all is the whole solid."""
    from tools import forms224
    items = op.pop('items')
    if items is None:
        return dict(op, features=[]) if op['kind'] != 'mirror' else op
    names = []
    for s in items:
        made = [q for q in out if homes.get(id(q)) == s]
        demand(made, 'what it repeats is not read')
        demand(idle is True or not any(q.get('off') for q in made), 'what it repeats is switched off')
        demand(all(q['kind'] in (*forms224.REPEATS, 'fillet', 'chamfer', 'rectpattern', 'circpattern', 'userpattern') for q in made), f'it repeats a {made[0]["kind"]}')
        # A pattern of a pattern repeats what that one began with as well, by the stored solid: seven holes and not six (H-196).
        for q in made:
            if q['kind'] in ('rectpattern', 'circpattern', 'userpattern'):
                if q.get('features') == []:             # that one repeats the whole body, so this one does if nothing came after
                    demand(q is out[-1] and len(items) == 1, 'it repeats a pattern of the whole body')
                    return dict(op, features=[])
                names += q.get('features') or [out[out.index(q)-1]['name']]
        names += [q['name'] for q in made]
    last = out[-1]
    alone = op['kind'] in ('rectpattern', 'circpattern') and items == [before] and names == [last['name']]
    return op if alone else dict(op, features=names)


def _about(op, place, profile, name, inner=()):
    """A Shaft or Groove with its sketch. About a line, the sketch gets a frame whose vertical axis is that line."""
    op, to = _turning(op, place, name)
    return dict(op, profile=led(profile, to), **({'inner': [led(q, to) for q in inner]} if inner else {}))


def _turning(op, place, name):
    """The feature in the frame that its axis gives it, and how a point of the sketch gets there."""
    if 'line' not in op:
        return dict(op, **place), lambda q: list(q[:2])
    o, h, v = place.get('frame') or [[0.0]*3, *map(list, FRAMES[place['plane']])]
    n, (p, d) = _cross(h, v), op['line']
    dot = lambda a, b: sum(x*y for x, y in zip(a, b))
    demand(abs(dot(d, n)) < 1e-6 and abs(dot([a-b for a, b in zip(p, o)], n)) < 1e-4, f'{name}: its axis does not lie in its sketch')
    t = dot([a-b for a, b in zip(o, p)], d)
    at, side = [a+t*b for a, b in zip(p, d)], _cross(d, n)

    def to(q):
        w = [o[k]+q[0]*h[k]+q[1]*v[k]-at[k] for k in range(3)]
        return [dot(w, side), dot(w, d)]
    return dict({k: x for k, x in op.items() if k != 'line'}, plane='frame', frame=[at, side, list(d)], axis='V'), to


def _ends(doc, s, *types):
    own = doc.links[s]['links']
    return any((doc.objects[doc.links[own[k]]['links']['Type']].get('value') or 0) in types for k in ('EndLimit', 'StartLimit') if isinstance(own.get(k), int) and isinstance(doc.links[own[k]]['links'].get('Type'), int) and doc.objects[own[k]]['kind'] in ('Limit', 'HoleLimit'))


def _related(ops, owner, moves=None, left=None, turned=(), parts=None):
    """Dress-ups keep only what they can refer to. A feature with several outlines became several operations: a side belongs to one
    of them, and its two ends to all. What has no name here keeps its place, and is lost without one.
    moves: id of a Shaft or Groove -> how a point of its sketch gets into its frame, for the names of its sides. turned: see _side.
    parts: operation -> the domain of a MultiPad it is, which names of its ends hold."""
    out, lost, moves, parts = [], [], moves or {}, parts or {}

    def led(ref, op):
        """Everything here that is this face."""
        there = [q for q in out if op.get('off') or not q.get('off')]       # a feature that is off made no face
        found, more = [], ref.get('more', False)
        for one in [{k: v for k, v in ref.items() if k not in ('also', 'more')}, *ref.get('also', ())]:
            if 'between' in one:                    # a face that rounds or cuts the edge between two others
                try:
                    two = [joined(led(t, op)) for t in one['between']]
                    hits = [dict(feature=q['name'], between=two) for q in there if owner.get(id(q)) == one['feature'] and q['kind'] in ('fillet', 'chamfer')]
                except Refused:
                    hits = []
            else:
                copy, domain = {'copy': one['copy']} if 'copy' in one else {}, one.get('domain')
                hits = [dict(t, **copy) for other in there if owner.get(id(other)) == one.get('feature') and domain in (None, parts.get(other['name'])) for t in [_side(one, other, turned, moves.get(id(other)))] if t]
                hits = hits if not copy or any(q['name'] == copy['copy'][0] for q in there) else []
            found += hits
            more = more or not hits and not gone(one, op)
        if found:
            return [dict(found[0], **({'more': True} if more else {})), *found[1:]]
        raise Refused(f'{op["name"]}: it works on a face of {ref["feature"]} that is {"switched off" if gone(ref, op) else "not read"}' if 'feature' in ref else f'{op["name"]}: it works on a face without a name')

    joined = lambda found: dict(found[0], also=found[1:]) if len(found) > 1 else found[0]

    def known(ref, op):
        try:
            return [joined(led(ref, op))]
        except Refused:
            return []
    # Those that are off and not read stand in `left`, each with why.
    gone = lambda ref, op: not op.get('off') and (any(why.startswith(f'{ref.get("feature")}: ') for why in left or ()) or any(q.get('off') and (owner.get(id(q)) == ref.get('feature') or q['name'] in ref.get('copy', ())) for q in out))

    def picked(refs, spot, op):
        """The names of one selection, or none where its place has to do. A face of what is switched off lies nowhere."""
        try:
            return [led(t, op) for t in refs]
        except Refused:
            if not (spot or {}).get('on') or any(gone(t, op) for t in refs):
                raise
            return []

    def wholes(refs, places, op, wrap):
        """Whole faces. The ends of several outlines are so many faces, unless one piece is meant. One face that several became is one."""
        kept, spots = [], []
        for ref, spot in zip(refs, places or [None]*len(refs)):
            found = next(iter(picked([ref], spot, op)), [{}])
            found = found if ref.get('face') in ('start', 'end') and not ref.get('also') and not (spot or {}).get('one') else [joined(found)]
            kept += [wrap(t) for t in found]
            spots += [spot]*len(found)
        return kept, spots
    for op in ops:
        new = op
        if 'upto' in op:
            new = dict(op, upto={k: dict(v) for k, v in op['upto'].items()})
            for v in new['upto'].values():          # the face that lies where the limit is. Without one the place stands alone
                try:
                    found = led(v.pop('face'), op) if 'face' in v else []
                    found = [q for q in found if _lies(q, v['at'], out) and ('copy' not in q or len(found) == 1)]
                    v.update(face=joined(found)) if found else None
                except Refused:
                    pass
        if op['kind'] in ('fillet', 'chamfer', 'shell', 'thread', 'draft', 'thickness', 'tritangent'):
            for spot in op.get('places') or ():         # what one piece ends at, as far as it is here
                if spot and 'bounds' in spot:
                    spot['bounds'] = {k: v if k == 'left' else [[t for ref in side for t in known(ref, op)] for side in v] for k, v in spot['bounds'].items()}
            try:
                new = dict(op)
                if 'edges' in op:
                    new['edges'], new['places'] = [], []
                    for e, spot in zip(op['edges'], op.get('places') or [None]*len(op['edges'])):
                        kept, spots = wholes(e, [spot], op, lambda t: [t] if t else []) if len(e) == 1 else ([list(map(joined, picked(e, spot, op)))], [spot])
                        new['edges'] += kept
                        new['places'] += spots
                elif 'faces' in op:
                    new['faces'], new['places'] = wholes(op['faces'], op.get('places'), op, lambda t: t)
                for n, k in enumerate(('face', 'limit')):
                    if k in op:
                        found, _ = wholes([op[k]], (op.get('places') or [None]*2)[n:n+1], op, lambda t: t)
                        # Of the ends of several outlines the one beside the wall limits a thread.
                        new[k] = joined([t for t in found if k == 'limit' and t.get('feature') == new['face'].get('feature')] or found)
            except Refused as exc:
                (lost if not op.get('off') or left is None else left).append(str(exc))
                continue
        out.append(new)
        owner[id(new)] = owner.get(id(op), op['name'])
    # Which end of a partial turn a name calls the end, no record shows (H-212). Only pads and pockets were counted (H-190).
    ends = {f['feature'] for op in out if not op.get('off') for f in _facing(op) if f.get('face') in ('start', 'end')}
    for op in out:
        if op['kind'] in ('shaft', 'groove') and op['name'] in ends and not op.get('off'):
            op['either'] = [dict(way, swapped=other != way.get('swapped', False)) for other in (False, True) for way in op.get('either') or [{}]]
    return out, lost


def _lies(ref, at, ops):
    """A flat face of a pad or pocket lies in this plane. Of other features the name alone has to do."""
    from tools import plane224
    op = next(q for q in ops if q['name'] == ref['feature'])
    if op['kind'] not in ('pad', 'pocket') or 'between' in ref:
        return True
    try:
        p, n = plane224.face(ref, {op['name']: op})
    except (Refused, KeyError):
        return False
    return hypot(*_cross(n, at[1])) < 1e-6 and abs(sum((a-b)*c for a, b, c in zip(p, at[0], n))) < 1e-5


def _facing(x):
    """Every face that is named anywhere in an operation."""
    if isinstance(x, dict):
        if 'feature' in x:
            yield x
        x = list(x.values())
    for q in x if isinstance(x, list) else ():
        yield from _facing(q)


def _side(ref, op, turned=(), to=None):
    """The face `ref` names, if this operation made it. A feature with several outlines became several operations.

    turned: operations whose first limit, which names call the end, is the one at `from`. to: how a point of the sketch gets into
    the frame of an operation that has another one."""
    kind, face = op['kind'], ref.get('face')
    if kind == 'solid':
        return dict(feature=op['name'], face=face, tag=ref['tag']) if face == 'stored' else None
    if kind == 'hole':
        return dict(feature=op['name'], face=face) if face in ('wall', 'head', 'sink', 'seat', 'bottom') else None
    if face in ('start', 'end'):
        if op['name'] in turned:
            face = {'start': 'end', 'end': 'start'}[face]
        return dict(feature=op['name'], face=face) if kind in ('pad', 'pocket') or kind in ('shaft', 'groove') and sum(op['angles']) < 360-1e-6 else None
    if face != 'side' or kind not in ('pad', 'pocket', 'shaft', 'groove'):
        return None
    if 'thin' in op:                                # which of its two walls is meant has no record
        return None
    if to:
        ref = dict(ref, **{k: f(ref[k]) for k, f in (('at', lambda v: [*map(to, v)]), ('circle', lambda v: [*to(v), *v[2:]]), ('ellipse', to), ('via', to)) if k in ref})
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
    outlines, found = [op['profile'], *op.get('inner', ())], []
    for outline in outlines:
        if 'ellipse' in outline:
            if 'ellipse' in ref and near(outline['ellipse'][0], ref['ellipse']):
                found.append(dict(feature=op['name'], face='side', ellipse=outline['ellipse'][0]))
        elif 'circle' in outline:
            if 'circle' in ref and near(outline['circle'], ref['circle']) and abs(outline['circle'][2]-ref['circle'][2]) < CLOSE:
                found.append(dict(feature=op['name'], face='side', **({'circle': outline['circle']} if len(outlines) > 1 else {})))
        elif 'at' in ref:
            # Two curves of a sketch meet within 0.001 mm (H-197), and the outline holds one point for both.
            (a, b), meet = ref['at'], lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < 2e-3
            held = [(p, e, q) for p, e, q in zip(outline['points'], outline['edges'], outline['points'][1:]+outline['points'][:1]) if meet(p, a) and meet(q, b) or meet(p, b) and meet(q, a)]
            sharp = [(p, e, q) for p, e, q in held if near(p, a) and near(q, b) or near(p, b) and near(q, a)]
            held = sharp or held
            if held and not sharp:
                a, b = held[0][::2] if meet(held[0][0], a) else held[0][::-2]
            new = dict(feature=op['name'], face='side', at=[list(a), list(b)])
            # An arc and the line between its ends, or two halves of a circle, are told apart by a point on the way.
            found += [new]*len(held) if len(held) < 2 else [dict(new, via=list(ref['via'])) for t in held for m in [_middle(*t)] if m and 'via' in ref and meet(m, ref['via'])]
    return found[0] if len(found) == 1 else None


def _middle(a, edge, b):
    """The point halfway along an edge, by its angle where it is round. None for a spline."""
    if edge[0] == 'line':
        return [(p+q)/2 for p, q in zip(a, b)]
    if edge[0] == 'ellipse':
        held, start, sweep = oval(a, edge, b)
        return list(_on(held, start+sweep/2))
    if edge[0] != 'arc':
        return None
    x, y, r, start, sweep, *_ = arc(a, edge[1:], b)
    return [x+r*cos(start+sweep/2), y+r*sin(start+sweep/2)]


def _length(doc, serial):
    """The number of a length. 1, 0 and -1 stand as one byte, which the row reader leaves unread."""
    from tools.sketch178 import SHORT
    o = doc.objects.get(serial) if isinstance(serial, int) else None
    if o is None or 'value_at' not in o:
        return None
    return o['value'] if o['value'] is not None else SHORT.get(doc.spec[o['value_at']])


def _ring(doc, home, name, open_=False):
    """The closed outlines of a sketch: lines, arcs, circles, ellipses and splines, also those taken from the solid (H-197).
    `open_` takes outlines too that do not close. They hold a point more than edges, and `open`."""
    return [ring for ring, _ in _loops(doc, home, name, open_=open_)]


def _curves(doc, home, leave=()):
    """What a sketch offers a feature, as tools.sketch197 finds it. The rows of the sketches are read once.

    Of two curves that lie on top of each other one counts. Outlines that meet in single points are taken apart there."""
    from tools import forms224, sketch197
    if 'curves' not in doc.__dict__:
        doc.curves = sketch197.Part(doc.spec)
    leave = {*leave, *forms224.twins(doc.curves, home)}
    found = sketch197.outlines(doc.curves, home, leave)
    if found['unread']:
        from tools import drawn248
        if drawn248.give(doc, home, found['unread']):
            found = sketch197.outlines(doc.curves, home, leave)
    return forms224.untied(doc.curves, found) if found['branch'] else found


def _loops(doc, home, name, any_=False, open_=False, leave=()):
    """[(outline, serials of its elements)]. `any_` takes a sketch without an outline too, `open_` one that does not close."""
    found = _curves(doc, home, leave)
    if any_ and not found['loops']:
        return []
    demand(not found['unread'], f'{name}: the sketch holds curves that are not read')
    demand((found['loops'] or open_ and found['open']) and (open_ or not found['open']) and not found['branch'], f'{name}: the profile is open or branches')
    return [(_drawn(doc, loop['elements'], name), [s for s, _ in loop['elements']]) for loop in found['loops']]+[(_strand(doc, chain, name), [s for s, _ in chain]) for chain in found['open']]


def _path(doc, home, name):
    """The one curve of a sketch that something is carried along: an outline, or points and edges with `open`."""
    found = _curves(doc, home)
    demand(not found['unread'], f'{name}: the path holds curves that are not read')
    demand(len(found['loops'])+len(found['open']) == 1 and not found['branch'], f'{name}: the path is not one connected curve')
    return _drawn(doc, found['loops'][0]['elements'], name) if found['loops'] else _strand(doc, found['open'][0], name)


def _strand(doc, chain, name):
    """A chain that does not close: a point more than edges, and `open`."""
    s, way = chain[-1]
    c = doc.curves.curve(s)
    path = _drawn(doc, chain, name)
    return dict(path, points=path['points']+[list(c.end if way == 1 else c.start)], open=True)


def _drawn(doc, elements, name):
    """Elements one behind the other as an outline of a plan."""
    from tools import sketch197
    points, edges, last = [], [], None
    for s, way in elements:
        c = doc.curves.curve(s)
        if c.kind == 'circle' and sketch197.whole(c.numbers):
            return dict(circle=[*c.numbers[:2], c.numbers[3]])
        if c.kind == 'ellipse':
            x, y, turn, a, b = c.numbers[:5]
            demand(min(a, b) > 1e-6, f'{name}: an ellipse without width')
            held = [[x, y], [x+a*cos(turn), y+a*sin(turn)], [x-b*sin(turn), y+b*cos(turn)]]
            if sketch197.whole(c.numbers):
                return dict(ellipse=held)
        if getattr(c, 'pieces', None):
            for what, held in c.pieces[::way]:
                held = [list(p) for p in held[::way]]
                points.append(held[0])
                edges.append([what, *(held[1] if what == 'arc' else held[1:-1])])
            last = None
            continue
        if c.kind == 'polyline':
            run = [*c.numbers, c.end] if c.end != c.numbers[-1] else list(c.numbers)
            run = run[::way]
            points += [list(p) for p in run[:-1]]
            edges += [['line']]*(len(run)-1)
            last = None
            continue
        # Where two curves meet within the tolerance, an ellipse says where. The others go through any two ends.
        points.append(list(last or (c.start if way == 1 else c.end)))
        last = (c.end if way == 1 else c.start) if c.kind == 'ellipse' else None
        if c.kind == 'ellipse':
            points[-1] = list(c.start if way == 1 else c.end)
        edges.append(['line'] if c.kind == 'line' else ['arc', *sketch197.drawn(c.kind, c.numbers, 2)[1]] if c.kind == 'circle'
                     else ['ellipse', list(sketch197.drawn(c.kind, c.numbers, 2)[1]), *held] if c.kind == 'ellipse'
                     else ['spline', *(list(p) for p in c.numbers[1:-1][::way])])
    if last and len(points) > 1 and edges[0][0] != 'ellipse':
        points[0] = list(last) if hypot(points[0][0]-last[0], points[0][1]-last[1]) < sketch197.CLOSE else points[0]
    return dict(points=points, edges=edges)


def _frame(doc, home):
    from tools import sketch178
    values, _ = sketch178.bloc(doc, doc.links[home]['links']['AbsoluteAxis'])
    demand(values is not None and len(values) == 9, 'the position of the sketch is not read')
    h, v, o = tuple(values[:3]), tuple(values[3:6]), tuple(values[6:])
    for plane, (a, b) in FRAMES.items():
        if max(map(abs, [*(p-q for p, q in zip(h, a)), *(p-q for p, q in zip(v, b)), *o])) < 1e-9:
            return dict(plane=plane)
    return dict(plane='frame', frame=[list(o), list(h), list(v)])


def _read_prism(doc, s, kind, name):
    """A Pad or Pocket. It fills its whole sketch, so outlines within outlines are openings of one operation."""
    from tools import forms224
    homes = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links'].get('ProfileList'))
    demand(len(homes) == 1, 'its profile is not one sketch')
    if doc.objects[homes[0]]['kind'] not in ('PRTSketch', 'Sketch'):
        from tools import wire224
        return wire224.prism(doc, s, kind, name, homes[0])
    place, wall = _frame(doc, homes[0]), forms224.wall(doc, s)
    # "Reverse side", in 17 public designs: what lies outside the outline goes, and not what lies in it (H-199).
    beyond = next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == 'Outer'), None) == 1
    demand(not beyond or not wall, 'it takes away what lies outside a thin wall')
    if wall:
        rings = _ring(doc, homes[0], name, True)
        return forms224.walls(dict(kind=kind, name=name, **place, **forms224.prism(doc, s, kind, name, place, rings)), rings, wall, kind == 'pad')
    path = forms224.strand(doc, homes[0], name) if kind == 'pocket' and not beyond else None
    if path:
        return forms224.beyond(dict(kind=kind, name=name, **place, **forms224.prism(doc, s, kind, name, place, [path])), path)
    rings = _ring(doc, homes[0], name)
    made = forms224.prisms(kind, name, place, forms224.regions(rings), forms224.prism(doc, s, kind, name, place, rings))
    if beyond:
        demand(kind == 'pocket' and len(made) == 1, 'it takes away what lies outside several outlines')
        made[0]['outside'] = True
    return made


def _inside(inner, outer):
    """Most of an outline lies within another. Outlines of a sketch do not cross, but they can touch."""
    ring, along = [] if 'circle' in outer else traced(outer, 32), traced(inner, 4)
    within = lambda x, y: hypot(x-outer['circle'][0], y-outer['circle'][1]) < outer['circle'][2] if 'circle' in outer else \
        sum((p[1] > y) != (q[1] > y) and x < p[0]+(y-p[1])*(q[0]-p[0])/(q[1]-p[1]) for p, q in zip(ring, ring[1:]+ring[:1])) % 2 == 1
    spots = along[::max(1, len(along)//7)]
    spots += [((a[0]+b[0])/2, (a[1]+b[1])/2) for a, b in zip(along, along[1:]+along[:1])][::max(1, len(along)//7)]
    return 2*sum(within(*q) for q in spots) > len(spots)


def _read_hole(doc, s, name, head=None):
    from tools import sketch178
    own = doc.links[s]['links']
    flag = lambda field: next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == field), None)
    limit = doc.links[own['StartLimit']]['links']
    mode = doc.objects[limit['Type']].get('value') or 0
    demand(mode in (0, 1, 3, 4, 5, 6), 'its depth depends on other geometry')
    diameter = _length(doc, own['Diameter'])
    demand(diameter, 'its diameter is not read')
    ways, sure = _stands(doc, own, flag('Rev'))
    x, y, place = ways[0]
    if mode in (4, 5):
        from tools import forms224
        z, _ = forms224.ends_at(doc, own['StartLimit'], place, [dict(circle=[x, y, diameter/2])])
        demand(max(z)-min(z) < 1e-6, 'it ends at a face that leans')
        demand(flag('BottomType') != 1, 'it has a tip at the face it ends at')
        depth = z[0]                                # `place` looks the way it drills
        demand(depth > 0, 'it ends at a face behind its start')
    else:
        depth = None if mode in (3, 6) else _length(doc, limit['Length'])
    op = dict(kind='hole', name=name, x=x, y=y, diameter=diameter, depth=depth)
    how = _placed_by(doc, own['Sketch'])
    if how:
        op[how] = True
    if mode == 6:
        op['next'] = True
    if place['plane'] != 'XY':
        op.update(place)
    if len(ways) > 1:
        demand(sure or mode not in (4, 5), 'it ends at other geometry, and where it starts is not sure')
        whole = lambda w: w.get('frame') or [[0.0]*3, *map(list, FRAMES[w['plane']])]
        op['check' if sure else 'either'] = [{} if n == 0 else dict(x=x, y=y, plane='frame', frame=whole(where), on=None, down=None) for n, (x, y, where) in enumerate(ways) if where]
    if flag('Type') == 2:
        low = [doc.objects[t] for t in doc.below(own['TypeObject'])]
        op['counterbore'] = [next(_length(doc, o['serial']) for o in low if o['role'] == r) for r in ('Diameter', 'Depth')]
        demand(all(op['counterbore']), 'the sizes of its head are not read')
    elif head and 'countersink' in head:
        op['countersink'] = head['countersink']
    elif head:
        op.update(head)                             # counterdrill or taper
    else:
        demand(not flag('Type'), 'its head form is not read yet')
    if flag('BottomType') == 1 and mode not in (3, 4, 5, 6):
        op['bottom'] = _length(doc, limit['BottomAngle'])
    if flag('ThreadType') == 1:
        op['thread'] = dict(diameter=_length(doc, own['DiameterThread']), depth=_length(doc, own['ThreadDepth']),
                            pitch=_length(doc, own['Pas']), **({'left': True} if flag('SensThread') == 1 else {}))
    return [op]


def _stands(doc, own, rev):
    """Where a hole starts and which way it runs, as ([(x, y, its frame)], sure), the likeliest first. More than one where others are possible.

    Its section says both: nine numbers with the start and the axis, which runs along the drill (H-198).
    The sketch that places it has one point of its own, marked 80 in MngFlgs (H-197), and agrees in all but a few parts. `Rev`
    agrees less often, so it speaks only where there is no section. Then 1 drills against the normal of the sketch and -1 along it, in 73 and 4
    designs with none against (H-199). Where a section starts beside that point, the hole has a RefPlane and the section is right, in 9 with
    none against. Those two come with True: sure by a rule, and the others are asked only if the stored solid is another one.
    """
    from tools import sketch178
    held = doc.links.get(own['Profile'], {}).get('links', {})
    values, _ = sketch178.bloc(doc, held['AbsoluteAxis']) if isinstance(held.get('AbsoluteAxis'), int) else (None, None)
    values = values if values and len(values) == 9 and None not in values else None
    spot, place = sketch178.Sketch(doc, own['Sketch']), _frame(doc, own['Sketch'])
    marked = [q for q in spot.points if ((next((f['value'] for f in doc.objects[q]['fields'] if f['name'] == 'MngFlgs'), None) or [0])[0] or 0) & 0x80]
    points = list(spot.points.values()) if len(spot.points) == 1 else [spot.points[q] for q in marked] if len(marked) == 1 else []
    demand(values or points, 'its position sketch does not hold one point')
    o, h, v = place.get('frame') or [[0.0]*3, *map(list, FRAMES[place['plane']])]
    n, dot = _cross(h, v), lambda a, b: sum(p*q for p, q in zip(a, b))
    less = lambda a, b: [p-q for p, q in zip(a, b)]

    def put(at, way):
        """A point of the part and a direction, in the sketch that places the hole where that lies so, else in a frame of its own."""
        w, lean = less(at, o), dot(way, n)
        if abs(dot(w, n)) < 1e-6 and abs(abs(lean)-1) < 1e-9:
            x, y = points[0] if points and max(map(abs, less(at, seen))) < 1e-6 else (dot(w, h), dot(w, v))
            return (x, y, place) if lean > 0 else (x, -y, dict(plane='frame', frame=[list(o), list(h), [0.0-c for c in v]]))
        side = list(values[3:6])
        side = [a-dot(side, way)*b for a, b in zip(side, way)]
        side = [a/hypot(*side) for a in side]
        return 0.0, 0.0, dict(plane='frame', frame=[list(at), side, _cross(way, side)])
    seen = [o[k]+points[0][0]*h[k]+points[0][1]*v[k] for k in range(3)] if points else None
    if not values:
        way = [c*(1 if rev != 1 else -1) for c in n]
        return [put(seen, way), put(seen, [-c for c in way])], not isinstance(held.get('AbsoluteAxis'), int) and not isinstance(own.get('RefPlane'), int) and rev in (1, -1, 0xffffffff)
    drawn = sketch178.Sketch(doc, own['Profile'])
    along = [p[0] for s in drawn.lines for p in drawn.end_points(s)] or [0]
    start, way = [float(c) for c in values[6:]], [float(c) for c in values[:3]]
    ways, sure = [put(start, way)], True
    if -min(along) > max(along)+1e-6:               # no record shows such a section, so the axis itself stays a reading
        way = [0.0-c for c in way]
        ways.insert(0, put(start, way))
        sure = False
    if not points:
        return [*ways, (0, 0, None)], False         # not sure, and maybe no other reading
    return (ways, sure) if max(map(abs, less(start, seen))) < 1e-6 else ([*ways, put(seen, way)], sure and isinstance(own.get('RefPlane'), int))


def _oval_of(a, b):
    """Two ellipses are one, whichever ends of their axes are named."""
    def form(held):
        (x, y), *ends = held
        u, v = ((p-x, q-y) for p, q in ends)
        size = max(hypot(*u), hypot(*v))
        return [x, y, *((u[i]*u[j]+v[i]*v[j])/size for i, j in ((0, 0), (0, 1), (1, 1)))]
    return all(abs(p-q) < CLOSE for p, q in zip(form(a), form(b)))


def _curve(e, p, f, q, back):
    """Two edges with the same ends are one curve. Each comes with the corner it starts at and the next one."""
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
    if e[0] != f[0]:
        return False
    if e[0] == 'spline':
        on = f[:0:-1] if back else f[1:]
        return len(e)-1 == len(on) and all(map(near, e[1:], on))
    if e[0] == 'ellipse':
        middle = lambda e, ends: (lambda held, a0, sweep: _on(held, a0+sweep/2))(*oval(ends[0], e, ends[1]))
        return _oval_of(e[2:], f[2:]) and near(middle(e, p), middle(f, q))
    return e[0] == 'line' or near(e[1:], f[1:])


def _same(a, b):
    """Two outlines are one: the same corners in order from any of them and either way round, arcs on the same circle."""
    if 'circle' in a and 'circle' in b:
        return all(abs(p-q) < CLOSE for p, q in zip(a['circle'], b['circle']))
    if 'ellipse' in a or 'ellipse' in b:
        return 'ellipse' in a and 'ellipse' in b and _oval_of(a['ellipse'], b['ellipse'])
    a, b = _halved(a), _halved(b)
    n = len(a['points'])
    if n != len(b['points']):
        return False
    near = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < CLOSE
    for back in (False, True):
        pts, eds = b['points'], b['edges']
        if back:
            pts = pts[::-1]
            eds = [b['edges'][(n-2-i) % n] for i in range(n)]
        for k in range(n):
            if all(near(a['points'][i], pts[(i+k) % n]) for i in range(n)) and all(
                    _curve(a['edges'][i], (a['points'][i], a['points'][(i+1) % n]), eds[(i+k) % n], (pts[(i+k) % n], pts[(i+k+1) % n]), back) for i in range(n)):
                return True
    return False


def _run(a, b):
    """Two paths are one curve in space, whichever sketch each lies in and whichever end it starts at."""
    def spots(p):
        o, h, v = p['frame'] if 'frame' in p else ((0, 0, 0), *FRAMES[p['plane']])
        return [[o[i]+x*h[i]+y*v[i] for i in range(3)] for x, y in traced(_halved(p) if 'circle' in p else p, 8)]
    p, q = spots(a), spots(b)
    near = lambda p, q: all(min(sum((x-y)**2 for x, y in zip(s, t)) for t in q) < CLOSE**2 for s in p)
    return bool(a.get('open')) == bool(b.get('open')) and len(p) == len(q) and near(p, q) and near(q, p)


def _level(a, b):
    """Both sketches lie in one frame."""
    from tools import plane224
    p, q = a.get('plane', 'XY'), b.get('plane', 'XY')
    return p == q and plane224.level(a, b) and (p != 'frame' or max(abs(x-y) for u, v in zip(a['frame'], b['frame']) for x, y in zip(u, v)) < CLOSE)


def _faces(refs):
    """Faces in a form that can be compared: a side by the middle of its two ends."""
    middle = lambda t: tuple(round(sum(p[i] for p in t['at'])/2, 3)+0.0 for i in (0, 1)) if 'at' in t else tuple(round(x, 3)+0.0 for x in t.get('circle') or t.get('ellipse') or ())
    return {(t['feature'], 'between', frozenset(_faces(t['between']))) if 'between' in t else (t['feature'], t['face'], *middle(t), *([t['tag']] if 'tag' in t else [])) for t in refs}


def agrees(plan, other):
    """The differences between two plans. An empty list means one design. What holds a sketch is not compared, it
    is counted in the report of `write`."""
    from tools import body224, plane224
    mine, theirs = (body224.canonical(p['operations']) for p in (plan, other))
    if len(mine) != len(theirs):
        return [f'{len(mine)} operations against {len(theirs)}']
    out = plane224.differences(plan['operations'], other['operations'])
    if plan.get('current') != other.get('current'):
        out.append(f'the work object is {plan.get("current") or "the last feature"} against {other.get("current") or "the last feature"}')
    for a, b in zip(mine, theirs):
        if bool(a.get('off')) != bool(b.get('off')):
            out.append(f'{a["name"]}: switched off in one of them')
        if a['kind'] != b['kind']:
            out.append(f'{a["name"]}: {a["kind"]} against {b["kind"]}')
        elif a['kind'] == 'solid':
            from tools import solid256
            out += [] if solid256.same(a, b) and a['name'] == b['name'] else [f'{a["name"]}: another solid']
        elif a['kind'] in (*NATIVE, *body224.KINDS):
            flat = lambda v: sum(map(flat, v), []) if isinstance(v, (list, tuple)) else flat([v[k] for k in sorted(v)]) if isinstance(v, dict) else [v]
            for k in sorted((set(a) | set(b))-{'ties', 'aids', 'formulas'}):
                if k == 'profile':
                    same = _same(a[k], b[k])
                elif k == 'inner':
                    p, q = a.get(k, []), b.get(k, [])
                    same = len(p) == len(q) and all(any(_same(x, y) for y in q) for x in p)
                elif k == 'path':
                    same = _run(a[k], b[k])
                elif k in ('plane', 'frame', 'on') and a['kind'] in ('shaft', 'groove', 'rib', 'slot'):
                    same = _level(a, b)
                elif k == 'edges':
                    same = len(a[k]) == len(b[k]) and all(_faces(p) == _faces(q) for p, q in zip(a[k], b[k]))
                elif k == 'faces':
                    same = _faces(a[k]) == _faces(b[k])
                elif k == 'pieces':
                    p, q = a.get(k) or [], b.get(k) or []
                    same = len(p) == len(q) and all((u is None) == (v is None) and (u is None or all(_faces(x) == _faces(y) for x, y in zip(u, v))) for u, v in zip(p, q))
                elif k == 'first' and k not in a and 'length2' in a and abs(a['length2']-a['length']) < 1e-9:
                    same = True                     # the file gives equal legs a default side
                elif k == 'first' and (k in a) != (k in b) and not {'length2', 'angle'} & (set(a) | set(b)):
                    same = True                     # an even chamfer says it only where its two faces do not stand square
                elif k in ('face', 'limit'):
                    same = _faces([a[k]]) == _faces([b[k]])
                else:
                    p, q = flat(a.get(k)), flat(b.get(k))
                    same = len(p) == len(q) and all(abs(u-v) < CLOSE if isinstance(u, (int, float)) and isinstance(v, (int, float)) else u == v for u, v in zip(p, q))
                if not same:
                    out.append(f'{a["name"]}: {k}')
        elif not _level(a, b):
            out.append(f'{a["name"]}: plane')
        elif a['kind'] == 'hole':
            for k in ('x', 'y', 'diameter', 'depth', 'counterbore', 'countersink', 'counterdrill', 'taper', 'bottom'):
                p, q = a.get(k), b.get(k)
                if (p is None) != (q is None) or p is not None and any(
                        abs(u-v) > CLOSE for u, v in zip(*(w if isinstance(w, list) else [w] for w in (p, q)))):
                    out.append(f'{a["name"]}: {k} {p} against {q}')
            if bool(a.get('next')) != bool(b.get('next')):
                out.append(f'{a["name"]}: its limit at the next face')
            p, q = a.get('thread') or {}, b.get('thread') or {}
            if any(abs((p.get(k) or 0)-(q.get(k) or 0)) > CLOSE for k in ('diameter', 'pitch', 'depth', 'left')):
                out.append(f'{a["name"]}: thread')
        else:
            if abs(a['from']-b['from']) > CLOSE or abs(a['to']-b['to']) > CLOSE:
                out.append(f'{a["name"]}: limits')
            if not _same(a['profile'], b['profile']):
                out.append(f'{a["name"]}: profile')
            for k, what in (('through', 'its limit at the last face'), ('next', 'its limit at the next face'), ('upto', 'its limit at a plane or face')):
                p, q = (None if k == 'through' and o.get('next') else sorted(o[k]) if isinstance(o.get(k), dict) else o.get(k) for o in (a, b))
                if p != q:
                    out.append(f'{a["name"]}: {what}')
            if [round(v, 6) for v in a.get('thin', ())] != [round(v, 6) for v in b.get('thin', ())]:
                out.append(f'{a["name"]}: its thin wall')
            if bool(a.get('outside')) != bool(b.get('outside')):
                out.append(f'{a["name"]}: side of the outline')
            p, q = a.get('inner', []), b.get('inner', [])
            if len(p) != len(q) or not all(any(_same(u, v) for v in q) for u in p):
                out.append(f'{a["name"]}: openings')
    return out


# ---------------------------------------------------------------- the stored solid

def solid(raw):
    """The solid a part stores, as trimmed faces a modeller can build: carrier, sides and loops of chart curves (H-206).

    Lengths are in mm. A chart curve runs from `from` to `to`. Refuses what H-206 does not read. Several bodies that are
    shown side by side come as one, and `bodies` says how many. See tools.solid224.
    """
    from tools import solid224
    try:
        return solid224.stored(raw).shown()
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise Refused(f'the stored solid is not read: {exc}') from exc


def shown(raw):
    """The displayed mesh of a part, as points and triangles in mm: what was shown when it was saved (H-234)."""
    from tools import shown234
    try:
        return shown234.mesh(raw)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise Refused(f'the displayed mesh is not read: {exc}') from exc


def one_solid(data, name='Part1', called='Solid.1'):
    """A whole CATPart that holds a finished solid and no feature, as CATIA keeps an imported one (H-247): (its bytes, a report).

    data: what docs/cad/js/neutral.js gives, `points`, `edges`, `faces`, and `volume`, `area` and `centre` as the modeller measures them.
    Faces lie on planes, cylinders, cones, tori, spheres and spline patches, edges are lines, arcs and splines. Before anything is returned, the file is read again: the
    stored solid has to be the one that was given, and no reader may find a fault in it. Nothing of this kind was opened in CATIA."""
    from tools import body232, import247
    plain = lambda text, other: re.sub(r'[^A-Za-z0-9._+-]+', '_', str(text))[:58].strip('._-+') or other
    called = plain(called, 'Solid.1')
    called = 'Solid.1' if called == 'Solid' else called        # the row of a result of a feature has that name, and other fields
    try:
        raw = import247.write(body232.given(data), plain(name, 'Part1'), solid=called)
        found = [f'{reader}: {text}' for reader, texts in import247.check(raw).items() if reader != 'leads' for text in texts]
        kept = solid(raw)
    except (ValueError, KeyError, IndexError, TypeError, ArithmeticError, StructError) as exc:
        raise Refused(f'this solid is not written: {exc}') from exc
    demand(not found, f'the written file does not hold together: {"; ".join(found[:3])}')
    # A solid that was read can have gaps of some thousandths between its faces, and then each reading of it has another volume: 5.9e-5 of it on
    # one public solid. So the whole skin may lie 5e-5 mm beside the given one. The modeller adds up some areas coarsely, off by 1.4e-4 on another.
    off = kept['volume']-data['volume']
    demand(abs(off) < max(1.0, abs(data['volume']))*1e-6+5e-5*data['area'] and abs(kept['area']-data['area']) < max(1.0, data['area'])*3e-4
           and all(abs(a-b) < 1e-3 for a, b in zip(kept['centroid'], data['centre'])), 'the written solid is another one than the one that was given')
    return raw, dict(route='solid', features=0, faces=len(data['faces']), volume=kept['volume'], off=off, bytes=len(raw), sha256=sha256(raw).hexdigest())


# ---------------------------------------------------------------- the one call

def _complete(plan):
    """The bytes of a part with its solid and display, or None and what stands against it."""
    from tools import curve224
    if plan.get('current'):
        return None, 'a work object before later features goes the other way'
    if any(op.get('off') or op.get('next') or op.get('upto') or op.get('through') for op in plan['operations']):
        return None, 'what is switched off, and limits at the next face, a plane or a face, go the other way'
    if any(op.get('inner') or op.get('outside') or op.get('thin') for op in plan['operations']):
        return None, 'outlines within another, what lies outside one, and thin walls go the other way'
    if any(curve224.curved(op['profile']) for op in plan['operations'] if 'profile' in op):
        return None, 'splines and ellipses go the other way'
    from . import plates
    try:
        design = _design(plan)
        if design.has_blind and design.recess is None and all(op.get('free') for op in plan['operations'][1:]):
            free = plates.free_blind(design)
            if free is not None:
                return free, None
        if design.positioned:
            holes = (op for op in plan['operations'] if op['kind'] == 'hole')
            free_slots = tuple(n for (n, _), op in zip(design.groups, holes, strict=True) if op.get('free'))
            if free_slots:
                return design._build_with_free_centres(free_slots), None
        return design.build()[0], None
    except ValueError as exc:
        why = str(exc)
    try:                                            # the plates of the M5 studies, just as complete
        raw = plates.build(plan)
        back, notes = read(raw)
        demand(not notes and not agrees(plan, back), 'it reads back otherwise')
        return raw, None
    except ValueError as exc:
        return None, f'{why}, and as another plate: {exc}'


def _sized(plan):
    """The plan with the thickness of its plate where a pocket runs to the last face. The writers of complete parts take numbers."""
    plan = dict(plan, operations=[{k: v for k, v in op.items() if k not in ('ties', 'aids', 'formulas')} for op in plan['operations']])       # it holds its sketches in a way of its own
    first = plan['operations'][0]
    if first['kind'] != 'pad' or first.get('plane') != 'XY' or not any(op.get('through') for op in plan['operations']):
        return plan
    far = lambda op: dict({k: v for k, v in op.items() if k != 'through'}, **{'from': max(op['from'], first['from']), 'to': min(op['to'], first['to'])})
    return dict(plan, operations=[far(op) if op.get('through') and op.get('plane') == 'XY' else op for op in plan['operations']])


def complete(plan):
    """Can this plan be written with its solid and display, so that CATIA shows it without an Update?"""
    try:
        return _complete(_sized(checked(plan)))[0] is not None
    except ValueError:
        return False


def _agreed(raw, plan=None):
    """The specification as it is, with streams that no longer speak of the plate it was begun with (H-229): (part, notes). They get the
    imported solids of the plan (H-256)."""
    from tools import unbuilt229
    solids = {}
    for op in (plan or {}).get('operations', ()):
        if op['kind'] == 'solid':
            from tools import solid256
            solids[op['name']] = solid256.body_of(op)
    if solids:
        from tools import native212
        rows = native212.Rows(raw)
        solids = {rows.find(name): body for name, body in solids.items()}
    try:
        made = unbuilt229.consistent(raw, solids=solids)
        if solids:
            named = solid256.numbered(raw, made, solids)
            made = unbuilt229.consistent(named, solids=solids) if named else made
    except unbuilt229.Refused as exc:
        demand(not solids, f'the imported solid is not written: {exc}')
        made, why = raw, [f'the streams still name rows of the plate it was begun with: {exc}']
    else:
        why = []
    wrong, notes = unbuilt229.check(made)
    return made, why+[f'{k}: {n}' for k, n in [*wrong.items(), *notes.items()]]


def write(plan, route=None):
    """A CATPart for a plan -> (bytes, report). route: None takes the strongest, or name one."""
    plan = checked(plan)
    demand(route in (None, 'complete', 'specification'), f'unknown route {route!r}')
    why, raw, left, told = None, None, [], []
    if route is None and [op['kind'] for op in plan['operations']] == ['solid']:
        op, = plan['operations']                    # it needs no feature and no Update, and has the form of an import
        return one_solid(op['solid'], plan['name'], op['name'])
    if route != 'specification':
        raw, why = _complete(_sized(plan))
        taken = 'complete'
        plan = _sized(plan) if raw else plan
        demand(raw or route is None, f'no complete part: {why}')
    if raw is None:
        raw, taken = _specification(plan, told), 'specification'
        raw, left = _agreed(raw, plan)
    back, notes = read(raw)
    from tools import solid256
    back = solid256.counted(back)
    # To which side a partial turn goes is on no record. The writer has one way, which is the first reading.
    turns = [op for op in back['operations'] if (op['kind'] in ('shaft', 'groove') or 'thin' in op) and 'either' in op]
    from tools import forms224
    notes = [note for note in notes if note not in forms224.told(turns)]
    for op in turns:
        op.pop('either')
    for op in back['operations']:
        if op['kind'] in ('chamfer', 'rectpattern') or 'thin' in op:
            op.pop('check', None)
    for op in back['operations']:                   # what one piece of an edge ends at is read as its place
        bounds = [(at or {}).get('bounds', {}) for at in (back.get('places') or {}).get(op['name'], [])]
        if op['kind'] in ('fillet', 'chamfer') and any('ends' in b for b in bounds):
            op['pieces'] = [(b['ends'][::-1] if b.get('left') else b['ends']) if 'ends' in b else None for b in bounds]
    found = agrees(plan, back)
    demand(not notes and not found, 'the written part does not read back as the plan: '+'; '.join(notes+found))
    report = dict(route=taken, features=len(plan['operations']), bytes=len(raw), sha256=sha256(raw).hexdigest(),
                  release='V5R21', read_back=True, catia_tested=False, evidence=EVIDENCE[taken])
    if plan.get('parameters') and told:
        report.update(parameters=len(plan['parameters']), formulas=told[0], **({'formulas_left': told[1]} if told[1] else {}))
    # Edges between two features, where no public part tells which of both faces is the left one (H-250).
    if told and told[-1]['unsure']:
        report['edges_without_a_rule'] = told[-1]['unsure']
    # How many constraints its sketches hold, counted as `read` gives them. The writer leaves out a kind it has no row for.
    report['constraints'] = sum(len(held['constraints']) for held in back.get('sketches', {}).values())
    # What holds the place of each hole, where the file says it otherwise than the plan. A complete part has names of its own.
    pairs = [(a['name'], bool(a.get('free')), bool(b.get('free'))) for a, b in zip(*([op for op in p['operations'] if op['kind'] == 'hole'] for p in (plan, back)))]
    for key, want in (('dimensioned', True), ('not_dimensioned', False)):
        if any(a == want != b for _, a, b in pairs):
            report[key] = [name for name, a, b in pairs if a == want != b]
    if left:
        report['streams'] = left
    if why:
        report['not_complete_because'] = why
        from tools import pattern224
        if pattern224.simpler(plan):
            report['complete_with_single_holes'] = True
    return raw, report


def saved(plan, route=None):
    """`write` for the program. A constraint that cannot be written does not keep a part from being saved: then the sketches get
    the constraints the generators give them, and `constraints_not_taken` of the report says why."""
    try:
        return write(plan, route)
    except Refused as exc:
        if route == 'specification' and plan.get('parameters'):
            bare = {k: v for k, v in plan.items() if k != 'parameters'}
            raw, report = saved(dict(bare, operations=[{k: v for k, v in op.items() if k != 'formulas'} for op in plan['operations']]), route)
            return raw, dict(report, parameters_not_taken=str(exc))
        if not any('ties' in op for op in plan.get('operations', ())):
            raise
        bare = dict(plan, operations=[{k: f for k, f in ((k, {d: t for d, t in v.items() if not d.startswith('tie')} if k == 'formulas' else v) for k, v in op.items()) if k not in ('ties', 'aids')} for op in plan['operations']])
        raw, report = write(bare, route)
        return raw, dict(report, constraints_not_taken=str(exc))


def pictured(raw, report, pixels):
    """The same file with a small picture of the part, as 197 of 197 public parts of R21 have one (H-099). K5.13 has one too, and CATIA took
    it. pixels: 130 by 110 times red, green and blue. Without them, or where the file keeps its streams otherwise, it stays as it is."""
    from . import preview
    size = preview.WIDTH*preview.HEIGHT
    if len(pixels) != 3*size:
        return raw, dict(report, picture=False)
    jpeg = preview.jpeg([tuple(pixels[i:i+3]) for i in range(0, 3*size, 3)], preview.WIDTH, preview.HEIGHT)
    try:
        made = preview.attach(raw, bytes(4)+jpeg)
    except (ValueError, KeyError, IndexError, StructError):
        return raw, dict(report, picture=False)
    return made, dict(report, picture=True, bytes=len(made), sha256=sha256(made).hexdigest())


def dimensions(raw):
    """Every length and angle of a part that can be changed in the file itself, as plain values, and how many cannot be.

    The ways are those of catre.universal: `regenerate` writes specification, solid and display anew, `pending` sets the number
    and marks what CATIA has to build again. All other bytes stay, also those of features that nobody here can read."""
    from . import universal
    from tools import active224
    try:
        found = universal.open(bytes(raw)).parameters
    except (universal.Refused, StructError, IndexError, KeyError) as exc:
        raise Refused(f'its dimensions are not read: {exc}') from exc
    try:
        features = active224.switches(raw)
    except (ValueError, KeyError, IndexError, TypeError, StructError):
        features = []                               # a part whose rows this reader does not follow has its numbers all the same
    held = [p for p in found if p.value is not None]
    return dict(features=features, dimensions=[dict(p.plain(), label=p.label) for p in held if p.routes], others=sum(not p.routes for p in held),
                why=sorted({p.reason for p in held if p.reason and not p.routes}))


def changed(raw, values, switches=None):
    """The same file with other numbers, {id: value}, and features switched on or off, {serial: on} -> (bytes, report)."""
    from . import universal
    from tools import active224
    try:
        if switches:
            known = {f['serial']: f['name'] for f in active224.switches(raw)}
            wanted = {int(s): bool(on) for s, on in switches.items()}
            made, report = changed(raw, values) if values else (bytes(raw), dict(changes=[], checks={}))
            made = active224.switched(made, wanted)
            return made, dict(report, switched=[dict(name=known[s], on=on) for s, on in wanted.items()], sha256=sha256(made).hexdigest(), bytes=len(made),
                              state='an edit is pending: open in CATIA and update to rebuild the geometry', catia_tested=False)
        part = universal.open(bytes(raw))
        for key, value in values.items():
            part.set(key, value)
        return part.to_bytes()
    except (universal.Refused, active224.Refused, StructError, IndexError, KeyError) as exc:
        raise Refused(str(exc)) from exc


def main(argv=None):
    import argparse
    from pathlib import Path
    cli = argparse.ArgumentParser(prog='python3 -m catre.studio', description=__doc__.split('\n')[0])
    sub = cli.add_subparsers(dest='do', required=True)
    w = sub.add_parser('write', help='a plan as JSON to a CATPart')
    w.add_argument('plan', type=Path)
    w.add_argument('part', type=Path)
    w.add_argument('--route', choices=('complete', 'specification'))
    r = sub.add_parser('read', help='a CATPart to a plan as JSON')
    r.add_argument('part', type=Path)
    args = cli.parse_args(argv)
    if args.do == 'write':
        if args.part.exists():
            cli.error('the output exists already')
        raw, report = write(json.loads(args.plan.read_text()), args.route)
        args.part.write_bytes(raw)
        print(json.dumps(report, indent=2))
    else:
        plan, notes = read(args.part.read_bytes())
        print(json.dumps(dict(plan, notes=notes), indent=2))


if __name__ == '__main__':
    main()
