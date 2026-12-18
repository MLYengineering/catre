"""Development only. Measure ResultOut chains and preserve negative cases."""
from collections import Counter,defaultdict
import json
from audit_q2 import public_refs,read_streams
from catre.lineage import history,ordered,records


def survey():
    report={}
    kinds=defaultdict(Counter)
    totals=Counter()
    for digest,raw in sorted(public_refs().items()):
        result=report[digest]={}
        try:
            streams=read_streams(raw)
            spec=streams['CATPrtCont'][0]
            steps,missing=history(spec,streams['CATMFBRP'][0])
        except (ValueError,KeyError) as err:
            result['skip']=str(err)
            continue
        totals['readable_files']+=1
        result['operations']=[s.summary() for s in steps]
        rows,_=records(spec)
        result['rejected']={i:dict(kind=k,error=e,record=(rows[i].offset,rows[i].end))
                            for i,(k,e) in missing.items()}
        for k,_ in missing.values():
            kinds[k]['candidates']+=1
        for s in steps:
            c=kinds[s.kind]
            c['candidates']+=1
            c['id']+=1
            c['serial']+=int(s.serial_ok)
            c['scope']+=int(s.scope_ok)
            c['joint']+=int(s.scope_ok and s.serial_ok)
        if not steps and not missing:
            continue
        totals['files_with_candidates']+=1
        try:
            ordered_steps=ordered(steps)
            result['linear']=[s.operation for s in ordered_steps]
            if not missing:
                totals['linear_files']+=1
                if all(s.serial_ok and s.scope_ok for s in steps):
                    totals['joint_chain_files']+=1
                    result['joint_chain']=True
                    totals['max_joint_chain']=max(totals['max_joint_chain'],len(steps))
        except ValueError as ex:
            result['linear_error']=str(ex)
    for count in kinds.values():
        totals.update(count)
    return dict(files=len(report),totals=totals,by_feature=kinds,details=report)


if __name__=='__main__':
    print(json.dumps(survey(),indent=2,sort_keys=True))
