"""Curves of a sketch that say only how long they are, read from what CATIA stored of the sketch (H-248).

    python3 -m tools.drawn248 PART      each such curve, and whether the stored edges give it

A curve taken from a face or from another feature holds three numbers in the specification: where it starts and ends along a
curve that is not there, and 1. The result of the sketch has its edges, drawn on a plane with the very axes of the sketch.
The edges that belong to one element run along that curve without a gap, from its first number to its second. Nothing else is
taken. Lines and arcs are stored as pieces of degree 5, so what lies on a line or a circle is given back as one.
"""
import argparse
from math import atan2, cos, dist, hypot, inf, sin, tau
from pathlib import Path
from typing import NamedTuple

EDGE = 0x5e
CLOSE, FLAT = 1e-3, 1e-5                # mm: two ends meet, a point lies on a line or circle
STEPS, MOST = 32, 190                   # points asked of an edge, points a spline may have between its ends


class Run(NamedTuple):
    """Edges one behind the other. `numbers` are points along them, as of a polyline."""
    kind: str
    start: tuple
    end: tuple
    numbers: list
    pieces: list                        # [(line | arc | spline, points)], an arc with one point on its way


def book(raw):
    from tools import brep206, older233
    cgm = brep206.extents(raw)[0]
    try:
        return brep206.walk(cgm)
    except brep206.Open:
        return older233.book(cgm)[0]


def errors():
    from tools import place198
    return (*place198.ERRORS, ValueError, LookupError, TypeError, ZeroDivisionError, AttributeError)


def stored(part, book, sketch):
    """[(chart curve, first, last parameter)] of every edge in the newest result of a sketch that is drawn on its own plane."""
    from tools import brep206, place198
    f, n, out = place198.frame(part, sketch), part.result_of[sketch], []
    for c in part.past['results'][n]['cells']:
        if part.past['cells'].get(c, {}).get('result') != n:
            continue
        for t in part.cell_tags.get(c, ()):
            if book.get(t).kind != EDGE:
                continue
            e = brep206.edge(book, t)
            for name in brep206.in_space(book, e)[1]:
                q = brep206.pcurve(book, name)
                s = brep206.surface(book, q.support)
                if s.kind != brep206.PLANE or max(place198.far(s.x, f.h), place198.far(s.y, f.v)) > 1e-9 or dist(s.origin, f.o) > 1e-6:
                    continue
                a, b = brep206.mapped(book, e, q)[:2]
                out.append((q, min(a, b), max(a, b)))
                break
    return out


def shape(c, lo, hi):
    """One edge as (kind, points). What lies on a line or a circle is one.

    Pieces of degree 5 leave a circle a little between their ends, where place and direction are exact. So the circle is
    the one through both ends with the direction of the first, and the last has to agree."""
    points = along(c, lo, hi)
    a, b = points[0], points[-1]
    long = dist(a, b)
    if long > CLOSE and all(abs((p[0]-a[0])*(b[1]-a[1])-(p[1]-a[1])*(b[0]-a[0])) < FLAT*long for p in points):
        return 'line', [a, b]
    (u, v), (p, q) = c.slope(lo)[:2], c.slope(hi)[:2]
    size, other = hypot(u, v), hypot(p, q)
    if long > CLOSE and size > 1e-9 and other > 1e-9:
        n = -v/size, u/size
        lean = 2*(n[0]*(b[0]-a[0])+n[1]*(b[1]-a[1]))
        r = long*long/lean if abs(lean) > 1e-9 else 0.
        m = a[0]+r*n[0], a[1]+r*n[1]
        # How far such a piece leaves its circle grows with the sixth power of its angle: 0.00035 of the radius at 1.6.
        turn = sum(map(dist, points, points[1:]))/max(abs(r), 1e-9)/(1+len([k for k in getattr(c, 'knots', ()) if lo+1e-9 < k < hi-1e-9]))
        if 1e-6 < abs(r) < 1e6 and abs((b[0]-m[0])*p+(b[1]-m[1])*q) < 1e-5*abs(r)*other and all(abs(dist(w, m)-abs(r)) < 1e-4+(3e-5*abs(r)*turn**6 if turn < 2.3 else 0) for w in points):
            way = points[len(points)//2]
            away = dist(way, m)
            return 'arc', [a, (m[0]+(way[0]-m[0])*abs(r)/away, m[1]+(way[1]-m[1])*abs(r)/away), b]
    if long < CLOSE:
        m = centre(a, points[len(points)//3], points[2*len(points)//3])
        if m and all(abs(dist(w, m)-dist(a, m)) < CLOSE for w in points):
            return 'arc', [a, points[len(points)//2], b]
    return 'spline', sparse(c, lo, hi, points)


def sparse(c, lo, hi, points):
    """Few points that give this curve again within 0.0005 mm, as the CAD program draws a curve through points, or
    within 0.005 mm where 50 are not enough.

    It begins with five, and every piece that is off is halved. So they stand close where the curve turns, as at the nose of a wing."""
    from tools import sketch197
    at = lambda x: tuple(c.at(x)[:2])
    spots = [lo+(hi-lo)*i/4 for i in range(5)]
    while len(spots) <= MOST:
        few = [at(x) for x in spots]
        true = [at(a+(b-a)*i/8) for a, b in zip(spots, spots[1:]) for i in range(8)]+[few[-1]]
        off = [aside(p, true, i) for i, p in enumerate(sketch197.drawn('spline', few))]
        bad = {min(i//8, len(spots)-2) for i, x in enumerate(off) if x > (CLOSE/2 if len(spots) < 50 else 5*CLOSE)}
        if not bad:
            return few
        more = [(spots[i]+spots[i+1])/2 for i in bad if dist(few[i], few[i+1]) > 4*CLOSE]
        if not more:
            break
        spots = sorted([*spots, *more])
    return points


def aside(p, line, i):
    """How far a point lies from a run of points, near the i-th."""
    best = inf
    for a, b in zip(line[max(0, i-3):i+4], line[max(0, i-2):i+5]):
        u, v = b[0]-a[0], b[1]-a[1]
        k = min(max(((p[0]-a[0])*u+(p[1]-a[1])*v)/(u*u+v*v or 1.), 0.), 1.)
        best = min(best, hypot(p[0]-a[0]-k*u, p[1]-a[1]-k*v))
    return best


def centre(a, b, c):
    x, y, u, v = b[0]-a[0], b[1]-a[1], c[0]-a[0], c[1]-a[1]
    d = 2*(x*v-y*u)
    if abs(d) < 1e-12:
        return None
    p, q = x*x+y*y, u*u+v*v
    return a[0]+(v*p-y*q)/d, a[1]+(x*q-u*p)/d


def along(c, a, b):
    n = min(STEPS*max(1, len([k for k in getattr(c, 'knots', ()) if a < k < b])+1), MOST)
    return [tuple(c.at(a+(b-a)*i/n)[:2]) for i in range(n+1)]


def straight(a, b, c):
    """Does b lie between a and c?"""
    x, y, u, v = b[0]-a[0], b[1]-a[1], c[0]-b[0], c[1]-b[1]
    return abs(x*v-y*u) < 1e-7*hypot(x, y)*hypot(u, v) and x*u+y*v > 0


def run(edges, a, b):
    """The edges that lead from a to b without a gap, taken out of the list, or None.

    A closed curve can be counted from anywhere, also from within an edge or from its second time round. Then it has to be as
    long, and to come back to where it began."""
    near, long = 1e-6*max(1., abs(a), abs(b)), b-a

    def lead(first, period):
        c, lo, hi = edges[first]
        used, out, at, last = {first}, [edges[first]], hi, c.at(hi)[:2]
        while long-(size := sum(q-p for _, p, q in out)) > near:
            for k, (c, lo, hi) in enumerate(edges):
                step = (lo-at) % period if period else lo-at
                if k not in used and min(abs(step), abs(step-(period or step))) < near and size+hi-lo <= long+near and dist(c.at(lo)[:2], last) < CLOSE:
                    used.add(k)
                    out.append(edges[k])
                    at, last = hi, c.at(hi)[:2]
                    break
            else:
                return None
        c, lo, _ = out[0]
        return (used, out) if not period or dist(c.at(lo)[:2], last) < CLOSE else None

    begins = [k for k, (_, lo, hi) in enumerate(edges) if abs(lo-a) < near and hi-lo <= long+near]
    found = next(filter(None, (lead(k, None) for k in begins)), None) or next(filter(None, (lead(k, long) for k, e in enumerate(edges) if e[2]-e[1] <= long+near)), None)
    if not found:
        return None
    edges[:] = [e for k, e in enumerate(edges) if k not in found[0]]
    return found[1]


def curve(edges):
    """One curve of a sketch made of these edges: a line, a circle or an arc where it is one, else a run."""
    from tools import sketch197
    pieces = [shape(*e) for e in edges]
    joined = pieces[:1]
    for kind, points in pieces[1:]:                  # two arcs of one circle, or two lines in a row, are one
        was, held = joined[-1]
        whole = {('line', 'line'): [held[0], points[-1]]}.get((was, kind))
        if whole and straight(held[0], held[-1], points[-1]):
            joined[-1] = 'line', whole
        else:
            joined.append((kind, points))
    first, last = pieces[0][1][0], pieces[-1][1][-1]
    if all(kind == 'arc' for kind, _ in pieces):
        middles = [centre(*p) if dist(p[0], p[2]) > CLOSE else None for _, p in pieces]
        rounds = [p for _, p in pieces]
        if len(rounds) == 1 and middles[0] is None:            # one edge all the way round
            p = along(*edges[0])
            middles = [centre(p[0], p[len(p)//3], p[2*len(p)//3])]
        m = middles[0]
        if m and all(q and dist(q, m) < 1e-4 for q in middles):
            r, p = dist(rounds[0][0], m), along(*edges[0])
            angle = [atan2(q[1]-m[1], q[0]-m[0]) for q in (first, p[1], last)]
            turn = 1 if (angle[1]-angle[0]) % tau < tau/2 else -1
            # [x, y, turn, r, a0, a1, s], as a circle that was drawn
            closed = dist(first, last) < CLOSE
            return sketch197.Curve('circle', first, first if closed else last, [*m, 0., r, angle[0], angle[0]+turn*tau if closed else angle[2], float(turn)])
    if len(joined) == 1 and joined[0][0] == 'line':
        (x, y), (u, v) = joined[0][1]
        long = hypot(u-x, v-y)
        return sketch197.Curve('line', (x, y), (u, v), [x, y, (u-x)/long, (v-y)/long, 0., long, 1.])
    points = [first]
    for kind, held in joined:
        if kind == 'arc':
            m = centre(*held)
            a, b, c = (atan2(q[1]-m[1], q[0]-m[0]) for q in held)
            turn = 1 if (b-a) % tau < (c-a) % tau else -1
            sweep, r = turn*(((c-a)*turn) % tau), dist(held[0], m)
            held = [(m[0]+r*cos(a+sweep*i/12), m[1]+r*sin(a+sweep*i/12)) for i in range(13)]
        points += held[1:]
    return Run('polyline', first, first if dist(first, last) < CLOSE else last, points, joined)


def curves(part, book, sketch, wanted):
    """{element: curve} for what the stored edges give. wanted: {element: (first, last)}, the two numbers it holds."""
    edges, out = stored(part, book, sketch), {}
    for t, (a, b) in sorted(wanted.items(), key=lambda x: x[1]):
        found = run(edges, min(a, b), max(a, b)) if abs(b-a) > 1e-6 else None
        if found:
            out[t] = curve(found)
    return out


def give(doc, sketch, unread):
    """Hands the curves of a sketch the specification leaves out to doc.curves. True where there is one. The part is read once."""
    wanted = {t: v[:2] for t in unread if (v := doc.curves.numbers(t)) and len(v) == 3}
    if not wanted or 'places' not in doc.__dict__:
        return False
    try:
        if 'stream' not in doc.__dict__:
            doc.stream = book(doc.places.raw)
        found = curves(doc.places().part, doc.stream, sketch, wanted)
    except errors():
        return False
    doc.curves.given.update(found)
    return bool(found)


def main(argv=None):
    from catre import studio
    from tools import native212, sketch197
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('part', type=Path)
    raw = parser.parse_args(argv).part.read_bytes()
    doc = studio._opened(raw)
    lines, part, held = sketch197.Part(doc.spec), native212.Places(raw, doc.spec)().part, book(raw)
    for s in part.of_kind('PRTSketch'):
        unread = {t: lines.numbers(t) for t in sketch197.outlines(lines, s)['unread']}
        if unread:
            try:
                found = curves(part, held, s, {t: v[:2] for t, v in unread.items() if v and len(v) == 3})
            except errors() as exc:
                print(f'sketch {s}: {exc}')
                continue
            for t in unread:
                c = found.get(t)
                print(f'sketch {s}: element {t} ' + (f'{c.kind}' + (f' of {len(c.pieces)} pieces' if isinstance(c, Run) else '') if c else 'not found'))


if __name__ == '__main__':
    main()
