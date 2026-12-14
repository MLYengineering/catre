"""Offline cross-checks for H-012 and H-013. Only pre-existing development inputs."""
import csv
from collections import Counter
import hashlib
import math
from pathlib import Path
import re
import struct
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from catre.graph import tables, uint, decode
from catre.sections import section, direct
from catre.foundation import Root, prefix
from catre.construct import Context, Block, specification
from catre.links import references
from verify_construct import BASE, OTHER, STALE

START = re.compile(rb'\x7c\x04....\x7c\x05',re.S)


def cases():
    seen = set()
    for folder in ('corpus/dev/sample20','work/extra','work/h002'):
        for path in sorted((ROOT/folder).rglob('*.CATPart')):
            b = path.read_bytes()
            digest = hashlib.sha256(b).hexdigest()
            if digest not in seen:
                seen.add(digest)
                yield digest,b


def operands(data,entry,n):
    """Narrow DataBloc decoder. Unsupported tags remain unmeasured."""
    start = entry.offset
    if data[start+6]==3:
        return None
    attrs = start+7+uint(data,start+9)
    end = attrs+uint(data,attrs+2)
    if data[attrs:attrs+2]!=b'|\x07' or end>entry.end:
        return None
    matches = list(re.finditer(rb'\xe8\xe4\x07[\x36\x37]'+bytes((129+n,129)),data[attrs+6:end]))
    if len(matches)!=1:
        return None
    i = attrs+6+matches[0].end()
    values = []
    for _ in range(n):
        if i>=end:
            return None
        tag = data[i]
        i += 1
        if tag==230 and i+8<=end:
            values.append(struct.unpack_from('<d',data,i)[0])
            i += 8
        elif tag in (231,232,233):
            values.append(232-tag)
        else:
            return None
    if not all(map(math.isfinite,values)):
        return None
    return values


def geometry_error(data,row,points):
    line = operands(data,row,7)
    if not line:
        return None
    xy = [(0,0) if p.kind=='2DAxis_Origin' else operands(data,p,2) for p in points]
    if None in xy:
        return None
    x,y,dx,dy,t0,t1,_ = line
    return max(math.dist(p,(x+dx*t,y+dy*t)) for t,p in zip((t0,t1),xy))


def line_audit(data,items,words):
    count = Counter()
    serials = {x.serial:x for x in items}
    freq = Counter(x.serial for x in items)
    lookup = {x.serial:x.kind for x in items if freq[x.serial]==1}
    valid = {'2DPoint','2DAxis_Origin'}
    for row in items:
        if row.kind!='2DLine':
            continue
        count['lines'] += 1
        try:
            refs = direct(row.data,words)
        except (ValueError, IndexError, struct.error):
            count['unsupported'] += 1
            continue
        if set(refs) != {'StartPoint','EndPoint'}:
            count['support_only' if set(refs)=={'PlanarSupport'} else 'other'] += 1
            continue
        if all(0<k<=len(items) and items[k-1].kind in valid for k in refs.values()):
            count['by_position'] += 1
        targets = [lookup.get(k) for k in refs.values()]
        if all(t in valid for t in targets):
            count['by_serial'] += 1
            count['with_origin'] += int('2DAxis_Origin' in targets)
            pts = [serials[refs[k]] for k in ('StartPoint','EndPoint')]
            err = geometry_error(data,row,pts)
            if err is not None:
                count['measurable'] += 1
                count['within_tolerance'] += int(err<1e-6)
                if err>=1e-6:
                    print('Deviation at',row.offset,'link',row.link,'error',err)
        else:
            count['unresolved'] += 1
    return count


def compare(b, digest, entries, words):
    # Extract only metadata and feature membership. No source frames for the encoder.
    def header(i):
        p = entries[i-1].offset
        return b[p+13:p+57]
    def tick(i):
        return int.from_bytes(header(i)[10:15],'little')
    def tail(i):
        end = entries[i-1].end
        return int.from_bytes(b[end-5:end],'little')
    nodes = {}
    for e in entries:
        if e.kind in ('PRTSketch','Pad','Hole','Pocket','Profile'):
            nodes[e.serial] = decode(b,e.offset,e.end,words)
    features = [(sn,n.ident) for sn,n in nodes.items() if n.kind in ('Pad','Hole','Pocket')]
    ids = {n.refs['ProfileList'] for n in nodes.values() if n.kind=='Profile'}
    sketches = [(sn,n.ident) for sn,n in nodes.items() if n.kind=='PRTSketch' and n.ident in ids]
    members = sketches[:1]+features+sketches[:0:-1]
    xy = header(9)
    root = Root(uint(header(1),29),int.from_bytes(header(1)[17:19],'big'),uint(header(2),21),
                tick(2),tick(4),tail(3),uint(xy,21),uint(xy,26),uint(xy,16),
                tick(9),tail(9),uint(header(3),17)-1,len(features))
    ctx = Context(21,tick(21),uint(header(21),17),uint(header(21),22),
                  {s:52+i for i,s in enumerate(words)})
    dims = {BASE:(180,100,25), STALE:(180,100,27), OTHER:(120,70,12)}[digest]
    frames = prefix(ctx,root)
    frames.update(specification(Block(*dims),ctx,nodes[15].alias,nodes[25].alias,
                                tick(15),uint(header(15),27)))
    links = references(ctx,root,members)
    if len(links)!=52 or len(frames)!=52:
        raise ValueError('incomplete test')
    for e,(name,frame),link in zip(entries[:52],frames.items(),links,strict=True):
        yield (digest,e.serial,name,e.offset,e.end,int(frame==b[e.offset:e.end]),
               e.link,e.link_end,int(link==b[e.link:e.link_end]))


def save(name,fields,rows):
    with (ROOT/'state'/name).open('w',newline='') as f:
        out = csv.writer(f,lineterminator='\n')
        out.writerow(fields.split())
        out.writerows(rows)


def main():
    report,detail = [],[]
    totals = Counter()
    keys = 'lines by_serial with_origin by_position support_only other unresolved unsupported measurable within_tolerance'.split()
    for digest,b in cases():
        totals['files'] += 1
        for lo,hi,words in tables(b):
            if '2DLine' not in words:
                continue
            totals['tables'] += 1
            for m in START.finditer(b,lo,hi):
                entries,end = section(b,m.start(),hi,words)
                stats = line_audit(b,entries,words)
                totals.update(stats)
                report.append([digest,m.start(),end]+[stats[k] for k in keys])
                if digest in (BASE,OTHER,STALE):
                    rows = list(compare(b,digest,entries,words))
                    print(digest[:8], 'objects',sum(r[5] for r in rows),
                          'links',sum(r[8] for r in rows), 'misses',
                          [r[2] for r in rows if not r[5]], [r[2] for r in rows if not r[8]])
                    detail.extend(rows)
    print(totals, 'sections',len(report),'complete',sum(0<r[3]==r[4] for r in report))
    if len(detail)!=156 or totals['files']!=147 or totals['tables']!=len(report):
        raise SystemExit('unexpected development inputs')
    save('h012.csv','sha256 serial object start end equal link_start link_end link_equal',detail)
    save('h013.csv','sha256 start end '+' '.join(keys),report)


if __name__=='__main__':
    main()
