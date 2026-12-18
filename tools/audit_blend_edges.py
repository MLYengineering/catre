"""H-037. Compare the edge incidence classes of a restricted R21 quarter blend.
Offline measurements only. Never invoke a CAD application.
"""
from pathlib import Path
from collections import Counter,defaultdict
from hashlib import sha256
from math import pi,isclose
import json,sys,struct
from catre.cgm_check import objects,counted,decode_targets,payload
from catre.check_document import read_regions
from catre.scope import allocations,need
from audit_q2 import public_refs,read_streams

ROOT=Path(__file__).resolve().parents[1]
def boundary(book,tag,curve,edge,radius):
    (surf,),data=decode_targets(curve,payload(book,curve,24),1)
    need(surf==tag and len(data)==26,'not iso')
    mode,location,u,v=struct.unpack('<H3d',data)
    need(mode in (1,2),'unsupported parameter')
    if mode==2:need(isclose(abs(v-u)/radius,pi/2,abs_tol=1e-6),'not quarter span')
    refs,_=decode_targets(edge,payload(book,edge,94),4)
    links=[]
    for end in refs[2:]:
        rr,_=counted(end,payload(book,end,6))
        links.append(rr[0])
    need(links[0]==links[1],'multiple carrier records')
    return mode,links[0],book[links[0]][0],refs[2:]

def affine(book,pair,tail):
    if len(pair)!=2 or len(tail)!=83 or tail[:3]!=bytes.fromhex('0a0300'):return None
    lines=[decode_targets(k,payload(book,k,24),1)[1] for k in pair]
    if any(len(x) not in (26,50) for x in lines):return None
    (a,b),(u,v)=[struct.unpack('<2d',w[-16:]) for w in lines]
    vals=struct.unpack('<10d',tail[3:])
    scale,offset=vals[5:7]
    direct=[a,b,.001,u,v,scale,offset,a,b,.001]
    return dict(scale=scale,offset=offset,
        endpoint_match=max(abs(x-y) for x,y in zip([a,b],sorted([scale*u+offset,scale*v+offset])))<1e-7,
        simple_layout=max(abs(x-y) for x,y in zip(vals,direct))<1e-7)

def survey(cgm):
    book=objects(cgm)
    ranges={a.tag:[a.start,a.end] for a in allocations(cgm)}
    loops=defaultdict(list)
    for i,(kind,raw) in book.items():
        if kind!=98:continue
        try:refs,_=counted(i,raw)
        except ValueError:continue
        if len(refs)==9:loops[refs[-1]].append((i,refs))
    found=[]
    total=0
    for tag,(kind,raw) in book.items():
        if kind!=55:continue
        try:
            refs,params=counted(tag,raw)
            if len(params)!=28 or [book[t][0] for t in refs]!=[40,39,39,24,24]:continue
            radius=struct.unpack_from('<d',params,4)[0]
            if not radius>0:continue
        except (ValueError,KeyError):continue
        total+=1
        for loop,indices in loops[tag]:
            try:
                segments=[]
                for curve,edge in zip(indices[:-1:2],indices[1::2]):
                    mode,link,typ,ends=boundary(book,tag,curve,edge,radius)
                    pair,tail=counted(link,book[link][1])
                    segments.append(dict(mode=mode,carrier=typ,edge_id=edge,record_id=link,
                      pair_classes=[book[t][0] for t in pair],support_first=bool(pair and pair[0] in refs[3:]),
                      second_is_loop_curve=len(pair)==2 and pair[1]==curve,
                      prefix=tail[:3].hex(),tail_size=len(tail),
                      affine=affine(book,pair,tail) if mode==1 and typ==37 else None,
                      spans=[ranges[t] for t in [curve,edge,*ends,link]]))
                if sorted(x['mode'] for x in segments)!=[1,1,2,2]:continue
                if len({x['edge_id'] for x in segments})!=4:continue
                found.append(dict(blend_id=tag,blend=ranges[tag],loop=ranges[loop],radius_mm=radius,edges=segments))
            except (ValueError,KeyError,IndexError,struct.error):continue
    return dict(cylindrical_blends=total,comparable=found)

def collect(folder):
    refs=public_refs()
    result={}
    for d,raw in sorted(refs.items()):
        try:result[d]=survey(read_streams(raw)['CGMGeom'][0])
        except (KeyError,ValueError) as e:result[d]={'skip':type(e).__name__}
    selected={d:v['comparable'] for d,v in result.items() if v.get('comparable')}
    count=Counter()
    for loops in selected.values():
        for row in loops:
            for e in row['edges']:count[str(e['mode'])+'_'+str(e['carrier'])]+=1
    trials={}
    info=json.loads((ROOT/'state/h036.json').read_text())
    for name,row in info['files'].items():
        raw=(folder/(name+'.CATPart')).read_bytes()
        need(sha256(raw).hexdigest()==row['sha256'],'not the same release')
        r=read_regions(raw)[20]
        trials[name]=dict(sha256=row['sha256'],cgm=[r.offset,r.offset+len(r.payload)],**survey(r.payload))
    return dict(documents=len(refs),selected_documents=len(selected),
      blends=sum(r.get('cylindrical_blends',0) for r in result.values()),
      loops=sum(map(len,selected.values())),
      distinct_surfaces=len({(d,q['blend_id']) for d,li in selected.items() for q in li}),
      distinct_edges=len({(d,e['edge_id']) for d,li in selected.items() for q in li for e in q['edges']}),
      unique_by_class=dict(Counter({(d,e['edge_id']):str(e['mode'])+'_'+str(e['carrier'])
          for d,li in selected.items() for q in li for e in q['edges']}.values())),
      carrier_counts=count,files=result,trials=trials)

if __name__=='__main__':print(json.dumps(collect(Path(sys.argv[1])),indent=2))
