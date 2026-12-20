"""Reproduce the displaced-circle radius experiment and independent solid and display checks."""
import argparse
from copy import deepcopy
from collections import Counter
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.design import Design
from catre.mounting import compile_design, parse_design, read_spec
from catre.product import Identity
from catre.radius import observations
from catre.scope import need
from tools.audit47 import delta
from tools.audit48 import recorded
from tools.audit50 import external, samples, SOURCE
from tools.k11 import rebuild

ROOT = SOURCE.parents[2]
EXPORT = ('K11','K11_A_radius','K11_A_x')


def cases():
    original = json.loads(SOURCE.read_text())
    yield 'K11',original,None,{}
    for i,letter in enumerate('ABCDEF',2):
        s = original['sketches'][i]
        for key,val in [('radius',s['dimensions'][0]-1),('x',s['x']+(15 if i==2 else 3)),
                        ('y',s['y']+4)]:
            doc = deepcopy(original)
            if key=='radius':
                doc['sketches'][i]['dimensions'] = [val]
            else:
                doc['sketches'][i][key] = val
            yield 'K11_'+letter+'_'+key,doc,letter,{key:val}
    for name,doc in samples():
        if name.startswith('prefix'):
            yield name,doc,None,{}


def historical():
    records = json.loads((ROOT/'state/h044.json').read_text())['radius']['files']
    counts = Counter()
    for rows in records.values():
        for r in rows:
            if any(r['center']):
                counts[(r['direct_center'] or 'absent',r['numeric_code'],r['matches'])]+=1
    return [dict(direct_center=c,code=d,agree=m,count=n) for (c,d,m),n in sorted(counts.items())]


def negatives(raw):
    region = read_regions(raw)[16]
    spec = region.payload
    detected = 0
    for i,row in enumerate(observations(spec)):
        for field in ('value_span','circle_value_span'):
            a,b = row[field]
            stale = spec[:a]+b'\xe6'+pack('<d',row['stored']+.25)+spec[b:]
            need([j for j,v in enumerate(observations(stale)) if not v['matches']]==[i],
                 'stale scalar not isolated')
            try:
                read_spec(stale)
            except ValueError as exc:
                need(str(exc)=='circle value','unrelated failure')
                detected+=1
            else:
                raise ValueError('stale scalar accepted')
    return detected


def run(output=None):
    import cadquery as cq
    from catpart.geometry.export import export_mesh_with_faces
    if output:
        output.mkdir(parents=True,exist_ok=False)
    report = dict(cadquery=cq.__version__,reader_pin='231d15444908726dcb8db1e288e9b5adbe409f4b',
                  release='generated R21',catia_tested=False,xy_constraints=False,
                  displaced_H044=historical(),spans='file-relative [start,end), scalar tag included',
                  cases=[])
    for i,(name,doc,letter,change) in enumerate(cases()):
        uid = Identity(1797760000+i,43000+i)
        design = parse_design(json.dumps(doc))
        raw,row = compile_design(design,uid,radial_chain=True)
        dims = row['radius_dimensions']
        if i==0:
            baseline,original = raw,dims
            plain = compile_design(design,uid)[0]
            need(read_regions(plain)[20].payload==read_regions(raw)[20].payload,'CGM drift')
            need(export_mesh_with_faces(plain)[1:3]==export_mesh_with_faces(raw)[1:3],'mesh drift')
            report.update(unchanged=['CGMGeom payload','mesh vertices and triangles'],
                          stale_rejections=negatives(raw),dimensions=dims)
        if letter:
            need(rebuild(baseline,uid,letter,**change)[0]==raw,'source vs binary rebuild')
            changed = [j for j,(a,b) in enumerate(zip(original,dims,strict=True))
                       if (a['stored'],a['center'])!=(b['stored'],b['center'])]
            need(changed==['ABCDEF'.index(letter)],'sibling drift')
        need(len(dims)==len(design.operations)-2,'missing circle')
        for d,sk in zip(dims,doc['sketches'][2:],strict=True):
            need(d['matches'] and d['stored']==sk['dimensions'][0] and
                 d['center']==[sk['x'],sk['y']],'wrong dimension or center')
        mesh = external(raw,design)
        errors = []
        for j,solid in enumerate(recorded(raw)):
            ops = design.operations[:j+1]
            ref = Design([design.sketches[o.sketch] for o in ops],ops).reference()
            err = delta(solid,ref)
            need(err<1e-6 and abs(solid.Volume()-ref.Volume())<1e-6,'stage geometry')
            errors.append(err)
        need(len(errors)==len(design.operations),'missing stage')
        if output and name in EXPORT:
            path = output/(name+'.step')
            cq.exporters.export(solid,str(path))
            back = cq.importers.importStep(str(path)).val()
            need(back.isValid() and len(back.Solids())==1 and delta(back,ref)<1e-6,'STEP readback')
            (output/(name+'.json')).write_text(json.dumps(doc,indent=2)+'\n')
            (output/(name+'.CATPart')).write_bytes(raw)
        report['cases'].append(dict(name=name,sha256=row['sha256'],bytes=len(raw),change=change,
            dimensions=len(dims),stages=len(errors),max_delta_mm3=round(max(errors),10),
            volume_mm3=round(solid.Volume(),6),display_mm3=mesh['display_mm3'],
            triangles=mesh['triangles'],normals=mesh['normals_checked']))
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--examples',type=Path,help='new directory for three complete example sets')
    print(json.dumps(run(cli.parse_args().examples),indent=2,allow_nan=False))
