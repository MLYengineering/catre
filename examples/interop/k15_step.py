"""Build independent Open CASCADE targets. Does not read CATPart files."""
from math import dist, pi
from pathlib import Path
import json
import sys

# X, Y, pilot diameter, total depth, head diameter, shoulder depth (mm).
TARGETS = dict(base=(5,-25,10,15,18,5), deeper_head=(5,-25,10,15,18,7),
               wider_head=(5,-25,10,15,20,5), deeper=(5,-25,10,17,18,5),
               wider=(5,-25,12,15,18,5), shifted=(9,-25,10,15,18,5))


def references(folder):
    import cadquery as cq
    folder.mkdir(parents=True,exist_ok=False)
    results = {}
    for name,(x,y,d,z,D,h) in TARGETS.items():
        stock = cq.Workplane('XY').box(180,100,25,centered=(True,True,False))
        origin = cq.Workplane('XY',origin=(x,y,-1))
        solid = stock.cut(origin.circle(d/2).extrude(z+1)).cut(origin.circle(D/2).extrude(h+1))
        path = str(folder/(name+'.step'))
        cq.exporters.export(solid.val(),path)
        shape = cq.importers.importStep(path).val()
        pilot = pi*d*d*z/4
        ring = pi*(D*D-d*d)*h/4
        v = 450000-pilot-ring
        center = [-x*(pilot+ring)/v,-y*(pilot+ring)/v,(450000*12.5-pilot*z/2-ring*h/2)/v]
        cylinders = sorted((f.BoundingBox().zmin,f.BoundingBox().zmax,f.Area())
                           for f in shape.Faces() if f.geomType()=='CYLINDER')
        shoulders = [f for f in shape.Faces() if f.geomType()=='PLANE' and
                     len(f.Wires())==2 and abs(f.Center().z-h)<1e-6]
        expected = [(0,h,pi*D*h),(h,z,pi*d*(z-h))]
        if not (shape.isValid() and len(shape.Solids())==1 and len(cylinders)==2 and
                all(dist(a,b)<1e-5 for a,b in zip(expected,cylinders)) and len(shoulders)==1 and
                abs(shoulders[0].Area()-ring/h)<1e-5 and abs(shape.Volume()-v)<1e-5 and
                dist(center,shape.Center().toTuple())<1e-6):
            raise ValueError('invalid target '+name)
        results[name] = dict(volume_mm3=shape.Volume(),centroid_mm=shape.Center().toTuple(),
                             shoulder_mm2=shoulders[0].Area(),cylinders=cylinders)
    return results


if __name__=='__main__':
    print(json.dumps(references(Path(sys.argv[1])),indent=2,allow_nan=False))
