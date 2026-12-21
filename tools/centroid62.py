"""Check catpart-parser vertices against polygon moments and VTK mass properties."""
from hashlib import sha256
import json
from math import dist, pi, sin

from catre.scope import need
from examples.interop.mesh_centroid import compare
from tools.k13 import CASES, build


def vtk_volume(raw):
    from catpart.geometry.export import export_mesh_with_faces
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
    from vtkmodules.vtkFiltersCore import vtkMassProperties
    _,v,t,_ = export_mesh_with_faces(raw)
    points = vtkPoints()
    points.SetDataTypeToDouble()
    for p in v:
        points.InsertNextPoint(*p)
    polys = vtkCellArray()
    for tri in t:
        polys.InsertNextCell(3,tri)
    data = vtkPolyData()
    data.SetPoints(points)
    data.SetPolys(polys)
    mass = vtkMassProperties()
    mass.SetInputData(data)
    mass.Update()
    return mass.GetVolume()


def run():
    base = build('base')
    out = {}
    for case,h in CASES.items():
        raw = build(case)
        row = compare(base if case!='base' else build('deeper'),raw)
        cut = 24*(h.diameter/2)**2*sin(pi/24)*h.depth
        v = 179200-cut
        expected = [-cut*h.x/v,-cut*h.y/v,(179200*8-cut*h.depth/2)/v]
        b = row['mesh_b']
        other = vtk_volume(raw)
        need(abs(b['volume_mm3']-v)<.01 and abs(other-b['volume_mm3'])<1e-5 and
             dist(b['centroid_mm'],expected)<1e-5,'independent measurement disagreement')
        row.update(sha256=sha256(raw).hexdigest(),vtk_mm3=round(other,6),
                   from_case='base' if case!='base' else 'deeper',polygon_center_mm=expected)
        out[case] = row
    return out


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
