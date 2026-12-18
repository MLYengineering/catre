"""Archived R21 radial parts. Change CGR only, keeping document identity fixed."""
import sys,json,tempfile,shutil
from pathlib import Path
from hashlib import sha256
from audit_curved_display import sources,streams,probe
from audit_next import design
from catre.display import reencode
from catre.check_document import read_regions
from catre.lineage import records
from catre.pocket import read_profile
from catre.scope import need
from reader_check import screen
from reader_lab import local
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]


def run():
    import cadquery as cq
    exe=shutil.which('cadmpeg')
    results={}
    archive=dict(sources(ROOT.parent))
    old=json.loads((ROOT/'state/h036.json').read_text())['files']
    with ZipFile(ROOT.parent/'CATIA-R21-K1.2-K6.2-K8.1-Testpaket.zip') as z:
        for name,entry in old.items():
            raw=z.read('CATPart/'+name+'.CATPart')
            need(sha256(raw).hexdigest()==entry['sha256'],'archive drift')
            archive[name]=raw
    for name,raw in archive.items():
        if name.startswith(('K5','K7')):continue
        regs=read_regions(raw)
        p=regs[16].payload
        rs,w=records(p)
        circles=[dict(serial=r.serial,span=[r.offset,r.end],radius_xy=read_profile(p,r))
                 for r in rs.values() if r.kind=='2DCircle']
        curved=reencode(raw,'curved')
        new=read_regions(curved)
        diff=[i for i in regs if regs[i].payload!=new[i].payload]
        need(diff in ([],[36]),'changes beyond graphics')
        code=name if name in ('K8_R10','K8_L') else name.split('_')[0]
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/(name+'.CATPart')
            step=path.with_suffix('.step')
            cq.exporters.export(design(code).reference(),str(step))
            def check(data):
                path.write_bytes(data)
                info=screen(path,exe,local,step)
                need('error' not in info,info.get('error','read'))
                scene,reps,_=streams(data)
                report=probe(scene,reps)
                return dict(sha256=info['sha256'],geometry=info['geometry'],
                    dialect=info['cadmpeg']['dialect'],counts=info['cadmpeg']['counts'],
                    volume=info.get('occt',{}).get('volume_mm3'),reference=info['reference'],
                    flags=info['local']['flags'],graphics=report)
            src=check(raw)
            out=check(curved) if diff else src
            results[name]=dict(circles=circles,changed=diff,original=src,curved=out)
    return results

if __name__=='__main__':print(json.dumps(run(),indent=2,allow_nan=False))
