"""H-141. Compare the direct K20 edit before invoking the fresh-build oracle."""
import argparse
import json
from math import dist, sin, tau
from struct import pack

from catre.check_document import read_regions
from catre.scope import need
from tools import audit74, audit79, bore56, display141, height141, k20, reader141, solid141
from tools.motion115 import Geometry

CASES = {k: v[3:5] for k, v in k20.CASES.items()}
CASES.update(positive=(30.125, 23.75), coincident=(27, -25))


def build(name, height):
    identity = (k20.Identity(1797811200, 19001) if name in k20.CASES
                else k20.Identity(1797811201, 25734, line_id=8000))
    plate = k20.Plate(k20.Block(180, 100, height), 15, 10)
    return k20.create(plate, k20.Through(*CASES[name], 10), identity, positioned=True)


def controls(raised):
    """Two deliberately inconsistent copies of the raised base. Never save them."""
    fields, (_, sketch, info, _) = height141._model(raised, 27)
    walls = bore56.trims(raised)
    wall, = [w for w in walls if w['tag'] == info['sites']['wall'][0]]
    entry, exit_ = wall['faces'][0]['curves']
    geo = Geometry(read_regions(raised))
    a, b = geo.end[entry]-24, geo.end[exit_]-24
    need((fields[a], fields[b]) == ('negative_half', 'half'), 'control trim signs')
    crossed = bytearray(raised)
    crossed[a:a+8], crossed[b:b+8] = raised[b:b+8], raised[a:a+8]
    d, = [v for v in sketch['dimensions'] if v['targets'][0] == sketch['axes'][1]]
    lo, hi = d['span']
    need(raised[lo:hi] == pack('<d', 25), 'expected 25 mm Y distance')
    return bytes(crossed), raised[:lo]+pack('<d', 27)+raised[hi:]


def _mesh(raw, raised, xy):
    from catpart.geometry.export import export_mesh_with_faces

    readings = []
    for trial, height in ((raw, 25), (raised, 27)):
        data = audit74.display(trial, height, 30, 10, *xy, 10)
        need(dist(audit79.center(data, height, 10, True), xy) < .0002, 'mesh position')
        readings.append(data['volume_mm3'])
    a, b = [export_mesh_with_faces(r) for r in (raw, raised)]
    need(a[0]['quality']['status'] == b[0]['quality']['status'] == 'complete'
         and a[2] == b[2] and [(x, y, 27 if z == 25 else z) for x, y, z in a[1]] == b[1],
         'mesh connectivity or position')
    gain = readings[1]-readings[0]
    need(abs(gain-(36000-48*25*sin(tau/48))) < .001, 'polygonal gain')
    return dict(vertices=len(b[1]), triangles=len(b[2]), gain_mm3=round(gain, 6))


def trial(name, *, solid=False, mesh=False, cadmpeg=None, step=None):
    raw = build(name, 25)
    raised = height141._project(raw, 25, 27)
    height141.verify(raw, raised)
    fields, (xy, sketch, _, _) = height141._model(raised, 27)
    need(xy == CASES[name], 'unexpected signed center')
    regions = read_regions(raw), read_regions(raised)
    changed = {str(i): sum(a != b for a, b in zip(left.payload, regions[1][i].payload, strict=True))
               for i, left in regions[0].items() if left != regions[1][i]}
    need(set(changed) == {'16', '20', '36'}, 'unrelated region')
    row = dict(xy_mm=list(xy), offsets_mm=[d['mm'] for d in sketch['dimensions']],
               model_fields=len(fields), display_fields=len(display141._plan(raw, 25, 27)),
               changed_bytes=changed, exact_undo=True)
    bad = controls(raised) if name == 'base' else None
    if bad:
        for copy in bad:
            try:
                height141.verify(raw, copy)
            except ValueError:
                continue
            raise ValueError('accepted inconsistent control')
        row['refused'] = ['crossed_trims', 'wrong_y_distance']
    if solid:
        row['solid'] = solid141.compare(raw, raised, xy)
        if bad:
            # H-074 re-sews the cylinder using the sorted trim heights.
            need(solid141.compare(raw, bad[0], xy) == row['solid'], 'crossed solid changed')
            row['crossed_solid_distinguished'] = False
    if step:
        row['step'] = solid141.step(step, raised, xy)
    if mesh:
        row['mesh'] = _mesh(raw, raised, xy)
    if cadmpeg:
        row['cadmpeg'] = reader141.compare(cadmpeg, raw, raised, xy, controls=bad)
    # This is deliberately last. No result or field location above comes from it.
    need(raised == build(name, 27), 'different cold build')
    return dict(row, exact_cold_build=True)


def report(**options):
    return dict(hypothesis='H-141', native_edit_verified=False, stock_mm=[25, 27],
                cases={name: trial(name, **options) for name in CASES})


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--solid', action='store_true', help='check three sewn solids with CadQuery')
    cli.add_argument('--mesh', action='store_true', help='compare pinned Python reader and VTK')
    cli.add_argument('--cadmpeg', help='trusted cadmpeg 1fed334 build for sketch links')
    cli.add_argument('--step', help='trusted STEP-enabled cadmpeg 0.7.15 build')
    print(json.dumps(report(**vars(cli.parse_args())), indent=2, allow_nan=False))
