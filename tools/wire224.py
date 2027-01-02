"""H-224: wireframe and plain surfaces that a solid feature is made from. Read only.

    path(doc, s)         what a Rib or Slot runs along, where that is no sketch: lines, circles, helices, splines through
                         points, elements of a sketch and joins of these
    outline(doc, s)      where an outline lies and its rings, where that is no whole sketch: elements of a sketch, a circle,
                         or the flat end or side of an earlier Pad as that Pad alone made it
    surface(doc, s)      an extruded outline, or a flat fill: what CloseSurface and ThickSurface work on

Curves in space are ['line', p, q], ['arc', p, on the way, q], ['circle', middle, normal, a point of it],
['spline', p, q, …] and ['helix', point of the axis, direction, start, pitch, height, 1 or -1 for the hand].

Of the rows of H-188 only the names of the fields say what these mean. No part CATIA wrote is here that shows it. So
each operation made with this module holds `either`, and the solid stored in the part has to confirm it.
"""
from math import atan2, cos, dist, radians, sin, tau

from tools import place198 as P
from tools import sketch197
from tools.native212 import Refused, demand

CLOSE = sketch197.CLOSE
FLAT = 1e-6
NONE = 'its outline or its path is not one sketch'


def _asked(how):
    """What the rows do not give is a refusal of this one feature."""
    def asked(*args):
        try:
            return how(*args)
        except Refused:
            raise
        except P.ERRORS as exc:
            raise Refused(f'the place of what it refers to is not known: {exc}') from exc
    return asked


def _part(doc):
    return doc.places().part


def _off(part, s, *names):
    """Fields that would change what a row gives. None may hold anything."""
    for name in names:
        demand(part.link(s, name) in (None, []) and not part.value(s, name), f'{part.kind(s)[3:]} in a form that is not read: {name}')


def _curves(doc, home):
    """The rows of the sketches are read once."""
    from catre import studio as S
    S._curves(doc, home)
    return doc.curves


def _lifted(doc, home, elements):
    """Elements of a sketch, in the part."""
    part, curves, out = _part(doc), _curves(doc, home), []
    f = P.frame(part, home)
    at = lambda q: list(P.add(P.add(f.o, f.h, q[0]), f.v, q[1]))
    for e in elements:
        c = curves.curve(e)
        demand(c and c.kind in ('line', 'circle', 'spline'), 'its path holds a curve that is not read')
        if c.kind == 'line':
            out.append(['line', at(c.start), at(c.end)])
        elif c.kind == 'spline':
            out.append(['spline', *map(at, c.numbers)])
        elif sketch197.whole(c.numbers):
            out.append(['circle', at(c.numbers[:2]), list(f.n), at(c.start)])
        else:
            out.append(['arc', at(c.start), at(sketch197.drawn('circle', c.numbers, 2)[1]), at(c.end)])
    return out


def _named(doc, s):
    """(sketch, its elements) of a wire that is named in a sketch: the element that was picked and all it grew to."""
    part = _part(doc)
    found = []
    for b in [part.link(s, 'Label'), *sketch197.many(part.link(part.link(s, 'SuperBRep'), 'Inits'))]:
        tree = part.stored(part.link(b, '_Support'))
        demand(tree[0] == 'E' and part.kind(tree[1]) in sketch197.SKETCHES and str(tree[2]).isdigit() and len(tree) == 3, 'an edge of no sketch')
        found.append((tree[1], int(tree[2])))
    homes = {h for h, _ in found}
    demand(len(homes) == 1, 'edges of several sketches')
    home, = homes
    curves = _curves(doc, home)
    numbers = {n for _, n in found}
    held = [e for e in dict.fromkeys([*sketch197.profile(curves, home), *curves.owned.get(home, ())]) if curves.report(e) in numbers]
    demand(len(held) == len(numbers), 'a curve that its sketch does not hold once')
    return home, held


def _round(part, s):
    """A circle in space by its centre and radius: (middle, normal, direction its angles start at, radius, angles)."""
    d = part.one(s, 'TypeObject')
    demand(part.kind(d) == 'GSMCircleCtrRad', f'{part.kind(d)[3:]} is not read')
    _off(part, d, 'Geodesic', 'DiameterMode')
    on = P.support_plane(part, part.one(d, 'Support'))
    middle = P.point(part, part.one(d, 'Center'))
    demand(abs(P.dot(P.sub(middle, on.p), on.n)) < CLOSE, 'a circle whose middle does not lie in its plane')
    limits = part.value(s, 'Limits')
    demand(limits in (0, 1), 'a circle whose ends are not read')
    angles = None if limits == 1 else [part.size(a) for a in P.listed(part.link(s, 'Angle'))]
    demand(angles is None or len(angles) == 2, 'a circle whose ends are not read')
    x = P.direction(part, part.one(d, 'FirstDirection')) if angles else P.natural(on.p, on.n).h
    x = P.unit(P.add(x, on.n, -P.dot(x, on.n)))
    return middle, on.n, x, part.size(d, 'Radius'), angles


def _stored(part, s):
    """(middle, radius, direction to where it starts) as a GSMCircle keeps them: `CenterMath`. In all 69 public circles whose middle
    is read the first three numbers are the middle, and where a first point is read, 8 times, it lies in that direction."""
    held = part.value(s, 'CenterMath')
    demand(isinstance(held, (list, tuple)) and len(held) == 7 and held[3] > CLOSE and abs(P.dot(held[4:], held[4:])-1) < 1e-6, 'a circle that does not keep its middle')
    return tuple(held[:3]), held[3], tuple(held[4:])


def _through(part, s, d):
    """The readings of a circle through points: whole, or from its first point to its last one."""
    kind, limits = part.kind(d), part.value(s, 'Limits')
    demand(kind in ('GSMCircle2PointsRad', 'GSMCircle3Points', 'GSMCircleCtrPt'), f'{kind[3:]} is not read')
    _off(part, d, 'DiameterMode')
    o, r, x = _stored(part, s)
    if kind == 'GSMCircle3Points':
        a, b, c = (P.point(part, part.one(d, f'Element{k}')) for k in (1, 2, 3))
        n = P.unit(P.cross(P.sub(b, a), P.sub(c, a)))
    else:
        on = P.support_plane(part, part.one(d, 'Support'))
        n = on.n
        demand(abs(P.dot(P.sub(o, on.p), n)) < CLOSE, 'a circle whose middle does not lie in its plane')
    demand(abs(P.dot(x, n)) < 1e-6, 'a circle whose start does not lie in its plane')
    if limits == 1:
        return [[['circle', list(o), list(n), list(P.add(o, x, r))]]]
    demand(limits in (2, 3) and kind != 'GSMCircleCtrPt', 'a circle whose ends are not read')
    end = c if kind == 'GSMCircle3Points' else P.point(part, part.one(d, 'SecondPoint'))
    w, y = P.sub(end, o), P.cross(n, x)
    demand(abs(P.dot(w, w)**.5-r) < CLOSE, 'a circle whose last point does not lie on it')
    at = lambda a: list(P.add(P.add(o, x, r*cos(a)), y, r*sin(a)))
    whole = atan2(P.dot(w, y), P.dot(w, x)) % tau
    demand(1e-6 < whole < tau-1e-6, 'a circle whose two ends are one')
    # About the normal of three points the second one is passed on the way. Else either way round is possible, the shorter first. 3 is the other part.
    ways = [whole] if kind == 'GSMCircle3Points' else sorted((whole, whole-tau), key=abs)
    if limits == 3:
        ways = [whole-tau] if kind == 'GSMCircle3Points' else ways[::-1]
    return [[['arc', at(0), at(a/2), at(a)]] for a in ways]


def _wires(doc, s, seen=()):
    """The readings of a curve, each a list of pieces in space. The likelier first."""
    part = _part(doc)
    kind = part.kind(s)
    demand(s not in seen and len(seen) < 9, 'a ring of definitions')
    if kind in sketch197.SKETCHES:
        from catre import studio as S
        found = S._curves(doc, s)
        demand(not found['unread'] and not found['branch'], 'its path holds curves that are not read, or branches')
        return [_lifted(doc, s, [e for ring in [*(loop['elements'] for loop in found['loops']), *found['open']] for e, _ in ring])]
    if kind == 'FeatureWIREREDGE':
        return [_lifted(doc, *_named(doc, s))]
    if kind == 'GSMLine':
        d = part.one(s, 'TypeObject')
        _off(part, s, 'LineFirstUpto', 'LineSecondUpto')
        _off(part, d, 'Infinite', 'Support')
        if part.kind(d) == 'GSMLinePtPt':
            a, b = (P.point(part, part.one(d, n)) for n in ('FirstPoint', 'SecondPoint'))
            demand(all(part.link(d, n) is None or abs(part.size(d, n)) < 1e-9 for n in ('Length1', 'Length2')), 'a line that runs on past its points')
            return [[['line', list(a), list(b)]]]
        demand(part.kind(d) in ('GSMLinePtDir', 'GSMLineNormal'), f'{part.kind(d)[3:]} is not read')
        line, sizes = P.axis(part, s), [part.size(x) for x in P.listed(part.link(d, 'Values'))]
        demand(len(sizes) == 2 and abs(sizes[1]-sizes[0]) > CLOSE, 'a line whose ends are not read')
        ends = lambda w: [['line', *(list(P.add(line.p, line.d, w*t)) for t in sizes)]]
        return [ends(1), ends(-1)]
    if kind == 'GSMCircle':
        d = part.one(s, 'TypeObject')
        if part.kind(d) != 'GSMCircleCtrRad':
            return _through(part, s, d)
        o, n, x, r, angles = _round(part, s)
        y = P.cross(n, x)
        at = lambda a: list(P.add(P.add(o, x, r*cos(radians(a))), y, r*sin(radians(a))))
        if not angles or abs(abs(angles[1]-angles[0])-360) < 1e-9:
            return [[['circle', list(o), list(n), at(0)]]]
        turn = lambda w: [['arc', *(at(w*(angles[0]+(angles[1]-angles[0])*k/2)) for k in (0, 1, 2))]]
        demand(0 < abs(angles[1]-angles[0]) < 360, 'a circle whose ends are not read')
        return [turn(1), turn(-1)]
    if kind == 'GSMHelix':
        _off(part, s, 'Pitch2', 'PitchLawType', 'RadiusLaw', 'Revolutions', 'TransitionType')
        demand(all(part.link(s, n) is None or abs(part.size(s, n)) < 1e-9 for n in ('Angle1', 'Angle2')), 'a helix with a taper or a start of its own')
        line, start = P.axis(part, part.one(s, 'Direction')), P.point(part, part.one(s, 'RefPoint'))
        pitch, height = part.size(s, 'Pitch'), part.size(s, 'Number')
        w = P.sub(start, line.p)
        demand(pitch > CLOSE and height > CLOSE and dist(P.add(line.p, line.d, P.dot(w, line.d)), start) > CLOSE, 'a helix without pitch, height or radius')
        demand(height/pitch < 100, 'a helix of more than 100 turns')
        way, hand = -1 if part.value(s, 'InvertDirection') else 1, -1 if part.value(s, 'Orientation') else 1
        return [[['helix', list(line.p), [a*x for x in line.d], list(start), pitch, height, b]] for a, b in ((way, hand), (way, -hand), (-way, hand), (-way, -hand))]
    if kind in ('GSMCurve', 'GSMSpline'):
        _off(part, s, 'Support', 'SplineClose', 'Type')
        points = []
        for q in P.listed(part.link(s, 'Elements')):
            if part.kind(q) == 'GSMCurvePt':
                inner = [x for name, v in part.rows[q][1]['links'].items() if name != 'Component' for x in P.listed(v)]
                demand(len(inner) == 1, 'a spline with a direction at a point')
                q = inner[0]
            points.append(list(P.point(part, q)))
        demand(len(points) > 1 and all(dist(a, b) > CLOSE for a, b in zip(points, points[1:])), 'a spline without points')
        return [[['spline', *points]]]
    if kind == 'GSMAssemble':
        _off(part, s, 'SubElementsToRemove')
        ways = [[]]
        for e in P.listed(part.link(s, 'Elements')):
            ways = [a+b for a in ways for b in _wires(doc, e, (*seen, s))]
            demand(len(ways) <= 8, 'a join of curves that can be meant in too many ways')
        return ways
    raise Refused(f'its path is a {kind}')


def _ends(c):
    return None if c[0] in ('circle', 'helix') else (c[1], c[-1])


def chained(curves):
    """The curves one behind the other, each in its own direction or turned, or None."""
    if len(curves) == 1:
        return curves
    if any(_ends(c) is None for c in curves):
        return None
    turned = lambda c: [c[0], *c[:0:-1]]
    left, run = curves[1:], [curves[0]]
    while left:
        for i, c in enumerate(left):
            first, last, (a, b) = run[0][1], run[-1][-1], _ends(c)
            if dist(last, a) < CLOSE or dist(last, b) < CLOSE:
                run.append(c if dist(last, a) < CLOSE else turned(c))
            elif dist(first, b) < CLOSE or dist(first, a) < CLOSE:
                run.insert(0, c if dist(first, b) < CLOSE else turned(c))
            else:
                continue
            del left[i]
            break
        else:
            return None
    return run


def flat(curves):
    """The same path in a plane of its own, as the plan holds the path of a sketch. None where it lies in no plane."""
    if curves[0][0] == 'helix':
        return None
    spots = [q for c in curves for q in (c[1:] if c[0] != 'circle' else [c[1], c[3], P.add(c[1], P.cross(c[2], P.sub(c[3], c[1])))])]
    a = spots[0]
    b = max(spots, key=lambda q: dist(a, q))
    h = P.unit(P.sub(b, a))
    side = lambda q: P.sub(P.sub(q, a), tuple(P.dot(P.sub(q, a), h)*x for x in h))
    far = side(max(spots, key=lambda q: P.dot(side(q), side(q))))
    if P.dot(far, far) < CLOSE**2:                  # one straight line lies in many planes
        far = P.cross(h, min(((1., 0., 0.), (0., 1., 0.), (0., 0., 1.)), key=lambda x: abs(P.dot(x, h))))
    v = P.unit(side(P.add(a, far)))
    n = P.cross(h, v)
    if max(abs(P.dot(P.sub(q, a), n)) for q in spots) > FLAT:
        return None
    to = lambda q: [P.dot(P.sub(q, a), h), P.dot(P.sub(q, a), v)]
    place = dict(plane='frame', frame=[list(a), list(h), list(v)])
    if curves[0][0] == 'circle':
        return dict(place, circle=[*to(curves[0][1]), dist(curves[0][1], curves[0][3])])
    closed = len(curves) > 1 and dist(curves[0][1], curves[-1][-1]) < CLOSE
    points, edges = [to(c[1]) for c in curves]+([] if closed else [to(curves[-1][-1])]), []
    for c in curves:
        edges.append(['line'] if c[0] == 'line' else ['arc', *to(c[2])] if c[0] == 'arc' else ['spline', *map(to, c[2:-1])])
    return dict(place, points=points, edges=edges, **({} if closed else {'open': True}))


@_asked
def path(doc, s):
    """The readings of a path: in a plane of its own as the plan holds one, else dict(space=[…]) with and without a twist.
    A spline in space comes as its pieces of degree 5, six control points each."""
    out = []
    from tools import skin260
    # A curve of a kind that the rows do not give is taken as CATIA stored it (H-260). Its pieces are control points.
    for curves in skin260.instead(doc, s, lambda held: [held] if held else _wires(doc, s), 'curve'):
        run = chained(curves)
        if run is None:
            continue
        level = None if any(c[0] == 'bezier' for c in run) else flat(run)
        if level:
            out.append(level)
            continue
        space = [p for c in run for p in ([['bezier', *map(list, b)] for b in sketch197.beziers([tuple(q) for q in c[1:]])] if c[0] == 'spline' else [c])]
        # Along what CATIA stored the modeller goes in small steps. Its two other ways fail on such curves or come out 1 % off.
        steps = any(c[0] == 'bezier' for c in run)
        out += [dict(space=space, steps=True), dict(space=space, twist=True)] if steps else [dict(space=space), dict(space=space, twist=True)]
    demand(out, 'its path is not one connected curve')
    return out


# ---------------------------------------------------------------- outlines

@_asked
def outline(doc, s):
    """(place, rings) of an outline that is no whole sketch."""
    from tools import skin260
    return skin260.instead(doc, s, lambda held: _ring(held) if held else _outline(doc, s), 'curve')


def _ring(curves):
    """(place, rings) of an outline as CATIA stored it: one closed ring of lines and arcs, or a circle, in a plane."""
    run = chained(curves)
    demand(run and not any(c[0] == 'bezier' for c in run), 'its stored outline is no ring of lines and arcs')
    level = flat(run)
    demand(level and not level.pop('open', False), 'its stored outline is open or lies in no plane')
    place = {k: level.pop(k) for k in ('plane', 'frame')}
    return place, [level]


def _outline(doc, s):
    from catre import studio as S
    part, kind = _part(doc), _part(doc).kind(s)
    if kind == 'FeatureWIREREDGE':
        from tools import regions224
        home, held = _named(doc, s)
        rings, *_ = regions224.bounded(doc.curves, home, {doc.curves.report(e) for e in held})
        return S._frame(doc, home), rings
    if kind == 'GSMCircle':
        o, n, x, r, angles = _round(part, s)
        demand(not angles or abs(abs(angles[1]-angles[0])-360) < 1e-9, 'an arc alone as an outline')
        return dict(plane='frame', frame=[list(o), list(x), list(P.cross(n, x))]), [dict(circle=[0.0, 0.0, r])]
    demand(kind in P.FACE, f'its outline is a {kind}')
    faces = part.faces_of(s)
    demand(len(faces) == 1, 'its outline is a face that several became')
    tree = faces[0]
    made = part.made_face(tree)                     # of a Pad or Pocket with a length, else a refusal
    maker = tree[1]
    home = part.sketch_of(maker)
    f = P.frame(part, home)
    demand(part.kind(maker) == 'Pad' and S._curves(doc, home)['loops'], 'its outline is a face that a Pocket cut')
    if len(tree) == 3:
        o = P.add(f.o, f.n, P.dot(P.sub(made.p, f.o), f.n))
        h, v = f.h, f.v
        if P.dot(made.n, f.n) < 0:
            rings = [S.led(r, lambda q: [q[0], -q[1]]) for r in S._ring(doc, home, 'N')]
            v = P.neg(v)
        else:
            rings = S._ring(doc, home, 'N')
        return dict(plane='frame', frame=[list(o), list(h), list(v)]), rings
    line = part.elements(home)[int(tree[3][2])]
    a, b = (P.add(P.add(f.o, f.h, q[0]), f.v, q[1]) for q in _curves(doc, home).curve(line)[1:3])
    way = part.grows(maker)
    z = sorted((part.size(part.one(maker, 'EndLimit'), 'Length'), -part.size(part.one(maker, 'StartLimit'), 'Length')))
    demand(all(t in (0, 1) for t in part.limit_types(maker)) and z[1]-z[0] > CLOSE, 'its outline is a side without two lengths')
    u = P.unit(P.sub(b, a))
    if P.dot(P.cross(u, way), made.n) < 0:
        a, b, u = b, a, P.neg(u)
    return dict(plane='frame', frame=[list(a), list(u), list(way)]), [dict(points=[[0.0, z[0]], [dist(a, b), z[0]], [dist(a, b), z[1]], [0.0, z[1]]], edges=[['line']]*4)]


def framed(doc, s):
    """(place, rings, whether it is a whole sketch) of any outline."""
    from catre import studio as S
    if doc.objects[s]['kind'] in sketch197.SKETCHES:
        return S._frame(doc, s), S._ring(doc, s, doc.called(s)), True
    return (*outline(doc, s), False)


# ---------------------------------------------------------------- surfaces

@_asked
def surface(doc, s, seen=()):
    """(place, rings, from, to): an outline extruded from one height to another, or a flat piece, where both are 0.
    The height runs along the normal of the place. Open outlines are marked so."""
    from catre import studio as S
    part, kind = _part(doc), _part(doc).kind(s)
    demand(s not in seen, 'a ring of definitions')
    if kind == 'GSMExtrude':
        _off(part, s, 'FirstUpto', 'SecondUpto', 'FirstLimitType', 'SecondLimitType', 'Context')
        base = part.one(s, 'Element1')
        if part.kind(base) in sketch197.SKETCHES:
            place, rings = S._frame(doc, base), S._ring(doc, base, doc.called(base), True)
        else:
            place, rings = outline(doc, base)
        from tools.forms224 import frame_of
        n, d = frame_of(place)[3], P.direction(part, part.one(s, 'Direction'))
        side = P.dot(n, d)*(-1 if part.value(s, 'Orientation') else 1)
        demand(abs(side) > 1-1e-9, 'its surface does not stand at right angles on its outline')
        a, b = sorted((part.size(s, 'Length1')*side, -part.size(s, 'Length2')*side))
        demand(b-a > CLOSE, 'its surface has no height')
        return place, rings, a, b
    if kind == 'GSMFill':
        found = {x for name, v in part.rows[s][1]['links'].items() if name in ('Boundary', 'Elements', 'Element1') for x in P.listed(v)}
        demand(len(found) == 1, 'a fill between several curves')
        _off(part, s, 'Support', 'Supports', 'Point', 'PassingPoint')
        place, rings, _ = framed(doc, *found)
        return place, rings, 0.0, 0.0
    if kind == 'GSMAssemble':
        _off(part, s, 'SubElementsToRemove')
        made = [surface(doc, e, (*seen, s)) for e in P.listed(part.link(s, 'Elements'))]
        walls = [m for m in made if m[3] > m[2]]
        if len(made) == 1:
            return made[0]
        # A tube with flat lids. Each lid has to lie at one of its ends, which the outline of the fill decides.
        demand(len(walls) == 1 and all(_lid(walls[0], m) for m in made if m is not walls[0]), 'its surface is joined of several')
        return walls[0]
    raise Refused(f'its surface is a {kind}')


def _lid(wall, lid):
    """A flat piece at an end of a tube, with the same outline."""
    from tools.forms224 import frame_of
    from catre import studio as S
    (place, rings, a, b), (other, more, _, _) = wall, lid
    o, h, v, n = frame_of(place)
    p, x, y, _ = frame_of(other)
    at = lambda q: P.add(P.add(p, x, q[0]), y, q[1])
    spots = [at(q) for r in more for q in S.traced(r, 4)]
    z = [P.dot(P.sub(q, o), n) for q in spots]
    if max(z)-min(z) > CLOSE or min(abs(z[0]-a), abs(z[0]-b)) > CLOSE or len(rings) != len(more):
        return False
    box = lambda all: [round(c, 2) for r in all for c in S.bounds(r)]
    flat = [S.led(r, lambda q: [P.dot(P.sub(at(q), o), h), P.dot(P.sub(at(q), o), v)]) for r in more]
    return all(abs(p-q) < .02 for p, q in zip(sorted(box(rings)), sorted(box(flat))))


@_asked
def prism(doc, s, kind, name, home):
    """A Pad or Pocket whose outline is no whole sketch. To which side its plane looks no record shows."""
    from tools import forms224
    place, rings = outline(doc, home)
    ends, sizes = forms224.prism(doc, s, kind, name, place, rings), forms224.wall(doc, s)
    demand('upto' not in ends and 'next' not in ends, 'it ends at other geometry, and its outline is no sketch')
    ops = forms224.walls(dict(kind=kind, name=name, **place, **ends), rings, sizes) if sizes else forms224.prisms(kind, name, place, forms224.regions(rings), ends)
    return [forms224.either(op, _sides(ends['from'], ends['to'])) for op in ops]


def _sides(a, b):
    """Along the normal of a place, or the other way."""
    return [{'from': a, 'to': b}, {'from': -b, 'to': -a}]


@_asked
def closed(doc, s, name):
    """A CloseSurface of an extruded outline: a prism. Of another surface: what CATIA stored of it, with flat lids where it is open."""
    from tools import skin260
    home = _part(doc).one(s, 'CloseElement')
    return skin260.instead(doc, home, lambda skin: [dict(kind='close', name=name, skin=skin)] if skin else _tube(doc, home, name))


def _tube(doc, home, name):
    from tools import forms224
    place, rings, a, b = surface(doc, home)
    demand(b > a and not any(r.get('open') for r in rings), 'its surface is open beside its two ends')
    return [forms224.either(op, _sides(a, b)) for op in forms224.prisms('pad', name, place, forms224.regions(rings), {'from': a, 'to': b})]


@_asked
def thick(doc, s, name):
    """A ThickSurface of an extruded outline, which is a thin wall, or of a flat piece, which is a pad."""
    from tools import forms224, skin260
    part = _part(doc)
    top, low, home = part.size(s, 'TopOffset'), part.size(s, 'BotOffset'), part.one(s, 'Surface')
    demand(abs(top+low) > 1e-6 and min(top, low) >= 0, 'its two offsets leave nothing between them')
    # Which side of a stored surface is its top is not known, so the stored solid says it.
    return skin260.instead(doc, home, lambda skin: [forms224.either(dict(kind='thick', name=name, skin=skin), [dict(sides=[top, low]), *([dict(sides=[low, top])] if top != low else [])])]
                           if skin else _wall(doc, home, name, top, low))


def _wall(doc, home, name, top, low):
    from tools import forms224
    place, rings, a, b = surface(doc, home)
    if b == a:
        demand(not any(r.get('open') for r in rings), 'its surface is open')
        return [forms224.either(op, _sides(-low, top)) for op in forms224.prisms('pad', name, place, forms224.regions(rings), {'from': -low, 'to': top})]
    return [forms224.either(op, _sides(a, b)) for op in forms224.walls(dict({'kind': 'pad', 'name': name, 'from': a, 'to': b}, **place), rings, [top, low])]
