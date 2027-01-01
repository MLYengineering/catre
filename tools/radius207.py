"""H-207. Predict a stored solid after a change of one radius from the solid before it, then compare.

    python3 -S -m tools.radius207 BEFORE AFTER          match two bodies and say what moved
    python3 -S -m tools.radius207 --session2            twelve radius edits of the session 2 package
    python3 -S -m tools.radius207 --native DEV          the CAAclean height pair, files named by SHA-256
    python3 -S -m tools.radius207 --saves work/n504     four pairs of saves by CATIA, radii only

The match walks both boundaries as oriented maps: next member of a loop, other use
of an edge. Names, tags, sizes and positions are not used to decide whether
it exists, only to choose among the symmetries of a body. Nothing is written.
"""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import io
import json
from math import dist, fsum, pi
from pathlib import Path
import re
import zipfile

from tools import brep206
from tools.brep206 import CYLINDER, NAMES, Open, PLANE, add, dot, need

ROOT = Path(__file__).resolve().parents[1]
EPS = 1e-7


@dataclass
class Map:
    """Darts (face, loop, place) in the direction of the body, interior on the left seen from outside."""
    ring: dict                     # dart: next dart
    twin: dict                     # dart: the other use of its edge
    start: dict                    # dart: vertex it leaves
    loops: dict                    # face: [first dart of each loop, outer first]
    kind: dict


def boundary(h):
    s, ring, start, by_edge, loops, kind = h.solid, {}, {}, {}, {}, {}
    for f in (f for fs in s.shells.values() for f in fs):
        kind[f.tag] = h.surfaces[f.tag].kind
        loops[f.tag] = []
        for q in sorted(f.loops, key=lambda q: not q.outer):
            n, turn = len(q.uses), f.sign*f.member
            darts = [(f.tag, q.tag, k) for k in range(n)]
            loops[f.tag].append(darts[0])
            for k, u in enumerate(q.uses):
                e = s.edges[u.edge]
                ring[darts[k]] = darts[(k+turn) % n]
                start[darts[k]] = e.start if u.forward == (turn > 0) else e.end
                by_edge.setdefault(u.edge, []).append(darts[k])
    need(all(len(v) == 2 for v in by_edge.values()), 'edge with other than two uses')
    twin = {}
    for a, b in by_edge.values():
        twin[a], twin[b] = b, a
    return Map(ring, twin, start, loops, kind)


def _size(m, dart):
    n, d = 1, m.ring[dart]
    while d != dart:
        n, d = n+1, m.ring[d]
    return n


def matches(a, b, far, limit=5000):
    """One way per first dart to lay the first boundary on the second with its orientation. Darts to darts.

    Equal holes can change places in n! ways. The nearest loop is tried first and the first
    complete match of a start is taken, so positions order the search and never forbid a match.
    """
    if (len(a.ring), sorted(a.kind.values())) != (len(b.ring), sorted(b.kind.values())):
        return
    sides = {d: (a.kind[d[0]], len(a.loops[d[0]]), _size(a, d)) for d in a.ring}
    other = {d: (b.kind[d[0]], len(b.loops[d[0]]), _size(b, d)) for d in b.ring}

    def spread(table, back, seed):
        todo = [seed]
        while todo:
            x, y = todo.pop()
            if x in table or y in back:
                if table.get(x) != y or back.get(y) != x:
                    return False
                continue
            if sides[x] != other[y]:
                return False
            table[x], back[y] = y, x
            todo += [(a.ring[x], b.ring[y]), (a.twin[x], b.twin[y])]
        return True

    budget = [limit]

    def extend(table, back):
        budget[0] -= 1
        need(budget[0] > 0, 'too many symmetries')
        faces = {}
        for x, y in table.items():
            if faces.setdefault(x[0], y[0]) != y[0]:
                return
        if len(set(faces.values())) != len(faces):
            return
        # Loops that no edge connects hang together through their face.
        rest = [x for f in faces for x in a.loops[f] if x not in table]
        if not rest:
            if len(table) == len(a.ring):
                yield table
            return
        x = rest[0]
        for y in sorted((d for d in b.ring if d[0] == faces[x[0]] and d not in back), key=lambda d: far(x, d)):
            t, r = dict(table), dict(back)
            if spread(t, r, (x, y)):
                yield from extend(t, r)

    first = min(a.ring, key=lambda d: (sum(v == sides[d] for v in sides.values()), d))
    for y in b.ring:
        table, back = {}, {}
        if spread(table, back, (first, y)):
            found = next(extend(table, back), None)
            if found:
                yield found


def align(before, after):
    """The match that moves the corners least. None when the boundaries differ."""
    a, b = boundary(before), boundary(after)
    best = None
    for table in matches(a, b, lambda x, y: dist(before.places[a.start[x]], after.places[b.start[y]])):
        corner = {a.start[x]: b.start[y] for x, y in table.items()}
        far = fsum(dist(before.places[v], after.places[w]) for v, w in corner.items())
        if best is None or far < best[0]:
            best = far, {x[0]: y[0] for x, y in table.items()}, corner
    return best and dict(faces=best[1], corners=best[2])


def _axis(s, p):
    """Foot of a point on the axis of a cylinder, and its distance from it."""
    foot = add(s.origin, s.z, dot(add(p, s.origin, -1), s.z))
    return foot, dist(foot, p)


def same_carrier(s, t):
    """Two carriers cover the same set of points, whatever their chart."""
    if s.kind != t.kind or abs(abs(dot(s.z, t.z))-1) > EPS:
        return False
    if s.kind == PLANE:
        return abs(dot(add(t.origin, s.origin, -1), s.z)) < EPS
    if s.kind == CYLINDER:
        return _axis(s, t.origin)[1] < EPS and abs(s.radius-t.radius) < EPS
    return dist(s.origin, t.origin) < EPS and max(abs(s.radius-t.radius), abs(s.minor-t.minor), abs(s.angle-t.angle)) < EPS


def outward(h, face):
    """Outward normal of a face at its first corner."""
    s, f = h.surfaces[face.tag], face
    q = f.loops[0]
    u, v = h.curves[q.uses[0].curve].at(h.limits[q.tag, 0][0])
    n = s.jacobian(u, v)
    size = dot(n, n)**.5
    need(size > 0, 'no normal at a pole')
    return tuple(f.member*x/size for x in n)


@dataclass
class Forecast:
    faces: tuple                   # the walls that take a new radius
    radius: dict                   # wall: radius
    places: dict                   # every vertex, moved or not
    volume: float
    centroid: tuple


def walls(h, radius, near=None):
    """The faces on one cylinder of that radius. Refuses two cylinders, unless a point on the axis says which."""
    faces = [f for fs in h.solid.shells.values() for f in fs
             if h.surfaces[f.tag].kind == CYLINDER and abs(h.surfaces[f.tag].radius-radius) < EPS
             and (near is None or _axis(h.surfaces[f.tag], near)[1] < EPS)]
    need(faces, 'no cylinder of that radius')
    first = h.surfaces[faces[0].tag]
    need(all(same_carrier(first, h.surfaces[f.tag]) for f in faces), 'more than one cylinder of that radius')
    return faces


def hollow(h, face):
    """A wall whose outward normal points to its axis: a bore. Otherwise it is the outside of a pin."""
    s, q = h.surfaces[face.tag], face.loops[0]
    p = s.at(*h.curves[q.uses[0].curve].at(h.limits[q.tag, 0][0]))      # where outward() takes the normal
    return dot(outward(h, face), add(p, _axis(s, p)[0], -1)) < 0


def stretches(h, faces):
    """Walls that share a seam belong to one opening. A cross bore through a tube has two."""
    edges = {f.tag: {u.edge for q in f.loops for u in q.uses} for f in faces}
    groups = []
    for f in faces:
        near = [g for g in groups if any(edges[f.tag] & edges[x.tag] for x in g)]
        groups = [g for g in groups if g not in near]+[[f, *(x for g in near for x in g)]]
    return groups


def forecast(h, radius, target, near=None):
    """One cylinder takes a new radius. Needs no second file."""
    return forecasts(h, [(radius, target, near)])


def forecasts(h, changes):
    """Only the named cylinders take a new radius and their corners move out from the axis."""
    turn = h.integrate()
    places, sizes, gains = dict(h.places), {}, []
    for radius, target, near in changes:
        for faces in stretches(h, walls(h, radius, near)):
            s, height = h.surfaces[faces[0].tag], []
            for f in faces:
                sizes[f.tag] = target
                for u in (u for q in f.loops for u in q.uses):
                    e = h.solid.edges[u.edge]
                    for v in (e.start, e.end):
                        foot, r = _axis(s, h.places[v])
                        need(abs(r-radius) < EPS, 'corner off its wall')
                        places[v] = add(foot, add(h.places[v], foot, -1), target/radius)
                        height.append(dot(add(foot, s.origin, -1), s.z))
            lo, hi = min(height), max(height)
            # A straight wall: full turn, rims at two heights only.
            need(all(min(abs(z-lo), abs(z-hi)) < EPS for z in height), 'wall is not cut square')
            need(abs(fsum(turn['faces'][f.tag] for f in faces)-2*pi*radius*(hi-lo)) < 1e-6, 'wall is not a full turn')
            gains.append(((-1 if hollow(h, faces[0]) else 1)*pi*(target**2-radius**2)*(hi-lo), add(s.origin, s.z, (lo+hi)/2)))
    volume = fsum([turn['volume'], *(g for g, _ in gains)])
    centroid = tuple(fsum([turn['volume']*turn['centroid'][i], *(g*m[i] for g, m in gains)])/volume for i in range(3))
    return Forecast(tuple(sizes), sizes, places, volume, centroid)


def compare(before, after, plan=None):
    """What moved between two bodies, face by face, and how far the forecast was off."""
    link = align(before, after)
    if link is None:
        return dict(same_boundary=False)
    moved, resized, turned, regions = [], [], 0, []
    old = {f.tag: f for fs in before.solid.shells.values() for f in fs}
    new = {f.tag: f for fs in after.solid.shells.values() for f in fs}
    sizes, later = before.integrate(), after.integrate()
    for a, b in link['faces'].items():
        s, t = before.surfaces[a], after.surfaces[b]
        if not same_carrier(s, t):
            (resized if s.kind == t.kind == CYLINDER and same_carrier(replace(s, radius=t.radius), t) else moved).append(a)
        elif abs(sizes['faces'][a]-later['faces'][b]) > EPS:
            regions.append(a)
        if s.kind == PLANE:
            turned += dot(outward(before, old[a]), outward(after, new[b])) < 1-1e-6
    out = dict(same_boundary=True, faces=len(link['faces']), corners=len(link['corners']),
               radius_changed=len(resized), carrier_moved=len(moved), only_trim_changed=len(regions),
               untouched=len(link['faces'])-len(resized)-len(moved)-len(regions), planes_turned=turned,
               corners_moved=sum(dist(before.places[v], after.places[w]) > EPS for v, w in link['corners'].items()),
               volume_mm3=[sizes['volume'], later['volume']],
               centroid_mm=[list(sizes['centroid']), list(later['centroid'])])
    if plan:
        out['forecast'] = dict(
            walls_as_named=sorted(resized) == sorted(plan.faces) and all(
                abs(after.surfaces[link['faces'][f]].radius-plan.radius[f]) < EPS for f in plan.faces),
            corner_error_mm=max(dist(plan.places[v], after.places[w]) for v, w in link['corners'].items()),
            volume_error_mm3=abs(plan.volume-later['volume']),
            centroid_error_mm=dist(plan.centroid, later['centroid']))
    return out


# The runs ------------------------------------------------------------------------------------

REPORT = ROOT/'state/native/2026-12-29-r21sp0-session2/session2_report.txt'
PACKAGE = ROOT/'examples/session2/catre_session2.zip'
# Where a radius occurs more than once the design says which axis is meant: K18 holes one and two
# (examples/regeneration/k18.json), the first of four circles of K11.
CHOICE = {'E16': (-65., -25., 0.), 'E18': (-30., -25., 0.), 'E31': (-78., -40., 0.)}


def readings():
    """Volume and centroid as CATIA reported them, in mm."""
    out = {}
    for line in REPORT.read_text(encoding='utf8', errors='replace').splitlines():
        m = re.fullmatch(r'(\w+\.\w+)\.(volume|cog)=(.*)', line)
        if m:
            try:
                value = [float(x) for x in m[3].split()]
            except ValueError:
                continue
            out.setdefault(m[1], {}).setdefault(m[2], value)
    return {k: (v['volume'][0]*1e9, v['cog']) for k, v in out.items() if len(v) == 2 and len(v['cog']) == 3}


def session2():
    """Forecast from the original alone, against the edited body and against CATIA's own Update of the original."""
    manifest = json.loads((ROOT/'state/h144.json').read_text())
    native, out = readings(), {}
    with zipfile.ZipFile(io.BytesIO(PACKAGE.read_bytes())) as box:
        for name, case in manifest['cases'].items():
            kind = case['dimension'].rsplit('.', 1)[-1]
            if kind not in ('radius', 'diameter', 'head_diameter'):
                continue
            pair = []
            for side in ('original', 'edited'):
                raw = box.read(case[side]['file'])
                need(sha256(raw).hexdigest() == case[side]['sha256'], 'package digest')
                pair.append(brep206.shown(raw)[1])
            half = 1 if kind == 'radius' else 2
            plan = forecast(pair[0], case['from_mm']/half, case['to_mm']/half, CHOICE.get(name))
            row = compare(*pair, plan)
            old = pair[0].integrate()
            key = name.lower()
            # CATIA's states on the original: pending = dimension set, no Update. edited = after that Update.
            seen = {}
            for state, label, want in ((f'n_{key}.pending', 'pending_against_the_old_body', (old['volume'], old['centroid'])),
                                       (f'n_{key}.edited', 'updated_against_the_forecast', (plan.volume, plan.centroid)),
                                       (f'f_n_{key}.fresh', 'restarted_against_the_forecast', (plan.volume, plan.centroid))):
                volume, centre = native[state]
                seen[label] = dict(volume_error_mm3=abs(volume-want[0]), centroid_error_mm=dist(centre, want[1]))
            row.update(layout=case['family'], dimension=case['dimension'],
                       radius_mm=[case['from_mm']/half, case['to_mm']/half], catia=seen)
            out[name] = row
    return out


NATIVE = ('c74e9eaf215756b3caffe7c838a507d0c1bc7312681bdb27d32ad942911d1211',
          'f0bc0143be70983947aa685ff6dd26df21fb3d1c82706b33df1cee5b071bebad')


def native(folder):
    """Two saves by CATIA, Pad 25 then 31 mm. Not a radius: the control that native saves keep the boundary."""
    pair = []
    for digest in NATIVE:
        raw = (Path(folder)/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'input digest')
        pair.append(brep206.shown(raw)[1])
    return compare(*pair)


# Pairs of saves by CATIA in which nothing but radii changed, from the public list of tools/corpus187. Named by git
# blob. The radii and a point on each axis are all that the forecast takes from the later save.
SAVES = {
    'part of 68 faces, one bore': ('aa02e9ef99f85390b32fc1f4717250c8d3d0ebee', '0b4a6975954413508f1342cba82124afefa9df33',
                                   [(3., 3.5, (-10., 0., 10.))]),
    'sleeve, its bore': ('da31bcdaa98e63a093c5f0cb1546d13306d23a33', '7b7cc83c55ae20814fb9a59ab42dd02df91f23f6',
                         [(1.25, 1.5, (0., -6.4, 0.))]),
    'tube, outside and inside': ('d09b3b60a193da3b5b1764e176840e17927fe828', '5f23e1f48a22bf06bf6790bc8aaeb2a210d5a59c',
                                 [(20., 18.75, None), (19.5, 18.5, None)]),
    'two cross bores through two walls': ('a1cde33752486121eb1d233863172e022dc2de96', '1aae4f68ed8e8cab998459c82648b185813733ce',
                                          [(1.2295, 1.7, (0., 0., 10.)), (1.2295, 1.7, (0., 0., 220.))]),
}


def saves(folder):
    """The forecast from a body CATIA saved against the body CATIA saved after the change of radius."""
    from hashlib import sha1
    out = {}
    for name, (*blobs, changes) in SAVES.items():
        pair = []
        for blob in blobs:
            raw = (Path(folder)/(blob+'.CATPart')).read_bytes()
            need(sha1(b'blob %d\0' % len(raw)+raw).hexdigest() == blob, 'input blob')
            pair.append(brep206.shown(raw)[1])
        try:
            plan, why = forecasts(pair[0], changes), None
        except Open as error:          # a bore through the round wall of a tube has no square end
            plan, why = None, str(error)
        out[name] = dict(compare(*pair, plan), radius_mm=[c[:2] for c in changes], forecast_refused=why)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('parts', nargs='*', type=Path)
    parser.add_argument('--session2', action='store_true')
    parser.add_argument('--native', type=Path)
    parser.add_argument('--saves', type=Path, help='folder of tools.corpus187 fetch')
    args = parser.parse_args()
    if args.session2:
        out = session2()
    elif args.saves:
        out = saves(args.saves)
    elif args.native:
        out = native(args.native)
    else:
        need(len(args.parts) == 2, 'two parts')
        out = compare(*(brep206.shown(p.read_bytes())[1] for p in args.parts))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
