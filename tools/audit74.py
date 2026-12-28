"""Reconstruct K19 directly from stored CGM faces, then check display and STEP."""
import json
from math import acos, dist, hypot, pi, sin, sqrt
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from catre.cgm_check import counted, decode_targets, face_cycles, lift, objects, payload
from catre.check_document import read_regions
from catre.circle_check import circle
from catre.scope import need, read_graph, unpack
from examples.interop.mesh_centroid import measure
from tools.bore56 import trims
from tools.centroid62 import vtk_volume
from tools.reader_check import screen


def reconstruction(raw, *, face_counts=(6, 9, 11)):
    """Sew each result shell separately. No sketches, input dimensions or cut replay."""
    import cadquery as cq
    regions = read_regions(raw)
    scopes,cells,_ = read_graph(regions[23].payload)
    last, = [s for s in scopes.values() if s.flag and len(s.inputs)==2]
    stages = [last]
    for _ in face_counts[1:]:
        need(len(stages[-1].inputs) == 2, 'missing prior result')
        stages.append(scopes[stages[-1].inputs[1]])
    need(len(stages[-1].inputs) == 1, 'initial Pad')
    book = objects(regions[20].payload)
    walls = {w['tag']:w for w in trims(raw)}

    def wire(surface,loop):
        if len(loop)==2:
            # A circular opening or the Pocket floor. Two arcs share a chart.
            a,b = [circle(book,c) for _,_,_,c,_ in loop]
            plane,x,y,r = a
            u,v,z,kind,su,sv = unpack(payload(book,surface,39),0,'3dB2d')
            need(a==b and plane==surface and (kind,su,sv)==(238,1,1),'circle support')
            return cq.Wire.makeCircle(r,(u+x,v+y,z),(0,0,1))
        need(len(loop)==4,'rectangular contour')
        edges = []
        for _,_,_,curve,sense in loop:
            ends = lift(book,surface,curve)
            edges.append(ends if sense==7 else ends[::-1])
        need(all(p[1]==q[0] for p,q in zip(edges,edges[1:]+edges[:1])),'open rectangle')
        return cq.Wire.makePolygon([p for p,_ in edges],close=True)

    def build_face(tag):
        paths = face_cycles(book,tag)
        surface = paths[0][0]
        if surface not in walls:
            outer,*inner = [wire(s,loop) for s,loop in paths]
            return cq.Face.makeFromWires(outer,inner)
        wall = walls[surface]
        x,y = wall['xy']
        r = wall['radius']
        lo,hi = wall['trim_z']
        # The first longitudinal seam selects which half of the cylinder is present.
        seam = paths[0][1][0][3]
        (support,),line = decode_targets(seam,payload(book,seam,24),1)
        mode,u,a,b = unpack(line,0,'H3d')
        half = round(u/(pi*r))
        need(mode==1 and support==surface and half in (0,1) and abs(u-half*pi*r)<1e-8
             and dist((a+wall['z'],b+wall['z']),(lo,hi))<1e-8,'cylinder seam')
        tool = cq.Solid.makeCylinder(r,hi-lo,(x,y,lo),angleDegrees=180)
        face, = [f for f in tool.Faces() if f.geomType()=='CYLINDER']
        return face.rotate((x,y,lo),(x,y,hi),180) if half else face

    shapes = []
    for scope,count in zip(reversed(stages), face_counts, strict=True):
        root = scope.body
        for kind in (91,101,96):
            (root,),_ = counted(root,payload(book,root,kind))
        faces,_ = counted(root,payload(book,root,97))
        targets = {int.from_bytes(cells[n].details[-5:-1],'little') for n in scope.nodes}
        need(len(faces)==len(targets)==count and set(faces)==targets,'CGM face roster')
        shell = cq.Shell.makeShell([build_face(tag) for tag in faces])
        need(shell.Closed() and shell.isValid(),'unsewn CGM shell')
        solid = cq.Solid.makeSolid(shell)
        need(solid.isValid() and len(solid.Faces())==count and solid.Volume()>0,'bad CGM solid')
        shapes.append(solid)
    return shapes


def display(raw,h,d,z,x,y,v):
    """Check all four rims and the moments of the two regular 48-sided cutouts."""
    from catpart.geometry.export import export_mesh_with_faces
    _,vertices,triangles,groups = export_mesh_with_faces(raw)
    stock = {(i,j,k) for i in (-90,90) for j in (-50,50) for k in (0,h)}
    need(len(vertices)==200 and len(groups)==11 and stock<=set(vertices),'display stock')
    rest = set(vertices)-stock
    for cx,cy,r,top in [(0,0,d/2,z),(x,y,v/2,h)]:
        rim = {(i,j,k) for i,j,k in rest if abs(hypot(i-cx,j-cy)-r)<1e-5}
        xy = {(i,j) for i,j,k in rim}
        need(len(xy)==48 and rim=={(i,j,k) for i,j in xy for k in (0,top)},
             'mismatched display rim')
        rest -= rim
    need(not rest,'extra points')
    mesh = measure(vertices,triangles)
    vtk = vtk_volume(raw)
    scale = 24*sin(pi/24)/4
    pocket,hole = scale*d*d*z,scale*v*v*h
    volume = 18000*h-pocket-hole
    center = [-hole*x/volume,-hole*y/volume,h/2+pocket*(h-z)/2/volume]
    need(abs(vtk-mesh['volume_mm3'])<1e-5 and abs(vtk-volume)<.01 and
         dist(center,mesh['centroid_mm'])<1e-5,'display moments')
    return dict(mesh,groups=len(groups),vtk_mm3=vtk)


def compare(raw,args,case,folder,exe):
    import cadquery as cq
    h,d,z,x,y,v = args
    pad = cq.Workplane('XY').rect(180,100).extrude(h)
    pocket = pad.cut(cq.Workplane('XY').circle(d/2).extrude(z))
    final = pocket.cut(cq.Workplane('XY',origin=(x,y,-1)).circle(v/2).extrude(h+2))
    stages = []
    for solid,target in zip(reconstruction(raw),(pad,pocket,final),strict=True):
        target = target.val()
        pieces = (target.cut(solid),solid.cut(target))
        delta = sum(abs(p.Volume()) for part in pieces for p in part.Solids())
        need(all(p.isValid() for p in pieces) and delta<1e-6 and
             abs(solid.Volume()-target.Volume())<1e-6,'CGM disagreement '+case)
        stages.append(dict(faces=len(solid.Faces()),volume_mm3=round(solid.Volume(),6),
                           symmetric_difference_mm3=round(delta,8)))
    path = folder/(case+'.CATPart')
    path.write_bytes(raw)
    step = path.with_suffix('.step')
    cq.exporters.export(final.val(),str(step))
    result = screen(path,exe,reference=step)
    need(result['geometry']=='one_valid_step_solid' and result['reference']['match']
         and result['occt']['faces']==11,'STEP disagreement '+case)
    return dict(sha256=result['sha256'],cgm=stages,display=display(raw,*args),
                step=result['occt'],reader=result['cadmpeg']['generator'],
                losses=result['cadmpeg']['losses'],delta_mm3=result['reference']['symmetric_difference_mm3'])


def audit():
    from tools import k19
    exe = shutil.which('cadmpeg')
    need(exe,'cadmpeg required')
    results = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for case,args in k19.CASES.items():
            raw = k19.build(case)
            details = k19.check(raw) if case=='base' else None
            results[case] = compare(raw,args,case,folder,exe)
            if details is not None:
                results[case]['check'] = details
        # A rigid displacement keeps volume fixed. Compute the lost and gained
        # material independently from the intersection of two circular sections.
        h,d,z,x,y,v = k19.CASES['base']
        height,diam,depth,u,w,bore = k19.CASES['move']
        shift = hypot(u-x,w-y)
        need((height,diam,depth,bore)==(h,d,z,v) and 0<shift<v,'displacement control')
        overlap = v*v/2*acos(shift/v)-shift/2*sqrt(v*v-shift*shift)
        expected = 2*h*(pi*v*v/4-overlap)
        wrong = screen(folder/'base.CATPart',exe,reference=folder/'move.step')
        need(wrong['geometry']=='one_valid_step_solid' and not wrong['reference']['match']
             and abs(wrong['reference']['symmetric_difference_mm3']-expected)<1e-6
             and results['base']['step']['volume_mm3']==results['move']['step']['volume_mm3'],
             'lost displacement control')
    report = dict(cases=results,wrong_center_delta_mm3=wrong['reference']['symmetric_difference_mm3'],
                  expected_delta_mm3=round(expected,8))
    # Keep common reader metadata once. Keep exceptions with their case.
    for key in ('reader','losses'):
        if all(r[key]==results['base'][key] for r in results.values()):
            report[key] = results['base'][key]
            for r in results.values():
                del r[key]
    return report


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
