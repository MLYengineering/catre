"""H-224: further features of parts CATIA saved, read as operations. Nothing here is written.

    MultiPad, MultiPocket   one pad or pocket for each domain, with the outlines next inside as openings (H-197)
    Rib, Slot               an outline along a path, both whole sketches
    Draft, Thickness, Split, UserPattern
    limits up to a plane or a flat face (types 4 and 5)
    the two directions of a RectPattern
    thin walls of Pad, Pocket, Shaft, Groove, Rib and Slot, and a Shaft, Groove or Pocket whose outline is open

Some fields say to which side something goes, and no record shows which value means which side. There the operation
holds `either`: the possible readings as changes to it, the likelier first. A note says so, and who has the solid that
CATIA stored beside the tree takes the reading that gives this solid (docs/cad/js/settle.js). No reading is chosen here.
"""
from math import atan2, cos, hypot, pi, sin

from tools.native212 import Refused, demand

KINDS = ('MultiPad', 'MultiPocket', 'Rib', 'Slot', 'Draft', 'Thickness', 'TritangentFillet', 'Split', 'UserPattern', 'CloseSurface', 'ThickSurface')
DECIDES = 'no record shows to which side. The stored solid decides'
DOUBTED = 'no record shows that CATIA builds it as it is built here. The stored solid decides'     # a single reading
MOVED = ('translate', 'rotate', 'symmetry', 'scaling')     # of tools.body224
ACTIVE = 'its rows leave open whether it is switched off. The stored solid decides'
PART = 'its rows leave open whether it is a part of the body or a copy beside it. The stored solid decides'
SIDES = 'no record shows which thickness of its wall lies on which side. The stored solid decides'
ENDS = 'its outline is open, and no record shows how it is closed. The stored solid decides'
REPEATS = ('pad', 'pocket', 'hole', 'shaft', 'groove', 'rib', 'slot')       # what a list of a pattern or mirror may hold
AT_NEXT, AT_LAST, TO_PLANE, TO_SURFACE, THROUGH = 2, 3, 4, 5, 6

dot = lambda a, b: sum(x*y for x, y in zip(a, b))
less = lambda a, b: [x-y for x, y in zip(a, b)]
cross = lambda a, b: [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
back = lambda a: [0.0-x for x in a]


def own(rows, s, field):
    return (rows.field(s, field) or {}).get('value')


# ---------------------------------------------------------------- outlines

def regions(rings):
    """What closed outlines fill together: [(outline, those next inside it)]. An island in an opening is filled again."""
    from catre import studio as S
    area = lambda r: (lambda q: (q[2]-q[0])*(q[3]-q[1]))(S.bounds(r))
    rings = sorted(rings, key=area, reverse=True)
    depth = [sum(S._inside(r, q) for q in rings[:n]) for n, r in enumerate(rings)]
    return [(r, [q for q, e in zip(rings, depth) if e == d+1 and S._inside(q, r)]) for r, d in zip(rings, depth) if d % 2 == 0]


def next_inside(rings):
    """Those that lie in none of the others."""
    from catre import studio as S
    return [r for r in rings if not any(q is not r and S._inside(r, q) for q in rings)]


def twins(part, home):
    """Curves of a sketch that lie on top of an earlier one, such as an edge taken from the solid and a line drawn over it."""
    from tools import sketch197 as K
    near, held, out = lambda p, q: hypot(p[0]-q[0], p[1]-q[1]) < K.CLOSE, [], []
    for e in K.profile(part, home):
        c = part.curve(e)
        if c is None or c.kind == 'polyline':
            continue
        if c.kind in ('circle', 'ellipse') and K.whole(c.numbers):
            # Seen from any start: the middle, and how far the curve reaches along four directions.
            x, y, turn, a, b = [*c.numbers[:3], *(c.numbers[3:5] if c.kind == 'ellipse' else [c.numbers[3]]*2)]
            mark = [(x, y), *((hypot(a*cos(turn-w), b*sin(turn-w)), 0) for w in (0, pi/4, pi/2, 3*pi/4))]
            ways = [mark]
        else:
            run = K.drawn(c.kind, c.numbers, 4)
            mark = [run[0], run[len(run)//4], run[len(run)//2], run[3*len(run)//4 if len(run) > 3 else -1], run[-1]]
            ways = [mark, mark[::-1]] if c.kind != 'line' else [[run[0], run[1]], [run[1], run[0]]]
            mark = ways[0]
        if any(len(m) == len(mark) and all(map(near, m, w)) for m in held for w in ways):
            out.append(e)
        else:
            held.append(mark)
    return out


def untied(part, found):
    """Outlines that touch each other in single points, as loops of their own. A curve that ends free or crosses stays what it was."""
    from tools import sketch197 as K
    nodes, at, meet = [], {}, {}

    def node(q):
        n = next((i for i, w in enumerate(nodes) if hypot(q[0]-w[0], q[1]-w[1]) < K.CLOSE), len(nodes))
        nodes.extend([q] if n == len(nodes) else [])
        return n
    whole = [loop for loop in found['loops'] if len(loop['elements']) == 1]
    for e, _ in [t for ring in [*(loop['elements'] for loop in found['loops'] if len(loop['elements']) > 1), *found['open']] for t in ring]:
        c = part.curve(e)
        at[e] = node(c.start), node(c.end)
        for n in at[e]:
            meet.setdefault(n, []).append(e)
    if any(len(w) % 2 for w in meet.values()):
        return found
    left, rings = dict.fromkeys(at), []
    while left:
        path, trail = [], [at[next(iter(left))][0]]
        while True:
            n = trail[-1]
            if n in trail[:-1]:
                i = trail.index(n)
                rings.append(path[i:])
                del path[i:], trail[i+1:]
            e = next((e for e in meet[n] if e in left), None)
            if e is None:
                break
            del left[e]
            way = 1 if at[e][0] == n else -1
            path.append((e, way))
            trail.append(at[e][1 if way == 1 else 0])
    shape = lambda ring: [q for e, way in ring for c in [part.curve(e)] for q in K.drawn(c.kind, c.numbers)[::way][:-1]]
    on = [({n for e, _ in ring for n in at[e]}, shape(ring)) for ring in rings]
    if any(len(a & c) > 1 or K.crossing(b, d) for i, (a, b) in enumerate(on) for c, d in on[:i]):
        return found
    return dict(found, loops=whole+[dict(elements=ring) for ring in rings], open=[], branch=[])


# ---------------------------------------------------------------- thin walls and open outlines

def wall(doc, s):
    """The two thicknesses of a thin wall, or None (H-194). Those of a feature that is no wall stand there all the same."""
    from catre import studio as S
    flag = lambda field: next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == field), None)
    if not flag('Thin'):
        return None
    demand(not flag('MergeThin'), 'the ends of its thin wall run on into the material')
    demand(not flag('NeutralFiber'), 'its thin wall lies evenly about its outline')
    sizes = [S._length(doc, doc.links[s]['links'].get(k)) for k in ('ThickThin1', 'ThickThin2')]
    demand(None not in sizes and min(sizes) >= 0 and sum(sizes) > 1e-6, 'the thicknesses of its thin wall are not read')
    return sizes


def either(op, ways):
    """The operation with further readings. Those it has already go with each."""
    return dict(op, either=[{**a, **b} for a in op.get('either', [{}]) for b in ways])


def walls(op, rings, sizes, pad=False):
    """One operation for the wall along each outline. `thin`: how thick inside a closed outline, or to the left of an open one, and on the other side."""
    if pad and not any(ring.get('open') for ring in rings):
        # The first lies inside, in 7 public designs (H-199). That is a rule, and the other way is tried where the solid is another one.
        return [dict(op, name=op['name'] if n == 0 else f'{op["name"]}_{n+1}', profile=ring, thin=sizes, **({'check': [{}, dict(thin=sizes[::-1])]} if sizes[0] != sizes[1] else {})) for n, ring in enumerate(rings)]
    return [either(dict(op, name=op['name'] if n == 0 else f'{op["name"]}_{n+1}', profile=ring, thin=sizes), [dict(thin=w) for w in ([sizes] if sizes[0] == sizes[1] else [sizes, sizes[::-1]])])
            for n, ring in enumerate(rings)]


def strand(doc, home, name):
    """The one open outline that a sketch holds and nothing else, or None."""
    from catre import studio as S
    found = S._curves(doc, home)
    return None if found['unread'] or found['branch'] or found['loops'] or len(found['open']) != 1 else S._strand(doc, found['open'][0], name)


def heading(path, last):
    """The direction an open outline leaves its last point in, or its first one, seen outwards. None for a spline."""
    from catre import studio as S
    i = -1 if last else 0
    e, p, q = path['edges'][i], *(path['points'][-2:] if last else path['points'][:2])
    if e[0] == 'line':
        d = [q[0]-p[0], q[1]-p[1]]
    elif e[0] == 'arc':
        x, y, _, _, sweep = S.arc(p, e[1:], q)
        a = q if last else p
        d = [y-a[1], a[0]-x] if sweep > 0 else [a[1]-y, x-a[0]]
    elif e[0] == 'ellipse':
        held, a0, sweep = S.oval(p, e, q)
        t = a0+sweep if last else a0
        d = [(S._on(held, t+pi/2)[k]-held[0][k])*(1 if sweep > 0 else -1) for k in (0, 1)]
    else:
        return None
    n = hypot(*d)*(1 if last else -1)
    return [d[0]/n, d[1]/n]


def plain(outline):
    """Whether a closed outline does not cut itself."""
    from catre import studio as S
    ring = S.traced(outline, 8)
    side = lambda a, b, c: (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    parts = list(zip(ring, ring[1:]+ring[:1]))
    for i, (a, b) in enumerate(parts):
        for c, d in parts[i+2:len(parts)-(i == 0)]:
            if side(a, b, c)*side(a, b, d) < 0 and side(c, d, a)*side(c, d, b) < 0:
                return False
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a, b in parts)) > 1e-6


def joined(path, before=(), after=(), edge=('line',)):
    """An open outline run on through further points and closed, the last time by `edge`."""
    points = [*before, *path['points'], *after]
    return dict(points=[list(map(float, q)) for q in points], edges=[['line']]*len(before)+path['edges']+[['line']]*len(after)+[list(edge)])


def beyond(op, path):
    """A Pocket with an open outline takes away all that lies on one side of it. The outline runs on at both ends, far beyond the part."""
    from catre import studio as S
    a, b, c, d = S.bounds(dict(path, open=True))
    mid, far = ((a+c)/2, (b+d)/2), hypot(c-a, d-b)+1000
    ends = []
    for q, u in ((path['points'][0], heading(path, False)), (path['points'][-1], heading(path, True))):
        demand(u, 'its outline is open and ends in a spline')
        w = [q[0]-mid[0], q[1]-mid[1]]
        k = w[0]*u[0]+w[1]*u[1]
        t = -k+(k*k-w[0]**2-w[1]**2+far*far)**.5
        ends.append([q[0]+t*u[0], q[1]+t*u[1]])
    one, two = (atan2(q[1]-mid[1], q[0]-mid[0]) for q in ends)
    sweep = (one-two) % (2*pi)
    out = [joined(path, [ends[0]], [ends[1]], ['arc', mid[0]+far*cos(two+w/2), mid[1]+far*sin(two+w/2)]) for w in (sweep, sweep-2*pi)]
    demand(all(map(plain, out)), 'its outline is open, and its ends run into each other')
    return [either(dict(op, profile=out[0]), [dict(profile=p) for p in out])]


def shut(path, k, groove):
    """Closed outlines that an open one of a Shaft or Groove can mean. Coordinate `k` is the distance from the axis.

    Where both ends lie on the axis, the piece of the axis between them closes it: 80 of 85 open ones (H-197). Else no
    record shows more, and the ends go to the axis at right angles or in their own direction, or in a Groove away from it."""
    from tools.sketch197 import CLOSE
    points = [list(map(float, q)) for q in path['points']]
    path, ends = dict(points=points, edges=path['edges']), (points[0], points[-1])
    off = [abs(q[k]) >= CLOSE for q in ends]
    for q, o, e in zip(ends, off, (path['edges'][0], path['edges'][-1])):
        if not o and e[0] in ('line', 'arc'):
            q[k] = 0.0
    if not any(off):
        found = [joined(path)]
    else:
        foot = lambda q: [q[0], 0.0] if k else [0.0, q[1]]
        ways = [[foot(q) if o else None for q, o in zip(ends, off)]]
        run = []
        for q, o, u in zip(ends, off, (heading(path, False), heading(path, True))):
            t = -q[k]/u[k] if o and u and abs(u[k]) > 1e-9 else -1
            run.append([q[0]+t*u[0], q[1]+t*u[1]] if t > 0 else None)
        if all(r or not o for r, o in zip(run, off)) and any(r and hypot(r[0]-w[0], r[1]-w[1]) > CLOSE for r, w in zip(run, ways[0])):
            ways.append(run)
        found = [joined(path, [a] if a else [], [b] if b else []) for a, b in ways]
        if groove and all(off):
            far = max(abs(q[k]) for q in points)+1000
            out = [[q[0], far*(1 if q[1] > 0 else -1)] if k else [far*(1 if q[0] > 0 else -1), q[1]] for q in ends]
            found.insert(0, joined(path, [out[0]], [out[1]]))
    from catre import studio as S
    spread = lambda p: [q[k] for q in S.traced(p, 24)]
    found = [p for p in found if plain(p) and min(max(spread(p)), -min(spread(p))) < CLOSE]
    demand(found, 'its outline is open and does not end on its axis' if any(off) else 'its outline is open and crosses its axis')
    return found, any(off)


def turned(doc, s, op, name):
    """A Shaft or Groove with its outlines: (operations, how a point of the sketch gets into their frame)."""
    from catre import studio as S
    from tools import sketch197
    home = doc.serials(doc.links[doc.links[s]['links']['Profile']]['links'].get('ProfileList'))
    demand(len(home) == 1 and doc.objects[home[0]]['kind'] in ('PRTSketch', 'Sketch'), 'its profile is not one sketch')
    home, sizes, groove = home[0], wall(doc, s), op['kind'] == 'groove'
    op, to = S._turning(op, S._frame(doc, home), name)
    k = 1 if op['axis'] == 'H' else 0
    if sizes:
        return walls(op, [S.led(p, to) for p in S._ring(doc, home, name, True)], sizes), to
    found, leave = S._curves(doc, home), []
    if found['open'] or found['branch']:
        # A line along the axis makes nothing when it is turned. Without it the rest is closed by the axis.
        flat = lambda c: c and c.kind == 'line' and all(abs(to(q)[k]) < sketch197.CLOSE for q in (c.start, c.end))
        leave = [e for e in sketch197.profile(doc.curves, home) if flat(doc.curves.curve(e))]
        found = S._curves(doc, home, leave)
    if not found['open']:
        rings = [S.led(p, to) for p in S._ring(doc, home, name)] if not leave else [S.led(p, to) for p, _ in S._loops(doc, home, name, leave=leave)]
        return prisms(op.pop('kind'), op.pop('name'), {}, regions(rings), op), to
    drawn = [S.led(p, to) for p, _ in S._loops(doc, home, name, open_=True, leave=leave)]
    ways = [shut(p, k, groove) if p.get('open') else ([p], False) for p in drawn]
    demand(len(drawn) == 1 or not any(loose for _, loose in ways), 'one of its outlines is open and does not end on its axis')
    (found, loose), base = ways[0], dict(op)
    kind = base.pop('kind'), base.pop('name')
    if not loose:
        return prisms(*kind, {}, regions([p for (p, *_), _ in ways]), base), to
    return [either(dict(op, profile=found[0]), [dict(profile=p) for p in found])], to


def prisms(kind, name, place, found, rest):
    """One operation for each region, in one frame and between the same limits."""
    return [{'kind': kind, 'name': name if n == 0 else f'{name}_{n+1}', **place, **rest, 'profile': outer, **({'inner': inner} if inner else {}), **doubt(found)}
            for n, (outer, inner) in enumerate(found)]


def doubt(found):
    """What CATIA does with an island in an opening was met twice and is not shown (H-197). Here it is filled."""
    from catre import studio as S
    return dict(either=[{}]) if any(S._inside(r, q) for r, _ in found for q, _ in found if q is not r) else {}


def frame_of(place):
    from catre.studio import FRAMES
    o, h, v = place.get('frame') or [[0.0]*3, *map(list, FRAMES[place['plane']])]
    return o, h, v, cross(h, v)


def ends_at(doc, limit, place, rings, far=False):
    """How high above the sketch a plane or flat face stands that a limit names, and the place itself.

    `far` takes one that ends at a distance from there, which is then `past` in the place."""
    from catre import studio as S
    from tools import native212
    link, lay = doc.links[limit]['links'], doc.places
    at = link.get('Init')
    demand(isinstance(at, int), 'a limit that names no plane and no face')
    past = S._length(doc, link.get('OffsetFromSurface')) or 0.0
    demand(far or abs(past) < 1e-9, 'a limit at a distance from a face')
    p, h, v = lay().frame_of(at)
    n, (o, x, y, up) = cross(h, v), frame_of(place)
    lean = dot(n, up)
    demand(abs(lean) > 0.02, 'a limit that runs along the direction')
    spots = [(0, 0)] if abs(lean) > 1-1e-9 else [(a, b) for r in rings for q in [S.bounds(r)] for a in (q[0], q[2]) for b in (q[1], q[3])]
    z = [dot(less(p, [o[k]+a*x[k]+b*y[k] for k in range(3)]), n)/lean for a, b in spots]
    new = dict(at=[p, n])
    if abs(past) > 1e-9:
        return z, dict(new, past=past)              # no face lies there, so it has a place and no name
    try:
        new['face'] = native212._face(lay.rows, at, doc.called)
    except (Refused, KeyError, TypeError, IndexError):
        pass                                        # it has a place, and no name that is known here
    return z, new


def limits(doc, holder, kind, place, rings, flag):
    """from, to and what else the two limits of a prism say. `holder` owns them: the feature, or a domain of a MultiPad."""
    from catre import studio as S
    links = doc.links[holder]['links']
    size, through, up, upto = [], False, [], {}
    for limit in (links['EndLimit'], links['StartLimit']):
        link = doc.links[limit]['links']
        mode, side = doc.objects[link['Type']].get('value') or 0, 'from' if size else 'to'
        if mode in (0, 1):                          # a length, as it came or chosen again (H-194)
            size.append(S._length(doc, link['Length']) or 0.0)
        elif mode in (TO_PLANE, TO_SURFACE):
            size.append(None)
            upto[side] = ends_at(doc, limit, place, rings, far=True)
        else:
            demand((kind, mode) in (('pocket', AT_LAST), ('pocket', THROUGH), ('pad', AT_NEXT)), 'a limit that depends on other geometry')
            through = True
            up.append(side if mode != AT_LAST else None)
            size.append(S.LIMIT)
    return size, through, up, upto


def prism(doc, s, kind, name, place, rings, holder=None):
    """The ends of a pad or pocket along the normal of its sketch, as the keys of an operation."""
    from catre import studio as S
    flag = lambda row, field: next((f['value'] for f in doc.objects[row]['fields'] if f['name'] == field), None)
    links, holder = doc.links[s]['links'], holder or s
    size, through, up, upto = limits(doc, holder, kind, place, rings, flag)
    second = doc.links[doc.links[doc.links[holder]['links']['StartLimit']]['links']['Length']]['links'].get('Valby')
    mirrored = not through and (flag(s, 'Sym') == 1 or second is not None and second == links.get('SymRel'))
    demand(not mirrored or not upto, 'it mirrors a limit that is no length')
    if mirrored:
        size[1] = size[0]
    # A pad that ends at the next face, a pocket that ends where the material does. One limit can be such, beside a length.
    up = up[0] if len(up) == 1 else None
    demand(kind == 'pocket' or not through or up, 'a limit that depends on other geometry')
    axis = links.get('Direction')
    turned = bool(axis) and flag(axis, 'Rev') == 1
    way, profile = doc.serials(doc.links[axis]['links'].get('Direction')) if axis else [], doc.serials(links.get('Profile'))
    # The direction is that of the profile in 7,209 of 7,250 Pads (H-194), else a line or plane that may stand at a slant.
    demand(all(q in profile or q in doc.serials(doc.links[profile[0]]['links'].get('ProfileList')) for q in way), 'it does not go along the normal of its sketch')
    a, b = -size[1] if size[1] is not None else None, size[0]
    if turned:
        a, b = -b if b is not None else None, -a if a is not None else None
        up = {'from': 'to', 'to': 'from'}.get(up)
        upto = {{'from': 'to', 'to': 'from'}[k]: v for k, v in upto.items()}
    ends, either = {'from': a, 'to': b}, {}
    demand(not up or all(len(z) == 1 for z, _ in upto.values()), 'a leaning limit beside one at the next face')
    plain = {k: v for k, v in ends.items() if k not in upto}
    named = upto
    ends, upto = _reached(plain, named, place)
    if upto and ends['from'] > ends['to']:          # the face lies on the other side of the sketch
        demand(all(len(z) == 1 for z, _ in upto.values()), 'a leaning limit behind the sketch')
        # The whole feature turns: a distance counts on past the face, and the second length goes the other way (H-199). Two
        # designs show that, so with a second length what lies between the two ends stays a reading.
        other = {'from': 'to', 'to': 'from'}
        between = [dict(zip(('from', 'to'), (ends['to'], ends['from'])))] if any(plain.values()) and not any('past' in v for _, v in upto.values()) else []
        ends, upto = _reached({other[k]: -v or 0.0 for k, v in plain.items()}, {other[k]: v for k, v in named.items()}, place)
        either = dict(either=[{}, *between]) if any(plain.values()) else {}
        turned = not turned
    elif not through and ends['from'] > ends['to']:
        # A length below zero. Each end lies where its length says (H-198), and the only solid with both ends lies between.
        ends, either, turned = {'from': ends['to'], 'to': ends['from']}, dict(either=[{}]), not turned
    demand(ends['to']-ends['from'] > 1e-6, 'its limits leave nothing between them')
    # `turned`: what CATIA calls the end lies at `from` (H-198). studio.read takes that in.
    return {**ends, **({'turned': True} if turned else {}), **({'through': True} if through else {}), **({'next': up} if up else {}), **({'mirrored': True} if mirrored else {}),
            **({'upto': {k: {q: w for q, w in v.items() if q != 'past'} for k, (_, v) in upto.items()}} if upto else {}), **either}


def _reached(plain, upto, place):
    """Both ends, and the limits at planes with the distance behind each taken in: outwards, as its side goes."""
    ends, out, n = dict(plain), {}, frame_of(place)[3]
    for side, (z, at) in upto.items():
        way = at.get('past', 0.0)*(1 if side == 'to' else -1)
        ends[side] = (max if side == 'to' else min)(z)+way
        out[side] = z, dict(at, at=[[p+way*q for p, q in zip(at['at'][0], n)], at['at'][1]]) if way else at
    return ends, out


def domains(doc, s, kind, name):
    """A MultiPad or MultiPocket: each domain picks one outline of the sketch and has limits of its own."""
    from catre import studio as S
    links = doc.links[s]['links']
    homes = doc.serials(links.get('Profile'))
    demand(len(homes) == 1 and doc.objects[homes[0]]['kind'] in ('PRTSketch', 'Sketch'), 'its profile is not one sketch')
    from tools import regions224, sketch197
    home, place, out = homes[0], S._frame(doc, homes[0]), []
    found = S._curves(doc, home)
    clean = not (found['unread'] or found['open'] or found['branch'])
    loops = S._loops(doc, home, name) if clean else []
    for d in doc.serials(links.get('DomainList')):
        ends = doc.links[d]['links']
        if all(not doc.objects[doc.links[q]['links']['Type']].get('value') and not S._length(doc, doc.links[q]['links']['Length']) for q in (ends['EndLimit'], ends['StartLimit'])):
            continue                                # a domain of no length, in 37 of 58 designs (H-194). It adds nothing
        picked = sketch197.taken(doc.curves, d)
        names = {int(n) for _, n in picked or () if str(n).isdigit()}
        demand(names and all(at == home and str(n).isdigit() for at, n in picked), 'an outline is picked in a form that is not read')
        mine = [r for r, held in loops if names & {doc.curves.report(e) for e in held}]
        if len(mine) == 1:
            shapes, sure = [(mine[0], next_inside([r for r, _ in loops if r is not mine[0] and S._inside(r, mine[0])]))], True
        else:
            # Lines that cross or branch, or several outlines. Its region is what the picked curves enclose.
            rings, held, entire = regions224.bounded(doc.curves, home, names)
            shapes, sure = [], entire and len(rings) == 1
            for outer, inner in regions(rings):
                more, runs = regions224.others(doc.curves, home, held, outer, lambda e: S._drawn(doc, e, name))
                shapes.append((outer, next_inside(inner+more)))
                sure = sure and not runs
        rest = prism(doc, s, kind, name, place, [r for r, _ in shapes], d)
        for outer, inner in shapes:
            demand(outer not in [shape['profile'] for shape, _ in out], 'two domains pick one outline')
            out.append(({'profile': outer, **({'inner': inner} if inner else {})}, dict(rest if sure else either({**rest}, [{}]), domain=d)))
    demand(out, 'it has no domain')
    return [{'kind': kind, 'name': name if n == 0 else f'{name}_{n+1}', **place, **rest, **shape} for n, (shape, rest) in enumerate(out)]


# ---------------------------------------------------------------- the others

def swept(doc, rows, s, kind, name):
    """A Rib or Slot: an outline and the curve it is carried along."""
    from catre import studio as S
    sizes = wall(doc, s)
    demand(not own(rows, s, 'MoveProfileToPath'), 'its outline is moved to the path first')
    demand(not any(rows.link(s, k) for k in ('ReferenceCurve', 'Support', 'NeutralFiber')), 'its outline follows a surface or another curve')
    demand(not rows.link(rows.link(s, 'Direction'), 'Direction'), 'its outline keeps a pulling direction')
    for end in ('EndLimit', 'StartLimit'):
        demand(not rows.rows[rows.link(rows.link(s, end), 'Type')].get('value'), 'it ends at other geometry')
    from tools import wire224
    shape, path = (doc.serials(doc.links[rows.link(s, a)]['links'].get(b)) for a, b in (('ExtendedProfile', 'ProfileList'), ('ExtendedCenterCurve', 'Item')))
    demand(len(shape) == len(path) == 1, 'its outline or its path is not one object')
    drawn = lambda q: doc.objects[q]['kind'] in ('PRTSketch', 'Sketch')
    paths = [dict(S._frame(doc, path[0]), **S._path(doc, path[0], name))] if drawn(path[0]) else wire224.path(doc, path[0])
    place, rings = (S._frame(doc, shape[0]), S._ring(doc, shape[0], name, bool(sizes))) if drawn(shape[0]) else wire224.outline(doc, shape[0])
    ops = walls(dict(kind=kind, name=name, **place, path=paths[0]), rings, sizes) if sizes else prisms(kind, name, place, regions(rings), dict(path=paths[0]))
    # A path or an outline that is no sketch has to be confirmed.
    return ops if drawn(path[0]) and drawn(shape[0]) else [either(op, [dict(path=p) for p in paths]) for op in ops]


def lean(doc, rows, s, name, place):
    """A Draft: faces turned about where they meet the neutral face."""
    size = lambda field: S_size(rows, s, field)
    demand(not any(own(rows, s, k) for k in ('Mode', 'BothSidesType', 'Variation', 'PartingEqualNeutral')), 'it is more than one angle from one neutral face')
    demand(not any(rows.link(s, k) for k in ('Parting', 'DraftLimitingElementList', 'DraftSubDomainList', 'Neutral2')), 'it has a parting or limiting element')
    from tools import native212
    at, h, v = place().frame_of(rows.link(s, 'Neutral'))
    found = native212._faces(rows, rows.link(s, 'SupportToDraft'), doc.called, place, s)
    demand(found['faces'], 'it names no face')
    return [dict(kind='draft', name=name, **found, neutral=[at, cross(h, v)], angle=size('Angle'), either=[{}, dict(reverse=True)])]


def between(doc, rows, s, name, place):
    """A TritangentFillet: a round that touches two faces and the one between them, which goes. No radius is stored. 16 public
    ones in 3 designs of 2 producers. In design 960 four are switched on, and the solid is the stored one."""
    from tools import native212
    demand(not own(rows, s, 'BitangencyType'), 'it is a fillet of another kind')
    three = [rows.link(s, k) for k in ('Face1', 'Face2', 'RemoveFace')]
    demand(None not in three, 'it names no three faces')
    return [dict(kind='tritangent', name=name, **native212._faces(rows, three, doc.called, place, s), either=[{}])]


def thicker(doc, rows, s, name, place):
    """A Thickness. The program sets a plate on each face and leaves the corner between two of them out."""
    from tools import native212
    demand(not rows.link(s, 'NonOffset') and not rows.link(s, 'ThickSkin'), 'some of its faces are left out or have a thickness of their own')
    found = native212._faces(rows, rows.link(s, 'FaceList'), doc.called, place, s)
    demand(found['faces'], 'it names no face')
    return [dict(kind='thickness', name=name, **found, thickness=S_size(rows, s, 'Thickness'), either=[{}])]


def split(doc, rows, s, name, place):
    from tools import skin260
    demand(own(rows, s, 'SplitType') in (0, 1), 'its side is not in a known form')
    home = rows.link(s, 'SplitPlane')

    def cut(skin):
        if skin:
            return dict(skin=skin)
        at, h, v = place().frame_of(home)
        return dict(at=[at, cross(h, v)])
    return skin260.instead(doc, home, lambda skin: [dict(kind='split', name=name, **cut(skin), either=[{}, dict(reverse=True)])])


def spots(part, home, count):
    """The points of a sketch that a UserPattern goes to, and whether they are the ones a feature is offered. NbCopy
    counts them and one more (H-194). Where those points are not as many, another sort of point can be meant."""
    own = part.owned.get(home, ())
    held = [*own, *(u for _, taken in part.sets(home) for u in taken)]
    curves = [c for e in held for c in [part.curve(e)] if c]
    tips = [q for e in own for c in [part.curve(e)] if c for q in (c.start, c.end)]
    near = lambda v, all: any(hypot(v[0]-q[0], v[1]-q[1]) < 1e-6 for q in all)
    ends, middles = [q for c in curves for q in (c.start, c.end)], [c.numbers[:2] for c in curves if c.kind in ('circle', 'ellipse')]
    every = [(v[:2], part.flags(e) & 3, e in own) for e in held if part.shape(e) == 'point' for v in [part.numbers(e)] if v and len(v) >= 2]
    free = [(v, help, mine) for v, help, mine in every if not near(v, ends)]
    sorts = [[v for v, help, mine in every if mine and not help and not near(v, tips)], [v for v, help, _ in free if not help], [v for v, help, _ in free if not help and not near(v, middles)],
             [v for v, _, _ in free if not near(v, middles)], [v for v, _, _ in free], [v for v, help, _ in every if not help], [v for v, _, _ in every]]
    for n, found in enumerate(sorts):
        found = [list(map(float, v)) for i, v in enumerate(found) if not n or not near(v, found[:i])]
        if found and len(found) == count:
            return found, not n
    raise Refused('its points are not those of the sketch')


def _goes_to(doc, place, s):
    """The points a UserPattern names one by one, in its order (H-194: 734 of 734), or None."""
    from tools import place198
    try:
        found = [doc.curves.numbers(q) for q in place().part.places(s)] if place else []
    except place198.ERRORS:
        return None
    return [list(map(float, v[:2])) for v in found] if found and all(v and len(v) >= 2 and None not in v[:2] for v in found) else None


def strewn(doc, rows, s, name, place):
    """A UserPattern: one feature again at the points of a sketch."""
    from tools import pattern224
    from catre import studio as S
    demand(rows.link(s, 'Item') and not rows.link(s, 'AnchorPoint'), 'it repeats several features, or from a point of its own')
    demand(3 not in (own(rows, rows.link(s, 'Site'), 'Posj') or [])[2:], 'some of its places are switched off')
    homes = [q for q in rows.link(s, 'ListSpec') or [] if rows.kind(q) in ('PRTSketch', 'Sketch')]
    demand(len(homes) == 1, 'its points are not in one sketch')
    S._loops(doc, homes[0], name, True)             # the rows of the sketches are read once
    points, sure = _goes_to(doc, place, s), True
    if not points:                                  # without those names the number of copies has to do
        points, sure = spots(doc.curves, homes[0], S_size(rows, s, 'NbCopy')-1)
    # A Hole has a point of its own. Which point of another feature goes to the places, no record shows.
    return [dict(kind='userpattern', name=name, items=[rows.link(s, 'Item')], **S._frame(doc, homes[0]), points=points, **pattern224.anew(rows, s), **({} if sure and rows.kind(rows.link(s, 'Item')) == 'Hole' else dict(either=[{}])))]


def S_size(rows, s, *path):
    from tools import native212
    return native212._size(rows, s, path)


def read(doc, rows, s, name, place):
    """The operations one of these features becomes, or a refusal."""
    kind = rows.kind(s)
    if kind in ('MultiPad', 'MultiPocket'):
        return domains(doc, s, kind[5:].lower(), name)
    if kind in ('Rib', 'Slot'):
        return swept(doc, rows, s, kind.lower(), name)
    if kind in ('CloseSurface', 'ThickSurface'):
        from tools import wire224
        return (wire224.closed if kind == 'CloseSurface' else wire224.thick)(doc, s, name)
    return dict(Draft=lean, Thickness=thicker, TritangentFillet=between, Split=split, UserPattern=strewn)[kind](doc, rows, s, name, place)


# ---------------------------------------------------------------- directions of a RectPattern

def along(rows, line, sense, second, place, item=None):
    """The direction a Line1 or Line2 gives: ([[x, y, z], …], is the first one known by a rule).

    Sens 1 goes along it, 0 against it. An edge runs along the cross product of the outward normals of its right and its left
    face of one Pad. The end of a Pad gives the horizontal direction of its sketch and then the vertical one (H-199, 14 and 10 designs).
    So do XY and YZ. ZX is a lead, and so is what a plane or another face says. The others follow, for the stored solid to
    choose from. Where no line is named, the two directions of the sketch of the repeated feature are tried.
    """
    from tools import place198
    way = 1 if sense else -1
    demand(place, 'its direction is not given by a plane of the origin')
    lead = lambda h, v: [w for d in ((v, h) if second else (h, v)) for w in ([way*x for x in d], [-way*x for x in d])]
    if line not in rows.rows:
        homes = [q for q in [rows.link(item, 'Sketch'), *rows.uses(item)] if q in rows.rows and rows.kind(q) in ('PRTSketch', 'Sketch')] if item in rows.rows else []
        demand(homes, 'its direction is not given')
        f = place()._ask(lambda m: m.frame(place().part, homes[0]))
        return lead(f.h, f.v), False
    part = place().part
    if rows.kind(line) in place198.FACE:
        try:
            (tree,) = part.faces_of(line)
            while tree[0] == 'S':
                tree = tree[3]
            if part.kind(tree[1]) in ('Pad', 'Pocket') and tree[2] in ('1', '2') and len(tree) == 3:
                f = place198.frame(part, part.sketch_of(tree[1]))
                return lead(f.h, f.v), True
        except (*place198.ERRORS, Refused):
            pass
    if rows.kind(line) in ('GSMPlane', *place198.FACE):
        part.held = False
        _, h, v = place().frame_of(line)
        role = rows.rows[line]['role'] if rows.kind(line) == 'GSMPlane' else ''
        if role == 'zx-plane':
            return lead(v, h), False                # z and then x, or its own horizontal first: two records, two words
        return lead(h, v), role in ('xy-plane', 'yz-plane')
    d = [way*x for x in place().line_of(line)[1]]
    if rows.kind(line) in place198.EDGE:
        try:
            faces = part.faces_of(line)
            left, right = (part.made_face(t).n for t in faces)
            d = [way*x for x in place198.unit(place198.cross(right, left))]
            # Of one Pad that holds in 18 and 12 designs. It fails at the only edge of a Pocket and at one between two Pads.
            return [d, back(d)], part.kind(faces[0][1]) == 'Pad' and faces[0][1] == faces[1][1]
        except (*place198.ERRORS, Refused):
            pass
    return [d, back(d)], False


def short(doc, s):
    """A feature leads to a row of which only the start is read: itself, through a row it owns, or through what its sketches draw."""
    from tools import sketch197 as K
    lost = {q for q, o in doc.objects.items() if o.get('opaque')}
    if not lost:
        return False
    links = doc.links[s]['links']
    thin = next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == 'Thin'), None)
    idle = set() if thin else {links.get(k) for k in ('ThickThin1', 'ThickThin2')}         # of a wall that is none
    leads = lambda q: {t for to in doc.links[q]['links'].values() for t in doc.serials(to)} if q in doc.links else set()
    near = {t for q in doc.below(s) for t in leads(q)}-idle-{q for q in lost if doc.objects[q]['kind'] == 'MFparameter'}        # names a size once more
    kind = lambda q: K.EARLY.get(doc.objects[q]['kind'], doc.objects[q]['kind']) if q in doc.objects else ''
    drawn = lambda q: K.SHAPES.get(kind(q)) not in (None, 'point') or 'Geom' in kind(q) or 'mported3D' in kind(q)
    held = {q for t in near if kind(t) in K.SKETCHES for q in leads(t) if drawn(q)}
    return bool(lost & (near | held | {q for t in held for q in doc.serials(doc.links[t]['links'].get('_FtrList'))}))


def told(ops):
    """A note for each operation that can be meant in several ways, and for each thread in a sense no public part has.

    `SensThread` 1 can be the hand or the way a thread runs: `RotationSide` stands beside it and is 1 in all 625 (H-194).
    A thread changes no solid, so nothing decides."""
    why = lambda op, ways: (PART if op['kind'] in MOVED else ACTIVE) if any('off' in way for way in ways) else DOUBTED if len(ways) < 2 else SIDES if 'thin' in op else ENDS if 'profile' in ways[0] else DECIDES
    return [f'{op["name"]}: {why(op, op["either"])}' for op in ops if 'either' in op]+[
        f'{op["name"]}: its thread has another sense, and no record shows which. It is taken as left-hand' for op in ops if not op.get('off') and (op.get('left') or (op.get('thread') or {}).get('left'))]
