"""Research only. No interactive viewer, no output files for manual tests."""
from dataclasses import replace
from math import pi,isclose
from pathlib import Path
from struct import pack
from hashlib import sha256
import tempfile,json,shutil
from catre.fillet import Round,verify,project,make,inspect,journal,graph,modes,pack_result,with_display
from catre.fillet_spec import CORNERS
from catre.construct import Block
from catre.product import Identity
from catre.check_document import read_regions
from catre.scope import need
from radial_edges import inspect as inspect_edges
from audit_fillet import stored
from audit_next import delta
from reader_check import screen


def experiment(part,uid,*,straight=False,arc=False):
    """Change two bounded families after constructing a journal, before serialization."""
    entries=project(uid,'K8.CATPart',part,make=make,check=inspect,product_id=uid.line_id+144)
    j=journal(part)
    h,r=part.base.height,part.radius
    a,b=part.index*pi*r/2,(part.index+1)*pi*r/2
    for i,rec in enumerate(j.items):
        name=rec.name
        if straight and name.startswith('upright') and any(v.endswith('wall4') for v in rec.refs):
            mapping=pack('<BH10d',10,3,0.,h,.001,-h/2,h/2,1.,h/2,0.,h,.001)
            j.items[i]=replace(rec,kind=37,data=mapping)
        if straight and name in ('post4','post'+str(part.sides[0])):
            j.items[i]=replace(rec,data=b'\x29')
        if arc and name in ('bpair4','tpair4'):
            tol=r*2**-50
            mapping=pack('<BH10d',10,3,a,b,tol,a,b,1.,0.,a,b,tol)
            j.items[i]=replace(rec,kind=35,data=mapping)
        if arc and name in ('bfrom4','bto4','tfrom4','tto4'):
            j.items[i]=replace(rec,refs=(rec.refs[0],)*2)
    raw=pack_result(uid,entries,j,graph_builder=lambda c,s,a:graph(c,s,a,j,part),mode_builder=modes)
    return with_display(raw,variant='curved')


def strict(edges,part):
    need(len(edges)==4 and sum(e['role']=='arc' for e in edges)==2,'edge set')
    h=part.base.height
    for e in edges:
        need(all(e['checks'].values()),'inconsistent carrier or flag')
        need(e['ascending'] and e['prefix']=='0a0300','trial orientation')
        need(all(z['residual'] is not None and z['residual']<1e-8 and z['codes']==[1,1]
                 for z in e['ends']),'incidences')
        v=e['values']
        a=part.index*pi*part.radius/2 if e['role']=='arc' else 0
        b=(part.index+1)*pi*part.radius/2 if e['role']=='arc' else h
        offset=0 if e['role']=='arc' else h/2
        need(all(isclose(x,y,abs_tol=1.e-9) for x,y in zip(
            (v[0],v[1],v[3],v[4],v[5],v[6],v[7],v[8],e['ends'][0]['params'][0],e['ends'][1]['params'][0]),
            (a,b,a-offset,b-offset,1,offset,a,b,a,b),strict=True)),'trial interval')


def run():
    import cadquery as cq
    exe=shutil.which('cadmpeg')
    results=[]
    for i,corner in enumerate(CORNERS):
        for j,r in enumerate((5,10,19.5)):
            part=Round(Block(140,80,16),corner,r)
            uid=Identity(1797669600+3*i+j,39600+3*i+j)
            sx,sy=[1 if k=='+' else -1 for k in corner[::2]]
            ref=cq.Workplane('XY').box(140,80,16,centered=(True,True,False)).edges('|Z')
            edge,=[e for e in ref.vals() if e.Center().x*sx>0 and e.Center().y*sy>0]
            solid=ref.newObject([edge]).fillet(r).val()
            need(solid.isValid() and len(solid.Faces())==7,'reference')
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'trial.CATPart'
                step=path.with_suffix('.step')
                cq.exporters.export(solid,str(step))
                for straight,arc in [(False,False),(True,False),(False,True),(True,True)]:
                    raw=experiment(part,uid,straight=straight,arc=arc)
                    verify(raw)
                    regs=read_regions(raw)
                    if not (straight or arc):baseline=regs
                    changes=[k for k in regs if baseline[k].payload!=regs[k].payload]
                    need(not set(changes)-{20},'changes outside CGM')
                    cgm=regs[20].payload
                    info=inspect_edges(cgm)
                    try:strict(info,part)
                    except ValueError:ok=False
                    else:ok=True
                    need(ok==(straight and arc),'negative control')
                    diff=delta(stored(cgm,regs[23].payload),solid)
                    need(diff<1e-6,'local Boolean difference')
                    path.write_bytes(raw)
                    check=screen(path,exe,reference=step)
                    results.append(dict(corner=corner,radius=r,straight=straight,arc=arc,
                      matches_rules=ok,changed=changes,local_difference=diff,edges=info,
                      sha256=sha256(raw).hexdigest(),reader=check))
    return results

if __name__=='__main__':print(json.dumps(run(),indent=2,allow_nan=False))
