"""Cross-check K18 against two R21 saves, analytical CGM, display and STEP."""
from hashlib import sha256
import json
from math import dist, hypot, pi, sin
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from catre.cgm_check import objects,check_solid
from catre.check_document import read_regions
from catre.scope import need,read_graph
from catre.results import roster
from examples.interop.mesh_centroid import measure
from tools import k18,lineage70
from tools.bore56 import trims
from tools.centroid62 import vtk_volume
from tools.mixed55 import Experiment
from tools.reader_check import screen
from tools.roster48 import DEV


def normalized(raw):
    """Retain history edges, roles, flags and target class. Discard local addresses."""
    r = read_regions(raw)
    scopes,cells,_ = read_graph(r[23].payload)
    book = objects(r[20].payload)
    last = Experiment(raw).chain[-1].result
    visible = [s for s in scopes.values() if s.flag]
    need([s.feature for s in visible]==[9,11,13,last] and
         r[26].payload==roster([s.body for s in visible]),'visible roster')
    shape = {i:(s.marker,s.feature,s.nodes,s.inputs,s.extra,book[s.body][0])
             for i,s in scopes.items()}
    lineage = {i:(c.owner,c.parents,c.details[:-5],c.details[-1],
                  book[int.from_bytes(c.details[-5:-1],'little')][0]) for i,c in cells.items()}
    return shape,lineage,{i:s.flag for i,s in scopes.items()},last


def reference(folder):
    a,b,flags,last = normalized(k18.build('base'))
    samples = {}
    for digest,_,_ in DEV[3:5]:
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'wrong dev input')
        e = Experiment(raw)
        programs = k18.replay(e,e.run()['records'])
        x,y,native_flags,native_last = normalized(raw)
        need(list(a.items())==list(x.items())[:len(a)] and list(b.items())==list(y.items())[:len(b)],
             'history mismatch')
        diff = [i for i,v in flags.items() if native_flags[i]!=v]
        need(diff==[166] and last==102 and native_last!=last,'visibility exception')
        samples[digest] = dict(programs=programs,scopes=len(a),cells=len(b),
                               visibility_difference=diff,terminal_solid=native_last)
    return samples


def reconstruction(raw):
    """Sew Pad faces and subtract measured cylindrical trims in history order."""
    import cadquery as cq
    regions = read_regions(raw)
    graph = read_graph(regions[23].payload)[0]
    faces = [cq.Face.makeFromWires(cq.Wire.makePolygon(p,close=True))
             for p in check_solid(regions[20].payload,graph[54].body)]
    shapes = [cq.Solid.makeSolid(cq.Shell.makeShell(faces))]
    walls = {w['tag']:w for w in trims(raw)}
    for stage in lineage70.trace(raw)['stages']:
        row, = [v for v in stage['faces'] if v['role']=='wall']
        w = walls[row['surface']]
        lo,hi = w['trim_z']
        cut = cq.Solid.makeCylinder(w['radius'],hi-lo,(*w['xy'],lo))
        shapes.append(shapes[-1].cut(cut))
    need(all(s.isValid() and len(s.Solids())==1 for s in shapes),'invalid CGM reconstruction')
    return shapes


def display(raw,h,x,z,d,u,v):
    from catpart.geometry.export import export_mesh_with_faces
    _,vertices,triangles,groups = export_mesh_with_faces(raw)
    stock = {(i,j,k) for i in (-90,90) for j in (-50,50) for k in (0,h)}
    need(len(vertices)==200 and len(groups)==11 and stock<=set(vertices),'display stock')
    rest = set(vertices)-stock
    for cx,r,top in [(x,d/2,z),(u,v/2,h)]:
        rim = {(i,j,k) for i,j,k in rest if abs(hypot(i-cx,j+25)-r)<1e-5}
        xy = {(i,j) for i,j,k in rim}
        need(len(xy)==48 and rim=={(i,j,k) for i,j in xy for k in (0,top)},
             'mismatched display rim')
        rest -= rim
    need(not rest,'extra points')
    mesh = measure(vertices,triangles)
    vtk = vtk_volume(raw)
    scale = 24*sin(pi/24)/4
    first,last = scale*d*d*z,scale*v*v*h
    volume = 18000*h-first-last
    center = [-(first*x+last*u)/volume,25*(first+last)/volume,h/2+first*(h-z)/2/volume]
    need(abs(vtk-mesh['volume_mm3'])<1e-5 and abs(vtk-volume)<.01 and
         dist(center,mesh['centroid_mm'])<1e-5,'display moments')
    return dict(mesh,groups=len(groups),vtk_mm3=vtk)


def audit(folder):
    import cadquery as cq
    exe = shutil.which('cadmpeg')
    need(exe,'cadmpeg required')
    source = reference(folder)
    results = {}
    with TemporaryDirectory() as tmp:
        for case,args in k18.CASES.items():
            raw = k18.build(case)
            row = k18.check(raw)
            h,x,z,d,u,v = args
            # Construct separate references from the trial dimensions.
            plate = cq.Workplane('XY').rect(180,100).extrude(h)
            blind = plate.cut(cq.Workplane('XY').center(x,-25).circle(d/2).extrude(z))
            final = blind.cut(cq.Workplane('XY',origin=(u,-25,-1)).circle(v/2).extrude(h+2))
            deltas = []
            for shape,target in zip(reconstruction(raw),(plate,blind,final),strict=True):
                target = target.val()
                pieces = (target.cut(shape),shape.cut(target))
                delta = sum(abs(p.Volume()) for part in pieces for p in part.Solids())
                need(all(part.isValid() for part in pieces) and delta<1e-6 and
                     abs(shape.Volume()-target.Volume())<1e-6,'CGM disagreement')
                deltas.append(delta)
            path = Path(tmp)/(case+'.CATPart')
            path.write_bytes(raw)
            step = path.with_suffix('.step')
            cq.exporters.export(final.val(),str(step))
            result = screen(path,exe,reference=step)
            need(result['geometry']=='one_valid_step_solid' and result['reference']['match']
                 and result['occt']['faces']==11,'STEP disagreement '+case)
            row.update(display=display(raw,*args),cgm_delta_mm3=deltas,
                       step=result['occt'],reader=result['cadmpeg']['generator'],
                       losses=result['cadmpeg']['losses'],delta_mm3=result['reference']['symmetric_difference_mm3'])
            results[case] = row
        wrong = screen(Path(tmp)/'base.CATPart',exe,reference=Path(tmp)/'move_first.step')
        need(not wrong['reference']['match'] and wrong['reference']['symmetric_difference_mm3']>0
             and results['base']['step']['volume_mm3']==results['move_first']['step']['volume_mm3'],
             'lost displacement control')
    raw = k18.build('base')
    return dict(samples=source,cases=results,controls=lineage70.controls(raw,lineage70.trace(raw)),
                wrong_center_delta_mm3=wrong['reference']['symmetric_difference_mm3'])


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
