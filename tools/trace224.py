"""H-224: where a named face or edge lay in the solid it was picked on.

CATIA keeps every intermediate solid (H-206), the history says which cell of it has which name (H-190), and a selection
says in which result it was found (`CurrentResolveScopeInfo`). So the place of a face is known whatever feature made it.

    edge    [[start, middle, end], …]           each piece of it, in mm
    face    dict(kind=…, points=[…])            points of its border, and what surface it is
    spot    dict(on=[…], result=row)            either of them, and the row whose result it lay in

Used only where a name does not do, or to tell pieces of one name apart. It reads only.
"""
from math import dist

from tools import brep206, names190, place198
from tools.names190 import Refused, demand, listed

KINDS = {brep206.PLANE: 'plane', brep206.CYLINDER: 'cylinder', brep206.CONE: 'cone', brep206.SPHERE: 'sphere', brep206.TORUS: 'torus'}
ERRORS = (*place198.ERRORS, brep206.Open, AttributeError, StopIteration)
MOST = 24                                           # points of a border that are given
tidy = lambda p: [round(x, 6)+0.0 for x in p]


def children(tree):
    return set(tree[3:]) if tree[0] == 'S' else {tree}


class Traces:
    """Asked with the row of a selection. Refuses where the part does not keep the solid, or another form of it."""
    def __init__(self, raw, part):
        self.raw, self.part, self._book, self.memo = raw, part, None, {}

    @property
    def book(self):
        if self._book is None:
            from tools import solid224
            form = solid224.stored(self.raw).read()[0]      # older forms come translated (H-233)
            brep206.need(isinstance(form, solid224.Compact), 'a form of the geometry that is not read')
            self._book = form.book
        return self._book

    def _results(self, s, user):
        """The result the name was found in. Where the history has dropped it, older ones than that of the feature that uses it."""
        demand(self.part.past, 'no history')
        results = self.part.past['results']
        inner = self._inner(s)
        named = [n for q in (inner, s) for n in [self.part.value(q, 'CurrentResolveScopeInfo')] if n in results]
        last = self.part.result_of.get(self.part.solid((user, 'ResultOUT')) if user else None, 1 << 40)
        return named or sorted((n for n in results if n < last), reverse=True)[:40]

    def _inner(self, s):
        if self.part.kind(s) == names190.WRAP:
            s = next(iter(listed(self.part.link(s, 'AreteInit'))), None)
        return s

    def _plain(self, tree):
        """A name as both sides can hold it. The history puts the `Result` of its domain around a side of a MultiPad, and
        gives the image of a face in a mirrored body the name of the face itself."""
        if not isinstance(tree, tuple) or tree[0] not in ('E', 'S'):
            return tree
        if self._image(tree):
            return self._plain(tree[3])
        inside = []
        for t in tree[3:]:
            row = self.part.rows.get(t[1]) if t[0] == 'E' and t[2] is None and len(t) == 4 else None
            inside.append(self._plain(t[3] if row and self.part.kind(row[1].get('owner')) == 'ExtrusionDomain' else t))
        return (*tree[:3], *inside)

    def _image(self, tree):
        return tree[0] == 'E' and tree[2] is None and len(tree) == 4 and self.part.kind(tree[1]) == 'Mirror'

    def cells(self, tree, number):
        """The stored faces that have this name in one result. A face that several became may have gathered more names since."""
        exact, wider, before = [], [], []
        want = children(self._plain(tree))
        for c in self.part.past['results'][number]['cells']:
            tags = [t for t in self.part.cell_tags.get(c, ()) if self.part.kernel.kind(t) == brep206.FACE]
            try:
                has = children(self._plain(self.part.cell_name(c))) if tags else set()
            except Refused:
                continue
            if has == want:
                exact += tags
            elif has and want < has:
                wider.append(tags)
            elif has and has < want:
                before.append(tags)                 # this result is older than the union that made them one face
        if any(map(self._image, [tree, *(tree[3:] if tree[0] == 'S' else ())])) and len(exact) != 1:
            return []                               # the face and its image have one name there. Only where both are one it tells
        return exact or (wider[0] if len(wider) == 1 else before[0] if len(before) == 1 and not wider else [])

    def faces(self, s, user=None):
        """(result, for each face of the selection its stored faces)."""
        demand(self.part.kernel, 'no stored geometry')
        trees = self.part.faces_of(self._inner(s))
        for n in self._results(s, user):
            found = [self.cells(t, n) for t in trees]
            if all(found):
                return n, found
        raise Refused('the named face is in no result')

    # ---- R21 and later: trimmed faces

    def _face(self, tag):
        r = self.book.get(tag, brep206.FACE)
        (carrier, *loops), at = brep206.refs(r)
        value = brep206.sign(r.data, at)[0]
        return brep206.Face(tag, carrier, value, 1, tuple(brep206.loop(self.book, t, carrier, value) for t in loops))

    def _shape(self, tags):
        faces = [self._face(t) for t in tags]
        edges = {u.edge: brep206.edge(self.book, u.edge) for f in faces for q in f.loops for u in q.uses}
        points = {v: brep206.refs(self.book.get(v, brep206.VERTEX), 1)[0][0] for e in edges.values() for v in (e.start, e.end)}
        return brep206.shape(self.book, brep206.Solid(0, {0: faces}, edges, points), memo=self.memo)

    def _placed(self, tags, number):
        """These faces with their borders. Where a corner is stated by others only, with all faces of the solid."""
        try:
            return self._shape(tags)
        except brep206.Open:
            every = {t for c in self.part.past['results'][number]['cells'] for t in self.part.cell_tags.get(c, ()) if self.part.kernel.kind(t) == brep206.FACE}
            return self._shape(sorted(every))

    @staticmethod
    def _borders(h, tag):
        """{edge: [start, middle, end]} of one face, in the direction of its border."""
        face, on = next(f for f in h.solid.shells[0] if f.tag == tag), h.surfaces[tag]
        out = {}
        for q in face.loops:
            for k, u in enumerate(q.uses):
                a, b, _ = h.limits[q.tag, k]
                out[u.edge] = [on.at(*h.curves[u.curve].at(t)) for t in (a, (a+b)/2, b)]
        return out

    # ---- what is asked for

    def spot(self, s, user=None):
        """The place of a selection, and the row whose result it was found in."""
        n, found = self.faces(s, user)
        return dict(on=self.edge(s, user) if len(found) == 2 else self.face(s, user), result=self.part.past['results'][n]['entity'])

    def edge(self, s, user=None):
        number, (one, two) = self.faces(s, user)
        try:
            h = self._placed(one+two, number)
            rims = [{e: p for t in tags for e, p in self._borders(h, t).items()} for tags in (one, two)]
            found = [rims[0][e] for e in rims[0] if e in rims[1]]
        except brep206.Open:
            found = self._straight(one, two)
        demand(found, 'the two faces share no edge')
        return [[tidy(p) for p in q] for q in found]

    def _straight(self, one, two):
        """R19 and R20 keep another form. Lines between two corners are read from it, nothing else."""
        k = self.part.kernel
        shared = set().union(*(k.edges_of(t) for t in one)) & set().union(*(k.edges_of(t) for t in two))
        out = []
        for e in sorted(shared):
            line = k.edge(e)
            try:
                ends = [k.point(v) for v in k.refs(e, 5)[:3] if k.kind(v) == brep206.VERTEX]
            except place198.Refused:
                ends = self._along(e, line)
            demand(len(ends) == 2 and all(place198.apart(place198.Line(p, line.d), line) < place198.CLOSE for p in ends), 'an edge that is no line')
            out.append([ends[0], [(a+b)/2 for a, b in zip(*ends)], ends[1]])
        return out

    def _along(self, e, line):
        """Both ends by the parameters an edge has on its line in space. So the axes of the part are stored: edges between two
        planes of the origin, 1,000,000 mm long, whose corners are stated on other curves (H-248)."""
        ends = []
        for station in brep206.edge(self.book, e).stations:
            on = [v for t, (v, arc) in station.items() if self.book.get(t).kind in brep206.WRAPPER and arc == 1]
            demand(len(on) == 1, 'an edge without one curve in space')
            ends.append(tuple(x+on[0]*d for x, d in zip(line.p, line.d)))
        demand(dist(*ends) > place198.CLOSE, 'an edge without length')
        return ends

    def face(self, s, user=None):
        number, (tags,) = self.faces(s, user)
        return [self._seen(t, number) for t in tags]

    def _seen(self, tag, number):
        h = self._placed([tag], number)
        points = [p for rim in self._borders(h, tag).values() for p in rim[:2]]
        kind = KINDS.get(h.surfaces[tag].kind)
        return dict(**({'kind': kind} if kind else {}), points=[tidy(p) for p in points[::1+(len(points)-1)//MOST]])

    def carrier(self, s, user=None):
        """What surface a named face lies on, and the centres of the round borders of a flat one, the widest first."""
        number, (tags,) = self.faces(s, user)
        h = self._placed(tags[:1], number)
        on, rounds = h.surfaces[tags[0]], []
        for q in next(iter(h.solid.shells.values()))[0].loops if len(h.solid.shells[0]) == 1 else next(f for f in h.solid.shells[0] if f.tag == tags[0]).loops:
            for u in q.uses:
                c = h.curves[u.curve]
                if on.kind == brep206.PLANE and c.kind == brep206.CIRCLE:
                    rounds.append((c.radius, on.at(*c.a)))
        rounds.sort(key=lambda t: -t[0])
        centres = []
        for _, p in rounds:
            if all(dist(p, q) > 1e-4 for q in centres):
                centres.append(p)
        return KINDS.get(on.kind), list(on.origin), list(on.z), [tidy(p) for p in centres]
