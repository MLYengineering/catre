"""H-224: rectangular and circular patterns of one feature, written and read row by row.

A pattern of one feature holds `Item` and no copies (H-196). What its senses mean, and what stands behind each:

    Sens1       1 goes along the horizontal direction of the plane Line1 leads to, 0 against it. tools.combine196
                checks the sketch of every copy against this, and no public part breaks the rule (state/h196.json).
    AxialSens   one sentence in formats/h196.md, about faces. The checker compares the size of the turn and not its
                side. H-199 rebuilt ten designs: 1 turns to the right. That is TURN.
    Line2       XY gives x and then y, YZ gives y and then z (H-199, a lead). So a second direction is y beside x, or z beside x or y.

Nothing here ran in CATIA.
"""
from math import cos, pi, sin

from tools import native212
from tools.native212 import LINK, demand

ALONG = {'X': 'XY', 'Y': 'YZ'}                      # the plane whose horizontal direction is the axis
ACROSS = {'Z': 'XY', 'X': 'YZ', 'Y': 'ZX'}          # the plane whose normal is the axis
TURN = 1                                            # 1 if AxialSens 1 turns to the right about the normal of a plane, -1 if to the left
SEEDS = ('pad', 'pocket', 'hole', 'shaft', 'groove')
ROUND = 1e-6                                        # degrees. Closer than this to a full turn is a full turn, in a plan and in a part
NOTHING = -1                                        # neither `Item` nor `ListSpec`: the solid so far
MINUS = 0xffffffff                                  # a place of Site.Posj
UNKNOWN_TURN = 'it is a partial turn, and no record shows to which side AxialSens turns'


def checked(op, name, before, called=None):
    """The plain form of a rectpattern or circpattern of a plan, or a refusal. anew: each copy of a cut is made with the whole tool."""
    return dict(_checked(op, name, before, called), **({'anew': True} if op.get('anew') else {}))


def _checked(op, name, before, called):
    from catre.studio import _number, demand
    count = op.get('count')
    demand(type(count) is int and 2 <= count <= 200, f'{name}: 2 to 200 instances')
    seed, more = before[-1], {}
    if op.get('features') == []:                    # the solid so far, in 36 public designs (H-196)
        seed, more = None, dict(features=[])
    elif 'features' in op:                          # one that stands further back, as in 15 public designs (H-196)
        seed = (called or {}).get(op['features'][0])
        demand(seed is not None and any(seed is o for o in before), f'{name}: what it repeats does not stand before it in its body')
        more = {} if seed is before[-1] else dict(features=[seed['name']])
    demand(seed is None or seed['kind'] in SEEDS and not seed.get('off'), f'{name}: it repeats a pad, pocket, hole, shaft or groove')
    new = dict(kind=op['kind'], name=name, **more, axis=op.get('axis'), count=count)
    if op['kind'] == 'rectpattern':
        demand(op.get('axis') in tuple(ALONG), f'{name}: the direction is X or Y')
        demand(op.get('sense') in (1, -1), f'{name}: the sense is 1 or -1')
        new.update(sense=int(op['sense']), step=_number(op.get('step'), f'{name}, step', 0.001))
        if op.get('dir2') is None:
            demand(op.get('count2') in (None, 1), f'{name}: a second direction has an axis')
            return new
        way, more = op['dir2'], op.get('count2')
        demand(type(way) in (list, tuple) and sorted(map(abs, way)) == [0, 0, 1] and all(type(x) in (int, float) for x in way), f'{name}: the second direction runs along an axis')
        demand(type(more) is int and 2 <= more and more*count <= 1000, f'{name}: 2 instances or more along the second direction, 1000 in all')
        k = [abs(x) for x in way].index(1)
        demand(k > 'XY'.index(op['axis']), f'{name}: the second direction is y beside x, or z')
        return dict(new, dir2=[float(x) for x in way], count2=more, step2=_number(op.get('step2'), f'{name}, second step', 0.001))
    demand(op.get('axis') in tuple(ACROSS), f'{name}: the axis is X, Y or Z')
    if op.get('step') is None:
        return new
    step = _number(op['step'], f'{name}, step', -360, 360)
    demand(abs(step) >= 0.001, f'{name}: the step is no angle')
    if abs(abs(step)*count-360) < ROUND:
        return new                                  # all the way round, the same places to either side
    demand(abs(step)*(count-1) < 360-ROUND, f'{name}: it turns past its first place')
    demand(TURN, f'{name}: {UNKNOWN_TURN}')
    return dict(new, step=step)


def spread(plan):
    """A checked plan with its patterns of holes from xy as single holes, or None if it has no such pattern or another one besides."""
    out = []
    for op in plan['operations']:
        if op['kind'] not in ('rectpattern', 'circpattern'):
            out.append(op)
            continue
        if op.get('features') == []:
            return None
        seed, rect = next(o for o in out if o['name'] == op['features'][0]) if 'features' in op else out[-1], op['kind'] == 'rectpattern'
        if seed['kind'] != 'hole' or 'plane' in seed or 'dir2' in op or not rect and (op['axis'] != 'Z' or 'step' in op):
            return None
        for k in range(1, op['count']):
            x, y = seed['x'], seed['y']
            if rect:
                x, y = x+(op['axis'] == 'X')*k*op['sense']*op['step'], y+(op['axis'] == 'Y')*k*op['sense']*op['step']
            else:
                a = 2*pi*k/op['count']
                x, y = x*cos(a)-y*sin(a), x*sin(a)+y*cos(a)
            out.append(dict(seed, name=f'{seed["name"]}_{k+1}', x=round(x, 9)+0.0, y=round(y, 9)+0.0))
    return dict(plan, operations=out) if len(out) > len(plan['operations']) else None


def simpler(plan):
    """Whether the same part with single holes instead of its patterns can be written complete, with solid and display."""
    from catre.studio import _design
    flat = spread(plan)
    try:
        return bool(flat and _design(flat).build())
    except ValueError:
        return False


def write(rows, op, after):
    """A pattern behind the feature `after`, of that one or of the one it names."""
    at = (straight if op['kind'] == 'rectpattern' else turned)(rows, op, after, **({'seed': rows.find(op['features'][0]) if op['features'] else NOTHING} if 'features' in op else {}))
    if op.get('anew'):
        rows.field(at['the feature'], 'DesignIntent')['value'] = 1
    return at


def straight(rows, op, after, seed=None):
    n, plane, way, more = op['count'], ALONG[op['axis']], op.get('dir2'), op.get('count2', 1)
    features = rows.features()
    sizes = {'.Nb1': n, '.Nb2': more, '.Step1': op['step'], '.Step2': op.get('step2', 20), '.Nu': 1, '.Nv': 1, '.i': 1, '.j': 1, '.AngleXY': 0}
    at = rows.make('RectPattern', op['name'], {('the feature', 'Item'): None if seed == NOTHING else ('to', seed or after), ('the feature', 'Line1'): ('to', native212._plane(rows, plane)), ('the feature', 'Line2'): ('to', native212._plane(rows, 'XY' if way[1] else 'YZ')) if way else None,
                                               ('the feature', 'Sens1'): int(op['sense'] == 1), ('the feature', 'Sens2'): int(not way or sum(way) > 0), ('.Site', 'Posj'): [n, more]+[MINUS]*(n*more-1)}, sizes, ['.Step1']+['.Step2']*bool(way))
    head = at['the feature']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    return at


def turned(rows, op, after, seed=None):
    """The ring of H-212. A step makes it a partial turn."""
    at = native212.turned(rows, op, after, seed)
    if 'step' in op:
        demand(TURN, UNKNOWN_TURN)
        rows.rows[at['.AngularStep']]['parameter']['value'] = abs(op['step'])
        rows.put(at['the feature'], 'AxialSens', 0x1c, 0xc4, '', 'value E8', int((op['step'] > 0) == (TURN > 0)))
    return at


def _round(rows, about, place):
    """What a ring turns about that is no plane of the origin: (lines as [point, direction], is the first one sure).

    A round wall gives its axis, whatever feature made it. About a flat face or a plane CATIA turns along the normal, and no
    record shows through which point: `OriginPoint` is unset there. So that gives several lines, the likelier first.
    """
    from tools import place198
    demand(place and about in rows.rows, 'it has no axis')
    where = place()
    if rows.kind(about) not in (*place198.FACE, 'GSMPlane'):
        return [where.line_of(about)], True
    spots, part, whole = [], where.part, False
    part.held = False
    if rows.kind(about) in place198.FACE:
        try:
            tree, *more = part.faces_of(about)
        except place198.ERRORS as exc:
            raise native212.Refused('its axis is that of no round wall') from exc
        demand(not more, 'its axis is that of no round wall')
        for t in tree[3:] if tree[0] == 'S' else [tree]:
            line, through = _turned_about(part, where, t)
            if line:
                return [line], True
            spots += through
            whole = whole or _round_cap(part, t)
        on = where.carrier_of(about)
        if on and on[0] in native212.ROUND:
            return [[list(map(float, w)) for w in on[1:3]]], True
        spots = (on[3] if on else [])+spots
    o, h, v = where.frame_of(about)                 # o: the origin of the part, seen along the normal
    n, lines = list(place198.cross(h, v)), []
    # About a flat face or a plane CATIA turns through the origin of the part (H-199, 25 designs), and about the cap of a
    # round Pad through its middle. The others are asked of the stored solid only if that does not fit.
    cap = spots[:1] if whole else []
    for p in [*cap, o, *spots]:
        if all(place198.apart(place198.Line(p, n), place198.Line(q, n)) > 1e-4 for q, _ in lines):
            lines.append([list(map(float, p)), n])
    return lines[:6], not part.held


def _round_cap(part, tree):
    """The end or start of a Pad whose outline is one circle around all others."""
    from tools import place198, sketch197
    _, maker, key, *inside = tree if tree[0] == 'E' else ('', None, None)
    if part.kind(maker) not in ('Pad', 'Pocket') or key not in ('1', '2') or inside:
        return False
    try:
        home = part.sketch_of(maker)
        drawn = [_drawn(part, ('E', home, str(n))) for n in part.elements(home)]
        rounds = [v for what, v in drawn if what == 'circle' and sketch197.whole(v)]
        big = max(rounds, key=lambda v: v[3], default=None)
        return big is not None and len(rounds) == len([w for w, _ in drawn if w])
    except (native212.Refused, *place198.ERRORS):
        return False


def _turned_about(part, where, tree):
    """(the axis of the wall one feature made or None, points the normal of a flat face may go through)."""
    from tools import place198
    _, maker, key, *inside = tree if tree[0] == 'E' else ('', None, None)
    kind, line = part.kind(maker), lambda p, d: [list(map(float, p)), list(map(float, d))]
    try:
        what, v = _drawn(part, inside[0]) if key == '0' and len(inside) == 1 else (None, None)
        if kind in ('Shaft', 'Groove') and what:
            p, d = where.axis_of(maker)
            f = place198.frame(part, inside[0][1])
            flat = what == 'line' and abs(place198.dot([v[2]*a+v[3]*b for a, b in zip(f.h, f.v)], d)) < 1e-6
            return (None, [p]) if flat else (line(p, d), [])
        if kind == 'Hole' and what == 'line':
            f = place198.frame(part, inside[0][1])  # its section, which runs along the axis
            return (None, [f.o]) if abs(v[2]) < 1e-6 else (line(f.o, f.h), [])
        if kind in ('Pad', 'Pocket') and what == 'circle':
            f = place198.frame(part, inside[0][1])
            return line(place198.add(place198.add(f.o, f.h, v[0]), f.v, v[1]), f.n), []
        if kind in ('Pad', 'Pocket') and key in ('1', '2'):
            home = part.sketch_of(maker)
            f, rounds = place198.frame(part, home), []
            for n in part.elements(home):
                what, v = _drawn(part, ('E', home, str(n)))
                if what == 'circle':
                    rounds.append((-v[3], place198.add(place198.add(f.o, f.h, v[0]), f.v, v[1])))
            return None, [p for _, p in sorted(rounds)[:3]]+[f.o]
    except (native212.Refused, *place198.ERRORS):
        pass
    return None, []


def _drawn(part, tree):
    """('line' or 'circle', its numbers) of the element of a sketch that a name ends in, also of one taken from the solid."""
    _, sketch, number, *more = tree
    demand(number and number.isdigit() and not more, 'not drawn')
    todo = list(part.owned.get(sketch, ()))
    for e in todo:
        kind = part.kind(e)
        if kind.endswith(('GeometrySet', 'GeomSet')):
            todo += part.owned.get(e, ())
        elif (part.value(e, 'ReportName') or [None])[-1] == int(number):
            v = part.value(e, 'DataBloc')
            what = {'2DLine': 'line', '2DCircle': 'circle'}.get(kind) or 'mported' in kind and {2: 'line', 20: 'circle'}.get(part.value(e, 'DataType'))
            demand(what and v and None not in v, 'not drawn')
            return what, v
    raise native212.Refused('not drawn')


def read(rows, s, name, place=None):
    """A pattern of any public part as an operation, or a refusal that says what it holds besides.

    `DesignIntent` 0: each copy takes away the piece the feature itself took. 1: the whole tool cuts at each place (H-196)."""
    return dict(_read(rows, s, name, place), **anew(rows, s))


def anew(rows, s):
    return {'anew': True} if (rows.field(s, 'DesignIntent') or {}).get('value') == 1 else {}


def _read(rows, s, name, place):
    own = lambda row, field: (rows.field(row, field) or {}).get('value')
    size = lambda *path: native212._size(rows, s, path)
    rect = rows.kind(s) == 'RectPattern'
    item, listed = rows.link(s, 'Item'), [q for q in rows.link(s, 'ListSpec') or [] if rows.kind(q) not in ('PRTSketch', 'Sketch')]
    # A list, one feature, or neither, which is the solid so far (H-196). Studio puts the names.
    items = listed or ([item] if item else None)
    spacings = ('InstanceSpacingList1', 'InstanceSpacingList2') if rect else ('InstanceAngularSpacingList',)
    demand(not any(rows.link(s, k) or own(s, k) for k in spacings), 'its steps differ from place to place')
    # A 3 in Site.Posj is a place like any other, in 8 of 8 designs by the solid (H-199). H-196 took it for an empty one.
    demand(not size('AngleXY'), 'it is turned as a whole')
    if rect:
        demand(size('Nu') == 1 and size('Nv') in (1, None), 'its places are counted in a way that is not known')
        stands = [int(size('i') or 1), int(size('j') or 1)]                # *Position of object in pattern*, counted from 1
        demand(not own(s, 'StaggerChoice'), 'its rows are staggered')
        from tools import forms224
        line, sense, step, count, more = rows.link(s, 'Line1'), own(s, 'Sens1'), size('Step1'), size('Nb1'), size('Nb2')
        demand(count*more > 1, 'it has one place only')
        demand(1 <= stands[0] <= count and 1 <= stands[1] <= max(more, 1), 'the feature it repeats stands outside its places')
        new = dict(kind='rectpattern', name=name, items=items, **({} if stands == [1, 1] else {'at': stands}))
        known = True
        if line in rows.rows and rows.kind(line) == 'GSMPlane' and rows.rows[line]['role'] in ('xy-plane', 'yz-plane'):
            axis = {'xy': 'X', 'yz': 'Y'}[rows.rows[line]['role'][:2]]
            demand(sense in (0, 1) and (step > 0 or count == 1), 'its sense or its step is not in a known form')
            new.update(axis=axis, sense=1 if sense else -1, count=count, step=step)
            one = [{}]
        else:
            demand(count == 1 or line in rows.rows or item, 'its direction is not given by a plane of the origin')
            demand(count == 1 or sense in (0, 1) and step > 0, 'its sense or its step is not in a known form')
            found, known = forms224.along(rows, line, sense, False, place, item) if count > 1 else ([[1.0, 0.0, 0.0]], True)
            one = [dict(dir=d) for d in found]
            new.update(one[0], count=count, step=step or 1.0)
        two = [{}]
        if more > 1:
            at = rows.link(s, 'Line2') or line
            demand(at in rows.rows or item, 'its second direction is not read')
            found, sure = forms224.along(rows, at, own(s, 'Sens2'), True, place, item)
            known = known and sure
            two = [dict(dir2=d) for d in found]
            new.update(two[0], count2=more, step2=size('Step2'))
        flat = lambda a, b: abs(sum(x*y for x, y in zip(a, b))) < 1-1e-6
        either = [{**a, **b} for b in two for a in one if count == 1 or 'dir2' not in b or 'dir' not in a or flat(a['dir'], b['dir2'])]
        demand(either, 'its two directions are one')
        return dict(new, **({'check' if known else 'either': either} if len(either) > 1 else {}))
    demand(size('RadialNumber') == 1, 'it has several rings')
    demand(own(s, 'InstanceRotation') == 1, 'its copies keep their direction')
    about, through, lines, sure = rows.link(s, 'Direction'), rows.link(s, 'OriginPoint'), None, True
    try:
        axis = {'XY': 'Z', 'YZ': 'X', 'ZX': 'Y'}[native212._named_plane(rows, about)]
    except native212.Refused:
        lines, sure = _round(rows, about, place)
    if through:                                     # a point that was chosen for the axis, which keeps its direction
        demand(place, 'its axis goes through a point of its own')
        along = lines[0][1] if lines else [float(c == axis) for c in 'XYZ']
        lines, sure = [[place().point_of(through), along]], False     # two public rings have one, too few to go by the name of the field
    count, step, sense = size('AngularNumber'), size('AngularStep'), own(s, 'AxialSens')
    demand(count > 1, 'it has one place only')
    new = dict(kind='circpattern', name=name, items=items, count=count, **(dict(line=lines[0]) if lines else dict(axis=axis)))
    # `check`: what a counted rule says comes first, and the others are built only where the stored solid is another.
    where = [{}, *(dict(line=q) for q in (lines or [])[1:])]
    words = {True: 'check', False: 'either'}
    if abs(abs(count*step)-360) < ROUND:
        return new if len(where) < 2 else dict(new, **{words[sure]: where})
    place_ = int(size('AngularPosition') or 1)
    demand(sense in (0, 1) and 1 <= place_ <= count, 'its sense or its first place is not in a known form')
    new = dict(new, **({} if place_ == 1 else {'at': place_}))
    # 1 turns to the right about the direction or the outward normal, 0 to the left (H-199, 9 designs and 1).
    step = (step if sense else -step)*(TURN or 1)
    turns = [{}, dict(step=-step)]
    plain = not lines and TURN                      # about an axis of the origin, as it is written here
    return dict(new, step=step, **({} if plain else {words[bool(sure and TURN)]: [{**q, **t} for t in turns for q in where]}))
