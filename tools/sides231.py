"""Check driven flat ends against cuts on the input STEP, without retaining its geometry."""
import argparse
import json
from math import copysign
from pathlib import Path

from catre import editor, machining, polygon_part, rounded_step, section_reader, step_frame, step_import
from catre.scope import need
from tools import series228


def _trim(reference, points, index, height, pose):
    """Shorten a horizontal end by 1 mm. Cut the swept triangle in the source frame."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Pnt, gp_Vec

    x, y = points[index]
    neighbors = (points[index-1], points[(index+1) % len(points)])
    flat = [a for a, b in neighbors if b == y]
    need(len(flat) == 1 and abs(x-flat[0]) > 1, 'expected a horizontal flat longer than 1 mm')
    tip, = [p for p in neighbors if p[1] != y]
    # Move towards the other end of the flat, which may be on the
    # same side of the origin. A stored offset is an unsigned distance.
    target = x+copysign(1, flat[0]-x)
    need(x*target > 0, 'trim would change axis binding')
    wire = BRepBuilderAPI_MakePolygon()
    for u, v in ((x, y), (target, y), tip):
        wire.Add(gp_Pnt(u, v, -1.))
    wire.Close()
    face = BRepBuilderAPI_MakeFace(wire.Wire()).Face()
    tool = BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height+2)).Shape()
    after = machining._sub(reference, step_frame.transform(tool, pose))
    loss = abs(y-tip[1])*height/2
    measured = step_import._volume(reference)[0]-step_import._volume(after)[0]
    need(abs(measured-loss) < 1e-6, 'overlapping cut or material missing at trim')
    return after, loss, abs(target)


def _trial(source, raw, plan, report, pose, vertices):
    points = polygon_part._points(plan)
    dims = report['editable_mm']
    need(vertices and len(set(vertices)) == len(vertices), 'expected distinct vertices')
    changes, reference, loss = {}, source, 0.
    for i in vertices:
        key = f'vertex{i}.offset_x'
        need(key in dims, 'expected an editable X offset')
        reference, removed, changes[key] = _trim(reference, points, i-1, plan.length, pose)
        loss += removed
    # The editor gets no plan, placement or STEP.
    changed = editor.edit_many(raw, changes)
    row, world, tags, after = series228._observe(changed, polygon_part, pose, reference)
    need(tags == report['history']['result_bodies'] and after == {**dims, **changes},
         'changed stage order or unrelated dimension')
    return dict(target_mm=changes, removed_mm3=loss, **row), world


def measure(source, trim_x, control_x=None):
    """Check one or two independently edited copies. The control must defeat scalar tests."""
    original, _ = section_reader.recognize(source)
    raw, report = polygon_part.build(original)
    plan, _ = polygon_part.inspect(raw)
    pose = rounded_step._placement(original)
    stock = step_frame.transform(rounded_step.stored_solid(raw, report), pose)
    machining.compare(source, stock)
    result = dict(edges=len(plan.section), holes=len(plan.bores), native_edit_verified=False)
    result['trim'], left = _trial(source, raw, plan, report, pose, trim_x)
    if control_x is not None:
        result['control'], right = _trial(source, raw, plan, report, pose, control_x)
        v, c = step_import._volume(left)
        w, d = step_import._volume(right)
        need(abs(v-w) < 1e-6 and step_import._same(c, d)
             and step_import._same(step_import._bounds(left), step_import._bounds(right)),
             'control must preserve volume, centroid and bounds')
        differences = [abs(step_import._volume(step_import._cut(a, b))[0])
                       for a, b in ((left, right), (right, left))]
        need(min(differences) > 1e-6, 'control must change material in both directions')
        result['directed_differences_mm3'] = differences
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--trim-x', type=int, nargs='+', required=True, help='one-based vertex numbers')
    parser.add_argument('--control-x', type=int, nargs='+', help='different vertices with equal moments')
    args = parser.parse_args()
    try:
        with series228.quiet_step():
            result = measure(step_import.read_solid(args.source), args.trim_x, args.control_x)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
