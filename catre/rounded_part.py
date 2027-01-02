"""Opt-in R21 Pad with four tangent corners and one to thirteen positioned through Holes.

A CATPart carries its own local geometry. No STEP file or dimension sidecar is
needed to inspect or edit. The writer regenerates the tangent transitions.
CATIA solver behavior remains untested.
"""
from dataclasses import replace
from functools import partial
from hashlib import sha256
from math import copysign
from secrets import randbelow
from struct import error as StructError, unpack
from time import time

from . import body_modes, cgm_check, display, q2, radius, rounded_check, rounded_history
from . import rounded_spec, section_cgm, section_display, section_ids, section_result, section_wire, structure_check
from .check_document import read_regions
from .document import project
from .feature_groups import MAX_THROUGH
from .k59_measure import single
from .lineage import confirmed
from .machining import Plan
from .mounting_io import MAX_BYTES
from .product import Identity
from .scope import need
from .section_profile import Corner
from .spec_stream import parse


def _render(plan, identity, *, tangencies=False, constrain_outline=False):
    block = section_cgm._stock(plan, rounded_stock=True)
    allocation = section_ids.allocate(len(plan.bores))
    journal = section_cgm.journal(plan, rounded_stock=True)
    entries = project(identity, 'M5_11.CATPart', block, check=parse,
                      make=partial(rounded_spec.compose, plan=plan, tangencies=tangencies or constrain_outline,
                                   constrain_outline=constrain_outline, allocation=allocation),
                      product_id=identity.line_id+allocation.product)
    raw = q2.pack_result(identity, entries, journal, mode_builder=body_modes.modes,
                         graph_builder=lambda cg, spec, a: rounded_history.history(cg, spec, a, journal))
    return display.with_display(raw, variant='rounded')


def dimensions(plan, *, constrain_outline=False):
    """Use the neutral plan's stable radius and bore names, plus signed-side offsets."""
    values = {'pad.height': plan.length, **plan.drivers()}
    if constrain_outline:
        stock = section_cgm._stock(plan, rounded_stock=True)
        values.update({'pad.width': stock.width, 'pad.length': stock.depth})
    for i, bore in enumerate(plan.bores, 1):
        for axis, value in zip('xy', bore.center, strict=True):
            if value:
                values[f'bore{i}.offset_{axis}'] = abs(value)
    return values


def _with_values(plan, values):
    """Preserve quadrant and bore order. All dimensions change together."""
    ordered = sorted(plan.section, key=lambda c: c.xy)
    corners = {c.xy: values[f'round{i}.radius'] for i, c in enumerate(ordered, 1)}
    section = tuple(replace(c, radius=corners[c.xy]) for c in plan.section)
    constrained = 'pad.width' in values
    if constrained:
        # The offline plan stays centered. Each span change also updates
        # the corresponding origin distance in the generated sketch.
        half = values['pad.width']/2, values['pad.length']/2
        section = tuple(replace(c, xy=tuple(copysign(v, s) for v, s in zip(half, c.xy)))
                        for c in section)
    bores = []
    for i, b in enumerate(plan.bores, 1):
        center = tuple(copysign(values.get(f'bore{i}.offset_{a}', 0.), v)
                       for a, v in zip('xy', b.center, strict=True))
        bores.append(replace(b, center=center, diameter=values[f'bore{i}.diameter']))
    result = replace(plan, length=values['pad.height'], section=section, bores=tuple(bores))
    need(dimensions(result, constrain_outline=constrained) == values, 'changed dimension binding')
    return result


def matches(stream):
    """Dispatch only. A complete read and byte-exact replay must follow."""
    return (sum(row.kind == '2DCircle' for row in stream.rows) == 4 and
            'Hole' in stream.kinds and 'Pocket' not in stream.kinds and 'Radius' in stream.words)


def _read(raw, regions):
    spec, cgm, graph = (regions[i].payload for i in (16, 20, 23))
    need(len(regions) == 40 and regions[30].payload == body_modes.modes(spec), 'missing display or mode mismatch')
    plan, body, stages, sketch = section_result._read_stages(cgm)
    history = rounded_history.verify(cgm, spec, graph)
    need(history['sketch_body'] == sketch and history['result_bodies'] == stages, 'result binding')
    wire = section_wire.read_wire(cgm_check.objects(cgm), sketch)
    profile = rounded_check.check(raw, plan, wire)
    lengths = radius.observations(spec)
    need(len(lengths) == 4 and all(r['matches'] and r['stored'] == r['radius'] for r in lengths),
         'stale corner radius')
    chain = confirmed(spec, graph)
    mesh = section_display._measure(regions[36].payload, stages[-1], chain[-1].result)
    need(all(mesh[k] == body[k] for k in ('vertices', 'edges', 'faces')), 'display topology')
    if len(plan.bores) > 4:
        bores = sorted(list(map(single, (*b.center, b.diameter))) for b in plan.bores)
        need(mesh['bores'] == bores, 'stale long-series display geometry')
    if len(plan.bores) > MAX_THROUGH:
        section_display.check_material(plan, mesh)
    structure = structure_check.check(raw)
    need(structure['operations'] == [c.kind for c in chain], 'feature order')
    editable = dimensions(plan, constrain_outline='outline_constraints' in profile)
    return plan, dict(operations=structure['operations'], editable_mm=editable, profile=profile,
                      history=history, topology={k:body[k] for k in ('vertices', 'edges', 'faces')},
                      display=mesh, structure=structure, sha256=sha256(raw).hexdigest(),
                      native_edit_verified=False, tangent_constraint_verified=bool(profile.get('tangent_pairs')))


def inspect(raw):
    """Recover a canonical file from its own geometry. Reject a mixed or unknown archive."""
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected small generated part')
    try:
        regions = read_regions(raw)
        host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
        need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
        identity = Identity(epoch, nonce)
        plan, report = _read(raw, regions)
        need(_render(plan, identity, tangencies=report['tangent_constraint_verified'],
                     constrain_outline='outline_constraints' in report['profile']) == raw,
             'stale display or noncanonical document')
        return plan, report
    except (StructError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError,
            RecursionError, AssertionError, StopIteration) as exc:
        raise ValueError('unsupported rounded plate') from exc


def build(plan, *, identity=None, tangencies=False, constrain_outline=False):
    """Compile a local Pad. Constraining the outline includes all eight tangencies."""
    need(type(tangencies) is bool, 'expected a boolean tangency option')
    need(type(constrain_outline) is bool, 'expected a boolean outline option')
    tangencies = tangencies or constrain_outline
    uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440))
    need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce)
         and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)), 'document identity')
    # STEP may present either end of the prism first. Reverse traversal
    # only, keeping every radius attached to its own virtual corner.
    need(isinstance(plan, Plan) and isinstance(plan.section, tuple) and len(plan.section) == 4
         and all(isinstance(c, Corner) and isinstance(c.xy, tuple) and len(c.xy) == 2
                 and all(type(v) in (float, int) for v in c.xy) for c in plan.section),
         'expected four rounded corners')
    # A rotated input can supply -0.0 on an axis. The coincidence
    # constraint and the replayed position both use positive zero.
    plan = replace(plan, bores=tuple(replace(b, center=tuple(0. if x == 0 else x for x in b.center))
                                     for b in plan.bores))
    corners = plan.section
    area = sum(a.xy[0]*b.xy[1]-a.xy[1]*b.xy[0]
               for a, b in zip(corners, corners[1:]+corners[:1]))
    if area < 0:
        plan = replace(plan, section=corners[::-1])
    raw = _render(plan, uid, tangencies=tangencies, constrain_outline=constrain_outline)
    recovered, report = inspect(raw)
    need(report['tangent_constraint_verified'] == tangencies, 'tangency coverage changed')
    need(('outline_constraints' in report['profile']) == constrain_outline, 'outline coverage changed')
    need(dimensions(plan) == dimensions(recovered) and plan.bores == recovered.bores
         and sorted(plan.section, key=lambda c:c.xy) == sorted(recovered.section, key=lambda c:c.xy),
         'round trip changed the design')
    return raw, report
