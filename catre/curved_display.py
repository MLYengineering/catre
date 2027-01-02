"""Offline R21 candidate for an isolated Z cylinder or vertical edge blend.
No viewer approval. Do not feed the experimental stream to production CAD software.
"""
from math import hypot
from struct import pack
from .display import X,WRAP,SAG,box,count,floats,as_fans
from .display_mesh import normal,triangles
from .archive import LE
from .scope import need


def positions(points,radials):
    """Table over tessellation samples, first the subset carrying smooth normals."""
    table=bytearray((len(points)+3)//4)
    words=[]
    last=(0.,0.,0.)
    for i,pt in enumerate(points):
        first=next((k for k in range(3) if pt[k]!=last[k]),0)
        table[i//4]|=(0,3,2)[first]<<(2*(i%4))
        words.extend(pt[first:])
        last=pt
    n=len(radials)
    need(set(points[:n])==set(radials),'normal prefix')
    raw=X('ffff020001')+count(len(points))+count(n)+bytes(4)+table+count(len(words))+floats(*words)
    codes=bytearray((n+1)//2)
    values=bytearray()
    for i,p in enumerate(points[:n]):
        x,y=radials[p]
        need(abs(hypot(x,y)-1)<1e-6,'non-unit normal')
        axis=int(abs(y)>abs(x))
        sign=bool((x,y)[axis]<0)
        codes[i//2]|=(2*axis+sign)<<(4*(i%2))
        values+=pack('<hh',round((x,y)[1-axis]*32767),0)
    return raw+count(2*n)+values+codes


def _strips(tris, limit):
    """Fit a perforated cap in 64 runs without degenerate joining triangles.

    Follow the next directed edge with alternating winding. At every step
    pick the longest strip available over all starting triangles and edges.
    """
    steps = {(t[j-2], t[j-1]): (t[j], i) for i, t in enumerate(tris) for j in range(3)}
    need(len(steps) == 3*len(tris), 'repeated directed cap edge')
    pending = set(range(len(tris)))
    result = []
    while pending:
        if len(result) >= limit:
            return []
        chosen = set()
        for i in sorted(pending):
            t = tris[i]
            for j in range(3):
                path = [t[j-2], t[j-1]]
                used = set()
                while len(path) < 254:
                    a, b = path[-2:]
                    c, k = steps.get((b, a) if len(path)%2 else (a, b), (None, None))
                    if k not in pending or k in used or c in path:
                        break
                    path.append(c)
                    used.add(k)
                if len(used) > len(chosen):
                    best, chosen = path, used
        result.append(best)
        pending -= chosen
    return result


def components(mesh,*,section=False,slotted=False):
    solid,vertices,edges,uses,faces,radials,walls=mesh
    need(walls and radials,'requires curved surface')
    need(len(faces)<255,'small models only')
    pts={v for edge in edges.values() for v in edge}
    points=sorted(radials)+sorted(pts-set(radials))
    wide=len(points)>=255
    need(set(points)==pts and (not wide or section and len(points)<=65535),'unsupported points')
    rank={v:i for i,v in enumerate(points)}
    # Lengths count references. Only the point ranks in the face and edge
    # runs grow to big-endian pairs. The face pairs in SurfacicReps stay u8.
    def ids(seq):
        refs=(rank[v] for v in seq)
        return pack(f'>{len(seq)}H',*refs) if wide else bytes(refs)
    lo,hi,mid,_,radius=box(points)
    signs={}
    for tag,(cx,cy,r) in walls.items():
        p=faces[tag][0][0]
        dx,dy=radials[p]
        signs[tag]=1 if (p[0]-cx)*dx+(p[1]-cy)*dy>0 else -1
    # Eight or more drills in a fully smooth section can exhaust the cap
    # fan budget too. Keep the existing fan encoding for the smaller series.
    drilled=section and not slotted and len(radials)==len(points) and sum(s<0 for s in signs.values())>=16
    # Distinguish the two regular rims from the smooth longitudinal seams.
    sharp=[]
    smooth=[]
    arcs={}
    for e,line in sorted(edges.items()):
        pair=uses[e]
        need(len(pair)==2,'incidence')
        near=[f for f in pair if f in walls]
        if len(line)>2:
            tag,=near
            x,y,r=walls[tag]
            z=line[0][2]
            need(all(v[2]==z and abs(hypot(v[0]-x,v[1]-y)-r)<1e-4 for v in line),'arc data')
            arcs[e]=(x,y,z,r)
        (smooth if near and len(line)==2 else sharp).append(e)
    need(smooth and sharp,'expected smooth and sharp boundaries')
    geo=bytearray(floats(SAG)+X('0004020a')+count(len(faces)))
    reps=bytearray(X('db0f493fa5d46853')+b'\0')
    tags=list(faces)
    for tag,runs in faces.items():
        planar=tag not in walls
        if planar and len(runs)==1 and len(runs[0])>4:
            actual=list(triangles(runs[0]))
            if len(actual)<len(runs[0])-2:runs=actual
        # A cap around several obrounds and bores can exceed 64 fans.
        fans=as_fans(runs,limit=64) if len(runs)>1 else []
        # A fan and a strip each cost two extra indices per run. Pick the
        # shorter encoding on wide slotted caps, retaining fans for ties.
        strips,singles=[],[]
        if (slotted or drilled) and wide and len(runs)>1:
            # A sharp polygon leaves two points per corner outside the
            # smooth prefix. Preserve the existing rectangular encoding.
            polygon=len(points)-len(radials)>8
            strips=_strips(runs,len(fans)-1 if fans else (254 if polygon or drilled else 64))
            if len(strips)>64:
                # The short-record reader caps the size table at 64. Use
                # the mixed planar form (0x4b) for this whole face. Place
                # individual triples first, then up to 64 connected strips.
                other,strips=strips,[]
                for run in other:
                    if len(run)>3 and len(strips)<64:
                        strips.append(run)
                    else:
                        singles.extend(triangles(run))
                need(0<len(singles)<255,'cap triangle limit')
        need(strips or fans or len(runs)==1,'cap representation')
        groups=strips or fans or runs
        strip=[p for seq in singles+groups for p in seq]
        _,_,ctr,half,r=box(strip)
        reps.extend(LE(tag))
        if planar:
            reps.extend(X('02003332'))
            header=(1,75,len(singles),len(strips),255) if singles else (1,76 if fans and not strips else 74,len(groups),255)
            prefix=bytes(header)+LE(len(strip))+floats(*normal(*strip[:3]))
        else:
            x,y,rad=walls[tag]
            reps.extend(X('1a003333')+pack('>6f',x,y,ctr[2],0.,0.,signs[tag]*rad))
            prefix=X('014201ff')+LE(len(strip))
        if slotted:
            direction=solid.shell_sides[tag]
        elif planar:
            direction=-1 if normal(*strip[:3])==(0.,0.,-1.) else 1
        else:direction=signs[tag]
        reps.extend(floats(*ctr,*half,*ctr,r)+bytes((direction&255,)))
        geo.extend(prefix+b''.join(count(len(group)) for group in groups)+ids(strip))
    geo.extend(X('300404ffffb2d6e6')*len(tags))
    for which,keys in enumerate((sharp,smooth),1):
        if which==2:geo.extend(WRAP)
        geo.extend(bytes([1,which])+count(len(keys)))
        for tag in keys:
            line=edges[tag]
            geo.extend(b'\x02'+count(len(line))+ids(line))
            pair=sorted((tags.index(f) for f in uses[tag]),reverse=True)
            data=X('12003337')+pack('>4f',*arcs[tag]) if tag in arcs else X('02003336')
            reps.extend(b'\x60'+LE(tag)+data+bytes(pair))
    geo.extend(WRAP+X('0106')+count(len(vertices)))
    for tag,p in sorted(vertices.items()):
        reps.extend(b'\x54'+LE(tag)+bytes(2))
        geo.extend(X('050801')+floats(*p))
    geo.extend(WRAP+b'\x00')
    def node(tag,style=48):
        return bytes([style])+X('0404fdff0000000100')+floats(radius,0,*mid)+LE(tag)
    def group(tag,style):
        return node(tag,style)+X('ff03010000ff')+LE(1)+X('006200')
    def framed(code,data):
        return bytes([code,255])+LE(len(data)+4)+data
    inner=node(solid.body)+positions(points,radials)+geo
    scene=framed(0xa3,b'\0'+group(2,0)+group(3,48)+node(solid.feature)+
                 X('ff03010000ff')+LE(1)+b'\0'+framed(0x95,b'\0'+inner)+floats(1.))
    return (lo,hi),scene,b'\xff'+LE(len(reps)+5)+reps
