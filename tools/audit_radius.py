"""Measure public R21 radius vs circle scalar. Compare generated central pockets with OCCT."""
from collections import Counter
import json,shutil,sys,struct,math
from pathlib import Path
from catre.radius import parse_radius,TYPE44
from catre.spec_stream import ref
from catre.sections import compact_at
from catre.graph import word
from catre.lineage import records
from catre.k1 import create_k1
from catre.check_document import read_regions
from k59 import build,Identity,Plate,Block,with_display,need
from audit_q2 import public_refs,read_streams,check_invariants,build_inspect_report,rewrite_file
from reader_check import screen
from reader_lab import local


def survey():
    data={}
    c=Counter()
    for digest,buf in sorted(public_refs().items()):
        c['documents']+=1
        try:
            p=read_streams(buf)['CATPrtCont'][0]
            rs,w=records(p)
        except (ValueError,KeyError,IndexError,struct.error):continue
        c['readable']+=1
        if 'ftype' not in w:continue
        marker=ref(w,'ftype')+TYPE44[:34]
        for i,r in rs.items():
            if r.kind!='ConstraintDYS' or marker not in r.data:continue
            c['type44']+=1
            try:
                item=parse_radius(p,rs,w,i)
                c['resolved']+=1
                c['match' if item['matches'] else 'different']+=1
                c[str(item['numeric_code'])]+=1
                g=rs[item['circle']]
                target=None
                if g.data:
                    key,j=word(g.data,0,w)
                    if key=='Center':target=rs[compact_at(g.data,j)[0]].kind
                item['direct_center']=target
                if target=='2DAxis_Origin':
                    c['origin']+=1
                    if item['center']==[0,0]:c['zero']+=1
            except (KeyError,IndexError,ValueError,struct.error) as exc:
                item=dict(serial=i,link=[r.link,r.link_end],reason=str(exc))
                c['open '+str(exc)]+=1
            data.setdefault(digest,[]).append(item)
    return dict(counts=c,files=data)


def run(folder):
    import cadquery as cq
    folder.mkdir(exist_ok=False)
    exe=shutil.which('cadmpeg')
    results=[]
    for i,(r,z) in enumerate([(15,10),(18,10),(15,12),(15,16),(18,16),(5,0.5),(9.25,8.75),
                               (30,15.75),(35,16),(12.125,7.625)]):
        uid=Identity(1797670000+i,39700+i)
        raw,meta=build(r,z,uid)
        need(raw==build(r,z,uid)[0],'stability')
        ctrl=with_display(create_k1(Plate(Block(140,80,16),r,z),uid),variant='curved')
        new,prev=read_regions(raw),read_regions(ctrl)
        diff=[k for k in new if new[k].payload!=prev[k].payload]
        need(diff==[16,39],'unexpected change')
        p=new[16].payload
        rs,w=records(p)
        info=parse_radius(p,rs,w,77)
        need(info['radius']==r and info['matches'],'specified radius')
        path=folder/('K5_9.CATPart' if i==0 else f'radius{i}.CATPart')
        path.write_bytes(raw)
        need(not check_invariants(build_inspect_report(path)),'container')
        other=folder/'rewrite.CATPart'
        rewrite_file(path,other)
        need(other.read_bytes()==raw,'roundtrip')
        other.unlink()
        box=cq.Workplane('XY').rect(140,80).extrude(16)
        ref=box.cut(cq.Workplane('XY').circle(r).extrude(z)).val()
        step=path.with_suffix('.step')
        cq.exporters.export(ref,str(step))
        result=screen(path,exe,local,step)
        vol=140*80*16-math.pi*r*r*z
        need(result['geometry']=='one_valid_step_solid' and result['reference']['match'] and
             not result['local']['flags'] and abs(result['occt']['volume_mm3']-vol)<1.e-5,'geometry')
        results.append(dict(metadata=meta,radius=info,changed=diff,analytic_volume=vol,reader=result))
    return results

if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1])) if len(sys.argv)>1 else survey(),
                                         indent=2,allow_nan=False))
