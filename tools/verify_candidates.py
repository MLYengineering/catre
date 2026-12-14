"""Offline dev experiment. No held-out inputs. Requires numpy and pinned upstream."""
import csv, sys, hashlib, struct, tempfile, math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import catre
from catre.indexed import scan,patch_copy,DIMS
from catpart.geometry.export import export_mesh_with_faces
import numpy as np

def radii(blob):
    # Independent of the parameter records: fit circles on axis-aligned projections.
    _,vertices,_,groups=export_mesh_with_faces(blob)
    v=np.asarray(vertices)
    for g in groups:
        pts=v[np.unique(g.triangles)]
        if len(pts)<8: continue
        for axis in range(3):
            if np.ptp(pts[:,axis])<0.01: continue
            xy=np.unique(np.delete(pts,axis,axis=1),axis=0)
            if len(xy)<6: continue
            a=np.column_stack((2*xy,np.ones(len(xy))))
            c,_,rank,_=np.linalg.lstsq(a,(xy**2).sum(axis=1),rcond=None)
            d=np.linalg.norm(xy-c[:2],axis=1)
            if rank==3 and np.ptp(d)<0.001 and np.linalg.norm(np.ptp(xy,axis=0))>d.mean():
                yield float(d.mean())

def check(ok):
    if not ok: raise ValueError('verification failed')

def main():
    up=ROOT/'work/upstream'
    with (up/'manifests/corpus-manifest.csv').open() as fh:
        dev={r['sha256']:r for r in csv.DictReader(fh) if r['split']=='dev' and r['kind']=='part'}
    rows=[]
    for group,folder,n in [('sample20','corpus/dev/sample20',20),('extra40','work/extra',40)]:
        files=sorted((ROOT/folder).glob('*.CATPart'))
        check(len(files)==n)
        for f in files:
            b=f.read_bytes()
            check(hashlib.sha256(b).hexdigest()==f.stem)
            r=dev[f.stem]
            cs=scan(b)
            dims=[x for x in cs if x.name in DIMS and x.value>0]
            for x in dims or [None]:
                row=dict(group=group,sha=f.stem,release=r['detected_version'],source=r['source_url'],candidates=len(cs),name='',offset='',name_offset='',table='',ref='',old='',new='',changed_bytes='',mesh_radius='')
                if x:
                    value=x.value*1.01
                    with tempfile.TemporaryDirectory() as td:
                        dest=Path(td)/'test.CATPart'
                        patch_copy(f,dest,x.offset,x.value,value)
                        data=dest.read_bytes()
                        check(data==b[:x.offset]+struct.pack('<d',value)+b[x.offset+8:])
                        catre.write(catre.read(dest),Path(td)/'rt')
                        check((Path(td)/'rt').read_bytes()==data)
                    row.update(name=x.name,offset=x.offset,name_offset=x.name_offset,table=x.table,ref=hex(x.ref),old=x.value,new=value,changed_bytes=sum(a!=z for a,z in zip(b,data)))
                    if x.name=='Hole_Diameter':
                        rr=list(radii(b))
                        row['mesh_radius']=min(rr,key=lambda v:abs(v-x.value/2),default=None)
                        print(f.stem[:8],x.value,row['mesh_radius'])
                rows.append(row)
        print(group, len(files),'files',sum(bool(scan(f.read_bytes())) for f in files),'with candidates')
    with (ROOT/'state/candidates.csv').open('w',newline='') as fh:
        w=csv.DictWriter(fh,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    print(sum(bool(r['name']) for r in rows),'byte verified edits')
if __name__=='__main__':main()
