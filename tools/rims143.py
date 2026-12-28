"""H-143. Measure one through opening from the stored R21 display alone."""
from math import cos, dist, isfinite, sin, tau

from catre.check_document import read_regions
from catre.display_check import WRAP, records
from catre.scope import count, need, unpack
from tools import display90, display136

EPS = 1e-5  # mm, for these binary32 plate coordinates


def _rim(points, halves, level, radius):
    """Measure the center from the actual samples. Validate the two arc records."""
    (arc, a), (other, b) = halves
    need(a[0] == b[-1] and a[-1] == b[0] and len(set(a+b)) == 48, 'incomplete circle')
    samples = [points[i] for i in a[:-1]+b[:-1]]
    x, y = center = [(min(axis)+max(axis))/2 for axis in zip(*(p[:2] for p in samples))]
    need(arc == other and dist(arc, (x, y, level, radius)) < EPS, 'rim descriptor')
    sign = 1 if samples[0][0] > x else -1
    for i, p in enumerate(samples):
        angle = i*tau/48
        expected = x+sign*radius*cos(angle), y+sign*radius*sin(angle), level
        need(dist(p, expected) < EPS, 'rim sample')
    return center


def _vertices(scene, pos, vertices, endpoints):
    need(scene[pos:pos+3] == bytes((1, 6, len(vertices))), 'vertex count')
    pos += 3
    pool = set()
    for _ in vertices:
        need(scene[pos:pos+3] == b'\x05\x08\x01', 'vertex record')
        pool.add(unpack(scene, pos+3, '3f'))
        pos += 15
    need(len(pool) == len(vertices) and pool == endpoints and
         scene[pos:-4] == WRAP+b'\0', 'edge endpoints')


def read(raw: bytes):
    """Use only the nested header, scene and representations. Refuse ambiguous walls."""
    nested = read_regions(read_regions(raw)[36].payload)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    need(len(header) == 63 and len(scene) <= 65536 and 14 <= len(reps) <= 65536,
         'unsupported display extent')
    walls, edges, vertices, _ = records(reps)
    tags = [i for i, *_ in walls+edges]+vertices
    need(len(tags) == len(set(tags)) and len(walls) < 255, 'ambiguous display identifiers')
    inner = 7+2*47+45  # R21 plate groups and feature node
    need(scene[:2] == b'\xa3\xff' and count(scene, 2) == len(scene)-2 and
         scene[inner:inner+2] == b'\x95\xff' and count(scene, inner+2) == len(scene)-inner-6,
         'scene frames')
    points, _, p = display90._coordinates(scene, inner+41, compact=True)
    need(len(set(points)) == len(points) and all(isfinite(x) for pt in points for x in pt),
         'ambiguous display samples')
    lo, hi = (tuple(map(f, zip(*points))) for f in (min, max))
    h = hi[2]
    need(lo[2] == 0 < h and unpack(header, 27, '6f') == lo+hi, 'display bounds')
    faces, p = display90._facets(scene, p, len(points))
    need(len(faces) == len(walls) and all(a != b and max(a, b) < len(faces)
                                          for _, _, (a, b) in edges), 'face roster')
    levels = [{points[i][2] for i in ranks} for ranks in faces]
    sides = {j for j, (_, chart, _) in enumerate(walls) if chart and levels[j] == {0, h}}
    need(len(sides) == 2, 'expected one split through wall')
    chart, = {walls[j][1] for j in sides}
    x, y, z, u, v, r = chart
    need((z, u, v) == (h/2, 0, 0) and r < -EPS and isfinite(r), 'vertical wall chart')
    paths, p = display136._edges(scene, p, edges, faces, {t: pair for t, _, pair in edges})
    endpoints, seams, caps, rings = set(), [], {}, {0: {}, h: {}}
    for _, arc, pair, ranks in paths:
        endpoints.update((points[ranks[0]], points[ranks[-1]]))
        if not sides.intersection(pair):
            continue
        if set(pair) == sides:
            need(arc is None and len(ranks) == 2, 'wall seam')
            seams.append(ranks)
            continue
        side, = sides.intersection(pair)
        cap, = set(pair)-sides
        level, = levels[cap]
        need(level in rings and not walls[cap][1] and side not in rings[level] and
             caps.setdefault(level, cap) == cap and
             arc and len(ranks) == 25 and set(ranks) == faces[side] & faces[cap],
             'half rim')
        rings[level][side] = (arc, ranks)
    _vertices(scene, p, vertices, endpoints)
    need(all(set(row) == sides for row in rings.values()) and
         all(faces[j] == set(rings[0][j][1]+rings[h][j][1]) for j in sides), 'rim coverage')
    for j in sides:
        strip = faces[j].strip
        need(strip and strip[::2] == rings[0][j][1] and strip[1::2] == rings[h][j][1],
             'wall strip does not follow both rims')
    joins = {(rings[0][j][1][0], rings[h][j][1][0]) for j in sides}
    need(len(seams) == 2 and set(map(tuple, seams)) == joins, 'seam coverage')
    entry, exit_ = [_rim(points, rings[level].values(), level, -r) for level in (0, h)]
    need(min(dist((x, y), center) for center in (entry, exit_)) < EPS, 'stale wall chart')
    return dict(entry_mm=entry, exit_mm=exit_, radius_mm=-r, z_mm=[0, h])
