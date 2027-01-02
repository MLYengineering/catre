"""Experimental, opt-in R21 reconstruction of a driven six- or eight-turn plate.

The H-215-transfer document supplies the design alone. Compile new built
records, history, exact shells and display together. No source STEP,
placeholder result or foreign document metadata is copied.
"""
from dataclasses import replace
from functools import partial
from hashlib import sha256
from secrets import randbelow
from struct import error as StructError, unpack
from time import time

from . import body_modes, cgm_check, display, feature_groups, history218, machining, q2, section_cgm
from . import section_display, section_ids, section_result, section_wire, signed_spec, structure_check
from .check_document import read_regions
from .document import project
from .k59_measure import single
from .lineage import confirmed
from .mounting_io import MAX_BYTES
from .product import Identity
from .scope import need
from .spec_stream import parse


def matches(stream):
    """Dispatch only. Never authorize an edit without a complete read and replay."""
    return ('Sketch_Block' in stream.words and 'Hole' in stream.kinds and
            sum(r.kind == '2DCircle' for r in stream.rows) in (6, 8))


def _render(plan, identity, *, polygon=False):
    if polygon:
        from .polygon_spec import compose
        block = section_cgm._stock(plan, polygon=True)
    else:
        compose = signed_spec.compose
        block = section_cgm._stock(plan, signed=True)
    product = section_ids.allocate(len(plan.bores), polygon=True).product if polygon else 800
    journal = section_cgm.journal(plan)
    entries = project(identity, 'Section.CATPart', block, check=parse,
                      make=partial(compose, plan=plan), product_id=identity.line_id+product)
    part = q2.pack_result(identity, entries, journal, mode_builder=body_modes.modes,
                          graph_builder=lambda cg, spec, a: history218.history(cg, spec, a, journal, polygon=polygon))
    return display.with_display(part, variant='rounded')


def _read(raw, cadmpeg=None, *, polygon=False):
    regions = read_regions(raw)
    need(len(regions) == 40, 'missing document streams')
    host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
    need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
    identity = Identity(epoch, nonce, line_id=5120)
    spec, cgm, graph = (regions[i].payload for i in (16, 20, 23))
    need(regions[30].payload == body_modes.modes(spec), 'mode mismatch')
    plan, body, stages, sketch = section_result._read_stages(cgm)
    history = history218.verify(cgm, spec, graph, polygon=polygon)
    need(history['sketch_body'] == sketch and history['result_bodies'] == stages, 'wrong result binding')
    groups, window = feature_groups.read_chain(spec)
    need(window is None and [(h.x, h.y, h.diameter) for _, h in groups] ==
         [(*b.center, b.diameter) for b in plan.bores], 'signed Hole order')
    chain = confirmed(spec, graph)
    structure = structure_check.check(raw)
    need(structure['operations'] == [c.kind for c in chain], 'feature order')
    mesh = section_display._measure(regions[36].payload, stages[-1], chain[-1].result)
    topology = {k: body[k] for k in ('vertices', 'edges', 'faces')}
    need(all(mesh[k] == v for k, v in topology.items()), 'display topology')
    wire = section_wire.read_wire(cgm_check.objects(cgm), sketch)
    quarters = sorted([*map(single, s.center), single(-s.radius if s.reverse else s.radius)]
                      for s in wire if s.center)
    bores = sorted(list(map(single, (*b.center, b.diameter))) for b in plan.bores)
    need(mesh['signed_quarters'] == quarters and mesh['bores'] == bores, 'stale section display geometry')
    if polygon:
        corners = sorted(list(map(single, c.xy)) for c in plan.section)
        need(mesh['sharp_corners'] == corners, 'stale polygon display corners')
    replay = _render(plan, identity, polygon=polygon)
    need(read_regions(replay)[36].payload == regions[36].payload, 'stale section display')
    need(replay == raw, 'noncanonical section document')
    if polygon:
        from . import polygon_part, polygon_spec
        drawn, audit = plan, polygon_spec.verify(raw, plan)
        values = polygon_part.dimensions(plan)
    else:
        from tools import transfer215
        drawn, audit = transfer215._read(raw, cadmpeg, tied=True)
        transfer215._same(drawn, plan)
        values = plan.drivers()
    from .signed_reference import compare_stages
    checks = compare_stages(raw, drawn, stages)
    return plan, dict(sha256=sha256(raw).hexdigest(), bytes=len(raw), release='V5R21',
                      native_edit_verified=False, operations=structure['operations'],
                      editable_mm=values, stages=checks, profile=audit, history=history, topology=topology,
                      display=mesh, structure=structure)


def _inspect(raw, *, cadmpeg=None, polygon=False):
    """Read the actual five layers of this bounded writer before accepting any edit."""
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected a small generated part')
    try:
        return _read(raw, cadmpeg, polygon=polygon)
    except ImportError as exc:
        raise ValueError('signed sections require SciPy and cadquery-ocp') from exc
    except (StructError, KeyError, IndexError, TypeError, AttributeError, ArithmeticError,
            RecursionError, AssertionError, StopIteration) as exc:
        raise ValueError('unsupported signed section') from exc


def inspect(raw, *, cadmpeg=None):
    return _inspect(raw, cadmpeg=cadmpeg)


def build(plan, *, identity=None, cadmpeg=None):
    """Normalize winding without changing the order of the holes or the radius bindings."""
    need(isinstance(plan, machining.Plan) and isinstance(plan.section, tuple)
         and len(plan.section) in (6, 8) and 1 <= len(plan.bores) <= 4, 'expected a notched plate')
    corners = plan.section
    if sum(a.xy[0]*b.xy[1]-a.xy[1]*b.xy[0] for a, b in zip(corners, corners[1:]+corners[:1])) < 0:
        plan = replace(plan, section=corners[::-1])
    uid = identity if identity is not None else Identity(int(time()), 4096+randbelow(61440), line_id=5120)
    need(type(uid) is Identity and uid == Identity(uid.epoch, uid.nonce, line_id=5120)
         and all(type(n) is int and 0 < n < 0xffffffff for n in (uid.epoch, uid.nonce)), 'document identity')
    raw = _render(plan, uid)
    from tools import transfer215
    recovered, report = inspect(raw, cadmpeg=cadmpeg)
    transfer215._same(plan, recovered)
    return raw, report


def from_specification(raw, *, cadmpeg=None):
    """Consume only H-215-transfer's fully driven, shared-point Studio specification."""
    need(isinstance(raw, (bytes, bytearray)) and 0 < len(raw) <= MAX_BYTES, 'expected a small specification')
    from tools import transfer215
    plan, source = transfer215._read(bytes(raw))
    result, report = build(plan, cadmpeg=cadmpeg)
    report['input_profile'] = source
    return result, report
