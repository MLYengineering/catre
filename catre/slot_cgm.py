"""H-238, H-242. Through slot Pockets on a rectangle, rounded plate or convex polygon."""
from dataclasses import replace
from math import atan2, cos, dist, hypot, isfinite, pi, sin, tau
from struct import pack

from . import cgm_pad as pad, mixed_geometry, section_cgm, section_wire as wire
from .cgm_check import decode_targets, payload
from .construct import Block
from .machining import Bore, Plan, Slot
from .scope import need, unpack
from .section_profile import Corner, SHARP_SIDES

_TOL = 1e-8


def edges(slot):
    """Walk CCW from the tangent on the right of start -> end."""
    need(isinstance(slot, Slot) and type(slot.width) in (float, int)
         and .01 < slot.width <= 1e6, 'invalid slot width')
    a, b = wire._xy(slot.start), wire._xy(slot.end)
    length = dist(a, b)
    need(length > .001, 'short slot axis')
    dx, dy = ((q-p)/length for p, q in zip(a, b))
    radius = slot.width/2
    parts = []
    for (x, y), (u, v) in ((a, b), (b, a)):
        start = x+dy*radius, y-dx*radius
        end = u+dy*radius, v-dx*radius
        parts.append(wire.Segment(start, end, 0., length, (dx, dy))
                     if dx and dy else wire._line(start, end))
        lo = (atan2(-dx, dy) % tau)*radius
        parts.append(wire.Segment(end, (u-dy*radius, v+dx*radius), lo, lo+pi*radius,
                                  center=(u, v), radius=radius))
        dx, dy = -dx, -dy
    return parts


def _bounds(parts):
    # The tangent endpoints alone miss each semicircle's outermost point.
    xs, ys = zip(parts[1].center, parts[3].center)
    r = parts[1].radius
    return pack('<6f', min(xs)-r-.001, max(xs)+r+.001,
                min(ys)-r-.001, max(ys)+r+.001, -.001, .001)


def half_cylinder(book, surface):
    """Read an increasing semicircular wall, possibly across the +X seam."""
    data = payload(book, surface, 40)
    x, y, z, axis, su, sv, r, a, b, low, high, flag, phase = unpack(data, 0, '3dB7dBd')
    need(len(data) == 90 and (axis, su, sv, flag) == (46, 1, 1, 3)
         and all(map(isfinite, (x, y, z, r, a, b, low, high, phase)))
         and r > 0 and 0 <= a < tau*r and abs((b-a)/r-pi) < _TOL and low == -high < 0
         and abs(phase-((a+b)/2-pi*r)) < _TOL, 'half cylinder chart')
    return x, y, z, r, low, high, a, b


def read_edges(book, sketch_tag):
    """Follow a four-edge sketch from its body tag, independently of slot dimensions."""
    bbox, trims, reversed_edges = wire.read_trims(book, sketch_tag, {4})
    need(not reversed_edges, 'reversed slot edge')
    parts = []
    for i, (chart, lo, hi) in enumerate(trims):
        (surface,), data = decode_targets(chart, payload(book, chart, 0x19 if i % 2 else 0x18), 1)
        if i == 0:
            plane = surface
            need(payload(book, plane, 0x27) == pack('<3dB2d', 0., 0., 0., 0xee, 1., 1.),
                 'slot requires unit XY')
        need(surface == plane, 'slot plane mismatch')
        if i % 2 == 0:
            parts.append(wire._read_edge(book, chart, plane, lo, hi, False, polygon=True))
            continue
        x, y, r, a, b, sense, phase = unpack(data, 0, '5dBd')
        need(len(data) == 49 and (a, b) == (lo, hi) and sense == 1 and
             .005 < r <= 5e5 and 0 <= a < tau*r and abs((b-a)/r-pi) < _TOL
             and abs(phase-((a+b)/2-pi*r)) < _TOL, 'slot semicircle chart')
        center = wire._xy((x, y))
        start, end = [(x+r*cos(t/r), y+r*sin(t/r)) for t in (a, b)]
        parts.append(wire.Segment(start, end, a, b, center=center, radius=r))
    need(parts[1].radius == parts[3].radius and dist(parts[1].center, parts[3].center) > .001,
         'unequal or collapsed slot')
    for i, arc in ((1, parts[1]), (3, parts[3])):
        for line, p, q in ((parts[i-1], parts[i-1].end, arc.start),
                           (parts[(i+1) % 4], parts[(i+1) % 4].start, arc.end)):
            dx, dy = line.direction
            radial = arc.center[0]+dy*arc.radius, arc.center[1]-dx*arc.radius
            need(dist(p, q) < _TOL and dist(q, radial) < _TOL, 'broken slot tangency')
    need(bbox == pack('<IB', 1, 1)+_bounds(parts)+b'\xff\xff', 'slot wire bounds')
    return parts


def _append_tool(j, prefix, parts, height):
    tool = pad.Journal()
    pad.support(tool, 'support', 0xee, step=34)
    wire.write_wire(tool, parts, _bounds(parts))
    pad.body(tool, 'pad', 'domain', step=10)
    tool.add('domain', 0x65, ['region'], pack('<IH', 1, 3), counted=True, step=14)
    tool.add('region', 0x60, ['shell'], counted=True)
    tool.add('shell', 0x61, [f'face{i}' for i in range(6)], b'\1\1\xff\xff', counted=True)
    for i in range(4):
        section_cgm._wall(tool, i, parts, height)
    for side, cap, plane, curves in (('b', '4', 'supportplane', 'skc'), ('t', '5', 'top', 'topc')):
        pairs = [(f'{curves}{i}', f'{side}e{i}') for i in range(4)]
        pad.loop(tool, 'loop'+cap, plane, pairs)
        tool.add('face'+cap, 0x5f, [plane, 'loop'+cap], b'\1\0', counted=True)
        # Reuse the same chart and edge on the result cap, walking the inner rim clockwise.
        senses = sum(2 << (3*i) for i in range(4))
        tool.add(side+'inner', 0x62, [v for pair in reversed(pairs) for v in pair]+[plane],
                 pack('<BBI', 132, 0x50, senses), counted=True)

    # Keep each sketch's own support body but share both stock cap planes
    # with the tool and the cut. Wall ids follow the Pocket history order.
    previous = 0
    for row in tool.items:
        shared = row.name.startswith('skc') or row.name in ('face4', 'loop4', 'binner')
        refs = [t if t == 'top' or (shared and t == 'supportplane') else prefix+t for t in row.refs]
        name = row.name.replace('outer', 'face', 1)
        j.add(prefix+name, row.kind, refs, row.data, counted=row.counted,
              flags=row.flags, step=row.tag-previous)
        previous = row.tag


def _result(j, prefix, block, perimeter, openings, walls, last):
    for side, cap, plane in (('b', '4', 'supportplane'), ('t', '5', 'top')):
        openings[side].insert(0, prefix+side+'inner')
        j.add(prefix+side+'trim', 0x5f, [plane, 'loop'+cap, *openings[side]], b'\1\0', counted=True)
    new = [prefix+f'face{i}' for i in range(4)]
    faces = [new[0], prefix+'ttrim', new[1], *perimeter, prefix+'btrim', *new[2:], *walls]
    walls.extend(new)
    reverse = set(walls) | {prefix+'btrim'}
    signs = 1 | sum(1 << (i+4) for i, face in enumerate(faces) if face in reverse)
    j.add(prefix+'result_shell', 0x61, faces,
          signs.to_bytes((len(faces)+11)//8, 'little')+b'\xff\xff', counted=True)
    j.add(prefix+'result_region', 0x60, [prefix+'result_shell'], counted=True)
    j.add(prefix+'result_domain', 0x65, [prefix+'result_region'], pack('<IH', 1, 3), counted=True)
    pad.body(j, 'solid' if last else prefix+'result', prefix+'result_domain',
             bbox=pad.bounds(block.width/2, block.depth/2, block.height, .1))


def _base(plan):
    """Build the complete stock and through drillings before any slots."""
    from .through63 import Through

    need(isinstance(plan, Plan) and not plan.recesses and isinstance(plan.slots, tuple) and
         1 <= len(plan.slots) <= 5 and isinstance(plan.section, tuple) and
         len(plan.section) in (4, *SHARP_SIDES) and
         all(isinstance(c, Corner) and type(c.radius) in (float, int) for c in plan.section),
         'expected slotted rectangular or polygon stock')
    polygon = len(plan.section) in SHARP_SIDES
    wires = mixed_geometry._SLOT_WIRES if polygon else mixed_geometry._WIRES
    need(isinstance(plan.bores, tuple) and len(plan.bores) <= len(wires) and
         all(isinstance(b, Bore) and b.axis == 2 and b.span is None for b in plan.bores),
         'expected axial through Holes within the stock limit')
    for bore in plan.bores:
        wire._xy(bore.center)
    points = [wire._xy(c.xy) for c in plan.section]
    xs, ys = zip(*points)
    block = Block(2*max(xs), 2*max(ys), plan.length)
    if not polygon:
        expected = block.edges()
        need(all(pair in expected for pair in zip(points, points[1:]+points[:1])),
             'expected centered counterclockwise rectangle')
    if not polygon and all(c.radius == 0 for c in plan.section):
        bores = [Through(*b.center, b.diameter) for b in plan.bores]
        j = mixed_geometry.journal(block, *bores) if bores else pad.pad_journal(block)
        perimeter = [f'face{i}' for i in range(4)]
    else:
        j = section_cgm.journal(replace(plan, slots=()), slot_stock=polygon)
        perimeter = [f'outer{i}' for i in range(len(points) if polygon else 8)]
    n = len(plan.bores)
    previous = mixed_geometry._prefix(n)+'result' if n else 'base_result'
    need(j.items[-1].name == 'solid', 'expected terminal stock result')
    j.ids[previous] = j.ids.pop('solid')
    j.items[-1] = replace(j.items[-1], name=previous)
    return j, block, perimeter


def _distance(slot, point):
    """Distance to the finite center segment, including both endpoints."""
    (x, y), (u, v) = slot.start, slot.end
    dx, dy = u-x, v-y
    t = ((point[0]-x)*dx+(point[1]-y)*dy)/(dx*dx+dy*dy)
    t = min(1., max(0., t))
    return dist(point, (x+t*dx, y+t*dy))


def _crosses(slot, other):
    (x, y), (u, v) = slot.start, slot.end
    sides = [(u-x)*(b-y)-(v-y)*(a-x) for a, b in (other.start, other.end)]
    return min(sides) < 0 < max(sides)


def _clearance(plan, i):
    slot = plan.slots[i]
    r = slot.width/2
    # The slot is the convex hull of its two end discs. Check each against
    # the stock half-planes and each exposed corner quadrant.
    for x, y in (slot.start, slot.end):
        for k, corner in enumerate(plan.section):
            a, b = corner.xy
            if len(plan.section) in SHARP_SIDES:
                # The stock was verified strictly convex and CCW in section_cgm.
                u, v = plan.section[(k+1) % len(plan.section)].xy
                gap = (u-a)*(y-b)-(v-b)*(x-a)
                need(gap > hypot(u-a, v-b)*(r+.001), 'slot reaches polygon side')
                continue
            dx = (x if a > 0 else -x)-abs(a)+corner.radius
            dy = (y if b > 0 else -y)-abs(b)+corner.radius
            d = hypot(max(dx, 0), max(dy, 0))+min(0, max(dx, dy))
            need(d+r+.001 < corner.radius, 'slot breaks stock perimeter')
    for bore in plan.bores:
        need(_distance(slot, bore.center) > r+bore.diameter/2+.002, 'slot intersects Hole')
    for other in plan.slots[:i]:
        need(not (_crosses(slot, other) and _crosses(other, slot)), 'crossing slots')
        # For non-crossing segments a closest pair contains an endpoint.
        gap = r+other.width/2+.002
        for first, second in ((slot, other), (other, slot)):
            need(min(_distance(first, p) for p in (second.start, second.end)) > gap,
                 'overlapping slots')


def journal(plan):
    """Retain a separate sketch, tool and cut result for each through Pocket."""
    j, block, perimeter = _base(plan)
    prefixes = [mixed_geometry._prefix(i+1) for i in range(len(plan.bores))]
    walls = [p+'face'+k for p in prefixes for k in '01']
    openings = {side: [('' if p == 'cut_' else p)+side+'inner' for p in reversed(prefixes)]
                for side in 'bt'}
    for i, slot in enumerate(plan.slots):
        parts = edges(slot)
        _clearance(plan, i)
        prefix = f'slot{i+1}_'
        _append_tool(j, prefix, parts, block.height)
        _result(j, prefix, block, perimeter, openings, walls, i+1 == len(plan.slots))
    return j
