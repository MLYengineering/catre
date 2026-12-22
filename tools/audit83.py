"""Compare identifier operands with serial links on native R21 parts. Read only.

The header scan here is separate from catre.graph. Every input must be marked dev
in the catpart-parser corpus manifest. The same file also runs on older checkouts.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.graph import decode, uint, word
from catre.lineage import confirmed, serial_fields, solid_id
from catre.scope import need
from catre.sections import compact_at
from tools.di54 import graph
from tools.mixed55 import UNSUPPORTED, observe

LISTS = {'MechanicalTool':'_FtrList','Profile':'ProfileList','SolveManager':'Constraints'}


SOURCE = 'https://github.com/huanhuan233/CAAclean at 1df402e3dcf057fb11d3d3be1602a12e19f9b88b'
BEFORE = Path(__file__).resolve().parents[1]/'state/h083_before.json'


def inputs(folder,manifest=None):
    """Select the frozen development cohort before opening anything. Never glob a corpus."""
    cohort = json.loads(BEFORE.read_text(encoding='utf-8'))['files']
    paths = {}
    if manifest is not None:
        with manifest.open(newline='',encoding='utf-8') as f:
            for row in csv.DictReader(f):
                digest = row['sha256']
                if digest not in cohort:
                    continue
                path = PurePosixPath(row['path'])
                need(row['split']=='dev' and row['kind']=='part' and
                     row['repo']=='huanhuan233/CAAclean' and
                     path.parts[:2]==('3DjiexiCAA','tests') and '..' not in path.parts and
                     path.name==cohort[digest]['name'] and digest not in paths,
                     'unexpected development manifest entry')
                # Also support the narrower directory used in the original branch.
                paths[digest] = (path.relative_to('3DjiexiCAA/tests')
                                 if folder.parts[-2:]==('3DjiexiCAA','tests') else path)
        need(paths.keys()==cohort.keys(),'incomplete development manifest')
    for digest,entry in cohort.items():
        path = folder / (paths[digest] if manifest is not None else digest)
        need(path.resolve().is_relative_to(folder.resolve()),'development input outside directory')
        raw = path.read_bytes()
        need(sha256(raw).hexdigest()==digest,'development digest mismatch')
        yield digest,entry['name'],raw


def own_id(data,row,words):
    """Return the stored identifier. Require the complete ordinary header layout."""
    end = row.offset+7+uint(data,row.offset+9)
    h = data[row.offset+13:end]
    _,p = word(h,2,words)
    _,p = word(h,p,words)
    need(h[1] in (0,4,8,12) and h[p]==0xea and uint(h,p+1)==row.serial
         and h[p+5]==0x80,'ordinary header')
    p += 11
    if h[1]&8:
        _,p = compact_at(h,p)
    ids = []
    for _ in range(3):
        value,p = compact_at(h,p)
        ids.append(value)
    need(h[p]==3 and p+2==len(h),'header extent')
    return ids[0]


def attempt(function,*args):
    try:
        return function(*args)
    except UNSUPPORTED:
        return None


def survey(raw):
    regions = read_regions(raw)
    data = regions[16].payload
    rows,words,*_ = graph(data)
    ids = {i:attempt(own_id,data,r,words) for i,r in rows.items()}
    named = {v:i for i,v in ids.items() if v}
    need(len(named)==sum(bool(v) for v in ids.values()),'duplicate object identifier')
    count = Counter(records=len(rows),registered=len(named))
    count['below_5120'] = sum(v<5120 for v in named)
    count['flag4_positive'] = sum(bool(ids[i]) and data[r.offset+14]==4 for i,r in rows.items())
    count['open_headers'] = sum(v is None for v in ids.values())
    for i,row in rows.items():
        node = attempt(decode,data,row.offset,row.end,words)
        found = attempt(solid_id,data,row,words)
        count['wrong_header_id'] += found is not None and found!=ids[i]
        count['unread_positive_header'] += bool(ids[i]) and found is None
        if node:
            count['decoded'] += 1
            count['wrong_decoded_id'] += node.ident!=ids[i]
            links = attempt(serial_fields,row,words) or {}
            for key,value in node.refs.items():
                target = links.get(key)
                if isinstance(target,tuple):
                    if target[0] not in rows:
                        continue
                    target = (attempt(serial_fields,rows[target[0]],words) or {}).get(target[1])
                if not isinstance(target,int) or target not in rows or value is None:
                    continue
                form = 'short_' if key in getattr(node,'short',()) else 'long_'
                if ids[target]==value:
                    count[form+'operand_agrees'] += 1
                elif ids[target]==0 and value not in named:
                    count[form+'operand_without_object'] += 1
                else:
                    count[form+'operand_conflicts'] += 1
        if row.kind in LISTS:
            entries = attempt(indexed,row.data,words,LISTS[row.kind])
            for serial,value in entries[0] if entries else ():
                count['list_agrees' if ids.get(serial)==value else 'list_conflicts'] += 1
    try:
        chain = len(confirmed(data,regions[23].payload))
    except UNSUPPORTED as exc:
        chain = str(exc)
    return dict(count),chain,observe(raw).get('abstain')


def audit(folder,manifest=None):
    total,files = Counter(),{}
    for digest,name,raw in inputs(folder,manifest):
        total['files'] += 1
        try:
            count,chain,abstain = survey(raw)
        except UNSUPPORTED as exc:
            files[digest] = dict(name=name,unsupported=str(exc))
            continue
        total.update(count)
        total['readable'] += 1
        total['history_confirmed'] += type(chain) is int
        total['strict_reading'] += abstain is None
        files[digest] = dict(name=name,**count,chain=chain,abstain=abstain)
    return dict(source=SOURCE,total=dict(total),files=files)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path,help='digest-named files or CAAclean root with manifest')
    cli.add_argument('manifest',nargs='?',type=Path,help='corpus-manifest.csv of catpart-parser')
    args = cli.parse_args()
    print(json.dumps(audit(args.folder,args.manifest),indent=1))
