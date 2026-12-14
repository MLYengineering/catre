"""Phase 0. Targeted sample, dev only. Run after checkout of the pinned parser."""
import csv, hashlib, concurrent.futures, urllib.request
from pathlib import Path
from fetch_manifest import ROOT, UPSTREAM_COMMIT
import subprocess

def main():
    up = ROOT/'work/upstream'
    if subprocess.check_output(['git','-C',str(up),'rev-parse','HEAD'],text=True).strip()!=UPSTREAM_COMMIT:
        raise SystemExit("Incorrect parser revision")
    def rows(path):
        with (up/path).open() as f:
            yield from csv.DictReader(f)
    refs={r['sha12']:r for r in rows('docs/evidence/data/dyn-811-stale-parameter-edit-raw.csv') if r['variant']=='double'}
    dev=[r for r in rows('manifests/corpus-manifest.csv') if r['split']=='dev' and r['kind']=='part']
    jobs=[r for r in dev if r["detected_version"].startswith(("V5R19","V5R20","V5R21")) and int(r["size_bytes"])<2000000 and r["sha256"][:2]>"12"][:40]
    def fetch(r):
        sha=r['sha256']
        dest=ROOT/'work/extra'/(sha+'.CATPart')
        dest.parent.mkdir(parents=True,exist_ok=True)
        for _ in range(3):
            try:
                data=dest.read_bytes() if dest.exists() else urllib.request.urlopen(r['source_url'],timeout=35).read()
                if hashlib.sha256(data).hexdigest()!=sha: raise ValueError('hash mismatch')
                if not dest.exists(): dest.write_bytes(data)
                return True
            except Exception as e: err=e
        print(sha[:12],err)
        return False
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        n=sum(pool.map(fetch,jobs))
    print(n,'/40 verified')
    if n!=40: raise SystemExit(1)
if __name__=='__main__': main()
