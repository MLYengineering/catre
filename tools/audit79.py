"""K20. Compare position constraints, stored CGM geometry, STEP and mesh on clean builds."""
from dataclasses import replace
from hashlib import sha256
import json
from math import acos, dist, hypot, pi, sin, sqrt
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from catre.assembly import indexed
from catre.cgm_check import objects
from catre.check_document import read_regions
from catre.graph import decode, word
from catre.lineage import serial_fields
from catre.scope import allocations, need, read_graph, unpack
from catre.spec_stream import parse
from tools import audit74, k19
from tools.bore56 import trims
from tools.reader_check import checked, screen


def position_solver(raw):
    """Count only indexed constraint references of the Hole's positioning sketch."""
    spec = read_regions(raw)[16]
    stream = parse(spec.payload)
    rows = {r.serial:r for r in stream.rows}
    hole, = [r for r in rows.values() if r.kind=='Hole']
    sketch = rows[serial_fields(hole,stream.words)['Sketch']]
    solver = rows[serial_fields(sketch,stream.words)['SolveManager']]
    need(sketch.kind=='PRTSketch' and solver.kind=='SolveManager','position solver')
    data = solver.data
    entries = []
    if word(data,0,stream.words)[0]=='Constraints':
        entries,data = indexed(data,stream.words,'Constraints')
    need(word(data,0,stream.words)[0]=='OutputGeoms','solver output')
    need(len(entries)==len(set(entries)),'duplicate constraints')
    for ea,oid in entries:
        row = rows[ea]
        need(row.kind=='ConstraintDYS' and
             decode(spec.payload,row.offset,row.end,stream.words).ident==oid,'constraint pair')
    end = spec.offset+solver.link_end-1
    return dict(sketch=sketch.serial,solver=solver.serial,links=[end-len(solver.data),end],
                indexed_constraints=entries)


def geometry(raw):
    """Separate the complete Pad and Pocket prefix from the through wall."""
    r = read_regions(raw)
    cgm = r[20]
    scopes,_,_ = read_graph(r[23].payload)
    final, = [s for s in scopes.values() if s.flag and len(s.inputs)==2]
    pocket = scopes[final.inputs[1]]
    frames = {f.tag:f for f in allocations(cgm.payload)}
    walls = sorted(trims(raw),key=lambda w:w['trim_z'][1])
    first,last = walls
    need(first['xy']==[0,0] and first['trim_z'][1]<last['trim_z'][1],'Pocket extent')
    frame = frames[last['tag']]
    xy = frame.end-len(objects(cgm.payload)[frame.tag][1])
    need(list(unpack(cgm.payload,xy,'2d'))==last['xy'],'through center span')
    start = min(f.start for f in frames.values())
    stop = frames[pocket.body].end
    need(start<stop<frame.start,'CGM order')
    return dict(prefix=[cgm.offset+start,cgm.offset+stop],
                prefix_sha256=sha256(cgm.payload[start:stop]).hexdigest(),
                through_xy=[cgm.offset+xy,cgm.offset+xy+16],center_mm=last['xy'])


def center(measured,h,v,faceted):
    """Recover the missing material's XY centroid from the remaining material."""
    area = (24*sin(pi/24) if faceted else pi)*(v/2)**2
    return [-a*measured['volume_mm3']/(area*h) for a in measured['centroid_mm'][:2]]


def check_center(metrics,args):
    h,_,_,x,y,v = args
    # STEP centroids are rounded to six decimal places by reader_check.
    axes = {}
    for kind in ('step','display'):
        xy = center(metrics[kind],h,v,kind=='display')
        need(dist(xy,(x,y))<.0002,kind+' axis disagreement')
        axes[kind] = [round(c,7) for c in xy]
    return axes


def rim_points(vertices):
    """Distinguish a Pocket floor from a through exit by height alone."""
    lo,hi = min(p[2] for p in vertices),max(p[2] for p in vertices)
    edge = max(p[0] for p in vertices)
    points = {(x,y,z) for x,y,z in vertices if abs(x)!=edge}
    floor = {(x,y) for x,y,z in points if lo<z<hi}
    pocket = {(x,y,z) for x,y,z in points if (x,y) in floor}
    hole = points-pocket
    need(len(pocket)==len(hole)==96 and {z for x,y,z in hole}=={lo,hi},'rim partition')
    return pocket,hole


def parser_diff(a,b):
    from catpart.diff.version_diff import diff_versions
    from catpart.geometry.export import export_mesh_with_faces
    result = diff_versions(a,b).to_dict()
    g = result['geometry']
    need(g['status']=='ok','mesh unavailable')
    original,moved = [export_mesh_with_faces(blob)[1:] for blob in (a,b)]
    p,q = rim_points(original[0])
    r,s = rim_points(moved[0])
    # Source offsets follow the container's physical position, unlike geometry.
    groups = list(zip(original[2],moved[2],strict=True))
    offsets = sorted({b.source_offset-a.source_offset for a,b in groups})
    matched = sum(replace(a,source_offset=b.source_offset)==b for a,b in groups)
    return dict(constraints=result['constraints'],parameters=result['parameters'],
                same_mesh=original[:2]==moved[:2],same_pocket_rims=p==r,same_hole_rims=q==s,
                group_offset_deltas=offsets,groups_equal_without_offset=matched,
                extent_delta=g['bbox_delta']['extent'],face_groups_changed=g['face_groups_changed'],
                mesh_volume_delta_mm3=g['volume_delta'])


def displaced(folder,exe,cases,a,b):
    h,d,z,x,y,v = cases[a]
    k,p,t,u,w,r = cases[b]
    shift = hypot(u-x,w-y)
    need((h,d,z,v)==(k,p,t,r) and shift>0,'different controls required')
    overlap = 0 if shift>=v else (v*v*acos(shift/v)-shift*sqrt(v*v-shift*shift))/2
    predicted = 2*h*(pi*v*v/4-overlap)
    test = screen(folder/(a+'.CATPart'),exe,reference=folder/(b+'.step'))
    ref = test['reference']
    need(test['geometry']=='one_valid_step_solid' and not ref['match'] and
         test['occt']['volume_mm3']==ref['volume_mm3'] and
         abs(ref['symmetric_difference_mm3']-predicted)<1e-6,'wrong displacement')
    return dict(source=a,target=b,distance_mm=shift,expected_mm3=round(predicted,8),
                measured_mm3=ref['symmetric_difference_mm3'])


def audit():
    from tools import k20
    exe = shutil.which('cadmpeg')
    need(exe,'cadmpeg required')
    controls = ('base','move','move_y','equal','mirror')
    raw = {name:k20.build(name) for name in controls}
    base = raw['base']
    old = k19.build('base')
    old_regions,new_regions = read_regions(old),read_regions(base)
    before,after = position_solver(old),position_solver(base)
    same_geometry = objects(old_regions[20].payload)==objects(new_regions[20].payload)
    diff = parser_diff(old,base)
    shift = new_regions[36].offset-old_regions[36].offset
    payloads = [k for k in old_regions if old_regions[k].payload!=new_regions[k].payload]
    need(not before['indexed_constraints'] and len(after['indexed_constraints'])==2 and
         same_geometry and diff['same_mesh'] and diff['groups_equal_without_offset']==11 and
         diff['group_offset_deltas']==[shift] and 36 not in payloads,'constraint-only comparison')
    pair = dict(k19_sha256=sha256(old).hexdigest(),k19=before,k20=after,
                same_cgm_objects=same_geometry,changed_payloads=payloads,parser=diff)
    results = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name,data in raw.items():
            args = k20.CASES[name]
            row = audit74.compare(data,args,name,folder,exe)
            row['geometry'] = geometry(data)
            need(row['geometry']['center_mm']==list(args[3:5]),'CGM position')
            row['inferred_xy_mm'] = check_center(row,args)
            if name!='base':
                ref = results['base']
                row['parser_vs_base'] = parser_diff(base,data)
                changes = row['parser_vs_base']
                need(changes['same_pocket_rims'] and not changes['same_hole_rims'] and
                     row['geometry']['prefix_sha256']==ref['geometry']['prefix_sha256'] and
                     row['cgm']==ref['cgm'] and row['step']['volume_mm3']==ref['step']['volume_mm3'],
                     'unexpected geometry change')
            results[name] = row
        old_path = folder/'k19.CATPart'
        old_path.write_bytes(old)
        for label,path in [('k19',old_path),('k20',folder/'base.CATPart')]:
            info = checked(path,exe)
            need(info['transferred'],'cadmpeg transfer')
            pair[label]['cadmpeg_counts'] = {k:v for k,v in info['counts'].items()
                                             if k.startswith('design.')}
        wrong = [displaced(folder,exe,k20.CASES,a,b) for a,b in
                 [('base','move'),('base','move_y'),('move','move_y'),('base','equal'),('base','mirror')]]
    report = dict(solver_change=pair,cases=results,displacements=wrong,
                  parser_x_vs_y=parser_diff(raw['move'],raw['move_y']))
    for key in ('reader','losses'):
        if all(r[key]==results['base'][key] for r in results.values()):
            report[key] = results['base'][key]
            for r in results.values():
                del r[key]
    return report


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
