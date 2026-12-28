"""H-133. Optional independent display check for the centered R21 plate."""
from collections import Counter
from itertools import product
from math import atan2, cos, dist, sin, tau

from catre.scope import need
from examples.interop.mesh_centroid import measure


def _faces(vertices, radius):
    """Identify groups by their complete point sets, independent of face IDs."""
    corners = set(product((-70, 70), (-40, 40), (0, 16)))
    need(corners <= set(vertices) and 0 < radius < 40, 'stock or radius')
    rim = set(vertices) - corners
    n = len(rim)//2
    need(n >= 4 and n % 2 == 0, 'paired semicircles')
    slots = {}
    for x, y, z in rim:
        i = round(atan2(y, x)*n/tau) % n
        angle = tau*i/n
        need(z in (0, 10) and dist((x, y), (radius*cos(angle), radius*sin(angle))) < 1e-5,
             'off-center or stale mesh rim')
        slots[i, z] = (x, y, z)
    need(len(slots) == len(rim) == 2*n, 'incomplete rim')
    faces = {name: {p for p in corners if p[axis] == value}
             for name, axis, value in [('x-', 0, -70), ('x+', 0, 70), ('y-', 1, -40),
                                       ('y+', 1, 40), ('top', 2, 16)]}
    faces['entry'] = {p for p in vertices if p[2] == 0}
    faces['floor'] = {p for p in rim if p[2] == 10}
    faces['wall+'] = {p for (i, _), p in slots.items() if i <= n//2}
    faces['wall-'] = {p for (i, _), p in slots.items() if i >= n//2 or i == 0}
    return n, {frozenset(points): name for name, points in faces.items()}


def _cycle(triangle):
    a, b, c = triangle
    return min((a, b, c), (b, c, a), (c, a, b))


def analyze(vertices, triangles, groups, radius):
    """Validate winding, triangle partition and polygonal volume at this sampling."""
    integral = measure(vertices, triangles)
    n, expected = _faces(vertices, radius)
    need(Counter(map(_cycle, triangles)) ==
         Counter(_cycle(t) for g in groups for t in g.triangles), 'face partition')
    order = []
    for group in groups:
        points = frozenset(vertices[i] for t in group.triangles for i in t)
        need(points in expected, 'unexpected face group')
        order.append(expected.pop(points))
    need(not expected, 'missing face group')
    # Subtract the volume of the inscribed polygonal prism from the stock.
    removed = 10 * n/2 * radius**2 * sin(tau/n)
    volume = 140*80*16 - removed
    center = (0, 0, (140*80*16*8 - removed*5)/volume)
    need(abs(integral['volume_mm3']-volume) < .01 and
         dist(integral['centroid_mm'], center) < 1e-5, 'mesh integral')
    return dict(vertices=len(vertices), triangles=len(triangles), samples_per_rim=n,
                group_order=order, volume_mm3=round(integral['volume_mm3'], 5),
                centroid_mm=[round(x, 6) for x in integral['centroid_mm']])


def _read(raw, radius, *, diagnostic=False):
    try:
        from catpart.geometry.errors import ExportError
        from catpart.geometry.export import export_mesh_with_faces
    except ImportError:
        return None, None
    try:
        summary, v, t, groups = export_mesh_with_faces(raw)
    except ExportError as exc:
        raise ValueError('unsupported display') from exc
    warnings = summary['warnings']
    need((diagnostic or not warnings) and not summary['degenerate_triangle_count']
         and all(summary['mesh'][k] for k in ('manifold', 'closed', 'oriented')), 'mesh quality')
    result = analyze(v, t, groups, radius)
    if warnings:
        # Never reproduce arbitrary warning text from a private file.
        result['warnings'] = len(warnings)
        result['dup_pin'] = any(w.get('class') == 'curve-entry-loops-exported-dup-pin'
                                for w in warnings)
    # Preserve winding and multiplicity, ignore vertex IDs and group ordinals.
    canonical = sorted(sorted(_cycle(tuple(v[i] for i in tri)) for tri in g.triangles)
                       for g in groups)
    return result, canonical


def inspect(raw, radius):
    return _read(raw, radius)[0]


def compare(left, right, radius, *, diagnose_reference=False):
    """Two displays can match the design at different tessellations."""
    a, x = _read(left, radius)
    b, y = _read(right, radius, diagnostic=diagnose_reference)
    if a is None or b is None:
        return None
    return dict(left=a, right=b, same_group_order=a['group_order'] == b['group_order'],
                same_oriented_groups=x == y)
