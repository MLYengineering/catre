"""H-044. Resolve distinct quarter-blend edges including incidence references and polarity."""
import json,struct,math
from collections import Counter
from audit_q2 import public_refs,read_streams
from audit_blend_edges import survey
from catre.cgm_check import objects,counted,decode_targets,payload
from catre.scope import need


def inspect(cgm):
    book=objects(cgm)
    edges={}
    for row in survey(cgm)['comparable']:
        blend=row['blend_id']
        support,_=counted(blend,payload(book,blend,55))
        for e in row['edges']:
            i,k=e['edge_id'],e['record_id']
            if i in edges:continue
            ends,flag=decode_targets(i,payload(book,i,94),4)
            pair,t=counted(k,book[k][1])
            kind=book[k][0]
            role='straight' if e['mode']==1 else 'arc'
            need(len(pair)==2 and len(flag)==1 and len(t) in (51,75,83),'unexpected layout')
            vals=struct.unpack('<%dd'%((len(t)-3)//8),t[3:])
            inc=[]
            for pos in ends[2:]:
                uses,tail=counted(pos,payload(book,pos,6))
                need(uses[0]==k and len(uses)==2,'incidence')
                x,c,y,d=struct.unpack('<dIdI',tail)
                mode={k:'carrier',pair[0]:'first',pair[1]:'second'}.get(uses[1],'unresolved')
                residual=None
                if mode in ('carrier','first'):residual=abs(x-y)
                if mode=='second' and len(vals)>=9:residual=abs(x-(y*vals[5]+vals[6]))
                inc.append(dict(refs=uses,mode=mode,params=[x,y],codes=[c,d],residual=residual))
            u,v=[q['params'][0] for q in inc]
            pos=u<v
            codes=e['pair_classes']
            role_ok=(kind==37 and codes==[24,24] and pair[0] in support[3:]) if role=='straight' else (
                (kind==35 and codes==[25,24]) or (kind==36 and codes==[24,24]))
            expected=(41 if pos else 42) if role=='straight' or codes==[24,24] else (33 if pos else 34)
            shape_ok=(len(t)==83 and t[:3]==bytes.fromhex('0a0300')) or (
                role=='arc' and codes==[25,24] and len(t)==75 and t[:3]==bytes.fromhex('0b0300'))
            links_ok=all(q['mode'] in (('first','second','carrier') if role=='straight' else
                       ('carrier','second') if codes==[25,24] else ('first',)) for q in inc)
            mapped=False
            if len(vals)>=9:
                a,b=sorted(vals[5]*x+vals[6] for x in vals[3:5])
                mapped=max(abs(a-vals[0]),abs(b-vals[1]))<1e-7
            edges[i]=dict(blend=blend,span=e['spans'],record=k,role=role,kind=kind,pair=pair,classes=codes,
                prefix=t[:3].hex(),values=vals,edge_flag=flag.hex(),ascending=pos,ends=inc,
                checks=dict(carrier=role_ok,direction=u!=v and flag[0]==expected,encoding=shape_ok,
                            incidence=links_ok,affine=mapped,
                            within=all(vals[0]-1e-7<=x<=vals[1]+1e-7 for x in (u,v))))
    return list(edges.values())


def run():
    files={}
    counts=Counter()
    for h,buf in sorted(public_refs().items()):
        counts['documents']+=1
        try:cgm=read_streams(buf)['CGMGeom'][0]
        except (ValueError,KeyError):continue
        counts['readable']+=1
        items=inspect(cgm)
        if not items:continue
        files[h]=items
        for e in items:
            key=e['role']+'_'+str(e['kind'])
            counts[key]+=1
            counts[key+'_'+e['edge_flag']]+=1
            for field,ok in e['checks'].items():
                counts[key+'_'+field]+=int(ok)
            for x in e['ends']:
                counts[key+'_target_'+x['mode']]+=1
                counts[key+'_end_match']+=int(x['residual'] is not None and x['residual']<1e-7)
    return dict(counts=counts,files=files)

if __name__=='__main__':print(json.dumps(run(),indent=2,allow_nan=False))
