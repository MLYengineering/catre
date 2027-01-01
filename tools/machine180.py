"""Audit a complete through-drilled component against its original STEP solid."""
from collections import Counter
import json
from math import pi
from pathlib import Path
from tempfile import TemporaryDirectory

from catre import editor, generator, machining, step_export, step_import as step
from catre.scope import need


def cut_source(source, pose, hole, height, diameter):
    """Enlarge one hole directly on the original solid, without rebuilding the stock."""
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt, gp_Trsf
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut

    location = gp_Trsf()
    location.SetValues(*(item for row in pose for item in row))
    axis = gp_Ax2(gp_Pnt(hole.x, hole.y, height+1), gp_Dir(0, 0, -1))
    tool = BRepPrimAPI_MakeCylinder(axis.Transformed(location), diameter/2, height+2).Shape()
    operation = BRepAlgoAPI_Cut(source, tool)
    need(operation.IsDone(), 'independent cut failed')
    return step._single(operation.Shape())


def audit(path, *, cadmpeg=None, destination=None):
    """Use a fresh directory. Return measurements only. Retain generated files on explicit request."""
    if destination is None:
        with TemporaryDirectory() as folder:
            return audit(path, cadmpeg=cadmpeg, destination=Path(folder)/'out')
    root = Path(destination)
    root.mkdir(exist_ok=False)
    base, changed = root/'part.CATPart', root/'changed.CATPart'
    source = step.read_solid(path)
    original = step.convert(path, base, normalize=True)
    model, _ = generator.inspect(base.read_bytes())
    need(model.positioned and not model.recess and not model.has_blind and len(model.holes) >= 2,
         'expected two or more through Holes on bare stock')
    n = len(model.holes)
    before = step_export.convert(base, root/'part.step', place_like=path)['step']
    need(before['placement_reference_checked'], 'missing placement control')
    hole = model.holes[-1]
    key = f'hole{n}.diameter'
    target = hole.diameter + .5
    edit = editor.edit_file(base, key, target, changed)
    need(edit['editable_mm'] == {**original['editable_mm'], key: target}, 'wrong dimension changed')
    after = step_export.convert(changed, root/'changed.step', place_like=path)
    expected = cut_source(source, original['step']['local_to_source_mm'], hole, model.stock.height, target)
    actual = step.read_solid(root/'changed.step')
    check = machining.compare(expected, actual)
    volume = original['step']['volume_mm3']
    predicted = volume - pi*(target**2-hole.diameter**2)*model.stock.height/4
    need(abs(predicted-check['volume_mm3']) <= check['volume_tolerance_mm3'], 'unexpected removed volume')
    # A same-size sibling produces the right mass but removes material at the wrong location.
    rejected = False
    sibling = next((h for h in model.holes[:-1] if h.diameter == hole.diameter), None)
    if sibling:
        wrong = cut_source(source, original['step']['local_to_source_mm'], sibling, model.stock.height, target)
        need(abs(step._volume(wrong)[0]-predicted) <= check['volume_tolerance_mm3'], 'invalid sibling control')
        try:
            step._residual(wrong, actual)
        except ValueError as exc:
            if str(exc) != 'STEP difference retains a boundary':
                raise
            rejected = True
        need(rejected, 'wrong sibling accepted')
    outside = Counter()
    if cadmpeg:
        from tools.axis178 import compare
        for part in (base, changed):
            outside.update(compare(cadmpeg, part.read_bytes()))
    return dict(operations=original['operations'], dimension=key, before_mm=hole.diameter,
                after_mm=target, before_mm3=volume, predicted_mm3=predicted,
                after_mm3=step._volume(actual)[0], equal_volume_sibling_rejected=rejected,
                source_round_trip_mm3=before['source_round_trip_mm3'],
                edited_difference_mm3=check['symmetric_difference_mm3'],
                rows=[data['structure']['rows_checked'] for data in (original, after)],
                cadmpeg=dict(outside), history_inferred=True, native_edit_verified=False)


if __name__ == '__main__':
    import argparse
    from OCP.Message import Message, Message_Gravity

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--out', type=Path, help='keep outputs in a new directory')
    parser.add_argument('--cadmpeg', help='cadmpeg 1fed334 executable')
    args = parser.parse_args()
    for printer in Message.DefaultMessenger_s().Printers():
        printer.SetTraceLevel(Message_Gravity.Message_Fail)
    print(json.dumps(audit(args.source, cadmpeg=args.cadmpeg, destination=args.out),
                     indent=2, allow_nan=False))
