"""H-181. Standalone experimental display archive for a rounded XY extrusion.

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
from .section_solid import read as read_solid


_CONCAVE_SAG = 1/16  # mm, below the archive's 0.1 mm limit


def mesh(cgm, solid, feature):
    # A sampled vertex on a cylinder must also lie on the cap's trim.
    # Validate that second embedding even where the mesh borrows wall points.
    report = read_solid(cgm, solid)
    result = SimpleNamespace(body=solid, feature=feature)
    if len(report['ring']['edges']) > 8:
        # With more bends choose chords by sag, keeping every quadrant
        # extremum. Refuse overflow rather than increasing the sag to fit.
        return _tessellate(cgm, result, 24, _CONCAVE_SAG, 8, rounded_section=True)
    # Keep the existing six chords per quadrant on the four-bore riser.
    return _tessellate(cgm, result, 24, SAG, 12, rounded_section=True)


def _encode(cgm, solid, feature):
    uid = Identity(1600000000, 181)
    ticks = (uid.epoch + uid.elapsed + 11644473600)*10_000_000
    return pack_components(components(mesh(cgm, solid, feature)), uid, ticks)


def _samples(scene):
    """All points in this layout touch a quarter wall or a bore, even at tangencies."""
    def length(p):
        return (count(scene, p+1), p+5) if scene[p] == 255 else (scene[p], p+1)

    need(scene[187:192] == bytes.fromhex('ffff020001'), 'section point table')
    n, m = unpack(scene, 192, '2B')
    need(0 < n == m < 255, 'section normal coverage')
    words, p = length(198+(n+3)//4)
    end = p+4*words
    points = []
    for i in range(n):
        code = (scene[198+i//4] >> (2*(i%4))) & 3
        need(code != 1 and (i or not code), 'section point prefix')
        size = (3, 0, 1, 2)[code]
        prefix = points[-1][:3-size] if i else ()
        points.append(prefix + unpack(scene, p, f'{size}f'))
        p += 4*size
    need(p == end and len(set(points)) == n, 'section point extent')
    size, p = length(p)
    need(size == 2*n, 'section normal count')
    masks = p+2*size
    normals = []
    for i in range(n):
        flag = (scene[masks+i//2] >> (4*(i%2))) & 15
        v, z = unpack(scene, p+4*i, '2h')
        need(flag < 4 and z == 0 and abs(v) <= 32767, 'section normal encoding')
        v /= 32767
        xy = [v]
        xy.insert(flag//2, (-1 if flag & 1 else 1)*sqrt(1-v*v))
        normals.append(xy)
    return points, normals, masks+(n+1)//2


def _topology(faces, edges, points, triangles):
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
    quarters = sorted([c[0], c[1], c[-1]] for i, c in walls.items() if i not in halves)
    bores = sorted([walls[i][0], walls[i][1], -2*walls[i][-1]] for i, _ in seams)
    # A closed triangulation uses each edge twice, so E = 3F/2.
    euler = len(points) - len(triangles)//2
    need(sum(1 if r > 0 else -1 for _, _, r in quarters) == 4 and
         euler == 2-2*len(bores), 'section display topology')
    return dict(signed_quarters=quarters, bores=bores, euler_characteristic=euler)


def _measure(data, solid, feature):
    """Read back ordered triangles and signed wall normals from the nested bytes."""
    from examples.interop.mesh_centroid import measure

    nested = read_regions(data)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    need((count(scene, 131), count(scene, 183)) == (feature, solid), 'section display reference')
    faces, edges, vertices, _ = records(reps)
    points, normals, p = _samples(scene)
    bounds = tuple(min(a) for a in zip(*points)) + tuple(max(a) for a in zip(*points))
    need(unpack(header, 27, '6f') == bounds, 'section display bounds')
    smooth, triangles = set(), []
    maximum = 0.
    for ids, chart in _triangles(scene, p, faces, points, bounds[5], {}, {}, check_normals=True):
        triangles.append(ids)
        if chart:
            cx, cy, _, ax, ay, r = chart
            need(ax == ay == 0 and r, 'section display cylinder')
            for i, j in zip(ids, ids[1:]+ids[:1]):
                x, y, z = points[i]
                dx, dy = (x-cx)/r, (y-cy)/r
                need(abs(hypot(dx, dy)-1) < 1e-5 and dist(normals[i], (dx, dy)) < 1e-4,
                     'section radial normal')
                smooth.add(i)
                u, v, h = points[j]
                if z == h:
                    maximum = max(maximum, abs(r)-hypot((x+u)/2-cx, (y+v)/2-cy))
    need(len(smooth) == len(points) and 0 < maximum <= SAG, 'section sag or normal coverage')
    material = measure(points, triangles)
    topology = _topology(faces, edges, points, triangles)
    if len(topology['signed_quarters']) > 4:
        need(maximum <= _CONCAVE_SAG, 'section display sag')
        material.update(topology)
    return dict(**material, samples=len(points), triangles=len(triangles),
                faces=len(faces), edges=len(edges), vertices=len(vertices), normals=len(smooth),
                max_sag_mm=maximum)


def build(cgm, solid, *, feature=0):
    """Return a nested display payload and measurements from those bytes."""
    data = _encode(cgm, solid, feature)
    return data, _measure(data, solid, feature)


def verify(cgm, solid, data, *, feature=0):
    """Reject a valid display for a different solid, including equal-volume edits."""
    result = _measure(data, solid, feature)
    need(data == _encode(cgm, solid, feature), 'stale section display')
    return result
