"""H-142. Read K20 display rims and oriented triangles without the writer."""
from math import atan2, dist, fsum, hypot, sin, tau

from catre.scope import need
from tools import audit74, audit79
from tools.mesh136 import _areas, _cycle

EPS = 1e-5  # mm, for the sampled binary32 coordinates
CHORD = 10*sin(tau/96)  # two adjacent points on an R5 regular 48-gon


def _cap(points, triangles, level, target):
    """Distinguish a local inversion from a valid change of planar diagonals."""
    areas = list(_areas(points, triangles, level))
    need(areas and min(areas) > 0, 'inverted cap triangle')
    edges = {(u, v) for i, j, k in triangles for u, v in ((i, j), (j, k), (k, i))}
    border = {(u, v) for u, v in edges if (v, u) not in edges}
    # Remove the four stock corners and the centered R15 Pocket entry.
    rim = {i for i, _ in border if abs(points[i][0]) != 90 and
           (level or abs(hypot(*points[i][:2])-15) > EPS)}
    need(len(rim) == 48, 'incomplete through rim')
    x, y = center = [fsum(points[i][d] for i in rim)/len(rim) for d in (0, 1)]
    need(dist(center, target) < EPS, 'wrong signed rim position')
    order = sorted(rim, key=lambda i: atan2(points[i][1]-y, points[i][0]-x),
                   reverse=bool(level))
    for i, j in zip(order, order[1:]+order[:1]):
        need((i, j) in border and abs(dist(points[i][:2], center)-5) < EPS and
             abs(dist(points[i], points[j])-CHORD) < EPS, 'rim winding or spacing')
    return center, rim, min(areas)


def _inspect(raw, target, height):
    from catpart.geometry.export import export_mesh_with_faces

    summary, points, triangles, _ = export_mesh_with_faces(raw)
    need(summary['quality']['status'] == 'complete' and not summary['warnings']
         and all(summary['mesh'][k] for k in ('manifold', 'closed', 'oriented')), 'mesh quality')
    caps = {z: [t for t in triangles if all(points[i][2] == z for i in t)]
            for z in (0, height)}
    entry, bottom, a = _cap(points, caps[0], 0, target)
    exit_, top, b = _cap(points, caps[height], height, target)
    need({points[i][:2] for i in bottom} == {points[i][:2] for i in top}, 'misaligned rims')
    # The two caps can change triangulation. The Pocket and four sides stay fixed.
    fixed, wall = [], bottom | top
    for t in triangles:
        if all(points[i][2] == points[t[0]][2] in (0, height) for i in t):
            continue
        if wall.intersection(t):
            segment = {points[i][:2] for i in t}
            need(wall.issuperset(t) and len(segment) == 2 and
                 abs(dist(*segment)-CHORD) < EPS, 'crossed through wall')
        else:
            fixed.append(_cycle(points[i] for i in t))
    # H-074 integrates the closed directed shell and independently checks VTK,
    # four 48-sided rims, stock corners and the analytic polygonal moments.
    mass = audit74.display(raw, height, 30, 10, *target, 10)
    inferred = audit79.center(mass, height, 10, True)
    need(dist(inferred, target) < .0002, 'signed mesh moment')
    row = dict(entry_mm=[round(v, 6) for v in entry], exit_mm=[round(v, 6) for v in exit_],
               volume_mm3=round(mass['volume_mm3'], 6),
               min_cap_triangle_mm2=round(min(a, b), 6))
    return row, sorted(fixed)


def compare(before, after, start, end, height):
    left, first = _inspect(before, start, height)
    right, last = _inspect(after, end, height)
    need(first == last, 'changed Pocket or exterior triangles')
    delta = right['volume_mm3']-left['volume_mm3']
    need(abs(delta) < .01, 'display volume change')
    return dict(right, volume_delta_mm3=round(delta, 6), fixed_triangles=len(first))
