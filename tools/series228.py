"""Rebuild a whole STEP part and check the last through Hole in a long series.

No source modification or CAD output. Use catre import-step for the document.
"""
import argparse
import json
from contextlib import contextmanager
from math import dist
from pathlib import Path

from catre import cgm_check, editor, machining, polygon_part, rounded_part, rounded_step
from catre import section_reader, signed_reference, step_export, step_frame, step_import as step
from catre.check_document import read_regions
from catre.scope import need
from tools.transfer221 import _recut


def _prefix(before, after, tags):
    """Compare every CGM allocation through the penultimate result, including tool bodies."""
    def records(raw):
        book = cgm_check.objects(read_regions(raw)[20].payload)
        return {key: obj for key, obj in book.items() if key <= tags[-2]}

    old = records(before)
    need(tags[-2] in old and old == records(after), 'earlier stored result changed')
    return len(old)


def _observe(raw, reader, pose, expected):
    plan, report = reader.inspect(raw)
    history = report['history']
    stages = report.get('stages')
    if stages is None:
        stages = signed_reference.compare_stages(raw, plan, history['result_bodies'])
    local = rounded_step.stored_solid(raw, report)
    world = step_frame.transform(local, pose)
    row = machining.compare(expected, world)
    reread = step._load_step(step_export._write(world))
    check = machining.compare(expected, reread)
    display = report['display']
    row.update(step_difference_mm3=check['symmetric_difference_mm3'],
               stage_differences_mm3=[s['symmetric_difference_mm3'] for s in stages],
               face_counts=history['face_counts'], samples=display['samples'],
               triangles=display['triangles'], normals=display['normals'],
               max_sag_mm=display['max_sag_mm'])
    return row, world, history['result_bodies'], report['editable_mm']


def _other(source, pose, plan, target, changed):
    """A same-diameter bore at another center gives the same scalar mass gain."""
    for i, b in enumerate(plan.bores[:-1], 1):
        if b.diameter != plan.bores[-1].diameter:
            continue
        wrong = _recut(source, pose, b.center, plan.length, b.diameter, target)
        v, c = step._volume(wrong)
        actual, center = step._volume(changed)
        need(abs(v-actual) <= max(1e-6, actual*1e-10), 'wrong-hole volume control')
        need(not step._same(c, center), 'centroid did not distinguish equal-volume control')
        return dict(bore=i, volume_delta_mm3=abs(v-actual), centroid_delta_mm=dist(c, center))
    return None


def measure(source):
    """The editor sees only document bytes, the key and the target."""
    plan, _ = section_reader.recognize(source)
    n = len(plan.bores)
    need(5 <= n <= 7 and isinstance(plan.section, tuple), 'expected five to seven bores')
    if all(c.radius == 0 for c in plan.section):
        reader = polygon_part
        raw, _ = reader.build(plan)
        route = 'polygon'
    else:
        reader = rounded_part
        raw, _ = reader.build(plan, constrain_outline=True)
        route = 'rounded'
    pose = rounded_step._placement(plan)
    initial, _, tags, dims = _observe(raw, reader, pose, source)
    bore = plan.bores[-1]
    driver = f'bore{n}.diameter'
    need(len(tags) == n+1 and dims[driver] == bore.diameter, 'missing result or diameter')
    target = round(.9*bore.diameter, 9)
    edited = editor.edit(raw, driver, target)
    recut = _recut(source, pose, bore.center, plan.length, bore.diameter, target)
    final, world, final_tags, after = _observe(edited, reader, pose, recut)
    need(final_tags == tags and after == {**dims, driver: target}, 'unexpected edit or stage order')
    return dict(route=route, holes=n, driver=driver, before_mm=bore.diameter, after_mm=target,
                local_center_mm=bore.center, original=initial, edited=final,
                unchanged_cgm_records=_prefix(raw, edited, tags),
                wrong_hole=_other(source, pose, plan, target, world), native_edit_verified=False)


@contextmanager
def quiet_step():
    """Keep the CLI JSON free of the kernel's STEP transfer statistics."""
    from OCP.Message import Message, Message_Gravity
    printers = [(p, p.GetTraceLevel()) for p in Message.DefaultMessenger_s().Printers()]
    try:
        for printer, _ in printers:
            printer.SetTraceLevel(Message_Gravity.Message_Fail)
        yield
    finally:
        for printer, level in printers:
            printer.SetTraceLevel(level)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    try:
        with quiet_step():
            result = measure(step.read_solid(args.source))
        print(json.dumps(result, indent=2, allow_nan=False))
    except (OSError, ValueError, ImportError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
