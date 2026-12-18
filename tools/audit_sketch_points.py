"""Measure four-line PRTSketch members in the R21 public dev set. No viewer."""
from collections import Counter
import json
from audit_q2 import public_refs,read_streams
from catre.lineage import records
from catre.sections import compact_at,direct
from catre.graph import word
from catre.scope import need
from catre.links import CORNER_TYPE

def members(row,words):
    key,pos=word(row.data,0,words)
    need(key=='_FtrList','sketch members')
    n,pos=compact_at(row.data,pos)
    need(n<=len(row.data)//2 and row.data[pos]==129,'membership count')
    result=[]
    for _ in range(n):
        k,pos=compact_at(row.data,pos+1)
        need(row.data[pos]==129,'membership separator')
        result.append(k)
    return result

def measure(p):
    rows,w=records(p)
    found={}
    for i,r in rows.items():
        if r.kind!='PRTSketch':continue
        try:
            objs=[rows[k] for k in members(r,w)]
            lines=[v for v in objs if v.kind=='2DLine']
            if len(lines)!=4:continue
            links=[direct(q.data,w) for q in lines]
            edges=[(l['StartPoint'],l['EndPoint']) for l in links]
            keys={v for e in edges for v in e}
            kinds=Counter(rows[k].kind for k in keys)
            chain=all(x[1]==y[0] for x,y in zip(edges,edges[1:]+edges[:1]))
            cs=[x for x in objs if x.kind=='ConstraintDYS']
            corners=sum(CORNER_TYPE in x.data for x in cs)
            found[i]=dict(sketch=[r.offset,r.end],link_ranges=[[q.link,q.link_end] for q in lines],
                edges=edges,unique=len(keys),kinds=kinds,cycle_in_order=chain,
                constraint_count=len(cs),corner_signatures=corners)
        except (ValueError,KeyError,IndexError):continue
    return found

def survey():
    data={}
    c=Counter()
    for d,raw in sorted(public_refs().items()):
        c['documents']+=1
        try:report=data[d]=measure(read_streams(raw)['CATPrtCont'][0])
        except (KeyError,ValueError,IndexError):
            data[d]=None
            continue
        c['readable']+=1
        c['found_files']+=int(bool(report))
        for row in report.values():
            c['four_lines']+=1
            c['points_'+str(row['unique'])]+=1
            if row['unique']==4 and row['cycle_in_order']:c['shared_cycle']+=1
            if row['unique']==8 and row['corner_signatures']==4 and row['constraint_count']==4:c['eight_four']+=1
    return {'counts':c,'files':data}

if __name__=='__main__':print(json.dumps(survey(),indent=2))
