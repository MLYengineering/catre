"""H-181. Experimental R21 CGMGeom for a rounded or polygonal Pad and through bores.

The local frame is the same one as machining.Plan.local(). The stream is
for offline comparison. It has no CATPrtCont or feature history binding.
"""
from math import hypot, isfinite, pi
from struct import pack

from . import cgm_pad as pad, k1, mixed_geometry, section_profile, section_solid, section_wire
from .construct import Block
from .machining import Plan
from .pocket import Pair, Plate
from .product import Identity
from .results import cgm_stream
from .scope import need
from .through63 import Through


def _wires(slot_stock, rounded_stock):
    if rounded_stock:
        return mixed_geometry._ROUNDED_WIRES
    return mixed_geometry._SLOT_WIRES if slot_stock else mixed_geometry._WIRES


def _stock(plan, *, signed=False, polygon=False, slot_stock=False, rounded_stock=False):
    need(not slot_stock or polygon, 'extended drilling requires a convex polygon')
    wires = _wires(slot_stock, rounded_stock)
    need(not rounded_stock or not polygon, 'extended drilling requires rounded stock')
    limit = 'thirteen' if rounded_stock else 'eleven' if slot_stock else 'seven'
    need(isinstance(plan, Plan) and not plan.recesses and not plan.slots
         and len(plan.bores) <= len(wires), f'expected a Pad with up to {limit} bores only')
    counts = section_profile.SHARP_SIDES if polygon else (4, 6, 8) if signed and not rounded_stock else (4,)
    need(isinstance(plan.section, tuple) and len(plan.section) in counts and
         all(isinstance(c, section_profile.Corner) and len(c.xy) == 2 and
             all(type(t) in (float, int) and isfinite(t) for t in (*c.xy, c.radius))
             and (c.radius == 0 if polygon else c.radius > .01) for c in plan.section),
         'expected sharp convex polygon' if polygon else 'expected rounded corners')
    points = [c.xy for c in plan.section]
    xs, ys = zip(*points)
    need(min(xs) == -max(xs) and min(ys) == -max(ys) and len(set(points)) == len(points),
         'expected centered stock bounds')
    block = Block(2*max(xs), 2*max(ys), plan.length)
    if polygon:
        section_wire.polygon_lines(points)
        return block
    need(len(points) == 4 or len(plan.bores) <= 4, 'expected at most four bores on a stepped Pad')
    # Do not let an excessive setback reverse a side. Check each local
    # tangent and the winding before writing a byte.
    area = 0.
    for i, corner in enumerate(plan.section):
        a, b = corner.xy
        nxt = plan.section[(i+1) % len(plan.section)]
        c, d = nxt.xy
        area += a*d-b*c
        need((a == c) != (b == d) and hypot(a-c, b-d) > corner.radius+nxt.radius+.001,
             'unsupported winding or overlapping rounds')
    need(area > 0, 'unsupported winding')
    return block


def _tools(plan, block, edges):
    cutters = []
    for bore in plan.bores:
        need(bore.axis == 2 and bore.span is None and len(bore.center) == 2,
             'only axial through Holes are supported')
        x, y = bore.center
        through = Through(x, y, bore.diameter)
        through.section().packets()
        cut = Plate(block, bore.diameter/2, None, x, y)
        for previous in cutters:
            Pair((previous, cut))
        cutters.append(cut)
    section_solid.check_clearance([s.start for s in edges],
                                  [(*s.center, s.radius) if s.center else None for s in edges],
                                  [(*b.center, b.diameter) for b in plan.bores])
    return cutters


def _wall(j, i, edges, height):
    """Unroll an outer side onto a plane or a single cylinder quadrant."""
    surface = f'wall{i}'
    edge = edges[i]
    arc = edge.center is not None
    z = height/2
    if arc:
        lo, hi = edge.lo, edge.hi
        # A quarter cylinder has a bounded chart and an extra double.
        # Keep the axial coordinate centered, as on the through cutters.
        j.add(surface, 0x28, data=pack('<3dB7dBd', *edge.center, z, 0x2e, 1., 1.,
                                     edge.radius, lo, hi, -z, z, 3, (lo+hi)/2-pi*edge.radius))
    else:
        lo, hi = 0., edge.hi-edge.lo
        dx, dy = edge.direction
        # H-206 plane mask. Bits 0..5 omit zero components of U then V.
        # Oblique sides need both XY components of U and just Vz.
        if dx and dy:
            data = pack('<3dB7d', *edge.start, z, 0x5c, dx, dy, 1., lo, hi, -z, z)
        else:
            data = pack('<3dB6d', *edge.start, z, 0x5e if dx else 0x5d, dx or dy, 1., lo, hi, -z, z)
        j.add(surface, 0x27, data=data)
    for name, u in (('left', lo), ('right', hi)):
        j.add(f'{name}{i}', 0x18, [surface], pack('<H3d', 1, u, -z, z))
    for name, level in (('low', -z), ('high', z)):
        j.add(f'{name}{i}', 0x18, [surface], pack('<H3d', 2, level, lo, hi))
    # Every vertical edge joins two walls. Its directed z interval is
    # identical on the two charts, including the wrap back to edge 0.
    previous, nxt = (i-1) % len(edges), (i+1) % len(edges)
    # Left/right refer to increasing chart U. At a re-entrant turn
    # the entering seam is on the right, and the exit is on the left.
    last = 'left' if edges[previous].reverse else 'right'
    first = 'right' if edge.reverse else 'left'
    vertical = [f'{last}{previous}', f'{first}{i}']
    left, right = edge.oriented(i, nxt)
    j.add(f'vertical{i}', 0x24, vertical, pack('<BH5d', 11, 1, -pad.LIMIT, pad.LIMIT,
                                              0., -z, z), counted=True)
    j.add(f'z{i}', 0x5e, [f'bv{i}', f'tv{i}', f'bz{i}', f'tz{i}'], b'!')
    section_wire.curve(j, f'topc{i}', 'top', edge)
    for side, cap, wall, level in (('b', f'skc{i}', f'low{i}', -z),
                                   ('t', f'topc{i}', f'high{i}', z)):
        mapping = f'{side}map{i}'
        if arc:
            # Arc length on the two cap circles equals unrolled wall U.
            refs = [wall, cap]
            relation = pack('<BH6d', 10, 1, lo, hi, 0., lo, hi, edge.radius*2**-50)
        else:
            # The wall starts at zero. The plane curve starts at a signed
            # coordinate that can change asymmetrically with either radius.
            a, b, limit = edge.lo, edge.hi, pad.LIMIT
            refs = [cap, wall]
            relation = pack('<BH9d', 11, 3, -limit, limit+a, 0., -limit-a, limit, 1., a, a, b)
        j.add(mapping, 0x24, refs, relation, counted=True)
        for name, value in zip(('start', 'end'), edge.oriented(edge.lo, edge.hi)):
            pad.incidence(j, f'{side}{name}{i}', mapping, cap, value)
        pad.incidence(j, f'{side}z{i}', f'vertical{i}', vertical[0], level)
        j.add(f'{side}point{i}', 5, [f'{side}end{previous}', f'{side}start{i}', f'{side}z{i}'],
              counted=True)
        j.add(f'{side}v{i}', 0x5d, [f'{side}point{i}'], b'\0')
        incidences = edge.oriented(f'{side}start{i}', f'{side}end{i}')
        j.add(f'{side}e{i}', 0x5e, [f'{side}v{left}', f'{side}v{right}', *incidences], b'!')
    pad.loop(j, f'side{i}', surface, [(f'left{i}', f'z{left}'), (f'low{i}', f'be{i}'),
                                     (f'right{i}', f'z{right}'), (f'high{i}', f'te{i}')], side=True)
    j.add(f'outer{i}', 0x5f, [surface, f'side{i}'], b'\1\0', counted=True)


def journal(plan, *, slot_stock=False, rounded_stock=False):
    """Retain the result of each cut. Allow 11 Holes for slotted polygon stock or 13 for a rounded rectangle."""
    polygon = (isinstance(plan, Plan) and isinstance(plan.section, tuple)
               and len(plan.section) in section_profile.SHARP_SIDES
               and all(isinstance(c, section_profile.Corner) and c.radius == 0 for c in plan.section))
    block = _stock(plan, signed=True, polygon=polygon, slot_stock=slot_stock, rounded_stock=rounded_stock)
    wires = _wires(slot_stock, rounded_stock)
    j = pad.base_journal()
    edges = section_wire.add_wire(j, section_profile.indexed_ring(plan.section))
    cutters = _tools(plan, block, edges)
    n = len(edges)
    pad.body(j, 'pad', 'domain', step=10)
    j.add('domain', 0x65, ['region'], pack('<IH', 1, 3), counted=True, step=14)
    j.add('region', 0x60, ['shell'], counted=True)
    perimeter = [f'outer{i}' for i in range(n)]
    reverse = {perimeter[i] for i, edge in enumerate(edges) if edge.reverse}
    signs = 1 | (1 << (4+n)) | sum(1 << (4+i) for i in range(n) if perimeter[i] in reverse)
    j.add('shell', 0x61, [*perimeter, 'face4', 'face5'],
          signs.to_bytes((n+13)//8, 'little')+b'\xff\xff', counted=True)
    j.add('top', 0x27, data=pack('<3dB2d', 0., 0., block.height, 0xee, 1., 1.))
    for i in range(n):
        _wall(j, i, edges, block.height)
    senses = sum((2 if edge.reverse else 7) << (3*i) for i, edge in enumerate(edges))
    flags = bytes((128+n, 0x41))+senses.to_bytes((3*n+7)//8, 'little')+bytes(2)
    for side, cap, plane, curves in (('b', '4', 'supportplane', 'skc'), ('t', '5', 'top', 'topc')):
        refs = [name for i in range(n) for name in (f'{curves}{i}', f'{side}e{i}')]
        j.add('loop'+cap, 0x62, [*refs, plane], flags, counted=True)
        j.add('face'+cap, 0x5f, [plane, 'loop'+cap], b'\1\0', counted=True)
    pad.body(j, 'base_result' if cutters else 'solid', 'domain',
             bbox=pad.bounds(block.width/2, block.depth/2, block.height, .1))
    holes, caps, inherited = {'b': [], 't': []}, {'b': 'face4', 't': 'face5'}, []
    sections = {}
    max_faces = n+2+2*len(cutters)
    for i, tool in enumerate(cutters):
        prefix = mixed_geometry._prefix(i+1)
        section = Through(tool.x, tool.y, tool.radius*2).section()
        sections[prefix+'circle'] = (section, wires[i], True)
        k1.append_cut(j, tool, prefix, holes, caps, inherited, i+1 == len(cutters),
                      perimeter=perimeter, reverse_perimeter=reverse, max_faces=max_faces)
    return mixed_geometry._with_sections(j, sections)


def build(plan, *, rounded_stock=False):
    """Return a deterministic standalone CGM stream and two local allocation tags."""
    j = journal(plan, rounded_stock=rounded_stock)
    identity = Identity(1600000000, 181)
    return cgm_stream(j, identity.epoch, identity.uid(0x100)), j.ids['solid'], j.ids['sketch']
