"""Small planar profile checks independent of CATPart records and CAD runtimes.

Point IDs, never coordinate proximity, define topology. Rank is local to the
supplied placement. Edits cover a bound radius and centered rectangles.
"""
from collections import defaultdict
from math import dist, fsum, hypot, isfinite, pi

TOL = 1e-8  # mm


def _xy(values):
    x, y = values
    if not (isfinite(x) and isfinite(y)):
        raise ValueError('nonfinite coordinate')
    return x, y


def _signed(a, b, p):
    dx, dy = b[0]-a[0], b[1]-a[1]
    return (dx*(p[1]-a[1])-dy*(p[0]-a[0]))/hypot(dx, dy)


def _distance(a, b, p):
    dx, dy = b[0]-a[0], b[1]-a[1]
    if hypot(dx, dy) <= TOL:
        return dist(a, p)
    t = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)
    t = min(1., max(0., t))
    return dist((a[0]+t*dx, a[1]+t*dy), p)


def _intersection(a, b, c, d):
    """Distinguish a shared vertex from crossing and positive-length overlap."""
    if min(dist(a, b), dist(c, d)) <= TOL:
        return None
    s, t = _signed(a, b, c), _signed(a, b, d)
    u, v = _signed(c, d, a), _signed(c, d, b)
    if max(abs(x) for x in (s, t, u, v)) <= TOL:
        axis = max(range(2), key=lambda k: abs(a[k]-b[k]))
        p, q = sorted((a[axis], b[axis]))
        r, w = sorted((c[axis], d[axis]))
        overlap = min(q, w)-max(p, r)
        if overlap > TOL:
            return 'overlap'
        return 'touch' if overlap >= -TOL else None
    if min(s, t) < -TOL and max(s, t) > TOL and min(u, v) < -TOL and max(u, v) > TOL:
        return 'cross'
    if min(_distance(a, b, c), _distance(a, b, d),
           _distance(c, d, a), _distance(c, d, b)) <= TOL:
        return 'touch'
    return None


def _inside(point, edges):
    """Odd-even fill. Boundary contact is tested separately."""
    x, y = point
    return sum((a[1] > y) != (b[1] > y) and
               x < a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]) for a, b in edges) % 2 == 1


def _cycles(lines, pairs, errors):
    """Walk degree-two components without relying on line order or direction."""
    parent = {}

    def root(k):
        while k in parent:
            k = parent[k]
        return k

    for a, b in pairs:
        if root(a) != root(b):
            parent[root(a)] = root(b)
    incident = defaultdict(list)
    segments = []
    for row in lines:
        s, t = root(row['start']), root(row['end'])
        a, b = _xy(row['a']), _xy(row['b'])
        if dist(a, b) <= TOL:
            errors.add('zero_segment')
        for p, q, xy in ((s, t, a), (t, s, b)):
            if incident[p] and dist(incident[p][0][1], xy) > TOL:
                errors.add('endpoint_gap')
            incident[p].append((q, xy))
        for u, v, c, d in segments:
            hit = _intersection(a, b, c, d)
            if hit == 'overlap':
                errors.add('collinear_overlap')
            elif hit and (hit != 'touch' or not {s, t}.intersection((u, v))):
                errors.add('self_intersection')
        segments.append((s, t, a, b))
    if any(len(edges) == 1 for edges in incident.values()):
        errors.add('open_chain')
    if any(len(edges) > 2 for edges in incident.values()):
        errors.add('branched_endpoint')
    paths = []
    if not errors.intersection(('endpoint_gap', 'open_chain', 'branched_endpoint')):
        remaining = set(incident)
        while remaining:
            start = node = min(remaining)
            previous, cycle = None, []
            while node in remaining:
                remaining.remove(node)
                first, second = incident[node]
                cycle.append(first[1])
                previous, node = node, (second if first[0] == previous else first)[0]
            if node != start or len(cycle) < 3:
                errors.add('degenerate_cycle')
            paths.append(list(zip(cycle, cycle[1:]+cycle[:1])))
    return paths


def _area(path):
    # Translate first to avoid subtracting two large nearly equal products.
    x, y = path[0][0]
    return fsum((a[0]-x)*(b[1]-y)-(a[1]-y)*(b[0]-x) for a, b in path)/2


def _gap(center, radius, edges):
    nearest = min(_distance(a, b, center) for a, b in edges)
    return (nearest if _inside(center, edges) else -nearest)-radius


def _profile(lines, circles, pairs, outline, errors):
    paths = _cycles(lines, pairs, errors)
    edges = [(_xy(r['a']), _xy(r['b'])) for r in lines]
    rings = [(_xy(r['xy']), r['radius']) for r in circles]
    if any(not isfinite(r) for _, r in rings):
        raise ValueError('nonfinite radius')
    for i, (p, r) in enumerate(rings):
        if r <= TOL:
            errors.add('invalid_radius')
        for q, s in rings[:i]:
            if abs(r-s)-TOL <= dist(p, q) <= r+s+TOL:
                errors.add('circle_contact')
        for a, b in edges:
            if _distance(a, b, p)-TOL <= r <= max(dist(a, p), dist(b, p))+TOL:
                errors.add('circle_contact')
    closed = bool(edges or rings) and not errors.intersection(
        ('endpoint_gap', 'open_chain', 'branched_endpoint', 'degenerate_cycle', 'invalid_radius'))
    if not (edges or rings):
        errors.add('empty_profile')
    # Subtract holes and restore islands by counting enclosing contours.
    contours = []
    for path in paths:
        area = abs(_area(path))
        if area <= TOL*TOL:
            errors.add('zero_area')
        contours.append((path[0][0], area, lambda p, path=path: _inside(p, path)))
    for p, r in rings:
        contours.append(((p[0]+r, p[1]), pi*r*r, lambda q, p=p, r=r: dist(q, p) < r))
    area = fsum(a*(-1)**sum(test(p) for j, (_, _, test) in enumerate(contours) if j != i)
                for i, (p, a, _) in enumerate(contours))
    vertices = [p for e in edges for p in e]
    for (x, y), r in rings:
        vertices.extend([(x-r, y-r), (x+r, y+r)])
    bounds = [op(coord) for op in (min, max) for coord in zip(*vertices)]
    clearance = None
    if outline is not None:
        if outline['circles'] or not analyze(outline)['valid']:
            raise ValueError('expected a valid polygonal outline')
        outer = [(row['a'], row['b']) for row in outline['lines']]
        gaps = [_gap(p, r, outer) for p, r in rings]
        for a, b in edges:
            gaps.extend((_gap(a, 0, outer), _gap(b, 0, outer)))
            for c, d in outer:
                gaps.append(0. if _intersection(a, b, c, d)
                            else min(_distance(a, b, c), _distance(a, b, d)))
        # A polygon covering a void of the outline is not a contained cut.
        if edges and any(_inside(a, edges) for a, _ in outer):
            errors.add('outline_contact')
        clearance = min(gaps, default=None)
        if clearance is not None and clearance <= TOL:
            errors.add('outline_contact')
    return dict(closed=closed, area_mm2=area if closed and not errors else None,
                bounds_mm=bounds, clearance_mm=clearance)


def _solve(rows, size):
    """Orthonormalize Jacobian rows and project residuals into their row space.

    The correction is meaningful for a linear edit. The nullity describes
    remaining freedoms, regardless of which representative this returns.
    """
    basis = []
    for row, residual in rows:
        vec, rhs = list(row), -residual
        for direction, value in basis:
            factor = fsum(a*b for a, b in zip(vec, direction))
            vec = [a-factor*b for a, b in zip(vec, direction)]
            rhs -= factor*value
        length = hypot(*vec)
        if length > 1e-10:
            basis.append(([a/length for a in vec], rhs/length))
    change = [fsum(v[i]*value for v, value in basis) for i in range(size)]
    remaining = max((abs(r+fsum(a*b for a, b in zip(row, change)))
                     for row, r in rows), default=0.)
    return dict(variables=size, equations=len(rows), rank=len(basis),
                dof=size-len(basis), max_residual_mm=max((abs(r) for _, r in rows), default=0.),
                linearized_residual_mm=remaining), change


def _system(sketch, errors):
    """Build scalar equations on point coordinates and independent radii."""
    origin, horizontal, vertical = sketch['axes']
    lines = {r['ea']: r for r in sketch['lines']}
    circles = {r['ea']: r for r in sketch['circles']}
    points, centers, rows = {}, {}, []
    if len(lines.keys() | circles.keys()) != len(sketch['lines'])+len(sketch['circles']):
        raise ValueError('duplicate geometry')

    def point(ea, xy):
        value = _xy(xy)
        if dist(points.setdefault(ea, value), value) > TOL:
            errors.add('endpoint_gap')

    for p in sketch.get('points', []):
        point(p['ea'], p['xy'])
    for line in lines.values():
        point(line['start'], line['a'])
        point(line['end'], line['b'])
        if 'coefficients' in line:
            x, y, u, v, lo, hi = line['coefficients']
            if hi <= lo or abs(hypot(u, v)-1) > TOL:
                errors.add('line_packet')
            for t, name in ((lo, 'a'), (hi, 'b')):
                if dist(_xy((x+t*u, y+t*v)), line[name]) > TOL:
                    errors.add('line_packet')
    for ea, c in circles.items():
        key = c['center']
        if key == origin and dist(c['xy'], (0, 0)) > TOL:
            errors.add('origin_link')
        # A Center link is recorded separately from solver equations.
        centers[ea] = ('center', ea) if key in (None, origin) else key
        point(centers[ea], c['xy'])
    keys = [(p, k) for p in points for k in (0, 1)]+[(ea, 2) for ea in circles]
    index = {key: i for i, key in enumerate(keys)}

    def equation(residual, *terms):
        if not isfinite(residual):
            raise ValueError('nonfinite residual')
        row = [0.]*len(keys)
        for key, weight in terms:
            row[index[key]] += weight
        rows.append((row, residual))

    constraints = sketch.get('constraints', [])
    aligned = {r['targets'][0]: 50-r['type'] for r in constraints if r['type'] in (49, 50)}
    dimensions = {d['constraint']: d for d in sketch.get('dimensions', [])}
    if len(dimensions) != len(sketch.get('dimensions', [])):
        raise ValueError('duplicate dimension')
    radius_rows, pairs = [], []
    for c in constraints:
        code, targets = c['type'], c['targets']
        if code in (33, 37, 44):
            dim = dimensions.pop(c['ea'], None)
            role = {33: 'distance', 37: 'length', 44: 'radius'}[code]
            if (not dim or dim['type'] != code or dim['targets'] != targets
                    or dim['kind'] != role or not dim['length']):
                raise ValueError('dimension binding')
            value = dim['mm']
            if value <= 0 or not isfinite(value):
                raise ValueError('invalid length')
        if code == 44:
            ea, = targets
            radius_rows.append(len(rows))
            equation(circles[ea]['radius']-value, ((ea, 2), 1))
        elif code in (49, 50, 37):
            line = lines[targets[0]]
            a, b = line['start'], line['end']
            delta = [y-x for x, y in zip(points[a], points[b])]
            if code == 37:
                length = hypot(*delta)
                if length <= TOL:
                    errors.add('zero_segment')
                    continue
                equation(length-value, *[((p, k), s*delta[k]/length)
                                          for k in (0, 1) for p, s in ((a, -1), (b, 1))])
            else:
                k = 50-code
                if targets[1] != (vertical, horizontal)[k]:
                    raise ValueError('axis binding')
                equation(delta[k], ((a, k), -1), ((b, k), 1))
        elif code == 46:
            a, b, center = targets
            if center != origin or a not in aligned or aligned[a] != aligned.get(b):
                raise ValueError('only axis-aligned origin symmetry supported')
            k = aligned[a]
            ends = [lines[ea][name] for ea in (a, b) for name in ('start', 'end')]
            equation(fsum(points[p][k] for p in ends)/4, *[((p, k), .25) for p in ends])
        elif code in (33, 34):
            a, b = targets
            if a in (horizontal, vertical) or b in (horizontal, vertical):
                axis, p = (a, b) if a in (horizontal, vertical) else (b, a)
                k = int(axis == horizontal)
                x = points[p][k]
                if code == 33 and abs(x) <= TOL:
                    raise ValueError('undefined absolute distance derivative')
                equation(abs(x)-value if code == 33 else x,
                         ((p, k), -1 if code == 33 and x < 0 else 1))
            elif code == 34:
                pairs.append((a, b))
            else:
                raise ValueError('only point to axis distances supported')
        else:
            raise ValueError('unsupported constraint')
    if dimensions:
        raise ValueError('orphan dimension')
    if 'constraints' not in sketch:
        pairs = sketch.get('coincidences', [])
    elif 'coincidences' in sketch:
        if sorted(map(sorted, pairs)) != sorted(map(sorted, sketch['coincidences'])):
            errors.add('coincidence_links')
    for a, b in pairs:
        for k in (0, 1):
            equation(points[a][k]-points[b][k], ((a, k), 1), ((b, k), -1))
    return rows, index, pairs, centers, radius_rows


def analyze(sketch, *, outline=None, radius=None, fix_center=False):
    """Evaluate one profile. Optionally simulate one existing radius dimension.

    A solver-null center stays unknown unless explicitly held for the edit.
    A valid stored profile can have unconstrained degrees of freedom.
    """
    lines, circles = sketch['lines'], sketch['circles']
    if lines:
        kind = 'mixed' if circles else 'lines'
    else:
        kind = {0: 'points', 1: 'circle'}.get(len(circles), 'circles')
    errors = set()
    rows, index, pairs, centers, radius_rows = _system(sketch, errors)
    stats, _ = _solve(rows, len(index))
    if stats['max_residual_mm'] > TOL:
        errors.add('constraint_residual')
    if stats['linearized_residual_mm'] > TOL:
        errors.add('inconsistent_linearization')
    geometry = _profile(lines, circles, pairs, outline, errors)
    link = edit = None
    if kind == 'circle':
        circle, = circles
        link = ('origin' if circle['center'] == sketch['axes'][0] else
                'free' if circle['center'] is None else 'point')
    if radius is not None:
        if kind != 'circle' or len(radius_rows) != 1:
            raise ValueError('one bound radius required')
        if any('formula' in d for d in sketch['dimensions'] if d['type'] == 44):
            raise ValueError('formula-driven radius')
        if not isfinite(radius) or radius <= TOL:
            raise ValueError('invalid radius')
        if errors:
            raise ValueError('invalid source profile')
        ea = circle['ea']
        row = radius_rows[0]
        rows[row] = rows[row][0], circle['radius']-radius
        center_rows = []
        for k in (0, 1):
            unit = [0.]*len(index)
            unit[index[centers[ea], k]] = 1.
            center_rows.append((unit, 0.))
        if fix_center:
            rows.extend(center_rows)
        solved, change = _solve(rows, len(index))
        solved['initial_residual_mm'] = solved['max_residual_mm']
        solved['max_residual_mm'] = solved['linearized_residual_mm']
        actual = circle['radius']+change[index[ea, 2]]
        # Test uniqueness of the two coordinates, independent of any
        # unrelated free point. Do not retain an arbitrary null-space value.
        known = fix_center or _solve(rows+center_rows, len(index))[0]['rank'] == solved['rank']
        center = ([x+change[index[centers[ea], k]] for k, x in enumerate(circle['xy'])]
                  if known else None)
        failures = set()
        if abs(actual-radius) > TOL or solved['linearized_residual_mm'] > TOL:
            failures.add('edit_residual')
        clearance = None
        if known:
            profile = _profile([], [dict(circle, radius=actual, xy=center)], [], outline, failures)
            clearance = profile['clearance_mm']
        edit = dict(**solved, conditional=fix_center, center_mm=center,
                    radius_mm=actual, diameter_mm=2*actual, area_mm2=pi*actual**2,
                    clearance_mm=clearance, valid=not failures if known else None,
                    errors=sorted(failures))
    return dict(kind=kind, valid=not errors, errors=sorted(errors), center_link=link,
                **geometry, **stats, edit=edit)


def resize(sketch, *, length_ea: int, mm: float, outline=None):
    """Solve one existing line length on a centered axis-aligned rectangle.

    In one fixed winding, each length equals a signed coordinate difference.
    The local linear solution is therefore exact until an edge reverses.
    Verify the resulting profile again without using the Jacobian prediction.
    """
    from copy import deepcopy

    if not isfinite(mm) or mm <= TOL:
        raise ValueError('invalid length')
    lines = sketch['lines']
    codes = sorted(c['type'] for c in sketch.get('constraints', []))
    if (len(lines) != 4 or sketch['circles'] or
            codes != [37, 37, 46, 46, 49, 49, 50, 50]):
        raise ValueError('expected two lengths, two symmetries and four axis constraints')
    dims = sketch['dimensions']
    if (len(dims) != 2 or any(d['type'] != 37 for d in dims)
            or sum(d['length'] == length_ea for d in dims) != 1):
        raise ValueError('expected one matching LENGTH')
    if any('formula' in d for d in dims):
        raise ValueError('formula-driven rectangle')
    source = analyze(sketch, outline=outline)
    if not source['valid'] or source['rank'] != 8 or source['dof'] != 0:
        raise ValueError('expected a valid fully constrained rectangle')

    changed = deepcopy(sketch)
    for d in changed['dimensions']:
        if d['length'] == length_ea:
            d['mm'] = mm
    errors = set()
    rows, index, _, _, _ = _system(changed, errors)
    stats, step = _solve(rows, len(index))
    if errors or stats['linearized_residual_mm'] > TOL:
        raise ValueError('inconsistent length edit')

    vertices = {line[key]: line[side] for line in lines
                for key, side in (('start', 'a'), ('end', 'b'))}
    if len(vertices) != 4:
        raise ValueError('expected four shared corner points')
    moved = {p: [xy[k]+step[index[p, k]] for k in (0, 1)] for p, xy in vertices.items()}
    changed['points'] = [dict(ea=p, xy=moved[p]) for p in sorted(moved)]
    for line in changed['lines']:
        a, b = moved[line['start']], moved[line['end']]
        length = dist(a, b)
        if length <= TOL or sum((x-y)*(u-v) for x, y, u, v in
                                zip(a, b, line['a'], line['b'])) <= 0:
            raise ValueError('edge collapsed or reversed')
        line['a'], line['b'] = a, b
        # A symmetric line parameterization, independent of stored intervals.
        line['coefficients'] = [(a[0]+b[0])/2, (a[1]+b[1])/2,
                                (b[0]-a[0])/length, (b[1]-a[1])/length,
                                -length/2, length/2]

    def winding(edges):
        if len({r['start'] for r in edges}) != 4 or len({r['end'] for r in edges}) != 4:
            raise ValueError('inconsistent edge directions')
        return _area([(r['a'], r['b']) for r in edges])

    before, after = winding(lines), winding(changed['lines'])
    first, second = changed['dimensions']
    width, height = first['mm'], second['mm']
    if before*after <= 0 or abs(abs(after)-width*height) > TOL*max(width, height):
        raise ValueError('winding or rectangle area')
    result = analyze(changed, outline=outline)
    return dict(**result, points=changed['points'], lines=changed['lines'],
                initial_residual_mm=stats['max_residual_mm'],
                winding='ccw' if after > 0 else 'cw')
