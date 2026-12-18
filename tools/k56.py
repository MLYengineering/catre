"""Experimental native R21 writer. Run from the source root with python -S -m tools.k56."""
from pathlib import Path
import argparse
import json
import secrets
import time

from catre.construct import Block
from catre.display import with_display
from catre.k5 import create_k5,verify_k5
from catre.pocket import Window
from catre.product import Identity
from catre.scope import need


def generate(size=None):
    if size is None:
        size=(60,30,10)
        identity=Identity(1797658400,38411)
    else:
        identity=Identity(int(time.time()),0x1000+secrets.randbelow(0xf000))
    model=Window(Block(140,80,16),Block(*size))
    buf=with_display(create_k5(model,identity,local_plane=True,shared=True,axis_constraints=True,
                               dimensions=True,centered=True))
    details=verify_k5(buf,require_local_plane=True,require_shared=True,require_axes=True,
                      require_dimensions=True,require_centering=True)
    need(details['cut_mm']==list(size),'size mismatch')
    return buf,{k:details[k] for k in ('sha256','bytes','cut_mm','through','catia_tested')}


def main():
    parser=argparse.ArgumentParser(description='K5.6 · Experimentelle R21-Tasche im Block 140 × 80 × 16 mm')
    parser.add_argument('ziel',type=Path,help='Neue Datei mit Endung .CATPart')
    parser.add_argument('--tasche',type=float,nargs=3,metavar=('X','Y','TIEFE'),
                        help='Taschenmaße in mm. Ohne diese Option entsteht die exakte Referenzdatei.')
    args=parser.parse_args()
    if args.ziel.suffix.lower()!='.catpart':parser.error('Dateiendung .CATPart erforderlich')
    try:
        raw,meta=generate(args.tasche)
        with args.ziel.open('xb') as f:f.write(raw)
    except (ValueError,OSError) as exc:parser.error(str(exc))
    print(json.dumps(meta,indent=2))


if __name__=='__main__':main()
