"""Attended K13–K17 observation only. No document opening, update, save or upload."""
import argparse
import json
from math import isfinite

ALIASES = {'K13':'Bore_Blind','K14':'Bore_Through','K15':'Bore_Counterbored','K16':'Bore_Metric',
           'K17':'Bore_VBottom'}
STAGES = ('opened','after_first_update','before_update','after_edit','after_reopen')


def number(v):
    x = float(v)
    if not isfinite(x):
        raise ValueError('invalid measurement')
    return x


def sample(part,pad,hole,solid,case,stage):
    if stage not in STAGES or hole.name!=ALIASES[case] or pad.name!='Pad_Block':
        raise ValueError('unexpected model or stage')
    limit = hole.bottom_limit
    mode = int(limit.limit_mode)
    threading = int(hole.threading_mode)
    result = dict(case=case,stage=stage,hole_type_raw=int(hole.type),
                limit_raw=mode,limit={0:'Offset',2:'Up To Last'}.get(mode),
                depth_mm=number(limit.dimension.value) if mode==0 else None,
                diameter_mm=number(hole.diameter.value),threading_raw=threading,
                threading={0:'threaded',1:'smooth'}.get(threading),
                pad_mm=number(pad.first_limit.dimension.value),
                up_to_date=bool(part.is_up_to_date(hole)),
                volume_mm3=number(solid.volume)*1e9,centroid_mm=list(map(number,solid.get_cog())))

    if case=='K15':
        if result['hole_type_raw']!=2:
            raise ValueError('expected counterbored Hole')
        result.update(head_diameter_mm=number(hole.head_diameter.value),
                      head_depth_mm=number(hole.head_depth.value),
                      origin_mm=list(map(number,hole.get_origin())))
    if case=='K16' and threading==0:
        label = hole.hole_thread_description.value
        result.update(description=label if label in ('M8','M10','M12') else 'unexpected',
                      thread_mm=number(hole.thread_depth.value),
                      nominal_mm=number(hole.thread_diameter.value),
                      pitch_mm=number(hole.thread_pitch.value),
                      side_raw=int(hole.thread_side))
    if case=='K17':
        bottom = int(hole.bottom_type)
        result.update(bottom_type_raw=bottom,origin_mm=list(map(number,hole.get_origin())))
        # The automation API only defines BottomAngle on a V bottom.
        if bottom==1:
            result['bottom_angle_raw'] = number(hole.bottom_angle.value)
    return result


def observe(case,stage):
    from win32com.client import GetActiveObject
    from pycatia.in_interfaces.application import Application
    from pycatia.mec_mod_interfaces.part_document import PartDocument
    from pycatia.part_interfaces.hole import Hole
    from pycatia.part_interfaces.pad import Pad
    from pycatia.space_analyses_interfaces.spa_workbench import SPAWorkbench

    app = Application(GetActiveObject('CATIA.Application'))
    if app.documents.count!=1:
        raise ValueError('expected one open test document')
    doc = PartDocument(app.active_document.com_object)
    part = doc.part
    shapes = part.main_body.shapes
    if shapes.count!=2 or [app.vba_type_name(shapes.item(i)) for i in (1,2)]!=['Pad','Hole']:
        raise ValueError('expected Pad then Hole')
    pad = Pad(shapes.item(1).com_object)
    hole = Hole(shapes.item(2).com_object)
    if hole.name!=ALIASES[case] or pad.name!='Pad_Block':
        raise ValueError('wrong test part')
    spa = SPAWorkbench(doc.get_workbench('SPAWorkbench').com_object)
    solid = spa.get_measurable(part.create_reference_from_object(part.main_body))
    result = sample(part,pad,hole,solid,case,stage)
    config = app.system_configuration
    result.update(release=int(config.release),service_pack=int(config.service_pack))
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case',choices=ALIASES)
    parser.add_argument('stage',choices=STAGES)
    args = parser.parse_args()
    try:
        report = observe(args.case,args.stage)
    except Exception as exc:
        # COM exception text can include a private path.
        print(json.dumps(dict(case=args.case,stage=args.stage,adapter_error=type(exc).__name__)))
        raise SystemExit(2)
    print(json.dumps(report,indent=2,allow_nan=False))
