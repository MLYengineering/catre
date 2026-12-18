"""H-043. Classify every matched R21 ftype-46 prefix before measuring distances."""
from collections import Counter
import json
from struct import error
from audit_q2 import public_refs,read_streams
from audit_sketch_points import members
from catre.lineage import records
from catre.spec_stream import ref
from catre.centering import TYPE46,relationship,distances
from catre.sections import direct
from catre.scope import need


def survey():
    files={}
    counts=Counter()
    for digest,buf in sorted(public_refs().items()):
        counts['documents']+=1
        try:
            p=read_streams(buf)['CATPrtCont'][0]
            rs,w=records(p)
        except (ValueError,KeyError,IndexError,error):
            continue
        counts['readable']+=1
        if 'ftype' not in w:continue
        marker=ref(w,'ftype')+TYPE46[:34]
        for serial,r in rs.items():
            if r.kind!='ConstraintDYS' or marker not in r.data:continue
            counts['hits']+=1
            item=dict(constraint=serial,link=[r.link,r.link_end],record=[r.offset,r.end])
            try:
                owner,triple=relationship(r,w)
                kinds=[rs[t].kind for t in triple]
                counts[' / '.join(kinds)]+=1
                item.update(owner=owner,targets=triple,kinds=kinds,
                            ranges=[[rs[t].offset,rs[t].end] for t in triple])
                a,b,c=triple
                if kinds[:2]!=['2DLine','2DLine']:continue
                origin=kinds[2]=='2DAxis_Origin'
                profile=rs[owner]
                seq=members(profile,w)
                need(profile.kind=='PRTSketch' and {a,b,serial}<=set(seq),'membership')
                if origin:
                    support=direct(rs[c].data,w)['PlanarSupport']
                    need(support in seq and rs[support].kind=='SketchSupport' and
                         c in members(rs[support],w),'origin support')
                else:
                    need(c in seq,'point ownership')
                info=distances(p,rs,triple)
                item.update(info)
                counts['origin' if origin else 'point']+=1
                counts['centered' if info['centered'] else 'different']+=1
                if origin and info['centered']:counts['origin_centered']+=1
            except (ValueError,KeyError,IndexError,error) as exc:
                item['reason']=str(exc)
                counts['open '+str(exc)]+=1
            finally:
                files.setdefault(digest,[]).append(item)
    return dict(counts=counts,files=files)


if __name__=='__main__':print(json.dumps(survey(),indent=2,allow_nan=False))
