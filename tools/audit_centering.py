"""H-043 • Generate controlled pocket variants, verify both representation paths."""
import json
from pathlib import Path
import shutil
import sys
from dataclasses import replace
from zipfile import ZipFile
from hashlib import sha256
from audit_next import Identity, design, read_regions, mesh_data
from audit_k5 import audit
from audit_sketch_plane import examine
from audit_sketch_points import measure
from catre.display import with_display
from catre.k5 import create_k5, verify_k5
from catre.scope import need
from reader_check import screen
from reader_lab import local
ROOT = Path(__file__).resolve().parents[1]


from survey_centering import survey
from catre.sketch_dimension import inspect_dimension
from catre.lineage import records
from catre.axis_constraints import verify_axes
from catre.centering import verify_centering


def measurements(p):
    rows,w=records(p)
    return [inspect_dimension(p,rows,w,i) for i in (86,88)]


def run(dest):
    exe=shutil.which('cadmpeg')
    need(exe is not None, 'cadmpeg required')
    dest.mkdir(parents=True,exist_ok=False)
    report = dict(references=survey(), trials={})
    old = json.loads((ROOT/'state/h042.json').read_text())['trials']
    with ZipFile(ROOT.parent/'CATIA-K5.5-Skizzentest.zip') as archive:
        source=archive.read('K5_5.CATPart')
    plan=design('K5').native_model()[1]
    sizes=[(60,30,10),(60,30,12),(60,30,16),(70,30,10),(60,36,10),(70,36,12)]
    sizes+=[(30,60,10),(60,30,8),(31.25,22.5,3.125),(40,40,16),
            (5,65,15.5),(120,5,0.5),(138,78,15.75),(72.125,33.375,16)]
    for i,(width,height,depth) in enumerate(sizes):
        model=replace(plan,cutter=replace(plan.cutter,width=width,depth=height,height=depth))
        def generate(uid,centered):
            return with_display(create_k5(model,uid,local_plane=True,shared=True,
                                          axis_constraints=True,dimensions=True,centered=centered))
        control=generate(Identity(1797572000+i,38311+i),False)
        if i<6:
            expected=old['K5_5' if i==0 else 'offline_%gx%gx%g'%(width,height,depth)]
            need(sha256(control).hexdigest()==expected['sha256'],'K5.5 regression')
        if i==0:need(source==control,'K5.5 archive drift')
        uid=Identity(1797658400+i,38411+i)
        raw=generate(uid,True)
        need(raw==generate(uid,True),'determinism')
        name='K5_6' if not i else 'offline_%gx%gx%g'%(width,height,depth)
        path=dest/(name+'.CATPart')
        path.write_bytes(raw)
        new,prev=read_regions(raw),read_regions(generate(uid,False))
        changed=[k for k in new if prev[k].payload!=new[k].payload]
        need(changed==[16,39] and mesh_data(raw)==mesh_data(control),'changes outside specification')
        props=[(j,a,b) for j,(a,b) in enumerate(zip(prev[39].payload,new[39].payload,strict=True)) if a!=b]
        need([b-a for _,a,b in props]==[6],'catalog counts')
        checked = verify_k5(raw,require_shared=True,require_axes=True,require_dimensions=True,require_centering=True)
        need(checked['face_loops']==verify_k5(control)['face_loops'],'CGM difference')
        info=examine(raw)
        need(all(v['matched'] for v in info['sketches'].values()),'sketch support')
        shapes=measure(new[16].payload)
        need([shapes[k]['unique'] for k in (15,53)]==[8,4] and shapes[53]['cycle_in_order']
             and shapes[53]['constraint_count']==8 and shapes[53]['corner_signatures']==0,'incorrect corner sharing')
        step=path.with_suffix('.step')
        own=audit(path,step)
        cross=screen(path,exe,local,step)
        need(cross['geometry']=='one_valid_step_solid' and cross['reference']['match']
             and not cross['local']['flags'] and cross['local']['rectangle_test']['consistent'],
             'independent geometry or local check failed')
        need(cross['local']['rectangle_test']['step_equivalent_depth_mm']==depth,'depth mismatch')
        measured=measurements(new[16].payload)
        need([x['mm'] for x in measured]==[width,height] and own['cut_mm']==[width,height,depth],'requested sizes')
        rows,w=records(new[16].payload)
        axes=verify_axes(new[16].payload,rows,w,53,range(79,83))
        center=verify_centering(new[16].payload,rows,w,53,[83,84])
        report['trials'][name]=dict(**info,centering=center,axes=axes,dimensions=measured,changed_payloads_same_uid=changed, properties=props,
             previous=sha256(control).hexdigest(), tests=own, external=cross, catia_tested=False)
    # Same volume, same envelope, different occupied material.
    first='offline_60x30x12'
    second='offline_60x36x10'
    mismatch=screen(dest/(first+'.CATPart'),exe,reference=dest/(second+'.step'))
    ref=mismatch['reference']
    need(mismatch['geometry']=='one_valid_step_solid' and not ref['match'] and
         ref['volume_mm3']==mismatch['occt']['volume_mm3'] and
         abs(ref['symmetric_difference_mm3']-7200)<1.e-6,'equal-volume negative control')
    report['negative_control']=dict(actual=first,reference=second,check=mismatch)
    mirror=screen(dest/'K5_6.CATPart',exe,reference=dest/'offline_30x60x10.step')
    rot=mirror['reference']
    need(not rot['match'] and abs(rot['symmetric_difference_mm3']-18000)<1.e-6,'rotation not detected')
    report['rotation_control']=dict(actual='K5_6',reference='offline_30x60x10',check=mirror)
    return report


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
