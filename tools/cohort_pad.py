"""H-006, Offline selection only. First 25 per repo in SHA order, dev parts under 2 MB."""
from cohort import rows, UP, ROOT
from collections import Counter
import re

def select():
    used={r['sha'] for f in ('state/candidates.csv','state/h003.csv') for r in rows(ROOT/f)}
    d={r['sha16']:r for r in rows(UP/'docs/evidence/data/parameter-gap-per-part.csv') if r['split']=='dev'}
    counts=Counter()
    for r in sorted(rows(UP/'manifests/corpus-manifest.csv'),key=lambda x:x['sha256']):
        if r['split']!='dev' or r['kind']!='part' or r['sha256'] in used: continue
        terms=d.get(r['sha256'][:16],{}).get('feature_types','')
        if ('Pad:' in terms and int(r['size_bytes'])<2000000
                and re.match('V5R(1[89]|[23][0-9])',r['detected_version'])
                and counts[r['repo']]<25):
            counts[r['repo']]+=1
            yield r

if __name__=='__main__':
    jobs=list(select())
    print(len(jobs),Counter(r['repo'] for r in jobs))
