"""H-139. Two independent Hole edits on one R21 plate, with no document output."""
import argparse
import json
from pathlib import Path
from subprocess import SubprocessError

from catre.scope import need
from tools import display136, mesh136, reader138, shift135, thread138

SOURCE = mesh136.SOURCE
TARGET = (-25, -25)


def _move(raw):
    return display136._rebuild(raw, shift135._move(raw, TARGET))[0]


def _undo_move(raw):
    """Rediscover both sets of locations on the result. No source bytes are used."""
    state = shift135._inspect(raw)
    need(state[0]['xy'] == TARGET, 'unexpected through center')
    slots = display136._slots(raw, state)
    delta = tuple(a-b for a, b in zip(SOURCE, TARGET))
    result = display136._translate(shift135._move(raw, SOURCE), slots, delta)
    need(display136._slots(result, shift135._inspect(result)) == slots, 'display inverse')
    need(mesh136.compare(result, raw, TARGET), 'missing inverse mesh check')
    return result


def _disjoint(source, first, second, together):
    """Reconstruct the union from isolated edits, refusing even equal overlaps."""
    left = right = 0
    for a, b, c, d in zip(source, first, second, together, strict=True):
        need(a == b or a == c, 'overlapping edits')
        need(d == (b if a != b else c), 'unexpected combined bytes')
        left += a != b
        right += a != c
    need(left and right, 'empty edit')
    return dict(position=left, thread=right, union=left+right)


def _verify(source, candidate):
    """A correct volume and a 12 mm number can both survive a wrong edit."""
    info = shift135._inspect(candidate)
    need(info[0]['xy'] == TARGET, 'wrong axis or sign')
    display136._slots(candidate, info)
    mesh = mesh136.compare(source, candidate, TARGET)
    need(mesh, 'missing mesh comparison')
    tapped, depths, table, row = thread138._inspect(source)
    need(tapped.mm == 10, 'expected original thread')
    thread138._verify(_move(source), candidate, 12, (tapped, depths, table, row))
    return mesh


def _exercise(raw):
    tapped, depths, _, _ = thread138._inspect(raw)
    need(tapped.mm == 10 and shift135._inspect(raw)[0]['xy'] == SOURCE, 'unexpected source')
    moved = _move(raw)
    threaded = thread138._edit(raw, 12)
    combined = thread138._edit(moved, 12)
    need(_move(threaded) == combined, 'edits do not commute')
    changes = _disjoint(raw, moved, threaded, combined)
    mesh = _verify(raw, combined)

    # Recompute the two inverse paths independently, including intermediate states.
    without_move = _undo_move(combined)
    without_thread = thread138._edit(combined, 10)
    need(without_move == threaded and without_thread == moved, 'inverse lost sibling')
    need(thread138._edit(without_move, 10) == raw and _undo_move(without_thread) == raw,
         'inexact undo')
    smooth, = [d for d in depths.values() if d.parameter is None and
               (d.mm, d.nominal, d.pitch) == (10, tapped.nominal, tapped.pitch)]
    wrong = thread138._substitute(moved, smooth, 12)
    try:
        _verify(raw, wrong)
    except ValueError as exc:
        need(str(exc) == 'wrong owner or depth', 'unrelated smooth refusal')
    else:
        raise ValueError('accepted smooth-only substitution')
    result = dict(hypothesis='H-139', native_edit_verified=False, changed_bytes=changes,
                  target_xy_mm=list(TARGET), thread_depth_mm=12, exact_orders=2,
                  exact_undo_orders=2, smooth_substitution_refused=True,
                  inferred_shift_mm=[round(v, 8) for v in mesh['inferred_delta_mm']],
                  triangles=mesh['after']['triangles'],
                  duplicate_pin_loops=mesh['after']['dup_pin_loops'])
    return result, moved, combined, wrong


def report(folder, *, solid=False, cadmpeg=None):
    raw, pending = shift135.inputs(folder)
    try:
        _exercise(pending)
    except ValueError as exc:
        need(str(exc) == 'pending operation', 'unexpected pending refusal')
    else:
        raise ValueError('accepted pending input')
    result, moved, combined, wrong = _exercise(raw)
    result['pending_refused'] = True
    if solid:
        from tools.stage135 import compare
        result['solid'] = compare(raw, combined, TARGET)
    if cadmpeg:
        result['cadmpeg'] = reader138.compare(cadmpeg, moved, combined, wrong)
    return result


def run(compute, description, argv=None):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument('directory', type=Path, help='local digest-named H-048 pair')
    cli.add_argument('--solid', action='store_true', help='check seven stages with CadQuery')
    cli.add_argument('--cadmpeg', help='trusted local cadmpeg 3f7773e binary')
    args = cli.parse_args(argv)
    try:
        result = compute(args.directory, solid=args.solid, cadmpeg=args.cadmpeg)
    except shift135.UNSUPPORTED + (ImportError, OSError, ArithmeticError, RuntimeError, SubprocessError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(run(report, __doc__))
