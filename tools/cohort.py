"""H-002, Phase 0. Selection frozen before reading any new binary."""
import csv, subprocess, concurrent.futures, urllib.request, hashlib, re, time
from fetch_manifest import ROOT, UPSTREAM_COMMIT
UP=ROOT/'work/upstream'
CACHE=ROOT/'work/h002'
def rows(p):
    with p.open(encoding='utf-8') as f: return list(csv.DictReader(f))

def cohort():
    if subprocess.check_output(['git','-C',str(UP),'rev-parse','HEAD'],text=True).strip()!=UPSTREAM_COMMIT:
        raise SystemExit('wrong upstream commit')
    used={r['sha'] for r in rows(ROOT/'state/candidates.csv')}
    holes={r['sha16'] for r in rows(UP/'docs/evidence/data/parameter-gap-per-part.csv') if r['split']=='dev' and 'hole' in r['feature_types'].lower()}
    return [r for r in rows(UP/'manifests/corpus-manifest.csv') if r['split']=='dev' and r['kind']=='part' and r['sha256'] not in used and r['sha256'][:16] in holes and re.match(r'V5R(1[89]|[23][0-9])',r['detected_version'])]

def fetch(r):
    path=CACHE/(r['sha256']+'.CATPart')
    for attempt in range(3):
        try:
            if path.exists(): data=path.read_bytes()
            else:
                if not r['source_url'].startswith(('https://raw.githubusercontent.com/','https://media.githubusercontent.com/')): raise ValueError('host')
                with urllib.request.urlopen(r['source_url'],timeout=45) as f: data=f.read(int(r['size_bytes'])+1)
            if hashlib.sha256(data).hexdigest()!=r['sha256']: raise ValueError('hash mismatch')
            if not path.exists(): path.write_bytes(data)
            return True
        except Exception as e:
            err=e
            time.sleep(1+attempt)
    print(r['sha256'][:16],err)
    return False

if __name__=='__main__':
    CACHE.mkdir(parents=True,exist_ok=True)
    jobs=cohort()
    print(len(jobs),'new dev cases',sum(int(r['size_bytes']) for r in jobs),flush=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        n=sum(pool.map(fetch,jobs))
    print(n,'verified')
    if n!=len(jobs): raise SystemExit(1)
