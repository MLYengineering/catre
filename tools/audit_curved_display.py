"""H-035. R21 reference measurements and in-memory candidate comparisons.
Never writes a CATPart or opens a viewer. Reproduces from prior release ZIPs.
"""
import json,sys,struct
from collections import Counter
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
from catpart.geometry.export import export_mesh_with_faces
from catpart.geometry.mesh import mesh_stats
from catpart.geometry.pool import scan_pool_groups
from catpart.geometry.errors import ExportError
from catre.display import Entry,pack,Identity,pack_components,shell
from catre.check_document import read_regions
from catre.curved_display import components
from catre.display_check import probe,check,records
from catre.scope import need
from audit_display import extract
from audit_next import mesh_data
from audit_q2 import public_refs
ROOT=Path(__file__).resolve().parents[1]

def streams(raw):
    inner,spans=extract(raw)
    rr=read_regions(inner)
    need(rr[13].name=='SurfacicReps' and rr[12].name=='MainDataStream','unsupported nested layout')
    ranges={k:[rr[i].offset,rr[i].offset+len(rr[i].payload)]
            for k,i in [('scene',12),('representations',13)]}
    return rr[12].payload,rr[13].payload,dict(cgr=spans,streams=ranges)

def survey():
    data={}
    c=Counter()
    for digest,raw in sorted(public_refs().items()):
        c['documents']+=1
        entry=data[digest]={}
        try:
            a,r,where=streams(raw)
            entry.update(where)
            c['located']+=1
            f,e,v,start=records(r)
            c['simple_reps']+=1
            pool,=scan_pool_groups(a,0,len(a))[0]
            entry.update(point_count=pool.count_field,vertex_count=len(v),
                vertex_codes=[start,len(r)],pool_span=[pool.offset,pool.offset+11+15*pool.count_field])
            c['pair_match']+=int(len(v)==pool.count_field)
            c['with_arcs']+=int(any(t is not None for _,t,_ in e))
            stats=probe(a,r)
            entry.update(stats)
            c['decoded']+=1
            for key in ('ordered_groups','pool_contained','normal_matches','normal_samples'):
                c[key]+=stats[key]
            c['normal_files']+=int(stats['normal_samples']>0)
        except (ValueError,KeyError,IndexError,struct.error,ExportError) as ex:
            entry['stop']='unsupported stream layout' if isinstance(ex,KeyError) else str(ex).split(':')[0][:60]
    return dict(counts=c,files=data)

def candidate(raw):
    r=read_regions(raw)
    need(len(r)==40 and r[35].name.startswith('56c00008_') and r[36].parent==35,'own display layout only')
    scene,reps,_=streams(raw)
    n=probe(scene,reps)['samples']
    mesh=shell(r[20].payload,r[23].payload)
    if len({v for path in mesh[2].values() for v in path})!=n:
        mesh=shell(r[20].payload,r[23].payload,half_steps=16)
    need(len({v for path in mesh[2].values() for v in path})==n,'unsupported sampling')
    host,nonce,epoch,slot=struct.unpack('<4I',bytes.fromhex(r[2].name[1:]))
    need((host,slot)==(0x56c00008,0x3b),'unsupported origin')
    low,high=struct.unpack('>II',r[2].times[:8])
    ticks=low+(high<<32)
    a=Identity(epoch,nonce,elapsed=ticks//10_000_000-11644473600-epoch)
    data=pack_components(components(mesh),a,ticks)
    entries=[Entry(v.name,v.parent,v.payload if v.kind==2 else None,v.marker) for v in r.values()]
    entries[34]=Entry(r[36].name,35,data)
    result=pack(entries,r[2].name,ticks)
    fresh=read_regions(result)
    need([i for i in r if r[i].payload!=fresh[i].payload]==[36],'model change')
    # Cross-check the decoded graphics against the shell, including order of
    # coordinates relative to the vertex identifiers in the second stream.
    scene,reps,_=streams(result)
    verify_links(scene,reps,mesh)
    return result

def verify_links(scene,reps,mesh):
    _,coords,paths,uses,faces,_,_=mesh
    f,e,v,_=records(reps)
    pool,=scan_pool_groups(scene,0,len(scene))[0]
    need(len(v)==len(coords) and dict(zip(v,pool.vertices,strict=True))==coords,'vertex id mapping')
    tags=[uid for uid,_,_ in f]
    need(set(tags)==set(faces) and {uid for uid,_,_ in e}==set(paths),'topology ids')
    for uid,curve,pair in e:
        need(set(uses[uid])=={tags[i] for i in pair},'edge id mapping')
        need((curve is not None)==(len(paths[uid])>2),'curve mapping')

def sources(folder):
    for code,names,archive in [('k51',['Z1','K1','K2','K3','K4','K5'],'K5.1-Anzeigetest'),
        ('k67',['K6A','K6B','K7','K7_22'],'K6-K7-Testpaket'),
        ('k61',['K6A_1','K6B_1','K6A_32'],'K6.1-NovoViewer'),('k8',['K8','K8_R10','K8_L'],'K8-Testpaket')]:
        metadata=json.loads((ROOT/'state'/('release_'+code+'.json')).read_text())
        with ZipFile(folder/('CATIA-'+archive+'.zip')) as z:
            for n in names:
                name=n+'_1' if code=='k51' else n
                prefix='Weitere_Modelle/' if code=='k51' and n!='K5' else ''
                data=z.read(prefix+name+'.CATPart')
                need(sha256(data).hexdigest()==metadata[n]['sha256'],'release mismatch')
                yield name,data

def compare(folder):
    results={}
    for name,raw in sources(folder):
        scene,reps,where=streams(raw)
        old=probe(scene,reps)
        entry=results[name]=dict(source_sha256=sha256(raw).hexdigest(),source=dict(old,**where))
        if old['normal_count']==0:
            need(old['vertex_count_ok'],'planar regression')
            continue
        data=candidate(raw)
        scene,reps,where=streams(data)
        report=check(scene,reps)
        summary,vertices,triangles,groups=export_mesh_with_faces(data)
        stats=mesh_stats(triangles)
        need(stats.closed and stats.oriented and stats.manifold and not summary['warnings'],'export')
        need(len(vertices)==report['samples'] and len(groups)==report['face_count'],'mesh counts')
        identical=mesh_data(data)==mesh_data(raw)
        need(identical,'unexpected shape change')
        entry['offline']=dict(report,**where,sha256=sha256(data).hexdigest(),changed_payloads=[36],topology_ids_checked=True,
            triangles=len(triangles),same_oriented_triangles=identical,viewer_tested=False,catia_tested=False)
    return results

if __name__=='__main__':
    print(json.dumps(dict(references=survey(),trials=compare(Path(sys.argv[1]))),indent=2))
