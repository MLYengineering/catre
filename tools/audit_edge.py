"""Public R21 dev cases only. Trace the two location records per ribbon."""
import json,re,struct
from collections import Counter
from audit_q2 import public_refs,read_streams
from catre.edge_ref import fields,radius,edge_path
from catre.lineage import serial_fields,records,history
from catre.scope import read_graph,allocations
from catre.cgm_check import objects,counted,payload

def audit():
    c=Counter()
    hits=[]
    errors=Counter()
    for d,b in sorted(public_refs().items()):
        c['documents']+=1
        try:
            st=read_streams(b)
            p=st['CATPrtCont'][0]
            rows,w=records(p)
        except (ValueError,KeyError):continue
        c['parsed']+=1
        if not any(r.kind=='EdgeFillet' for r in rows.values()):continue
        c['with_fillet']+=1
        try:
            g=st['CATMFBRP'][0]
            ss,cc,_=read_graph(g)
            cg=st['CGMGeom'][0]
            book=objects(cg)
            ff={f.tag:[f.start,f.end] for f in allocations(cg)}
            scope={s.feature:s for s in ss.values()}
            steps,_=history(p,g)
            confirmed={s.operation for s in steps if s.scope_ok and s.serial_ok and s.kind=='EdgeFillet'}
            c['graphs']+=1
        except (ValueError,KeyError,IndexError,struct.error):
            confirmed=set()
        for i,r in rows.items():
            if r.kind!='EdgeFillet':continue
            c['fillets']+=1
            c['history_ok']+=int(i in confirmed)
            try:
                f=serial_fields(r,w)
                ribbons=f['RibbonList']
                prev=f['ResultIN'][0]
                c['lists']+=1
            except (ValueError,KeyError,IndexError):continue
            for rid in ribbons:
                c['ribbons']+=1
                if rows[rid].kind!='CstEdgeRibbon':continue
                c['constant']+=1
                obj,=fields(rows[rid],w)['ObjectList']
                c['target_'+rows[obj].kind]+=1
                if rows[obj].kind=='FeatureRSUR':
                    errors['surface selection']+=1
                    continue
                try:
                    path=edge_path(p,rows,w,i,rid)
                except (ValueError,KeyError,IndexError,struct.error) as ex:
                    errors[str(ex)]+=1
                    continue
                c['paths']+=1
                hit=dict(sha=d,operation=i,prior=prev,op_span=[r.offset,r.end],**path)
                hits.append(hit)
                faces=path['faces']
                if all(re.fullmatch(r'2\(E,0\(E,\d+\)\)',text) and len(ids)==2 for text,ids in faces):
                    if faces[0][1]==faces[1][1] and [rows[k].kind for k in faces[0][1]]==['Pad','PRTSketch']:
                        c['same_pad_walls']+=1
                        hit['pad_walls']=True
                try:
                    val,span=radius(p,rows[path['radius']],w)
                    hit.update(mm=val,site=span)
                    c['explicit']+=1
                except (ValueError,KeyError,IndexError,struct.error):continue
                if i not in confirmed:continue
                try:
                    edge=scope[path['ids'][1]]
                    result=scope[f['ResultOUT']]
                    parents={frozenset(cc[k].parents) for k in edge.nodes if len(cc[k].parents)==2}
                    if not parents:continue
                    c['parent_pair']+=1
                    candidates=[cc[k] for k in result.nodes if cc[k].owner==result.serial and frozenset(cc[k].parents) in parents]
                    if not candidates:continue
                    c['matching_pair']+=1
                    for cell in candidates:
                        face=int.from_bytes(cell.details[-5:-1],'little')
                        refs,_=counted(face,payload(book,face,95))
                        surf=refs[0]
                        refs,data=counted(surf,payload(book,surf,55))
                        if len(refs)!=5 or len(data)!=28:continue
                        rad=struct.unpack_from('<d',data,4)[0]
                        hit.update(surface_mm=rad,face_span=ff[face],surface_span=ff[surf],
                                   radius_span=[ff[surf][1]-24,ff[surf][1]-16],
                                   geometry=book[refs[0]][0],edge_parents=cell.parents)
                        c['blend_records']+=1
                        c['equal_radius']+=int(abs(rad-val)<1e-8)
                        if book[refs[0]][0]==40:
                            c['cylinders']+=1
                            c['two_planes']+=int(all(book[k][0]==39 for k in refs[1:3]))
                        break
                except (KeyError,ValueError,IndexError,struct.error):pass
    return dict(counts=c,skipped_paths=errors,hits=hits)

if __name__=='__main__':print(json.dumps(audit(),indent=2))
