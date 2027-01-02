"""M5.14. A local Pad, optional through Holes and independent straight slots."""
from dataclasses import replace
from functools import partial
from hashlib import sha256
from secrets import randbelow
from struct import error as StructError, unpack
from time import time

from . import body_modes, display, machining, q2, slot_cgm, slot_display, slot_history
from . import feature_groups, section_ids, section_profile, section_wire, slot_reference, slot_spec, structure_check
from .check_document import read_regions
from .construct import Block
from .document import project
from .mounting_io import MAX_BYTES
from .product import Identity
from .scope import need
from .section_result import _LOCAL
from .spec_stream import parse


def _local(plan):
    need(isinstance(plan, machining.Plan) and type(plan.section) is tuple
         and all(isinstance(c, section_profile.Corner) for c in plan.section)
         and type(plan.bores) is tuple and all(isinstance(b, machining.Bore) for b in plan.bores)
         and type(plan.slots) is tuple and all(isinstance(s, machining.Slot) for s in plan.slots)
         and not plan.recesses and 1 <= len(plan.slots) <= 5, 'expected through slots')
    polygon = len(plan.section) in section_profile.SHARP_SIDES
    limit = slot_spec.MAX_POLYGON_HOLES if polygon else feature_groups.MAX_THROUGH
    need((len(plan.section) == 4 or polygon and all(c.radius == 0 for c in plan.section))
         and len(plan.bores) <= limit, 'unsupported slotted stock or Hole count')
    if polygon:
        # A reflected STEP axis can put -0.0 on a centreline. Use the
        # same zero as the coordinate read back from a sketch.
        def point(pair):
            return tuple(0. if v == 0 else v for v in section_wire._xy(pair))

        plan = replace(plan, section=tuple(replace(c, xy=point(c.xy)) for c in plan.section),
                       bores=tuple(replace(b, center=point(b.center)) for b in plan.bores),
                       slots=tuple(replace(s, start=point(s.start), end=point(s.end)) for s in plan.slots))
    # STEP may traverse the outer wire from either side. Keep the radius
    # attached to its own vertex while normalizing winding and start.
    corners = plan.section
    if sum(a.xy[0]*b.xy[1]-a.xy[1]*b.xy[0] for a, b in zip(corners, corners[1:]+corners[:1])) < 0:
        corners = corners[::-1]
    first = min(range(len(corners)), key=lambda i: corners[i].xy)
    return replace(plan, section=corners[first:]+corners[:first], pose=_LOCAL)


def _render(plan, identity):
    journal = slot_cgm.journal(plan)
    xs, ys = zip(*(c.xy for c in plan.section))
    block = Block(2*max(xs), 2*max(ys), plan.length)
    allocation = section_ids.allocate(len(plan.bores), len(plan.slots),
                                      polygon=len(plan.section) in section_profile.SHARP_SIDES)
    entries = project(identity, 'Section.CATPart', block, check=parse,
                      make=partial(slot_spec.compose, plan=plan), product_id=identity.line_id+allocation.product)
    raw = q2.pack_result(identity, entries, journal, mode_builder=body_modes.modes,
                         graph_builder=lambda c, s, a: slot_history.history(c, s, a, journal))
    return display.with_display(raw, variant='slotted')


def _read(raw):
    regions = read_regions(raw)
    need(len(regions) == 40, 'missing document streams')
    host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
    need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
    identity = Identity(epoch, nonce, line_id=5120)
    spec, cgm, graph = (regions[i].payload for i in (16, 20, 23))
    plan = slot_spec.read_plan(spec)
    need(regions[30].payload == body_modes.modes(spec), 'mode mismatch')
    history = slot_history.verify(cgm, spec, graph, plan)
    structure = structure_check.check(raw, slotted=True)
    need(structure['operations'] == history['operations'], 'history and body disagree')
    mesh = slot_display.verify(raw, plan)
    need(mesh['faces'] == history['face_counts'][-1], 'display face count')
    need(_render(plan, identity) == raw, 'noncanonical slotted document')
    stages, stored = slot_reference.compare_stages(cgm, plan, history['result_bodies'])
    report = dict(sha256=sha256(raw).hexdigest(), bytes=len(raw), release='V5R21',
                  native_edit_verified=False, operations=history['operations'], history=history,
                  editable_mm=plan.drivers(), display=mesh, stages=stages, structure=structure)
    return plan, report, stored


def _inspect(raw):
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected a small generated part')
    try:
        return _read(raw)
    except ImportError as exc:
        raise ValueError('slotted plates require SciPy and cadquery-ocp') from exc
    except (StructError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError, RuntimeError,
            RecursionError, AssertionError, StopIteration) as exc:
        raise ValueError('unsupported slotted plate') from exc


def inspect(raw):
    """Recover the plan from specification and require agreement with every saved stage."""
    plan, report, _ = _inspect(raw)
    return plan, report


def _build(plan, identity=None):
    plan = _local(plan)
    uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440), line_id=5120)
    need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce, line_id=5120)
         and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)), 'document identity')
    raw = _render(plan, uid)
    recovered, report, stored = _inspect(raw)
    need(recovered == plan, 'changed stock, slot or drilling')
    return raw, report, stored


def build(plan, *, identity=None):
    raw, report, _ = _build(plan, identity)
    return raw, report
