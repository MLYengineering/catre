"""K13 evidence. Keep every inconsistent control in memory."""
import json
from math import pi, sin
from struct import pack

from catre.check_document import read_regions
from catre.scope import need, read_graph
from tools.k13 import build, CASES, check, Experiment, create, STOCK, Identity


def controls(raw):
    e = Experiment(raw)
    regions = read_regions(raw)
    _,cells,_ = read_graph(regions[23].payload)

    def substitute(offset,data):
        need(0<=offset<=len(raw)-len(data) and raw[offset:offset+len(data)]!=data,
             'ineffective mutation')
        return offset,raw[:offset]+data+raw[offset+len(data):]

    def edge(i,old,new):
        r = e.rows[i]
        start = e.base+r.link_end-1-len(r.data)
        need(raw[start:start+len(r.data)]==r.data and r.data.count(old)==1,'ambiguous control')
        return substitute(start+r.data.index(old),new)

    yield 'active_depth',substitute(e.base+e.nodes[68].payload,pack('<d',11))
    yield 'diameter',substitute(e.base+e.nodes[72].payload,pack('<d',16))
    yield 'dimension_target',edge(89,b'\xc5',b'\xc9')
    yield 'solver_id',edge(54,pack('<I',e.nodes[56].ident),pack('<I',e.nodes[57].ident))
    yield 'section_ownership',substitute(e.base+e.rows[77].link+9,b'\x9a')
    yield 'wall_ancestor',substitute(regions[23].offset+cells[107].offset+16,pack('<I',101))
    yield 'result_marker',substitute(check(raw)['relationships'][1]['result']['offset'],b'\xc8')
    # A full replacement of the consistent display alone is still stale here.
    alt = read_regions(create(STOCK,CASES['deeper'],Identity(1797811200,13001)))
    for k,label in [(16,'stale_result'),(20,'stale_spec'),(36,'stale_display')]:
        need(len(regions[k].payload)==len(alt[k].payload),'unexpected layout change')
        yield label,substitute(regions[k].offset,alt[k].payload)


def reject(raw):
    results = {}
    for key,(offset,b) in controls(raw):
        try:
            check(b)
        except (ValueError, KeyError) as err:
            delta = [i for i,(x,y) in enumerate(zip(raw,b,strict=True)) if x!=y]
            results[key] = dict(start=offset,changed=len(delta),span=[min(delta),max(delta)+1],
                                reason=str(err))
        else:
            raise ValueError('accepted '+key)
    return results


def audit():
    from catpart.diff.version_diff import diff_versions
    base = build('base')
    reports = {}
    for name,bore in CASES.items():
        raw = build(name)
        report = check(raw)
        need(report['bore_mm']==vars(bore),'case mismatch')
        other = base if name!='base' else build('deeper')
        d = diff_versions(other,raw).to_dict()
        geo = d['geometry']
        need(geo['status']=='ok','mesh unavailable')
        mesh = geo['mesh_b']
        predicted = 140*80*16-24*(bore.diameter/2)**2*sin(pi/24)*bore.depth
        need(mesh['face_group_count']==9 and mesh['bbox_min']==[-70,-40,0] and
             mesh['bbox_max']==[70,40,16] and abs(mesh['volume']-predicted)<.01,
             'independent mesh disagreement')
        report['comparison'] = dict(from_case='deeper' if name=='base' else 'base',
             mesh=mesh,polygon_mm3=predicted,parameters=d['parameters'],
             delta_mm3=geo['volume_delta'],changed_groups=geo['face_groups_changed'])
        reports[name] = report
    return dict(schema='catre-k13-v1', release='V5R21',
                reader='catpart-parser@d975746e790d25feed9e0442ff8ce6439ab4584a',
                cases=reports,controls=reject(base),native_observations=[])


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
