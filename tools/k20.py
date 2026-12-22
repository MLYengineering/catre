"""Build, inspect and drive the two stored offsets on experimental K20 files."""
from catre.construct import Block
from catre.k19 import create
from catre.pocket import Plate
from catre.product import Identity
from catre.through63 import Through
from tools import k19

CASES = {k:k19.CASES[k] for k in ('base','move')}
CASES.update(move_y=(25,30,10,-55,-20,10),equal=(25,30,10,-35,-35,10),
             mirror=(25,30,10,55,-25,10))


def build(case):
    h,d,z,x,y,b = CASES[case]
    pocket = Plate(Block(180,100,h),d/2,z)
    return create(pocket,Through(x,y,b),Identity(1797811200,19001),positioned=True)


def check(raw):
    return k19.read(raw,positioned=True)[-1]


def drive(raw,constraint,mm):
    """Regenerate from a canonical file. Only a magnitude on the current side may change."""
    from math import copysign
    from catre.position68 import solve
    from catre.scope import need
    need(type(constraint) is int and type(mm) in (float,int) and .01<=mm<=100000,
         'expected an Offset constraint and positive distance in mm')
    plate,hole,identity,report = k19.read(raw,positioned=True)
    trace = report['position']
    need(constraint in trace['constraints'],'not a Hole position constraint')
    _,h,v = trace['axes']
    datums = {v:('vertical',hole.x),h:('horizontal',hole.y)}
    equations,values = [],{}
    for d in trace['dimensions']:
        axis,point = d['targets']
        need(point==report['point']['ea'],'wrong Hole point')
        datum,old = datums[axis]
        values[datum] = copysign(mm if d['constraint']==constraint else d['mm'],old)
        equations.append({'from':datum,'distance':datum})
    xy,_ = solve(equations,values,vars(plate.base))
    new = Through(**xy,diameter=hole.diameter)
    result = create(plate,new,identity,positioned=True)
    updated = check(result)
    need(updated['point']['xy']==[new.x,new.y] and
         updated['position']['constraints']==trace['constraints'],'unexpected offset solution')
    return result


def main():
    import argparse
    import json
    from pathlib import Path
    from catre.mounting_io import load,number,publish
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='action',required=True)
    builder = commands.add_parser('build')
    builder.add_argument('output',type=Path)
    builder.add_argument('--case',choices=CASES,default='base')
    commands.add_parser('inspect').add_argument('file',type=Path)
    for name in ('drive','height'):
        change = commands.add_parser(name)
        change.add_argument('file',type=Path)
        change.add_argument('output',type=Path)
        if name=='drive':
            change.add_argument('--constraint',required=True,type=int)
        change.add_argument('--mm',required=True,type=number)
    args = cli.parse_args()
    raw = build(args.case) if args.action=='build' else load(args.file)
    if args.action=='drive':
        raw = drive(raw,args.constraint,args.mm)
    elif args.action=='height':
        raw = k19.edit_height(raw,args.mm,positioned=True)
    report = check(raw)
    if args.action!='inspect':
        publish(args.output,raw)
    print(json.dumps(report,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
