"""Generate an R21 block with two centered, dimensioned sketches. Offline prototype."""
from catre.k5 import create_k5,verify_k5
from catre.construct import Block
from catre.display import with_display
from catre.pocket import Window
from catre.product import Identity
from catre.scope import need
import argparse,json,time,secrets
from pathlib import Path


def build(base,cut,uid):
    model=Window(Block(*base),Block(*cut))
    raw=with_display(create_k5(model,uid,local_plane=True,shared=True,axis_constraints=True,
                               dimensions=True,centered=True,centered_base=True))
    check=verify_k5(raw,require_centered_base=True)
    need(check['dimensions_mm']==list(base) and check['cut_mm']==list(cut),'dimensions')
    return raw,{k:check[k] for k in ('dimensions_mm','cut_mm','through','sha256','catia_tested')}


def main():
    parser=argparse.ArgumentParser(description='Experimental R21 plate with a centered rectangular pocket')
    parser.add_argument('ziel',metavar='OUTPUT',type=Path)
    parser.add_argument('--plate','--platte',dest='platte',type=float,nargs=3,metavar=('X','Y','Z'))
    parser.add_argument('--pocket','--tasche',dest='tasche',type=float,nargs=3,metavar=('X','Y','DEPTH'))
    args=parser.parse_args()
    uid=Identity(1797668400,38511) if not (args.platte or args.tasche) else Identity(
        int(time.time()),0x1000+secrets.randbelow(0xf000))
    if args.ziel.suffix.lower()!='.catpart':parser.error('Output filename must end in .CATPart')
    try:
        raw,summary=build(args.platte or (140,80,16),args.tasche or (60,30,10),uid)
        with args.ziel.open('xb') as f:f.write(raw)
    except (ValueError,OSError) as exc:parser.error(str(exc))
    print(json.dumps(summary,indent=2))


if __name__=='__main__':main()
