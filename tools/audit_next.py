"""K6 and K7. Decode the actual CGM tools, construct solids, compare exported graphics."""
from pathlib import Path
import math,json,sys,tempfile
from dataclasses import asdict
from hashlib import sha256
from catpart.geometry.export import export_mesh_with_faces
from catre.design import Design,Identity
from catre.check_document import read_regions
from catre.advanced import verify
from catre.lineage import confirmed
from catre.scope import read_graph,need
from catre.cgm_check import check_solid
from catre.circle_check import read_cylinder
from catre.pocket import Boss
from audit_display import mesh_readback
from audit_q2 import build_inspect_report,check_invariants,walk_catalog,plan_rewrite,rewrite_file

ROOT=Path(__file__).resolve().parents[1]
CODES=('K6A','K6B','K7','K7_22')
def design(code):
    return Design.from_dict(json.loads((ROOT/'examples/graph'/f'{code}.json').read_text()))

def solid_from_tools(data):
    import cadquery as cq
    r=read_regions(data)
    p,cgm,g=[r[i].payload for i in (16,20,23)]
    sc,cc,_=read_graph(g)
    by={s.feature:s for s in sc.values()}
    def tag(i):
        return int.from_bytes(cc[i].details[-5:-1],'little')
    def sew(polys):
        faces=[cq.Face.makeFromWires(cq.Wire.makePolygon(poly,close=True)) for poly in polys]
        obj=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        need(obj.isValid() and len(obj.Solids())==1,'prism')
        return obj
    volumes=[]
    result=None
    for step in confirmed(p,g):
        op,sk=by[step.operation],by[step.sketch]
        if len(sk.nodes)==4:
            tool=sew(check_solid(cgm,op.body))
        else:
            tags=list(map(tag,op.nodes))
            cyl=read_cylinder(cgm,sk.body,op.body,None,list(map(tag,sk.nodes)),[tags[i] for i in (3,0,1,2)])
            tool=cq.Solid.makeCylinder(cyl['radius'],cyl['height'],(*cyl['center'],0))
        result=tool if result is None else (result.fuse(tool) if step.kind=='Pad' else result.cut(tool))
        need(result.isValid() and len(result.Solids())==1,'invalid solid')
        volumes.append(result.Volume())
    return result,volumes

def delta(a,b):
    return a.cut(b).Volume()+b.cut(a).Volume()

def mesh_data(data):
    _,v,t,_=export_mesh_with_faces(data)
    def norm(tri):
        pts=[v[i] for i in tri]
        return min(tuple(pts[i:]+pts[:i]) for i in range(3))
    return sorted(map(norm,t))

def release(dest):
    import cadquery as cq
    dest.mkdir(exist_ok=False,parents=True)
    results={}
    forms={}
    meshes={}
    for i,code in enumerate(CODES):
        d=design(code)
        # Unique repeatable synthetic document identities for this release.
        uid=Identity(1797330900+i,31016+i)
        data,summary=d.compile(uid)
        path=dest/(code+'.CATPart')
        path.write_bytes(data)
        data=path.read_bytes()
        v=verify(data)
        need(data==d.compile(uid)[0] and sha256(data).hexdigest()==v['sha256'],'reproducibility')
        entries,complete=walk_catalog(data[int.from_bytes(data[8:12],'big'):],resync=False)
        need(not check_invariants(build_inspect_report(path)) and complete and len(entries)==39
             and not plan_rewrite(data).gaps,'catalog')
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/path.name
            rewrite_file(path,out)
            need(data==out.read_bytes(),'roundtrip')
        solid,vols=solid_from_tools(data)
        forms[code]=solid
        ref=d.reference()
        step=path.with_suffix('.step')
        cq.exporters.export(solid,str(step))
        back=cq.importers.importStep(str(step)).val()
        need(back.isValid() and len(back.Solids())==1 and delta(ref,back)<1e-6,'STEP')
        dif=delta(solid,ref)
        need(dif<1.e-6,'reference mismatch')
        mesh=mesh_readback(data)
        meshes[code]=mesh_data(data)
        faces=[cq.Face.makeFromWires(cq.Wire.makePolygon(t,close=True)) for t in meshes[code]]
        graphic=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        need(graphic.isValid() and len(graphic.Solids())==1,'display solid invalid')
        # Float32 ring coordinates differ by microns or less at tangent edges.
        # Default OCCT cut misclassifies coincident sharp edges in this case.
        surplus=graphic.cut(ref,tol=1.e-5)
        missing=ref.cut(graphic,tol=1.e-5)
        need(surplus.isValid() and missing.isValid() and missing.Volume()<1.e-6,'mesh boolean')
        err=surplus.Volume()+missing.Volume()
        expected=0 if code.startswith('K7') else 16*100*(math.pi-24*math.sin(math.pi/24))
        need(abs(err-expected)<.01,'visual discrepancy')
        if code.startswith('K7'):
            h=d.operations[0].length
            need(graphic.isInside((0,0,h+9)) and not graphic.isInside((35,0,h+1)) and
                 graphic.isInside((35,0,h-1)) and not graphic.isInside((0,0,h+11)),'boss')
        else:
            for z in (.1,8,15.9):
                for x,y,material in [(0,0,False),(29,14,False),(50,0,False),(35,0,True),
                                    (50,11,True),(-31,0,True),(65,0,True)]:
                    need(graphic.isInside((x,y,z))==material,'wrong display material')
        regions=read_regions(data)
        results[code]=dict(summary,identity=asdict(uid),novoviewer_tested=False,byte_roundtrip=True,
                   bytes=len(data),solids_mm3=vols,model_delta_mm3=dif,mesh=mesh,
                   mesh_delta_mm3=err,mesh_boolean_tol_mm=1e-5,step_delta_mm3=delta(ref,back),ranges={
                    name:[regions[k].offset,regions[k].offset+len(regions[k].payload)]
                    for name,k in [('CATPrtCont',16),('CGMGeom',20),('CATMFBRP',23),('CATCGRCont',36)]})
    change=delta(forms['K6A'],forms['K6B'])
    mesh_equal=meshes['K6A']==meshes['K6B']
    need(mesh_equal and change<1e-6,'order dependence')
    need(abs(forms['K7_22'].Volume()-forms['K7'].Volume()-67200)<1.e-6,'height change')
    results['comparison']={'K6_delta_mm3':change,'same_oriented_triangles':mesh_equal,
                           'K7_height_mm':[forms[k].BoundingBox().zlen for k in ('K7','K7_22')]}
    return results

if __name__=='__main__':print(json.dumps(release(Path(sys.argv[1])),indent=2))
