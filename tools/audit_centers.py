"""Measure full circles against CGM curves of the same R21 development sketch."""
from collections import Counter,defaultdict
from math import tau,dist
import json,struct
from audit_q2 import public_refs,read_streams
from catre.lineage import records
from catre.sections import compact_at
from catre.scope import read_graph,allocations,need
from catre.cgm_check import objects,payload,decode_targets,counted
from catre.circle_check import circle

def measure():
    entries={}
    counts=Counter()
    for digest,raw in sorted(public_refs().items()):
        entry=entries[digest]={}
        try:
            st=read_streams(raw)
            spec,cgm=st['CATPrtCont'][0],st['CGMGeom'][0]
            rows,_=records(spec)
            scopes,cells,_=read_graph(st['CATMFBRP'][0])
            book=objects(cgm)
            frames={f.tag:f for f in allocations(cgm)}
        except (ValueError,KeyError) as err:
            entry['skip']=str(err)
            continue
        counts['readable']+=1
        curves=defaultdict(set)
        for group in scopes.values():
            if group.feature not in rows or rows[group.feature].kind!='PRTSketch':
                continue
            for key in group.nodes:
                try:
                    edge=int.from_bytes(cells[key].details[-5:-1],'little')
                    *_,left,right=decode_targets(edge,payload(book,edge,94),4)[0]
                    for point in (left,right):
                        _,c=counted(point,payload(book,point,6))[0]
                        curves[group.feature].add((c,circle(book,c)[1:]))
                except (KeyError,ValueError,IndexError,struct.error):
                    continue
        examples=entry['circles']=[]
        for r in rows.values():
            if r.kind!='2DCircle': continue
            counts['circle_rows']+=1
            start=spec.find(bytes.fromhex('e8e407378881'),r.offset,r.end)
            if start<0:continue
            i=start+6
            values=[]
            for _ in range(6):
                if spec[i]==230:
                    values.append(struct.unpack_from('<d',spec,i+1)[0])
                    i+=9
                elif spec[i] in (231,232,233):
                    values.append(232-spec[i])
                    i+=1
                else:break
            if len(values)!=6 or values[2]!=0 or values[4:]!=[0,tau] or spec[i]!=231:continue
            counts['full']+=1
            pos=(values[0],values[1],values[3])
            case=dict(serial=r.serial,range=[start,i+1],xyr=pos)
            examples.append(case)
            if spec[r.link+6]!=84:continue
            _,j=compact_at(spec,r.link+8)
            parent,j=compact_at(spec,j)
            parent2,j=compact_at(spec,j)
            if parent!=parent2 or parent not in rows or rows[parent].kind!='PRTSketch':continue
            case['sketch']=parent
            matches=[c for c,xyz in curves[parent] if dist(xyz,pos)<1.e-7]
            case['matches']=[[frames[c].start,frames[c].end] for c in sorted(matches)]
            case['charts_in_scope']=len(curves[parent])
            if curves[parent]:counts['with_chart']+=1
            if matches and abs(pos[0]-pos[1])>1e-7:
                counts['swap_tested']+=1
                swapped=pos[1],pos[0],pos[2]
                hit=any(dist(xyz,swapped)<1e-7 for _,xyz in curves[parent])
                counts['swap_matches']+=int(hit)
                case['swap_matches']=hit
            if not matches and curves[parent]:
                case['nearest']=min((xyz for _,xyz in curves[parent]),key=lambda xyz:dist(xyz,pos))
            if matches:
                counts['match']+=1
                counts['both_nonzero']+=int(all(abs(x)>1e-8 for x in pos[:2]))
                counts['one_or_more_nonzero']+=int(any(abs(x)>1e-8 for x in pos[:2]))
                counts['unique']+=int(len(matches)==1)
        if any(c.get('matches') for c in examples):counts['files_matched']+=1
    return dict(files=len(entries),counts=counts,details=entries)

if __name__=='__main__':print(json.dumps(measure(),indent=2))
