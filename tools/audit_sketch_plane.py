"""H-038. R21 sketch ownership and neutral geometry tests on our own K5 series."""
from pathlib import Path
from dataclasses import replace
from hashlib import sha256
from collections import Counter
import json,sys,struct
from zipfile import ZipFile
from audit_k5 import audit
from audit_q2 import public_refs,read_streams
from audit_next import design,Identity,read_regions,mesh_data,delta
from catre.cgm_check import objects,payload
from catre.sketch_plane import plane_links
from catre.scope import allocations,read_graph,need
from catre.k5 import create_k5,verify_k5
from catre.display import with_display
from catre.lineage import records
from catre.sections import compact_at
from catre.graph import word
from catre.block_check import line_points

ROOT=Path(__file__).resolve().parents[1]
def inspect(p,cgm,g):
    rs,w=records(p)
    scopes,_,_=read_graph(g)
    book=objects(cgm)
    ranges={a.tag:[a.start,a.end] for a in allocations(cgm)}
    by={q.feature:q for q in scopes.values()}
    need(len(by)==len(scopes),'ambiguous scopes')
    out={}
    for sk,row in rs.items():
        if row.kind!='PRTSketch' or sk not in by or len(by[sk].nodes)!=4:continue
        try:
            key,pos=word(row.data,0,w)
            need(key=='_FtrList','unexpected first field')
            n,pos=compact_at(row.data,pos)
            need(n>=2 and row.data[pos]==129,'membership count')
            solver,pos=compact_at(row.data,pos+1)
            need(rs[solver].kind=='SolveManager' and row.data[pos]==129,'solver membership')
            ss,pos=compact_at(row.data,pos+1)
            need(rs[ss].kind=='SketchSupport' and row.data[pos]==129,'support membership')
            entry=plane_links(book,by[ss].body,by[sk].body)
            ids=[entry['support']]+[x[k] for x in entry['links'] for k in ('curve','plane','edge')]
            entry.update(record=[row.offset,row.end],member_links=[row.link,row.link_end],
                support_serial=ss,geometry={i:ranges[i] for i in sorted(set(ids))})
            out[sk]=entry
        except (ValueError,KeyError,IndexError,struct.error):continue
    return out

def survey():
    data={}
    c=Counter()
    for h,b in sorted(public_refs().items()):
        c['documents']+=1
        try:
            s=read_streams(b)
            q=data[h]=inspect(*[s[k][0] for k in ('CATPrtCont','CGMGeom','CATMFBRP')])
            c['readable']+=1
            if q:c['comparable_files']+=1
            c['sketches']+=len(q)
            c['matched']+=sum(int(v['matched']) for v in q.values())
        except (ValueError,KeyError,IndexError,struct.error) as e:
            data[h]={'skip':type(e).__name__}
    return dict(counts=c,files=data)

def examine(buf):
    r=read_regions(buf)
    p,cgm,g=[r[i].payload for i in (16,20,23)]
    entries=inspect(p,cgm,g)
    rs,_=records(p)
    need(set(entries) in ({15,53},{15,55}),'missing sketch')
    for sk,entry in entries.items():
        lines=[line_points(p[rs[i].offset:rs[i].end]) for i in range(sk+6,sk+10)]
        need(all(a[1]==b[0] for a,b in zip(lines,lines[1:]+lines[:1])),'gap')
        pts=[x[0] for x in lines]
        need(len(set(pts))==4,'coincident corners')
        for (x,y),(u,v),(s,t) in zip(pts,pts[1:]+pts[:1],pts[2:]+pts[:2]):
            need((u-x)*(t-v)-(v-y)*(s-u)>0,'nonconvex corner')
        entry['lines']=lines
        entry['plane_payloads_equal']=all(payload(objects(cgm),entry['support'],39)==
                payload(objects(cgm),link['plane'],39) for link in entry['links'])
    return dict(sha256=sha256(buf).hexdigest(),sketches=entries,
        ranges={i:[r[i].offset,r[i].offset+len(r[i].payload)] for i in [16,20,23,36]})

def run(original,dest):
    import cadquery as cq
    dest.mkdir(exist_ok=False,parents=True)
    with ZipFile(original) as z:raw=z.read('K5_1.CATPart')
    need(sha256(raw).hexdigest()==json.loads((ROOT/'state/release_k51.json').read_text())['K5']['sha256'],'K5_1 release')
    old=examine(raw)
    need(not old['sketches'][53]['matched'] and old['sketches'][15]['matched'],'source')
    q=survey()
    results={}
    base=design('K5').native_model()[1]
    for i,depth in enumerate((10,12,16)):
        part=replace(base,cutter=replace(base.cutter,height=depth))
        uid=Identity(1797341000+i,38110+i)
        def make(local):return with_display(create_k5(part,uid,local_plane=local))
        control=make(False)
        name='K5_2' if i==0 else 'ref_'+str(depth)
        path=dest/(name+'.CATPart')
        path.write_bytes(make(True))
        new=path.read_bytes()
        need(new==make(True),'reproducibility')
        verify_k5(new,require_local_plane=True)
        a,b=read_regions(control),read_regions(new)
        changed=[k for k in a if a[k].payload!=b[k].payload]
        need(changed==[20] and mesh_data(control)==mesh_data(new),'multiple payload changes')
        if not i:need(mesh_data(raw)==mesh_data(new),'different original shape')
        st=path.with_suffix('.step')
        check=audit(path,st)
        back=cq.importers.importStep(str(st)).val()
        ref=cq.Workplane('XY').rect(140,80).extrude(16).val().cut(cq.Workplane('XY').rect(60,30).extrude(depth).val())
        err=delta(ref,back)
        need(err<1e-6,'difference from reference solid')
        results[name]=dict(**examine(new),changed_payloads_same_uid=changed,tests=check,symmetric_difference_mm3=err)
    return dict(references=q,source=old,trials=results)

if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2])),indent=2))
