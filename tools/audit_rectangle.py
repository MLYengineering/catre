"""Measure four-sided planar inner boundaries and sketch ancestry in R21 dev."""
from collections import Counter
import json
from audit_q2 import public_refs,read_streams
from catre.cgm_check import objects,counted
from catre.scope import allocations,read_graph
from catre.lineage import history

def survey():
    report={}
    counts=Counter()
    for digest,raw in sorted(public_refs().items()):
        entry=report[digest]={}
        try:
            st=read_streams(raw)
            cg=st['CGMGeom'][0]
            book=objects(cg)
        except (KeyError,ValueError) as err:
            entry['skip']=str(err)
            continue
        counts['cgm_files']+=1
        ranges={f.tag:[f.start,f.end] for f in allocations(cg)}
        rims=entry['rims']=[]
        for tag,(kind,v) in book.items():
            if kind!=95:continue
            try:
                refs,_=counted(tag,v)
                if len(refs)<3 or book[refs[0]][0]!=39:continue
                for n in refs[2:]:
                    if book[n][0]!=98:continue
                    ls,t=counted(n,book[n][1])
                    if len(ls)==9 and ls[-1]==refs[0] and all(book[k][0]==24 for k in ls[:-1:2]):
                        counts['inner_four_lines']+=1
                        counts['reversed_all']+=int(t==bytes.fromhex('845092040000'))
                        rims.append(dict(face=ranges[tag],loop=ranges[n],control=t.hex()))
            except (KeyError,IndexError,ValueError):continue
        try:
            g=st['CATMFBRP'][0]
            sc,ce,_=read_graph(g)
            ops,_=history(st['CATPrtCont'][0],g)
        except (KeyError,ValueError) as err:
            entry['scope_skip']=str(err)
            continue
        counts['history_files']+=1
        hits=entry['pockets']=[]
        for op in ops:
            if op.kind!='Pocket':continue
            counts['id_pockets']+=1
            sk=[s for s in sc.values() if s.feature==op.sketch]
            if len(sk)!=1 or len(sk[0].nodes)!=4:continue
            counts['four_nodes']+=1
            ns=sk[0].nodes
            tools=[s for s in sc.values() if s.feature==op.operation]
            if len(tools)!=1 or len(tools[0].nodes)!=6:continue
            counts['six_nodes']+=1
            def span(node):
                i=node.offset
                return [i,i+10+int.from_bytes(g[i+6:i+10],'little')]
            links=[(ce[j].details[3:8].hex(),[ns.index(t) if t in ns else -1 for t in ce[j].parents])
                   for j in tools[0].nodes]
            parents=[q for _,ps in links for q in ps if q>=0]
            counts['bijection']+=int(sorted(parents)==[0,1,2,3])
            counts['cap_pair']+=int({k for k,_ in links}>={'0100000031','0100000032'})
            hits.append(dict(operation=op.record,sketch=span(sk[0]),tool=span(tools[0]),links=links))
    return dict(files=len(report),counts=counts,details=report)

if __name__=='__main__':print(json.dumps(survey(),indent=2))
