"""Reproduce the Z1 transfer measurements and perform a STEP reconstruction."""
from pathlib import Path
import tempfile
import json
import sys
import math
from audit_q2 import (public_refs,read_streams,objects,need,face_cycles,build_inspect_report,
                      check_invariants,walk_catalog,plan_rewrite,rewrite_file,detect_version)
from catre.cgm_check import counted
from catre.cgm_pad import Journal
from catre.cgm_circle import charts,profile
from catre.circle_check import circle,cylinder
from catre.z1 import verify_z1,read_regions
from catre.scope import allocations


def compare(cgm,frames,start,size,plane,func,*args):
    j=Journal()
    j.add('prev',1,step=start-1)
    j.ids['supportplane']=plane
    prefix=j.encode()
    func(j,*args)
    expected=j.encode()[len(prefix):]
    i,k=frames[start].start,frames[start+size-1].end
    original=cgm[i:k]
    need(len(expected)==len(original),'frame widths')
    return dict(range=[i,k],bytes=len(original),differences=[
        n for n,(a,b) in enumerate(zip(expected,original,strict=True),i) if a!=b])


def transfer():
    from verify_construct import BASE,STALE,OTHER
    stats=dict(files_read=0,files_with_matches=0,four_faces=0,two_planes_one_cylinder=0,
               closed=0,analytic=0)
    detail={}
    for d,buf in sorted(public_refs().items()):
        entry={}
        detail[d]=entry
        try:
            cgm=read_streams(buf)['CGMGeom'][0]
            book=objects(cgm)
        except (ValueError,KeyError) as ex:
            entry['skip']=str(ex)
            continue
        stats['files_read']+=1
        cylinders=[]
        for a,(t,v) in book.items():
            if t!=97:
                continue
            try:
                faces,_=counted(a,v)
                if len(faces)!=4 or len(set(faces))!=4:
                    continue
                stats['four_faces']+=1
                surfaces=[counted(f,book[f][1])[0][0] for f in faces if book[f][0]==95]
                walls=[s for s in surfaces if book[s][0]==40]
                planes=[s for s in surfaces if book[s][0]==39]
                if len(walls)!=2 or walls[0]!=walls[1] or len(set(planes))!=2:
                    continue
                stats['two_planes_one_cylinder']+=1
                loops=[face_cycles(book,f) for f in faces]
                need(all(len(group)==1 for group in loops),'multiple loops')
                need(sorted(len(g[0][1]) for g in loops)==[2,2,4,4],'edge counts')
                stats['closed']+=1
                r=cylinder(book,walls[0])[3]
                for ((s,cycle),) in loops:
                    if s in planes:
                        for _,_,_,c,_ in cycle:
                            support,_,_,rad=circle(book,c)
                            need(support==s and math.isclose(rad,r),'cap radius')
                stats['analytic']+=1
                cylinders.append(a)
            except (KeyError,ValueError,IndexError):
                continue
        if cylinders:
            stats['files_with_matches']+=1
            entry['shell_tags']=cylinders
        if d in (BASE,STALE,OTHER):
            frames={f.tag:f for f in allocations(cgm)}
            # Development anchors only. They are never consumed by the writer.
            a,k=(448,505) if d==OTHER else (3424,3481)
            plane,x,y,r=circle(book,a)
            h=cylinder(book,k)[5]*2
            entry['profile']=compare(cgm,frames,a,13,plane,profile,r,x,y)
            support=circle(book,k+9)[0]
            entry['charts']=compare(cgm,frames,k,23,support,charts,r,h,x,y)
            entry['mm']=[x,y,r,h]
    return dict(stats=stats,detail=detail)


def audit(path,step=None):
    import cadquery as cq
    buf=path.read_bytes()
    checks=verify_z1(buf)
    checks['ranges']={i:[s.offset,s.offset+len(s.payload)] for i,s in read_regions(buf).items()
                      if i in (12,16,20,23,26,30,33)}
    upstream=build_inspect_report(path)
    entries,complete=walk_catalog(buf[int.from_bytes(buf[8:12],'big'):],resync=False)
    need(not check_invariants(upstream) and complete and len(entries)==36+3*int(checks['display_cache']),'catalog')
    need(upstream['kind']=='part' and not plan_rewrite(buf).gaps,'reader')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/path.name
        rewrite_file(path,tmp)
        need(tmp.read_bytes()==buf,'reader roundtrip')
    checks.update(detected_version=detect_version(buf),roundtrip=True)
    physical=checks['physical_mm']
    top,bottom=physical['rings_top_bottom']
    def wire(group):
        return cq.Wire.assembleEdges([cq.Edge.makeThreePointArc(*arc) for arc in group])
    solid=cq.Solid.makeLoft([wire(bottom),wire(top)],ruled=True)
    r,h=physical['radius'],physical['height']
    def info(shape):
        need(shape.isValid() and len(shape.Solids())==1,'OCCT validity')
        box=shape.BoundingBox()
        dims=[box.xlen,box.ylen,box.zlen]
        need(all(math.isclose(a,b,abs_tol=1.e-6) for a,b in zip(dims,(2*r,2*r,h))),'dimensions')
        need(math.isclose(shape.Volume(),math.pi*r*r*h,rel_tol=1e-8)
             and math.isclose(shape.Area(),math.tau*r*(r+h),rel_tol=1e-8),'mass properties')
        return dict(vertices=len(shape.Vertices()),edges=len(shape.Edges()),
                    faces=[f.geomType() for f in shape.Faces()],volume_mm3=shape.Volume(),
                    area_mm2=shape.Area(),box_mm=dims)
    checks['occt']=info(solid)
    if step:
        need(not step.exists(),'refusing to overwrite STEP')
        cq.exporters.export(solid,str(step))
        checks['step_readback']=info(cq.importers.importStep(str(step)).val())
    return checks


if __name__=='__main__':
    args=list(map(Path,sys.argv[1:]))
    print(json.dumps(audit(*args) if args else transfer(),indent=2,sort_keys=True))
