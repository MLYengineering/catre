"""NIST FTC-07 diagnostic in the CATPrtCont EA namespace. No role promotion."""
from hashlib import sha256
import json
from math import dist, hypot
from pathlib import Path
import re
import sys

from catre.bore56 import data_packet, LINE, POINT, PLANE
from catre.lineage import serial_fields
from catre.scope import named_stream, need
from catre.sections import compact_at, end_of
from catre.spec_stream import ref
from tools.di54 import graph

IMPORTED = bytes.fromhex('e8f407378381')


def probe(raw):
    from catpart.containers import parse_container_table
    part, = [c for c in parse_container_table(raw) if c.name=='CATPrtCont']
    spec, ((base,stop),) = named_stream(raw,bytes.fromhex(part.guid))
    rows, words, groups, owners, _, _ = graph(spec)
    def value(i):
        r = rows[i]
        j = end_of(spec,r.offset+7,r.end,6)
        stop = end_of(spec,j,r.end,7)
        return spec[j+6:stop],base+j+6

    def packet(i, header, n):
        blob, origin = value(i)
        label = ref(words,'DataBloc')
        j = blob.index(label)+len(label)
        _,k = compact_at(blob,j)
        vals,a,b = data_packet(blob,label+blob[j:k],header,n)
        return vals,[origin+a,origin+b]

    result = []
    for sk,r in rows.items():
        if r.kind != 'PRTSketch':
            continue
        fields = serial_fields(r,words)
        members = fields['_FtrList']
        axis = fields['AbsoluteAxis']
        need(members == groups[sk] and axis in members and rows[axis].kind=='SketchSupport',
             'unresolved support')
        frame, span = packet(axis,PLANE,9)
        lines = []
        for i in members:
            if rows[i].kind!='2DLine':
                continue
            links = serial_fields(rows[i],words)
            (u,v,du,dv,t0,t1,marker), where = packet(i,LINE,7)
            need(t0<t1 and marker==1 and abs(hypot(du,dv)-1)<1e-6, 'invalid line')
            label = re.escape(ref(words,'Sense'))
            matches = re.findall(rb'(?:^|\xfe)'+label+rb'..\xe8\xc0\x1c\x37(\x82|\x80\xff{4})\xfe',
                                 value(i)[0],re.S)
            need(len(matches)<=1, 'ambiguous sense')
            sense = (1 if matches[0]==b'\x82' else -1) if matches else None
            ends = []
            for name, t in [('StartPoint',t0), ('EndPoint',t1)]:
                k = links[name]
                role = rows[k].kind
                direct = k in members and role=='2DPoint'
                if not direct:
                    parent = owners[k]
                    need(role=='R7Imported3DGeometry' and parent in members and
                         rows[parent].kind=='R7ProjectedGeometrySet', 'unknown endpoint')
                xy, at = packet(k,POINT if direct else IMPORTED,2)
                evaluated = (u+du*t,v+dv*t)
                ends.append(dict(ea=k,kind=role,owner=owners[k],field=base+rows[k].link,
                                 span=at,xy=xy,evaluated=evaluated,
                                 residual_mm=dist(xy,evaluated)))
            lines.append(dict(ea=i,field=base+rows[i].link,span=where,sense=sense,
                              endpoints=ends, direct_pair=all(x['kind']=='2DPoint' for x in ends)))
        result.append(dict(ea=sk,axis=axis,frame=frame,span=span,lines=lines))
    return dict(sha256=sha256(raw).hexdigest(),sketches=result)


if __name__ == '__main__':
    print(json.dumps(probe(Path(sys.argv[1]).read_bytes()),indent=2,allow_nan=False))
