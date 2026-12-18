"""Optional VTK cross-check of PLY exported by unmodified catpart-parser 231d154."""
import json,sys,subprocess,tempfile
from pathlib import Path
from hashlib import sha256

def verify(root,report):
    import vtk
    src=Path(__file__).resolve().parents[1]/'work/upstream/src'
    with tempfile.TemporaryDirectory() as td:
        for code,entry in report['files'].items():
            part=root/'CATPart'/(code+'.CATPart')
            if sha256(part.read_bytes()).hexdigest()!=entry['sha256']:raise ValueError('release digest')
            ply=Path(td)/(code+'.ply')
            cmd=[sys.executable,'-I','-c',
                 'import sys; sys.path.insert(0,sys.argv.pop(1)); from catpart.cli import main_export; sys.exit(main_export())',
                 str(src),str(part),'-o',str(ply)]
            meta=json.loads(subprocess.check_output(cmd,timeout=60))
            if meta['warnings'] or meta['degenerate_triangle_count']:raise ValueError('export warning')
            reader=vtk.vtkPLYReader()
            reader.SetFileName(str(ply))
            reader.Update()
            g=reader.GetOutput()
            if g.GetNumberOfPolys()!=entry['probe']['triangles']:raise ValueError('triangle count')
            edges=vtk.vtkFeatureEdges()
            edges.SetInputData(g)
            edges.BoundaryEdgesOn()
            edges.NonManifoldEdgesOn()
            edges.FeatureEdgesOff()
            edges.ManifoldEdgesOff()
            edges.Update()
            if edges.GetOutput().GetNumberOfCells():raise ValueError('invalid edge')
            mp=vtk.vtkMassProperties()
            mp.SetInputData(g)
            mp.Update()
            vol=mp.GetVolume()
            if abs(vol-entry['probe']['mesh_volume_mm3'])>=.001:raise ValueError('mesh volume')
            if tuple(g.GetBounds())!=(-70.,70.,-40.,40.,0.,16.):raise ValueError('part size')
            entry['ply_check']=dict(vtk=vtk.vtkVersion.GetVTKVersion(),volume_mm3=vol,boundary_and_nonmanifold_edges=0)
    return report

if __name__=='__main__':
    print(json.dumps(verify(Path(sys.argv[1]),json.loads(Path(sys.argv[2]).read_text())),indent=2))
