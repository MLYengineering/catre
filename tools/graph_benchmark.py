"""H-005. Offline, pinned 87 files. Separate projected mesh fit from graph mining."""
import csv, hashlib, json
from pathlib import Path
from collections import Counter
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.graph import features
from verify_candidates import radii

def hit(d,ds):
    return any(abs(x-d)<=0.001 for x in ds)

def main():
    with (ROOT/'state/h003.csv').open() as f:
        baseline={r['sha']:r for r in csv.DictReader(f)}
    if len(baseline)!=87: raise ValueError('h003 set changed')
    rows=[]
    report=[]
    for sha,r in baseline.items():
        b=(ROOT/'work/h002'/(sha+'.CATPart')).read_bytes()
        if hashlib.sha256(b).hexdigest()!=sha: raise ValueError('wrong file')
        objects=[x for x in features(b) if x['kind']=='Hole']
        found=[x for x in objects if 'diameter' in x['dimensions']]
        error=''
        try: ds=sorted(2*r for r in radii(b)) if found else []
        except Exception as e:
            error=type(e).__name__
            ds=[]
        vals=[x['dimensions']['diameter']['value'] for x in found]
        report.append(dict(sha=sha,release=r['release'],repo=r['repo'],holes=len(objects),diameters=len(vals),
                           matches=sum(hit(v,ds) for v in vals),old=r['value'],old_match=r['match'],
                           agrees=int(any(abs(v-float(r['value']))<=.001 for v in vals)) if r['value'] and vals else '',
                           error=error))
        for x in found:
            d=x['dimensions']['diameter']
            v=d['value']
            rows.append(dict(sha=sha,table=x['table'],record=x['record'],feature_id=x['id'],dimension_id=d['id'],
                             offset=d['offset'],diameter=v,nearest=min(ds,key=lambda y:abs(v-y),default=''),
                             match=int(hit(v,ds)),shifted=int(hit(v*1.01,ds)),ds=ds))
    cross=[hit(y['diameter'],x['ds']) for x in rows for y in rows if x['sha']!=y['sha']]
    for x in rows: del x['ds']
    stats=dict(files=len(report),recognized_holes=sum(r['holes'] for r in report),diameters=len(rows),
               distinct_sites=len({(x['sha'],x['offset']) for x in rows}),matches=sum(x['match'] for x in rows),
               shifted=sum(x['shifted'] for x in rows),cross_pairs=len(cross),cross_hits=sum(cross),
               with_diameter=sum(bool(r['diameters']) for r in report),with_match=sum(bool(r['matches']) for r in report),
               mesh_errors=sum(bool(r['error']) for r in report),overlap=sum(r['agrees']!='' for r in report),
               shared_value=sum(r['agrees']==1 for r in report),lost_matches=sum(r['old_match']=='1' and not r['matches'] for r in report))
    for k,data in [('files',report),('dimensions',rows)]:
        with (ROOT/f'state/h005_{k}.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
    print(stats)
    (ROOT/'state/h005.json').write_text(json.dumps(stats,indent=2)+'\n')

if __name__=='__main__':main()
