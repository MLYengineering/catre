"""Reconstruct local rectangle coordinates from public R21 constraints before reading points."""
import json
from itertools import combinations
from catre.axis_constraints import axis_link,direction
from catre.centering import relationship,local_point,TYPE46
from catre.sketch_dimension import TYPE37,inspect_dimension
from catre.lineage import records
from catre.sections import direct
from catre.scope import need
from audit_q2 import public_refs,read_streams
from audit_sketch_points import members
from solve_centering import eliminate
from survey_centering import survey


def replay(p,rs,w,sk,centers):
    seq=members(rs[sk],w)
    lines=sorted(t for c in centers for t in relationship(rs[c],w)[1][:2])
    ends={a:direct(rs[a].data,w) for a in lines}
    points=sorted(set(e['StartPoint'] for e in ends.values()))
    need(len(points)==4 and set(points)=={e['EndPoint'] for e in ends.values()},'point cycle')
    def coords(line,axis):
        return [2*points.index(ends[line][k])+axis for k in ('StartPoint','EndPoint')]
    axes={}
    equations={}
    measures=[]
    for i in seq:
        r=rs[i]
        if r.kind!='ConstraintDYS':continue
        if TYPE37 in r.data:
            value=inspect_dimension(p,rs,w,i)
            if value['line'] in lines:measures.append(value)
        if not any(TYPE46[:30]+bytes([code])+TYPE46[31:] in r.data for code in (49,50)):continue
        code,(line,axis),owner=axis_link(r,w)
        if line not in lines:continue
        need(owner==sk and rs[axis].kind==('2DAxis_HDirection','2DAxis_VDirection')[code-49],'axis')
        axes[line]=code-49
        row=[0]*9
        a,b=coords(line,1-axes[line])
        row[a],row[b]=1,-1
        equations[i]=row
    need(len(axes)==4,'axes')
    for i in centers:
        _,(a,b,c)=relationship(rs[i],w)
        need(axes[a]==axes[b] and rs[c].kind=='2DAxis_Origin','parallel')
        row=[0]*9
        for line in (a,b):
            for j in coords(line,1-axes[line]):row[j]+=1
        equations[i]=row
    for v in measures:
        line=v['line']
        axis=axes[line]
        a,b=coords(line,axis)
        sign=direction(p,rs[line])[axis]
        need(abs(sign)==1,'axis direction')
        row=[0]*9
        row[a],row[b],row[8]=-sign,sign,v['mm']
        equations[v['constraint']]=row
    rank,sol=eliminate(equations.values())
    result=dict(sketch=sk,lines=lines,points=points,constraints=list(equations),rank=rank,
                direct_lengths=[v['mm'] for v in measures],center_links=list(centers))
    if sol is not None:
        # Only now read the target coordinates from 2DPoint objects.
        actual=[x for j in points for x in local_point(p,rs[j])]
        result.update(predicted=[float(x) for x in sol],stored=actual,
                      max_error_mm=max(float(abs(x-y)) for x,y in zip(sol,actual,strict=True)))
    return result


def run():
    refs=public_refs()
    result=[]
    for h,items in survey()['files'].items():
        pairs=[v for v in items if v.get('kinds',[])[-1:] == ['2DAxis_Origin']]
        if not pairs:continue
        p=read_streams(refs[h])['CATPrtCont'][0]
        rs,w=records(p)
        for a,b in combinations(pairs,2):
            if a['owner']!=b['owner']:continue
            def vertices(t):
                return {v for k in t['targets'][:2] for v in direct(rs[k].data,w).values()}
            if vertices(a)!=vertices(b):continue
            item=replay(p,rs,w,a['owner'],[a['constraint'],b['constraint']])
            result.append(dict(file=h,**item))
    return result

if __name__=='__main__':print(json.dumps(run(),indent=2,allow_nan=False))
