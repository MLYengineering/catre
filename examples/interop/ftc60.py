"""Reproduce the two DI-17 namespace questions. Python 3, no CAD libraries."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from
import sys

SOURCE = 'ee49a27b5f3ad414eb088d94375b1f324ec91124a31ffc361af6f50cbc2492a4'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def u32(b,p):
    return unpack_from('<I',b,p)[0]


def frame(b,p,k,limit):
    require(p+6<=limit and b[p:p+2]==bytes((124,k)),'frame type')
    end = p+u32(b,p+2)
    require(p+6<=end<=limit,'frame extent')
    return end


def atom(b,p):
    t = b[p]
    if 129<=t<=208:
        return t-129,p+1
    if 209<=t<=228:
        return 256*(t-209)+b[p+1],p+2
    raise ValueError('unsupported compact integer')


def key(b,p):
    if b[p]==50:
        return u32(b,p+1),p+5
    require(52<=b[p]<=253,'short key')
    return b[p]-51,p+1


def catalog(b):
    pos = 445298
    end = frame(b,pos,2,len(b))
    count,p = atom(b,pos+6)
    result = {}
    for i in range(1,count+1):
        a = p
        lo,p = (p+1,p+b[p]) if b[p] else (p+5,p+5+u32(b,p+1))
        require(lo<=p<=end,'catalog extent')
        result[i] = (b[lo:p].decode('utf-8'),a,p)
    require(p==end,'catalog count')
    return result


def head(b,p,stop):
    lead = b[p]
    require(lead in (20,84) and b[p+1]==1,'unsupported head')
    spans = []
    p += 2
    for _ in range(3 if lead==84 else 2):
        v,q = atom(b,p)
        spans.append([v,p,q])
        p = q
    require(frame(b,p,10,stop)==stop and b[stop-1]==254,'nested frame')
    return spans,p+6


def roster(b,p,stop):
    require(b[p]==59,'roster')
    count,p = atom(b,p+1)
    require(b[p]==129,'roster marker')
    p += 1
    members = []
    for _ in range(count):
        ea,p = atom(b,p)
        require(p<stop and b[p]==129,'member marker')
        members.append(ea)
        p += 1
    return members


def inspect(b):
    words = catalog(b)
    i = 133033
    end = frame(b,i,4,len(b))
    j = end+6
    stop = frame(b,end,8,len(b))
    i += 6
    rows,groups,types = {},defaultdict(list),{}
    leads = Counter()
    while i<end-1:
        ie,je = frame(b,i,5,end),frame(b,j,9,stop)
        compact = b[i+6]==3
        h = ie if compact else frame(b,i+7,6,ie)
        kind,p = key(b,i+7 if compact else i+15)
        _,p = key(b,p)
        require(p+5<=h and b[p]==234,'EA marker')
        ea = u32(b,p+1)
        require(ea not in rows,'ambiguous EA')
        row = dict(kind=words[kind][0],entity=i,field=j,header_end=h)
        rows[ea] = row
        if b[j+6] in (20,84):
            tokens,p = head(b,j+6,je)
            t,a,c = tokens[0]
            require(b[h-1-(c-a):h]==b'\x03'+b[a:c],'type mismatch')
            require(types.setdefault(t,kind)==kind,'inconsistent type')
            leads[b[j+6]] += 1
            groups[tokens[1][0]].append(ea)
            row.update(tokens=tokens,payload=p,end=je-1)
        i,j = ie,je
    require(i==end-1 and b[i]==222 and j==stop,'pair count')
    sketches = {}
    for ea in (1730,2110):
        r = rows[ea]
        members = roster(b,r['payload'],r['end'])
        require(r['kind']=='PRTSketch' and members==groups[ea] and
                rows[members[0]]['kind']=='SolveManager','sketch roster')
        sketches[ea] = dict(count=len(members),first=rows[members[0]])
    fill = rows[2167]
    pos = fill['payload']
    label,p = key(b,pos)
    count,p = atom(b,p)
    require(words[label][0]=='Boundary' and count==1 and b[p]==129,'Boundary key or count')
    sk,p = atom(b,p+1)
    require(sk in sketches and b[p]==128,'sketch target')
    oid = u32(b,p+1)
    h = rows[sk]['header_end']
    require(b[h-17:h-2:5]==b'\x80'*3 and u32(b,h-16)==oid,'sketch OID')
    value = fill['header_end']+6
    require(b[value:value+16]==b[pos:pos+5]+b[p:p+5]+bytes.fromhex('e8f41737fefe'),
            'Boundary value')
    dev,q = key(b,p+5)
    length,q = atom(b,q)
    z = rows[length]['header_end']
    require(words[dev][0]=='Deviation' and rows[length]['kind']=='LENGTH' and
            rows[length]['tokens'][1][0]==2167 and b[z-13]==128 and
            b[value+71:value+86]==b[p+5:p+10]+b[z-13:z-8]+bytes.fromhex('e8d41737fe'),
            'Deviation corroboration')
    line = rows[2186]
    p = line['payload']
    ends = {}
    for name in ['StartPoint','EndPoint']:
        k,p = key(b,p)
        require(words[k][0]==name,'line key')
        ends[name],p = atom(b,p)
    require(p==line['end'] and rows[ends['StartPoint']]['tokens'][1][0]==2119
            and rows[2119]['tokens'][1][0]==2110 and ends['EndPoint'] in groups[2110],
            'line endpoints')
    return dict(pairs=len(rows),by_lead=dict(leads),types=len(types),kinds=len(set(types.values())),
                catalog_size=len(words),catalog={k:words[k] for k in (label,dev,273,274)},
                sketches=sketches,collision=rows[label],boundary=[sk,oid,h-16],
                deviation=[length,u32(b,z-12),z-12],line=ends)


def run(b):
    require(sha256(b).hexdigest()==SOURCE,'expected NIST FTC-07 as pinned in H-060')
    result = inspect(b)
    rejected = {}
    for offset in (402031,402033,403124,455147,405383,405390,405392,231745,406177):
        changed = bytearray(b)
        changed[offset] ^= 1
        try:
            inspect(changed)
        except (ValueError,KeyError) as err:
            rejected[offset] = str(err)
        else:
            raise ValueError('unnoticed change at '+str(offset))
    return dict(sha256=SOURCE,observation=result,rejections=rejected)


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1]).read_bytes()),indent=2))
