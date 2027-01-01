"""H-224: further features of parts CATIA saved, read as operations. Nothing here is written.

    MultiPad, MultiPocket   one pad or pocket for each domain, with the outlines next inside as openings (H-197)
    Rib, Slot               an outline along a path, both whole sketches
    Draft, Thickness, Split, UserPattern
    limits up to a plane or a flat face (types 4 and 5)
    the two directions of a RectPattern

Some fields say to which side something goes, and no record shows which value means which side. There the operation
holds `either`: the possible readings as changes to it, the likelier first. A note says so, and who has the solid that
CATIA stored beside the tree takes the reading that gives this solid (docs/cad/js/settle.js). No reading is chosen here.
"""
from math import hypot

from tools.native212 import Refused, demand

KINDS = ('MultiPad', 'MultiPocket', 'Rib', 'Slot', 'Draft', 'Thickness', 'Split', 'UserPattern')
DECIDES = 'no record shows to which side. The stored solid decides'
DOUBTED = 'no record shows that CATIA builds it as it is built here. The stored solid decides'     # a single reading
MOVED = ('translate', 'rotate', 'symmetry', 'scaling')     # of tools.body224
ACTIVE = 'its rows leave open whether it is switched off. The stored solid decides'
PART = 'its rows leave open whether it is a part of the body or a copy beside it. The stored solid decides'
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


def ends_at(doc, limit, place, rings):
    """How high above the sketch a plane or flat face stands that a limit names, and the place itself."""
    from catre import studio as S
    from tools import native212
    link, lay = doc.links[limit]['links'], doc.places
    at = link.get('Init')
    demand(isinstance(at, int), 'a limit that names no plane and no face')
    demand(abs(S._length(doc, link.get('OffsetFromSurface')) or 0) < 1e-9, 'a limit at a distance from a face')
    p, h, v = lay().frame_of(at)
    n, (o, x, y, up) = cross(h, v), frame_of(place)
    lean = dot(n, up)
    demand(abs(lean) > 0.02, 'a limit that runs along the direction')
    spots = [(0, 0)] if abs(lean) > 1-1e-9 else [(a, b) for r in rings for q in [S.bounds(r)] for a in (q[0], q[2]) for b in (q[1], q[3])]
    z = [dot(less(p, [o[k]+a*x[k]+b*y[k] for k in range(3)]), n)/lean for a, b in spots]
    new = dict(at=[p, n])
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
            upto[side] = ends_at(doc, limit, place, rings)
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
    for side, (z, _) in upto.items():
        ends[side] = (max if side == 'to' else min)(z)
    if upto and ends['from'] > ends['to']:          # the face lies on the other side of the sketch
        demand(all(len(z) == 1 for z, _ in upto.values()), 'a leaning limit behind the sketch')
        either = dict(either=[{}]) if all(map(abs, ends.values())) else {}      # from the sketch to the face is clear, past it is not
        ends = {'from': ends['to'], 'to': ends['from']}
        upto = {{'from': 'to', 'to': 'from'}[k]: v for k, v in upto.items()}
    demand(ends['to']-ends['from'] > 1e-6, 'its limits leave nothing between them')
    return {**ends, **({'through': True} if through else {}), **({'next': up} if up else {}), **({'mirrored': True} if mirrored else {}),
            **({'upto': {k: v for k, (_, v) in upto.items()}} if upto else {}), **either}


def domains(doc, s, kind, name):
    """A MultiPad or MultiPocket: each domain picks one outline of the sketch and has limits of its own."""
    from catre import studio as S
    links = doc.links[s]['links']
    homes = doc.serials(links.get('Profile'))
    demand(len(homes) == 1 and doc.objects[homes[0]]['kind'] in ('PRTSketch', 'Sketch'), 'its profile is not one sketch')
    place, loops, out = S._frame(doc, homes[0]), S._loops(doc, homes[0], name), []
    from tools import sketch197
    inside = lambda q, r: S._inside(q, r)
    for d in doc.serials(links.get('DomainList')):
        picked = sketch197.taken(doc.curves, d)
        demand(picked and all(home == homes[0] for home, _ in picked), 'an outline is picked in a form that is not read')
        names = {int(n) for _, n in picked if str(n).isdigit()}
        mine = [r for r, held in loops if names & {doc.curves.report(e) for e in held}]
        demand(len(mine) == 1, 'a domain does not pick one outline')
        ends = doc.links[d]['links']
        if all(not doc.objects[doc.links[q]['links']['Type']].get('value') and not S._length(doc, doc.links[q]['links']['Length']) for q in (ends['EndLimit'], ends['StartLimit'])):
            continue                                # a domain of no length, in 37 of 58 designs (H-194). It adds nothing
        demand(mine[0] not in [shape['profile'] for shape, _ in out], 'two domains pick one outline')
        within = [r for r, _ in loops if r is not mine[0] and inside(r, mine[0])]
        inner = [r for r in within if not any(q is not r and inside(r, q) for q in within)]
        out.append(({'profile': mine[0], **({'inner': inner} if inner else {})}, prism(doc, s, kind, name, place, mine, d)))
    demand(out, 'it has no domain')
    return [{'kind': kind, 'name': name if n == 0 else f'{name}_{n+1}', **place, **rest, **shape} for n, (shape, rest) in enumerate(out)]


# ---------------------------------------------------------------- the others

def sketch_in(doc, row, field):
    found = doc.serials(doc.links[row]['links'].get(field))
    demand(len(found) == 1 and doc.objects[found[0]]['kind'] in ('PRTSketch', 'Sketch'), 'its outline or its path is not one sketch')
    return found[0]


def swept(doc, rows, s, kind, name):
    """A Rib or Slot: an outline and the curve it is carried along."""
    from catre import studio as S
    demand(not own(rows, s, 'Thin'), 'it is a thin wall along its outline')
    demand(not own(rows, s, 'MoveProfileToPath'), 'its outline is moved to the path first')
    demand(not any(rows.link(s, k) for k in ('ReferenceCurve', 'Support', 'NeutralFiber')), 'its outline follows a surface or another curve')
    demand(not rows.link(rows.link(s, 'Direction'), 'Direction'), 'its outline keeps a pulling direction')
    for end in ('EndLimit', 'StartLimit'):
        demand(not rows.rows[rows.link(rows.link(s, end), 'Type')].get('value'), 'it ends at other geometry')
    shape, path = sketch_in(doc, rows.link(s, 'ExtendedProfile'), 'ProfileList'), sketch_in(doc, rows.link(s, 'ExtendedCenterCurve'), 'Item')
    found = regions(S._ring(doc, shape, name))
    demand(len(found) == 1 and not found[0][1], 'its sketch holds several outlines')
    return [dict(kind=kind, name=name, **S._frame(doc, shape), profile=found[0][0], path=dict(S._frame(doc, path), **S._path(doc, path, name)))]


def lean(doc, rows, s, name, place):
    """A Draft: faces turned about where they meet the neutral face."""
    size = lambda field: S_size(rows, s, field)
    demand(not any(own(rows, s, k) for k in ('Mode', 'BothSidesType', 'Variation', 'PartingEqualNeutral')), 'it is more than one angle from one neutral face')
    demand(not any(rows.link(s, k) for k in ('Parting', 'DraftLimitingElementList', 'DraftSubDomainList', 'Neutral2')), 'it has a parting or limiting element')
    from tools import native212
    at, h, v = place().frame_of(rows.link(s, 'Neutral'))
    faces = [native212._face(rows, q, doc.called) for q in rows.link(s, 'SupportToDraft') or []]
    demand(faces, 'it names no face')
    return [dict(kind='draft', name=name, faces=faces, neutral=[at, cross(h, v)], angle=size('Angle'), either=[{}, dict(reverse=True)])]


def thicker(doc, rows, s, name, place):
    """A Thickness. The program sets a plate on each face and leaves the corner between two of them out."""
    from tools import native212
    demand(not rows.link(s, 'NonOffset') and not rows.link(s, 'ThickSkin'), 'some of its faces are left out or have a thickness of their own')
    faces = [native212._face(rows, q, doc.called) for q in rows.link(s, 'FaceList') or []]
    demand(faces, 'it names no face')
    return [dict(kind='thickness', name=name, faces=faces, thickness=S_size(rows, s, 'Thickness'), either=[{}])]


def split(doc, rows, s, name, place):
    at, h, v = place().frame_of(rows.link(s, 'SplitPlane'))
    demand(own(rows, s, 'SplitType') in (0, 1), 'its side is not in a known form')
    return [dict(kind='split', name=name, at=[at, cross(h, v)], either=[{}, dict(reverse=True)])]


def strewn(doc, rows, s, name, place):
    """A UserPattern: one feature again at the points of a sketch."""
    from catre import studio as S
    demand(rows.link(s, 'Item') and not rows.link(s, 'AnchorPoint'), 'it repeats several features, or from a point of its own')
    demand(3 not in (own(rows, rows.link(s, 'Site'), 'Posj') or [])[2:], 'some of its places are switched off')
    homes = [q for q in rows.link(s, 'ListSpec') or [] if rows.kind(q) in ('PRTSketch', 'Sketch')]
    demand(len(homes) == 1, 'its points are not in one sketch')
    S._loops(doc, homes[0], name, True)             # the rows of the sketches are read once
    part, points = doc.curves, []
    ends = [q for e in part.owned.get(homes[0], ()) for c in [part.curve(e)] if c for q in (c.start, c.end)]
    for e in part.owned.get(homes[0], ()):
        v = part.numbers(e) if part.shape(e) == 'point' and not part.flags(e) & 3 else None
        if v and len(v) >= 2 and not any(hypot(v[0]-q[0], v[1]-q[1]) < 1e-6 for q in ends):
            points.append([float(v[0]), float(v[1])])
    demand(points and S_size(rows, s, 'NbCopy')-1 == len(points), 'its points are not those of the sketch')
    # A Hole has a point of its own. Which point of another feature goes to the places, no record shows.
    return [dict(kind='userpattern', name=name, items=[rows.link(s, 'Item')], **S._frame(doc, homes[0]), points=points, **({} if rows.kind(rows.link(s, 'Item')) == 'Hole' else dict(either=[{}])))]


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
    return dict(Draft=lean, Thickness=thicker, Split=split, UserPattern=strewn)[kind](doc, rows, s, name, place)


# ---------------------------------------------------------------- directions of a RectPattern

def along(rows, line, sense, second, place):
    """The direction a Line1 or Line2 gives, and how it can be meant otherwise: [[x, y, z], …], the likelier first.

    At a plane Line1 is its horizontal direction and Sens1 1 goes along it (H-196). That alone is known. Line2 is taken
    as the vertical one. The sense of an edge, and which direction of a face is meant, no record shows.
    """
    way = 1 if sense else -1
    demand(place, 'its direction is not given by a plane of the origin')
    if rows.kind(line) in ('GSMPlane', 'FeatureFSUR', 'FeatureRSUR'):
        _, h, v = place().frame_of(line)
        one, other = ([way*x for x in d] for d in ((v, h) if second else (h, v)))
        sure = not second and rows.kind(line) == 'GSMPlane'
        return [one] if sure else [one, back(one), other, back(other)]
    one = [way*x for x in place().line_of(line)[1]]
    return [one, back(one)]


def told(ops):
    """A note for each operation that can be meant in several ways."""
    return [f'{op["name"]}: {(PART if op["kind"] in MOVED else ACTIVE) if any("off" in way for way in op["either"]) else DECIDES if len(op["either"]) > 1 else DOUBTED}' for op in ops if 'either' in op]
