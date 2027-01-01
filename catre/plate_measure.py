"""Independent final-shell and mesh checks for generated R21 XY plates."""
from collections import Counter
from fractions import Fraction
from itertools import combinations, product
from math import atan2, cos, dist, hypot, isclose, isfinite, pi, prod, sin, tau
from struct import error as StructError, unpack_from

from .centered import scene_links
from .cgm_check import counted, decode_targets, face_cycles, lift, objects, payload
from .check_document import read_regions
from .circle_check import circle, cylinder
from .construct import Block
from .display_check import records
from .k4 import shell_check
from .k59_measure import corners, position_table, single
from .scope import count, need, read_graph, unpack


def _moments(stock, cuts, factors, window):
    """Subtract disjoint vertical prisms. A factor of pi gives exact circular cuts."""
    volume = prod(stock)
    moments = [0., 0., volume*stock[2]/2]
    if window:
        volume -= prod(window)
        moments[2] -= prod(window)*window[2]/2
    for (x, y, radius, lower, upper), factor in zip(cuts, factors, strict=True):
        removed = factor*radius**2*(upper-lower)
        volume -= removed
        for i, value in enumerate((x, y, (lower+upper)/2)):
            moments[i] -= removed*value
    need(volume > 0, 'nonpositive material')
    return dict(volume_mm3=volume, centroid_mm=[m/volume for m in moments])


def _panels(dimensions):
    """The six rectangular loops of a centered box, with their outward normals."""
    w, l, h = dimensions
    bounds = ((-w/2, w/2), (-l/2, l/2), (0, h))
    points = list(product(*bounds))
    return {frozenset(p for p in points if p[i] == level):
            tuple(sign if i == j else 0 for j in range(3))
            for i, axis in enumerate(bounds) for sign, level in zip((-1, 1), axis)}


def _solid(regions, stock, cuts, window):
    scopes, cells, _ = read_graph(regions[23].payload)
    result, = (s for s in scopes.values() if s.flag and s.inputs)
    book = objects(regions[20].payload)
    root = result.body
    for kind in (91, 101, 96):
        (root,), _ = counted(root, payload(book, root, kind))
    faces, _ = counted(root, payload(book, root, 97))
    labels = [int.from_bytes(cells[n].details[-5:-1], 'little') for n in result.nodes]
    need(len(faces) == len(set(faces)) and sorted(faces) == sorted(labels), 'CGM face roster')
    walls, rims, directions, sides = [], [], {}, {}
    outside = _panels(stock)
    inside = _panels(window) if window else {}
    window_faces, vertices, links = {}, {}, {}
    wall_edges, rim_edges, floors = {}, {}, {}
    floor_opening = None
    for face in faces:
        paths = face_cycles(book, face)
        for surface, loop in paths:
            if book[surface][0] == 40:
                reverse = True
                x, y, z, radius, lo, hi = cylinder(book, surface)
                need(-lo == hi and len(loop) == 4, 'CGM wall')
                half = pi*radius
                trims = []
                for _, _, _, curve, _ in loop:
                    (support,), data = decode_targets(curve, payload(book, curve, 24), 1)
                    need(support == surface, 'CGM wall support')
                    trims.append(unpack(data, 0, 'H3d'))
                start = trims[0][1]
                expected = [(1, start, lo, hi), (2, lo, 0, half),
                            (1, start+half, lo, hi), (2, hi, 0, half)]
                need(all(dist(p, q) < 1e-8 for p, q in zip(trims, expected)), 'CGM trim')
                walls.append((x, y, radius, z, hi, start))
                for edge, level in ((loop[1][0], z+lo), (loop[3][0], z+hi)):
                    wall_edges[edge] = ((x, y, radius, level), face)
            elif len(loop) == 2:
                u, v, z, kind, a, b = unpack(payload(book, surface, 39), 0, '3dB2d')
                left, right = [circle(book, curve) for _, _, _, curve, _ in loop]
                plane, x, y, radius = left
                need((kind, a, b) == (238, 1, 1) and left == right and plane == surface,
                     'CGM circle')
                reverse = z < stock[2]
                rim = (u+x, v+y, radius, z)
                rims.append(rim)
                for edge, *_ in loop:
                    rim_edges[edge] = (rim, face)
                if 0 < z < stock[2]:
                    if len(paths) == 1:
                        need(all(e[4] == 7 for e in loop), 'CGM floor')
                    else:
                        # The floor now has a rectangular outer contour and
                        # an inner opening opposite to a blind Hole's cap.
                        need(window and z == window[2] and len(paths) == 2 and
                             len(paths[0][1]) == 4 and paths[0][0] == surface and
                             all(e[4] == 2 for e in loop) and floor_opening is None,
                             'CGM floor opening')
                        floor_opening = rim
                    floors[rim] = face
            else:
                need(len(loop) == 4, 'CGM unexpected polygon')
                ends = []
                for _, a, b, curve, sense in loop:
                    pair = lift(book, surface, curve)
                    u, v = pair if sense == 7 else pair[::-1]
                    need(sum(x != y for x, y in zip(u, v)) == 1, 'CGM rectangle diagonal')
                    need(vertices.setdefault(a, u) == u and vertices.setdefault(b, v) == v,
                         'CGM rectangle vertex incidence')
                    ends.append((u, v))
                need(all(a[1] == b[0] for a, b in zip(ends, ends[1:]+ends[:1])), 'CGM rectangle')
                side = frozenset(p for p, _ in ends)
                need(side not in sides, 'CGM duplicate rectangle')
                sides[side] = face
                entry = all(p[2] == 0 for p in side)
                reverse = entry or side in inside
                if side in inside:
                    # The entrance shares the stock cap. The other five faces
                    # point into the cut, opposite the box's outward normals.
                    normal = inside[side] if entry else tuple(-v for v in inside[side])
                    perforated = all(p[2] == window[2] for p in side) and len(paths) == 2
                    need(face not in window_faces and (entry or len(paths) == 1 or perforated),
                         'CGM rectangular Pocket face')
                    window_faces[face] = (side, normal)
                    for edge, *_ in loop:
                        links.setdefault(edge, (None, set()))[1].add(face)
            need(directions.setdefault(face, reverse) == reverse, 'CGM inconsistent cap')
    h = stock[2]
    need(sides.keys() == outside.keys() | inside.keys(), 'CGM stock or rectangular Pocket')
    if window:
        need(len({f for side, f in sides.items() if all(p[2] == 0 for p in side)}) == 1,
             'CGM rectangular Pocket entrance')
        need(len(links) == 12 and all(len(pair) == 2 for _, pair in links.values()),
             'CGM rectangular Pocket edges')
    through = sum(b == h for *_, b in cuts)
    need(len(faces) == 6+3*len(cuts)-through+(5 if window else 0),
         'CGM shell coverage')
    need(sorted(walls) == sorted((x, y, r, (a+b)/2, (b-a)/2, angle)
                                 for x, y, r, a, b in cuts for angle in (0, pi*r)),
         'CGM cut center, radius or height')
    need(sorted(rims) == sorted((x, y, r, level) for x, y, r, a, b in cuts for level in (a, b)),
         'CGM rim mismatch')
    expected_opening = next(((x, y, r, a) for x, y, r, a, _ in cuts if a), None)
    need(floor_opening == expected_opening, 'CGM wrong Pocket floor opening')
    if floor_opening:
        face = floors[floor_opening]
        need(face in window_faces and all(pt[2] == window[2] for pt in window_faces[face][0]),
             'CGM wrong Pocket floor face')
    # Equal-sized openings can exchange their floor circles without changing the rim set.
    need(len(rim_edges) == 4*len(cuts) and wall_edges.keys() == rim_edges.keys(),
         'CGM wall and rim edges')
    for edge, (rim, cap) in rim_edges.items():
        other, wall = wall_edges[edge]
        need(other[:3] == rim[:3] and isclose(other[3], rim[3], rel_tol=0, abs_tol=1e-10),
             'CGM wall and rim incidence')
        x, y, radius, level = rim
        links[edge] = (tuple(map(single, (x, y, level, radius))), {cap, wall})
    profiles = ([4] if window else []) + [2]*len(cuts)
    topology = shell_check(book, result.body, Block(*stock), directions, through, len(profiles), sides=profiles)
    measured = [(*wall[:3], *sorted(rim[3] for rim in rims if rim[:3] == wall[:3]))
                for wall in walls if wall[-1] == 0]
    mass = _moments(stock, measured, [pi]*len(measured), window)
    if window:
        mass['window_corners'] = sorted(map(list, {p for side, _ in window_faces.values() for p in side}))
    if floor_opening:
        mass['floor_opening'] = list(floor_opening)
    axes = list(zip(*(p for side in sides for p in side)))
    bounds_mm = list(map(min, axes))+list(map(max, axes))
    # Public cut tuples retain their original format with the absolute end level.
    endpoints = [[x, y, r, b] for x, y, r, _, b in measured]
    return dict(mass, faces=len(faces), cuts=endpoints, rims=sorted(map(list, rims)), stock_mm=list(stock),
                bounds_mm=bounds_mm, topology=topology), faces, result.feature, floors, links, window_faces


def _facet_normal(a, b, c, normal, chart):
    """Compare triangle winding with the stored plane normal or signed Z cylinder."""
    u, v, w = (j-i for i, j in zip(a, b))
    x, y, z = (j-i for i, j in zip(a, c))
    cross = (v*z-w*y, w*x-u*z, u*y-v*x)
    if chart:
        cx, cy, _, _, _, r = chart
        need(cross[2] == 0 and all(r*((s-cx)*cross[0]+(t-cy)*cross[1]) > 0
                                   for s, t, _ in (a, b, c)), 'display inverted wall')
    else:
        length = hypot(*cross)
        need(length > 0 and dist(normal, [d/length for d in cross]) < 1e-6,
             'display plane normal')


def _triangles(scene, p, faces, points, top, floor_ranks, window_faces, *, check_normals=False,
               reversed_planes=(), mixed_caps=False):
    """Decode byte-sized run lengths with u8 or big-endian u16 point ranks."""
    width = 2 if len(points) >= 255 else 1
    need(scene[p+4:p+8] in (bytes.fromhex('00 03 02 0a'), bytes.fromhex('00 04 02 0a')) and scene[p+8] == len(faces),
         'display face count')
    p += 9
    for face, chart, direction in faces:
        lead, kind, runs, flag = unpack(scene, p, '4B')
        singles = 0
        if kind == 0x4b:
            singles, runs, flag = runs, flag, unpack(scene, p+4, 'B')[0]
            need(mixed_caps and width == 2 and 0 < singles < 255 and 0 < runs <= 64,
                 'display mixed counts')
            p += 1
        need((lead, flag) == (1, 255) and runs and kind in (66, 74, 75, 76)
             and (kind == 66) == bool(chart), 'display facet')
        total = count(scene, p+4)
        if check_normals:
            normal = None if chart else unpack(scene, p+8, '3f')
            sign = chart[-1] if chart else normal[2]
            if face in reversed_planes:
                need(not chart and normal[2] == 0., 'expected vertical slot wall')
                sign = -1
            need(direction == (255 if sign < 0 else 1), 'display face direction')
        if face in floor_ranks:
            need(not chart and direction == 255 and unpack(scene, p+8, '3f') == (0, 0, -1),
                 'display floor direction')
        if face in window_faces:
            side, normal = window_faces[face]
            need(not chart and unpack(scene, p+8, '3f') == normal, 'display rectangular Pocket normal')
        p += 8 if chart else 20
        sizes = bytes([3])*singles+scene[p:p+runs]
        need(len(sizes) == singles+runs and min(sizes) >= 3 and max(sizes) < 255 and sum(sizes) == total
             and p+runs+width*total <= len(scene), 'display strip lengths')
        p += runs
        refs = unpack_from(f'>{total}H', scene, p) if width == 2 else scene[p:p+total]
        p += width*total
        need(max(refs) < len(points), 'display index')
        if face in floor_ranks:
            need(set(refs) == floor_ranks[face], 'display floor location')
        if face in window_faces:
            expected = {tuple(map(single, pt)) for pt in side}
            actual = {points[i] for i in refs}
            if all(pt[2] == 0 for pt in side):
                need(expected <= actual and all(pt[2] == 0 for pt in actual),
                     'display rectangular Pocket entrance')
            elif face not in floor_ranks:
                need(expected == actual and total == 4, 'display rectangular Pocket location')
        offset = 0
        for size in sizes:
            ids = refs[offset:offset+size]
            offset += size
            for i in range(2, size):
                tri = (ids[0] if kind == 76 else ids[i-2], ids[i-1], ids[i])
                if kind != 76 and i % 2:
                    tri = tri[::-1]
                if len(set(tri)) == 3:
                    a, b, c = (points[k] for k in tri)
                    if a[2] == b[2] == c[2]:
                        area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                        need((area if a[2] == top else -area) > 0, 'display inverted cap')
                    if check_normals:
                        _facet_normal(a, b, c, normal, chart)
                    yield tri, chart


def _mesh_triangles(scene, end, faces, points, top, samples, window_faces):
    """Each sampled rim segment joins the matching cylindrical wall to one cap."""
    ranks = {p: i for i, p in enumerate(points)}
    boundary, by_chart, floor_ranks = set(), {}, {}
    for chart, xy, levels, caps in samples:
        by_chart[chart] = set()
        for level, floor in zip(levels, caps, strict=True):
            ring = [ranks[x, y, single(level)] for x, y in xy]
            by_chart[chart].update(ring)
            boundary.update(tuple(sorted(pair)) for pair in zip(ring, ring[1:]+ring[:1]))
            if single(level) not in (0, top) and floor is not None:
                floor_ranks[floor] = set(ring)
                if floor in window_faces:
                    side, _ = window_faces[floor]
                    floor_ranks[floor].update(ranks[tuple(map(single, pt))] for pt in side)
    caps, walls, triangles = Counter(), Counter(), []
    for tri, chart in _triangles(scene, end, faces, points, top, floor_ranks, window_faces):
        triangles.append(tri)
        if chart:
            need(by_chart[chart].issuperset(tri), 'display wall location')
            incidence = walls
        elif len({points[i][2] for i in tri}) == 1:
            incidence = caps
        else:
            continue
        for edge in combinations(sorted(tri), 2):
            if edge in boundary:
                incidence[edge] += 1
    need(caps == walls == Counter(boundary), 'display rim incidence')
    return triangles


def _display(regions, stock, cuts, window, roster, result, floors, solid_links, window_faces):
    from examples.interop.mesh_centroid import measure
    from tools.display90 import _coordinates

    nested = read_regions(regions[36].payload)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    scene_links(scene, regions[23].payload, result)
    faces, edges, _, _ = records(reps)
    need(sorted(t for t, _, _ in faces) == sorted(roster), 'display face roster')
    charts = [c for _, c, _ in faces if c]
    arcs = [a for _, a, _ in edges if a]
    expected = [(single(x), single(y), single((single(a)+single(b))/2), 0, 0, -single(r))
                for x, y, r, a, b in cuts]
    need(sorted(charts) == sorted(expected*2), 'display wall chart')
    need(sorted(arcs) == sorted([(single(x), single(y), single(z), single(r))
                                 for x, y, r, a, b in cuts for z in (a, b)]*2), 'display arc')
    if cuts:
        points, _, end = _coordinates(scene, 187, compact=True)
    else:
        n = 16 if window else 8
        points, _ = position_table(scene, (n, 0))
        # Two bits per point at 198, followed by a one-byte word count.
        size = 198+(n+3)//4
        end = size+1+4*scene[size]
    stock_points = corners(stock)
    bounds = tuple(min(a) for a in zip(*points)) + tuple(max(a) for a in zip(*points))
    need(stock_points <= set(points) and unpack(header, 27, '6f') == bounds, 'display stock')
    rest = set(points)-stock_points
    if window:
        window_points = rest & corners(window)
        need(len(window_points) == 8, 'display rectangular Pocket corners')
        rest -= window_points
    epsilon = max(1e-6, max(stock)*1e-7)
    factors, rings = [], []
    for (x, y, r, a, b), chart in zip(cuts, expected, strict=True):
        rim = {p for p in rest if abs(hypot(p[0]-x, p[1]-y)-r) < epsilon}
        xy = {p[:2] for p in rim}
        n = len(xy)
        need(n >= 16 and n % 4 == 0 and rim == {(*v, z) for v in xy for z in (single(a), single(b))},
             'display rim pair')
        # A rounded Y on the positive X seam can move its angle just below zero.
        samples = {round(atan2(b-y, a-x)*n/tau) % n: (a, b) for a, b in xy}
        need(len(samples) == n and all(dist(v, (x+r*cos(i*tau/n), y+r*sin(i*tau/n))) < epsilon
                                       for i, v in samples.items()), 'display rim spacing')
        factors.append(n*sin(tau/n)/2)
        # A blind Hole inside the Pocket has two distinct interior caps.
        caps = [floors.get((x, y, r, z)) for z in (a, b)]
        rings.append((chart, [samples[i] for i in range(n)], (a, b), caps))
        rest -= rim
    need(not rest, 'display unexpected points')
    triangles = _mesh_triangles(scene, end, faces, points, single(stock[2]), rings, window_faces)
    # A display arc names a CGM edge and indexes both incident display faces.
    # Even the two equal half arcs of a single rim must follow their own wall.
    linked = {}
    for edge, arc, pair in edges:
        if arc or edge in solid_links:
            need(edge not in linked and max(pair) < len(faces), 'display arc or Pocket edge reference')
            linked[edge] = (arc, {faces[i][0] for i in pair})
    need(linked == solid_links, 'display arc incidence or rectangular Pocket edge incidence')
    mesh = measure(points, triangles)
    if window:
        mesh['window_corners'] = sorted(map(list, window_points))
        floor, = [f for f, (side, _) in window_faces.items() if all(p[2] == window[2] for p in side)]
        lower = [arc for arc, pair in linked.values() if arc and floor in pair]
        if lower:
            need(len(lower) == 2 and lower[0] == lower[1], 'display Pocket floor arcs')
            x, y, z, r = lower[0]
            mesh['floor_opening'] = [x, y, r, z]
    predicted = _moments(stock, cuts, factors, window)
    need(isclose(mesh['volume_mm3'], predicted['volume_mm3'], rel_tol=5e-7)
         and dist(mesh['centroid_mm'], predicted['centroid_mm']) < 5*epsilon, 'display moments')
    return dict(mesh, faces=len(faces), triangles=len(triangles), points=len(points))


def check(raw, *, width, length, height, pocket=None, hole=None, second=None, third=None, extra_holes=()):
    """Check up to seven (x, y, diameter) cuts in mm, in physical order.

    Append depth to each tuple that represents a flat-bottom blind Hole from Z = 0.
    A centered blind Pocket is (radius, depth) or (width, length, depth).
    Only the last Hole may lie fully inside a rectangular Pocket.
    """
    stock = width, length, height
    cuts = []
    window = None
    try:
        if pocket is not None and len(pocket) == 3:
            window = tuple(pocket)
            need(all(type(v) in (float, int) and isfinite(v) and 0 < v < limit
                     for v, limit in zip(window, stock)), 'invalid rectangular Pocket')
        elif pocket is not None:
            radius, depth = pocket
            need(depth < height, 'blind depth')
            cuts.append((0, 0, radius, 0, depth))
        need(second is None or hole is not None, 'second Hole requires a first Hole')
        need(third is None or second is not None, 'third Hole requires a second Hole')
        need(type(extra_holes) is tuple and len(extra_holes) <= 4, 'expected at most four extra Holes')
        bores = (hole, second, third, *extra_holes)
        if extra_holes:
            need(pocket is None and all(type(b) in (tuple, list) and len(b) == 3 for b in bores),
                 'extended drilling requires through Holes on a plain Pad')
        for bore in bores:
            if bore is None:
                continue
            x, y, diameter, *limit = bore
            need(type(diameter) in (float, int), 'hole diameter')
            depth = height
            if limit:
                depth, = limit
                need(type(depth) in (float, int) and 0 < depth < height, 'blind Hole depth')
            cuts.append((x, y, diameter/2, 0, depth))
        need(all(type(v) in (float, int) and isfinite(v) and 0 < v <= 100000 for v in stock),
             'invalid stock')
        for i, (x, y, r, _, d) in enumerate(cuts):
            need(all(type(v) in (float, int) and isfinite(v) for v in (x, y, r, d))
                 and r > 0 and d > 0 and abs(x)+r < width/2 and abs(y)+r < length/2, 'invalid cut')
            if window and hypot(max(0, abs(x)-window[0]/2), max(0, abs(y)-window[1]/2)) <= r:
                # Check all four inner clearances in nominal decimal mm.
                web = min(Fraction(str(span))/2-abs(Fraction(str(pos))) for span, pos
                          in zip(window[:2], (x, y))) - Fraction(str(r))
                wall = Fraction(str(d))-Fraction(str(window[2]))
                need(i == len(cuts)-1 and wall >= Fraction(1, 100) and web > Fraction(2, 1000),
                     'overlapping cuts')
                cuts[i] = (x, y, r, window[2], d)
        for a, b in combinations(cuts, 2):
            need(dist(a[:2], b[:2]) > a[2]+b[2], 'overlapping cuts')
        regions = read_regions(raw)
        solid, faces, result, floors, links, window_faces = _solid(regions, stock, cuts, window)
        need(36 in regions and regions[36].payload.startswith(b'V5_CFV2\0'), 'missing display')
        display = _display(regions, stock, cuts, window, faces, result, floors, links, window_faces)
        return dict(solid=solid, display=display, native_edit_verified=False)
    except (IndexError, KeyError, TypeError, StructError, OverflowError) as exc:
        raise ValueError('unsupported plate record or dimensions') from exc
