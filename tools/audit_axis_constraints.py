"""H-041 • Generate controlled pocket variants, verify both representation paths."""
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


from survey_axes import survey
from catre.axis_constraints import axis_link, direction
from catre.lineage import records
from catre.sections import direct


def assignments(p):
    rows,w=records(p)
    found=[]
    # One equality of endpoint coordinates per constrained edge.
    used=set()
    for serial,row in rows.items():
        if row.kind!='ConstraintDYS':continue
        if serial<53:continue
        kind,(line,axis),owner=axis_link(row,w)
        dx,dy=direction(p,rows[line])
        fields=direct(rows[line].data,w)
        equal_coord='Y' if kind==49 else 'X'
        operands={(fields[key],equal_coord) for key in ('StartPoint','EndPoint')}
        need(len(operands)==2 and used.isdisjoint(operands),'dependent or repeated coordinates')
        used.update(operands)
        found.append(dict(serial=serial,kind=kind,line=line,axis=axis,owner=owner,targets=fields,
                          equal_coord=equal_coord,vector=[dx,dy],constraint=[row.offset,row.end],
                          link=[row.link,row.link_end],line_range=[rows[line].offset,rows[line].end]))
    need(len(used)==8 and len(found)==4,'incomplete rectangle')
    return found


def run(dest):
    exe=shutil.which('cadmpeg')
    need(exe is not None, 'cadmpeg required')
    dest.mkdir(parents=True,exist_ok=False)
    report = dict(references=survey(), trials={})
    old = json.loads((ROOT/'state/h040.json').read_text())['trials']
    with ZipFile(ROOT.parent/'CATIA-K5.3-Skizzentest.zip') as archive:
        source=archive.read('K5_3.CATPart')
    plan=design('K5').native_model()[1]
    for i,depth in enumerate((10,12,16)):
        model=replace(plan,cutter=replace(plan.cutter,height=depth))
        def generate(uid, aligned):
            return with_display(create_k5(model,uid,local_plane=True,shared=True,axis_constraints=aligned))
        control=generate(Identity(1797401000+i,38144+i),False)
        expected=old['K5_3' if i==0 else 'offline_'+str(depth)]
        need(sha256(control).hexdigest()==expected['sha256'],'K5.3 regression')
        if i==0:need(source==control,'K5.3 archive drift')
        uid=Identity(1797486000+i,38211+i)
        raw=generate(uid,True)
        need(raw==generate(uid,True),'determinism')
        name='K5_4' if not i else 'offline_'+str(depth)
        path=dest/(name+'.CATPart')
        path.write_bytes(raw)
        new,prev=read_regions(raw),read_regions(generate(uid,False))
        changed=[k for k in new if prev[k].payload!=new[k].payload]
        need(changed==[16,39] and mesh_data(raw)==mesh_data(control),'changes outside specification')
        props=[(j,a,b) for j,(a,b) in enumerate(zip(prev[39].payload,new[39].payload,strict=True)) if a!=b]
        need(len(props)==1 and props[0][2]-props[0][1]==12,'catalog counts')
        checked = verify_k5(raw,require_shared=True,require_axes=True)
        need(checked['face_loops']==verify_k5(control)['face_loops'],'CGM difference')
        info=examine(raw)
        need(all(v['matched'] for v in info['sketches'].values()),'sketch support')
        shapes=measure(new[16].payload)
        need([shapes[k]['unique'] for k in (15,53)]==[8,4] and shapes[53]['cycle_in_order']
             and shapes[53]['constraint_count']==4 and shapes[53]['corner_signatures']==0,'incorrect corner sharing')
        step=path.with_suffix('.step')
        own=audit(path,step)
        cross=screen(path,exe,local,step)
        need(cross['geometry']=='one_valid_step_solid' and cross['reference']['match']
             and not cross['local']['flags'] and cross['local']['rectangle_test']['consistent'],
             'independent geometry or local check failed')
        need(cross['local']['rectangle_test']['step_equivalent_depth_mm']==depth,'depth mismatch')
        report['trials'][name]=dict(**info,axes=assignments(new[16].payload),changed_payloads_same_uid=changed, properties=props,
             previous=expected['sha256'], tests=own, external=cross, catia_tested=False)
    return report


if __name__=='__main__':
    print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
