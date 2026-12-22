"""Read-only diagnostic for one bounded R21 mode layout. Python standard library only."""
import argparse
import json
from pathlib import Path
import struct

START = struct.pack('<4i',4,2,2,0)


def require(ok):
    if not ok:
        raise ValueError('unsupported mode layout')


def decode(raw,start):
    cursor = start

    def vector():
        nonlocal cursor
        n, = struct.unpack_from('<I',raw,cursor)
        require(0<n<=4096)
        result = struct.unpack_from('<%di'%n,raw,cursor+4)
        cursor += 4+4*n
        return result

    header,roots,final,a,b,objects,serials,flags = [vector() for _ in range(8)]
    require(header[:3]==(2,2,0) and len(header)==4 and roots==(2,3) and len(final)==2
            and final[0]==-1 and a==b==(-1,-1) and serials[:3]==(9,11,13))
    require(len(serials)%4==3 and len(serials)==len(flags)==len(objects)-2)
    require(flags==(-1,)*3+(-1,-1,3,3)*(len(serials)//4))
    require(all((k==v==-1) or (k>0 and v>0) for k,v in zip(roots+serials,objects)))
    members,sketches,operations = [],[],[]
    for i in range(3,len(serials),4):
        result,one,member,two = serials[i:i+4]
        require(one==two==-1 and member>0 and member not in members)
        members.append(member)
        if result==-1:
            sketches.append(member)
        else:
            operations.append([member,result])
    require(operations and operations[-1]==[header[-1],final[-1]])
    require(struct.unpack_from('<I',raw,cursor)==(7,))
    cursor += 4
    profiles,support_ids,supports,counts,ordinals,geo_ids,geometry = [vector() for _ in range(7)]
    require(list(profiles)==sketches and len(support_ids)==len(supports)==len(counts)==len(profiles))
    require(all(i>0 for row in (supports,support_ids,geo_ids,geometry,counts) for i in row))
    require(sum(counts)==len(geometry)==len(geo_ids)==len(ordinals))
    require(ordinals==tuple(i+1 for n in counts for i in range(n)))
    return dict(span=[start,cursor],members=members,operations=operations,
                sketches=sketches,geometries=list(geometry))


def observe(raw):
    """Require one contiguous matching stream. Fragmented or ambiguous data are unsupported."""
    candidates = []
    pos = raw.find(START)
    while pos>=0:
        try:
            candidates.append(decode(raw,pos))
        except (ValueError,struct.error):
            pass
        pos = raw.find(START,pos+1)
    if len(candidates)!=1:
        raise ValueError('expected one complete R21 mode vector set')
    return candidates[0]


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    args = cli.parse_args()
    with args.file.open('rb') as f:
        data = f.read(16*1024*1024+1)
    require(len(data)<=16*1024*1024)
    print(json.dumps(observe(data)))
