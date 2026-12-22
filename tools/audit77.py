"""Compare identifier operands with serial links on native R21 parts. Read only.

The header scan here is separate from catre.graph. Every input must be marked dev
in the catpart-parser corpus manifest. The same file also runs on older checkouts.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.graph import decode, uint, word
from catre.lineage import confirmed, serial_fields, solid_id
from catre.scope import need
from catre.sections import compact_at
from tools.di54 import graph
from tools.mixed55 import UNSUPPORTED, observe

LISTS = {'MechanicalTool':'_FtrList','Profile':'ProfileList','SolveManager':'Constraints'}


def inputs(folder,manifest):
    with manifest.open(newline='',encoding='utf-8') as f:
        dev = {row['sha256'] for row in csv.DictReader(f) if row['split']=='dev'}
    seen = set()
    for path in sorted(folder.rglob('*.CATPart')):
        raw = path.read_bytes()
        digest = sha256(raw).hexdigest()
        need(digest in dev,'input is not marked dev')
        if digest not in seen:
            seen.add(digest)
            yield digest,path.name,raw


def own_id(data,row,words):
    """Return the stored identifier. Require the complete ordinary header layout."""
    end = row.offset+7+uint(data,row.offset+9)
    h = data[row.offset+13:end]
    _,p = word(h,2,words)
    _,p = word(h,p,words)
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
    count = Counter(records=len(rows),registered=len(named))
    count['short_identifiers'] = sum(v<5120 for v in named)
    count['open_headers'] = sum(v is None for v in ids.values())
    for i,row in rows.items():
        node = attempt(decode,data,row.offset,row.end,words)
        found = attempt(solid_id,data,row,words)
        count['wrong_header_id'] += found is not None and found!=ids[i]
        if node:
            count['decoded'] += 1
            count['wrong_decoded_id'] += node.ident!=ids[i]
            links = attempt(serial_fields,row,words) or {}
            for key,value in node.refs.items():
                target = links.get(key)
                if isinstance(target,tuple):
                    target = (attempt(serial_fields,rows[target[0]],words) or {}).get(target[1])
                if not isinstance(target,int) or target not in rows or value is None:
                    continue
                form = 'short_' if value<5120 else 'long_'
                if ids[target]==value:
                    count[form+'operand_agrees'] += 1
                elif not ids[target] and value not in named:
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


def audit(folder,manifest):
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
    return dict(source='https://github.com/huanhuan233/CAAclean at 1df402e',total=dict(total),files=files)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path,help='3DjiexiCAA/tests of a local CAAclean checkout')
    cli.add_argument('manifest',type=Path,help='corpus-manifest.csv of catpart-parser')
    args = cli.parse_args()
    print(json.dumps(audit(args.folder,args.manifest),indent=1))
