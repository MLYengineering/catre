"""Opt-in conversion of a rounded or straight-sided prism in the local Pad frame."""
from . import machining, polygon_part, rounded_part, section_reader, section_solid
from . import step_export, step_frame, step_import
from .check_document import read_regions
from .mounting_io import publish
from .scope import need


def stored_solid(raw, report):
    """Build from the selected final shell. No design parameters or STEP curves are used."""
    tag = report['history']['result_bodies'][-1]
    result = section_solid.read(read_regions(raw)[20].payload, tag)
    return section_solid.solid_from_readback(result)


def _placement(plan):
    from OCP.gp import gp_Trsf
    pose = gp_Trsf()
    pose.SetValues(*(item for row in plan.pose for item in row))
    return pose


def convert(source, destination, *, tangencies=False, constrain_outline=False, polygon=False):
    """Recognize in a local frame and compare the emitted shell in the original pose."""
    solid = step_import.read_solid(source)
    plan, _ = section_reader.recognize(solid, rectangular=not polygon)
    if polygon:
        need(not tangencies and not constrain_outline, 'unexpected rounded options')
        raw, report = polygon_part.build(plan)
    else:
        raw, report = rounded_part.build(plan, tangencies=tangencies, constrain_outline=constrain_outline)
    stored = stored_solid(raw, report)
    comparison = machining.compare(solid, step_frame.transform(stored, _placement(plan)))
    comparison.update(local_to_source_mm=plan.pose, history_inferred=True)
    publish(destination, raw)
    return dict(report, step=comparison, catpart_written=True)


def export(raw, place_like, *, polygon=False):
    """Transfer the verified saved solid to STEP. Restore placement only with matching anchors."""
    reader = polygon_part if polygon else rounded_part
    plan, report = reader.inspect(raw)
    solid = stored_solid(raw, report)
    machining.compare(plan.local(), solid)
    placement = _placement(plan)
    unchanged = False
    if place_like is not None:
        source = step_import.read_solid(place_like)
        original, _ = section_reader.recognize(source, rectangular=not polygon)
        footprint = lambda p: sorted(c.xy for c in p.section)
        need(not original.slots and not original.recesses and type(original.section) is tuple
             and all(c.radius == 0 if polygon else c.radius > 0 for c in original.section)
             and footprint(original) == footprint(plan)
             and all(b.axis == 2 and b.span is None for b in original.bores)
             and sorted(b.center for b in original.bores) == sorted(b.center for b in plan.bores),
             'incompatible placement reference')
        placement = _placement(original)
        unchanged = (sorted((b.center, b.diameter) for b in plan.bores) ==
                     sorted((b.center, b.diameter) for b in original.bores) and
                     plan.length == original.length and
                     sorted((c.xy, c.radius) for c in plan.section) ==
                     sorted((c.xy, c.radius) for c in original.section))
    world = step_frame.transform(solid, placement)
    data = step_export._write(world)
    restored = step_import._load_step(data)
    comparison = machining.compare(world, restored)
    comparison.update(local_to_output_mm=step_frame.matrix(placement), placement_reference_checked=unchanged)
    if unchanged:
        check = machining.compare(source, restored)
        comparison['source_round_trip_mm3'] = check['symmetric_difference_mm3']
    return data, dict(step=comparison, structure=report['structure'], history_exported=False,
                      native_edit_verified=False)
