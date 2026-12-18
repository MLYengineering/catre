"""Inspect own R21 parts with matched controls. Synthetic control files are temporary."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from audit_scope import read_streams
from audit_blend_edges import survey
from audit_sketch_plane import inspect
from audit_sketch_points import measure
from catre.check_document import read_regions
from catre.reader_audit import compare_window
from catre.scope import need
from reader_check import screen


def local(raw, solid):
    streams = read_streams(raw)
    p, c, g = (streams[k][0] for k in ('CATPrtCont', 'CGMGeom', 'CATMFBRP'))
    profiles = inspect(p, c, g)
    points = measure(p)
    blends = survey(c)['comparable']
    axial = [e for x in blends for e in x['edges'] if e['mode'] == 1]
    result = dict(sketch_plane_links=profiles, four_line_profiles=points, blend_edges=axial,
                  flags=[], rectangle_test='outside_scope')
    if any(not q['matched'] for q in profiles.values()):
        result['flags'].append('sketch_support_identity')
    if any(e['carrier'] != 37 for e in axial):
        result['flags'].append('blend_axial_carrier')
    try:
        from catre.k5 import read_window
        read_window(p)
    except ValueError as exc:
        result['scope_reason'] = str(exc)
    else:
        result['rectangle_test'] = compare_window(p, c, g, solid)
        if result['rectangle_test']['consistent'] is False:
            result['flags'].append('cross_representation_mismatch')
    return result


def controls(first, other, reader):
    a, b = first.read_bytes(), other.read_bytes()
    ra, rb = read_regions(a), read_regions(b)
    result = {}
    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / 'control.CATPart'
        for role, k in [('spec', 16), ('cgm', 20), ('display', 36)]:
            x, y = ra[k], rb[k]
            need(len(x.payload) == len(y.payload) and x.payload != y.payload, 'incompatible pair')
            off, end = x.offset, x.offset+len(x.payload)
            mixed = a[:off] + y.payload + a[end:]
            need(read_regions(mixed)[k].payload == y.payload, 'swap failed')
            path.write_bytes(mixed)
            result[role] = dict(region=k, byte_span=[off, end], **screen(path, reader, local))
    return result


def audit(folder, series):
    exe = shutil.which('cadmpeg')
    need(exe is not None, 'cadmpeg missing')
    rows = {}
    for path in sorted(folder.glob('*.CATPart')) + sorted(series.glob('ref_*.CATPart')):
        need(path.stem not in rows, 'duplicate name')
        rows[path.stem] = screen(path, exe, local)
    controls_data = controls(folder/'K5_2.CATPart', series/'ref_12.CATPart', exe)
    return dict(binary_sha256=hashlib.sha256(Path(exe).read_bytes()).hexdigest(),
                parts=rows, controls=controls_data)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('folder', type=Path)
    args.add_argument('series', type=Path)
    values = args.parse_args()
    print(json.dumps(audit(values.folder, values.series), indent=2, allow_nan=False))
