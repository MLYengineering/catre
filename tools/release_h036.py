"""Generate four experimental R21 documents locally and check their final bytes."""
import json,sys,subprocess,tempfile,math
from pathlib import Path
from hashlib import sha256
from audit_next import design,Identity,delta,mesh_data,solid_from_tools
from audit_fillet import stored
from audit_curved_display import candidate,streams,sources
from audit_q2 import build_inspect_report,check_invariants,walk_catalog,plan_rewrite,rewrite_file,public_refs
from catpart.geometry.export import export_mesh_with_faces
from catpart.geometry.mesh import mesh_stats
from catre.display import with_display,reencode
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre import advanced,fillet
from catre.display_check import check
from catre.scope import need
from catre.lineage import confirmed
from r21_cache_probe import read
ROOT=Path(__file__).resolve().parents[1]
CODES={'K1':'K1_2','K6A':'K6A_2','K6B':'K6B_2','K8':'K8_1'}

def compare(report,b):
    v,t=report.pop('vertices'),report.pop('triangles')
    def key(tri):
        points=[tuple(v[i]) for i in tri]
        return min(tuple(points[i:]+points[:i]) for i in range(3))
    need(sorted(map(key,t))==mesh_data(b),'second decoder disagrees')
    report.update(points=len(v),triangles=len(t))
    return v,t

def controls():
    refs=public_refs()
    result={}
    for h,b in sorted(refs.items()):
        try:r=read(b)
        except ValueError:continue
        compare(r,b)
        result[h]=r
    need(result,'missing controls')
    return {'considered':len(refs),'supported':len(result),'matched':result}

def generate(name,i):
    a=Identity(1797339700+i,38105+i)
    data,_=design(name).compile(a)
    if len(read_regions(data))==37:data=with_display(data)
    new=reencode(data,'curved')
    need(candidate(data)==new and reencode(new,'original')==data,'cache mismatch')
    return new

def run(root):
    import cadquery as cq
    ctl=controls()
    print('Controls',ctl['supported'],file=sys.stderr)
    root.mkdir(exist_ok=False,parents=True)
    for sub in ('CATPart','STEP'):(root/sub).mkdir()
    result={'reference_check':ctl,'external_CAD_reader':None,'CATIA':None,'NovoViewer':None,'files':{}}
    seen=set()
    models={}
    for i,(name,code) in enumerate(CODES.items()):
        path=root/'CATPart'/(code+'.CATPart')
        path.write_bytes(generate(name,i))
        b=path.read_bytes()
        need(b==generate(name,i),'fresh build')
        regs=read_regions(b)
        uid=regs[2].name
        need(uid not in seen,'duplicate document')
        seen.add(uid)
        verifier=verify_k1 if name=='K1' else fillet.verify if name=='K8' else advanced.verify
        verifier(b)
        cat,ok=walk_catalog(b[int.from_bytes(b[8:12],'big'):],resync=False)
        need(ok and len(cat)==39 and not check_invariants(build_inspect_report(path)) and not plan_rewrite(b).gaps,'directory invariants')
        with tempfile.TemporaryDirectory() as td:
            outpath=Path(td)/path.name
            rewrite_file(path,outpath)
            need(b==outpath.read_bytes(),'container rewrite')
        scene,reps,_=streams(b)
        info=check(scene,reps)
        summary,vertices,tris,groups=export_mesh_with_faces(b)
        stats=mesh_stats(tris)
        need(stats.closed and stats.oriented and stats.manifold and not summary['warnings'],'export')
        need(len(groups)==info['face_count'] and len(vertices)==info['samples'],'counts')
        report=json.loads(subprocess.check_output([sys.executable,'-I','-S',
                str(ROOT/'tools/r21_cache_probe.py'),str(path.resolve())],timeout=30))
        vertices,tris=compare(report,b)
        need(report['cgr']==[regs[36].offset,regs[36].offset+len(regs[36].payload)],'cache extent')
        p,cgm,g=[regs[j].payload for j in (16,20,23)]
        hist=[x.kind for x in confirmed(p,g)]
        solid=stored(cgm,g) if name=='K8' else solid_from_tools(b)[0]
        ref=design(name).reference()
        st=root/'STEP'/(code+'.step')
        cq.exporters.export(solid,str(st))
        back=cq.importers.importStep(str(st)).val()
        need(all(s.isValid() and len(s.Solids())==1 for s in (ref,back,solid)),'invalid geometry')
        need(delta(solid,ref)<1e-6 and delta(ref,back)<1e-6,'difference to design')
        faces=[cq.Face.makeFromWires(cq.Wire.makePolygon([vertices[n] for n in t],close=True)) for t in tris]
        graphic=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        need(graphic.isValid() and len(graphic.Solids())==1,'graphic geometry')
        need(abs(graphic.Volume()-report['mesh_volume_mm3'])<1e-5,'volume')
        r={'K1':15,'K6A':10,'K6B':10,'K8':5}[name]
        diff=graphic.Volume()-ref.Volume()
        expected=16*r*r*(math.pi-24*math.sin(math.pi/24)) if name!='K8' else -16*r*r*(math.pi/4-12*math.sin(math.pi/48))
        need(abs(diff-expected)<.01,'tessellation error')
        need(len(solid.Faces())>0 and abs(ref.Volume()-solid.Volume())<1e-6,'volume mismatch')
        result['files'][code]=dict(bytes=len(b),sha256=sha256(b).hexdigest(),uid=uid,history=hist,
            step_sha256=sha256(st.read_bytes()).hexdigest(),volume_mm3=solid.Volume(),
            mesh_minus_solid_mm3=diff,graphics=info,probe=report,byte_roundtrip=True,
            same_oriented_triangles=True,step_reimport_valid=True)
        models[name]=(solid,mesh_data(b))
        print(code,len(b),len(tris),info['vertex_count'],solid.Volume(),file=sys.stderr)
    need(delta(models['K6A'][0],models['K6B'][0])<1e-6 and models['K6A'][1]==models['K6B'][1],'order effect')
    return result

if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2))
