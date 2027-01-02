"""H-260: the surface a feature works on, as CATIA stored it. Read only.

    skin(raw, serial)    the faces of a surface feature, in the form `catre.studio.solid` gives the faces of a solid
    points(raw, serial)  the places of a point feature

A CloseSurface, a ThickSurface or a Split names a surface feature: a loft, a join, a split, a fill and many more.
CATMFBRP gives the number of this feature a result of its own, and CGMGeom holds that as an open shell: a group (5b) that
names a shell (61) itself, where a volume (65) would stand between the two. Such a shell says 3 where that of a volume
says 1, in all 16,319 of them. So no kind of surface has to be built anew.

It is what CATIA computed last. Where a sketch below it is changed, it stays as it was.
"""
from collections import Counter
from math import fsum

from tools import brep206, solid224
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


def instead(doc, serial, how):
    """What `how` reads from the rows, or else an operation on the stored surface. The refusal of the rows stays where there is none.

    how(None) gives the operations by the rows, how(skin) those with the surface as it is stored."""
    from tools.native212 import Refused
    from tools.place198 import ERRORS
    try:
        return how(None)
    except (Refused, *ERRORS):
        if not isinstance(serial, int) or not hasattr(doc, 'skin'):
            raise
        try:
            found = doc.skin(serial)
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


def skin(raw, serial):
    try:
        return of(*result(raw, serial))
    except Open:
        raise
    except solid224.ERRORS as exc:
        raise Open(f'the stored surface does not read: {exc}') from exc
