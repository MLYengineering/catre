"""K8 release checks. Reconstruct the stored bottom loop separately from the design."""
import sys,json,math,tempfile
from pathlib import Path
from dataclasses import asdict
from struct import unpack
from audit_next import design,delta,mesh_readback
from audit_q2 import build_inspect_report,check_invariants,walk_catalog,plan_rewrite,rewrite_file
from catpart.geometry.export import export_mesh_with_faces
from catre.product import Identity
from catre.check_document import read_regions
from catre.fillet import verify
from catre.cgm_check import objects,payload,face_cycles,lift,decode_targets
from catre.scope import need,allocations,read_graph
from catre.edge_ref import radius,edge_path
from catre.spec_stream import parse

def stored(cgm,graph):
    import cadquery as cq
    ss,cc,_=read_graph(graph)
    final,=[s for s in ss.values() if s.flag and len(s.nodes)==7]
    book=objects(cgm)
    ends={}
    for key in final.nodes:
        tag=int.from_bytes(cc[key].details[-5:-1],'little')
        (plane,loop),=face_cycles(book,tag)
        if len(loop)!=5:continue
        z=unpack('<3dB2d',payload(book,plane,39))[2]
        edges=[]
        for _,_,_,c,sense in loop:
            need(sense==7,'unexpected reverse arc')
            if book[c][0]==24:
                edges.append(cq.Edge.makeLine(*lift(book,plane,c)))
            else:
                (target,),raw=decode_targets(c,payload(book,c,25),1)
                need(target==plane,'wrong cap')
                x,y,r,u,v,sign,phase=unpack('<5dBd',raw)
                def point(t):
                    return x+r*math.cos(t/r),y+r*math.sin(t/r),z
                edges.append(cq.Edge.makeThreePointArc(point(u),point((u+v)/2),point(v)))
        ends[z]=cq.Wire.assembleEdges(edges)
    lo,hi=sorted(ends)
    a=cq.Solid.extrudeLinear(ends[lo],[],(0,0,hi-lo))
    b=cq.Solid.extrudeLinear(ends[hi],[],(0,0,lo-hi))
    need(a.isValid() and b.isValid() and len(a.Faces())==7 and delta(a,b)<1e-6,'cap disagreement')
    return a

def release(out):
    import cadquery as cq
    out.mkdir(exist_ok=False,parents=True)
    records={}
    parts={}
    for i,name in enumerate(('K8','K8_R10','K8_L')):
        plan=design(name)
        uid=Identity(1797336800+i,31100+i)
        data,summary=plan.compile(uid)
        path=out/(name+'.CATPart')
        path.write_bytes(data)
        data=path.read_bytes()
        v=verify(data)
        need(data==plan.compile(uid)[0],'unstable compilation')
        catalog,ok=walk_catalog(data[int.from_bytes(data[8:12],'big'):],resync=False)
        need(ok and len(catalog)==39 and not check_invariants(build_inspect_report(path))
             and not plan_rewrite(data).gaps,'directory invariants')
        with tempfile.TemporaryDirectory() as td:
            outpath=Path(td)/path.name
            rewrite_file(path,outpath)
            need(data==outpath.read_bytes(),'container rewrite')
        regs=read_regions(data)
        p,cgm,g=[regs[k].payload for k in (16,20,23)]
        s=parse(p)
        edge=edge_path(p,{e.serial:e for e in s.rows},s.words,53,55)
        _,site=radius(p,s.rows[55],s.words)
        full=stored(cgm,g)
        parts[name]=full
        ref=plan.reference()
        step=path.with_suffix('.step')
        cq.exporters.export(full,str(step))
        back=cq.importers.importStep(str(step)).val()
        need(back.isValid() and len(back.Solids())==1 and delta(full,ref)<1e-6 and delta(ref,back)<1e-6,'CAD delta')
        mesh=mesh_readback(data)
        _,vs,ts,_=export_mesh_with_faces(data)
        faces=[cq.Face.makeFromWires(cq.Wire.makePolygon([vs[n] for n in t],close=True)) for t in ts]
        graphic=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        need(graphic.isValid() and len(graphic.Solids())==1 and not mesh['warnings'],'export')
        cx,cy=v['center']
        model=v['model']
        r=model.radius
        h=model.base.height
        expected=h*(model.base.width*model.base.depth-(1-math.pi/4)*r*r)
        need(abs(ref.Volume()-expected)<1e-6 and len(ref.Faces())==7,'analytic volume')
        # A rounded corner removes material near only the selected vertex.
        for sx in (-1,1):
            for sy in (-1,1):
                q=(sx*(model.base.width/2-.1*r),sy*(model.base.depth/2-.1*r),h/2)
                for obj in (ref,full,graphic,back):
                    need(obj.isInside(q)!=(sx*cx>0 and sy*cy>0),'wrong corner')
        # Boolean subtraction of micron-sized slivers is ill-conditioned here.
        # Compare the entire set of triangle vertices and every facet with the
        # exact CAD boundary. Each chord's midpoint has the maximum sagitta.
        signed_loss=full.Volume()-graphic.Volume()
        sag=r*(1-math.cos(math.pi/96))
        targets=[(sx*model.base.width/2,sy*model.base.depth/2)
                 for sx in (-1,1) for sy in (-1,1) if sx*cx<0 or sy*cy<0]
        quadrant=math.atan2(cy,cx)//(math.pi/2)
        for k in range(25):
            theta=(quadrant+k/24)*math.pi/2
            targets.append((cx+r*math.cos(theta),cy+r*math.sin(theta)))
        want=[(x,y,z) for x,y in targets for z in (0,h)]
        error=max(min(math.dist(v,pt) for v in vs) for pt in want)
        need(len(want)==len(vs) and error<6e-6,'sample locations')
        boundary=ref.Shells()[0]
        centroids=[tuple(sum(vs[k][i] for k in t)/3 for i in range(3)) for t in ts]
        deviations=[boundary.distance(cq.Vertex.makeVertex(*mid)) for mid in centroids]
        need(max(deviations)<=sag+6e-6 and sum(e>1e-4 for e in deviations)==48,'facets')
        need(abs(graphic.Volume()-mesh['volume_mm3'])<1e-6,'mesh volume')
        loss=h*r*r*(math.pi/4-12*math.sin(math.pi/48))
        need(abs(signed_loss-loss)<.002,'unexpected mesh error')
        frames={f.tag:[f.start,f.end] for f in allocations(cgm)}
        records[name]=dict(summary,identity=asdict(uid),novoviewer_tested=False,byte_roundtrip=True,
            bytes=len(data),mesh=mesh,corner=model.corner,center_mm=v['center'],mm=r,
            volume_mm3=expected,mesh_loss_mm3=signed_loss,expected_loss_mm3=loss,
            vertex_error_mm=error,max_centroid_error_mm=max(deviations),
            sagitta_mm=r*(1-math.cos(math.pi/96)),cad_delta_mm3=delta(ref,full),step_delta_mm3=delta(ref,back),
            path=edge,radius_span=site,parent_cells=v['parents'],cgm_spans={k:frames[v[k]]
            for k in ('blend_surface','chart','selected_edge')},ranges={n:[regs[k].offset,regs[k].offset+len(regs[k].payload)]
            for k,n in [(16,'CATPrtCont'),(20,'CGMGeom'),(23,'CATMFBRP'),(36,'CATCGRCont')]})
    difference=delta(parts['K8'],parts['K8_L'])
    need(abs(difference-2*16*25*(1-math.pi/4))<1e-6,'mirror discrepancy')
    records['comparison']=dict(opposite_x_symmetric_difference_mm3=difference,
        radius_change_mm3=parts['K8'].Volume()-parts['K8_R10'].Volume())
    return records

if __name__=='__main__':print(json.dumps(release(Path(sys.argv[1])),indent=2))
