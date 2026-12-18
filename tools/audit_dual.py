"""H-044 K5.7. Rebuild both sketches, independently vary four in-plane dimensions."""
from k57 import build,Identity,Path,json,need
from audit_k5 import audit
from audit_sketch_plane import examine
from catre.check_document import read_regions
from solve_centering import system,eliminate,resize
from reader_check import screen
from reader_lab import local
from shutil import which
import sys


def run(folder):
    folder.mkdir(exist_ok=False)
    exe=which('cadmpeg')
    results=[]
    for i,params in enumerate([(140,80,16,60,30,10),(160,80,16,60,30,10),(140,100,16,60,30,10),
         (140,80,20,60,30,10),(140,80,16,70,30,10),(140,80,16,60,36,10),(140,80,16,60,30,12),
         (140,80,16,60,30,16),(160,100,20,70,36,12),(90.5,50.25,8,50.5,12.25,8)]):
        base,cut=params[:3],params[3:]
        uid=Identity(1797668400+i,38511+i)
        raw,meta=build(base,cut,uid)
        need(raw==build(base,cut,uid)[0],'non deterministic')
        path=folder/('K5_7.CATPart' if i==0 else f'dual{i}.CATPart')
        path.write_bytes(raw)
        p=read_regions(raw)[16].payload
        info=examine(raw)
        need(all(v['matched'] for v in info['sketches'].values()),'planes')
        ranks=[]
        for sk,block in [(15,base),(55,cut)]:
            eq,dims,coords=system(p,sk)
            rank,sol=eliminate(eq.values())
            need(rank==8 and sol==coords==resize(eq,dims,*block[:2]),'equations')
            ranks.append(rank)
        step=path.with_suffix('.step')
        own=audit(path,step)
        cross=screen(path,exe,local,step)
        need(cross['geometry']=='one_valid_step_solid' and cross['reference']['match'] and
             not cross['local']['flags'] and cross['local']['rectangle_test']['consistent'],'solid')
        results.append(dict(metadata=meta,ranks=ranks,info=info,own=own,cross=cross))
    return results

if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])),indent=2,allow_nan=False))
