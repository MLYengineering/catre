"""Small standalone reader for one short-index R21 graphics list. Standard library only.
This secondary check does not implement native feature or B-Rep import.
"""
import json, math, sys, struct
from collections import Counter
from pathlib import Path

def require(test,why):
    if not test:raise ValueError(why)

def archive(buf):
    require(buf[:8]==b'V5_CFV2\x00','magic')
    d,l=struct.unpack_from('>2I',buf,8)
    require(d>=64 and l>36 and d+l<=len(buf),'size')
    require(buf[d:d+16]==b'CATIA_V5 CB0001\0' and buf[d+l-8:d+l]==b'CB__END\0','trailer')
    require(struct.unpack_from('>I',buf,d+31)[0]==d+l,'extent')
    return buf[:d],d+l

def read(raw):
    body,n=archive(raw)
    require(n==len(raw),'trailing bytes')
    magic=b'V5_CFV2\x00'
    require(body.count(magic)==2,'single embedded archive needed')
    base=body.index(magic,8)
    nested,length=archive(body[base:])
    key=bytes.fromhex('ffff020001')
    require(nested.count(key)==1,'single point list needed')
    start=nested.index(key)
    p=start+len(key)
    def take(n):
        nonlocal p
        i=p
        require(n>=0 and i+n<=len(nested),'short field')
        p+=n
        return nested[i:p]
    def u32():return int.from_bytes(take(4),'little')
    def count():
        x=take(1)[0]
        return x if x!=255 else u32()
    n,m=count(),count()
    require(3<=n<255 and m<=n,'unsupported ranks')
    require(take(4)==bytes(4),'point header')
    modes=int.from_bytes(take((n+3)//4),'little')
    words=count()
    require(words<=3*n,'word count')
    end=p+words*4
    vertices=[]
    for i in range(n):
        c=modes&3
        modes>>=2
        require(c!=1 and (i or not c),'coordinate code')
        reuse=(0,0,2,1)[c]
        prefix=vertices[-1][:reuse] if reuse else ()
        point=prefix+struct.unpack('<'+'f'*(3-reuse),take((3-reuse)*4))
        require(all(math.isfinite(x) for x in point),'coordinates')
        vertices.append(point)
    require(p==end and len(set(vertices))==n,'coordinates or duplicates')
    if m:
        require(count()==2*m,'normal count')
        take(4*m+(m+1)//2)
    take(4)
    require(take(4) in (b'\0\x04\x02\x0a',b'\0\x03\x02\x0a'),'facet start')
    nf=count()
    require(1<=nf<255,'face count')
    triangles=[]
    for _ in range(nf):
        flag,kind,runs,tail=take(4)
        require(flag==1 and tail==255 and kind in (66,74,76) and runs>0,'facet type')
        indexes=u32()
        if kind!=66:take(12)
        lens=[count() for _ in range(runs)]
        require(min(lens)>=3 and sum(lens)==indexes,'run length')
        for size in lens:
            seq=take(size)
            require(max(seq)<(m if kind==66 else n),'rank')
            for j in range(2,size):
                a,b,c=seq[j-2:j+1]
                if kind==76:a=seq[0]
                elif j%2:a,b=b,a
                require(len({a,b,c})==3,'collapsed triangle')
                triangles.append((a,b,c))
    edges=Counter((a,b) for t in triangles for a,b in zip(t,t[1:]+t[:1]))
    require(all(v==1 and edges[b,a]==1 for (a,b),v in edges.items()),'unpaired directed edge')
    require(len({a for a,b in edges})==n,'unreferenced vertex')
    def vol(t):
        (x,y,z),(u,v,w),(a,b,c)=[vertices[i] for i in t]
        return (x*(v*c-w*b)+y*(w*a-u*c)+z*(u*b-v*a))/6
    volume=math.fsum(map(vol,triangles))
    require(volume>0,'inverted shell')
    return dict(cgr=[base,base+length],point_to_facet_span=[base+start,base+p],faces=nf,
        mesh_volume_mm3=volume,vertices=vertices,triangles=triangles)

if __name__=='__main__':
    print(json.dumps(read(Path(sys.argv[1]).read_bytes()),allow_nan=False))
