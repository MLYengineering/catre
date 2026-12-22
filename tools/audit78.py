"""K20 file-only offset edits, link substitutions and stale-region comparisons."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.construct import integer,scalar
from catre.foundation import compact
from catre.links import vector
from catre.position import distance
from catre.scope import need
from catre.spec_stream import ref
from tools import k19,k20,regen66,replay63
from tools.mixed55 import Experiment
from tools.solver77 import ordinals

SOURCE = Path(__file__).resolve().parents[1]/'examples/regeneration/k20.json'


def positions(e):
    """Locate the point, section frame and unsigned distance chart by chart."""
    rec = e.run()['records'][-1]
    packet,base = e.value(108)
    prefix = ref(e.w,'DataBloc')+bytes.fromhex('d53de8f407378a81e8e8e7e7e8e8')
    need(packet.count(prefix)==1,'section frame')
    start = base+packet.index(prefix)+len(prefix)
    spans = {}
    for j,d in enumerate(rec['offsets']['dimensions']):
        point = rec['point']['span'][0]+9*j
        frame = start+9*j
        v = rec['point']['xy'][j]
        values = [point,frame,d['span'][0]-1]
        for offset,mm in zip(values,(v,v,abs(v)),strict=True):
            need(e.s.startswith(scalar(mm),offset-e.base),'position packet')
        spans[d['constraint']] = [[p+1,p+9] for p in values]
    return spans


def faults(raw):
    """All substitutions use fixed widths and stay in memory."""
    e = Experiment(raw)

    def locate(i,token):
        row = e.rows[i]
        need(row.data.count(token)==1,'ambiguous control')
        return e.base+row.link_end-1-len(row.data)+row.data.index(token)

    exchange = []
    for key,old,new in [(118,87,86),(120,86,87)]:
        for name in ('elts','blocs'):
            token = ref(e.w,name)+vector(old,88)
            exchange.append((locate(key,token)+1,vector(new,88)))
    order = locate(82,ref(e.w,'bloc_children')+vector(87,88,86))+1
    yield 'axes_and_children',exchange+[(order,vector(86,88,87))]
    yield 'duplicate_axis',exchange[:2]
    yield 'crossed_elements',exchange[:1]
    yield 'wrong_father',[(locate(118,ref(e.w,'father')+compact(82))+1,compact(106))]
    def uid(i):
        return integer(e.nodes[i].ident)
    yield 'other_length_id',[(locate(118,uid(117)),uid(119))]
    yield 'duplicate_solver_id',[(locate(83,uid(120)),uid(118))]
    data,base = e.value(83)
    yield 'wrong_terminal',[(base+data.index(ref(e.w,'Constraints')+uid(120))+1,uid(118))]
    yield 'stale_length',[(e.base+e.nodes[119].payload,pack('<d',34))]
    yield 'stale_frame',[(positions(e)[118][1][0],pack('<d',-30))]
    yield 'repeated_ordinal',[(ordinals(e)[8][2],compact(5))]
    old,new = read_regions(raw)[20],read_regions(k20.build('move'))[20]
    need(len(old.payload)==len(new.payload),'region size change')
    yield 'other_solid',[(old.offset,new.payload)]


def controls():
    sources = {case:k20.build(case) for case in ('equal','move')}
    plans = {case:[dict(kind='Pad',width=180,depth=100,height=25),*k20.check(raw)['features']]
             for case,raw in sources.items()}
    old,new = read_regions(sources['move'])[36],read_regions(k20.build('move_y'))[36]
    need(len(old.payload)==len(new.payload),'display size change')
    trials = [('equal',name,edits) for name,edits in faults(sources['equal'])]
    trials.append(('move','other_display',[(old.offset,new.payload)]))
    results = {}
    for case,name,edits in trials:
        raw,plan = sources[case],plans[case]
        data = bytearray(raw)
        spans = []
        for off,patch in edits:
            end = off+len(patch)
            need(0<=off<end<=len(raw) and raw[off:end]!=patch,'unchanged control')
            data[off:end] = patch
            spans.append([off,end])
        bad = bytes(data)
        record = dict(source=case,spans=spans)
        if name in ('axes_and_children','duplicate_axis'):
            e = Experiment(bad)
            record['magnitudes_match'] = all(distance(e.s,e.rows,e.w,e.nodes,k)['matches']
                                             for k in (118,120))
            need(record['magnitudes_match'],'not an equal-value substitution')
        for path,read in [('reader',k20.check),('graph',lambda b:regen66.verify(b,plan))]:
            try:
                read(bad)
            except ValueError as exc:
                record[path] = str(exc)
            else:
                raise ValueError(f'{path} accepted {name}')
        results[name] = record
    return results


def audit():
    source = json.loads(SOURCE.read_text())
    base = k20.build('base')
    e = Experiment(base)
    spans = positions(e)
    program = replay63.replay(e,e.run()['records'][-1],positioned=True)
    identity = k19.read(base,positioned=True)[2]
    changes = {}
    cases = {}
    for name,(_,_,_,x,y,_) in k20.CASES.items():
        raw = k20.build(name)
        cold,report = regen66.checked(source,identity,dict(column=x,row=y))
        need(cold==raw,'graph differs from named case')
        first = k20.drive(raw,118,45)
        last = k20.drive(first,120,18)
        inverse = k20.drive(k20.drive(last,120,abs(y)),118,abs(x))
        need(inverse==raw,'failed inverse')
        cases[name] = dict(sha256=report['sha256'],xy=[x,y],inverse=True,cold=True)
    for name,key,mm in [('move',118,50),('move_y',120,20)]:
        result = k20.drive(base,key,mm)
        need(result==k20.build(name),'cold build mismatch')
        r,t = map(read_regions,(base,result))
        diff = [i for i in r if r[i].payload!=t[i].payload]
        need(diff==[16,20,36],'unexpected region change')
        repaired = bytearray(result)
        for a,b in spans[key]:
            need(base[a:b]!=result[a:b],'missing changed scalar')
            repaired[a:b] = base[a:b]
        need(read_regions(bytes(repaired))[16].payload==e.s,'unpredicted specification delta')
        changes[name] = dict(constraint=key,mm=mm,regions=diff,point_frame_length=spans[key])
    return dict(release='V5R21SP0HF0',offsets='file, half-open',native='untested',
                position=k20.check(base)['position'],ordinals=ordinals(e),
                replay={k:program[k] for k in ('program_matches','link_matches')},
                cases=cases,changes=changes,controls=controls())


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
