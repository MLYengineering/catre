"""Standalone three-pair CATIA trial. Phase 0 with --download or fully offline from work/extra."""
import argparse,csv,hashlib,sys,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.indexed import scan,patch_copy

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--download',action='store_true')
    cli.add_argument('--output',type=Path,default=ROOT/'oracle/holes')
    a=cli.parse_args()
    with (ROOT/'state/candidates.csv').open() as f:
        rows=[r for r in csv.DictReader(f) if r['name']=='Hole_Diameter']
    if len(rows)!=3: raise ValueError('expected three cases')
    a.output.mkdir(parents=True,exist_ok=False)
    for r in rows:
        path=ROOT/'work/extra'/(r['sha']+'.CATPart')
        if a.download and not path.exists():
            if not r['source'].startswith(('https://raw.githubusercontent.com/','https://media.githubusercontent.com/')): raise ValueError('source')
            data=urllib.request.urlopen(r['source'],timeout=60).read()
        else: data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=r['sha']: raise ValueError('source hash')
        idx=r['sha'][:12]
        orig=a.output/(idx+'_original.CATPart')
        edit=a.output/(idx+'_edit.CATPart')
        orig.write_bytes(data)
        offset=int(r['offset'])
        if not any(x.name==r['name'] and x.offset==offset for x in scan(data)): raise ValueError('slot')
        patch_copy(orig,edit,offset,float(r['old']),float(r['new']))
        r['edit_sha256']=hashlib.sha256(edit.read_bytes()).hexdigest()
        r['id']=idx
        for k in ['original_ok','edit_opens','warnings','update_ok','parameter_mm','measured_diameter_mm','reopened_diameter_mm','notes']:r[k]=''
    with (a.output/'CATIA.csv').open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print('3 trial pairs:',a.output)
if __name__=='__main__':main()
