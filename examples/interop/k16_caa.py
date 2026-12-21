"""Replay a synthetic split pilot and floor against CAAclean's geometry verifier."""
import json
from pathlib import Path
import sys


def compare(row):
    from app.feature_center.eaag import EaagGraph
    from app.feature_center.hole_mapping import HoleGeometryVerifier
    w = row['wall']
    x,y = w['xy']
    r = w['radius']
    _,z = w['trim_z']
    faces = [dict(entity_id='floor',entity_type='face',geometry_type='plane',
                  geometry=dict(normal=[0,0,1]),center=[x,y,z])]
    links = []
    for wall in w['faces']:
        key = str(wall['tag'])
        lo,hi = wall['z']
        faces.append(dict(entity_id=key,entity_type='face',geometry_type='cylinder',
            geometry=dict(radius=r,center=[x,y,w['z']],axis=[0,0,1]),
            bounding_box=dict(min=[x-r,y-r,lo],max=[x+r,y+r,hi])))
        links.append(dict(relation_id=key,relation_type='adjacent_to',source_entity_id=key,
                          target_entity_id='floor'))
    graph = EaagGraph(faces,links)
    if graph.validate_references():
        raise ValueError('invalid comparison graph')
    m = row['metric']
    out = {}
    for case in ('pilot','smooth_same_pilot','nominal_as_pilot','thread_as_bore_depth'):
        diameter = m['nominal_mm'] if case=='nominal_as_pilot' else m['pilot_mm']
        depth = m['thread_mm'] if case=='thread_as_bore_depth' else m['depth_mm']
        native = dict(hole_type='simple',diameter_mm=diameter,origin_mm=[x,y,0],direction=[0,0,1],
                      bottom_limit=dict(mode='offset',depth_mm=depth))
        if case!='smooth_same_pilot':
            native['thread'] = dict(description=m['name'],depth_mm=m['thread_mm'])
        feature = dict(feature_id='synthetic-K16',decoder_id='NativeHoleDecoder',native_hole=native)
        match = HoleGeometryVerifier(.01).verify(feature,graph)
        out[case] = dict(status=match.status,body=sorted(match.body_wall_face_ids),
                         bottom=match.bottom_face_ids)
    return out


if __name__=='__main__':
    data = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps({k:compare(v) for k,v in data['cases'].items()},indent=2))
