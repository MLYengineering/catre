"""Measure movement of display face groups with stable correspondence in a controlled pair."""
import argparse
from hashlib import sha256
import json
from math import dist, fsum, hypot, isfinite
from pathlib import Path

from catre.scope import need


def centroid(vertices,triangles):
    weighted = []
    for tri in triangles:
        need(len(tri)==3 and all(0<=i<len(vertices) for i in tri),'invalid triangle')
        a,b,c = (vertices[i] for i in tri)
        x,y,z = (h-k for h,k in zip(b,a,strict=True))
        u,v,w = (h-k for h,k in zip(c,a,strict=True))
        area = hypot(y*w-z*v,z*u-x*w,x*v-y*u)/2
        need(isfinite(area) and area>0,'unmeasurable triangle')
        weighted.append((area,tuple(fsum(p)/3 for p in zip(a,b,c))))
    total = fsum(area for area,_ in weighted)
    need(total>0,'empty surface')
    return tuple(fsum(area*p[j] for area,p in weighted)/total for j in range(3))


def centers(raw):
    from catpart.geometry.export import export_mesh_with_faces
    summary,v,t,groups = export_mesh_with_faces(raw)
    need(not summary['warnings'] and summary['mesh']['closed'],'unsupported mesh')
    out = {}
    for g in groups:
        key = (g.component_id,g.face_id)
        need(key not in out,'duplicate face group')
        out[key] = centroid(v,g.triangles)
    return out


def compare(a,b):
    left,right = centers(a),centers(b)
    need(bool(left) and left.keys()==right.keys(),'group correspondence unavailable')
    changes = []
    for key in sorted(left):
        p,q = left[key],right[key]
        if dist(p,q)>.001:
            changes.append(dict(group=list(key),from_mm=[round(v,6) for v in p],
                                delta_mm=[round(y-x,6) for x,y in zip(p,q)]))
    return dict(a=sha256(a).hexdigest(),b=sha256(b).hexdigest(),groups=len(left),
                threshold_mm=.001,changed=changes)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('a',type=Path)
    cli.add_argument('b',type=Path)
    args = cli.parse_args()
    print(json.dumps(compare(args.a.read_bytes(),args.b.read_bytes()),indent=2,allow_nan=False))
