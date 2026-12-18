"""Read-only development audit of split CATIA streams, generic names and CGM."""
import csv
import hashlib
import json
from pathlib import Path
import re
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catpart.containers import parse_container_table
from catpart.version import detect_version
from catre.graph import tables
from catre.sections import section
from catre.scope import allocations,first_pad,named_stream,read_graph
from catre.spec_stream import parse
from catre.r21_trial import dimensions

NAMES=('CATPrtCont','CATMFBRP','CGMGeom')


def read_streams(b):
    out={}
    for c in parse_container_table(b):
        if c.name in NAMES:
            if c.name in out:
                raise ValueError('duplicate container')
            out[c.name]=named_stream(b,bytes.fromhex(c.guid))
    return out


def dictionary(p):
    for lo,stop,words in tables(p):
        for m in re.finditer(rb'\x7c\x04....\x7c\x05',p[lo:stop],re.S):
            try:
                rows,_=section(p,m.start()+lo,stop,words)
            except (ValueError,IndexError):
                continue
            result={r.serial:r.kind for r in rows}
            if len(result)==len(rows):
                return result
    raise ValueError('specification not mapped')


def probe(b):
    result=dict(sha=hashlib.sha256(b).hexdigest(),version=detect_version(b),
                catia_tested=False)
    m=read_streams(b)
    result['missing']=[k for k in NAMES if k not in m]
    if 'CATPrtCont' not in m:
        return result
    p=m['CATPrtCont'][0]
    target=dimensions(p,parse(p))
    result['spec_mm']=[target.width,target.depth,target.height]
    if result['missing']:
        return result
    report=first_pad(m['CGMGeom'][0],m['CATMFBRP'][0],dictionary(p))
    result.update(report)
    result['same_dimensions']=result['spec_mm']==result['stored_mm']
    return result


def census():
    from verify_links import cases
    from verify_construct import BASE, OTHER, STALE
    refs={d:b for d,b in cases() if (detect_version(b) or '').startswith('V5R21')}
    with (ROOT/'work/upstream/manifests/corpus-manifest.csv').open() as f:
        dev={r['sha256']:r for r in csv.DictReader(f) if r['split']=='dev' and r['kind']=='part'}
    rows=[]
    for p in (ROOT/'work/h019').glob('*.CATPart'):
        if p.stem not in dev:
            raise ValueError('unexpected sample')
        b=p.read_bytes()
        if hashlib.sha256(b).hexdigest()!=p.stem:
            raise ValueError('sample digest')
        refs[p.stem]=b
    if len(refs)!=37 or not refs.keys()<=dev.keys():
        raise ValueError('requires the 37 development references')
    audits={}
    for d,b in sorted(refs.items()):
        row=dict(sha=d,version=detect_version(b),scope_start='',scope_bytes='',
                 cgm_spans='',cgm_size='',cgm_length_ok='',graph_end='',scopes='',
                 cells='',features_matched='',graph_failure='',cgm_prefix_end='',
                 body_matches='',vertices='',edges='',faces='',cgm_failure='')
        rows.append(row)
        try:
            m=read_streams(b)
            g,regions=m['CATMFBRP']
            c,spans=m['CGMGeom']
            p=m['CATPrtCont'][0]
            row.update(scope_start=regions[0][0],scope_bytes=len(g),cgm_spans=len(spans),
                       cgm_size=len(c),cgm_length_ok=int(c[0]==1 and
                       int.from_bytes(c[1:5],'little')+5==len(c)))
            ss,cc,pos=read_graph(g)
            kinds=dictionary(p)
            row.update(graph_end=pos,scopes=len(ss),cells=len(cc),
                       features_matched=sum(s.feature in kinds for s in ss.values()))
        except ValueError as exc:
            row['graph_failure']=str(exc)
            continue
        try:
            frames=list(allocations(c))
            if not frames:
                raise ValueError('no frames')
            tags={f.tag for f in frames if f.kind==0x5b}
            by_tag={f.tag:f.kind for f in frames}
            found=[by_tag.get(int.from_bytes(cell.details[-5:-1],"little"))
                   for cell in cc.values() if cell.details[-9:-5]==b"\x01\0\x04\0"]
            row.update(vertices=found.count(0x5d),edges=found.count(0x5e),faces=found.count(0x5f))
            row.update(cgm_prefix_end=frames[-1].end,
                       body_matches=sum(s.body in tags for s in ss.values()))
        except ValueError as exc:
            row['cgm_failure']=str(exc)
        if d in (BASE,OTHER,STALE):
            audits[d]=probe(b)
    with (ROOT/'state/h020.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(audits,indent=2))


if __name__=='__main__':
    if len(sys.argv)==1:
        census()
    else:
        for path in sys.argv[1:]:
            print(json.dumps(probe(Path(path).read_bytes())))
