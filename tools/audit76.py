"""Compare the CLI readers and regeneration checks on the same in-memory controls."""
from hashlib import sha256
import json
from struct import pack

from catre.scope import need,read_graph
from tools import k13,k14,k15,k16,k18,regen66,update57
from tools.mixed55 import Experiment,read_regions


def faults(raw,e,kind):
    r = read_regions(raw)
    op = e.chain[-1].operation
    init = e.fields(op)['EndLimit']
    p = update57.tagged(e,init,'Init')['offset']-5
    yield 'init_self',[(p,pack('<I',e.nodes[e.chain[-1].result].ident))]
    p = e.base+e.nodes[29].payload
    yield 'pad_height',[(p,pack('<d',e.nodes[29].value+1))]
    yield 'wrong_mode',[(r[30].offset+16,pack('<I',25))]
    scopes = read_graph(r[23].payload)[0]
    yield 'visible_pad',[(r[26].offset+16,pack('<I',scopes[54].body))]
    point = e.point(37)
    yield 'pad_corner',[(point['span'][0]+1,pack('<d',point['xy'][0]-1))]
    if kind in ('Blind','Through','Counterbore'):
        p = e.base+e.rows[67].end-3
        yield 'limit_type',[(p,bytes([raw[p]^7]))]
    if kind=='Through':
        p = e.run()['records'][1]['section_points'][0]['span'][0]+1
        yield 'section',[(p,pack('<d',13))]
    if kind in ('Blind','Through'):
        _,cells,_ = read_graph(r[23].payload)
        def slot(i):
            c = cells[i]
            return r[23].offset+c.offset+16+4*len(c.parents)+len(c.details)-5
        a,b = map(slot,(107,109) if kind=='Blind' else (110,111))
        yield 'swap_faces',[(a,raw[b:b+4]),(b,raw[a:a+4])]


def audit():
    results = {}
    for kind,module in [('Blind',k13),('Through',k14),('Counterbore',k15),('Tapped',k16),('Pair',k18)]:
        raw = module.build('base')
        e = Experiment(raw)
        report = module.check(raw)
        w,l,h = report['stock_mm']
        cuts = report['features'] if kind=='Pair' else [dict(kind=kind,**report['bore_mm'])]
        plan = [dict(kind='Pad',width=w,depth=l,height=h),*cuts]
        regen66.verify(raw,plan)
        tests = {}
        for label,patches in faults(raw,e,kind):
            bad = raw
            spans = []
            for pos,patch in patches:
                end = pos+len(patch)
                need(bad[pos:end]!=patch,'unchanged control')
                bad = bad[:pos]+patch+bad[end:]
                spans.append([pos,end])
            need(read_regions(bad)[36].payload==read_regions(raw)[36].payload,'display changed')
            rejected = []
            for check in (module.check,lambda b:regen66.verify(b,plan)):
                try:
                    check(bad)
                except ValueError as exc:
                    rejected.append(str(exc))
                else:
                    rejected.append(None)
            tests[label] = dict(spans=spans,reader=rejected[0],graph=rejected[1])
        results[kind] = dict(sha256=sha256(raw).hexdigest(),tests=tests)
    return results


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
