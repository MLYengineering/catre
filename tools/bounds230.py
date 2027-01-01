"""H-230. Predict stored first-feature group bounds without using the target floats."""
import argparse
from collections import Counter, defaultdict
import json
from math import atan2, ceil, cos, dist, floor, hypot, isfinite, pi, sin, tau
from pathlib import Path
import struct

from tools import roots227 as root
from tools.faces215 import Part, Open, dev209, journal210, need, release


def extrema(a, b, lo, hi):
    """Stationary angles of a*cos(t)+b*sin(t) on an unwrapped interval."""
    if a or b:
        lo, hi = sorted((lo, hi))
        need(isfinite(lo) and isfinite(hi) and hi-lo <= 4*tau, 'angle_range')
        start = atan2(b, a)
        for k in range(ceil((lo-start)/pi), floor((hi-start)/pi)+1):
            yield start+k*pi


def turns(s, lo, hi):
    for x, y in zip(s.x, s.y):
        yield from extrema(x, y, lo, hi)


def meridian(s, u, lo, hi):
    q = u/s.scale[0]
    sv = s.scale[1]
    for x, y, z in zip(s.x, s.y, s.z):
        for v in extrema(x*cos(q)+y*sin(q), z, lo/sv, hi/sv):
            yield s.at(u, v*sv)


def rectangle(s, a, b, lo, hi):
    """At fixed v first optimize the azimuth, then optimize v at each candidate."""
    su = s.scale[0]
    for q in (a/su, b/su, *turns(s, a/su, b/su)):
        yield s.at(q*su, lo)
        yield s.at(q*su, hi)
        yield from meridian(s, q*su, lo, hi)


def bounds(points):
    need(points and all(len(p) == 3 and all(isfinite(x) and abs(x) < 1e7 for x in p)
                        for p in points), 'points')
    return tuple(v for axis in zip(*points) for v in (min(axis), max(axis)))


def packed(box, margin=0.):
    return struct.pack('<6f', *(q+margin*(1 if i % 2 else -1) for i, q in enumerate(box)))


def common_margin(box, stored):
    """Intersect outward-margin intervals using the two actual binary32 neighbours."""
    low, high = 0., float('inf')
    for j, (v, f) in enumerate(zip(box, stored, strict=True)):
        need(isfinite(f) and abs(f) < 1e8, 'stored_box')
        n, = struct.unpack('<I', struct.pack('<f', abs(f)))
        left, right = (struct.unpack('<f', struct.pack('<I', m))[0]
                       for m in (max(0, n-1), n+1))
        if not n:
            left = -right
        if f < 0:
            left, right = -right, -left
        a, b = (left+f)*.5-v, (right+f)*.5-v
        if j % 2 == 0:
            a, b = -b, -a
        low, high = max(low, a), min(high, b)
    return low, high


class Older:
    """Absolute-ID E5 and A8/B5 records. Only the surface evaluator is shared with H-206."""

    def __init__(self, x, geo):
        need(x.family in ('E5', 'AB'), 'family')
        self.x, self.g = x, geo
        self.e5 = x.family == 'E5'
        self.surfaces = {}

    def surface(self, tag):
        if tag not in self.surfaces:
            self.surfaces[tag] = self._surface(tag)
        return self.surfaces[tag]

    def kind(self, t):
        need(t in self.x.records, 'unresolved')
        return self.x.records[t].kind

    def data(self, t):
        self.kind(t)
        r = self.x.records[t]
        return self.x.cgm[r.payload:r.end]

    def refs(self, t):
        d = self.data(t)
        n, pos = journal210.token(d, 0)
        need(n <= len(d)-pos, 'count')
        out = []
        for _ in range(n):
            key, pos = journal210.token(d, pos)
            self.kind(key)
            out.append(key)
        return out, d[pos:]

    def _surface(self, tag):
        g = self.g
        code = self.kind(tag)
        kind = code-0xc8+g.PLANE if self.e5 else code
        d = self.data(tag)
        need(g.PLANE <= kind <= g.TORUS and d[:1] == b'\x80', 'carrier')
        if self.e5 and kind == g.PLANE:
            need(len(d) >= 26 and d[25] < 64 and len(d) == 122-8*d[25].bit_count(), 'mask')
            axes = []
            at = 26
            for bit in range(6):
                if d[25] & (1 << bit):
                    axes.append(0.)
                else:
                    axes.append(struct.unpack_from('<d', d, at)[0])
                    at += 8
            d = d[:25]+struct.pack('<6d', *axes)+d[at:]
        need(len(d) == (121, 137, 185, 153, 201)[kind-g.PLANE], 'carrier_size')
        v = struct.unpack_from(f'<{(len(d)-1)//8}d', d, 1)
        need(all(isfinite(q) for q in v), 'carrier_number')
        x, y = v[3:6], v[6:9]
        z = g.cross(x, y) if kind in (g.PLANE, g.CYLINDER) else v[9:12]
        if kind == g.SPHERE:
            need(v[12] > 0 and v[17] > 0, 'sphere')
            x, y, z = (tuple(q/v[12] for q in a) for a in (x, y, z))
        g.frame(x, y, z)
        args = tag, kind, v[:3], x, y, z
        if kind == g.PLANE:
            need(v[9:11] == (1., 1.), 'plane')
            return g.Surface(*args)
        if kind == g.CYLINDER:
            need(v[9] > 0 and v[14:16] == (1., 1.), 'cylinder')
            return g.Surface(*args, v[9], scale=(v[9], 1.))
        if kind == g.CONE:
            need(0 < v[12] < pi/2 and v[18] > 0 and v[19:21] == (1., 0.), 'cone')
            return g.Surface(*args, v[13], angle=v[12], scale=(v[18], 1.))
        if kind == g.SPHERE:
            return g.Surface(*args, 0., v[12], scale=(v[17], v[17]))
        need(v[13] > 0 and min(v[22:24]) > 0, 'torus')
        return g.Surface(*args, v[12], v[13], scale=v[22:24])

    def line(self, tag):
        need(self.kind(tag) == (0x96 if self.e5 else 0x18), 'line')
        (surf,), d = self.refs(tag)
        if self.e5:
            mode = 1
        else:
            mode, d = d[0], d[1:]
        if mode == 1:
            u, v, du, dv, lo, hi = struct.unpack('<6d', d)
        else:
            need(mode in (5, 9), 'line_mode')
            z, lo, hi = struct.unpack('<3d', d)
            u, v, du, dv = (z, 0., 0., 1.) if mode == 5 else (0., z, 1., 0.)
        need(all(map(isfinite, (u, v, du, dv, lo, hi))) and lo < hi and hypot(du, dv) > 0, 'line_form')
        return surf, u, v, du, dv, lo, hi

    def conic(self, tag, a, b):
        (carrier,), d = self.refs(tag)
        s = self.surface(carrier)
        need(s.kind == self.g.PLANE, 'conic_plane')
        x, y = struct.unpack_from('<2d', d)
        at = 24 if self.e5 else 18
        need(d[16:at] == (struct.pack('<II', 1, 1) if self.e5 else b'\x05\x05'), 'conic_flags')
        need(len(d)-at == (56 if self.e5 and self.kind(tag) == 0x98 else 40), 'conic_size')
        if self.e5 and self.kind(tag) == 0x98:
            r, t, rot, _, _, factor, _ = struct.unpack_from('<7d', d, at)
            scale = hypot(r, t)
        else:
            need(self.kind(tag) == (0x97 if self.e5 else 0x19), 'conic_kind')
            r, _, _, factor, _ = struct.unpack_from('<5d', d, at)
            scale, t, rot = r, r, 0.
        need(min(r, t) > 0 and abs(factor-1.) < 1e-10, 'conic_scale')
        u = tuple(r*(xx*cos(rot)+yy*sin(rot)) for xx, yy in zip(s.x, s.y))
        v = tuple(t*(yy*cos(rot)-xx*sin(rot)) for xx, yy in zip(s.x, s.y))
        angles = [a/scale, b/scale]
        for xx, yy in zip(u, v):
            angles.extend(extrema(xx, yy, a/scale, b/scale))
        origin = s.at(x, y)
        return [tuple(o+xx*cos(q)+yy*sin(q) for o, xx, yy in zip(origin, u, v)) for q in angles]

    def trace(self, tag, a, b):
        if self.kind(tag) != (0x96 if self.e5 else 0x18):
            return self.conic(tag, a, b)
        carrier, u, v, du, dv, _, _ = self.line(tag)
        if self.e5 and self.kind(carrier) == 0xd2:
            (mapping,), d = self.refs(carrier)
            need(self.kind(mapping) == 0xc0 and du == 0., 'extrusion')
            (ellipse,), _ = self.refs(mapping)
            need(self.kind(ellipse) == 0x98, 'extrusion_profile')
            w = struct.unpack('<9dII', d)
            need(abs(hypot(*w[:3])-1) < 1e-9 and w[5:7] == (1., 0.), 'direction')
            base = self.conic(ellipse, u, u)[0]
            return [tuple(x+(v+dv*t)*y for x, y in zip(base, w)) for t in (a, b)]
        s, g = self.surface(carrier), self.g
        pts = [s.at(u+du*t, v+dv*t) for t in (a, b)]
        if s.kind != g.PLANE:
            need(not (du and dv), 'diagonal')
            if du:
                su = s.scale[0]
                pts.extend(s.at(su*q, v) for q in turns(s, (u+du*a)/su, (u+du*b)/su))
            elif s.kind in (g.SPHERE, g.TORUS):
                pts.extend(meridian(s, u, v+dv*a, v+dv*b))
        return pts

    def edges(self, faces):
        uses = defaultdict(list)
        extra = []
        for face in faces:
            need(self.kind(face) == (0x200 if self.e5 else 0x5f), 'face')
            (carrier, *loops), _ = self.refs(face)
            need(loops, 'loops')
            for loop in loops:
                need(self.kind(loop) == (0x209 if self.e5 else 0x62), 'loop')
                refs, _ = self.refs(loop)
                need(len(refs) >= 3 and len(refs) % 2 and refs[-1] == carrier, 'loop_links')
                for c, e in zip(refs[:-1:2], refs[1:-1:2]):
                    need(self.refs(c)[0] == [carrier], 'curve_support')
                    uses[e].append(c)
                if self.kind(carrier) == (0xcc if self.e5 else 0x2b):
                    need(len(loops) == 1 and len(refs) == 9, 'torus_loop')
                    # Opposite curves may store different half-periods in their spans.
                    # The constant coordinates give the rectangle. Check the widths.
                    us, vs, widths, heights = [], [], [], []
                    for c in refs[:-1:2]:
                        _, u, v, du, dv, lo, hi = self.line(c)
                        need(not (du and dv), 'torus_trim')
                        if du:
                            vs.append(v)
                            widths.append(abs(du)*(hi-lo))
                        else:
                            us.append(u)
                            heights.append(abs(dv)*(hi-lo))
                    need(len(us) == len(vs) == 2, 'torus_sides')
                    a, b = sorted(us)
                    lo, hi = sorted(vs)
                    need(all(abs(w-(b-a)) < 1e-7 for w in widths) and
                         all(abs(h-(hi-lo)) < 1e-7 for h in heights), 'torus_width')
                    extra.extend(rectangle(self.surface(carrier), a, b, lo, hi))
        return uses, extra

    def station(self, t, mapping, curves):
        need(self.kind(t) == (14 if self.e5 else 6), 'station')
        links, data = self.refs(t)
        step = 12 if self.e5 else 9
        need(len(links) in (2, 3) and len(data) == 1+step*len(links)
             and data[0] == 128+len(links) and links[0] == mapping and links[1] in curves, 'station_links')
        values = []
        for i in range(2):
            v, arc = struct.unpack_from('<dI' if self.e5 else '<dB', data, 1+i*step)
            need(isfinite(v) and arc == (1 if self.e5 else 5), 'station_value')
            values.append(v)
        return links[1], values[1], values[0]

    def endpoints(self, uses):
        for edge, curves in uses.items():
            need(len(curves) == 2 and self.kind(edge) == (0x1ff if self.e5 else 0x5e), 'edge')
            (m, a, b, low, high), tail = self.refs(edge)
            need(len(tail) == 1 and self.kind(m) in ((0xbf, 0xc0) if self.e5 else (0x24, 0x25))
                 and all(self.kind(v) == (0x1fe if self.e5 else 0x5d) for v in (a, b)), 'edge_refs')
            need(set(curves) == set(self.refs(m)[0]), 'mapping')
            c, t, u = self.station(low, m, curves)
            d, r, v = self.station(high, m, curves)
            yield a, b, c, t, u, d, r, v

    def measure(self, stations, wrong=False):
        vertices, points = {}, []
        gap = 0.
        for a, b, c, t, u, d, r, v in stations:
            if wrong:
                t, r = u, v
            if c != d:
                # A seam can name opposite copies of one generator. Check the two endpoints on both.
                first, second = self.line(c), self.line(d)
                need(first[0] == second[0] and self.surface(first[0]).kind == self.g.CYLINDER and
                     first[3] == second[3] == 0 and first[2:5] == second[2:5], 'mixed')
                need(all(dist(p, q) < 1e-7 for p, q in zip(self.trace(c, t, r), self.trace(d, t, r))), 'seam')
            pts = self.trace(c, t, r)
            for key, p in zip((a, b), pts):
                gap = max(gap, dist(vertices.setdefault(key, p), p))
            points.extend(pts)
        return list(vertices.values()), points, gap


def trimmed_rectangle(s, sides):
    need(len(sides) == 4, 'rectangle')
    us, vs = zip(*(p for side in sides for p in side))
    a, b, lo, hi = min(us), max(us), min(vs), max(vs)
    corners = [(a, lo), (b, lo), (b, hi), (a, hi)]

    def snap(p):
        near = [i for i, q in enumerate(corners) if dist(p, q) < 1e-8]
        need(len(near) == 1, 'corner')
        return near[0]

    need({frozenset(map(snap, side)) for side in sides} ==
         {frozenset((i, (i+1) % 4)) for i in range(4)}, 'rectangle')
    return list(rectangle(s, a, b, lo, hi))


def patch_grid(data):
    """Bounded A8/B5 class 34 form. Return ordinary coordinates and positive weights."""
    need(data[:1] == b'\x80', 'patch_lead')
    at = 1
    counts = []
    for _ in range(2):
        need(at+5 <= len(data), 'axis_header')
        deg, flags, n, mode = struct.unpack_from('<BHBB', data, at)
        need(flags == 0x101 and mode == 1 and deg % 4 == n % 4 == 1, 'axis_mode')
        deg, n = deg >> 2, n >> 2
        at += 5
        need(deg in (1, 4, 5) and n >= 2 and at+9*n < len(data), 'axis_size')
        knots = struct.unpack_from(f'<{n}d', data, at)
        need(all(isfinite(q) for q in knots) and all(a < b for a, b in zip(knots, knots[1:])), 'knots')
        at += 8*n
        multi = data[at:at+n]
        at += n
        need(all(x % 4 == 1 and 1 <= x >> 2 <= deg+1 for x in multi)
             and multi[0] == multi[-1] == 4*(deg+1)+1, 'multiplicity')
        counts.append(sum(x >> 2 for x in multi)-deg-1)
    nu, nv = counts
    n = nu*nv
    mode = data[at]
    at += 1
    need(mode in (1, 5) and len(data) == at+n*(32 if mode == 5 else 24)+141, 'patch_size')
    weights = struct.unpack_from(f'<{n}d', data, at+24*n) if mode == 5 else (1.,)*n
    need(all(0 < w < 1e6 for w in weights), 'weights')
    points = [struct.unpack_from('<3d', data, at+24*j)+(weights[j],) for j in range(n)]
    need(all(isfinite(q) for p in points for q in p), 'poles')
    return tuple(tuple(points[j:j+nv]) for j in range(0, n, nv))


def seam_test(grids, stored):
    need(len(grids) == 2, 'patch_pair')
    a, b = grids
    need(len(a) == len(b) and len(a[0]) == len(b[0]), 'grid_sizes')

    def match(i, j):
        return all(dist(u[i][:3], v[j][:3]) <= 1e-6 and abs(u[i][3]-v[j][3]) <= 1e-8
                   for u, v in zip(a, b, strict=True))
    box = bounds([p[:3] for grid in grids for row in grid for p in row])
    low, high = common_margin(box, stored)
    return dict(patch_pairs=1, opposite_seams=match(0, -1) and match(-1, 0),
                same_seams=match(0, 0) and match(-1, -1), common_pole_margin=low <= high,
                outside_poles=all((t-q)*(1 if j % 2 else -1) > 0
                                  for j, (t, q) in enumerate(zip(stored, box))))


def older_grids(old, faces):
    grids = []
    for face in faces:
        support = old.refs(face)[0][0]
        if old.kind(support) == 0x2e:
            (target,), tail = old.refs(support)
            need(not tail and old.kind(target) == 0x34, 'alias')
            grids.append(patch_grid(old.data(target)))
    return grids


def compact(x, volumes, stored, g):
    book = g.walk(x.cgm)
    shapes = [g.shape(book, g.solid(book, t)) for t in volumes]
    need(all(not g.check(h, book) for h in shapes), 'geometry_check')
    grids = [tuple(tuple(tuple(q/p[3] for q in p[:3])+(p[3],) for p in row) for row in f.poles)
             for h in shapes for f in h.surfaces.values() if f.kind == 0x34]
    if grids:
        if len(grids) != 2 or len(shapes) != 1 or len(shapes[0].surfaces) != 4:
            return dict(open_patch=1)
        return dict(open_patch=1, **seam_test(grids, stored))
    vertices = [p for h in shapes for p in h.places.values()]
    edges, interior = list(vertices), []
    for h in shapes:
        for faces in h.solid.shells.values():
            for f in faces:
                s = h.surfaces[f.tag]
                need(s.kind in (g.PLANE, g.CYLINDER, g.CONE, g.TORUS), 'carrier')
                sides = []
                for loop in f.loops:
                    for j, use in enumerate(loop.uses):
                        c = h.curves[use.curve]
                        t0, t1, _ = h.limits[loop.tag, j]
                        if s.kind == g.PLANE:
                            if c.kind == g.LINE:
                                continue
                            need(c.kind == g.CIRCLE, 'plane_trim')
                            rate = c.turn/c.radius
                            edges.extend(s.at(*c.at(q/rate)) for q in turns(s, t0*rate, t1*rate))
                        else:
                            need(c.kind == g.LINE and not (c.b[0] and c.b[1]), 'chart_line')
                            a, b = c.at(t0), c.at(t1)
                            if s.kind == g.TORUS:
                                need(len(f.loops) == 1 and loop.outer, 'torus_loop')
                                sides.append((a, b))
                            if c.b[0]:
                                k = s.scale[0]
                                edges.extend(s.at(q*k, a[1]) for q in turns(s, a[0]/k, b[0]/k))
                            elif s.kind == g.TORUS:
                                edges.extend(meridian(s, a[0], a[1], b[1]))
                if sides:
                    interior.extend(trimmed_rectangle(s, sides))
    return score(vertices, edges, interior, stored)


def score(vertices, edges, interior, stored):
    actual = packed(stored)
    box = bounds(edges+interior)
    nominal = packed(box, .1)
    need(all(isfinite(x) for x in stored), 'stored_bounds')
    units = struct.unpack('<6I', nominal)
    other = struct.unpack('<6I', actual)
    return dict(measured=1, vertices=packed(bounds(vertices), .1) == actual,
                edge_only=packed(bounds(edges), .1) == actual, exact=nominal == actual,
                narrower=packed(box, .01) == actual, wider=packed(box, .101) == actual,
                one_step=sum(abs(a-b) for a, b in zip(units, other)) == 1)


def inspect(x, i, geo):
    p = x.part
    serial = p.link(i, 'ResultOUT')
    need(p.kind(i) in root.s.KINDS and p.link(i, 'ResultIN') is None
         and p.kind(serial) == 'Solid', 'not_first')
    if not p.results_of.get(serial):
        need(all(r['entity'] != serial for r in x.past['results'].values()), 'serial_index')
        return dict(missing=1)
    stage, solid = x.stage(i), x.output(i)
    need(stage['group'] != solid['group'] and root.s.signature(stage) == root.s.signature(solid),
         'different_topology')
    volumes, _, src, _ = root.group_data(x, stage['group'])
    target = root.group_data(x, solid['group'])[2]
    if target is None:
        return dict(no_box=1)
    if src is not None and x.family == 'compact':
        return dict(compact_shared=1)
    sample = 'shared' if src is not None else 'target'
    try:
        if x.family == 'compact':
            return dict(sample=sample, **compact(x, volumes, target, geo))
        return dict(sample=sample, **older_result(x, stage, target, geo))
    except geo.Open:
        return dict(sample=sample, geometry_open=1)
    except Open as exc:
        return dict(sample=sample, **{'open_'+str(exc): 1})


def older_result(x, stage, target, geo):
    old = Older(x, geo)
    faces = [f['path'][-1] for f in stage['faces']]
    uses, interior = old.edges(faces)
    stations = list(old.endpoints(uses))
    meta = dict(edges=len(stations),
                same_curve=sum(c == d for _, _, c, _, _, d, _, _ in stations),
                changed_parameter=sum((t != u)+(r != v) for _, _, _, t, u, _, r, v in stations))
    if x.family == 'AB':
        grids = older_grids(old, faces)
        if grids:
            result = seam_test(grids, target) if len(grids) == 2 else {}
            return dict(open_patch=1, **meta, **result)
    vertices, edges, gap = old.measure(stations)
    need(gap <= .001, 'vertex_gap')
    result = score(vertices, edges, interior, target)
    try:
        _, wrong, _ = old.measure(stations, wrong=True)
        result['mapping_instead'] = packed(bounds(wrong+interior), .1) == packed(target)
    except (Open, geo.Open):
        result['mapping_refused'] = 1
    return dict(**meta, **result)


def survey(inputs, geo):
    counts, groups = Counter(), defaultdict(Counter)
    gaps = defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            try:
                x = Part(raw)
            except (ValueError, KeyError, IndexError, struct.error):
                counts['unsupported'] += 1
                continue
            counts['read'] += 1
            p = x.part
            for i in p.rows:
                if p.kind(i) not in root.s.KINDS or p.link(i, 'ResultIN') is not None:
                    continue
                if p.kind(p.link(i, 'ResultOUT')) != 'Solid':
                    continue
                counts['first'] += 1
                try:
                    row = inspect(x, i, geo)
                except (ValueError, KeyError, IndexError, struct.error):
                    counts['stage_open'] += 1
                    continue
                sample = row.pop('sample', None)
                if sample is None:
                    counts.update(row)
                    if row.get('missing'):
                        cut = gaps[x.family+'.'+p.kind(i)]
                        cut['features'] += 1
                        history = root.s.unbuilt193.history(dev209.stream(raw, 'CATMFBRP'))
                        try:
                            obs = root.s.examine(x, i, root.s.index(x), history)
                        except (ValueError, KeyError, IndexError, struct.error):
                            cut['open'] += 1
                        else:
                            cut['one_root'] += int(obs['roots'] == 1)
                            cut['candidate'] += int(obs['candidate'])
                            cut['occupied'] += int(obs['next_occupied'])
                    continue
                name = ('compact' if x.family == 'compact' else 'older')+'.'+sample
                for key in (name, name+'.'+x.family+'.'+p.kind(i)):
                    groups[key]['features'] += 1
                    groups[key].update({k: int(v) for k, v in row.items()})
    return dict(hypothesis='H-230', counts=counts, groups=groups, gaps=gaps,
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('inspect')
    part.add_argument('serial', type=int)
    part.add_argument('part', type=Path)
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    args = parser.parse_args()
    try:
        from tools import brep206
    except ImportError:
        parser.error('H-206 required. See formats/h230.md for the pinned Geometry checkout.')
    if args.command == 'inspect':
        result = inspect(Part(args.part.read_bytes()), args.serial, brep206)
    else:
        result = survey(dev209.selection(args.manifest, *args.directories), brep206)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
