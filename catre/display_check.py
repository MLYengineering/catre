"""Independent, bounded consistency tests for a small subset of R21 graphics.
Input: individual SceneGraph and SurfacicReps bytes. Does not import the writer.
"""
from collections import Counter
from math import hypot,sqrt,dist,isfinite
from struct import unpack_from
from .scope import need

WRAP=bytes.fromhex('102404ffff000000')
def records(raw):
    need(raw[0]==255 and int.from_bytes(raw[1:5],'little')==len(raw),'reps extent')
    need(raw[5:13]==bytes.fromhex('db0f493fa5d46853') and raw[13]==0,'prefix')
    f,e,v=[],[],[]
    i=14
    while i+8<=len(raw) and raw[i+6:i+8] in (b'32',b'33'):
        uid,size=unpack_from('<IH',raw,i)
        need(size in (2,26) and i+size+47<=len(raw),'surface descriptor')
        chart=unpack_from('>6f',raw,i+8) if size==26 else None
        i+=size+47
        need(raw[i-1] in (1,255),'face trailer')
        f.append((uid,chart,raw[i-1]))
    while i+11<=len(raw) and raw[i]==96:
        uid,size=unpack_from('<IH',raw,i+1)
        need(size in (2,18) and i+size+9<=len(raw),'edge descriptor')
        need(raw[i+7:i+9]==(b'36' if size==2 else b'37'),'edge class')
        curve=unpack_from('>4f',raw,i+9) if size==18 else None
        i+=size+9
        e.append((uid,curve,tuple(raw[i-2:i])))
    start=i
    while i+7<=len(raw) and raw[i]==84 and raw[i+5:i+7]==b'\0\0':
        v.append(unpack_from('<I',raw,i+1)[0])
        i+=7
    need(f and e and v and i==len(raw),'unsupported representation type')
    return f,e,v,start

def probe(scene,reps):
    from catpart.geometry.pool import scan_pool_groups
    from catpart.geometry.composite import find_list_node,decode_region,layout
    from catpart.geometry.facets import read_count,STRIP_RE
    f,e,v,first=records(reps)
    pools,kinds=scan_pool_groups(scene,0,len(scene))
    pool,=pools
    q,n,m=find_list_node(scene,0,len(scene))
    need(m<=n,'prefix too long')
    _,_,_,start,count=layout(q,n)
    pts=[p for _,p in decode_region(q,n)[0]]
    anchor=scene.index(q)
    end=anchor+start+count*4
    a=[p for p in pts[:m] if p is not None]
    b=[p for p in pts[m:] if p is not None]
    result=dict(samples=n,normal_count=m,face_count=len(f),edge_count=len(e),
                edges_with_arc=sum(t is not None for _,t,_ in e),
                vertex_count=len(v),point_count=pool.count_field,
                vertex_count_ok=pool.count_field==len(v),vertex_codes=[first,len(reps)],
                positions=[anchor+start,end],pool_span=[pool.offset,pool.offset+11+15*pool.count_field],
                ordered_groups=a==sorted(a) and b==sorted(b),pool_contained=set(pool.vertices)<=set(pts),
                smooth_group=b'\x01\x02' in kinds,normal_matches=0,normal_samples=0)
    if m:
        length,j=read_count(scene,end)
        fac=STRIP_RE.search(scene,end)
        if fac and length==2*m and j+length*2+(m+1)//2==fac.start()-9:
            masks=scene[j+length*2:fac.start()-9]
            result['normal_span']=[end,fac.start()-9]
            for i,pt in enumerate(pts[:m]):
                if pt is None:continue
                x,y,_=pt
                flags=(masks[i//2]>>(4*(i%2)))&15
                if flags>5:continue
                vec=[t/32767 for t in unpack_from('<hh',scene,j+i*4)]
                root=1-sum(t*t for t in vec)
                if root<0:continue
                vec.insert(flags//2,(-1 if flags&1 else 1)*sqrt(root))
                errors=[]
                for _,chart,_ in f:
                    if not chart: continue
                    cx,cy,cz,ax,ay,az=chart
                    if abs(ax)+abs(ay)>1e-6 or abs(az)<1e-6:continue
                    if abs(hypot(x-cx,y-cy)-abs(az))>1.e-4:continue
                    errors.append(dist(vec,[(x-cx)/az,(y-cy)/az,0.]))
                if errors:
                    result['normal_samples']+=1
                    result['normal_matches']+=int(min(errors)<1.e-4)
    return result

def check(scene,reps):
    """For the new small vertical R21 models only. No HTML/GUI application."""
    from catpart.geometry.pool import scan_pool_groups
    from catpart.geometry.composite import find_list_node,decode_region
    result=probe(scene,reps)
    f,e,v,_=records(reps)
    need(result['vertex_count_ok'] and result['pool_contained'],'vertex association')
    need(result['ordered_groups'] and result['smooth_group'],'pool groups')
    need(result['normal_matches']==result['normal_samples']==result['normal_count']>0,'normals')
    ids=[u for u,_,_ in f+e]+v
    need(len(ids)==len(set(ids)),'reused CGM identifier')
    q,n,m=find_list_node(scene,0,len(scene))
    pts=[p for _,p in decode_region(q,n)[0]]
    need(n<=65535 and len(set(pts))==n and None not in pts,'point ranks')
    width=2 if n>=255 else 1
    def ranks(p,size):
        need(size<255 and p+width*size<=len(scene),'display run length')
        return unpack_from(f'>{size}H',scene,p) if width==2 else scene[p:p+size]
    # Decode the counts, normals and indices from the actual byte boundaries.
    p=result['normal_span'][1]
    need(scene[p+4:p+8]==bytes.fromhex('0004020a') and scene[p+8]==len(f),'face count')
    p+=9
    used=set()
    outer=[]
    for _,chart,_ in f:
        need(scene[p]==1,'face header')
        kind,parts=scene[p+1:p+3]
        need(kind in (66,74,75,76) and (kind==66)==bool(chart),'face geometry')
        single=0
        if kind==0x4b:
            single,parts=parts,scene[p+3]
            need(width==2 and 0<single<255 and 0<parts<=64,'mixed face counts')
            p+=1
        need(scene[p+3]==255,'face header')
        total=unpack_from('<I',scene,p+4)[0]
        p+=8 if chart else 20
        counts=[3]*single+list(scene[p:p+parts]);p+=parts
        need(sum(counts)==total and min(counts)>=3,'face lengths')
        seen=Counter()
        for size in counts:
            seq=ranks(p,size);p+=width*size
            need(max(seq)<(m if chart else n),'rank range')
            if chart:used.update(seq)
            for k in range(2,len(seq)):
                tri=(seq[0] if kind==76 else seq[k-2],seq[k-1],seq[k])
                need(len(set(tri))==3,'collapsed indices')
                for t in range(3):seen[tuple(sorted((tri[t-1],tri[t])))]+=1
        need(max(seen.values())<=2,'non-manifold patch')
        outer.append({key for key,vv in seen.items() if vv==1})
    need(used==set(range(m)),'normal prefix coverage')
    p+=8*len(f)
    pools,_=scan_pool_groups(scene,0,len(scene))
    pool,=pools
    endpoints=set()
    incident=Counter()
    idx=0
    for group in (1,2):
        if group==2:
            need(scene[p:p+8]==WRAP,'edge wrapper')
            p+=8
        need(scene[p:p+2]==bytes((1,group)),'edge group')
        count=scene[p+2];p+=3
        for _ in range(count):
            _,curve,pair=e[idx];idx+=1
            need(scene[p]==2 and len(set(pair))==2 and max(pair)<len(f),'edge neighbors')
            size=scene[p+1];p+=2
            seq=ranks(p,size);p+=width*size
            need(size>=2 and max(seq)<n and (size>2)==bool(curve),'edge kind')
            endpoints.update([pts[seq[0]],pts[seq[-1]]])
            for i,j in zip(seq,seq[1:]):
                key=tuple(sorted((i,j)))
                for t in pair:
                    need(key in outer[t],'face adjacency')
                    outer[t].remove(key)
                incident[key]+=1
            if curve:
                x,y,z,r=curve
                need(r>0 and all(isfinite(d) for d in curve),'arc parameters')
                for k in seq:
                    u,w,h=pts[k]
                    need(abs(h-z)<1.e-5 and abs(hypot(u-x,w-y)-r)<1.e-5,'arc sample')
    need(idx==len(e) and not any(outer) and max(incident.values())==1,'unpaired boundary')
    need(pool.offset==p and endpoints==set(pool.vertices) and len(endpoints)==len(v),'true endpoints')
    return result
