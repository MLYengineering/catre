"""H-144. Optional checks on generated parts with CadQuery and the pinned mesh reader."""
import argparse
from hashlib import sha256
import json
from math import dist, pi, sin
from pathlib import Path

from catre.mounting_io import load
from catre.scope import need
from examples.interop.mesh_centroid import measure
from tools import consistency143, package127, pairs144
from tools.audit74 import reconstruction
from tools.bore56 import trims

# Number of faces on each successive result shell in the controlled layouts.
FACES = {
    'K5.7': (6, 11), 'K5.13': (6, 9), 'K13': (6, 9), 'K14': (6, 8),
    'K15': (6, 12), 'K16': (6, 9), 'K18': (6, 9, 11), 'K19': (6, 9, 11),
    'K20': (6, 9, 11),
}


def check(raw, family, expected):
    """Sew all CGM stages. Compare final moments and account for 48-sided display rims."""
    from catpart.geometry.export import export_mesh_with_faces

    need(family in FACES and len(FACES[family]) == expected['shapes'], 'unexpected shape count')
    solids = reconstruction(raw, face_counts=FACES[family])
    volume = expected['volume_mm3']
    center = expected['centroid_mm']
    dv = abs(solids[-1].Volume()-volume)
    dc = dist(solids[-1].Center().toTuple(), center)
    need(dv < 1e-6 and dc < 1e-6, 'CGM moments disagree with prediction')

    # Each inscribed 48-gon removes slightly less material than its analytic
    # cylinder. The extra material has the same center as that segment.
    first = [x*volume for x in center]
    for wall in trims(raw):
        lo, hi = wall['trim_z']
        gain = (pi-24*sin(pi/24))*wall['radius']**2*(hi-lo)
        volume += gain
        for i, x in enumerate((*wall['xy'], (lo+hi)/2)):
            first[i] += gain*x
    report, vertices, triangles, _ = export_mesh_with_faces(raw)
    need(report['quality']['status'] == 'complete' and not report['warnings']
         and all(report['mesh'][k] for k in ('manifold', 'closed', 'oriented')), 'display quality')
    mesh = measure(vertices, triangles)
    mv = abs(mesh['volume_mm3']-volume)
    mc = dist(mesh['centroid_mm'], [x/volume for x in first])
    need(mv < .01 and mc < 1e-5, 'display moments disagree with polygon prediction')
    return dict(cgm_stages=len(solids), cgm_volume_error_mm3=dv, cgm_center_error_mm=dc,
                triangles=len(triangles), mesh_volume_error_mm3=mv, mesh_center_error_mm=mc)


def audit(folder):
    """Compare regenerated candidates with the reviewed table, never tester returns."""
    frozen = json.loads(pairs144.FROZEN.read_text(encoding='utf8'))
    need(json.loads((folder/'manifest.json').read_text(encoding='utf8')) == frozen,
         'wrong manifest')
    rows = {}
    for case, row in frozen['cases'].items():
        family = row['family']
        for role in ('original', 'edited'):
            expected = row[role]
            name = expected['file']
            path = folder/name
            need(not path.is_symlink(), 'file link')
            raw = load(path)
            need(sha256(raw).hexdigest() == expected['sha256'], 'unexpected input '+name)
            if family in FACES:
                result = check(raw, family, expected)
                if family in ('K14', 'K18', 'K19', 'K20'):
                    hole = consistency143.inspect(raw)
                    need(hole['status'] == 'agree', 'through Hole disagreement '+case)
                    result['through_hole'] = hole['status']
            else:
                design = package127.source(family, edited=role == 'edited')
                observed = package127.measure(raw, design, solid=True, mesh=True)
                need(all(observed[k] == expected[k] for k in ('shapes', 'volume_mm3', 'centroid_mm')),
                     'H-127 measurements changed')
                result = dict(tool_stages=observed['cgm_stages_checked'], **observed['display'])
            rows[name] = result
    return rows


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    print(json.dumps(audit(cli.parse_args().folder), indent=2, allow_nan=False))
