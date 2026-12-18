"""Audit an experimental K1 envelope and sew decoded faces into an OCCT solid."""
import json
import math
import sys
import tempfile
from pathlib import Path
from audit_q2 import (public_refs,read_streams,objects,need,face_cycles,build_inspect_report,
                      check_invariants,walk_catalog,plan_rewrite,rewrite_file,detect_version)
from catre.cgm_check import counted
from catre.check_k1 import verify_k1
from catre.scope import allocations


def transfer():
    report={}
    for d,buf in sorted(public_refs().items()):
        entry=report[d]={'shells':[]}
        try:
            cgm=read_streams(buf)['CGMGeom'][0]
            book=objects(cgm)
        except (ValueError,KeyError) as ex:
            entry['skip']=str(ex)
            continue
        for f in allocations(cgm):
            if f.kind!=97:
                continue
            try:
                faces,tail=counted(f.tag,book[f.tag][1])
                if len(faces)!=8 or len(set(faces))!=8:
                    continue
                groups=[counted(t,book[t][1])[0] for t in faces if book[t][0]==95]
                types=[book[g[0]][0] for g in groups]
                if types.count(39)!=6 or types.count(40)!=2:
                    continue
                two=[i for i,g in enumerate(groups) if len(g)==3]
                if len(two)!=2:
                    continue
                entry['shells'].append(dict(tag=f.tag,interval=[f.start,f.end],
                    classes=types,caps=two,senses=tail.hex(),
                    inner=[counted(groups[i][-1],book[groups[i][-1]][1])[1].hex() for i in two]))
            except (KeyError,ValueError,IndexError):
                continue
    return report


def audit(path,step=None,*,blind=False):
    import cadquery as cq
    buf=path.read_bytes()
    checks=verify_k1(buf,blind=blind)
    upstream=build_inspect_report(path)
    entries,complete=walk_catalog(buf[int.from_bytes(buf[8:12],'big'):],resync=False)
    need(not check_invariants(upstream) and complete and len(entries)==36+3*int(checks['display_cache']),'catalog')
    need(upstream['kind']=='part' and not plan_rewrite(buf).gaps,'reader')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/path.name
        rewrite_file(path,tmp)
        need(tmp.read_bytes()==buf,'reader roundtrip')
    checks.update(detected_version=detect_version(buf),roundtrip=True)
    top,bottom=checks.pop('rings')
    w,d,h,diameter=checks['dimensions_mm']
    r=diameter/2
    cx,cy=checks['center_mm']
    depth=checks['depth_mm']
    def arcs(group):
        return [cq.Edge.makeThreePointArc(*a) for a in group]
    upper,lower=arcs(top),arcs(bottom)
    faces=[]
    for poly in checks.pop('polygons'):
        outer=cq.Wire.makePolygon(poly,close=True)
        if len(set(p[2] for p in poly))==1 and (not blind or poly[0][2]==0):
            inner=cq.Wire.assembleEdges(upper if poly[0][2]>0 else lower)
            faces.append(cq.Face.makeFromWires(outer,[inner]))
        else:
            faces.append(cq.Face.makeFromWires(outer))
    loft=cq.Solid.makeLoft([cq.Wire.assembleEdges(a) for a in (lower,upper)],ruled=True)
    wall=[f for f in loft.Faces() if f.geomType()=='CYLINDER']
    need(len(wall)==2,'analytic wall')
    faces.extend(wall)
    if blind:
        faces.append(cq.Face.makeFromWires(cq.Wire.assembleEdges(upper)))
    shape=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
    def info(shape):
        need(shape.isValid() and len(shape.Solids())==1,'OCCT validity')
        solid=shape.Solids()[0]
        dims=solid.BoundingBox()
        measured=[dims.xlen,dims.ylen,dims.zlen]
        need(all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(measured,(w,d,h))),'dimensions')
        expected=w*d*h-math.pi*r*r*depth
        area=2*(w*d-(0 if blind else math.pi*r*r)+(w+d)*h)+math.tau*r*depth
        need(math.isclose(solid.Volume(),expected,rel_tol=1e-8) and
             math.isclose(solid.Area(),area,rel_tol=1e-8),'mass properties')
        for z in (.01*depth,.25*depth,.5*depth,.75*depth,.99*depth):
            for x,y,material in ((cx,cy,False),(cx+.98*r,cy,False),(cx,cy-.98*r,False),
                                 ((w/2+cx+r)/2,cy,True),(cx,(cy-d/2-r)/2,True)):
                need(solid.isInside((x,y,z))==material,'passage or wall')
        if blind:
            for z in (depth+.1*(h-depth),depth+.5*(h-depth),depth+.9*(h-depth)):
                need(solid.isInside((cx,cy,z)),'missing bottom')
        return dict(vertices=len(solid.Vertices()),edges=len(solid.Edges()),
                    faces=[f.geomType() for f in solid.Faces()],volume_mm3=solid.Volume(),
                    area_mm2=solid.Area(),box_mm=measured,material_checks=28 if blind else 25)
    checks['occt']=info(shape)
    if step:
        need(not step.exists(),'refusing to overwrite STEP')
        cq.exporters.export(shape,str(step))
        checks['step_readback']=info(cq.importers.importStep(str(step)).val())
    return checks


if __name__=='__main__':
    args=list(map(Path,[a for a in sys.argv[1:] if a!="--blind"]))
    print(json.dumps(audit(*args,blind="--blind" in sys.argv) if args else transfer(),indent=2,sort_keys=True))
