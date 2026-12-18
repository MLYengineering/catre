"""R21 development observations, offsets relative to the named streams."""
import json
from collections import Counter
from audit_q2 import public_refs,read_streams
from catre.lineage import history
from catre.scope import allocations
from catre.cgm_check import counted,objects

def survey():
    report={}
    totals=Counter()
    for digest,raw in sorted(public_refs().items()):
        entry=report[digest]={}
        try:
            st=read_streams(raw)
            steps,_=history(st['CATPrtCont'][0],st['CATMFBRP'][0])
        except (ValueError,KeyError) as err:
            entry['skip']=str(err)
            continue
        totals['readable']+=1
        producer={s.result:s for s in steps}
        pairs=entry['pairs']=[]
        for step in steps:
            prev=producer.get(step.prior)
            if step.kind=='Pocket' and prev and prev.kind=='Pocket':
                pairs.append([prev.summary(),step.summary()])
                totals['pairs']+=1
                totals['confirmed_successor']+=int(step.scope_ok and step.serial_ok)
                totals['confirmed_both']+=int(all(s.serial_ok and s.scope_ok for s in (step,prev)))
        totals['with_pair']+=int(bool(pairs))
        try:
            cgm=st['CGMGeom'][0]
            book=objects(cgm)
        except (KeyError,ValueError) as err:
            entry['cgm_error']=str(err)
            continue
        totals['cgm_readable']+=1
        examples=entry['cgm']=[]
        for f in allocations(cgm):
            if f.kind not in (95,97):continue
            try:
                refs,control=counted(f.tag,book[f.tag][1])
            except (ValueError,IndexError):
                continue
            if f.kind==95 and len(refs)==4 and all(book.get(k,[None])[0]==98 for k in refs[1:]):
                category='face_3loops'
                ok=control==bytes.fromhex('0100')
            elif f.kind==97 and 10<=len(refs)<=12 and all(book.get(k,[None])[0]==95 for k in refs):
                category='shell_'+str(len(refs))
                ok=len(control)==4 and control[2:]==b'\xff\xff' and int.from_bytes(control[:2],'little')>>(4+len(refs))==0
            else:continue
            examples.append([category,f.start,f.end,control.hex()])
            totals[category]+=1
            totals[category+'_match']+=int(ok)
    return dict(files=len(report),counts=totals,details=report)

if __name__=='__main__':print(json.dumps(survey(),indent=2))
