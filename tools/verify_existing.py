"""Exploratory check on exactly the existing 147 dev inputs. Does not fetch anything."""
import sys,csv,hashlib
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.graph import features

def load(path):
    with (ROOT/path).open() as f: return list(csv.DictReader(f))

def main():
    allowed={r['sha'] for path in ('state/candidates.csv','state/h003.csv') for r in load(path)}
    boxes={r['sha16']:r for r in load('work/upstream/docs/evidence/data/spec-tree-oracle-files.csv')}
    data=[]
    for sha in sorted(allowed):
        paths=[ROOT/p/(sha+'.CATPart') for p in ('work/h002','work/extra','corpus/dev/sample20')]
        b=next(p for p in paths if p.exists()).read_bytes()
        if hashlib.sha256(b).hexdigest()!=sha: raise ValueError(sha)
        r=boxes.get(sha[:16])
        for obj in features(b):
            if obj['kind'] not in ('Pad','Pocket'):continue
            val=next(iter(obj['dimensions'].values()),None)
            rec=dict(sha=sha,kind=obj['kind'],record=obj['record'],offset='',value='',extent_hit='',shifted_hit='')
            if val:
                rec.update(offset=val['offset'],value=val['value'])
                if r and r['dx']:
                    ds=[float(r[k]) for k in ('dx','dy','dz')]
                    def match(v):return int(any(abs(abs(v)-d)<=.001 for d in ds))
                    rec.update(extent_hit=match(val['value']),shifted_hit=match(val['value']*1.01))
            data.append(rec)
    with (ROOT/'state/exploratory.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
    print(len(allowed),Counter((r['kind'],r['value']!='',r['extent_hit'],r['shifted_hit']) for r in data))
if __name__=='__main__':main()
