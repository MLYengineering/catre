"""H-002. Run after cohort.py. The main measurement is locked to the v2 scanner."""
import sys, hashlib, csv, json
from collections import Counter
from cohort import ROOT,CACHE,cohort
sys.path.insert(0,str(ROOT))
from catre.indexed import scan
from verify_candidates import radii
TOL=0.001

def measure(r,scanner):
    b=(CACHE/(r['sha256']+'.CATPart')).read_bytes()
    if hashlib.sha256(b).hexdigest()!=r['sha256']: raise ValueError('bad input')
    cs=[x for x in scanner(b) if x.name=='Hole_Diameter' and x.value>0]
    err=''
    try: ds=sorted(2*rad for rad in radii(b)) if cs else []
    except Exception as e:
        ds=[]
        err=type(e).__name__+': '+str(e)
    for x in cs or [None]:
        d=min(ds,key=lambda y: abs(y-x.value),default=None) if x else None
        yield dict(sha=r['sha256'],repo=r['repo'],release=r['detected_version'],source=r['source_url'],
            offset=x.offset if x else '',name_offset=x.name_offset if x else '',table=x.table if x else '',
            value=x.value if x else '',nearest=d if d is not None else '',match=int(d is not None and abs(d-x.value)<=TOL),
            shifted=int(x is not None and hit(ds,x.value*1.01)),mesh_error=err,ds=ds)

def hit(ds,v): return any(abs(v-d)<=TOL for d in ds)

def run(scanner=scan,label='h002'):
    cases=cohort()
    rows=[item for r in cases for item in measure(r,scanner)]
    slots=[r for r in rows if r['value']!='']
    pairs=[hit(a['ds'],b['value']) for a in slots for b in slots if a['sha']!=b['sha']]
    counts=Counter(r['repo'] for r in cases)
    stats=dict(files=len(cases),by_repo=dict(counts),files_with_candidate=len({r['sha'] for r in slots}),
               slots=len(slots),distinct_values=len({r['value'] for r in slots}),matches=sum(r['match'] for r in slots),
               matched_files=len({r['sha'] for r in slots if r['match']}),shifted_matches=sum(r['shifted'] for r in slots),
               mesh_error_files=len({r['sha'] for r in slots if r['mesh_error']}),cross_pairs=len(pairs),cross_matches=sum(pairs))
    print(stats)
    for r in rows: del r['ds']
    with (ROOT/f'state/{label}.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    (ROOT/f'state/{label}.json').write_text(json.dumps(stats,indent=2)+'\n')

if __name__=='__main__': run()
