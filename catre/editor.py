"""Opt-in regeneration for canonical, synthetic R21 CATParts from this checkout.

Each edit builds a new document and verifies that reversing the requested
changes at the old identity restores the complete input.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
from math import copysign
from pathlib import Path
from secrets import randbelow
from struct import error as StructError, unpack
from time import time
from typing import Callable

from .check_document import read_regions
from .mounting_io import MAX_BYTES, load, publish
from .product import Identity
from .scope import need
from .spec_stream import parse


@dataclass(frozen=True)
class _Model:
    family: str
    uid: Identity
    values: dict[str, float]
    render: Callable[[dict[str, float], Identity], bytes]
    hole_slots: tuple[int, ...] = ()
    tangencies: bool = False
    constrained_outline: bool = False


def _circle(regions, stream, uid):
    from .body_modes import modes
    from .pocket import read_plate
    from tools import k59, k511, k512, k513

    spec = regions[16].payload
    part = read_plate(spec, blind=True)
    if any(r.name == 'CATPreview' for r in regions.values()):
        family, builder = ('K5.13', k513) if 'VPLine' in stream.words else ('K5.12', k512)
    elif regions[30].payload == modes(spec):
        family, builder = 'K5.11', k511
    else:
        family, builder = 'K5.9', k59
    if builder is not k59:
        uid = replace(uid, line_id=k511.LINE_ID)

    def render(d, identity):
        need(d['pocket.depth'] < part.base.height, 'blind pocket required')
        return builder.build(d['pocket.radius'], d['pocket.depth'], identity)[0]

    return _Model(family, uid, {'pocket.radius': part.radius, 'pocket.depth': part.depth}, render)


def _rectangle(raw, uid):
    from .k5 import verify_k5
    from tools import k57

    report = verify_k5(raw, require_centered_base=True)
    need(not report['through'], 'blind rectangular pocket required')
    base, cut = report['dimensions_mm'], report['cut_mm']

    def render(d, identity):
        need(d['pocket.depth'] < d['pad.height'], 'blind rectangular pocket required')
        return k57.build([*base[:2], d['pad.height']], [*cut[:2], d['pocket.depth']], identity)[0]

    return _Model('K5.7', uid, {'pad.height': base[2], 'pocket.depth': cut[2]}, render)


def _boss(raw, uid):
    from . import advanced
    from .pocket import Boss

    model = advanced.verify(raw)['model']
    need(isinstance(model, Boss), 'second Pad required')

    def render(d, identity):
        base = replace(model.base, height=d['pad.height'])
        boss = replace(model.cutter, height=d['boss.height'])
        return advanced.create(Boss(base, boss), identity)

    return _Model('K7', uid, {'pad.height': model.base.height, 'boss.height': model.cutter.height}, render)


def _mounting(raw, uid):
    from . import mounting
    from .design import Design

    design, info = mounting.inspect(raw)
    base, recess, *cuts = design.operations
    values = {}
    if 'positions' in info:
        need(len(cuts) == 1, 'single positioned Pocket required')
        family = 'K12'
        center = design.sketches[cuts[0].sketch]
        for axis in 'xy':
            v = getattr(center, axis)
            if v:  # A point-on-axis coincidence has no distance to edit.
                values['pocket.offset_' + axis] = abs(v)
    elif 'radius_dimensions' in info:
        need(len(cuts) == 6, 'six radii required')
        family = 'K11'
        for letter, cut in zip('ABCDEF', cuts, strict=True):
            values[f'pocket.{letter}.radius'] = design.sketches[cut.sketch].dimensions[0]
    else:
        need(len(cuts) == 2 and all(c.length == base.length for c in cuts), 'two through cuts required')
        family = 'K9'
        values['pocket.depth'] = recess.length

    def render(d, identity):
        sketches = dict(design.sketches)
        operations = list(design.operations)
        if family == 'K9':
            operations[1] = replace(recess, length=d['pocket.depth'])
        elif family == 'K11':
            for letter, cut in zip('ABCDEF', cuts, strict=True):
                sk = sketches[cut.sketch]
                sketches[sk.name] = replace(sk, dimensions=(d[f'pocket.{letter}.radius'],))
        else:
            xy = {a: copysign(d.get('pocket.offset_' + a, 0), getattr(center, a)) for a in 'xy'}
            sketches[center.name] = replace(center, **xy)
        plan = Design(sketches.values(), operations)
        return mounting.compile_design(plan, identity, radial_chain=family == 'K11',
                                       positioned=family == 'K12')[0]

    return _Model(family, uid, values, render)


def _holes(raw, stream, uid):
    from .regenerate import synthesize
    from tools import k13, k14, k15, k16, k18, k19, k20

    # Row counts only select a reader. Each reader verifies links, CGM and exact replay.
    readers = {89: ('K13', k13, 'Blind'), 87: ('K14', k14, 'Through'),
               98: ('K15', k15, 'Counterbore'), 95: ('K16', k16, 'Tapped'),
               124: ('K18', k18, None), 116: ('K19', k19, None), 120: ('K20', k20, None)}
    family, reader, single = readers[len(stream.rows)]
    report = reader.check(raw)
    pad = dict(kind='Pad', **dict(zip(('width', 'depth', 'height'), report['stock_mm'], strict=True)))
    cuts = [dict(kind=single, **report['bore_mm'])] if single else report['features']
    plan = [pad, *cuts]
    fields = {}
    if family in ('K14', 'K18', 'K19', 'K20'):
        fields['pad.height'] = (0, 'height')
    for index, cut in enumerate(cuts, 1):
        kind = cut['kind']
        label = 'pocket' if kind == 'Pocket' else f'hole{index}' if family == 'K18' else 'hole'
        for field in ('diameter', 'depth', 'head_diameter', 'head_depth', 'thread_depth'):
            if field in cut and not (kind == 'Tapped' and field == 'diameter'):
                fields[f'{label}.{field}'] = (index, field)
        if kind == 'PositionedThrough':
            fields['hole.offset_x'] = (index, 'x')
            fields['hole.offset_y'] = (index, 'y')
    values = {name: abs(plan[i][field]) for name, (i, field) in fields.items()}

    def render(d, identity):
        updated = [dict(op) for op in plan]
        for name, (i, field) in fields.items():
            updated[i][field] = copysign(d[name], plan[i][field])
        return synthesize(updated, identity)[0]

    return _Model(family, uid, values, render, (1,) if family == 'K20' else ())


_LAYOUT_ERRORS = (StructError, KeyError, IndexError, TypeError, AttributeError,
                  ArithmeticError, RecursionError, AssertionError, StopIteration)


def _composed(raw, uid):
    """Expose canonical generator layouts without a legacy editor."""
    from .bore56 import Blind
    from .generator import inspect, pad
    from .pocket import Window

    design, _ = inspect(raw)
    stock = design.stock
    values = {'pad.height': stock.height}
    rectangle = isinstance(design.recess, Window)
    if rectangle:
        cut = design.recess.cutter
        values.update({'pocket.width': cut.width, 'pocket.length': cut.depth,
                       'pocket.depth': cut.height})
    elif design.recess:
        values.update({'pocket.diameter': 2*design.recess.radius, 'pocket.depth': design.recess.depth})
    drivers = [(i, f'hole{i}' if len(design.groups) > 1 else 'hole', bore)
               for i, bore in design.groups]
    for _, key, bore in drivers:
        values[f'{key}.diameter'] = bore.diameter
        for axis in 'xy':
            if value := getattr(bore, axis):
                values[f'{key}.offset_{axis}'] = abs(value)
        if type(bore) is Blind:
            values[f'{key}.depth'] = bore.depth

    def render(d, identity):
        result = pad(stock.width, stock.depth, d['pad.height'])
        if rectangle:
            result = result.rectangular_pocket(d['pocket.width'], d['pocket.length'], d['pocket.depth'])
        elif design.recess:
            result = result.pocket(d['pocket.diameter']/2, d['pocket.depth'])
        pattern = []
        for number, key, bore in drivers:
            args = (copysign(d.get(f'{key}.offset_x', 0), bore.x),
                    copysign(d.get(f'{key}.offset_y', 0), bore.y), d[f'{key}.diameter'])
            if len(drivers) > 3:
                pattern.append(args)
            elif number == design.floor_slot and type(bore) is Blind:
                result = result.floor_blind_hole(*args, d[f'{key}.depth'], number=number)
            elif number == design.floor_slot:
                result = result.floor_hole(*args, number=number)
            elif type(bore) is Blind:
                result = result.blind_hole(*args, d[f'{key}.depth'], number=number)
            elif not bore.x or not bore.y:
                result = result.axis_hole(*args, number=number)
            else:
                result = result.hole(*args, number=number)
        if pattern:
            result = result.through_pattern(pattern)
        return result._render(identity)

    family = 'K5.10' if design.recess else 'Q2'
    if rectangle:
        family = 'M5.9' if design.floor_slot else 'M5.8'
    elif len(drivers) > 3:
        family = 'M5.10'
    elif design.has_blind:
        family = 'M5.7'
    elif 3 in design.hole_slots:
        family = 'M5.6'
    elif design.second:
        family = 'M5.2' if design.recess else 'M5.3'
    elif design.bore:
        family = 'M5.5' if design.recess else 'M5.4'
    return _Model(family, uid, values, render, design.hole_slots)


def _decode(raw):
    from .generator import _positioned_layout
    from . import polygon_part, rounded_part, signed_part, slot_spec

    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected a small generated R21 part')
    try:
        regions = read_regions(raw)
        host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
        need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
        uid = Identity(epoch, nonce)
        stream = parse(regions[16].payload)
        kinds = [r.kind for r in stream.rows if r.kind in ('Pad', 'Pocket', 'Hole')]
        if slot_spec.matches(stream):
            from . import slot_part
            plan, report = slot_part.inspect(raw)

            def render(values, identity):
                changes = {k: v for k, v in values.items() if v != report['editable_mm'][k]}
                changed = plan.edit(changes) if changes else plan
                return slot_part._render(changed, replace(identity, line_id=5120))

            model = _Model('M5.14', uid, report['editable_mm'], render, tuple(range(1, len(plan.bores)+1)))
        elif polygon_part.matches(stream):
            plan, report = polygon_part.inspect(raw)

            def render(values, identity):
                changed = polygon_part.with_values(plan, values)
                return signed_part._render(changed, replace(identity, line_id=5120), polygon=True)

            model = _Model('M5.13', uid, report['editable_mm'], render,
                           tuple(range(1, len(plan.bores)+1)), constrained_outline=True)
        elif signed_part.matches(stream):
            plan, report = signed_part.inspect(raw)

            def render(values, identity):
                changes = {k: v for k, v in values.items() if v != report['editable_mm'][k]}
                changed = plan.edit(changes) if changes else plan
                return signed_part._render(changed, replace(identity, line_id=5120))

            model = _Model('M5.12', uid, report['editable_mm'], render,
                           tuple(range(1, len(plan.bores)+1)), True, True)
        elif rounded_part.matches(stream):
            plan, report = rounded_part._read(raw, regions)
            tangencies = report['tangent_constraint_verified']
            constrained = 'outline_constraints' in report['profile']

            def render(values, identity):
                return rounded_part._render(rounded_part._with_values(plan, values), identity,
                                            tangencies=tangencies, constrain_outline=constrained)

            model = _Model('M5.11', uid, report['editable_mm'], render,
                           tuple(range(1, len(plan.bores)+1)), tangencies, constrained)
        elif (kinds == ['Pad'] and len(stream.rows) == 52 or
                kinds == ['Pad', 'Pocket'] and len(stream.rows) == 81 or
                'Hole' in kinds and _positioned_layout(stream)):
            model = _composed(raw, uid)
        elif 'Hole' in kinds:
            model = _holes(raw, stream, uid)
        elif kinds == ['Pad', 'Pad']:
            model = _boss(raw, uid)
        elif kinds == ['Pad', 'Pocket'] and len(stream.rows) == 79:
            model = _circle(regions, stream, uid)
        elif kinds == ['Pad', 'Pocket'] and len(stream.rows) == 94:
            model = _rectangle(raw, uid)
        elif len(kinds) > 2 and kinds == ['Pad'] + ['Pocket']*(len(kinds)-1):
            model = _mounting(raw, uid)
        else:
            raise ValueError('unsupported history')
        need(model.render(model.values, model.uid) == raw, 'noncanonical input')
        return model
    except (ValueError, *_LAYOUT_ERRORS) as exc:
        raise ValueError('unsupported or inconsistent generated R21 part') from exc


def _report(raw, model):
    report = dict(family=model.family, editable_mm=dict(model.values), sha256=sha256(raw).hexdigest(),
                  native_edit_verified=False)
    if model.hole_slots:
        report['hole_slots'] = list(model.hole_slots)
    if model.family == 'M5.9':
        report['floor_slot'] = model.hole_slots[-1]
    if model.family in ('M5.11', 'M5.12'):
        report['tangent_constraint_verified'] = model.tangencies
    if model.constrained_outline:
        report['outline_constraints_verified'] = True
    return report


def inspect(raw: bytes) -> dict:
    """Identify a supported file by content and list the available dimensions in mm."""
    return _report(raw, _decode(raw))


def _change(raw, name, mm, *, expected_sha256=None, family=None, uid=None):
    return _regenerate(raw, [(name, mm)], expected_sha256=expected_sha256, family=family, uid=uid)


def _regenerate(raw, changes, *, expected_sha256=None, family=None, uid=None):
    """Resolve all keys against one source and build only the final geometry."""
    if expected_sha256 is not None:
        need(sha256(raw).hexdigest() == expected_sha256, 'source revision changed')
    model = _decode(raw)
    need(family is None or model.family == family, 'wrong generated family')
    need(len(changes) >= 1, 'provide a dimension to change')
    need(len(changes) == 1 or model.hole_slots or model.family == 'M5.14',
         'joint edits require positioned Holes or slots')
    targets = {}
    for name, mm in changes:
        need(type(name) is str and name in model.values, 'unknown or non-driving dimension')
        need(name not in targets, 'duplicate dimension')
        need(type(mm) in (float, int) and .01 <= mm <= 100000, 'invalid millimetre value')
        need(mm != model.values[name], 'dimension unchanged')
        targets[name] = mm
    if uid is None:
        # Avoid reusing the source identity even within the same clock second.
        nonce = 4096 + randbelow(61440)
        if nonce == model.uid.nonce:
            nonce = 4096 + (nonce-4096+1) % 61440
        uid = replace(model.uid, epoch=int(time()), nonce=nonce)
    need(uid.uid(59) != model.uid.uid(59), 'new document identity required')
    wanted = {**model.values, **targets}
    try:
        result = model.render(wanted, uid)
        after = _decode(result)
        need(after.family == model.family and after.uid == uid and after.values == wanted,
             'unexpected family or dimension change')
        need(after.hole_slots == model.hole_slots, 'Hole ownership changed')
        need(after.render(model.values, model.uid) == raw, 'edit changed unrelated data')
    except _LAYOUT_ERRORS as exc:
        raise ValueError('unsupported change') from exc
    return result, after


def edit(raw: bytes, name: str, mm: float, *, expected_sha256=None) -> bytes:
    """Regenerate one named dimension, then re-read and reverse-check in memory."""
    return _change(raw, name, mm, expected_sha256=expected_sha256)[0]


def edit_many(raw: bytes, changes: dict[str, float], *, expected_sha256=None) -> bytes:
    """Apply a set of dimensions together on a generated plate with positioned Holes."""
    need(type(changes) is dict, 'expected a dictionary of dimensions in mm')
    return _regenerate(raw, list(changes.items()), expected_sha256=expected_sha256)[0]


def _load(path):
    path = Path(path)
    need(not path.is_symlink(), 'use a regular input')
    return load(path)


def inspect_file(path) -> dict:
    return inspect(_load(path))


def edit_file(source, name: str, mm: float, destination, *, expected_sha256=None, also=(),
              pick_from=None, face=None, expected_reference_sha256=None) -> dict:
    """Publish only a verified new document. Never replace the source or another file."""
    need(face is None or pick_from is not None, '--face requires --pick-from')
    need(expected_reference_sha256 is None or pick_from is not None,
         '--expect-reference-sha256 requires --pick-from')
    data = _load(source)
    if pick_from is not None:
        from .hole_match import resolve
        need(not also, '--pick-from requires a single diameter edit')
        reference = _load(pick_from)
        if expected_reference_sha256 is not None:
            need(sha256(reference).hexdigest() == expected_reference_sha256, 'reference revision changed')
        pick = resolve(reference, data, name, face=face)
        name = pick['target']
    raw, model = _regenerate(data, [(name, mm), *also], expected_sha256=expected_sha256)
    report = _report(raw, model)
    if pick_from is not None:
        report['pick'] = pick
    publish(Path(destination), raw)
    return report
