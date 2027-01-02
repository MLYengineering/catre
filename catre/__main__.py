"""CLI: python3 -m catre import-step|export-step|plan-step|machine-step|compose|inspect|edit|info|params|set|export ..."""
import argparse
import json
from . import read, set_param, write, container
from .cli_args import Once


def main():
    ap = argparse.ArgumentParser(prog="catre")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("file")
    p = sub.add_parser("params"); p.add_argument("file")
    p = sub.add_parser("set"); p.add_argument("file"); p.add_argument("name"); p.add_argument("value"); p.add_argument("out")
    p = sub.add_parser("export"); p.add_argument("file"); p.add_argument("out")
    step = sub.add_parser('import-step', help='infer an editable R21 plate from one analytic STEP solid')
    step.add_argument('source', help='STEP input in its original coordinate frame')
    step.add_argument('out', help='new .CATPart path')
    shape = step.add_mutually_exclusive_group()
    shape.add_argument('--normalize', action='store_true', help='fit a rigid plate frame and report its inverse')
    shape.add_argument('--rounded', action='store_true', help='fit a four-corner Pad and 1–13 through Holes')
    shape.add_argument('--slots', action='store_true', help='fit 1–5 through slots after up to 7 Holes on rectangles or 11 on sharp polygons')
    shape.add_argument('--polygon', action='store_true', help='fit a convex 5–8 sided Pad and 1–7 through Holes')
    step.add_argument('--tangencies', action='store_true', help='add eight line–arc constraints with --rounded')
    step.add_argument('--constrain-outline', action='store_true',
                      help='with --rounded, add tangencies, side directions, spans and center offsets')
    send = sub.add_parser('export-step', help='verify and transfer a canonical catre plate to STEP')
    send.add_argument('source', help='generated .CATPart')
    send.add_argument('out', help='new STEP path')
    send.add_argument('--place-like', action=Once, help='restore the pose of this reference STEP')
    plan = sub.add_parser('plan-step', help='infer a neutral Pad and through-Hole tree, without writing CATPart')
    plan.add_argument('source', help='one STEP plate with 1 to 64 through Holes')
    machine = sub.add_parser('machine-step', help='recover and edit a mechanical STEP part in its source pose')
    machine.add_argument('source', help='one prismatic STEP solid')
    machine.add_argument('--set', nargs=2, metavar=('DRIVER', 'MM'), action='append',
                         help='repeat to change several dimensions in one edit')
    machine.add_argument('--out', action=Once, help='new STEP path, omit for JSON only')
    build = sub.add_parser('compose', help='build or modify a canonical R21 plate (mm)')
    start = build.add_mutually_exclusive_group(required=True)
    start.add_argument('--pad', type=float, nargs=3, action=Once, metavar=('WIDTH', 'LENGTH', 'HEIGHT'))
    start.add_argument('--from-part', action=Once, metavar='SOURCE', help='reopen a generated plate')
    pocket = build.add_mutually_exclusive_group()
    pocket.add_argument('--pocket', type=float, nargs=2, action=Once, metavar=('RADIUS', 'DEPTH'),
                        help='cut the Pad or insert a Pocket before positioned Holes')
    pocket.add_argument('--rect-pocket', type=float, nargs=3, action=Once, metavar=('WIDTH', 'LENGTH', 'DEPTH'),
                        help='centered rectangular Pocket before any positioned Holes')
    pocket.add_argument('--remove-pocket', action='store_true',
                        help='remove a Pocket ahead of positioned Holes in --from-part')
    pocket.add_argument('--remove-hole', type=int, choices=(1, 2, 3), action=Once,
                        help='remove a numbered Hole from two or three in --from-part')
    build.add_argument('--hole', type=float, nargs=3, action='append', metavar=('X', 'Y', 'DIAMETER'),
                       help='repeat for up to three through Holes, filling the lowest vacant number first')
    build.add_argument('--blind-hole', type=float, nargs=4, action=Once, metavar=('X', 'Y', 'DIAMETER', 'DEPTH'),
                       help='reserve Hole 2 for a flat-bottom cut before filling other places with --hole')
    build.add_argument('--bore', nargs=5, action='append', metavar=('NUMBER', 'X', 'Y', 'DIAMETER', 'END'),
                       help='END is through, floor-through, floor:Z, or a blind end Z in mm from XY')
    position = build.add_mutually_exclusive_group()
    position.add_argument('--free-hole', action='store_true', help='omit the two Hole offsets after a Pocket')
    position.add_argument('--positioned-hole', action='store_true',
                          help='give a single Hole on a bare Pad two driving offsets')
    build.add_argument('--expect-sha256', action=Once, help='require this revision of --from-part')
    build.add_argument('out', help='new .CATPart path')
    view = sub.add_parser('inspect', help='list verified dimensions of a generated R21 part')
    view.add_argument('file')
    change = sub.add_parser('edit', help='regenerate dimensions of a generated R21 part')
    change.add_argument('file')
    change.add_argument('dimension', help='exact key from the inspect command')
    change.add_argument('mm', type=float, help='new value in millimetres')
    change.add_argument('out', help='new .CATPart path')
    change.add_argument('--also', nargs=2, action='append', metavar=('DIMENSION', 'MM'),
                        help='apply another change in the same build, for positioned Holes')
    change.add_argument('--expect-sha256', action=Once, help='refuse a different input revision')
    change.add_argument('--pick-from', action=Once, metavar='REFERENCE',
                        help='resolve one Hole diameter from a congruent rounded CATPart')
    change.add_argument('--expect-reference-sha256', action=Once, metavar='HASH',
                        help='require this revision of --pick-from')
    change.add_argument('--face', choices=('same', 'opposite'), action=Once,
                        help='assert where the reference Pad base lands, at the base or the far cap')
    a = ap.parse_args()

    if a.cmd in ('import-step', 'export-step', 'plan-step', 'machine-step'):
        try:
            # OCCT's default transfer statistics would corrupt the JSON stream.
            from OCP.Message import Message, Message_Gravity
            printers = [(p, p.GetTraceLevel()) for p in Message.DefaultMessenger_s().Printers()]
            try:
                for printer, _ in printers:
                    printer.SetTraceLevel(Message_Gravity.Message_Fail)
                if a.cmd == 'machine-step':
                    from . import machining
                    from .mounting_io import number
                    changes = {key: number(value) for key, value in a.set or ()}
                    if len(changes) != len(a.set or ()):
                        machine.error('duplicate dimension')
                    report = machining.convert(a.source, a.out, changes=changes)
                elif a.cmd == 'plan-step':
                    from . import drill_plan
                    model, evidence = drill_plan.read(a.source)
                    report = dict(operations_mm=model.tree(), step=evidence, catpart_written=False,
                                  r21_hole_limit=7, native_edit_verified=False)
                elif a.cmd == 'import-step':
                    from .step_import import convert
                    report = convert(a.source, a.out, normalize=a.normalize, rounded=a.rounded, polygon=a.polygon, slots=a.slots,
                                     tangencies=a.tangencies, constrain_outline=a.constrain_outline)
                else:
                    from .step_export import convert
                    report = convert(a.source, a.out, place_like=a.place_like)
            finally:
                for printer, level in printers:
                    printer.SetTraceLevel(level)
        except (ValueError, OSError, ImportError, RuntimeError) as exc:
            sub.choices[a.cmd].error(str(exc))
        print(json.dumps(report, indent=2, allow_nan=False))
        return

    if a.cmd == 'compose':
        from .generator import pad, reopen
        if a.expect_sha256 is not None and not a.from_part:
            build.error('--expect-sha256 requires --from-part')
        if a.bore and (a.hole or a.blind_hole or a.free_hole or a.positioned_hole):
            build.error('use --bore separately from the other Hole options')
        if (a.remove_pocket or a.remove_hole) and (not a.from_part or a.hole or a.blind_hole or a.bore):
            build.error('removal requires --from-part without new Holes')
        if a.blind_hole and (a.free_hole or a.positioned_hole):
            build.error('--blind-hole always uses positioned Holes')
        if a.from_part and not (a.pocket or a.rect_pocket or a.hole or a.blind_hole or a.bore
                                or a.remove_pocket or a.remove_hole):
            build.error('add or remove a Pocket or Hole')
        try:
            design = pad(*a.pad) if a.pad else reopen(a.from_part, expected_sha256=a.expect_sha256)
            if a.remove_pocket:
                design = design.without_pocket()
            elif a.remove_hole:
                design = design.without_hole(a.remove_hole)
            elif a.pocket:
                insert = design.insert_pocket if design.positioned else design.pocket
                design = insert(*a.pocket)
            elif a.rect_pocket:
                design = design.rectangular_pocket(*a.rect_pocket)
            if a.blind_hole:
                design = design.blind_hole(*a.blind_hole)
            for number, x, y, diameter, end in a.bore or ():
                if number not in ('1', '2', '3'):
                    build.error('expected Hole number 1, 2 or 3')
                dims = float(x), float(y), float(diameter)
                if end == 'through':
                    design = design.hole(*dims, number=int(number))
                elif end == 'floor-through':
                    design = design.floor_hole(*dims, number=int(number))
                elif end.startswith('floor:'):
                    design = design.floor_blind_hole(*dims, float(end[6:]), number=int(number))
                else:
                    design = design.blind_hole(*dims, float(end), number=int(number))
            bores = a.hole or []
            if a.free_hole and not (len(bores) == 1 and design.recess):
                build.error('--free-hole requires a single Hole after a Pocket')
            if a.positioned_hole and (len(bores) != 1 or design.bore or design.recess):
                build.error('--positioned-hole requires a single Hole on a bare Pad')
            if len(bores) > 1:
                for cut in bores:
                    design = design.hole(*cut, positioned=True)
            elif bores:
                positioned = None
                if a.free_hole or a.positioned_hole:
                    positioned = a.positioned_hole
                design = design.hole(*bores[0], positioned=positioned)
            report = design.save(a.out)
        except (ValueError, OSError, ImportError) as exc:
            build.error(str(exc))
        print(json.dumps(report, indent=2, allow_nan=False))
        return

    if a.cmd in ('inspect', 'edit'):
        try:
            from . import editor
            if a.cmd == 'inspect':
                report = editor.inspect_file(a.file)
            else:
                report = editor.edit_file(a.file, a.dimension, a.mm, a.out,
                                          also=[(key, float(mm)) for key, mm in a.also or ()],
                                          expected_sha256=a.expect_sha256,
                                          pick_from=a.pick_from, face=a.face,
                                          expected_reference_sha256=a.expect_reference_sha256)
        except (ValueError, OSError, ImportError) as exc:
            ap.error(str(exc))
        print(json.dumps(report, indent=2, allow_nan=False))
        return

    part = read(a.file)
    if a.cmd == "info":
        print(json.dumps({
            "segments": len(part.segments),
            "coverage": round(container.coverage(part.segments), 4),
            "kinds": sorted({s.kind for s in part.segments}),
            "features": len(part.features),
            "parameters": len(part.parameters),
            "brep_points": len(part.brep.points),
        }, indent=2))
    elif a.cmd == "params":
        for n, prm in part.parameters.items():
            print(f"{n}\t{prm.value}\t{prm.unit or ''}")
    elif a.cmd == "set":
        v = a.value
        try:
            v = float(v)
        except ValueError:
            pass
        set_param(part, a.name, v)
        write(part, a.out)
    elif a.cmd == "export":
        write(part, a.out)


if __name__ == "__main__":
    main()
