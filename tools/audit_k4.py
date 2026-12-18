"""Reconstruct the two result solids from decoded contours, then test a STEP export."""
import math,json,sys,tempfile
from pathlib import Path
from audit_q2 import (need,build_inspect_report,check_invariants,walk_catalog,
                      plan_rewrite,rewrite_file,detect_version)
from catre.k4 import verify_k4


def audit(path,step=None):
    import cadquery as cq
    raw=path.read_bytes()
    checks=verify_k4(raw)
    upstream=build_inspect_report(path)
    entries,complete=walk_catalog(raw[int.from_bytes(raw[8:12],'big'):],resync=False)
    need(not check_invariants(upstream) and complete and len(entries)==36+3*int(checks['display_cache']),'catalog')
    need(upstream['kind']=='part' and not plan_rewrite(raw).gaps,'reader')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/path.name
        rewrite_file(path,tmp)
        need(tmp.read_bytes()==raw,'reader roundtrip')
    checks.update(detected_version=detect_version(raw),roundtrip=True)
    w,d,h=checks['dimensions_mm']
    polys=checks.pop('polygons')
    top=[]
    bottom=[]
    walls=[]
    samples=[]
    volume=w*d*h
    area=2*(w*d+(w+d)*h)
    def wire(group):
        return cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(*a) for a in group])
    def info(shape,n):
        need(shape.isValid() and len(shape.Solids())==1,'OCCT validity')
        solid=shape.Solids()[0]
        dims=solid.BoundingBox()
        measured=[dims.xlen,dims.ylen,dims.zlen]
        need(all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(measured,(w,d,h))),'dimensions')
        need(math.isclose(solid.Volume(),volume,rel_tol=1e-8) and
             math.isclose(solid.Area(),area,rel_tol=1e-8),'mass properties')
        for xyz,material in samples:
            need(solid.isInside(xyz)==material,'material check')
        counts=dict(vertices=len(solid.Vertices()),edges=len(solid.Edges()),faces=len(solid.Faces()))
        need(all(checks['stages'][n]['topology'][k]==v for k,v in counts.items()),'sewn topology')
        return dict(**counts,volume_mm3=solid.Volume(),area_mm2=solid.Area(),box_mm=measured,
                    material_checks=len(samples))
    for n,stage in enumerate(checks['stages']):
        x,y=stage['center_mm']
        r=stage['diameter_mm']/2
        depth=stage['depth_mm']
        upper,lower=map(wire,stage.pop('rings'))
        bottom.append(lower)
        if stage['through']:
            top.append(upper)
            area-=2*math.pi*r*r
        else:
            walls.append(cq.Face.makeFromWires(upper))
            for ratio in (.1,.5,.9):
                samples.append(((x,y,depth+ratio*(h-depth)),True))
        volume-=math.pi*r*r*depth
        area+=math.tau*r*depth
        for frac in (.01,.25,.5,.75,.99):
            for a,b in ((0,0),(.98,0),(-.98,0),(0,.98),(0,-.98)):
                samples.append(((x+a*r,y+b*r,depth*frac),False))
            # Edge guard is inside the mandatory clearance band of both tools.
            for sign in (-1,1):
                samples.append(((x+sign*(r+.0005),y,depth*frac),True))
        loft=cq.Solid.makeLoft([lower,upper],ruled=True)
        sides=[f for f in loft.Faces() if f.geomType()=='CYLINDER']
        need(len(sides)==2,'analytic wall')
        walls.extend(sides)
        faces=list(walls)
        for poly in polys:
            outer=cq.Wire.makePolygon(poly,close=True)
            holes=[]
            if len(set(p[2] for p in poly))==1:
                holes=top if poly[0][2]>0 else bottom
            faces.append(cq.Face.makeFromWires(outer,holes))
        solid=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        stage['occt']=info(solid,n)
    if step:
        need(not step.exists(),'refusing to overwrite STEP')
        cq.exporters.export(solid,str(step))
        checks['step_readback']=info(cq.importers.importStep(str(step)).val(),1)
    return checks

if __name__=='__main__':
    print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2))
