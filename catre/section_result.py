"""Reopen two standalone H-181 geometry streams in the local Pad frame.

Only the bounded, deterministic section writer is supported. A successful
round trip says nothing about feature history or CATIA's constraint solver.
"""
from dataclasses import dataclass
from math import cos, dist, sin

from . import cgm_check, section_cgm, section_display, section_solid, section_wire
from .machining import Bore, Plan
from .mixed_geometry import MAX_ROUNDED_HOLES
from .scope import need
from .section_profile import Corner


_LOCAL = ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.))


@dataclass(frozen=True)
class Readback:
    plan: Plan
    body: dict
    mesh: dict
    stages: tuple
    sketch: int


def _bodies(book):
    """Find the long closed wire and the bounded results, excluding cutter tools."""
    sketches, solids = [], []
    for tag, (kind, raw) in book.items():
        if kind != 0x5b:
            continue
        (root,), tail = cgm_check.counted(tag, raw)
        if len(tail) != 31:
            continue
        child, data = book[root]
        if child == 0x5c and len(cgm_check.counted(root, data)[0]) in section_wire.EDGE_COUNTS:
            sketches.append(tag)
        if child == 0x65:
            solids.append(tag)
    need(len(sketches) == 1 and 1 <= len(solids) <= 1+MAX_ROUNDED_HOLES, 'ambiguous section bodies')
    return sketches[0], tuple(solids)


def _corners(wire, ring):
    """Keep sharp vertices or intersect the tangents at each round."""
    need(len(wire) == len(ring['edges']), 'wire and solid edge counts disagree')
    corners = []
    polygon = all(s.center is None for s in wire)
    for i, segment in enumerate(wire):
        edge = ring['edges'][i]
        a = ring['points'][edge['start']]
        b = ring['points'][edge['end']]
        need(dist(a, segment.start) < 1e-8 and dist(b, segment.end) < 1e-8,
             'wire and solid disagree')
        if segment.center is None:
            need(edge['kind'] == 'line', 'missing straight side')
            if polygon:
                corners.append(Corner(segment.start))
        else:
            before, after = wire[i-1], wire[(i+1) % len(wire)]
            x, y = (before.end, after.start) if before.direction[0] == 0 else (after.start, before.end)
            cx, cy = segment.center
            angle = (segment.lo+segment.hi)/(2*segment.radius)
            mid = cx+segment.radius*cos(angle), cy+segment.radius*sin(angle)
            need(edge['kind'] == 'arc' and edge['radius'] == segment.radius
                 and dist(edge['via'], mid) < 1e-8, 'missing or stale arc')
            corners.append(Corner((x[0], y[1]), segment.radius))
    return tuple(corners)


def _read_stages(cgm):
    """Read each intermediate shell and infer the physical bore order by set difference."""
    book = cgm_check.objects(cgm)
    sketch, tags = _bodies(book)
    wire = section_wire.read_wire(book, sketch)
    stock = section_solid.read(cgm, tags[0])
    need(not stock['holes'], 'expected uncut Pad')
    corners = _corners(wire, stock['ring'])
    bores = []
    current = stock
    for tag in tags[1:]:
        previous = set(current['holes'])
        current = section_solid.read(cgm, tag)
        holes = set(current['holes'])
        need(current['height'] == stock['height'] and current['ring'] == stock['ring']
             and previous < holes and len(holes-previous) == 1, 'inconsistent drilling sequence')
        (x, y, d), = holes-previous
        bores.append(Bore(2, (x, y), d))
    plan = Plan(stock['height'], corners, (), tuple(bores), (), _LOCAL)
    return plan, current, tags, sketch


def _recover(cgm):
    plan, current, tags, sketch = _read_stages(cgm)
    # Refuse unknown records, stale construction geometry and different
    # administrative envelopes before offering any edit on this narrow path.
    need(section_cgm.build(plan) == (cgm, tags[-1], sketch), 'unrecognized section stream')
    return plan, current, tags, sketch


def decode(cgm: bytes, display: bytes) -> Readback:
    """Require the saved wire, all cut states and the matching nested display."""
    plan, body, tags, sketch = _recover(cgm)
    mesh = section_display.verify(cgm, tags[-1], display)
    return Readback(plan, body, mesh, tags, sketch)


def build(plan: Plan) -> tuple[bytes, bytes]:
    """Write a local CGMGeom and a nested display payload with no document binding."""
    cgm, solid, _ = section_cgm.build(plan)
    recovered, _, _, _ = _recover(cgm)
    a, b = plan.drivers(), recovered.drivers()
    need(a == b, 'driver changed on readback')
    display, _ = section_display.build(cgm, solid)
    return cgm, display


def edit(cgm: bytes, display: bytes, changes: dict) -> tuple[bytes, bytes]:
    """Regenerate from a verified pair alone. No STEP file or saved plan is consulted."""
    return build(decode(cgm, display).plan.edit(changes))
