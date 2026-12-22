"""Regenerate a bounded R21 source graph and check its stored result offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from secrets import randbelow
from time import time

from catre import centered
from catre.check_document import read_regions
from catre.display import validate_cache
from catre.mounting_io import load, number, publish
from catre.product import Identity
from catre.q2 import verify_q2
from catre.regenerate import regenerate,sequence
from catre.scope import first_pad, need
from tools import guard76, bore56, k13, k14, k15, k16, table61
from tools.mixed55 import Experiment


def unique(pairs):
    need(len(dict(pairs))==len(pairs),'duplicate input key')
    return dict(pairs)


def verify(raw,plan):
    sequence(plan)
    r = read_regions(raw)
    need(validate_cache(raw,r),'missing or inconsistent cache')
    pad = plan[0]
    stock = [pad[k] for k in ('width','depth','height')]
    if len(plan)==1:
        need(verify_q2(raw)['geometry_check']['stored_mm']==stock,'Pad dimensions')
        return
    cut = plan[1]
    kind = cut['kind']
    if len(plan)==3:
        if plan[2]['kind']=='PositionedThrough':
            from tools.k20 import check
            label = 'K20'
        elif kind=='Pocket':
            from tools.k19 import check
            label = 'K19'
        else:
            from tools.k18 import check
            label = 'K18'
        report = check(raw)
        need(report['stock_mm']==stock and report['features']==plan[1:],f'stale {label} plan')
        return
    if kind=='Pocket':
        design,data = centered.inspect(raw)
        _,plate = design.native_model()
        need([plate.base.width,plate.base.depth,plate.base.height]==stock
             and plate.radius*2==cut['diameter'] and data['depth_mm']==cut['depth'],'Pocket')
        return
    e = Experiment(raw)
    cgm,history = r[20].payload,r[23].payload
    ops = e.run()['records']
    need([o['kind'] for o in ops]==['Pad','Hole'] and
         first_pad(cgm,history,{i:v.kind for i,v in e.rows.items()})['stored_mm']==stock,'stock')
    rec = ops[1]
    expected = {k:v for k,v in cut.items() if k!='kind'}
    observed = dict(zip(('x','y'),rec['point']['xy']),diameter=rec['diameter']['mm'])
    tags = table61.evidence(e,64)
    need((tags['thread']['state']=='threaded')==(kind=='Tapped'),'thread mode')
    if kind=='Through':
        need(len(e.rows)==87 and rec['length']['mm']==stock[2] and
             bore56.trims(raw)[0]['trim_z']==[0,stock[2]],'through extent')
        k14.history_check(cgm,history,k14.Through(**expected))
    else:
        observed['depth'] = rec['length']['mm']
        walls = bore56.inspect(raw)['walls']
        if kind=='Counterbore':
            observed.update(head_depth=rec['counterbore_depth']['mm'],
                            head_diameter=rec['counterbore_diameter']['mm'])
            k15.topology(cgm,history,walls,k15.Counterbore(**expected))
        elif kind=='Tapped':
            observed['thread_depth'] = k16.check(raw)['metric']['thread_mm']
        else:
            need(len(e.rows)==89,'blind layout')
            k13.wire_check(cgm,history,k13.Blind(**expected))
    need(observed==expected,'stale hole dimensions')
    guard76.single(raw,r,e,stock,cut)


def checked(source,identity,change=None):
    raw,report = regenerate(source,identity,change)
    verify(raw,report['features'])
    return raw,dict(report,sha256=sha256(raw).hexdigest())


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--set',nargs=2,action='append',default=[],metavar=('DRIVER','MM'))
    args = parser.parse_args()
    source = json.loads(load(args.source),object_pairs_hook=unique)
    changes = unique([(key,number(val)) for key,val in args.set])
    raw,report = checked(source,Identity(int(time()),1+randbelow(65535)),changes)
    publish(args.output,raw)
    print(json.dumps(report,indent=2,allow_nan=False))
