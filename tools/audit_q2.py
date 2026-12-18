"""Development comparison and independent solid construction from decoded faces."""
import csv
from collections import Counter, defaultdict
from pathlib import Path
from math import isclose
import tempfile
import json
import sys
from audit_scope import ROOT, dictionary, read_streams
from catpart.version import detect_version
from catpart.cli import build_inspect_report
from catpart.rewrite import walk_catalog,plan_rewrite,rewrite_file
from catpart.fitness.invariants import check_invariants
from catre.cgm_check import face_cycles,objects,check_solid
from catre.cgm_pad import pad_journal,Block
from catre.q2 import verify_q2
from catre.scope import read_graph,need


def public_refs():
    from verify_links import cases
    from hashlib import sha256
    with (ROOT/'state/h020.csv').open() as f:
        allowed={row['sha'] for row in csv.DictReader(f)}
    data={d:b for d,b in cases() if d in allowed}
    for path in (ROOT/'work/h019').glob('*.CATPart'):
        if path.stem in allowed:
            buf=path.read_bytes()
            need(sha256(buf).hexdigest()==path.stem,'wrong development digest')
            data[path.stem]=buf
    need(data.keys()==allowed and len(data)==37,'missing R21 sample')
    return data


def transfer():
    from verify_construct import OTHER, BASE, STALE
    refs=public_refs()
    counts=defaultdict(Counter)
    skipped={}
    comparison={}
    for d,b in sorted(refs.items()):
        try:
            m=read_streams(b)
            names=dictionary(m['CATPrtCont'][0])
            scopes,cells,_=read_graph(m['CATMFBRP'][0])
            cgm=m['CGMGeom'][0]
            book=objects(cgm)
        except ValueError as exc:
            skipped[d]=str(exc)
            continue
        if d in (BASE,STALE,OTHER):
            block=Block(120,70,12) if d==OTHER else Block(180,100,25)
            raw=pad_journal(block).encode()
            actual=cgm[74:7465]
            mismatch=[74+i for i,(a,x) in enumerate(zip(raw,actual,strict=True)) if a!=x]
            comparison[d]=dict(geometry_mm=list(vars(block).values()),different=mismatch,
                               cgm_range=[74,7465],faces=len(check_solid(cgm,354)))
        for key,scope in scopes.items():
            kind=names.get(scope.feature,'?')
            for n in scope.nodes:
                cell=cells[n]
                if cell.owner!=key or cell.details[-9:-5]!=b'\1\0\4\0':
                    continue
                tag=int.from_bytes(cell.details[-5:-1],'little')
                if tag not in book or book[tag][0]!=0x5f:
                    continue
                totals=counts[kind]
                totals['located']+=1
                try:
                    loops=face_cycles(book,tag)
                except ValueError as exc:
                    totals['reject: '+str(exc)]+=1
                    continue
                totals['closed']+=1
                totals['occurrences']+=sum(len(loop) for _,loop in loops)
    return dict(skipped=skipped,first_pad=comparison,classes=counts)


def occt(polygons,step=None):
    import cadquery as cq
    faces=[cq.Face.makeFromWires(cq.Wire.makePolygon(p,close=True)) for p in polygons]
    solid=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
    need(solid.isValid() and len(solid.Solids())==1,'OCCT shape')
    def info(shape):
        bb=shape.BoundingBox()
        return dict(vertices=len(shape.Vertices()),edges=len(shape.Edges()),
                    faces=len(shape.Faces()),volume_mm3=shape.Volume(),
                    area_mm2=shape.Area(),box_mm=[bb.xlen,bb.ylen,bb.zlen])
    result=info(solid)
    if step is not None:
        need(not step.exists(),'refusing to overwrite STEP')
        cq.exporters.export(solid,str(step))
        loaded=cq.importers.importStep(str(step)).val()
        need(loaded.isValid() and len(loaded.Solids())==1,'invalid STEP')
        result['step_readback']=info(loaded)
    return result


def audit(path,step=None):
    buf=path.read_bytes()
    checks=verify_q2(buf)
    upstream=build_inspect_report(path)
    entries,complete=walk_catalog(buf[int.from_bytes(buf[8:12],'big'):],resync=False)
    need(not check_invariants(upstream) and complete and len(entries)==36+3*int(checks['display_cache']),'catalog')
    need(upstream['kind']=='part' and not plan_rewrite(buf).gaps,'reader')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/path.name
        rewrite_file(path,tmp)
        need(tmp.read_bytes()==buf,'reader roundtrip')
    checks.update(detected_version=detect_version(buf),roundtrip=True)
    physical=checks.pop('polygons')
    occ=occt(physical,step)
    w,d,h=checks['geometry_check']['stored_mm']
    for info in (occ,occ.get('step_readback',occ)):
        need([info[k] for k in ('vertices','edges','faces')]==[8,12,6],'polyhedron counts')
        need(isclose(info['volume_mm3'],w*d*h) and isclose(info['area_mm2'],2*(w*d+w*h+d*h)),
             'mass properties')
        need(all(isclose(x,y) for x,y in zip(info['box_mm'],(w,d,h))),'dimensions')
    checks['occt']=occ
    return checks


if __name__=='__main__':
    args=list(map(Path,sys.argv[1:]))
    print(json.dumps(audit(*args) if args else transfer(),indent=2,sort_keys=True))
