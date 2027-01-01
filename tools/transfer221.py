"""Measure the three H-221 STEP routes and optionally the H-222 polygon route.

No network, part names, stored STEP entities or file-specific parameters.
The optional output is the unedited document, only after an exact pass.
"""
import argparse
import json
from math import pi
from pathlib import Path

from catre import display, editor, machining, mounting_io, rounded_part, rounded_step, section_reader
from catre import polygon_part, signed_part, signed_reference, step_export, step_frame, step_import as step
from catre.check_document import read_regions
from catre.scope import need
from catre.through63 import Through
from tools import transfer215
from tools.transfer175 import _bore


def _recut(original, pose, center, height, diameter, target):
    """Fill just the old through hole on the reference, drill from above in its place."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt

    axis = gp_Ax2(gp_Pnt(*center, 0.), gp_Dir(0., 0., 1.))
    plug = BRepPrimAPI_MakeCylinder(axis, diameter/2, height).Shape()
    fill = BRepAlgoAPI_Fuse(BRepBuilderAPI_Copy(original).Shape(), step_frame.transform(plug, pose))
    need(fill.IsDone(), 'control plug failed')
    cutter = _bore(*center, target/2, height+1)
    control = machining._sub(step._single(fill.Shape()), step_frame.transform(cutter, pose))
    gain = pi*height*(diameter**2-target**2)/4
    need(abs(step._volume(control)[0]-step._volume(original)[0]-gain) <= max(1e-6, gain*1e-10),
         'not a complete through hole')
    return control


def _check(raw, route, pose, reference):
    """Reread the document, including the saved cuts for the section routes."""
    if route == 'rectangle':
        need(display.validate_cache(raw, read_regions(raw)), 'missing display')
        data, _ = step_export._prepare(raw, None)
        world = step_frame.transform(step._load_step(data), pose)
        row = machining.compare(reference, world)
        dims = editor.inspect(raw)['editable_mm']
    else:
        reader = {'signed': signed_part, 'rounded': rounded_part, 'polygon': polygon_part}[route]
        local, report = reader.inspect(raw)
        stages = report.get('stages')
        if stages is None:
            stages = signed_reference.compare_stages(raw, local, report['history']['result_bodies'])
        world = step_frame.transform(rounded_step.stored_solid(raw, report), pose)
        row = machining.compare(reference, world)
        row.update(stage_differences_mm3=[s['symmetric_difference_mm3'] for s in stages],
                   triangles=report['display']['triangles'])
        dims = report['editable_mm']
    reread = step._load_step(step_export._write(world))
    row['step_difference_mm3'] = machining.compare(reference, reread)['symmetric_difference_mm3']
    return dims, row


def _trial(solid, route, row, limit):
    from OCP.gp import gp_Trsf

    row['stage'] = 'recognize'
    reference, exact = solid, True
    if route == 'rectangle':
        design, meta = step.recognize(solid, normalize=True)
        pose = gp_Trsf()
        pose.SetValues(*(v for line in meta['local_to_source_mm'] for v in line))
        row['stage'] = 'compile'
        raw, _ = design.build(verify_structure=True)
        row['stage'] = 'through hole'
        need(design.groups and design.groups[0][0] != design.floor_slot, 'requires a full-height first Hole')
        index, bore = design.groups[0]
        need(type(bore) is Through, 'first Hole is blind')
        key = 'hole.diameter' if len(design.groups) == 1 else f'hole{index}.diameter'
        center, height = (bore.x, bore.y), design.stock.height
    else:
        if route == 'signed':
            plan, fit = transfer215.fit(solid, 1e-7 if limit is None else limit)
            row['fit'] = fit
            exact = fit['exact_source_match']
            need(exact or limit is not None, 'nominal only, supply a fit budget')
        else:
            plan, _ = section_reader.recognize(solid)
        row.update(holes=len(plan.bores), slots=len(plan.slots), pockets=len(plan.recesses))
        if isinstance(plan.section, tuple):
            row.update(corners=len(plan.section), sharp=sum(c.radius == 0 for c in plan.section))
        pose = rounded_step._placement(plan)
        row['stage'] = 'compile'
        if route == 'signed':
            need(len(plan.section) in (6, 8), 'expected six or eight turns')
            spec, _ = transfer215.write(plan)
            raw, _ = signed_part.from_specification(spec)
            if not exact:
                reference = plan.solid()
        elif route == 'polygon':
            raw, _ = polygon_part.build(plan)
        else:
            raw, _ = rounded_part.build(plan, constrain_outline=True)
        bore = plan.bores[0]
        key, center, height = 'bore1.diameter', bore.center, plan.length
    row['stage'] = 'source comparison'
    dims, row['original'] = _check(raw, route, pose, reference)
    need(dims.get(key) == bore.diameter, 'wrong original diameter')
    target = round(bore.diameter*.9, 9)
    row.update(driver=key, before_mm=bore.diameter, after_mm=target, local_center_mm=center,
               local_to_source_mm=step_frame.matrix(pose), drivers=len(dims))
    row['stage'] = 'edit'
    changed = editor.edit(raw, key, target)
    row['stage'] = 'independent cut'
    control = _recut(reference, pose, center, height, bore.diameter, target)
    row['stage'] = 'edit comparison'
    after, row['edited'] = _check(changed, route, pose, control)
    need(after == {**dims, key: target}, 'unexpected driver changes')
    del row['stage']
    row['status'] = 'exact' if exact else 'nominal'
    return raw, changed


def measure(solid, *, fit_mm=None, polygon=False):
    """Keep every route's first refusal. Return bytes separately for local cross-checks."""
    from OCP.Standard import Standard_Failure
    rows, parts = {}, {}
    routes = ['signed', 'rounded', 'rectangle']
    if polygon:
        routes.append('polygon')
    for route in routes:
        row = rows[route] = {}
        try:
            parts[route] = _trial(solid, route, row, fit_mm)
        except (ValueError, Standard_Failure) as exc:
            row.update(status='refused', reason=str(exc))
    return rows, parts


def run(path, *, fit_mm=None, polygon=False):
    try:
        solid = step.read_solid(path)
    except ValueError as exc:
        return dict(status='refused', stage='STEP', reason=str(exc)), {}
    rows, parts = measure(solid, fit_mm=fit_mm, polygon=polygon)
    passed = {rows[key]['status'] for key in parts}
    status = 'exact' if 'exact' in passed else 'nominal' if passed else 'refused'
    return dict(status=status, routes=rows), parts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--polygon', action='store_true', help='also test a convex Pad with 5–8 straight sides')
    parser.add_argument('--fit-mm', type=float, help='allow a separate nominal signed comparison')
    parser.add_argument('--out', type=Path, help='unused .CATPart path for one exact original')
    args = parser.parse_args()
    if args.fit_mm is not None and not 0 < args.fit_mm <= 1e-5:
        parser.error('expected a budget in (0, 0.00001] mm')
    try:
        # OCCT's transfer statistics would otherwise prefix the JSON.
        from OCP.Message import Message, Message_Gravity
        printers = [(p, p.GetTraceLevel()) for p in Message.DefaultMessenger_s().Printers()]
        try:
            for printer, _ in printers:
                printer.SetTraceLevel(Message_Gravity.Message_Fail)
            result, parts = run(args.source, fit_mm=args.fit_mm, polygon=args.polygon)
        finally:
            for printer, level in printers:
                printer.SetTraceLevel(level)
        print(json.dumps(dict(result, native_edit_verified=False), indent=2, allow_nan=False))
        if args.out:
            exact = [v[0] for k, v in parts.items() if result['routes'][k]['status'] == 'exact']
            need(len(exact) == 1, 'output requires one exact route')
            mounting_io.publish(args.out, exact[0])
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))
    return int(result['status'] == 'refused')


if __name__ == '__main__':
    raise SystemExit(main())
