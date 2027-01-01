"""H-224: the region that a domain of a MultiPad or MultiPocket takes out of a sketch whose lines cross or branch. Read only.

The domain names the elements its region is bounded by (H-197, tools.sketch197.taken), whole elements even where only a
piece of one bounds it. The named curves alone are cut where they meet, and what they enclose is traced. The region is the
one cell that every named element has a piece of. Where there is none or more than one, nothing is chosen.

    bounded(part, home, picked)     the outlines, the elements that bound them, and whether each does so as a whole
    others(part, home, mine, …)     what else of the sketch lies in an outline, and whether anything runs into it
"""
from math import atan2, cos, dist, hypot, sin, tau

from tools import sketch197 as K
from tools.native212 import demand

NEAR = K.CLOSE
WHY = 'a domain does not pick one outline'


class Piece:
    """A curve from one share of its length to another. Lines and arcs can be cut, others only count whole."""
    def __init__(self, s, curve, a=0.0, b=1.0):
        self.s, self.curve, self.a, self.b = s, curve, a, b
        self.cuts, self.same = curve.kind in ('line', 'circle'), {s}

    def at(self, t):
        """The point at a share of the whole curve."""
        v, kind = self.curve.numbers, self.curve.kind
        if kind == 'line':
            return K.place(kind, v, v[4]+(v[5]-v[4])*t)
        if kind in ('circle', 'ellipse'):
            return K.place(kind, v, v[-3]+K.sweep(v)*t)
        return tuple(self.run[round(t*(len(self.run)-1))])

    @property
    def round(self):
        """A whole circle or ellipse, which has no ends."""
        return self.curve.kind in ('circle', 'ellipse') and K.whole(self.curve.numbers)

    @property
    def run(self):
        if 'drawn' not in self.__dict__:
            self.drawn = K.drawn(self.curve.kind, self.curve.numbers, 64)
        return self.drawn

    def shares(self, q):
        """Where a point lies on the curve: shares from 0 to 1, or nothing."""
        v = self.curve.numbers
        if self.curve.kind == 'line':
            n = v[2]**2+v[3]**2
            t = (((q[0]-v[0])*v[2]+(q[1]-v[1])*v[3])/n-v[4])/(v[5]-v[4])
        else:
            w = K.sweep(v)
            t = ((atan2(q[1]-v[1], q[0]-v[0])-v[2]-v[-3])*(1 if w > 0 else -1) % tau)/abs(w)
            t = 0.0 if not self.round and dist(self.at(0), q) < NEAR else t     # just in front of the start
        t = min(1.0, max(0.0, t))
        return [t] if dist(self.at(t), q) < NEAR else []

    def points(self):
        n = 1 if self.curve.kind == 'line' else 24
        if not self.cuts:
            return self.run
        return [self.at(self.a+(self.b-self.a)*k/n) for k in range(n+1)]


def _meet(a, b):
    """Points that two lines or circles have in common, as if both went on."""
    v, w = a.curve.numbers, b.curve.numbers
    if a.curve.kind != 'line' and b.curve.kind == 'line':
        return _meet(b, a)
    if a.curve.kind == 'line':
        d = hypot(v[2], v[3])
        dx, dy = v[2]/d, v[3]/d
        if b.curve.kind == 'line':
            k = dx*w[3]-dy*w[2]
            if abs(k) < 1e-9*hypot(w[2], w[3]):
                return []
            t = ((w[0]-v[0])*w[3]-(w[1]-v[1])*w[2])/k
            return [(v[0]+t*dx, v[1]+t*dy)]
        t = (w[0]-v[0])*dx+(w[1]-v[1])*dy
        x, y = v[0]+t*dx, v[1]+t*dy
        h = w[3]**2-(x-w[0])**2-(y-w[1])**2
        if h < -2*w[3]*NEAR:
            return []
        h = max(0.0, h)**.5
        return [(x-h*dx, y-h*dy), (x+h*dx, y+h*dy)]
    d = dist(v[:2], w[:2])
    if d < NEAR or d > v[3]+w[3]+NEAR or d < abs(v[3]-w[3])-NEAR:
        return []
    k = (d*d+v[3]**2-w[3]**2)/(2*d)
    h, dx, dy = max(0.0, v[3]**2-k*k)**.5, (w[0]-v[0])/d, (w[1]-v[1])/d
    return [(v[0]+k*dx-h*dy, v[1]+k*dy+h*dx), (v[0]+k*dx+h*dy, v[1]+k*dy-h*dx)]


def cells(part, serials):
    """Every bounded cell of these curves: [[(piece, way)], …], each against the clock. Loose ends are left out."""
    curves = {s: part.curve(s) for s in serials}
    demand(None not in curves.values(), 'a domain is bounded by a curve that is not read')
    whole = [Piece(s, c) for s, c in curves.items()]
    pieces = []
    for p in whole:
        marks = set()
        for q in whole:
            if q is p:
                continue
            if p.cuts and q.cuts:
                found = [x for x in _meet(p, q) if q.shares(x)]+[q.at(0), q.at(1)]*(not q.round)
                marks |= {t for x in found for t in p.shares(x)}
            else:
                demand(not K.crossing(p.run, q.run) and not _touch(p, q), 'a domain is bounded by a spline or an ellipse that another curve runs into')
        if p.round and marks:                       # a circle starts where it is first cut, not where its row starts
            marks = sorted(marks)
            marks = [t for i, t in enumerate(marks) if dist(p.at(t), p.at(marks[i-1])) >= NEAR] or marks[:1]
            marks.append(marks[0]+1.0)
        else:
            marks = sorted(marks | {0.0, 1.0})
            marks = [t for i, t in enumerate(marks) if p.round or not i or dist(p.at(t), p.at(marks[i-1])) >= NEAR]
        pieces += [Piece(p.s, p.curve, a, b) for a, b in zip(marks, marks[1:])]
    nodes = []

    def node(q):
        n = next((i for i, w in enumerate(nodes) if dist(q, w) < 2*NEAR), len(nodes))
        nodes.extend([q] if n == len(nodes) else [])
        return n
    held = []
    for p in pieces:
        u, v, mid = node(p.at(p.a)), node(p.at(p.b)), p.at((p.a+p.b)/2)
        twin = next((q for q, a, b in held if {u, v} == {a, b} and dist(mid, q.at((q.a+q.b)/2)) < NEAR), None)
        if twin:                                    # two curves that lie on top of each other
            twin.same.add(p.s)
        else:
            held.append((p, u, v))
    while True:
        degree = [sum((u == n)+(v == n) for _, u, v in held) for n in range(len(nodes))]
        kept = [e for e in held if degree[e[1]] > 1 and degree[e[2]] > 1]
        if len(kept) == len(held):
            break
        held = kept
    leaving = {}
    for i, (p, u, v) in enumerate(held):
        run = p.points()
        for n, line, way in ((u, run, 1), (v, run[::-1], -1)):
            leaving.setdefault(n, []).append(((i, way), line))
    turn = {}
    for n, out in leaving.items():
        # The way each one leaves, seen at one small distance, so that arcs that start alike are told apart.
        reach = min(max(dist(line[0], q) for q in line) for _, line in out)/8
        angle = {e: _bearing(held[e[0]][0], e[1], reach) for e, _ in out}
        order = sorted(angle, key=angle.get)
        gaps = [(angle[b]-angle[a]) % tau for a, b in zip(order, order[1:]+order[:1])] if len(order) > 1 else [tau]
        demand(min(gaps) > 1e-7, 'two curves of a domain run into each other without a corner')
        turn.update({e: order[k-1] for k, e in enumerate(order)})
    found, done = [], set()
    for start in [(i, way) for i in range(len(held)) for way in (1, -1)]:
        ring, e = [], start
        while e not in done:
            done.add(e)
            ring.append(e)
            e = turn[e[0], -e[1]]                   # the next to the right of where it came from keeps the cell on the left
        if ring and K.area([q for i, way in ring for q in held[i][0].points()[::way][:-1]]) > NEAR**2:
            found.append([(held[i][0], way) for i, way in ring])
    return found


def _bearing(piece, way, reach):
    """The direction from an end of a piece to where it has gone as far as `reach`."""
    a, b = (piece.a, piece.b) if way == 1 else (piece.b, piece.a)
    o = piece.at(a)
    low, high = 0.0, next(k/64 for k in range(1, 65) if dist(piece.at(a+(b-a)*k/64), o) >= reach)
    if not piece.cuts:
        q = piece.at(a+(b-a)*high)
        return atan2(q[1]-o[1], q[0]-o[0])
    for _ in range(50):
        t = (low+high)/2
        low, high = (t, high) if dist(piece.at(a+(b-a)*t), o) < reach else (low, t)
    q = piece.at(a+(b-a)*high)
    return atan2(q[1]-o[1], q[0]-o[0])


def _touch(p, q):
    """One of the two ends on the other, away from that one's ends."""
    for a, b in ((p, q), (q, p)):
        ends = [b.at(0), b.at(1)]
        for x in (a.at(0), a.at(1)):
            if min(dist(x, e) for e in ends) >= NEAR and _off(x, b.run) < 1e-2:
                return True
    return False


def _off(q, run):
    """How far a point is from a polygon line."""
    best = 1e18
    for a, b in zip(run, run[1:]):
        d = (b[0]-a[0], b[1]-a[1])
        n = d[0]**2+d[1]**2
        t = min(1.0, max(0.0, ((q[0]-a[0])*d[0]+(q[1]-a[1])*d[1])/n)) if n else 0.0
        best = min(best, dist(q, (a[0]+t*d[0], a[1]+t*d[1])))
    return best


def outline(ring):
    """A cell as an outline of a plan. Pieces of one element that follow each other become one again."""
    ring = [[p.s, p.curve, *((p.a, p.b) if way == 1 else (p.b, p.a)), p] for p, way in ring]
    k = next((i for i, r in enumerate(ring) if r[0] != ring[i-1][0]), 0)
    runs = []
    for s, c, a, b, p in ring[k:]+ring[:k]:
        if runs and runs[-1][0] == s and dist(p.at(a), p.at(runs[-1][3])) < NEAR and (b-a)*(runs[-1][3]-runs[-1][2]) > 0:
            runs[-1][3] += b-a
        else:
            runs.append([s, c, a, b, p])
    s, c, a, b, p = runs[0]
    if len(runs) == 1:
        if c.kind == 'circle':
            return dict(circle=[*c.numbers[:2], c.numbers[3]])
        if c.kind == 'ellipse':
            return dict(ellipse=_held(c.numbers))
    points, edges = [], []
    for s, c, a, b, p in runs:
        if c.kind == 'polyline':
            line = (p.run if b > a else p.run[::-1])
            points += [list(q) for q in line[:-1]]
            edges += [['line']]*(len(line)-1)
            continue
        points.append(list(p.at(a)))
        mid = list(p.at((a+b)/2))
        edges.append(['line'] if c.kind == 'line' else ['arc', *mid] if c.kind == 'circle' else ['ellipse', mid, *_held(c.numbers)] if c.kind == 'ellipse'
                     else ['spline', *(list(q) for q in c.numbers[1:-1][::1 if b > a else -1])])
    return dict(points=points, edges=edges)


def _held(v):
    x, y, turn, a, b = v[:5]
    return [[x, y], [x+a*cos(turn), y+a*sin(turn)], [x-b*sin(turn), y+b*cos(turn)]]


def bounded(part, home, numbers):
    """The outlines that the named elements make, one for each group of them that hangs together, the elements, and whether
    each bounds its outline as a whole. Only of such the region is known (H-197), not of pieces that others cut out."""
    inner = [e for _, held in part.sets(home) for e in held]
    named = {n: [e for e in dict.fromkeys([*K.profile(part, home), *part.owned.get(home, ()), *inner]) if part.report(e) == n] for n in numbers}
    demand(all(len(found) == 1 for found in named.values()), 'a domain names a curve that its sketch does not hold once')
    mine = [found[0] for found in named.values()]
    found, left, out, entire = cells(part, mine), set(mine), [], True
    covers = [set().union(*(p.same for p, _ in ring)) for ring in found]
    for group in _groups(found):
        whole = set().union(*(covers[i] for i in group))
        fit = [i for i in group if covers[i] == whole]
        demand(len(fit) == 1, WHY)
        out.append(outline(found[fit[0]]))
        entire = entire and all(p.b-p.a > 1-1e-9 for p, _ in found[fit[0]])
        left -= whole
    demand(out and not left, WHY)              # an element that bounds nothing here
    return out, mine, entire


def _groups(found):
    """Cells that share a corner, together."""
    spots = [{(round(q[0]/NEAR/4), round(q[1]/NEAR/4)) for p, _ in ring for q in (p.at(p.a), p.at(p.b))} for ring in found]
    near = lambda a, b: any((x+i, y+j) in b for x, y in a for i in (-1, 0, 1) for j in (-1, 0, 1))
    out = []
    for i, mark in enumerate(spots):
        joined = [g for g in out if any(near(mark, spots[k]) for k in g)]
        out = [g for g in out if g not in joined]+[[i, *(k for g in joined for k in g)]]
    return out


def others(part, home, mine, region, drawn):
    """What else of the sketch lies in a region: its closed outlines, and whether anything there is no clean outline.

    `drawn` makes an outline of a plan of a list of elements."""
    from tools import forms224
    from catre import studio as S
    leave = {*mine, *forms224.twins(part, home)}
    found = K.outlines(part, home, leave)
    if found['branch']:
        found = forms224.untied(part, found)
    ring = S.traced(region, 48)

    def enters(run):
        """Some of it lies inside and away from the edge."""
        return any(K.inside(q, ring) and _off(q, ring+ring[:1]) > .01 for q in run)
    dense = lambda run: [(a[0]+(b[0]-a[0])*k/16, a[1]+(b[1]-a[1])*k/16) for a, b in zip(run, run[1:]) for k in range(17)]
    runs = bool(found['unread']) or any(enters(dense(Piece(e, part.curve(e)).points())) for chain in found['open'] for e, _ in chain)
    within = []
    for loop in found['loops']:
        one = drawn(loop['elements'])
        run = S.traced(one, 16)
        run = dense(run+run[:1])
        if enters(run):
            clean = not found['branch'] and all(K.inside(q, ring) or _off(q, ring+ring[:1]) < .01 for q in run)
            within += [one]*clean
            runs = runs or not clean
    return within, runs
