"""Height edit, competing roster interpretations and crossed mixed-history controls."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys

from catre.check_document import read_regions
from catre.foundation import compact
from catre.scope import need,read_graph
from catre.spec_stream import ref
from examples.interop.k19_modes import observe
from tools import k19,pocket73,update57
from tools.mixed55 import Experiment
from tools.roster48 import DEV


def mode_evidence(raw):
    e = Experiment(raw)
    r = read_regions(raw)[30]
    actual = r.payload
    candidate = k19.modes(e.s)
    first = next((i for i,(x,y) in enumerate(zip(candidate,actual)) if x!=y),None)
    roster = e.fields(3)['_FtrList']
    current = e.chain[-1].operation
    by_member = roster.index(current)+3
    by_count = len(e.chain)+3
    value,start = e.value(2)
    field = ref(e.w,'CurrentFeature')
    span = pocket73.location(value,start,field,compact(by_member)+bytes.fromhex('e8c01737fe'))
    need(e.rows[2].data.endswith(field+compact(current)+ref(e.w,'MainTool')+compact(3)),
         'current operation link')
    decoded = observe(raw)
    need(decoded['span']==[r.offset,r.offset+len(actual)] and
         decoded['operations']==[[s.operation,s.result] for s in e.chain],'independent mode scan')
    return dict(roster=roster,mode_members=decoded['members'],current=current,by_member=by_member,by_count=by_count,
                current_span=[span[0],span[0]+len(compact(by_member))],
                mode_span=[r.offset,r.offset+len(actual)],mode_equal=actual==candidate,
                first_difference=first)


def controls(raw):
    """Use only the in-memory checker. Never write damaged bytes to disk."""
    e = Experiment(raw)
    regions = read_regions(raw)
    history = regions[23]
    scopes,cells,_ = read_graph(history.payload)
    row = e.rows[93]
    link = pocket73.location(row.data,e.base+row.link_end-1-len(row.data),
                             ref(e.w,'ResultIN')+b'\xfd',compact(62))
    u32 = lambda v:pack('<I',v)
    def slot(i,label):
        return update57.tagged(e,i,label)['offset']-5
    def scope_input(i,j):
        return history.offset+scopes[i].offset+42+4*(len(scopes[i].nodes)+j)
    edits = dict(link=(link[0],compact(25)),
                 result_in=(slot(93,'ResultIN'),u32(e.nodes[26].ident)),
                 limit_init=(slot(99,'Init'),u32(e.nodes[26].ident)),
                 tool_scope=(scope_input(136,0),u32(54)),
                 result_scope=(scope_input(141,1),u32(54)),
                 entry_parent=(history.offset+cells[143].offset+16,u32(49)),
                 duplicate_height=(e.base+e.nodes[91].payload,pack('<d',13.)),
                 visible=(regions[26].offset+16,u32(scopes[85].body)),
                 mode=(regions[30].offset+16,u32(62)))
    expected = [compact(62),u32(e.nodes[63].ident),u32(e.nodes[63].ident),
                u32(85),u32(85),u32(86),pack('<d',25.),u32(scopes[141].body),u32(93)]
    rejected = {}
    for (name,(a,patch)),source in zip(edits.items(),expected,strict=True):
        b = a+len(patch)
        need(raw[a:b]==source and source!=patch,'wrong control slot')
        bad = raw[:a]+patch+raw[b:]
        need(read_regions(bad)[36].payload==regions[36].payload,'display changed')
        try:
            k19.edit_height(bad,30)
        except ValueError as exc:
            rejected[name] = dict(span=[a,b],reason=str(exc))
        else:
            raise ValueError('missed '+name)
    return rejected


def revisions(raw,new):
    a,b = map(read_regions,(raw,new))
    rejected = []
    for mask in range(1,7):
        mixed = bytearray(raw)
        for bit,k in enumerate((16,20,36)):
            if (mask>>bit)&1:
                entry = a[k]
                mixed[entry.offset:entry.offset+len(entry.payload)] = b[k].payload
        try:
            k19.check(bytes(mixed))
        except ValueError as exc:
            rejected.append([mask,str(exc)])
        else:
            raise ValueError('accepted mixed state')
    return rejected


def audit(folder):
    samples = {}
    for digest,_,_ in DEV[2:]:
        data = (folder/digest).read_bytes()
        need(sha256(data).hexdigest()==digest,'input hash')
        samples[digest] = mode_evidence(data)
        need(samples[digest]['mode_equal'],'unexpected R21 mode payload')
    from tools.audit66 import example,checked
    examples = Path(__file__).resolve().parents[1]/'examples/native'
    earlier = {k:mode_evidence((examples/(k+'.CATPart')).read_bytes()) for k in ('K5_7','K5_9')}
    earlier['K5_10'] = mode_evidence(checked(example('Pocket'),k19.Identity(1797811200,19001))[0])
    base = k19.build('base')
    slots = [[i,*row] for i,row in sorted(k19.height_fields(base).items())]
    cases = {}
    for name,args in k19.CASES.items():
        raw = k19.build(name)
        h = 30 if name=='base' else 30.35
        new = k19.edit_height(raw,h)
        need(raw==k19.edit_height(raw,args[0])==k19.edit_height(new,args[0]),'inverse edit')
        before,after = map(read_regions,(raw,new))
        changed = [i for i in before if before[i].payload!=after[i].payload]
        need(changed==[16,20,36],'height regions')
        cases[name] = dict(old_mm=args[0],new_mm=h,sha256=sha256(new).hexdigest(),
                           changed_bytes=sum(x!=y for x,y in zip(raw,new,strict=True)),
                           no_op_and_inverse=True)
    return dict(reference_modes=samples,legacy=earlier,k19=mode_evidence(base),
                cases=cases,controls=controls(base),mixed_states=revisions(base,k19.edit_height(base,30)),
                height_columns=['start','end','rule','region','EA_or_CGM_tag'],fields=slots)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
