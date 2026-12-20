"""Generate typed reader fixtures or compare two controlled R21 siblings with catpart-parser."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.incidence import join
from catre.k59_edit import edit_radius
from catre.mounting import compile_design, parse_design
from catre.product import Identity
from catre.radius import observations
from catre.scope import need
from tools.audit51 import cases, ROOT, EXPORT
from tools.bridge49 import NATIVE
from tools.position50 import compare


def paths(probes):
    return [[p[k]['serial'] for k in ('feature','profile','sketch')] for p in probes]


def observe(raw):
    """Bounded diagnostic. Values are observations even if one of the scalars is stale."""
    regions = read_regions(raw)
    spec = regions[16]
    triples = paths(join(spec.payload, regions[23].payload))
    radii = []
    for r in observations(spec.payload,spec.offset):
        vals = []
        for field,key in [('value_span','stored'),('circle_value_span','radius')]:
            a,b = r[field]
            need(raw[a:b]==b'\xe6'+pack('<d',r[key]),'unsupported scalar representation')
            vals.append([a,b])
        radii.append(dict(constraint=r['constraint'],length=r['length'],circle=r['circle'],
                          length_mm=r['stored'],circle_mm=r['radius'],agree=r['matches'],
                          xy_mm=r['center'],length_span=vals[0],circle_span=vals[1]))
    return dict(sha256=sha256(raw).hexdigest(),profiles=triples,radii=radii)


def examples():
    yield 'K57',(NATIVE/'K5_7.CATPart').read_bytes()
    base = (NATIVE/'K5_9.CATPart').read_bytes()
    yield 'K59',base
    yield 'K59_R18mm',edit_radius(base,18)
    for i,(name,doc,_,_) in enumerate(cases()):
        if name not in EXPORT:
            continue
        yield name,compile_design(parse_design(json.dumps(doc)),
                                  Identity(1797760000+i,43000+i),radial_chain=True)[0]


def export(directory):
    directory.mkdir(parents=True,exist_ok=False)
    for name,raw in examples():
        (directory/(name+'.CATPart')).write_bytes(raw)


def fixtures():
    out = {}
    for name,raw in examples():
        row = observe(raw)
        out[row.pop('sha256')] = dict(case=name,**row)
    dev = json.loads((ROOT/'state/h049_dev.json').read_text())
    positive, = [v for v in dev if v.get('paths')]
    out[positive['sha256']] = dict(case='R21_four_pads',profiles=paths(positive['paths']))
    return dict(schema='catre-observations-v1',spans='file [start,end), e6 tag included',
                by_sha256=out)


def sidecar(a,b):
    from catpart.diff.version_diff import diff_versions
    left,right = observe(a),observe(b)
    def binding(v):
        return v['constraint'],v['length'],v['circle']
    need(left['profiles']==right['profiles'] and left['radii'] and
         list(map(binding,left['radii']))==list(map(binding,right['radii'])),
         'requires matching writer siblings with typed radius dimensions')
    changes = []
    for x,y in zip(left['radii'],right['radii'],strict=True):
        fields = {k:[x[k],y[k]] for k in ('length_mm','circle_mm','xy_mm') if x[k]!=y[k]}
        if fields or not x['agree'] or not y['agree']:
            changes.append(dict(constraint=x['constraint'],changed=fields,agree=[x['agree'],y['agree']]))
    upstream = diff_versions(a,b).to_dict()
    params,g = upstream['parameters'],upstream['geometry']
    need(params['status']==g['status']=='ok','upstream unavailable')
    return dict(a=left['sha256'],b=right['sha256'],parser_parameters=params,
                parser_groups_changed=g['face_groups_changed'],
                parser_mesh_delta_mm3=round(g['volume_delta'],6),
                centroid_groups_moved=len(compare(a,b)['changed']),typed=changes)


def audit():
    samples = dict(examples())
    pairs = [('K59','K59_R18mm'),('K11','K11_A_radius'),('K11','K11_A_x')]
    report = {b:sidecar(samples[a],samples[b]) for a,b in pairs}
    raw = samples['K59']
    lo,hi = observe(raw)['radii'][0]['length_span']
    mixed = raw[:lo]+samples['K59_R18mm'][lo:hi]+raw[hi:]
    report['memory_only'] = sidecar(raw,mixed)
    need(report['memory_only']['typed'][0]['agree']==[True,False],'missed stale control')
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--compare',nargs=2,type=Path,metavar=('BASE','REVISION'))
    mode.add_argument('--audit',action='store_true')
    mode.add_argument('--read',type=Path)
    mode.add_argument('--export',type=Path,help='write complete generated controls to a new directory')
    args = cli.parse_args()
    if args.export:
        export(args.export)
        raise SystemExit(0)
    if args.compare:
        data = sidecar(*(p.read_bytes() for p in args.compare))
    elif args.audit:
        data = audit()
    elif args.read:
        data = observe(args.read.read_bytes())
    else:
        data = fixtures()
    print(json.dumps(data,indent=2,allow_nan=False))
