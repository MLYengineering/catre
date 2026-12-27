"""Reproduce the display test from generated models, check actual bytes via catpart-parser."""
from pathlib import Path
import hashlib,json,math,sys
from zipfile import ZipFile
from collections import Counter
from dataclasses import asdict
from catpart.geometry.export import export_mesh_with_faces
from catpart.geometry.errors import ExportError
from catpart.geometry.composite import find_list_node,decode_region
from catpart.geometry.mesh import mesh_stats
from catpart.containers import parse_container_table
from catre.archive import Entry,pack
from catre.design import Design,Identity
from catre.display import with_display
from catre.check_document import read_regions
from catre.scope import need,named_stream

ROOT=Path(__file__).resolve().parents[1]
CODES=('K5','Q2','Z1','K1','K2','K3','K4')
def extract(buf):
    cg,=[x for x in parse_container_table(buf) if x.name=='CATCGRCont']
    return named_stream(buf,bytes.fromhex(cg.guid))

def status(buf):
    try:
        _,_,t,_=export_mesh_with_faces(buf)
        return 'mesh' if t else 'empty'
    except ExportError as exc:
        return str(exc).split(':')[0]

def survey():
    import audit_q2
    report={}
    for digest,b in sorted(audit_q2.public_refs().items()):
        z,spans=extract(b)
        row=report[digest]=dict(ranges=spans,base=status(b))
        tmp=bytearray(b)
        for a,end in spans:tmp[a:end]=bytes(end-a)
        need(parse_container_table(b)==parse_container_table(bytes(tmp)),'registration changed')
        row['masked']=status(bytes(tmp))
        try:r=read_regions(z)
        except ValueError as exc:
            row.update(skipped=str(exc))
            continue
        row.update(scene=[r[12].offset,r[12].offset+len(r[12].payload)])
        entries=[Entry(v.name,v.parent,v.payload if v.kind==2 else None,v.marker) for v in r.values()]
        fresh=pack(entries,r[2].name,0,region_stamps={k:v.times for k,v in r.items()},nested=True)
        row['repacked']=fresh==z
    return dict(counts=dict(Counter(v['base']+' -> '+v['masked'] for v in report.values())),
                repacked=sum(bool(v.get('repacked')) for v in report.values()),files=report)

def mesh_readback(data):
    summary,v,t,g=export_mesh_with_faces(data)
    stats=mesh_stats(t)
    need(stats.manifold and stats.closed and stats.oriented and len(t),'invalid mesh')
    inner,spans=extract(data)
    r=read_regions(inner)
    scene=r[12].payload
    node,n,m=find_list_node(scene,0,len(scene))
    slots,_=decode_region(node,n)
    pts=[p for _,p in slots]
    need(None not in pts and 0<=m<=n and sorted(pts)==sorted(v),'compact and full vertex pools differ')
    # Older caches are globally sorted. Only allow two groups with verified normals.
    if pts!=sorted(v):
        need(0<m<n and pts==sorted(pts[:m])+sorted(pts[m:]),'unordered display group')
        from catre.display_check import check
        check(scene,r[13].payload)
    need(len(v)==len(set(v))==n,'pool sizes differ')
    volume=area=0.
    for i,j,k in t:
        a,b,c=v[i],v[j],v[k]
        cross=[(b[l-2]-a[l-2])*(c[l-1]-a[l-1])-(b[l-1]-a[l-1])*(c[l-2]-a[l-2]) for l in range(3)]
        area+=math.hypot(*cross)/2
        volume+=sum(x*y for x,y in zip(a,cross))/6
    need(volume>0,'negative volume')
    return dict(volume_mm3=volume,area_mm2=area,vertices=n,triangles=len(t),faces=len(g),
                **asdict(stats),bounds=summary['bounding_box'],warnings=summary['warnings'],
                cgr=spans,scene_relative=[r[12].offset,r[12].offset+len(scene)])

def generate(code):
    path='graph_examples' if code not in ('K3','K4','K5') else code.lower()
    proof=json.loads((ROOT/f'state/{path}.json').read_text())
    uid=Identity(**proof[code if path=='graph_examples' else 'generation.json']['identity'])
    design=Design.from_dict(json.loads((ROOT/f'examples/graph/{code}.json').read_text()))
    old,_=design.compile(uid)
    return old,with_display(old),design

def release(archives,out):
    import audit_q2,audit_k1,audit_z1,audit_k4,audit_k5
    out.mkdir(parents=True,exist_ok=True)
    results={}
    for label in CODES:
        raw,new,d=generate(label)
        with ZipFile(archives/f'CATIA-{label}-Oeffnungstest.zip') as archive:
            need(raw==archive.read(label+'.CATPart'),'release mismatch')
        path=out/(label+'_1.CATPart')
        with path.open('xb') as f:f.write(new)
        audit={'K4':audit_k4,'K5':audit_k5,'Z1':audit_z1,'Q2':audit_q2}.get(label,audit_k1)
        checks=audit.audit(path,**({'blind':label!='K1'} if audit==audit_k1 else {}))
        need(checks['display_cache'] and checks['roundtrip'],'archive')
        a,b=read_regions(raw),read_regions(new)
        need(all(a[i].payload==b[i].payload for i in range(8,35)),'model changed')
        info=mesh_readback(path.read_bytes())
        ref=d.reference()
        delta=abs(info['volume_mm3']/ref.Volume()-1)
        need(delta<.003 and (label not in ('K5','Q2') or delta<1e-8),'unexpected volume')
        if label in ('Q2','K5'):
            import cadquery as cq
            _,v,t,_=export_mesh_with_faces(path.read_bytes())
            faces=[cq.Face.makeFromWires(cq.Wire.makePolygon([v[i] for i in tri],close=True)) for tri in t]
            body=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
            need(body.isValid() and len(body.Solids())==1,'invalid mesh solid')
            diff=body.cut(ref).Volume()+ref.cut(body).Volume()
            need(abs(diff)<1.e-6,'mesh location error')
            info['symmetric_difference_mm3']=diff
        if label=='K5':
            need(info['triangles']==28 and abs(info['area_mm2']-31240)<1e-6,'K5 geometry')
        results[label]=dict(original=status(raw),source_sha256=hashlib.sha256(raw).hexdigest(),
                          sha256=hashlib.sha256(new).hexdigest(),bytes=len(new),model_unchanged=True,
                          catalog_roundtrip=True,mesh=info,reference_mm3=ref.Volume(),
                          relative_error=delta,catia_tested=False,novoviewer_tested=False)
    return results

if __name__=='__main__':
    report=survey() if len(sys.argv)==1 else release(*map(Path,sys.argv[1:]))
    print(json.dumps(report,indent=2))
