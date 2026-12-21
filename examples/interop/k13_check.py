"""Measure K13 display rims with catpart-parser. No catre import or native runtime."""
import argparse
from collections import Counter
import json
from math import dist, hypot, pi, sin
from pathlib import Path

from catpart.geometry.export import export_mesh_with_faces

# Independent fixture expectations, mm. X, Y, diameter, blind depth.
EXPECTED = dict(base=(-22,13,14,9), deeper=(-22,13,14,11), wider=(-22,13,16,9),
                shifted=(-18,13,14,9), moved=(-22,16,14,9))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def observe(data, name):
    _,vertices,triangles,_ = export_mesh_with_faces(data)
    require(len(vertices)==104 and len(triangles)==204,'unexpected K13 mesh size')
    box = {(x,y,z) for x in (-70,70) for y in (-40,40) for z in (0,16)}
    points = set(vertices)
    require(box<=points and len(points)==104,'stock corners or duplicate vertices')
    rim = points-box
    levels = sorted({z for _,_,z in rim})
    require(len(levels)==2 and levels[0]==0 and 0<levels[1]<16,'blind levels')
    xy = {(x,y) for x,y,_ in rim}
    require(len(xy)==48 and all((x,y,z) in rim for x,y in xy for z in levels),'rim pairing')
    x,y = [(min(a)+max(a))/2 for a in zip(*xy)]
    radii = [hypot(i-x,j-y) for i,j in xy]
    r = (max(radii)+min(radii))/2
    measured = [x,y,2*r,levels[1]]
    require(max(radii)-min(radii)<1e-5 and dist(measured,EXPECTED[name])<1e-5,'rim mismatch')
    edges = Counter()
    volume = 0.
    for i,j,k in triangles:
        require(len({i,j,k})==3 and 0<=min(i,j,k) and max(i,j,k)<104,'bad triangle')
        edges.update([(i,j),(j,k),(k,i)])
        (a,b,c),(d,e,f),(g,h,l) = vertices[i],vertices[j],vertices[k]
        volume += (a*(e*l-f*h)-b*(d*l-f*g)+c*(d*h-e*g))/6
    require(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()),'unpaired edge')
    require(abs(volume-(179200-24*r*r*sin(pi/24)*levels[1]))<.01,'polygonal volume')
    return dict(measured_mm=measured,mesh_volume_mm3=volume,paired_edges=len(edges)//2)


def reference(name, step=None):
    """Independent CAD construction and optional round trip through STEP."""
    import cadquery as cq
    x,y,d,h = EXPECTED[name]
    plate = cq.Workplane('XY').box(140,80,16,centered=(True,True,False))
    tool = cq.Workplane('XY').center(x,y).circle(d/2).extrude(h)
    shape = plate.cut(tool).val()
    if step is not None:
        require(not step.exists(),'choose an unused STEP output path')
        cq.exporters.export(shape,str(step),exportType='STEP')
        shape = cq.importers.importStep(str(step)).val()
    removed = pi*d*d*h/4
    expected = 179200-removed
    center = [-x*removed/expected,-y*removed/expected,(179200*8-removed*h/2)/expected]
    require(shape.isValid() and len(shape.Solids())==1 and abs(shape.Volume()-expected)<1e-5
            and dist(shape.Center().toTuple(),center)<1e-6,'reference mismatch')
    return dict(volume_mm3=shape.Volume(),centroid_mm=shape.Center().toTuple())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',choices=EXPECTED)
    parser.add_argument('file',type=Path)
    parser.add_argument('--step',type=Path,help='write and reload independent STEP reference')
    args = parser.parse_args()
    result = observe(args.file.read_bytes(),args.case)
    if args.step:
        result['independent_reference'] = reference(args.case,args.step)
    print(json.dumps(result,indent=2,allow_nan=False))
