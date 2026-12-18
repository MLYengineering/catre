"""H-040 • Generate controlled pocket variants, verify both representation paths."""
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


def cohort():
    previous = json.loads((ROOT/'state/h038_points.json').read_text())
    matches = {}
    for digest, sketches in previous['files'].items():
        for key, row in (sketches or {}).items():
            if row['unique']==4 and row['cycle_in_order']:
                matches.setdefault(digest,{})[key] = {
                    k: row[k] for k in ('sketch','link_ranges','constraint_count','corner_signatures')}
    subset = [q for doc in matches.values() for q in doc.values()]
    return dict(counts=previous['counts'], shared_cycles=len(subset), documents=len(matches),
                without_constraints=sum(row['constraint_count']==0 for row in subset), examples=matches)


def run(dest):
    exe=shutil.which('cadmpeg')
    need(exe is not None, 'cadmpeg required')
    dest.mkdir(parents=True,exist_ok=False)
    report = dict(references=cohort(), trials={})
    old = json.loads((ROOT/'state/h038.json').read_text())['trials']
    with ZipFile(ROOT.parent/'CATIA-K5.2-Skizzentest.zip') as archive:
        source=archive.read('K5_2.CATPart')
    plan=design('K5').native_model()[1]
    for i,depth in enumerate((10,12,16)):
        model=replace(plan,cutter=replace(plan.cutter,height=depth))
        def generate(uid, shared):
            return with_display(create_k5(model,uid,local_plane=True,shared=shared))
        control=generate(Identity(1797341000+i,38110+i),False)
        expected=old['K5_2' if i==0 else 'ref_'+str(depth)]
        need(sha256(control).hexdigest()==expected['sha256'],'K5.2 regression')
        if i==0:need(source==control,'K5.2 archive drift')
        uid=Identity(1797401000+i,38144+i)
        raw=generate(uid,True)
        need(raw==generate(uid,True),'determinism')
        name='K5_3' if not i else 'offline_'+str(depth)
        path=dest/(name+'.CATPart')
        path.write_bytes(raw)
        new,prev=read_regions(raw),read_regions(generate(uid,False))
        changed=[k for k in new if prev[k].payload!=new[k].payload]
        need(changed==[16,39] and mesh_data(raw)==mesh_data(control),'changes outside specification')
        props=[(j,a,b) for j,(a,b) in enumerate(zip(prev[39].payload,new[39].payload,strict=True)) if a!=b]
        need(len(props)==2 and sorted(a-b for _,a,b in props)==[8,12],'catalog counts')
        checked = verify_k5(raw,require_shared=True)
        need(checked['face_loops']==verify_k5(control)['face_loops'],'CGM difference')
        info=examine(raw)
        need(all(v['matched'] for v in info['sketches'].values()),'sketch support')
        shapes=measure(new[16].payload)
        need([shapes[k]['unique'] for k in (15,53)]==[8,4] and shapes[53]['cycle_in_order']
             and shapes[53]['constraint_count']==0,'incorrect corner sharing')
        step=path.with_suffix('.step')
        own=audit(path,step)
        cross=screen(path,exe,local,step)
        need(cross['geometry']=='one_valid_step_solid' and cross['reference']['match']
             and not cross['local']['flags'] and cross['local']['rectangle_test']['consistent'],
             'independent geometry or local check failed')
        need(cross['local']['rectangle_test']['step_equivalent_depth_mm']==depth,'depth mismatch')
        report['trials'][name]=dict(**info, changed_payloads_same_uid=changed, properties=props,
             previous=expected['sha256'], tests=own, external=cross, catia_tested=False)
    return report


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
