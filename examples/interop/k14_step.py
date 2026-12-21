"""Generate independent K14 target shapes with CadQuery, never read a CATPart."""
import json
from math import dist, pi
from pathlib import Path
import sys

TARGETS = dict(base=(16,-22,13,14), thicker=(20,-22,13,14), wider=(16,-22,13,16),
               shifted=(16,-18,13,14), thin=(10,-22,13,14))


def references(folder):
    import cadquery as cq
    folder.mkdir(parents=True,exist_ok=False)
    data = {}
    for name,(h,x,y,d) in TARGETS.items():
        path = folder/(name+'.step')
        stock = cq.Workplane('XY').box(140,80,h,centered=(True,True,False))
        tool = cq.Workplane('XY',origin=(0,0,-1)).center(x,y).circle(d/2).extrude(h+2)
        cq.exporters.export(stock.cut(tool).val(),str(path))
        shape = cq.importers.importStep(str(path)).val()
        removed = pi*(d/2)**2*h
        volume = 140*80*h-removed
        center = (-x*removed/volume,-y*removed/volume,h/2)
        cylinders = [f for f in shape.Faces() if f.geomType()=='CYLINDER']
        caps = [f for f in shape.Faces() if f.geomType()=='PLANE' and len(f.Wires())==2]
        if not (shape.isValid() and len(shape.Solids())==1 and len(cylinders)==1 and
                len(caps)==2 and abs(shape.Volume()-volume)<1e-5 and
                dist(center,shape.Center().toTuple())<1e-6):
            raise ValueError('bad reference: '+name)
        data[name] = dict(volume_mm3=shape.Volume(),centroid_mm=shape.Center().toTuple(),valid=True)
    return data


if __name__=='__main__':
    print(json.dumps(references(Path(sys.argv[1])),indent=2,allow_nan=False))
