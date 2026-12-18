"""Rebuild K5 solely from decoded boundary loops. Check both workpiece and void."""
import math,json,sys,tempfile
from pathlib import Path
from audit_q2 import (need,build_inspect_report,check_invariants,walk_catalog,
                      plan_rewrite,rewrite_file,detect_version)
from catre.k5 import verify_k5


def audit(path,step=None):
    import cadquery as cq
    raw=path.read_bytes()
    checks=verify_k5(raw)
    upstream=build_inspect_report(path)
    entries,complete=walk_catalog(raw[int.from_bytes(raw[8:12],'big'):],resync=False)
    need(not check_invariants(upstream) and complete and len(entries)==36+3*int(checks['display_cache']),'catalog')
    need(upstream['kind']=='part' and not plan_rewrite(raw).gaps,'reader')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/path.name
        rewrite_file(path,tmp)
        need(tmp.read_bytes()==raw,'reader roundtrip')
    checks.update(detected_version=detect_version(raw),roundtrip=True)
    faces=[]
    for contours in checks.pop('face_loops'):
        outer,*holes=[cq.Wire.makePolygon(poly,close=True) for poly in contours]
        faces.append(cq.Face.makeFromWires(outer,holes))
    shape=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
    w,d,h=checks['dimensions_mm']
    a,b,z=checks['cut_mm']
    volume=w*d*h-a*b*z
    area=2*(w*d+(w+d)*h+(a+b)*z-a*b*checks['through'])
    def info(shape):
        need(shape.isValid() and len(shape.Solids())==1,'OCCT validity')
        solid=shape.Solids()[0]
        bb=solid.BoundingBox()
        dims=[bb.xlen,bb.ylen,bb.zlen]
        need(all(math.isclose(i,j,abs_tol=1.e-6) for i,j in zip(dims,(w,d,h))),'dimensions')
        need(math.isclose(solid.Volume(),volume,rel_tol=1.e-8) and
             math.isclose(solid.Area(),area,rel_tol=1.e-8),'mass properties')
        counts=dict(vertices=len(solid.Vertices()),edges=len(solid.Edges()),faces=len(solid.Faces()))
        need(all(v==checks['topology'][k] for k,v in counts.items()),'sewn topology')
        samples=0
        xs=[0,-.49*a,.49*a,-(w+a)/4,(w+a)/4]
        ys=[0,-.49*b,.49*b,-(d+b)/4,(d+b)/4]
        levels=[.01*z,.5*z,.99*z]
        if z<h: levels.extend([z+.1*(h-z),z+.9*(h-z)])
        for x in xs:
            for y in ys:
                for t in levels:
                    inside=abs(x)>a/2 or abs(y)>b/2 or t>z
                    need(solid.isInside((x,y,t))==inside,'material distribution')
                    samples+=1
        return dict(**counts,volume_mm3=solid.Volume(),area_mm2=solid.Area(),box_mm=dims,
                    material_checks=samples)
    checks['occt']=info(shape)
    if step:
        need(not step.exists(),'refusing to overwrite STEP')
        cq.exporters.export(shape,str(step))
        checks['step_readback']=info(cq.importers.importStep(str(step)).val())
    return checks

if __name__=='__main__':
    print(json.dumps(audit(*map(Path,sys.argv[1:])),indent=2))
