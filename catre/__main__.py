"""CLI: python3 -m catre compose|inspect|edit|info|params|set|export ..."""
import argparse
import json
from . import read, set_param, write, container


def main():
    ap = argparse.ArgumentParser(prog="catre")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("file")
    p = sub.add_parser("params"); p.add_argument("file")
    p = sub.add_parser("set"); p.add_argument("file"); p.add_argument("name"); p.add_argument("value"); p.add_argument("out")
    p = sub.add_parser("export"); p.add_argument("file"); p.add_argument("out")
    build = sub.add_parser('compose', help='build or extend a canonical R21 plate (mm)')
    start = build.add_mutually_exclusive_group(required=True)
    start.add_argument('--pad', type=float, nargs=3, metavar=('WIDTH', 'LENGTH', 'HEIGHT'))
    start.add_argument('--from-part', metavar='SOURCE', help='reopen a generated plate')
    build.add_argument('--pocket', type=float, nargs=2, metavar=('RADIUS', 'DEPTH'))
    build.add_argument('--hole', type=float, nargs=3, action='append', metavar=('X', 'Y', 'DIAMETER'),
                       help='add a through Hole, repeat once after a Pocket for two positioned Holes')
    build.add_argument('--free-hole', action='store_true', help='omit the two Hole offsets after a Pocket')
    build.add_argument('--expect-sha256', help='require this revision of --from-part')
    build.add_argument('out', help='new .CATPart path')
    view = sub.add_parser('inspect', help='list verified dimensions of a generated R21 part')
    view.add_argument('file')
    change = sub.add_parser('edit', help='regenerate one dimension of a generated R21 part')
    change.add_argument('file')
    change.add_argument('dimension', help='exact key from the inspect command')
    change.add_argument('mm', type=float, help='new value in millimetres')
    change.add_argument('out', help='new .CATPart path')
    change.add_argument('--expect-sha256', help='refuse a different input revision')
    a = ap.parse_args()

    if a.cmd == 'compose':
        from .generator import pad, reopen
        if a.expect_sha256 is not None and not a.from_part:
            build.error('--expect-sha256 requires --from-part')
        if a.from_part and not (a.pocket or a.hole):
            build.error('add a Pocket or Hole to the source')
        try:
            design = pad(*a.pad) if a.pad else reopen(a.from_part, expected_sha256=a.expect_sha256)
            if a.pocket:
                design = design.pocket(*a.pocket)
            if a.free_hole and not (a.hole and design.recess):
                build.error('--free-hole requires a Hole after a Pocket')
            for bore in a.hole or ():
                design = design.hole(*bore, positioned=False if a.free_hole else None)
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
                                          expected_sha256=a.expect_sha256)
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
