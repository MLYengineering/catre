"""Translate slotted plates. No external files are required for local edits or export."""
from . import machining, rounded_step, section_reader, slot_part, step_export, step_frame, step_import
from .mounting_io import publish
from .scope import need


def convert(source, destination):
    solid = step_import.read_solid(source)
    plan, _ = section_reader.recognize(solid)
    raw, report, saved = slot_part._build(plan)
    check = machining.compare(solid, step_frame.transform(saved, rounded_step._placement(plan)))
    check.update(local_to_source_mm=plan.pose, history_inferred=True)
    publish(destination, raw)
    return dict(report, step=check, catpart_written=True)


def _anchors(plan):
    """Keep each virtual corner, drilling and slot axis fixed during resizing."""
    return (tuple((c.xy, c.radius > 0) for c in plan.section), plan.length, tuple(b.center for b in plan.bores),
            tuple((s.start, s.end) for s in plan.slots))


def export(raw, place_like):
    plan, report, saved = slot_part._inspect(raw)
    placement = rounded_step._placement(plan)
    unchanged = False
    if place_like is not None:
        source = step_import.read_solid(place_like)
        original, _ = section_reader.recognize(source)
        base = slot_part._local(original)
        need(_anchors(base) == _anchors(plan), 'incompatible placement reference')
        placement = rounded_step._placement(original)
        unchanged = base == plan
    world = step_frame.transform(saved, placement)
    data = step_export._write(world)
    restored = step_import._load_step(data)
    check = machining.compare(world, restored)
    check.update(local_to_output_mm=step_frame.matrix(placement), placement_reference_checked=unchanged)
    if unchanged:
        check['source_round_trip_mm3'] = machining.compare(source, restored)['symmetric_difference_mm3']
    return data, dict(step=check, structure=report['structure'], history_exported=False, native_edit_verified=False)
