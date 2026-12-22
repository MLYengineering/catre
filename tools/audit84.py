"""Compare K5.11 with native R21 mode vectors and identifier layouts. Read only."""
import argparse
from collections import Counter
from dataclasses import replace
import json
from pathlib import Path
from struct import unpack_from

from catre.assembly import indexed
from catre.body_modes import modes
from catre.check_document import read_regions
from catre.check_k1 import verify_k1
from catre.lineage import serial_fields
from catre.pocket import modes as legacy_modes
from catre.product import Identity
from catre.scope import need
from tools import k511, k59
from tools.audit83 import SOURCE, attempt, inputs, own_id
from tools.di54 import graph
from tools.mixed55 import UNSUPPORTED

EXAMPLES = Path(__file__).resolve().parents[1]/'examples/native'
NAMES = ('header','roots','final','spare_a','spare_b','objects','serials','owners',
         'sketches','support_ids','supports','counts','ordinals','geometry_ids','geometry')
SERIAL = [n for n in NAMES if n not in ('objects','support_ids','geometry_ids')]


def vectors(data):
    pos,result = 0,[]

    def vector():
        nonlocal pos
        n, = unpack_from('<I',data,pos)
        need(n <= (len(data)-pos-4)//4,'mode vector length')
        value = unpack_from('<%di'%n,data,pos+4)
        pos += 4+4*n
        return list(value)

    for _ in range(8):
        result.append(vector())
    need(unpack_from('<I',data,pos)==(7,),'mode tables')
    pos += 4
    for _ in range(7):
        result.append(vector())
    need(pos==len(data),'mode extent')
    v = dict(zip(NAMES,result,strict=True))
    need(len(v['serials'])==len(v['owners']) and
         len(v['objects'])==len(v['roots'])+len(v['serials']), 'parallel mode vectors')
    return v


def members(v):
    """Slots owned by MechanicalTool 3. Trailing slots of other tools do not count."""
    result = []
    for i in range(3,len(v['serials'])-3,4):
        if v['owners'][i:i+4]!=[-1,-1,3,3]:
            break
        result.append(v['serials'][i+2])
    return result


def member_pairs(v):
    # The variable-length root vector also has entries in the object vector.
    shift = len(v['roots'])
    return [(ea,v['objects'][shift+5+4*i]) for i,ea in enumerate(members(v))]


def layout(data,rows,words):
    return {i:(r.kind,attempt(own_id,data,r,words)) for i,r in rows.items()}


def pattern(ids):
    if [ids.get(i,('',))[0] for i in (4,9,10)]!=['DefaultValuesBag','GSMPlane','GSMInternal']:
        return None
    bag,first = ids[4][1],ids[10][1]
    if not bag or not first:
        return None
    if (bag,first)==(2416,26965):
        return 'first'
    return 'following' if first-bag==9 else 'other'


def observe(raw):
    regions = read_regions(raw)
    data = regions[16].payload
    rows,words,*_ = graph(data)
    ids = layout(data,rows,words)
    result = dict(identifier_pattern=pattern(ids))
    vector = attempt(vectors,regions[30].payload)
    fields = attempt(serial_fields,rows[3],words) if rows.get(3) and rows[3].kind=='MechanicalTool' else None
    if vector and fields and '_FtrList' in fields:
        pairs,_ = indexed(rows[3].data,words,'_FtrList')
        need(pairs and all(ids[ea][1]==oid for ea,oid in pairs),'body header disagreement')
        result.update(roster=fields['_FtrList'],mode_members=members(vector),
                      member_ids_equal=member_pairs(vector)==pairs)
        try:
            predicted = modes(data)
            result['payload'] = 'equal' if predicted==regions[30].payload else 'differs'
            if result['payload']=='differs':
                model = vectors(predicted)
                sets = [i for i,r in rows.items() if r.kind=='GSMTool']
                result.update(different_vectors=[k for k in NAMES if model[k]!=vector[k]],
                              geometrical_sets=sets,
                              roots_list_sets=vector['roots']==[2,*sets,3])
        except UNSUPPORTED as exc:
            result['payload'] = str(exc)
    return result,ids,vector


def swap(raw,payload):
    """Same document, different mode payload. In memory only."""
    region = read_regions(raw)[30]
    need(len(payload)==len(region.payload),'fixed width')
    return raw[:region.offset]+payload+raw[region.offset+len(payload):]


def audit(folder,manifest=None):
    raw,report = k511.build()
    digest,name = (EXAMPLES/'K5_11.sha256').read_text(encoding='ascii').split()
    need(name=='K5_11.CATPart' and digest==report['sha256'],'generated example differs')
    mine,ids,vector = observe(raw)
    need(mine['roster']==mine['mode_members'] and mine['payload']=='equal' and mine['member_ids_equal'] and
         mine['identifier_pattern']=='first','candidate')
    natives,total,prefixes,same = {},Counter(),{},{}
    for digest,name,data in inputs(folder,manifest):
        try:
            row,other,table = observe(data)
        except UNSUPPORTED:
            continue
        natives[digest] = dict(name=name,**row)
        total['pattern_'+str(row['identifier_pattern'])] += 1
        if 'roster' in row:
            total['compared'] += 1
            total['order_equal'] += row['roster']==row['mode_members']
            total['member_ids_equal'] += row['member_ids_equal']
            total['payload_equal'] += row['payload']=='equal'
        if row['identifier_pattern']=='first':
            n = 0
            while n+1 in ids and other.get(n+1,('',))[0]==ids[n+1][0]:
                n += 1
            registered = [i for i in range(1,n+1) if ids[i][1]]
            wrong = [i for i in registered if ids[i][1]!=other[i][1]]
            prefixes[digest] = dict(records=n,registered=len(registered),different=wrong)
        if table and row.get('roster')==mine['roster']:
            same[digest] = [k for k in SERIAL if table[k]!=vector[k]]

    controls = {}
    for label,data,builder in [
            ('K5.9 mode payload in K5.11',swap(raw,legacy_modes(read_regions(raw)[16].payload)),modes),
            ('K5.9 under the roster rule',(EXAMPLES/'K5_9.CATPart').read_bytes(),modes),
            ('K5.11 under the earlier rule',raw,legacy_modes)]:
        try:
            verify_k1(data,blind=True,mode_builder=builder)
        except ValueError as exc:
            controls[label] = str(exc)
        else:
            raise ValueError('accepted '+label)

    # Same document identity, so every remaining difference has a cause.
    uid = Identity(1797670000,39700)
    old = k59.build(15,10,uid)[0]
    need(old==(EXAMPLES/'K5_9.CATPart').read_bytes(),'K5.9 reference')
    steps = {}
    for label,new in [('mode_order',k59.build(15,10,uid,mode_builder=modes)[0]),
                      ('mode_order_and_identifiers',k511.build(uid=replace(uid,line_id=k511.LINE_ID))[0])]:
        a,b = read_regions(old),read_regions(new)
        need(len(old)==len(new) and all(a[i].payload==b[i].payload for i in (20,23,26,36)),
             'geometry, history, visibility or display changed')
        regions = {str(i):sum(x!=y for x,y in zip(a[i].payload,b[i].payload)) for i in a
                   if a[i].payload!=b[i].payload}
        steps[label] = dict(bytes=sum(x!=y for x,y in zip(old,new)),regions=regions)
    earlier = {n:observe((EXAMPLES/(n+'.CATPart')).read_bytes())[0] for n in ('K5_7','K5_9')}
    return dict(source=SOURCE,
                candidate=dict(sha256=report['sha256'],**mine),earlier=earlier,
                total=dict(total),natives=natives,first_document_prefix=prefixes,
                same_roster_serial_vectors_different=same,change_from_K5_9=steps,rejected=controls)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path,help='digest-named files or CAAclean root with manifest')
    cli.add_argument('manifest',nargs='?',type=Path,help='corpus-manifest.csv of catpart-parser')
    args = cli.parse_args()
    print(json.dumps(audit(args.folder,args.manifest),indent=1))
