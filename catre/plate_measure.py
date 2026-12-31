"""Independent final-shell and mesh checks for generated R21 XY plates."""
from collections import Counter
from itertools import combinations
from math import atan2, cos, dist, hypot, isclose, isfinite, pi, prod, sin, tau
from struct import error as StructError

from .centered import scene_links
from .cgm_check import counted, decode_targets, face_cycles, lift, objects, payload
from .check_document import read_regions
from .circle_check import circle, cylinder
from .construct import Block
from .display_check import records
from .k4 import shell_check
from .k59_measure import corners, position_table, single
from .scope import count, need, read_graph, unpack


def _moments(stock, cuts, factors):
    """Subtract disjoint vertical prisms. A factor of pi gives exact circular cuts."""
    volume = prod(stock)
    moments = [0., 0., volume*stock[2]/2]
    for (x, y, radius, depth), factor in zip(cuts, factors, strict=True):
        removed = factor*radius**2*depth
        volume -= removed
        for i, value in enumerate((x, y, depth/2)):
            moments[i] -= removed*value
    need(volume > 0, 'nonpositive material')
    return dict(volume_mm3=volume, centroid_mm=[m/volume for m in moments])


def _solid(regions, stock, cuts):
    scopes, cells, _ = read_graph(regions[23].payload)
    result, = (s for s in scopes.values() if s.flag and s.inputs)
    book = objects(regions[20].payload)
    root = result.body
    for kind in (91, 101, 96):
        (root,), _ = counted(root, payload(book, root, kind))
    faces, _ = counted(root, payload(book, root, 97))
    labels = [int.from_bytes(cells[n].details[-5:-1], 'little') for n in result.nodes]
    need(len(faces) == len(set(faces)) and sorted(faces) == sorted(labels), 'CGM face roster')
    walls, rims, directions, sides = [], [], {}, set()
    wall_edges, rim_edges, floors = {}, {}, {}
    for face in faces:
        paths = face_cycles(book, face)
        for surface, loop in paths:
            if book[surface][0] == 40:
                reverse = True
                x, y, z, radius, lo, hi = cylinder(book, surface)
                need(z == -lo == hi and len(loop) == 4, 'CGM wall')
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
                walls.append((x, y, radius, hi-lo, start))
                for edge, level in ((loop[1][0], 0), (loop[3][0], hi-lo)):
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
                    need(len(paths) == 1 and all(e[4] == 7 for e in loop), 'CGM floor')
                    floors[rim] = face
            else:
                need(len(loop) == 4, 'CGM unexpected polygon')
                ends = []
                for _, _, _, curve, sense in loop:
                    pair = lift(book, surface, curve)
                    ends.append(pair if sense == 7 else pair[::-1])
                need(all(a[1] == b[0] for a, b in zip(ends, ends[1:]+ends[:1])), 'CGM rectangle')
                reverse = all(p[2] == 0 for p, _ in ends)
                sides.add(frozenset(p for p, _ in ends))
            need(directions.setdefault(face, reverse) == reverse, 'CGM inconsistent cap')
    w, l, h = stock
    bounds = ((-w/2, w/2), (-l/2, l/2), (0, h))
    points = [(x, y, z) for x in bounds[0] for y in bounds[1] for z in bounds[2]]
    need(sides == {frozenset(p for p in points if p[i] == level)
                   for i, axis in enumerate(bounds) for level in axis}, 'CGM stock')
    need(len(faces) == 6+2*len(cuts)+sum(c[3] < h for c in cuts),
         'CGM shell coverage')
    need(sorted(walls) == sorted((*cut, start) for cut in cuts for start in (0, pi*cut[2])),
         'CGM cut center, radius or height')
    need(sorted(rims) == sorted((x, y, r, level) for x, y, r, d in cuts for level in (0, d)),
         'CGM rim mismatch')
    # Equal-sized openings can exchange their floor circles without changing the rim set.
    need(len(rim_edges) == 4*len(cuts) and wall_edges.keys() == rim_edges.keys(),
         'CGM wall and rim edges')
    arcs = {}
    for edge, (rim, cap) in rim_edges.items():
        other, wall = wall_edges[edge]
        need(other == rim, 'CGM wall and rim incidence')
        x, y, radius, level = rim
        arcs[edge] = (tuple(map(single, (x, y, level, radius))), {cap, wall})
    topology = shell_check(book, result.body, Block(*stock), directions,
                           sum(d == h for _, _, _, d in cuts), len(cuts))
    measured = [list(wall[:4]) for wall in walls if wall[4] == 0]
    mass = _moments(stock, measured, [pi]*len(measured))
    axes = list(zip(*(p for side in sides for p in side)))
    bounds_mm = list(map(min, axes))+list(map(max, axes))
    return dict(mass, faces=len(faces), cuts=measured, rims=sorted(map(list, rims)), stock_mm=list(stock),
                bounds_mm=bounds_mm, topology=topology), faces, result.feature, floors, arcs


def _triangles(scene, p, faces, points, top, floor_ranks):
    """Decode the single-byte strip and fan runs emitted by these small layouts."""
    need(scene[p+4:p+8] in (bytes.fromhex('00 03 02 0a'), bytes.fromhex('00 04 02 0a')) and scene[p+8] == len(faces),
         'display face count')
    p += 9
    for face, chart, direction in faces:
        lead, kind, runs, flag = unpack(scene, p, '4B')
        need((lead, flag) == (1, 255) and runs and kind in (66, 74, 76)
             and (kind == 66) == bool(chart), 'display facet')
        total = count(scene, p+4)
        if face in floor_ranks:
            need(not chart and direction == 255 and unpack(scene, p+8, '3f') == (0, 0, -1),
                 'display floor direction')
        p += 8 if chart else 20
        sizes = scene[p:p+runs]
        need(len(sizes) == runs and min(sizes) >= 3 and sum(sizes) == total
             and p+runs+total <= len(scene), 'display strip lengths')
        p += runs
        if face in floor_ranks:
            need(set(scene[p:p+total]) == floor_ranks[face], 'display floor location')
        for size in sizes:
            ids = scene[p:p+size]
            p += size
            need(max(ids) < len(points), 'display index')
            for i in range(2, size):
                tri = (ids[0] if kind == 76 else ids[i-2], ids[i-1], ids[i])
                if kind != 76 and i % 2:
                    tri = tri[::-1]
                if len(set(tri)) == 3:
                    a, b, c = (points[k] for k in tri)
                    if a[2] == b[2] == c[2]:
                        area = (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
                        need((area if a[2] == top else -area) > 0, 'display inverted cap')
                    yield tri, chart


def _mesh_triangles(scene, end, faces, points, top, samples):
    """Each sampled rim segment joins the matching cylindrical wall to one cap."""
    ranks = {p: i for i, p in enumerate(points)}
    boundary, by_chart, floor_ranks = set(), {}, {}
    for chart, xy, depth, floor in samples:
        by_chart[chart] = set()
        for level in (0, single(depth)):
            ring = [ranks[x, y, level] for x, y in xy]
            by_chart[chart].update(ring)
            boundary.update(tuple(sorted(pair)) for pair in zip(ring, ring[1:]+ring[:1]))
            if level and floor is not None:
                floor_ranks[floor] = set(ring)
    caps, walls, triangles = Counter(), Counter(), []
    for tri, chart in _triangles(scene, end, faces, points, top, floor_ranks):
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


def _display(regions, stock, cuts, roster, result, floors, solid_arcs):
    from examples.interop.mesh_centroid import measure
    from tools.display90 import _coordinates

    nested = read_regions(regions[36].payload)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    scene_links(scene, regions[23].payload, result)
    faces, edges, _, _ = records(reps)
    need(sorted(t for t, _, _ in faces) == sorted(roster), 'display face roster')
    charts = [c for _, c, _ in faces if c]
    arcs = [a for _, a, _ in edges if a]
    expected = [(single(x), single(y), single(d/2), 0, 0, -single(r)) for x, y, r, d in cuts]
    need(sorted(charts) == sorted(expected*2), 'display wall chart')
    need(sorted(arcs) == sorted([(single(x), single(y), single(z), single(r))
                                 for x, y, r, d in cuts for z in (0, d)]*2), 'display arc')
    if cuts:
        points, _, end = _coordinates(scene, 187, compact=True)
    else:
        points, _ = position_table(scene, (8, 0))
        # Eight points have a two-byte table at 198 followed by a one-byte word count.
        end = 201+4*scene[200]
    stock_points = corners(stock)
    bounds = tuple(min(a) for a in zip(*points)) + tuple(max(a) for a in zip(*points))
    need(stock_points <= set(points) and unpack(header, 27, '6f') == bounds, 'display stock')
    rest = set(points)-stock_points
    epsilon = max(1e-6, max(stock)*1e-7)
    factors, rings = [], []
    for (x, y, r, d), chart in zip(cuts, expected, strict=True):
        rim = {p for p in rest if abs(hypot(p[0]-x, p[1]-y)-r) < epsilon}
        xy = {p[:2] for p in rim}
        n = len(xy)
        need(n >= 16 and n % 4 == 0 and rim == {(*v, z) for v in xy for z in (0, single(d))},
             'display rim pair')
        # A rounded Y on the positive X seam can move its angle just below zero.
        samples = {round(atan2(b-y, a-x)*n/tau) % n: (a, b) for a, b in xy}
        need(len(samples) == n and all(dist(v, (x+r*cos(i*tau/n), y+r*sin(i*tau/n))) < epsilon
                                       for i, v in samples.items()), 'display rim spacing')
        factors.append(n*sin(tau/n)/2)
        rings.append((chart, [samples[i] for i in range(n)], d, floors.get((x, y, r, d))))
        rest -= rim
    need(not rest, 'display unexpected points')
    triangles = _mesh_triangles(scene, end, faces, points, single(stock[2]), rings)
    # A display arc names a CGM edge and indexes both incident display faces.
    # Even the two equal half arcs of a single rim must follow their own wall.
    linked = {}
    for edge, arc, pair in edges:
        if arc:
            need(edge not in linked and max(pair) < len(faces), 'display arc reference')
            linked[edge] = (arc, {faces[i][0] for i in pair})
    need(linked == solid_arcs, 'display arc incidence')
    mesh = measure(points, triangles)
    predicted = _moments(stock, cuts, factors)
    need(isclose(mesh['volume_mm3'], predicted['volume_mm3'], rel_tol=5e-7)
         and dist(mesh['centroid_mm'], predicted['centroid_mm']) < 5*epsilon, 'display moments')
    return dict(mesh, faces=len(faces), triangles=len(triangles), points=len(points))


def check(raw, *, width, length, height, pocket=None, hole=None, second=None, third=None):
    """Check up to three (x, y, diameter) cuts in mm, in physical order.

    Append depth to each tuple that represents a flat-bottom blind Hole from Z = 0.
    """
    stock = width, length, height
    cuts = []
    try:
        if pocket is not None:
            radius, depth = pocket
            need(depth < height, 'blind depth')
            cuts.append((0, 0, radius, depth))
        need(second is None or hole is not None, 'second Hole requires a first Hole')
        need(third is None or second is not None, 'third Hole requires a second Hole')
        for bore in (hole, second, third):
            if bore is None:
                continue
            x, y, diameter, *limit = bore
            need(type(diameter) in (float, int), 'hole diameter')
            depth = height
            if limit:
                depth, = limit
                need(type(depth) in (float, int) and 0 < depth < height, 'blind Hole depth')
            cuts.append((x, y, diameter/2, depth))
        need(all(type(v) in (float, int) and isfinite(v) and 0 < v <= 100000 for v in stock),
             'invalid stock')
        for x, y, r, d in cuts:
            need(all(type(v) in (float, int) and isfinite(v) for v in (x, y, r, d))
                 and r > 0 and d > 0 and abs(x)+r < width/2 and abs(y)+r < length/2, 'invalid cut')
        for a, b in combinations(cuts, 2):
            need(dist(a[:2], b[:2]) > a[2]+b[2], 'overlapping cuts')
        regions = read_regions(raw)
        solid, faces, result, floors, arcs = _solid(regions, stock, cuts)
        need(36 in regions and regions[36].payload.startswith(b'V5_CFV2\0'), 'missing display')
        display = _display(regions, stock, cuts, faces, result, floors, arcs)
        return dict(solid=solid, display=display, native_edit_verified=False)
    except (IndexError, KeyError, TypeError, StructError, OverflowError) as exc:
        raise ValueError('unsupported plate record or dimensions') from exc
