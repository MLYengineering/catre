"""R21 independent direction survey. Ranges relative to CATPrtCont."""
from collections import Counter
import json
from audit_q2 import public_refs, read_streams
from catre.axis_constraints import axis_link, direction
from catre.lineage import records
from catre.graph import word, uint
from catre.links import CORNER_TYPE
from catre.sections import direct
from catre.scope import need
from struct import error


def survey():
    data={}
    omitted=[]
    c=Counter()
    for digest,buf in sorted(public_refs().items()):
        c['documents']+=1
        try:
            p=read_streams(buf)['CATPrtCont'][0]
            rs,w=records(p)
        except (ValueError,KeyError,IndexError,error):
            continue
        c['readable']+=1
        for serial,r in rs.items():
            if r.kind!='ConstraintDYS':continue
            c['constraints']+=1
            try:
                key,i=word(r.data,0,w)
                d=r.data[i:i+52]
                if key!='ftype' or len(d)!=52 or d[:30]!=CORNER_TYPE[:30] or d[34:]!=CORNER_TYPE[34:]:continue
                kind=uint(d,30)
                if kind not in (49,50):continue
                c['descriptors']+=1
                try:
                    k,(a,b),sk=axis_link(r,w)
                except (ValueError,IndexError,error) as exc:
                    omitted.append(dict(file=digest,serial=serial,link=[r.link,r.link_end],reason=str(exc)))
                    continue
                need(rs[sk].kind=='PRTSketch' and rs[a].kind=='2DLine','different family')
                axis=rs[b].kind
            except (ValueError,KeyError,IndexError,error):
                continue
            c['links']+=1
            c[str(k)+'_'+axis]+=1
            try:
                x,y=direction(p,rs[a])
                geom='H' if abs(x)>0.999999 and abs(y)<1e-7 else 'V' if abs(y)>0.999999 and abs(x)<1e-7 else 'oblique'
            except (ValueError,IndexError,error):
                geom='unknown'
            c[str(k)+'_'+geom]+=1
            data.setdefault(digest,[]).append(dict(constraint=serial,kind=k,axis=axis,vector=geom,
                owner=sk,targets=[a,b],link=[r.link,r.link_end],line=[rs[a].offset,rs[a].end],
                support_axis=[rs[b].offset,rs[b].end]))
    return dict(counts=c,files=data,omitted=omitted)

if __name__=='__main__':print(json.dumps(survey(),indent=2))
