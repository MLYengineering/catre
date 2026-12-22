"""K17 conical-bottom controls. Generate STEP targets or classify two measurements."""
import argparse
import json
from math import degrees, dist, isfinite, pi, radians, tan
from pathlib import Path

from catre.scope import need

MODES = ('junction','tip')
ANGLES = (120,90)


def predict(mode,angle):
    """Fixed trial, mm from the entry face at Z=0, angle included in degrees."""
    need(mode in MODES and angle in ANGLES,'unsupported K17 control')
    cone = 6/tan(radians(angle/2))
    junction = 15 if mode=='junction' else 15-cone
    tip = junction+cone
    removed = pi*36*(junction+cone/3)
    return dict(angle_deg=angle,junction_mm=junction,tip_mm=tip,
                remaining_mm=25-tip,volume_mm3=450000-removed)


def classify(pair):
    """Require two independent axial levels and the volume at each angle."""
    need(type(pair) is list and len(pair)==2,'expected two observations')
    units = {'junction_mm':.01,'tip_mm':.01,'volume_mm3':.1}
    for obs,angle in zip(pair,ANGLES,strict=True):
        need(type(obs) is dict and obs.get('angle_deg')==angle and
             all(type(obs.get(k)) in (int,float) and abs(obs[k])<1e6 and isfinite(obs[k])
                 for k in units),'missing or invalid observation')
    matches = []
    for mode in MODES:
        if all(abs(obs[k]-predict(mode,angle)[k])<=tol
               for obs,angle in zip(pair,ANGLES,strict=True) for k,tol in units.items()):
            matches.append(mode)
    need(len(matches)==1,'inconsistent or ambiguous pair')
    return matches[0]


def control(path,mode,angle):
    import cadquery as cq
    target = predict(mode,angle)
    # Construct a revolved cutter. The two profiles use a fixed shoulder
    # or a fixed apex. cot(60°) gives an axial height of 2*sqrt(3) mm.
    height = 2*3**.5 if angle==120 else 6
    base = 15 if mode=='junction' else 15-height
    plate = cq.Workplane('XY').box(180,100,25,centered=(True,True,False))
    tool = (cq.Workplane('XZ',origin=(40,-25,0)).polyline(
        [(0,-1),(6,-1),(6,base),(0,base+height)]).close().revolve(360,(0,0),(0,1)))
    result = plate.cut(tool).val()
    need(not path.exists() and not path.is_symlink(),'fresh STEP output required')
    cq.exporters.export(result,str(path))
    shape = cq.importers.importStep(str(path)).val()
    need(shape.isValid() and len(shape.Solids())==1,'invalid solid')
    wall, = [f for f in shape.Faces() if f.geomType()=='CYLINDER']
    cone, = [f for f in shape.Faces() if f.geomType()=='CONE']
    carrier = cone._geomAdaptor()
    apex = carrier.Apex()
    tip = apex.Z()
    junction = wall.BoundingBox().zmax
    need(dist((apex.X(),apex.Y()),(40,-25))<1e-6 and
         abs(wall._geomAdaptor().Radius()-6)<1e-6 and abs(wall.BoundingBox().zmin)<1e-6 and
         abs(cone.BoundingBox().zmin-junction)<1e-6 and
         abs(2*degrees(abs(carrier.SemiAngle()))-angle)<1e-6,'cone profile mismatch')
    values = dict(junction_mm=junction,tip_mm=tip,volume_mm3=shape.Volume())
    need(all(abs(v-target[k])<1e-5 for k,v in values.items()),'prediction mismatch')
    return dict(angle_deg=angle,**values)


def controls(folder):
    results = {}
    for mode in MODES:
        pair = [control(folder/f'{mode}-{angle}.step',mode,angle) for angle in ANGLES]
        need(classify(pair)==mode,'independent measurement mismatch')
        results[mode] = pair
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--export',type=Path,help='new folder for four STEP controls')
    action.add_argument('--classify',type=Path,help='two measured states as JSON')
    action.add_argument('--predict',action='store_true')
    args = parser.parse_args()
    if args.export:
        args.export.mkdir(exist_ok=False)
        report = controls(args.export)
    elif args.classify:
        report = dict(consistent_with=classify(json.loads(args.classify.read_text())))
    else:
        report = {mode:[predict(mode,a) for a in ANGLES] for mode in MODES}
    print(json.dumps(report,indent=2,allow_nan=False))
