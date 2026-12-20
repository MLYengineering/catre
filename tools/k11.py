"""Generate or rebuild a catre R21 mounting plate with independent radius dimensions."""
import argparse
from dataclasses import replace
import json
from pathlib import Path
import secrets
from struct import error
import time

from catre.design import Design
from catre.mounting import parse_design, compile_design, inspect
from catre.product import Identity
from catre.mounting_io import load, publish, number
from catre.scope import need


def change(design, letter, *, radius=None, x=None, y=None):
    """Address by circular operation order, never by scalar value or dictionary order."""
    ops = design.operations[2:]
    need(letter in tuple('ABCDEF'[:len(ops)]), 'no such circle')
    name = ops['ABCDEF'.index(letter)].sketch
    old = design.sketches[name]
    new = replace(old, dimensions=old.dimensions if radius is None else (radius,),
                  x=old.x if x is None else x, y=old.y if y is None else y)
    need(new != old, 'no change requested')
    return Design([new if s.name == name else s for s in design.sketches.values()],
                  design.operations)


def rebuild(raw, uid, letter, **changes):
    design, info = inspect(raw)
    return compile_design(change(design, letter, **changes), uid, radial_chain=True,
                          positioned='positions' in info)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='operation',required=True)
    build = modes.add_parser('build')
    build.add_argument('source',type=Path)
    edit = modes.add_parser('edit',help='rebuild a verified synthetic mounting plate')
    edit.add_argument('source',type=Path)
    edit.add_argument('circle',choices=list('ABCDEF'))
    for arg in ('radius','x','y'):
        edit.add_argument('--'+arg,type=number)
    for parser in (build,edit):
        parser.add_argument('output',type=Path)
    args = cli.parse_args()
    try:
        need(args.output.suffix.lower()=='.catpart','expected .CATPart')
        uid = Identity(int(time.time()),4096+secrets.randbelow(61440))
        if args.operation=='build':
            design = parse_design(load(args.source).decode('utf-8'))
            raw, report = compile_design(design,uid,radial_chain=True)
        else:
            raw, report = rebuild(load(args.source),uid,args.circle,
                                  radius=args.radius,x=args.x,y=args.y)
        publish(args.output,raw)
        print(json.dumps(report,indent=2,allow_nan=False))
    except (ValueError,TypeError,KeyError,IndexError,error,OSError,OverflowError) as exc:
        cli.error(str(exc))


if __name__=='__main__':
    main()
