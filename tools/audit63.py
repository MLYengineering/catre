"""K14 crossed controls and independent display measurements."""
import json
from math import dist, hypot, pi, sin

from catre.scope import need,read_graph
from tools.k14 import build,check,CASES,read_regions,Experiment


def controls(raw):
    e = Experiment(raw)
    regions = read_regions(raw)
    _,c,_ = read_graph(regions[23].payload)
    # Offsets are computed from the baseline layout, including the two active trailers.
    edits = dict(type_enum=e.base+e.rows[67].end-3,
                 length_status=e.base+e.rows[68].end-15,
                 active_height=e.base+e.nodes[68].payload+6,
                 top_parent=regions[23].offset+c[110].offset+16,
                 wall_parent=regions[23].offset+c[108].offset+16,
                 solver_id=e.base+e.rows[78].link_end-1-len(e.rows[78].data)+6)
    result = {}
    for name,p in edits.items():
        b = bytearray(raw)
        b[p] ^= 1
        try:
            check(bytes(b))
        except (ValueError, KeyError) as err:
            result[name] = dict(offset=p,reason=str(err))
        else:
            raise ValueError('accepted '+name)
    return result


def audit():
    from catpart.geometry.export import export_mesh_with_faces
    from examples.interop.mesh_centroid import measure
    from tools.centroid62 import vtk_volume
    cases = {}
    for name,(h,x,y,d) in CASES.items():
        raw = build(name)
        report = check(raw)
        _,vertices,triangles,_ = export_mesh_with_faces(raw)
        observed = measure(vertices,triangles)
        stock = {(i,j,z) for i in (-70,70) for j in (-40,40) for z in (0,h)}
        rim = set(vertices)-stock
        xy = {(i,j) for i,j,z in rim}
        need(len(vertices)==104 and stock<=set(vertices) and len(xy)==48 and
             all((i,j,0) in rim and (i,j,h) in rim and abs(hypot(i-x,j-y)-d/2)<1e-5
                 for i,j in xy),'independent paired rims')
        cut = 24*(d/2)**2*sin(pi/24)*h
        v = 140*80*h-cut
        center = [-cut*x/v,-cut*y/v,h/2]
        other = vtk_volume(raw)
        need(abs(observed['volume_mm3']-v)<.01 and abs(other-observed['volume_mm3'])<1e-5
             and dist(observed['centroid_mm'],center)<1e-5,'independent geometry mismatch')
        report.update(mesh=observed,vtk_mm3=round(other,6),polygon_mm3=v)
        cases[name] = report
    return dict(cases=cases,controls=controls(build('base')),native_observations=[])


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
