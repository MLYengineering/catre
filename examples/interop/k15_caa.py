"""Replay a synthetic six-face subgraph through CAAclean's Python verifier.

Input is catre's measured JSON. The decoder-shaped test double is local to
this comparison. No native extraction or CATIA update is simulated as evidence.
"""
import json
from pathlib import Path
import sys


def fixture(row):
    b = row['bore_mm']
    native = dict(hole_type='counterbored',diameter_mm=b['diameter'],
                  origin_mm=[b['x'],b['y'],0],direction=[0,0,1],
                  bottom_limit=dict(mode='offset',depth_mm=b['depth']),
                  head=dict(kind='counterbore',diameter_mm=b['head_diameter'],depth_mm=b['head_depth']))
    feature = dict(feature_id='synthetic-K15',decoder_id='NativeHoleDecoder',native_hole=native)
    topo = row['topology']
    faces = []
    for wall in row['walls']:
        x,y = wall['xy']
        r = wall['radius']
        for face in wall['faces']:
            lo,hi = face['z']
            # Conservative XY bounds for each half. The tested axis is +Z.
            faces.append(dict(entity_id=str(face['tag']),entity_type='face',geometry_type='cylinder',
                geometry=dict(radius=r,center=[x,y,wall['z']],axis=[0,0,1]),
                bounding_box=dict(min=[x-r,y-r,lo],max=[x+r,y+r,hi])))
    for role in ('shoulder','bottom'):
        faces.append(dict(entity_id=str(topo[role]),entity_type='face',geometry_type='plane',
                          geometry=dict(normal=[0,0,1]),center=topo[role+'_center']))
    relations = [dict(relation_id=str(i),relation_type='adjacent_to',source_entity_id=str(a),
                      target_entity_id=str(b)) for i,(a,b) in enumerate(topo['adjacency'])]
    return feature,faces,relations


def compare(row):
    from app.feature_center.eaag import EaagGraph
    from app.feature_center.hole_mapping import HoleGeometryVerifier
    topo = row['topology']
    results = {}
    for case in ('complete','missing_shoulder','one_sided','wrong_depth','pocket'):
        feature,faces,links = fixture(row)
        shoulder = str(topo['shoulder'])
        if case=='missing_shoulder':
            faces = [f for f in faces if f['entity_id']!=shoulder]
            links = [r for r in links if r['target_entity_id']!=shoulder]
        if case=='one_sided':
            links = [r for r in links if int(r['source_entity_id']) not in topo['head_faces']]
        if case=='wrong_depth':
            feature['native_hole']['head']['depth_mm'] += 1
        if case=='pocket':
            feature = dict(feature_id='synthetic-Pocket',decoder_id='Generic')
        graph = EaagGraph(faces,links)
        if graph.validate_references():
            raise ValueError('invalid comparison graph')
        m = HoleGeometryVerifier(.01).verify(feature,graph)
        body,head = set(m.body_wall_face_ids),set(m.head_wall_face_ids)
        shared = all(shoulder in graph.face_neighbors(i) for i in body | head)
        exact = (m.status=='verified' and body==set(map(str,topo['body_faces'])) and
                 head==set(map(str,topo['head_faces'])) and m.transition_face_ids==[shoulder]
                 and m.bottom_face_ids==[str(topo['bottom'])] and shared)
        results[case] = dict(upstream=m.status,body=sorted(body),head=sorted(head),
                             transition=m.transition_face_ids,bottom=m.bottom_face_ids,
                             all_six_connected=exact)
    return results


if __name__=='__main__':
    data = json.loads(Path(sys.argv[1]).read_text())
    print(json.dumps({k:compare(v) for k,v in data['cases'].items()},indent=2))
