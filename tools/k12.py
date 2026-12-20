"""Generate experimental R21 position constraints and drive a verified cut by axis distance."""
import argparse
import json
from math import copysign, isfinite
from pathlib import Path
import secrets
from struct import error
import time

from catre.mounting import parse_design, compile_design, inspect
from catre.product import Identity
from catre.mounting_io import load, publish, number
from catre.scope import need
from tools.k11 import change


def solve(item, constraint, value):
    """Distances alone are unsigned. Retain the accepted local solution branch."""
    need(type(value) in (float,int) and .01<=value<=100000 and isfinite(value),'distance out of range')
    d = item['axes']
    need(len(d)==2 and all(r['matches'] for r in d),'unresolved offsets')
    xy = []
    selected = 0
    for axis,old in zip(d,item['center_mm'],strict=True):
        target = axis['stored_mm']
        if axis['constraint']==constraint:
            need(axis['kind']==33 and old!=0,'coincidence has no side or driving value')
            target = value
            selected += 1
        xy.append(copysign(target,old) if target else 0.)
    need(selected==1,'unknown position constraint')
    return xy


def drive(raw, uid, constraint, value, *, expected_sha256=None):
    """Reconstruct from measured distances after validating the entire synthetic part."""
    design,info = inspect(raw)
    need(expected_sha256 is None or expected_sha256==info['sha256'],'source revision changed')
    need(type(constraint) is int and 'positions' in info,'verified K12 input required')
    matches = [(letter,item) for letter,item in zip('ABCDEF',info['positions'])
               if any(d['constraint']==constraint for d in item['axes'])]
    need(len(matches)==1,'ambiguous or missing position constraint')
    letter,item = matches[0]
    x,y = solve(item,constraint,value)
    return compile_design(change(design,letter,x=x,y=y),uid,positioned=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='operation',required=True)
    build = modes.add_parser('build')
    edit = modes.add_parser('drive',help='set a positive offset by local constraint serial')
    for p in (build,edit):
        p.add_argument('source',type=Path)
        p.add_argument('output',type=Path)
    edit.add_argument('--expect-sha256',help='reject serial numbers from another revision')
    edit.add_argument('--constraint',required=True,type=int)
    edit.add_argument('--mm',required=True,type=number)
    args = cli.parse_args()
    try:
        need(args.output.suffix.lower()=='.catpart','expected .CATPart')
        uid = Identity(int(time.time()),4096+secrets.randbelow(61440))
        if args.operation=='build':
            design = parse_design(load(args.source).decode('utf-8'))
            raw,info = compile_design(design,uid,positioned=True)
        else:
            raw,info = drive(load(args.source),uid,args.constraint,args.mm,
                             expected_sha256=args.expect_sha256)
        publish(args.output,raw)
        print(json.dumps(info,indent=2,allow_nan=False))
    except (ValueError,TypeError,KeyError,IndexError,error,OSError,OverflowError) as exc:
        cli.error(str(exc))


if __name__=='__main__':
    main()
