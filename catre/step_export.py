"""Rebuild one verified R21 plate as analytic STEP. The neutral file carries geometry only."""
from io import BytesIO
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import generator, step_import, structure_check
from .mounting_io import load
from .scope import need
from .step_frame import matrix, transform


def _write(shape):
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    writer = STEPControl_Writer()
    need(writer.Transfer(shape, STEPControl_AsIs) == IFSelect_RetDone, 'STEP transfer failed')
    buffer = BytesIO()
    need(writer.WriteStream(buffer) == IFSelect_RetDone, 'STEP write failed')
    return buffer.getvalue()


def _prepare(raw, place_like):
    try:
        from OCP.gp import gp_Trsf
        from OCP.Standard import Standard_Failure
    except ImportError as exc:
        raise ValueError('STEP export requires cadquery-ocp') from exc

    from . import machining, polygon_part, rounded_part, signed_part, slot_spec
    from .check_document import read_regions
    from .spec_stream import parse

    try:
        regions = read_regions(raw)
        if 16 in regions:
            from . import rounded_step
            stream = parse(regions[16].payload)
            if slot_spec.matches(stream):
                from . import slot_step
                return slot_step.export(raw, place_like)
            if polygon_part.matches(stream):
                return rounded_step.export(raw, place_like, polygon=True)
            if signed_part.matches(stream):
                need(place_like is None, 'signed section export requires the local Pad frame')
                plan, report = signed_part.inspect(raw)
                solid = rounded_step.stored_solid(raw, report)
                data = _write(solid)
                comparison = machining.compare(solid, step_import._load_step(data))
                comparison.update(local_to_output_mm=plan.pose, placement_reference_checked=False)
                return data, dict(step=comparison, structure=report['structure'],
                                  history_exported=False, native_edit_verified=False)
            if rounded_part.matches(stream):
                return rounded_step.export(raw, place_like)
    except (Standard_Failure, RuntimeError, OverflowError, KeyError, IndexError) as exc:
        raise ValueError('could not verify STEP export') from exc
    design, measured = generator.inspect(raw)
    structure = structure_check.check(raw)
    placement = gp_Trsf()
    reference = None
    try:
        if place_like is not None:
            reference = step_import.read_solid(place_like)
            original, info = step_import.recognize(reference, normalize=True)
            # Keep the footprint, the support and signed hole positions as
            # anchors. Thickness, diameters and cut depths can be edited.
            a, b = original.stock, design.stock
            need(step_import._same((a.width, a.depth), (b.width, b.depth))
                 and type(original.recess) is type(design.recess)
                 and bool(original.floor_slot) == bool(design.floor_slot)
                 and len(original.holes) == len(design.holes)
                 and all(type(h) is type(k) and step_import._same((h.x, h.y), (k.x, k.y))
                         for h, k in zip(original.holes, design.holes)), 'incompatible placement reference')
            placement.SetValues(*(v for row in info['local_to_source_mm'] for v in row))

        target = step_import._rebuild(design)
        world = transform(target, placement)
        data = _write(world)
        transferred = step_import._load_step(data)
        local = transform(transferred, placement.Inverted())
        planes, walls, count = step_import._faces(local)
        comparison = step_import._verify(local, design, planes, walls, count, step_import._bounds(local))
        tol = comparison['volume_tolerance_mm3']
        solid = measured['solid']
        need(abs(solid['volume_mm3']-comparison['volume_mm3']) <= tol and
             step_import._same(solid['centroid_mm'], comparison['centroid_mm']), 'STEP and CATPart disagree')
        comparison.update(local_to_output_mm=matrix(placement), placement_reference_checked=False)
        if reference is not None and original.geometry() == design.geometry():
            # Compare the exported STEP directly to the incoming file in its own frame.
            diff = step_import._residual(reference, transferred) + step_import._residual(transferred, reference)
            need(diff <= tol, 'restored STEP disagrees with placement reference')
            comparison.update(placement_reference_checked=True, source_round_trip_mm3=diff)
        comparison.pop('history_inferred')
        return data, dict(step=comparison, structure=structure, history_exported=False, native_edit_verified=False)
    except (Standard_Failure, RuntimeError, OverflowError) as exc:
        raise ValueError('could not verify STEP export') from exc


def convert(source, destination, *, place_like=None):
    """Emit a new file only after re-reading and checking the STEP transfer."""
    source, destination = Path(source), Path(destination)
    need(not source.is_symlink(), 'use a regular input')
    check_destination(destination)
    data, report = _prepare(load(source), place_like)
    publish(destination, data)
    return report


def check_destination(destination):
    need(destination.suffix.lower() in ('.step', '.stp') and not destination.exists()
         and not destination.is_symlink(), 'expected an unused STEP destination')


def publish(destination, data):
    check_destination(destination)
    temp = NamedTemporaryFile(dir=destination.parent, prefix='.catre-', delete=False)
    try:
        with temp:
            if temp.write(data) != len(data):
                raise OSError('incomplete STEP write')
            temp.flush()
            os.fsync(temp.fileno())
        os.link(temp.name, destination)
    finally:
        os.unlink(temp.name)
