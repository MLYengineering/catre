"""Small closed-shell centroid comparison for catpart-parser. No catre import.

Assumes a single, consistently wound, embedded triangle shell. Does not
detect self-intersections or prove the stored display is current.
"""
from collections import defaultdict
import json
from math import fsum, isfinite
from pathlib import Path
import sys


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def measure(vertices,triangles):
    n = len(vertices)
    require(n>=4 and all(len(p)==3 and all(isfinite(x) for x in p) for p in vertices),
            'invalid coordinates')
    origin = vertices[0]
    points = [tuple(x-y for x,y in zip(p,origin)) for p in vertices]
    require(len(set(points))==n,'ambiguous seam')
    directed = set()
    neighbors = defaultdict(set)
    terms = [[],[],[],[]]
    for i,j,k in triangles:
        require(len({i,j,k})==3 and all(type(a) is int and 0<=a<n for a in (i,j,k)),
                'invalid triangle')
        for u,v in ((i,j),(j,k),(k,i)):
            require((u,v) not in directed,'duplicate oriented edge')
            directed.add((u,v))
            neighbors[u].add(v)
        a,b,c = points[i],points[j],points[k]
        cross = tuple((b[t]-a[t])*(c[u]-a[u])-(b[u]-a[u])*(c[t]-a[t])
                      for t,u in ((1,2),(2,0),(0,1)))
        require(any(cross),'degenerate triangle')
        weight = fsum(x*y for x,y in zip(a,cross))
        terms[0].append(weight)
        for t in range(3):
            terms[t+1].append(weight*(a[t]+b[t]+c[t]))
    require(directed and all((v,u) in directed for u,v in directed),'open shell')
    seen,stack = set(),[0]
    while stack:
        i = stack.pop()
        if i not in seen:
            seen.add(i)
            stack.extend(neighbors[i]-seen)
    require(len(seen)==n,'disconnected or unused vertices')
    total,*moments = map(fsum,terms)
    require(isfinite(total) and total>0 and all(map(isfinite,moments)),'invalid orientation or volume')
    return dict(volume_mm3=total/6,centroid_mm=[a+x/(4*total) for a,x in zip(origin,moments)])


def compare(a,b):
    from catpart.geometry.export import export_mesh_with_faces
    from catpart.diff.version_diff import diff_versions
    d = diff_versions(a,b).to_dict()
    geo = d['geometry']
    require(geo['status']=='ok','mesh unavailable')
    samples = []
    for data in (a,b):
        _,v,t,_ = export_mesh_with_faces(data)
        samples.append(measure(v,t))
    left,right = samples
    return dict(mesh_a=left,mesh_b=right,
                centroid_delta_mm=[y-x for x,y in zip(left['centroid_mm'],right['centroid_mm'])],
                face_groups_changed=geo['face_groups_changed'],volume_delta_mm3=geo['volume_delta'],
                bbox_delta_mm=geo['bbox_delta']['extent'],parameters=d['parameters'])


if __name__=='__main__':
    a,b = sys.argv[1:]
    print(json.dumps(compare(Path(a).read_bytes(),Path(b).read_bytes()),indent=2,allow_nan=False))
