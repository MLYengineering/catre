"""Measure compact Pad face names in the public R21 set only."""
from collections import Counter
import json
from audit_q2 import public_refs,read_streams
from catre.lineage import history,records,serial_fields
from catre.sections import compact_at
from catre.spec_stream import ref
from catre.scope import read_graph

def survey():
    totals=Counter()
    hits=[]
    def span(s,g):
        i=s.offset
        return [i,i+10+int.from_bytes(g[i+6:i+10],'little')]
    for d,b in sorted(public_refs().items()):
        totals['documents']+=1
        try:
            st=read_streams(b)
            p=st['CATPrtCont'][0]
            g=st['CATMFBRP'][0]
            rows,w=records(p)
            ops,_=history(p,g)
            scopes,cells,_=read_graph(g)
        except (ValueError,KeyError):continue
        totals['readable']+=1
        for op in ops:
            if op.kind=='Pocket' and op.prior:
                totals['continuing_pockets']+=1
                totals['confirmed_pockets']+=int(op.serial_ok and op.scope_ok)
        for r in rows.values():
            if r.kind!='SketchSupport':continue
            totals['supports']+=1
            try:
                t=rows[serial_fields(r,w)['GenerElts']]
                if t.kind!='FeatureFSUR':continue
                totals['fsur']+=1
                attrs=serial_fields(t,w)
                u=rows[attrs['Support']]
                brp=rows[attrs['Label']]
                if u.kind!='Pad' or brp.kind!='BrpRsur':continue
                totals['pad']+=1
                a=rows[serial_fields(brp,w)['_Support']]
                if a.kind!='ShortBrpLocation':continue
                record=p[a.offset:a.end]
                matches=[n for n in ('1','2') if b'\x87\x812(E,'+n.encode()+b')\xfe' in record]
                if len(matches)!=1:continue
                n=matches[0]
                totals['cap']+=1
                face,=[q for q in scopes.values() if q.feature==t.serial]
                pad,=[q for q in scopes.values() if q.feature==u.serial]
                z=p[t.offset:t.end].split(ref(w,'CurrentResolveScopeInfo'))[-1]
                target=compact_at(z,6)[0]
                cell=cells[face.nodes[0]]
                shared=cell.serial in pad.nodes and cell.details[3:8]==b'\1\0\0\0'+n.encode()
                totals['resolved']+=1
                totals['scope_matches']+=int(target==pad.serial)
                totals['cell_matches']+=int(shared)
                totals['cap_'+n]+=1
                hits.append(dict(sha=d,serial=u.serial,cap=n,scope=pad.serial,resolve=target,
                      shared=shared,spec_ranges={v.kind:[v.offset,v.end] for v in (r,t,brp,a,u)},
                      graph_ranges=[span(q,g) for q in (face,pad,cell)]))
            except (ValueError,KeyError,IndexError,TypeError):
                continue
    return dict(counts=totals,source_files=len({v['sha'] for v in hits}),hits=hits)

if __name__=='__main__':print(json.dumps(survey(),indent=2))
