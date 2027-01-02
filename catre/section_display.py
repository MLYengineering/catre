"""H-181. Standalone experimental display archive for a drilled XY extrusion.

The feature ID defaults to zero because there is no bound specification here.
Only the stored solid feeds the tessellator. No sketch or STEP is required.
"""
from collections import Counter
from math import dist, hypot, sqrt
from types import SimpleNamespace

from .check_document import read_regions
from .curved_display import components
from .display import SAG, pack_components
from .display_check import records
from .display_mesh import _tessellate
from .plate_measure import _triangles
from .product import Identity
from .scope import count, need, unpack
from .section_profile import SHARP_SIDES
from .section_solid import read as read_solid


_CONCAVE_SAG = 1/16  # mm, below the archive's 0.1 mm limit


def mesh(cgm, solid, feature):
    # A sampled vertex on a cylinder must also lie on the cap's trim.
    # Validate that second embedding even where the mesh borrows wall points.
    report = read_solid(cgm, solid)
    result = SimpleNamespace(body=solid, feature=feature)
    wide = len(report['holes']) >= 5
    # Eight trims can describe an octagon or four tangent rounds.
    edges = report['ring']['edges']
    if all(e['kind'] == 'line' for e in edges):
        need(len(edges) in SHARP_SIDES and report['holes'], 'sharp section display requires a bore')
        return _tessellate(cgm, result, 24, SAG, 12, sharp_sides=len(edges), wide=wide)
    if len(edges) > 8:
        # With more bends choose chords by sag, keeping every quadrant
        # extremum. Refuse overflow rather than increasing the sag to fit.
        return _tessellate(cgm, result, 24, _CONCAVE_SAG, 8, rounded_section=True)
    # Keep the existing six chords per quadrant on the four-bore riser.
    return _tessellate(cgm, result, 24, SAG, 12, rounded_section=True, wide=wide)


def _encode(cgm, solid, feature):
    uid = Identity(1600000000, 181)
    ticks = (uid.epoch + uid.elapsed + 11644473600)*10_000_000
    return pack_components(components(mesh(cgm, solid, feature), section=True), uid, ticks)


def _samples(scene, *, slotted=False):
    """Cylinder samples have per-point normals. Sharp corners use the face normals."""
    def length(p):
        need(p < len(scene), 'truncated section count')
        return (count(scene, p+1), p+5) if scene[p] == 255 else (scene[p], p+1)

    need(scene[187:192] == bytes.fromhex('ffff020001'), 'section point table')
    n, p = length(192)
    m, p = length(p)
    # Sharp sections leave one sample per corner on each cap outside
    # the radial normal prefix. On rounded sections all samples are smooth.
    allowed = (4, *SHARP_SIDES) if slotted else SHARP_SIDES
    need(0 < m <= n <= 65535 and (n == m or n-m in (2*s for s in allowed))
         and scene[p:p+4] == bytes(4),
         'section normal coverage')
    table = p+4
    words, p = length(table+(n+3)//4)
    end = p+4*words
    need(end <= len(scene), 'truncated section points')
    points = []
    for i in range(n):
        code = (scene[table+i//4] >> (2*(i%4))) & 3
        need(code != 1, 'section point prefix')
        size = (3, 0, 1, 2)[code]
        # The previous point starts at the origin. A bore touching X=0
        # can therefore omit X even in the first smooth sample.
        prefix = (points[-1] if i else (0., 0., 0.))[:3-size]
        points.append(prefix + unpack(scene, p, f'{size}f'))
        p += 4*size
    need(p == end and len(set(points)) == n, 'section point extent')
    size, p = length(p)
    need(size == 2*m, 'section normal count')
    masks = p+2*size
    need(masks+(m+1)//2 <= len(scene), 'truncated section normals')
    normals = []
    for i in range(m):
        flag = (scene[masks+i//2] >> (4*(i%2))) & 15
        v, z = unpack(scene, p+4*i, '2h')
        need(flag < 4 and z == 0 and abs(v) <= 32767, 'section normal encoding')
        v /= 32767
        xy = [v]
        xy.insert(flag//2, (-1 if flag & 1 else 1)*sqrt(1-v*v))
        normals.append(xy)
    return points, normals, masks+(m+1)//2


def _topology(faces, edges, points, triangles, smooth, *, slotted=False):
    """A bore has two joined half walls. An inside bend joins two planes."""
    walls = {i: chart for i, (_, chart, _) in enumerate(faces) if chart}
    seams, rims = Counter(), {i: [] for i in walls}
    for _, arc, pair in edges:
        need(max(pair) < len(faces) and pair[0] != pair[1], 'section display edge pair')
        near = walls.keys() & set(pair)
        if arc:
            need(len(near) == 1, 'section display arc adjacency')
            i, = near
            x, y, z, r = arc
            cx, cy, _, _, _, signed = walls[i]
            need((x, y, r) == (cx, cy, abs(signed)), 'section display rim')
            rims[i].append(z)
        elif len(near) == 2:
            a, b = pair
            need(walls[a] == walls[b] and walls[a][-1] < 0, 'section display bore seam')
            seams[pair] += 1
    levels = sorted({p[2] for p in points})
    need(len(levels) == 2 and all(sorted(z) == levels for z in rims.values()), 'section display rims')
    halves = {i for pair in seams for i in pair}
    need(len(halves) == 2*len(seams) and all(v == 2 for v in seams.values()),
         'section display bore halves')
    if slotted:
        from .slot_display import _slots
        ends = {i: c for i, c in walls.items() if i not in halves and c[-1] < 0}
        slots = _slots(ends, edges)
        halves.update(ends)
    else:
        slots = []
    quarters = sorted([c[0], c[1], c[-1]] for i, c in walls.items() if i not in halves)
    bores = sorted([walls[i][0], walls[i][1], -2*walls[i][-1]] for i, _ in seams)
    # A closed triangulation uses each edge twice, so E = 3F/2.
    euler = len(points) - len(triangles)//2
    need(euler == 2-2*(len(bores)+len(slots)), 'section display topology')
    result = dict(signed_quarters=quarters, bores=bores, euler_characteristic=euler)
    if slotted:
        result['slots'] = slots
        n = ((len(points)-smooth)//2 or 8)+2*len(bores)+4*len(slots)
        need(len(faces) == n+2 and len(edges) == 3*n, 'slotted display topology')
    if len(points) != smooth:
        low, high = (sorted([x, y] for x, y, z in points[smooth:] if z == h) for h in levels)
        sides = len(low)
        walls_count = sides+2*len(bores)+4*len(slots)
        need(not quarters and (sides in SHARP_SIDES or slotted and sides == 4)
             and low == high and len(faces) == walls_count+2
             and len(edges) == 3*walls_count, 'sharp section display topology')
        result['sharp_corners'] = low
    else:
        need(sum(1 if r > 0 else -1 for _, _, r in quarters) == 4, 'section display topology')
    return result


def _measure(data, solid, feature, *, slotted=False):
    """Read back ordered triangles and signed wall normals from the nested bytes."""
    from examples.interop.mesh_centroid import measure

    nested = read_regions(data)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    need((count(scene, 131), count(scene, 183)) == (feature, solid), 'section display reference')
    faces, edges, vertices, _ = records(reps)
    points, normals, p = _samples(scene, slotted=slotted)
    bounds = tuple(min(a) for a in zip(*points)) + tuple(max(a) for a in zip(*points))
    need(unpack(header, 27, '6f') == bounds, 'section display bounds')
    smooth, triangles = set(), []
    maximum = 0.
    reversed_planes = set()
    if slotted:
        # Independent of the stored shell. Only tangent planes on a slot
        # meet an inward cylinder along a straight edge. The bore seam
        # joins two cylinders and the end caps meet the arcs on curves.
        for _, arc, pair in edges:
            if arc:
                continue
            for i, j in (pair, pair[::-1]):
                need(i < len(faces) and j < len(faces), 'invalid display adjacency')
                opposite = faces[j][1]
                if not faces[i][1] and opposite and opposite[-1] < 0:
                    reversed_planes.add(faces[i][0])
    # The long drilled plate has four smooth outer rounds and two inward
    # half-walls per Hole. Only its caps and the polygon slot caps need 0x4b.
    drilled = (not slotted and len(points) == len(normals)
               and sum(bool(c and c[-1] < 0) for _, c, _ in faces) >= 16)
    for ids, chart in _triangles(scene, p, faces, points, bounds[5], {}, {}, check_normals=True,
                                 reversed_planes=reversed_planes,
                                 mixed_caps=drilled or slotted and len(points)-len(normals)>8):
        triangles.append(ids)
        if chart:
            cx, cy, _, ax, ay, r = chart
            need(ax == ay == 0 and r, 'section display cylinder')
            for i, j in zip(ids, ids[1:]+ids[:1]):
                need(i < len(normals), 'section normal coverage')
                x, y, z = points[i]
                dx, dy = (x-cx)/r, (y-cy)/r
                need(abs(hypot(dx, dy)-1) < 1e-5 and dist(normals[i], (dx, dy)) < 1e-4,
                     'section radial normal')
                smooth.add(i)
                u, v, h = points[j]
                if z == h:
                    maximum = max(maximum, abs(r)-hypot((x+u)/2-cx, (y+v)/2-cy))
    need(smooth == set(range(len(normals))) and 0 < maximum <= SAG, 'section sag or normal coverage')
    material = measure(points, triangles)
    topology = _topology(faces, edges, points, triangles, len(normals), slotted=slotted)
    if slotted:
        need(len(vertices) == 2*(len(faces)-2), 'slotted display vertices')
        material.update(topology, bounds_mm=list(bounds))
    elif 'sharp_corners' in topology:
        need(len(vertices) == 2*len(topology['sharp_corners'])+4*len(topology['bores']),
             'sharp section display vertices')
        material.update(topology)
    elif drilled:
        from .mixed_geometry import MAX_ROUNDED_HOLES
        n = len(topology['bores'])
        need(8 <= n <= MAX_ROUNDED_HOLES and len(topology['signed_quarters']) == 4
             and len(faces) == 10+2*n and len(edges) == 3*(8+2*n)
             and len(vertices) == 2*(8+2*n), 'drilled display topology')
        material.update(topology, bounds_mm=list(bounds))
    elif len(topology['signed_quarters']) > 4:
        need(maximum <= _CONCAVE_SAG, 'section display sag')
        material.update(topology)
    elif len(topology['bores']) > 4:
        material.update(topology)
    return dict(**material, samples=len(points), triangles=len(triangles),
                faces=len(faces), edges=len(edges), vertices=len(vertices), normals=len(smooth),
                max_sag_mm=maximum)


def check_material(plan, report):
    """Check the rounded plate by integrating its sampled rims from the plan."""
    from .k59_measure import single
    from .section_profile import tangent
    from .slot_display import _material

    xs, ys = zip(*(c.xy for c in plan.section))
    bounds = min(xs), min(ys), 0., max(xs), max(ys), plan.length
    quarters = sorted(list(map(single, (*tangent(plan.section, i)[3], c.radius)))
                      for i, c in enumerate(plan.section))
    need(report['bounds_mm'] == list(map(single, bounds)) and report['signed_quarters'] == quarters,
         'drilled display outline')
    volume, center = _material(plan, bounds, min_steps=12)
    need(abs(volume-report['volume_mm3']) <= max(.0001, volume*2e-6)
         and dist(center, report['centroid_mm']) <= .0001, 'drilled display material')


def build(cgm, solid, *, feature=0):
    """Return a nested display payload and measurements from those bytes."""
    data = _encode(cgm, solid, feature)
    return data, _measure(data, solid, feature)


def verify(cgm, solid, data, *, feature=0):
    """Reject a valid display for a different solid, including equal-volume edits."""
    result = _measure(data, solid, feature)
    need(data == _encode(cgm, solid, feature), 'stale section display')
    return result
