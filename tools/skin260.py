"""H-260: the surface a feature works on, as CATIA stored it. Read only.

    skin(raw, serial)    the faces of a surface feature, in the form `catre.studio.solid` gives the faces of a solid
    curve(raw, serial)   the pieces of a wire, such as the path of a Rib, each exact

A CloseSurface, a ThickSurface or a Split names a surface feature: a loft, a join, a split, a fill and many more.
CATMFBRP gives the number of this feature a result of its own, and CGMGeom holds that as an open shell: a group (5b) that
names a shell (61) itself, where a volume (65) would stand between the two. Such a shell says 3 where that of a volume
says 1, in all 16,319 of them. So no kind of surface has to be built anew.

It is what CATIA computed last. Where a sketch below it is changed, it stays as it was.
"""
from math import pi
from struct import unpack_from

from tools import brep206, freeform216, solid224
from tools.brep206 import BODY, EDGE, FACE, LOOP, SHELL, VERTEX, Open, need, refs

SKIN = 3                           # in front of the sides of the faces: 1 an outer shell, 8 or -1 a cavity, 3 an open one
ONE = 0                            # a skin has no volume. Its tag in brep206.Solid


def _faces(book, tags):
    """brep206.Solid of the shells of a skin. The bits of a shell say here only on which side a face looks."""
    shells, edges, points = {}, {}, {}
    for tag in tags:
        r = book.get(tag, SHELL)
        names, i = refs(r)
        n, width = len(names), (len(names)+11)//8
        need(n and len(set(names)) == n, 'shell roster')
        i += len(r.data) > i+width+1 and r.data[i:i+1] == b'\0'
        word = int.from_bytes(r.data[i:i+width], 'little')
        need(word & 15 == SKIN, 'it is no open shell')
        faces = []
        for k, name in enumerate(names):
            f = book.get(name, FACE)
            links, j = refs(f)
            need(links, 'face form')
            carrier, *loops = links
            value, _ = brep206.sign(f.data, j)
            need(loops and len(set(loops)) == len(loops), 'face form')
            ring = tuple(brep206.loop(book, t, carrier, value) for t in loops)
            for use in (u for q in ring for u in q.uses):
                if use.edge not in edges:
                    e = edges[use.edge] = brep206.edge(book, use.edge)
                    for v in (e.start, e.end):
                        points[v] = refs(book.get(v, VERTEX), 1)[0][0]
            faces.append(brep206.Face(name, carrier, value, -1 if word >> k+4 & 1 else 1, ring))
        shells[tag] = faces
    return brep206.Solid(ONE, shells, edges, points)


WIRE, RAIL, LINE = 0x5c, 0x16, 0x0e


def wire(book, body):
    """The curve of one result as pieces in space: ['line', p, q], ['arc', p, on the way, q], ['circle', middle, normal, a point of
    it] and ['bezier', p, …, q] of any degree. They are exact. The order is that of the record, the way of each that of its edge."""
    need(body in book.records and book.records[body].kind == BODY, 'its result is no group')
    tags = refs(book.records[body])[0]
    need(tags and all(book.get(t).kind == WIRE for t in tags), 'its result is no curve')
    return [piece for t in tags for e in refs(book.get(t))[0] for piece in pieces(book, brep206.edge(book, e))]


def pieces(book, edge):
    """One edge in space. Its curve is a spline of its own, or a line or circle in the chart of a plane."""
    a, b = edge.stations
    both = [t for t in a if t in b]
    for t in both:
        r = book.get(t)
        name = brep206.through(book, t)
        inner = book.get(name)
        if inner.kind == RAIL:
            c = freeform216.rail(inner)
            lo, hi = (c.parameter(*x[t]) for x in (a, b))
            return [['bezier' if len(p) > 2 else 'line', *map(list, p)] for p in beziers(c, lo, hi)]
        if inner.kind == LINE and len(inner.data) >= 48:
            v = unpack_from('<6d', inner.data)
            need(abs(sum(x*x for x in v[3:])-1) < 1e-9 and a[t][1] == b[t][1] == 1, 'form of a line in space')
            return [['line', *([p+x[t][0]*d for p, d in zip(v[:3], v[3:])] for x in (a, b))]]
        if inner.kind in (brep206.LINE, brep206.CIRCLE) and len(refs(r)[0] if r.kind in brep206.WRAPPER else [t]) == 1:
            c = brep206.pcurve(book, name)
            s = brep206.surface(book, c.support)
            need(s.kind == brep206.PLANE, 'a curve on a surface that is not flat')
            lo, hi = (c.parameter(*x[t]) for x in (a, b))
            at = lambda u: list(s.at(*c.at(u)))
            if c.kind == brep206.LINE:
                return [['line', at(lo), at(hi)]]
            whole = abs(abs(hi-lo)/c.radius-2*pi) < 1e-9
            return [['circle', list(s.at(*c.a)), list(brep206.cross(s.x, s.y)), at(lo)]] if whole else [['arc', at(lo), at((lo+hi)/2), at(hi)]]
    raise Open('a curve in space of a kind that is not read')


def beziers(c, lo, hi):
    """The pieces of a spline between two parameters, each with the control points of its degree. From hi to lo if hi is less."""
    need(abs(hi-lo) > 1e-9, 'a curve without length')
    a, b = sorted((lo, hi))
    marks = [a, *(k for k in c.knots if a+1e-9 < k < b-1e-9), b]
    out = [[tuple(blossom(c, [x]*(c.degree-k)+[y]*k)) for k in range(c.degree+1)] for x, y in zip(marks, marks[1:])]
    return out if lo < hi else [p[::-1] for p in out[::-1]]


def blossom(c, at):
    """The polar form of a spline: control points of any of its pieces are its values. All of `at` lie in one span."""
    n, flat = c.degree, c.flat
    mid = (min(at)+max(at))/2
    i = max(k for k in range(n, len(flat)-n-1) if flat[k] <= mid and flat[k] < flat[k+1])
    d = [list(c.poles[i-n+k]) for k in range(n+1)]
    for r in range(1, n+1):
        for k in range(n, r-1, -1):
            lo, hi = flat[i-n+k], flat[i+1+k-r]
            w = (at[r-1]-lo)/(hi-lo)
            d[k] = [(1-w)*x+w*y for x, y in zip(d[k-1], d[k])]
    return d[n]


def check(h, close):
    """What a skin has to hold: closed loops, every edge run at most once each way, corners at one place."""
    bad = []
    for (shell, e), uses in brep206.circulation(h.solid).items():
        ways = [w for w, _ in uses]
        if len(set(ways)) != len(ways):
            bad.append(f'edge {e} is run twice the same way')
    for f, q in ((f, q) for faces in h.solid.shells.values() for f in faces for q in f.loops):
        ring = [(h.solid.edges[u.edge].start, h.solid.edges[u.edge].end)[::1 if u.forward else -1] for u in q.uses]
        if any(a[1] != b[0] for a, b in zip(ring, ring[1:]+ring[:1])):
            bad.append(f'loop {q.tag} is open')
    if not (h.gap <= close and h.slack <= close):
        bad.append(f'corners apart by {h.gap:.6g} mm, in the chart by {h.slack:.6g} mm')
    return bad


def of(book, body):
    """The skin of one result."""
    need(body in book.records and book.records[body].kind == BODY, 'its result is no group')
    tags = refs(book.records[body])[0]
    need(tags and all(book.get(t).kind == SHELL for t in tags), 'its result is no surface')
    h = brep206.shape(book, _faces(book, tags))
    width = max(h.gap, h.slack)
    bad = check(h, solid224.LOOSE)
    need(not bad, f'the stored surface does not hold together: {bad[0] if bad else ""}')
    shells = [[solid224.face(h, f) for f in faces] for faces in h.solid.shells.values()]
    return dict(shells=shells, area=h.integrate()['area'], width=width, free=sum(len(u) == 1 for u in brep206.circulation(h.solid).values()))


def instead(doc, serial, how, what='skin'):
    """What `how` reads from the rows, or else an operation on the stored surface. The refusal of the rows stays where there is none.

    how(None) gives them by the rows, how(skin) with the surface as it is stored. what: 'skin' or 'curve', a field of `doc`."""
    from tools.native212 import Refused
    from tools.place198 import ERRORS
    try:
        return how(None)
    except (Refused, *ERRORS):
        if not isinstance(serial, int) or not hasattr(doc, what):
            raise
        try:
            found = getattr(doc, what)(serial)
        except Open:
            found = None
        if found is None:
            raise
        return how(found)


def result(raw, serial):
    """(book, body) of the newest result of a feature."""
    form, history = solid224.stored(raw).read()
    need(history.get(serial), 'no stored result belongs to it')
    need(hasattr(form, 'book'), 'the surfaces of this release are not read')
    return form.book, history[serial][-1]['body']


def bare(tree):
    """A name without the results and sketches that only stand around another name. CATMFBRP leaves them away, the links of a
    feature can hold them."""
    if type(tree) is not tuple:
        return tree
    return bare(tree[3]) if len(tree) == 4 and tree[0] == 'E' and tree[2] is None else tuple(map(bare, tree))


def named(raw, part, tree, serial):
    """Tags of the faces of a stored surface that have this name in CATMFBRP. `part` is tools.place198.Part."""
    need(part.past, 'the history of its faces does not read')
    here = {f['tag'] for shell in skin(raw, serial)['shells'] for f in shell}
    if tree is None:
        need(len(here) == 1, 'a name that does not say which face of the surface is meant')
        return list(here)
    for names in solid224.stored(raw).names(part, serial):
        found = {t for name, tags in names.items() if bare(name) == bare(tree) for t in tags}
        if found:
            need(found <= here, 'a name of a face that the stored surface does not have')
            return sorted(found)
    raise Open('a face that the stored surface does not have')


def solid(raw, serial):
    """The volume of a feature that stands alone in its result, as a skin that is closed."""
    held = solid224.stored(raw).of(serial)
    return dict(shells=held['shells'], area=held['area'], width=held['width'], free=0)


def curve(raw, serial):
    try:
        return wire(*result(raw, serial))
    except Open:
        raise
    except solid224.ERRORS as exc:
        raise Open(f'the stored curve does not read: {exc}') from exc


def skin(raw, serial):
    try:
        return of(*result(raw, serial))
    except Open:
        raise
    except solid224.ERRORS as exc:
        raise Open(f'the stored surface does not read: {exc}') from exc
