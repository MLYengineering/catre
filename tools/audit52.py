"""Single-offset experiments, branch changes, axis transitions and mixed K12 histories."""
import argparse
from copy import deepcopy
import json
from math import pi
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.design import Design
from catre.mounting import compile_design, parse_design, read_spec
from catre.product import Identity
from catre.scope import need
from tools.audit47 import delta
from tools.audit48 import recorded
from tools.audit50 import SOURCE, external, samples
from tools.k11 import rebuild
from tools.k12 import drive
from tools.position50 import compare

SINGLE = SOURCE.with_name('K12.json')
EXPORT = ('K12','K12_X','K12_Y','K12_Six')


def cases():
    simple = json.loads(SINGLE.read_text())
    yield 'K12',simple,None
    for label,x,y in [('X',-63,-40),('Y',-78,-25),('mirrorX',78,-40),('mirrorY',-78,40),
                      ('Yzero',-78,0),('Xzero',0,-40),('equal',-48,-48),('fraction',65.25,33.75)]:
        doc = deepcopy(simple)
        doc['sketches'][2].update(x=x,y=y)
        yield 'K12_'+label,doc,None
    full = json.loads(SOURCE.read_text())
    yield 'K12_Six',full,None
    for j,s in enumerate(full['sketches'][2:]):
        for key in ('x','y'):
            doc = deepcopy(full)
            doc['sketches'][j+2][key] += 3
            yield 'move_'+'ABCDEF'[j]+'_'+key,doc,(j,key)
    for name,doc in samples():
        if name in ('prefix_2','prefix_3','prefix_4','prefix_5','blind_first','reverse'):
            yield name,doc,None


def negatives(raw,info):
    region = read_regions(raw)[16]
    detected = 0
    for item in info['positions']:
        for axis in item['axes']:
            if axis['kind']==34:
                continue
            a,b = [k-region.offset for k in axis['value_span']]
            spec = region.payload
            need(spec[a:b]==b'\xe6'+pack('<d',axis['stored_mm']),'bad measurement span')
            try:
                read_spec(spec[:a+1]+pack('<d',axis['stored_mm']+.125)+spec[b:])
            except ValueError as exc:
                need(str(exc)=='position value','unrelated rejection')
                detected+=1
            else:
                raise ValueError('stale distance accepted')
    return detected


def run(output=None):
    import cadquery as cq
    from catpart.geometry.export import export_mesh_with_faces
    if output:
        output.mkdir(parents=True,exist_ok=False)
    report = dict(release='synthetic R21',cadquery=cq.__version__,catia_tested=False,
                  reader_pin='231d15444908726dcb8db1e288e9b5adbe409f4b',
                  spans='file [start,end), scalar tag included',positions={},cases=[])
    for i,(name,doc,edit) in enumerate(cases()):
        uid = Identity(1797760000+i,45000+i)
        design = parse_design(json.dumps(doc))
        raw,info = compile_design(design,uid,positioned=True)
        pos = info['positions']
        need(len(pos)==len(design.operations)-2,'missing center')
        for d,op in zip(pos,design.operations[2:],strict=True):
            s = design.sketches[op.sketch]
            need(d['center_mm']==[s.x,s.y] and [a['stored_mm'] for a in d['axes']]==
                 [abs(s.x),abs(s.y)],'source discrepancy')
        axes = [a for p in pos for a in p['axes']]
        mesh = external(raw,design)
        row = dict(name=name,sha256=info['sha256'],bytes=len(raw),centers=len(pos),
                   offsets=sum(a['kind']==33 for a in axes),on_axis=sum(a['kind']==34 for a in axes),
                   triangles=mesh['triangles'],display_mm3=mesh['display_mm3'])
        if name in ('K12','K12_Six'):
            plain = compile_design(design,uid,radial_chain=True)[0]
            need(read_regions(plain)[20].payload==read_regions(raw)[20].payload,'CGM drift')
            need(export_mesh_with_faces(plain)[1:3]==export_mesh_with_faces(raw)[1:3],'mesh drift')
            report['positions'][name] = pos
            row['stale_rejections'] = negatives(raw,info)
            if name=='K12':
                baseline = raw
            else:
                multi,multi_pos = raw,pos
        if name in ('K12_X','K12_Y'):
            key = pos[0]['axes'][int(name=='K12_Y')]
            need(drive(baseline,uid,key['constraint'],key['stored_mm'])[0]==raw,'offset edit drift')
            row['edit'] = 'distance'
        if edit:
            j,key = edit
            k = int(key=='y')
            axis = multi_pos[j]['axes'][k]
            target = pos[j]['center_mm'][k]
            if axis['kind']==33:
                candidate = drive(multi,uid,axis['constraint'],abs(target))[0]
                row['edit'] = 'distance'
            else:
                candidate = rebuild(multi,uid,'ABCDEF'[j],**{key:target})[0]
                row['edit'] = 'coordinate from coincidence'
            need(candidate==raw,'selected move vs full source')
            need([z for z,(u,v) in enumerate(zip(multi_pos,pos,strict=True))
                  if u['center_mm']!=v['center_mm']]==[j],'sibling moved')
        errors = []
        for j,solid in enumerate(recorded(raw)):
            ops = design.operations[:j+1]
            ref = Design([design.sketches[o.sketch] for o in ops],ops).reference()
            err = delta(solid,ref)
            need(err<1e-6 and abs(solid.Volume()-ref.Volume())<1e-6,'stage geometry')
            errors.append(err)
        need(len(errors)==len(design.operations),'missing stage')
        row.update(stages=len(errors),max_delta_mm3=round(max(errors),10),
                   volume_mm3=round(solid.Volume(),6))
        if name=='K12':
            base_solid = solid
        elif name in ('K12_X','K12_Y','K12_mirrorX','K12_mirrorY'):
            moved = compare(baseline,raw)['changed']
            vector = [pos[0]['center_mm'][0]+78,pos[0]['center_mm'][1]+40,0]
            need(sum(g['delta_mm']==vector for g in moved)==2,'moving half walls')
            geom_delta = delta(solid,base_solid)
            need(abs(geom_delta-1000*pi)<1e-6,'symmetric difference')
            row.update(centroid_changes=moved,symmetric_difference_mm3=round(geom_delta,6))
        if output and name in EXPORT:
            path = output/(name+'.step')
            cq.exporters.export(solid,str(path))
            back = cq.importers.importStep(str(path)).val()
            need(back.isValid() and len(back.Solids())==1 and delta(back,ref)<1e-6,'STEP readback')
            (output/(name+'.json')).write_text(json.dumps(doc,indent=2)+'\n')
            (output/(name+'.CATPart')).write_bytes(raw)
        report['cases'].append(row)
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--examples',type=Path,help='new output directory')
    print(json.dumps(run(cli.parse_args().examples),indent=2,allow_nan=False))
