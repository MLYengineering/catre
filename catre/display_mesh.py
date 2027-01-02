"""Tessellate the final shell of the small R21 XY series. No sketch replay."""
from collections import Counter, defaultdict
from math import cos, dist, sin, tau, sqrt
from struct import pack, unpack
from .scope import read_graph, need
from .cgm_check import objects, payload, counted, face_cycles, lift, decode_targets
from .circle_check import cylinder

def f32(p):
    return unpack('<3f',pack('<3f',*p))

def normal(a,b,c):
    x,y,z=(v-w for v,w in zip(b,a))
    i,j,k=(v-w for v,w in zip(c,a))
    n=(y*k-z*j,z*i-x*k,x*j-y*i)
    l=sqrt(sum(v*v for v in n))
    need(l>0,'degenerate face')
    return tuple(v/l for v in n)

def enforce_edges(points,tris,rings,*,sequential=False):
    """Recover missing polygon segments by convex flips, keeping all existing constraints."""
    def side(i,j,k):
        a,b,c=points[i],points[j],points[k]
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def crosses(a,b,u,v):
        return side(a,b,u)*side(a,b,v)<0 and side(u,v,a)*side(u,v,b)<0
    def oriented(a,b,c):
        return (a,b,c) if side(a,b,c)>0 else (b,a,c)
    ix={p:i for i,p in enumerate(points)}
    fixed={tuple(sorted((ix[a],ix[b]))) for loop in rings for a,b in zip(loop,loop[1:]+loop[:1])}
    for _ in range(4*len(points)):
        pairs=defaultdict(list)
        for k,t in enumerate(tris):
            for i,v in enumerate(t):
                pairs[tuple(sorted((t[i-1],t[i-2])))].append((k,v))
        missing=fixed-pairs.keys()
        if not missing:return tris
        candidates=[]
        for a,b in sorted(missing):
            for (u,v),adj in pairs.items():
                if len(adj)!=2 or (u,v) in fixed or not crosses(a,b,u,v):continue
                (i,x),(j,y)=adj
                if crosses(u,v,x,y) and not crosses(a,b,x,y):
                    candidates.append((i,j,x,y,u,v))
            # Opposite sides of a notch can undo each other's flips. Finish
            # one constraint at a time so its crossing count only decreases.
            if sequential:break
        need(candidates,'no safe edge flip for aperture')
        i,j,x,y,u,v=min(candidates)
        tris[i]=oriented(x,y,u)
        tris[j]=oriented(x,y,v)
    raise ValueError('triangulation budget exceeded')


def _inside_outer(tri, outer):
    """Constrained triangles cannot cross the rim. Test one interior point."""
    x,y=(sum(p[i] for p in tri)/3 for i in (0,1))
    crossings=0
    for (u,v,_),(s,t,_) in zip(outer,outer[1:]+outer[:1]):
        if (v>y)!=(t>y) and x<u+(y-v)*(s-u)/(t-v):
            crossings+=1
    return crossings%2


def circular_cap(contours, *, concave=False):
    """Disjoint convex openings inside a constrained polygon."""
    from scipy.spatial import Delaunay
    outer,*holes=contours
    if len(holes)>1 and any(len(h)==4 for h in holes):holes.sort(key=len)
    points=sum([outer,*holes],[])
    trs=[]
    sets=[set(h) for h in holes]
    triangles=Delaunay([p[:2] for p in points]).simplices.tolist()
    for ids in enforce_edges(points,triangles,contours,sequential=concave):
        tri=[points[i] for i in ids]
        if not any(set(tri)<=h for h in sets) and (not concave or _inside_outer(tri,outer)):
            trs.append(tri)
    # A re-entrant turn at the first vertex reverses the local cross product.
    direction=(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(outer,outer[1:]+outer[:1]))
               if concave else normal(*outer[:3])[2])
    if direction<0:
        trs=[tri[::-1] for tri in trs]
    return trs

def combined_strip(tris):
    """Turn a planar triangulation into short runs around each fan center.
    A repeated index joins runs without adding a surface across a hole."""
    pending={i:t for i,t in enumerate(tris)}
    out=[]
    while pending:
        links=defaultdict(dict)
        for i,t in pending.items():
            for j,point in enumerate(t):
                links[point][t[j-2]]=(t[j-1],i)
        longest=[]
        for base,chain in links.items():
            for start in chain:
                path=[start]
                seen=set()
                while path[-1] in chain:
                    point,i=chain[path[-1]]
                    if i in seen:break
                    path.append(point)
                    seen.add(i)
                if len(path)>len(longest):
                    longest,center,selected=path,base,seen
        for i in selected:del pending[i]
        run=longest[:2]+[center]
        for j,pt in enumerate(longest[2:]):
            if j:run.append(center)
            run.append(pt)
        if out:
            out.extend((out[-1],run[0]))
            if len(out)%2:out.append(run[0])
        out+=run
    def key(t):
        return min(tuple(t[i:]+t[:i]) for i in range(3))
    need(Counter(map(key,tris))==Counter(map(key,triangles(out))),'strip surface changed')
    return out


def flat(contours):
    outer,*holes=contours
    if not holes and len(outer)==4:
        return [[outer[i] for i in (0,1,3,2)]]
    if len(holes)==1 and len(holes[0])==len(outer)==4:
        ring={tuple(v>0 for v in p[:2]):p for p in holes[0]}
        return [[v for p in outer+outer[:1] for v in (ring[tuple(x>0 for x in p[:2])],p)]]
    if not holes:
        strip=[outer[0]]
        for k in range(1,len(outer)):
            strip.append(outer[(k+1)//2 if k%2 else -k//2])
        return [strip]
    cap=circular_cap(contours)
    if len(holes)>1 and any(len(h)==4 for h in holes):
        return [combined_strip(cap)]
    return cap

def triangles(strip):
    for i,c in enumerate(strip[2:]):
        a,b=strip[i:i+2]
        if len({a,b,c})==3:
            yield (b,a,c) if i%2 else (a,b,c)

def steps_for_sag(radius, sag):
    # Even segment counts per half circle preserve all four extrema.
    for n in range(8,61,2):
        if radius*(1-cos(tau/(4*n))) <= sag-1e-5:
            return n
    raise ValueError('radius exceeds the bounded display resolution')


def shell(cgm,graph,*,half_steps=24,sag=None,min_steps=0):
    ss,_,_=read_graph(graph)
    visible=[s for s in ss.values() if s.flag]
    result=visible[-1]
    return _tessellate(cgm,result,half_steps,sag,min_steps)


def _sharp_anchors(book, nodes, sides):
    """Use one sample per vertex on both walls of a sharp oblique corner.

    Re-evaluating the incoming line at its upper limit can give a tiny
    nonzero coordinate where the outgoing line starts at zero. Resolve
    by the shared vertex tag before casting to float32.
    """
    starts = {}
    for paths in nodes.values():
        plane, loop = paths[0]
        if len(loop) == sides:
            for _, vertex, _, curve, sense in loop:
                need(book[curve][0] == 24 and sense == 7 and vertex not in starts, 'sharp corner ordering')
                starts[vertex] = lift(book, plane, curve)[0]
    need(len(starts) == 2*sides, 'sharp section corners')
    return starts


def _tessellate(cgm,result,half_steps,sag,min_steps,*,rounded_section=False,sharp_sides=0,wide=False,
                slotted=False):
    """Tessellate planar faces, bores and optional quarter- and half-turn trims."""
    book=objects(cgm)
    root=result.body
    for kind in (91,101,96):
        (root,),_=counted(root,payload(book,root,kind))
    roster,bits=counted(root,payload(book,root,97))
    limit=52 if slotted else 26
    if rounded_section and wide and not slotted:
        from .mixed_geometry import MAX_ROUNDED_HOLES
        limit=10+2*MAX_ROUNDED_HOLES
    need(bits[-2:]==b'\xff\xff' and len(roster)<=limit and
         len(bits)==(len(roster)+11)//8+2, 'unsupported shell')
    mask=int.from_bytes(bits[:-2],'little')
    need(mask & 15 == 1 and not mask >> (len(roster)+4), 'invalid shell orientation')
    flip={tag:(mask>>(4+i))&1 for i,tag in enumerate(roster)}
    if slotted:
        # The display describes the side of each underlying chart. A
        # vertical tangent plane of the tool turns inward in the result.
        result.shell_sides = {tag: 1-2*bit for tag, bit in flip.items()}
    nodes={f:face_cycles(book,f) for f in sorted(roster)}
    if slotted:
        # A rounded rectangle also has eight edges. Only an all-line
        # outer loop can supply the anchors for a sharp polygon.
        from .section_profile import SHARP_SIDES
        rings=[paths[0][1] for paths in nodes.values() if len(paths)>1]
        need(len(rings)==2 and len(rings[0])==len(rings[1]),'slotted cap outlines')
        if len(rings[0]) in SHARP_SIDES and all(book[e[3]][0]==24 for ring in rings for e in ring):
            sharp_sides=len(rings[0])
        else:
            need(len(roster)<=44,'unsupported slotted shell')
    anchors=_sharp_anchors(book,nodes,sharp_sides) if sharp_sides else {}
    coords,edges,faces,radials,walls={},{},{},{},{}
    uses=defaultdict(list)
    def edge(e,u,v,dr,pts):
        for tag,p in ((u,pts[0]),(v,pts[-1])):
            need(coords.setdefault(tag,p)==p,'vertex mismatch')
        line=pts if dr==7 else pts[::-1]
        need(edges.setdefault(e,line)==line,'inconsistent edge samples')
    concave=False
    ends=0
    for f,paths in nodes.items():
        surface,loop=paths[0]
        blend=book[surface][0]==55
        # Bores have unbounded charts. In the slotted family only the
        # inward slot ends have a bounded chart, alongside outward rounds.
        bounded=rounded_section and book[surface][0]==40 and len(book[surface][1])==90
        slot_end=slotted and bounded and flip[f]
        quarter=bounded and not slot_end
        if blend:
            links,desc=counted(surface,payload(book,surface,55))
            chart,pa,pb,ca,cb=links
            x,y,z,axis,sx,sy,r,u0,u1,lo,hi,flag,phase=unpack('<3dB7dBd',payload(book,chart,40))
            need((axis,sx,sy,flag)==(46,1,1,3) and r>0 and abs(u1-u0-tau*r/4)<1e-8
                 and unpack('<HHdhhdHH',desc)[2]==r,'blend cylinder')
            for plane,c in ((pa,ca),(pb,cb)):lift(book,plane,c)
        elif book[surface][0]==40:
            if slot_end:
                from .slot_cgm import half_cylinder
                x,y,z,r,lo,hi,u0,u1=half_cylinder(book,surface)
                ends+=1
            elif quarter:
                from .section_solid import quarter_cylinder
                x,y,z,r,lo,hi,u0,u1=quarter_cylinder(book,surface)
                concave=concave or bool(flip[f])
            else:
                x,y,z,r,lo,hi=cylinder(book,surface)
        else:continue
        need(len(loop)==4 and len(paths)==1,'unsupported wall')
        start=payload(book,loop[0][3],24)
        (su,),line=decode_targets(loop[0][3],start,1)
        mode,u,_,_=unpack('<H3d',line)
        if bounded:
            need(not blend and mode==1 and su==surface and u==u0,'section cylinder')
            half=round(4*u/(tau*r))
            need(slot_end or 0<=half<4,'section quadrant')
            for i,k in ((0,half),(2,half+1)):
                ref=loop[i][3]
                (owner,),raw=decode_targets(ref,payload(book,ref,24),1)
                kind,t,a,b=unpack('<H3d',raw)
                need(owner==surface and kind==1 and t==(u1 if i else u0)
                     and (slot_end or abs(t-k*tau*r/4)<1e-8)
                     and (a,b)==(lo,hi),'section wall trim')
        elif blend:
            need(abs(u-u0)<1e-8,'blend seam')
            half=round(4*u/(tau*r))
            need(0<=half<4,'quadrant')
        else:
            half=round(u/(tau*r/2))
        need(mode==1 and su==surface and (blend or bounded or half in (0,1)),'wall seam')
        need(half_steps in (16,24),'display resolution')
        n=max(min_steps,steps_for_sag(r,sag)) if sag is not None else half_steps
        if quarter:n//=2
        sides=(4 if blend or quarter else 2)*n
        def row(h):
            out=[]
            for j in range(n+1):
                if slot_end:
                    a=(u0+(u1-u0)*j/n)/r
                    dx,dy=cos(a),sin(a)
                    if j in (0,n):
                        # The adjacent oblique plane can evaluate to zero
                        # where trig leaves a residual. Use the same vertex
                        # on both charts after comparing both as doubles.
                        left,right=loop[0],loop[2]
                        tags=(left[2],right[1]) if h==lo else (left[1],right[2])
                        tag=tags[0] if j==0 else tags[1]
                        anchors[tag]=(x+r*dx,y+r*dy,z+h)
                else:
                    t=(half*n+j)%sides
                    a=t*tau/sides
                    dx,dy=(cos(a),sin(a)) if t%n else (round(cos(a)),round(sin(a)))
                p=f32((x+r*dx,y+r*dy,z+h))
                sign=-1 if flip[f] else 1
                radials[p]=(sign*dx,sign*dy)
                out.append(p)
            return out
        bottom,top=row(lo),row(hi)
        lines=([top[0],bottom[0]],bottom,[bottom[-1],top[-1]],top[::-1])
        for (e,u,v,c,dr),pts in zip(loop,lines,strict=True):
            edge(e,u,v,dr,pts)
        strip=[v for pair in zip(bottom,top) for v in (pair if flip[f] else pair[::-1])]
        walls[f]=(x,y,r)
        faces[f]=[strip]
    if slotted:need(ends and ends%2==0,'missing slot ends')
    if (rounded_section or sharp_sides) and not wide:
        need(len(radials)+len(anchors)<255,'8-bit display rank limit')
    for f,paths in nodes.items():
        contours=[]
        for su,loop in paths:
            points=[]
            for e,u,v,c,dr in loop:
                uses[e].append(f)
                if book[su][0]==39 and book[c][0]==24:
                    pts=lift(book,su,c)
                    if dr!=7:pts=pts[::-1]
                    if slotted:
                        joined=anchors.get(u,pts[0]),anchors.get(v,pts[1])
                        need(all(dist(a,b)<1e-8 for a,b in zip(pts,joined)),'slot tangent chart mismatch')
                        pts=joined
                    elif anchors:
                        need(u in anchors and v in anchors and dist(anchors[u],pts[0])<1e-8
                             and dist(anchors[v],pts[1])<1e-8,'sharp section chart mismatch')
                        pts=anchors[u],anchors[v]
                    edge(e,u,v,dr,list(map(f32,pts)))
                line=edges[e] if dr==7 else edges[e][::-1]
                need(coords[u]==line[0] and coords[v]==line[-1],'edge winding')
                points.extend(line[:-1])
            # A circular boundary borrows its samples from the wall chart.
            # XY triangulation alone would join a stale rim at Z = 0 to a
            # raised Pocket floor, leaving a closed but sloping surface.
            if book[su][0]==39:
                plane=payload(book,su,39)
                need(len(plane)>=25,'truncated plane')
                if plane[24]==0xee:
                    z=f32(unpack('<3d',plane[:24]))[2]
                    need(all(p[2]==z for p in points),'display rim outside horizontal plane')
            contours.append(points[::-1] if flip[f] else points)
        if f not in walls:
            faces[f]=(circular_cap(contours,concave=True) if concave and len(contours[0])>4
                      else flat(contours))
        expected=Counter()
        for loop in contours:
            expected.update(zip(loop,loop[1:]+loop[:1]))
        directed=Counter()
        for strip in faces[f]:
            for a,b,c in triangles(strip):
                directed.update([(a,b),(b,c),(c,a)])
        boundary=directed-Counter({(b,a):n for (a,b),n in directed.items()})
        need(boundary==expected,'triangulation does not match model boundary')
    need(all(len(v)==2 for v in uses.values()),'open shell')
    need(len(set(coords.values()))==len(coords),'vertex collapse in float32')
    return result,coords,edges,uses,dict(sorted(faces.items())),radials,walls
