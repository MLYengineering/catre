"""Rebuild, edit or check an experimental notched plate in its local XY frame.

Accept only the H-215-transfer specification or this tool's completed parts.
Each command compares every stored solid to a separate Open CASCADE build.
"""
import argparse
import json
from pathlib import Path

from catre import editor, mounting_io, signed_part
from catre.scope import need


def run(action, raw, changes=None, *, cadmpeg=None):
    """Return bytes only if both the bound document and the reference comparison pass."""
    need((action == 'edit') == bool(changes), 'only edit takes one or more changes')
    if action == 'build':
        raw, report = signed_part.from_specification(raw, cadmpeg=cadmpeg)
    else:
        need(action in ('edit', 'check'), 'unknown action')
        if action == 'edit':
            raw = editor.edit_many(raw, changes)
        _, report = signed_part.inspect(raw, cadmpeg=cadmpeg)
        if changes:
            report['changes_mm'] = changes
    report.update(action=action, frame='local XY', source_step_compared=False)
    return raw, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('build', 'edit', 'check'))
    parser.add_argument('input', type=Path)
    parser.add_argument('--set', nargs=2, action='append', default=[], metavar=('DRIVER', 'MM'))
    parser.add_argument('--cadmpeg', help='optional independent Rust reader executable')
    parser.add_argument('--out', type=Path, help='fresh local CATPart path for build or edit')
    args = parser.parse_args()
    try:
        need(args.action != 'check' or not args.out, 'check is read-only')
        changes = {k: mounting_io.number(v) for k, v in args.set}
        need(len(changes) == len(args.set), 'duplicate change')
        raw, report = run(args.action, mounting_io.load(args.input), changes, cadmpeg=args.cadmpeg)
        data = json.dumps(report, indent=2, allow_nan=False)
        if args.out:
            mounting_io.publish(args.out, raw)
    except (ImportError, OSError, ValueError) as exc:
        parser.error(str(exc))
    print(data)


if __name__ == '__main__':
    main()
