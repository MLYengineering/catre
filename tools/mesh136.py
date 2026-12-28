"""H-136. Independent check of one translated R5 through Hole in the R21 display."""
from collections import Counter
from math import atan2, cos, dist, sin, tau

from catre.scope import need
from examples.interop.mesh_centroid import measure

SOURCE = (-30, -25)
N, R, HEIGHT = 12, 5, 25
EPS = 1e-5  # mm, allow rounding at binary32 display coordinates
DUP_PIN = 'curve-entry-loops-exported-dup-pin'


def _rings(vertices, center):
    """Match both sampled rims, including the observed half-radian seam."""
    cx, cy = center
    slots = {}
    for i, (x, y, z) in enumerate(vertices):
        if abs(dist((x, y), center)-R) > EPS:
            continue
        k = round((atan2(y-cy, x-cx)-.5)*N/tau) % N
        angle = .5 + k*tau/N
        level = HEIGHT if z > HEIGHT/2 else 0
        expected = (cx + R*cos(angle), cy + R*sin(angle), level)
        need(dist(vertices[i], expected) < EPS, 'rim angle or height')
        slots[i] = (k, level)
    need(len(slots) == len(set(slots.values())) == 2*N, 'stale or incomplete display rims')
    return slots


def _cycle(tri):
    a, b, c = tri
    return min((a, b, c), (b, c, a), (c, a, b))


def _areas(vertices, tris, level):
    """Signed triangle areas relative to the outward normal of the supporting plane."""
    sign = 1 if level else -1
    for i, j, k in tris:
        a, b, c = (vertices[u] for u in (i, j, k))
        cross = (b[0]-a[0])*(c[1]-a[1]) - (c[0]-a[0])*(b[1]-a[1])
        need(all(abs(p[2]-level) < EPS for p in (a, b, c)), 'wrong supporting plane')
        yield sign*cross/2


def _cap(vertices, tris, slots, level):
    """Allow a new triangulation inside the same oriented planar boundary."""
    areas = list(_areas(vertices, tris, level))
    need(areas and min(areas) > 0, 'inverted triangle or collapse')
    sign = 1 if level else -1
    edges = set()
    for i, j, k in tris:
        edges.update(((i, j), (j, k), (k, i)))
    border = {(i, j) for i, j in edges if (j, i) not in edges}
    rim = {(slots.get(i), slots.get(j)) for i, j in border if i in slots or j in slots}
    need(rim == {((k, level), ((k-sign) % N, level)) for k in range(N)}, 'rim winding')
    return {(vertices[i], vertices[j]) for i, j in border if i not in slots}, areas


def _analyze(mesh, center):
    summary, vertices, triangles, groups = mesh
    warnings = [w.get('class') for w in summary['warnings']]
    quality = summary['quality']
    pins = quality['dup_pin_loops']
    need(warnings == ([DUP_PIN] if pins else [])
         and quality['status'] == ('inferred' if pins else 'complete')
         and not any(quality[k] for k in ('declined_total', 'filtered_degenerate',
                                         'inferred_grid_meshes', 'untrimmed_bspline_surfaces'))
         and not summary['degenerate_triangle_count']
         and all(summary['mesh'][k] for k in ('manifold', 'closed', 'oriented')), 'mesh quality')
    integral = measure(vertices, triangles)
    slots = _rings(vertices, center)
    need(Counter(map(_cycle, triangles)) ==
         Counter(_cycle(t) for g in groups for t in g.triangles), 'face partition')
    fixed, walls, caps, areas = [], [], {}, []
    for group in groups:
        points = {i for t in group.triangles for i in t}
        moving = points.intersection(slots)
        need(points, 'empty face')
        if not moving:
            fixed.append(sorted(_cycle(vertices[i] for i in t) for t in group.triangles))
        elif moving == points:
            need(len(points) == N+2 and len(group.triangles) == N, 'half wall')
            wall = sorted(_cycle(slots[i] for i in t) for t in group.triangles)
            for tri in wall:
                angles = sorted({k for k, _ in tri})
                need(len(angles) == 2 and angles[1]-angles[0] in (1, N-1), 'crossed wall')
            walls.append(wall)
        else:
            level = slots[next(iter(moving))][1]
            need(level not in caps, 'split supporting plane')
            caps[level], plane = _cap(vertices, group.triangles, slots, level)
            areas.extend(plane)
    need(len(walls) == len(caps) == 2, 'missing walls or supporting planes')
    fixed_points = {v for i, v in enumerate(vertices) if i not in slots}
    signature = fixed_points, sorted(fixed), sorted(walls), caps
    result = dict(**integral, warnings=warnings, dup_pin_loops=pins, vertices=len(vertices),
                  triangles=len(triangles), fixed_groups=len(fixed), samples_per_rim=N,
                  cap_triangles=len(areas), min_cap_triangle_mm2=min(areas))
    return result, signature


def verify(before_mesh, after_mesh, target):
    """Infer signed hole displacement from the change in first volume moments."""
    need(tuple(target) in ((-25, -25), (-30, -20), (-30, -19)), 'unsupported display target')
    left, a = _analyze(before_mesh, SOURCE)
    right, b = _analyze(after_mesh, target)
    need(all(abs(dist(v[:2], SOURCE)-R) > EPS for v in after_mesh[1]), 'stale rim sample')
    need(a == b, 'changed sibling mesh, wall or boundary')
    need(right['dup_pin_loops'] <= left['dup_pin_loops'], 'new display warning')
    v0, v1 = left['volume_mm3'], right['volume_mm3']
    removed = HEIGHT * N/2 * R**2 * sin(tau/N)
    delta = [(v0*x-v1*y)/removed for x, y in zip(left['centroid_mm'], right['centroid_mm'])]
    expected = (target[0]-SOURCE[0], target[1]-SOURCE[1], 0)
    need(abs(v1-v0) < .01 and dist(delta, expected) < .0002, 'display volume or first moment')
    return dict(before=left, after=right, clean=not (left['warnings'] or right['warnings']),
                volume_delta_mm3=v1-v0, inferred_delta_mm=delta,
                inferred_xy_mm=[x+d for x, d in zip(SOURCE, delta)])


def compare(before: bytes, after: bytes, target: tuple[float, float]) -> dict | None:
    try:
        from catpart.geometry.errors import ExportError
        from catpart.geometry.export import export_mesh_with_faces
    except ImportError:
        return None
    try:
        return verify(export_mesh_with_faces(before), export_mesh_with_faces(after), target)
    except ExportError:
        raise ValueError('unsupported display') from None
