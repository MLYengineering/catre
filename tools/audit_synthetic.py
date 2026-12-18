"""Offline v9 probe checks. The encoder has no dependency on this reference audit."""
from pathlib import Path
import sys
import re
import csv
import json
from collections import Counter
import struct
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.archive import Entry, pack
from catre.check_document import read_regions, verify
from catre.document import Container, records, tolerances
from catre.graph import tables,uint
from catre.product import Identity,product
from catre.sections import compact_at, section
from verify_links import cases, START
from catpart.containers import parse_container_table
from catpart.cli import build_inspect_report
from catpart.fitness.invariants import check_invariants
from catpart.rewrite import plan_rewrite, rewrite_file, walk_catalog


def reference_audit():
    rows = []
    counts = []
    for digest,b in cases():
        result = dict(sha=digest,exact_archive='',exact_data='',exact_tolerances='',refusal='')
        try:
            items = read_regions(b)
            es = [Entry(r.name,r.parent,r.payload if r.kind==2 else None,r.marker)
                  for r in items.values()]
            copy = pack(es,es[0].name,0,region_stamps={i:r.times for i,r in items.items()})
            result['exact_archive'] = int(copy==b)
            if (es[4].name,es[5].name)==('Indexe','Data'):
                cs = parse_container_table(b)
                idx,dat = records([Container(n.name,n.parent_name,bytes.fromhex(n.guid)) for n in cs])
                result['exact_data'] = int(idx==es[4].payload and dat==es[5].payload)
                result['exact_tolerances'] = int(tolerances(idx,dat)==es[3].payload)
        except (ValueError,KeyError,IndexError,struct.error) as error:
            result['refusal'] = str(error)[:60]
        rows.append(result)
        for lo,h,w in tables(b):
            if '2DLine' not in w:
                continue
            table = START.search(b,lo,h)
            if not table:
                continue
            p = b.rfind(b'|\x0c',lo,table.start())
            start = b.rfind(b'OSMX',lo,p)
            if p<lo+4 or start<lo or uint(b,p-4)!=h-start:
                continue
            try:
                n,k = compact_at(b,p+6)
                end = p+uint(b,p+2)
                if end-k!=n*54:
                    continue
                _,q = compact_at(b,end)
                entries,_ = section(b,q,h,w)
                values = Counter()
                for e in entries[1:]:
                    slot,_ = compact_at(b,e.link+8)
                    idx = b[k+(slot-1)*54]-129
                    values[idx] += 2+int(e.kind=='ConstraintDYS')
                at = b.rfind(b'CATDocumentProperty',0,int.from_bytes(b[8:12],'big'))
                syms = [at+m.end()+12 for m in re.finditer(rb'(?:;\x01.){10,}',b[at:],re.S)]
                if not values or not syms or min(values)<0 or max(values)>=len(syms):
                    continue
                for idx,v in sorted(values.items()):
                    counts.append(dict(sha=digest,start=p,slot=idx,offset=syms[idx],
                                       predicted=v,observed=uint(b,syms[idx])))
            except (ValueError,IndexError,struct.error):
                continue
    if len(rows)!=147 or not counts:
        raise ValueError('missing development inputs')
    for records_out,name in [(rows,'h017'),(counts,'h018')]:
        with (ROOT/f'state/{name}.csv').open('w',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=records_out[0].keys(),lineterminator='\n')
            writer.writeheader()
            writer.writerows(records_out)
    print(Counter(r['exact_archive'] for r in rows),Counter(r['exact_data'] for r in rows))
    print(Counter(r['refusal'] for r in rows).most_common(8))
    print(len({r['sha'] for r in counts}),len(counts),sum(r['predicted']==r['observed'] for r in counts))


def probe(path):
    raw = path.read_bytes()
    result = verify(raw)
    report = build_inspect_report(path)
    issue = check_invariants(report)
    parsed,complete = walk_catalog(raw[report['header_dword']:],resync=False)
    if issue or report['kind']!='part' or not complete or len(parsed)!=20 or plan_rewrite(raw).gaps:
        raise ValueError(issue or 'structural failure')
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)/'roundtrip.CATPart'
        rewrite_file(path,tmp)
        if tmp.read_bytes()!=raw:
            raise ValueError('not lossless')
    result.update(reader='catpart-parser 231d154',kind=report['kind'],
                  detected_version=report['detected_version'],catalog_walk=True,roundtrip=True)
    return result


if __name__=='__main__':
    if len(sys.argv)==1:
        reference_audit()
    else:
        print(json.dumps(probe(Path(sys.argv[1])),indent=2))
