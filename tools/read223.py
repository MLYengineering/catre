"""One isolated H-223 reader process. Invoked by tools.bridge223."""
import json
from pathlib import Path
import sys


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def generate(folder, example):
    """Run H-221 on an entire STEP, then use the other bore as a control."""
    from catre import editor, step_export
    from tools import transfer221
    from tools.transfer175 import _prism, _bore, _cut

    source = folder/'source.step'
    if example == 'rectangle':
        solid = _cut(_prism(20, 10, 4, 80, 50, 5),
                     _bore(10, 4, 2, 10), _bore(30, 16, 2, 10))
        source.write_bytes(step_export._write(solid))
    elif example == 'signed':
        from tools.test_display218 import _plate
        source.write_bytes(step_export._write(_plate(2).local()))

    report, parts = transfer221.run(source)
    require(report['status'] == 'exact' and len(parts) == 1, 'need one exact H-221 route')
    route, = parts
    trial = report['routes'][route]
    require(trial['status'] == 'exact', 'nominal source')
    before, after = parts[route]
    other = {'hole1.diameter': 'hole2.diameter', 'bore1.diameter': 'bore2.diameter'}
    require(trial['driver'] in other, 'expected a first bore driver')
    second = other[trial['driver']]
    dims = editor.inspect(before)['editable_mm']
    require(dims.get(second) == trial['before_mm'], 'need two equal starting diameters')
    wrong = editor.edit(before, second, trial['after_mm'])
    for name, raw in [('base', before), ('edited', after), ('opposite', wrong)]:
        (folder/name).write_bytes(raw)
    return dict(route=route, **{k: trial[k] for k in (
        'local_center_mm', 'before_mm', 'after_mm', 'local_to_source_mm', 'original', 'edited')})


def positions(raw):
    # Check the two Hole sketches only. A free outline may use other constraints.
    from tools import solver77
    region = solver77.read_regions(raw)[16]
    graph = solver77.Sketches(region.payload, region.offset)
    result = []
    for sketch, use in graph.roles().items():
        if use['role'] != 'position':
            continue
        row = graph.inspect(sketch)
        result.append(dict(hole=use['operation'], sketch=sketch, xy=use['xy'], point=use['point'],
                           offsets=[dict(targets=d['targets'], length=d['length'], mm=d['mm'])
                                    for d in row['dimensions']]))
    return result


def specification(raw):
    from catre import sdk
    graph = sdk.decode(raw)

    def targets(serial, field):
        ref, = (r for r in graph.references if r.source == serial and r.field == field)
        require(not ref.conflict and not ref.stored_only and ref.targets, 'unresolved '+field)
        return ref.targets

    def child(parent, field, kind):
        serial, = targets(parent, field)
        obj = graph.node(serial)
        require(obj.kind == kind and obj.owner == parent, 'wrong owner of '+field)
        return obj

    rows = []
    for hole in (n.serial for n in graph.nodes if n.kind == 'Hole'):
        diameter = child(hole, 'Diameter', 'LENGTH')
        sketch = child(hole, 'Sketch', 'PRTSketch').serial
        support = child(sketch, 'AbsoluteAxis', 'SketchSupport').serial
        solid = child(hole, 'ResultOUT', 'Solid').serial
        previous, = targets(hole, 'ResultIN')
        offsets = []
        for n in graph.nodes:
            if n.owner != sketch or n.kind != 'ConstraintDYS':
                continue
            axis, point = targets(n.serial, 'elts')
            length = child(n.serial, 'values', 'LENGTH')
            require(length.role == 'Offset' and targets(n.serial, 'blocs') == (axis, point)
                    and targets(n.serial, 'father') == (sketch,), 'inconsistent distance')
            require(graph.node(axis).owner == support and graph.node(point).owner == sketch
                    and graph.node(point).kind == '2DPoint', 'foreign position target')
            offsets.append(dict(axis=graph.node(axis).kind, targets=[axis, point],
                                length=length.serial, mm=length.scalar.value))
        rows.append(dict(hole=hole, sketch=sketch, diameter=diameter.serial,
                         mm=diameter.scalar.value, solid=solid, previous=previous, offsets=offsets))
    return rows


def geometry(raw):
    from tools import brep206
    _, shape = brep206.shown(raw)
    row = brep206.summary(shape)
    require(not row['findings'] and row['shells'] == 1, 'unverified final shell')
    walls = [dict(face=tag, xy=s.origin[:2], axis=s.z, mm=2*s.radius)
             for tag, s in shape.surfaces.items() if s.kind == brep206.CYLINDER]
    return dict(faces=sorted(shape.surfaces), walls=walls,
                volume_mm3=row['volume_mm3'], centroid_mm=row['centroid_mm'])


def faces(raw):
    from tools import faces215
    part = faces215.Part(raw)
    stages = []
    for serial in part.part.rows:
        if part.part.kind(serial) == 'Hole':
            stage = part.trace(serial)
            require('faces' in stage['output'], 'missing Solid naming result')
            stages.append(dict(hole=serial, solid=stage['solid_serial'],
                               members=[[f['path'][-1], f['defining_serial']]
                                        for f in stage['output']['faces']]))
    return stages


def main():
    # -I excludes the invoking checkout. Each process loads exactly one pin.
    sys.path.insert(0, str(Path.cwd()))
    task, folder, *names = sys.argv[1:]
    folder = Path(folder)
    if task == 'generate':
        result = generate(folder, names[0])
    else:
        read = dict(writer=positions, sdk=specification, geometry=geometry, faces=faces)[task]
        result = {key: read((folder/key).read_bytes()) for key in names}
    (folder/(task+'.json')).write_text(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main()
