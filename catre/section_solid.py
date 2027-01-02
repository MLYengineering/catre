"""Read a drilled rounded or polygonal R21 extrusion from the selected CGM shell.

The only inputs are the stream and a body tag. This checks the saved
geometry independently of the sketch, journal, display and specification.
"""
from collections import Counter
from dataclasses import dataclass
from math import copysign, cos, dist, isfinite, pi, sin, sqrt, tau

from .cgm_check import counted, decode_targets, face_cycles, lift, objects, payload
from .circle_check import cylinder
from .mixed_geometry import MAX_ROUNDED_HOLES
from .scope import need, unpack
from .section_profile import SHARP_SIDES


_TOL = 1e-8


def _parameters(book, edge):
    """Follow both end incidences to the same mapping and carrier curve."""
    (_, _, left, right), flag = decode_targets(edge, payload(book, edge, 94), 4)
    need(flag == b'!', 'solid edge flag')
    params, previous = [], None
    for key in (left, right):
        pair, raw = counted(key, payload(book, key, 6))
        value, mode = unpack(raw, 0, 'dI')
        need(mode == 1 and raw[12:] == raw[:12] and isfinite(value), 'edge parameter copies')
        if params:
            need(pair == previous and value > params[0], 'edge parameter interval')
        previous = pair
        params.append(value)
    mapping, carrier = pair
    charts, data = counted(mapping, payload(book, mapping, 36))
    need(carrier in charts, 'missing edge carrier')
    return carrier, charts, tuple(params), data


@dataclass(frozen=True)
class _Rim:
    start: tuple
    end: tuple
    circle: tuple | None
    span: tuple
    charts: tuple
    reverse: bool = False


def _rim(book, plane, entry, bore, *, polygon=False):
    edge, _, _, curve, sense = entry
    carrier, charts, span, mapping = _parameters(book, edge)
    need(sense in (2, 7) and (not bore or sense == 2) and carrier == curve and len(charts) == 2,
         'cap orientation or carrier')
    kind, body = book[curve]
    (support,), data = decode_targets(curve, body, 1)
    need(support == plane, 'cap curve support')
    if kind == 24:
        mode, x, y, dx, dy, lo, hi = unpack(data, 0, 'H6d')
        axis = sorted((abs(dx), abs(dy))) == [0, 1]
        oblique = polygon and dx and dy and lo == 0 and abs(dx*dx+dy*dy-1) < 1e-12
        need(not bore and sense == 7 and len(data) == 50 and mode == 0 and
             (axis or oblique) and span == (lo, hi), 'cap line')
        # A local wall parameter of zero corresponds to the signed first
        # cap parameter. Check the translation on both domains.
        tag, mode, a0, a1, eps, b0, b1, scale, shift, u0, u1 = unpack(mapping, 0, 'BH9d')
        need(len(mapping) == 75 and charts[0] == curve and (tag, mode, eps, scale) == (11, 3, 0, 1)
             and (shift, u0, u1) == (lo, lo, hi) and a0 <= lo < hi <= a1
             and abs(a0-b0-shift) < _TOL and abs(a1-b1-shift) < _TOL, 'line mapping offset')
        a, b = lift(book, plane, curve)
        return _Rim(a[:2], b[:2], None, span, tuple(charts))
    need(not polygon and kind == 25 and len(data) == 49, 'cap arc')
    x, y, r, lo, hi, sign, phase = unpack(data, 0, '5dBd')
    need(all(map(isfinite, (x, y, r, lo, hi, phase))) and r > 0 and sign == 1
         and abs(phase-((lo+hi)/2-pi*r)) < _TOL, 'arc trailer')
    tag, mode, a, b, error, c, d, residual = unpack(mapping, 0, 'BH6d')
    need(len(mapping) == 51 and charts[1] == curve and (tag, mode) == (10, 1)
         and (a, b) == (c, d) == (lo, hi) and error == (residual if bore else 0)
         and 0 <= residual < _TOL,
         'arc mapping interval')
    if bore:
        need(lo == 0 and abs(hi-tau*r) < _TOL and
             span in ((0, pi*r), (pi*r, tau*r)), 'bore half turn')
    else:
        quadrant = round(2*lo/(pi*r))
        need(span == (lo, hi) and 0 <= quadrant < 4 and abs((hi-lo)/r-pi/2) < _TOL
             and abs(lo/r-quadrant*pi/2) < _TOL, 'quarter turn')

    def point(u):
        return x+r*cos(u/r), y+r*sin(u/r)

    start, end = span if sense == 7 else span[::-1]
    return _Rim(point(start), point(end), (x, y, r), span, tuple(charts), sense == 2)


def _cap(book, plane, paths):
    """Recover directed rims from one horizontal face."""
    rims, holes = {}, []
    # Inspect the outer loop only. A polygon may also have circular
    # openings, and a rounded rectangle has as many trims as an octagon.
    outer = paths[0][1]
    polygon = all(book[item[3]][0] == 24 for item in outer)
    need(len(outer) in (SHARP_SIDES if polygon else (8, 12, 16)), 'cap loop size')
    for i, (_, loop) in enumerate(paths):
        need(not i or len(loop) == 2, 'cap loop size')
        for item in loop:
            need(item[0] not in rims, 'reused cap edge')
            rims[item[0]] = _rim(book, plane, item, i != 0, polygon=not i and polygon)
        if i:
            a, b = (rims[item[0]] for item in loop)
            need(loop[0][3] == loop[1][3] and a.span != b.span, 'incomplete bore')
            x, y, r = a.circle
            holes.append((x, y, 2*r))
    limit = 7 if polygon else MAX_ROUNDED_HOLES if len(outer) == 8 else 4
    need(len(holes) <= limit, 'too many through bores')
    return rims, sorted(holes)


def check_clearance(points, circles, holes):
    """Test the finite trims, including material on either side of a notch.

    Every quadrant is monotone in X and Y. Its endpoints bound it and
    a horizontal ray crosses it at most once. Use a half-open Y interval
    for counting crossings through a shared junction.
    """
    spans = list(zip(points, points[1:]+points[:1], circles, strict=True))
    if not any(circles):
        # Convex half-spaces give distances to oblique sides without
        # approximating the bevel by its axis-aligned bounding box.
        need(len(points) in SHARP_SIDES, 'unsupported polygon size')
        for i, ((x, y), (a, b), _) in enumerate(spans):
            dx, dy = a-x, b-y
            length = dist((x, y), (a, b))
            need(length > .001 and all(dx*(v-y)-dy*(u-x) > length*_TOL
                 for j, (u, v) in enumerate(points) if j not in (i, (i+1) % len(points))), 'polygon winding')
            need(all(dx*(v-y)-dy*(u-x) > length*(d/2+.001) for u, v, d in holes),
                 'bore reaches polygon side')
        for i, (x, y, d) in enumerate(holes):
            need(all(dist((x, y), (a, b)) > (d+e)/2 for a, b, e in holes[:i]), 'bore overlap')
        return
    if len(points) > 8:
        # Bound the extended family to separated non-neighboring trims.
        # This conservative test also excludes self-touching profiles.
        for i, (p, q, _) in enumerate(spans):
            for j, (a, b, _) in enumerate(spans[:i]):
                if i-j not in (1, len(points)-1):
                    need(any(max(p[k], q[k])+_TOL < min(a[k], b[k]) or
                             max(a[k], b[k])+_TOL < min(p[k], q[k]) for k in (0, 1)),
                         'overlapping profile trim bounds')
    for i, (x, y, d) in enumerate(holes):
        crossings = 0
        for (u, v), (w, h), circle in spans:
            crosses = (v > y) != (h > y)
            if circle:
                a, b, r = circle
                sx, sy = (u-a)+(w-a), (v-b)+(h-b)
                gap = min(dist((x, y), (u, v)), dist((x, y), (w, h)))
                if (x-a)*sx >= 0 and (y-b)*sy >= 0:
                    gap = min(gap, abs(dist((x, y), (a, b))-r))
                need(gap > d/2+.001, 'bore enters rounded corner')
                if crosses:
                    crossings += a+copysign(sqrt(max(0., r*r-(y-b)**2)), sx) > x
            else:
                dx = max(0., min(u, w)-x, x-max(u, w))
                dy = max(0., min(v, h)-y, y-max(v, h))
                need(dx*dx+dy*dy > (d/2+.001)**2, 'bore reaches side')
                crossings += crosses and u > x
        need(crossings % 2, 'bore outside rounded profile')
        need(all(dist((x, y), (a, b)) > (d+e)/2 for a, b, e in holes[:i]), 'bore overlap')


def _profile(rows, holes):
    """Build the indexed ring and check tangency and hole clearance."""
    points, edges = [], []
    polygon = all(row.circle is None for row in rows)
    for i, row in enumerate(rows):
        prev, nxt = rows[i-1], rows[(i+1) % len(rows)]
        need((polygon or bool(row.circle) != bool(prev.circle)) and dist(row.start, prev.end) < _TOL,
             'profile junction')
        edge = dict(start=i, end=(i+1) % len(rows), kind='arc' if row.circle else 'line')
        # Use the straight endpoint to avoid a residual sin(pi) in an axial coordinate.
        points.append(prev.end if row.circle else row.start)
        if row.circle:
            x, y, r = row.circle
            mid = sum(row.span)/(2*r)
            edge['radius'] = r
            edge['via'] = (x+r*cos(mid), y+r*sin(mid))
            sign = -1 if row.reverse else 1
            for u, line in zip(row.span[::sign], (prev, nxt)):
                dx, dy = (b-a for a, b in zip(line.start, line.end))
                length = sign*dist(line.start, line.end)
                need(dist((dx, dy), (-sin(u/r)*length, cos(u/r)*length)) < _TOL, 'arc tangent')
        edges.append(edge)
    if not polygon:
        need(sum(-1 if row.reverse else 1 for row in rows if row.circle) == 4, 'profile winding')
    check_clearance(points, [row.circle for row in rows], holes)
    return dict(points=points, edges=edges)


def quarter_cylinder(book, surface):
    """Direct cylindrical wall of a rounded profile, bounded to one quadrant."""
    data = payload(book, surface, 40)
    x, y, z, axis, su, sv, r, a, b, low, high, flag, phase = unpack(data, 0, '3dB7dBd')
    need(len(data) == 90 and (axis, su, sv, flag) == (46, 1, 1, 3)
         and all(map(isfinite, (x, y, z, r, a, b, low, high, phase)))
         and r > 0 and abs((b-a)/r-pi/2) < _TOL and low == -high < 0
         and abs(phase-((a+b)/2-pi*r)) < _TOL, 'quarter cylinder chart')
    return x, y, z, r, low, high, a, b


def _wall(book, surface, loop, bore, base, top, height):
    """Compare the two cap edges with their second embedding on this wall."""
    need([v[4] for v in loop] == [2, 7, 7, 2], 'wall orientation')
    left, low, right, high = loop
    need(low[0] in base and high[0] in top, 'wall does not span both caps')
    a, b = base[low[0]], top[high[0]]
    need((a.start, a.end, a.circle, a.span, a.reverse) == (b.start, b.end, b.circle, b.span, b.reverse)
         and low[3] in a.charts and high[3] in b.charts, 'cap disagreement')
    if a.circle:
        if bore:
            x, y, z, r, v0, v1 = cylinder(book, surface)
        else:
            x, y, z, r, v0, v1, start, end = quarter_cylinder(book, surface)
            need((start, end) == a.span, 'cylinder trim disagrees with rim')
        need((x, y, r) == a.circle and (z+v0, z+v1) == (0, height), 'cylinder disagrees with rim')
        u0, u1 = a.span
        # Both arcs of a through bore reuse one half-length isoparameter.
        interval = (0, pi*r) if bore else a.span
    else:
        data = payload(book, surface, 39)
        x, y, z, axis = unpack(data, 0, '3dB')
        if axis == 0x5c:
            dx, dy, sv, u0, u1, v0, v1 = unpack(data, 25, '7d')
            need(len(data) == 81 and dx and dy and abs(dx*dx+dy*dy-1) < 1e-12,
                 'oblique side plane')
        else:
            su, sv, u0, u1, v0, v1 = unpack(data, 25, '6d')
            need(len(data) == 73 and abs(su) == 1 and axis in (0x5d, 0x5e), 'side plane axes')
        need((x, y) == a.start and (sv, u0, z+v0, z+v1) == (1, 0, 0, height)
             and u1 == a.span[1]-a.span[0], 'side plane bounds')
        need(dist(lift(book, surface, low[3])[1][:2], a.end) < _TOL, 'side plane direction')
        interval = u0, u1
    for (edge, _, _, curve, _), mode, level in zip(loop, (1, 2, 1, 2), (u0, v0, u1, v1)):
        (owner,), data = decode_targets(curve, payload(book, curve, 24), 1)
        span = (v0, v1) if mode == 1 else interval
        need(owner == surface and len(data) == 26 and
             unpack(data, 0, 'H3d') == (mode, level, *span), 'wall chart trim')
        if mode == 1:
            _, charts, params, mapping = _parameters(book, edge)
            need(curve in charts and params == span, 'vertical edge mapping')
            if not bore:
                tag, mode, lo, hi, shift, start, end = unpack(mapping, 0, 'BH5d')
                need(len(mapping) == 43 and len(charts) == 2 and (tag, mode, shift) == (11, 1, 0)
                     and (start, end) == span and lo <= start < end <= hi, 'side mapping interval')
            elif len(charts) == 1:
                need(len(mapping) == 17 and unpack(mapping, 0, 'B2d') == (15, *span), 'bore seam')
            else:
                tag, mode, lo, hi, eps, start, end, delta = unpack(mapping, 0, 'BH6d')
                need(len(mapping) == 51 and len(charts) == 2 and (tag, mode) == (10, 1)
                     and (start, end) == span and lo <= start < end <= hi
                     and 0 <= eps < _TOL and eps == delta, 'bore seam mapping')


def read(cgm, solid):
    """Read one section extrusion with shape-dependent bounds on circular through bores."""
    book = objects(cgm)
    shell = solid
    for kind in (91, 101, 96):
        (shell,), _ = counted(shell, payload(book, shell, kind))
    faces, flags = counted(shell, payload(book, shell, 97))
    need(len(faces) == len(set(faces)) and 7 <= len(faces) <= 10+2*MAX_ROUNDED_HOLES, 'face count')
    mask = int.from_bytes(flags[:-2], 'little')
    need(flags[-2:] == b'\xff\xff' and len(flags) == (len(faces)+11)//8+2 and
         mask & 15 == 1 and mask >> (4+len(faces)) == 0, 'shell flags')
    caps, walls, vertices, uses = {}, [], set(), Counter()
    for i, face in enumerate(faces):
        flip = bool(mask & (16 << i))
        paths = face_cycles(book, face)
        surface = paths[0][0]
        for _, loop in paths:
            for edge, start, end, _, sense in loop:
                vertices.update((start, end))
                uses[edge, flip != (sense == 7)] += 1
        kind, data = book[surface]
        if kind == 39 and len(data) == 41:
            x, y, z, axis, su, sv = unpack(data, 0, '3dB2d')
            need((x, y, axis, su, sv) == (0, 0, 0xee, 1, 1) and z not in caps
                 and isfinite(z) and z >= 0 and flip == (z == 0), 'cap placement')
            caps[z] = paths
        else:
            need(len(paths) == 1, 'wall boundary count')
            walls.append((surface, paths[0][1], flip))
    need(len(caps) == 2 and 0 in caps, 'expected bottom and top')
    height = max(caps)
    base, holes = _cap(book, caps[0][0][0], caps[0])
    top, openings = _cap(book, caps[height][0][0], caps[height])
    need(holes == openings and len(walls) == len(base), 'through openings')
    outer = [item[0] for item in caps[0][0][1]]
    for surface, loop, flip in walls:
        need(len(loop) == 4 and loop[1][0] in base and flip == base[loop[1][0]].reverse, 'wall side')
        _wall(book, surface, loop, loop[1][0] not in outer, base, top, height)
    # A closed oriented boundary has exactly two opposite uses per edge.
    edges = {e for e, _ in uses}
    need(len(vertices) == 2*len(walls) and len(edges) == 3*len(walls)
         and all(uses[e, True] == uses[e, False] == 1 for e in edges), 'open shell')
    return dict(height=height, ring=_profile([base[e] for e in outer], holes), holes=holes,
                faces=len(faces), vertices=len(vertices), edges=len(edges))


def solid_from_readback(report):
    """Reconstruct a local OCCT solid solely from the decoded caps and bores."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from . import section_profile, step_import

    h, ring = report['height'], report['ring']
    p = ring['points']
    outline = [(p[e['start']], e.get('via'), p[e['end']]) for e in ring['edges']]
    body = section_profile.prism(outline, 0., h)
    for x, y, d in report['holes']:
        axis = gp_Ax2(gp_Pnt(x, y, -1), gp_Dir(0, 0, 1))
        cut = BRepPrimAPI_MakeCylinder(axis, d/2, h+2).Shape()
        body = step_import._single(step_import._cut(body, cut))
    return body
