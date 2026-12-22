"""Reproduce the two-factor K5.9/K5.11 comparison in memory. No native inputs."""
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack, unpack_from

from catre.body_modes import modes
from catre.centered import scene_links
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.k59_measure import measure
from catre.lineage import confirmed
from catre.mounting_io import load
from catre.pocket import modes as legacy
from catre.product import Identity
from catre.scope import need
from examples.interop.k19_modes import observe as independent
from tools import audit84, k59, k511

EXAMPLES = Path(__file__).resolve().parents[1]/'examples/native'
BASE = Identity(1797670000,39700)
SHIFT = k511.LINE_ID - BASE.line_id
STABLE = (20,23,26,36)


def inspect(raw,uid,rule):
    """Check a synthesized control against its assigned rule and a second mode reader."""
    check = verify_k1(raw,blind=True,mode_builder=rule)
    other = legacy if rule is modes else modes
    try:
        verify_k1(raw,blind=True,mode_builder=other)
    except ValueError as exc:
        need(str(exc)=='visible objects','unexpected rejection')
    else:
        raise ValueError('accepted opposite order')
    r = read_regions(raw)
    need(unpack('<4I',bytes.fromhex(r[2].name[1:]))==(0x56c00008,uid.nonce,uid.epoch,59),
         'document identity')
    row,ids,table = audit84.observe(raw)
    need((ids[4][1],ids[10][1],ids[21][1])==(2416,uid.line_id-17,uid.line_id),'identifier layout')
    roster = row['roster']
    order = roster if rule is modes else roster[:2]+roster[2:][::-1]
    obs = independent(raw)
    need(roster==[15,25,60,53] and obs['members']==order==row['mode_members'],'mode order')
    need(audit84.member_pairs(table)==[(i,ids[i][1]) for i in order],'mode object IDs')
    history = confirmed(r[16].payload,r[23].payload)
    steps = [[s.operation,s.prior,s.result,s.sketch] for s in history]
    need(steps==[[25,None,26,15],[60,26,61,53]] and
         obs['operations']==[[s.operation,s.result] for s in history],'mode/history disagreement')
    scene = scene_links(read_regions(r[36].payload)[12].payload,r[23].payload,history[-1].result)
    readings = measure(raw)
    need(readings['consistent_radii'] and readings['consistent_depths'] and
         check['dimensions_mm']==[140,80,16,30] and check['depth_mm']==10 and
         check['center_mm']==[0,0] and check['display_cache'],'geometry or display')
    cell = dict(sha256=check['sha256'],line_id=ids[21][1],first_plane_internal=ids[10][1],
                mode_members=obs['members'],opposite_order_rejected=True)
    shared = dict(bytes=len(raw),roster=roster,history=steps,scene=scene,topology=check['topology'],
                  dimensions_mm=check['dimensions_mm'],**readings)
    return cell,shared


def differences(left,right):
    return {i for i,(a,b) in enumerate(zip(left,right,strict=True)) if a!=b}


def ranges(points):
    spans = []
    for i in sorted(points):
        if spans and i==spans[-1][1]:
            spans[-1][1] += 1
        else:
            spans.append([i,i+1])
    return spans


def compare(parts):
    """Account for every changed byte, including the header and directory."""
    r = read_regions(parts['A'])
    positions,edges = {},{}
    for edge in ('AB','CD','AC','BD','AD'):
        left,right = (parts[name] for name in edge)
        changed = positions[edge] = differences(left,right)
        affected = {k:sum(i in changed for i in range(item.offset,item.offset+len(item.payload)))
                    for k,item in r.items() if k in (12,16,30)}
        counts = {str(k):n for k,n in affected.items() if n}
        order = edge in ('AB','CD')
        need(len(changed)==sum(counts.values()) and
             set(counts)==({'30'} if order else {'12','16','30'}),'unexpected byte changes')
        row = edges[edge] = dict(bytes=len(changed),regions=counts)
        if edge in ('AC','BD'):
            spans = ranges(changed)
            for i,j in spans:
                a,b = (unpack_from('<I',data,i)[0] for data in (left,right))
                need(j==i+2 and BASE.line_id-17<=a<=BASE.line_id+87 and b-a==SHIFT,
                     'unexpected identifier delta')
            row.update(shifted_words=len(spans),overlap_order=sorted(changed & positions['AB']))
    need(positions['AB']==positions['CD'] and
         positions['AD']==positions['AB']|positions['BD']==positions['AC']|positions['CD'],
         'two-factor byte accounting')
    streams = {str(k):dict(span=[r[k].offset,r[k].offset+len(r[k].payload)],
                           sha256=sha256(r[k].payload).hexdigest()) for k in STABLE}
    return dict(edges=edges,order_spans=ranges(positions['AB']),identifier_delta=SHIFT,
                unchanged_streams=streams)


def nonce_fields(uid):
    return dict(binary=pack('>II',0x56c00008,uid.nonce),
                labels=f'56c00008_{uid.nonce:x}_'.encode('utf-16le'),
                names=pack('<II',0x56c00008,uid.nonce).hex().encode('utf-16le'))


def audit():
    high = replace(BASE,line_id=k511.LINE_ID)
    parts = dict(A=k59.build(15,10,BASE)[0],B=k59.build(15,10,BASE,mode_builder=modes)[0],
                 C=k59.build(15,10,high)[0],D=k511.build(uid=high)[0])
    need(parts['A']==load(EXAMPLES/'K5_9.CATPart'),'reference changed')
    cells = {}
    for name,raw in parts.items():
        cell,common = inspect(raw,BASE if name in 'AB' else high,legacy if name in 'AC' else modes)
        if name=='A':
            shared = common
        need(shared==common,'geometry, display or history differs')
        cells[name] = cell

    # Compare the separate candidate to D only. A different nonce reaches the CGM trailer.
    candidate = k511.build()[0]
    digest,name = (EXAMPLES/'K5_11.sha256').read_text(encoding='ascii').split()
    need(name=='K5_11.CATPart' and digest==sha256(candidate).hexdigest(),'K5.11 digest')
    issued,common = inspect(candidate,k511.IDENTITY,modes)
    need(common==shared and replace(high,nonce=k511.IDENTITY.nonce)==k511.IDENTITY,'candidate drift')
    control = parts['D']
    changes = differences(control,candidate)
    counts = {}
    predicted = control
    for field,before in nonce_fields(high).items():
        counts[field] = control.count(before)
        predicted = predicted.replace(before,nonce_fields(k511.IDENTITY)[field])
    need(predicted==candidate,'changes outside encoded document identifiers')
    issued.update(nonce=k511.IDENTITY.nonce,changed_from_D=len(changes),nonce_fields=counts)
    return dict(epoch=BASE.epoch,nonce=BASE.nonce,cells=cells,shared=shared,**compare(parts),
                K5_11=issued,catia_tested=False)


if __name__=='__main__':
    print(json.dumps(audit(),indent=1))
