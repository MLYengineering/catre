"""H-238, H-242. Through slots in the experimental R21 display, in local mm.

The tessellator sees only the serialized CGM. Check the result against the
machining plan by reading the two rims, signed walls and triangle material.
"""
from collections import defaultdict
from math import cos, dist, pi, sin
from types import SimpleNamespace

from .check_document import read_regions
from .curved_display import components
from .display import SAG
from .display_mesh import _tessellate, steps_for_sag
from .k59_measure import single
from .scope import need, read_graph
from .section_display import _measure
from .section_profile import SHARP_SIDES, tangent


def mesh(cgm, solid, feature):
    result = SimpleNamespace(body=solid, feature=feature)
    return _tessellate(cgm, result, 24, SAG, 8, rounded_section=True, wide=True, slotted=True)


def _slots(ends, edges):
    """The two half cylinders of one slot share both tangent planes.

    Looking only for pairs of matching radii confuses slots of equal width.
    Bore halves instead meet at two seams and are already accounted for.
    """
    sides = {i: [] for i in ends}
    for _, arc, pair in edges:
        if not arc:
            for i, j in (pair, pair[::-1]):
                if i in ends:
                    sides[i].append(j)
    pairs = defaultdict(list)
    for i, neighbors in sides.items():
        need(len(neighbors) == len(set(neighbors)) == 2, 'slot tangent planes')
        pairs[tuple(sorted(neighbors))].append(ends[i])
    need(pairs and len({j for pair in pairs for j in pair}) == 2*len(pairs), 'shared slot plane')
    result = []
    for group in pairs.values():
        need(len(group) == 2, 'unpaired slot ends')
        a, b = sorted(group)
        need(a[:2] != b[:2] and a[2:] == b[2:], 'slot end mismatch')
        result.append([list(a[:2]), list(b[:2]), -2*a[-1]])
    return sorted(result)


def _material(plan, bounds, *, min_steps=8):
    """Predict chordal material without using a triangle, CGM or display point."""
    def delta(radius):
        return pi/max(min_steps, steps_for_sag(radius, SAG))

    def disc(radius):
        angle = delta(radius)
        return pi*radius**2*sin(angle)/angle

    if len(plan.section) in SHARP_SIDES:
        # The bounding box fills in bevels. Integrate the actual stock
        # as oriented triangles about the origin before any cuts.
        ring = [c.xy for c in plan.section]
        area, moments = 0., [0., 0.]
        for a, b in zip(ring, ring[1:]+ring[:1]):
            signed = (a[0]*b[1]-a[1]*b[0])/2
            area += signed
            for i in range(2):
                moments[i] += signed*(a[i]+b[i])/3
    else:
        x, y, _, u, v, _ = bounds
        area = (u-x)*(v-y)
        moments = [area*(x+u)/2, area*(y+v)/2]

    def remove(size, center):
        nonlocal area
        area -= size
        for i in range(2):
            moments[i] -= size*center[i]

    for i, corner in enumerate(plan.section):
        r = corner.radius
        if r:
            # Square minus a fan of equal triangles. Its first moment
            # around either local axis is r^3/2 - r^3 (1+cos(delta))/6.
            center = tangent(plan.section, i)[3]
            remove(r*r-disc(r)/4, center)
            for k, (p, q) in enumerate(zip(corner.xy, center)):
                moments[k] -= (p-q)*r*r*(2-cos(delta(r)))/6
    for bore in plan.bores:
        remove(disc(bore.diameter/2), bore.center)
    for slot in plan.slots:
        size = slot.width*dist(slot.start, slot.end)+disc(slot.width/2)
        remove(size, [(a+b)/2 for a, b in zip(slot.start, slot.end)])
    need(area > 0, 'slotted display material')
    return area*plan.length, [m/area for m in moments]+[plan.length/2]


def _check(plan, report):
    from .feature_groups import MAX_THROUGH
    from .slot_spec import MAX_POLYGON_HOLES

    polygon = len(plan.section) in SHARP_SIDES and not any(c.radius for c in plan.section)
    need(1 <= len(plan.slots) <= 5 and not plan.recesses
         and (polygon or len(plan.section) == 4)
         and len(plan.bores) <= (MAX_POLYGON_HOLES if polygon else MAX_THROUGH)
         and all(h.axis == 2 and h.span is None for h in plan.bores), 'slotted display plan')
    xy = lambda point: list(map(single, point))
    expected = sorted([*sorted((xy(s.start), xy(s.end))), single(s.width)] for s in plan.slots)
    need(report['slots'] == expected, 'display slot location or width')
    need(report['bores'] == sorted([*xy(h.center), single(h.diameter)] for h in plan.bores),
         'display bore location or diameter')
    rounds = sorted([*xy(tangent(plan.section, i)[3]), single(c.radius)]
                    for i, c in enumerate(plan.section) if c.radius)
    sharp = sorted(xy(c.xy) for c in plan.section if not c.radius)
    need(report['signed_quarters'] == rounds and report.get('sharp_corners', []) == sharp,
         'display stock corners')
    xs, ys = zip(*(c.xy for c in plan.section))
    bounds = min(xs), min(ys), 0., max(xs), max(ys), plan.length
    need(report['bounds_mm'] == list(map(single, bounds)), 'slotted display bounds')
    volume, centroid = _material(plan, bounds)
    need(abs(volume-report['volume_mm3']) <= max(.0001, volume*2e-6)
         and dist(centroid, report['centroid_mm']) <= .0001, 'slotted display material')
    return dict(report, predicted_volume_mm3=volume, predicted_centroid_mm=centroid)


def verify(raw, plan):
    """Read the embedded display and reject stale graphics even after equal-volume edits."""
    regions = read_regions(raw)
    need(len(regions) == 40, 'missing slotted display')
    scopes, _, _ = read_graph(regions[23].payload)
    visible = [s for s in scopes.values() if s.flag]
    need(visible, 'missing result scope')
    final = visible[-1]
    data = regions[36].payload
    report = _measure(data, final.body, final.feature, slotted=True)
    nested = read_regions(data)
    _, scene, reps = components(mesh(regions[20].payload, final.body, final.feature),
                                section=True, slotted=True)
    need((scene, reps) == (nested[12].payload, nested[13].payload), 'stale slotted display')
    return _check(plan, report)
