"""Variable mounting chains. Compare the source graph, CGM tools, rims and embedded display."""
import argparse
from copy import deepcopy
import json
from math import hypot, pi, sin, tau
from pathlib import Path

from catre.check_document import read_regions
from catre.design import Design
from catre.incidence import join
from catre.mounting import compile_design, inspect, parse_design
from catre.product import Identity
from catre.scope import need
from tools.audit47 import delta
from tools.audit48 import ranges, recorded

SOURCE = Path(__file__).resolve().parents[1]/'examples/mounting/K10.json'


def samples():
    source = json.loads(SOURCE.read_text())
    yield 'K10',source
    for n in range(1,6):
        short = deepcopy(source)
        for key in ('sketches','operations'):
            short[key] = short[key][:n+2]
        yield f'prefix_{n}',short
    for key in ('K10_shift','K10_roof','K10_thick','reverse','three_blind','blind_first'):
        doc = deepcopy(source)
        ops = doc['operations']
        if key=='K10_shift':
            doc['sketches'][2]['x'] += 15
        elif key=='K10_roof':
            ops[1]['roof_mm'] = 9
        elif key=='K10_thick':
            ops[0]['length'] = 26
        elif key=='three_blind':
            del ops[2]['through']
            ops[2]['length'] = 7
        elif key=='blind_first':
            doc['operations'] = ops[:2]+ops[6:]
            doc['sketches'] = doc['sketches'][:2]+doc['sketches'][6:]
        elif key=='reverse':
            doc['operations'] = ops[:2]+ops[:1:-1]
        for a,b in zip(doc['operations'],doc['operations'][1:]):
            b['previous'] = a['name']+'.ResultOUT'
        yield key,doc


def external(raw,design):
    from catpart.geometry.export import export_mesh_with_faces
    from catre.display_check import check
    from math import atan2
    summary,v,t,groups = export_mesh_with_faces(raw)
    mesh = summary['mesh']
    need(not summary['warnings'] and mesh['manifold'] and mesh['closed'] and mesh['oriented']
         and not mesh['boundary_edge_count'] and not summary['degenerate_triangle_count'],
         'reader reported damaged display')
    ops = design.operations
    stock,recess = [design.sketches[o.sketch].dimensions for o in ops[:2]]
    expected = stock[0]*stock[1]*ops[0].length-recess[0]*recess[1]*ops[1].length
    faces = 11
    rims = []
    for op in ops[2:]:
        sk = design.sketches[op.sketch]
        radius, = sk.dimensions
        faces += 2 if op.length==ops[0].length else 3
        counts = []
        sag = 0
        for z in (0,op.length):
            xy = [(x-sk.x,y-sk.y) for x,y,h in v if abs(h-z)<1e-5 and
                  abs(hypot(x-sk.x,y-sk.y)-radius)<1e-5]
            xy.sort(key=lambda p:atan2(p[1],p[0]))
            n = len(xy)
            need(n>=16 and len(set(xy))==n,'missing or duplicate rim samples')
            for (x,y),(a,b) in zip(xy,xy[1:]+xy[:1]):
                need(abs(hypot(a-x,b-y)-2*radius*sin(pi/n))<2e-5,'missing or uneven chord')
                sag = max(sag, radius-hypot(x+a,y+b)/2)
            counts.append(n)
        need(counts[0]==counts[1] and sag<=.1,'excessive chord error')
        expected -= n/2*radius**2*sin(tau/n)*op.length
        rims.append(dict(samples=n,sag_mm=round(sag,7)))
    def term(tri):
        (x,y,z),(a,b,c),(d,e,f) = [v[i] for i in tri]
        return x*(b*f-c*e)-y*(a*f-c*d)+z*(a*e-b*d)
    volume = sum(map(term,t))/6
    need(len(groups)==faces and abs(volume-expected)<.1,'display faces or volume')
    r = read_regions(read_regions(raw)[36].payload)
    probe = check(r[12].payload,r[13].payload)
    need(probe['normal_matches']==len(v)-16,'unverified smooth normals')
    return dict(vertices=len(v),triangles=len(t),groups=len(groups),rims=rims,
                display_mm3=round(volume,5),polygon_target_mm3=round(expected,5),
                normals_checked=probe['normal_matches'], **mesh)


def run(output=None):
    import cadquery as cq
    if output:
        output.mkdir(parents=True,exist_ok=False)
    report = dict(cadquery=cq.__version__,reader_pin='231d15444908726dcb8db1e288e9b5adbe409f4b',
                  catia_tested=False,cases=[])
    for i,(name,doc) in enumerate(samples()):
        uid = Identity(1797760000+i,43000+i)
        design = parse_design(json.dumps(doc))
        raw,row = compile_design(design,uid)
        decoded,_ = inspect(raw)
        need(compile_design(decoded,uid)[0]==raw,'resolved recompile drift')
        regions = read_regions(raw)
        paths = join(regions[16].payload,regions[23].payload)
        row.update(case=name,reader=external(raw,design),ranges=ranges(raw),occt=[],
                   serials=[[p[k]['serial'] for k in ('feature','profile','sketch')] for p in paths])
        for j,solid in enumerate(recorded(raw)):
            ops = design.operations[:j+1]
            ref = Design([design.sketches[o.sketch] for o in ops],ops).reference()
            error = delta(solid,ref)
            need(error<1e-6 and abs(solid.Volume()-ref.Volume())<1e-6,'stage delta')
            if j:
                need(abs(solid.Volume()-row['stages'][j-1]['expected_mm3'])<1e-6,'volume')
            row['occt'].append(dict(volume_mm3=round(solid.Volume(),8),delta_mm3=round(error,10)))
        need(len(row['occt'])==len(paths)==len(design.operations),'missing stage')
        if i==0:
            baseline = solid
        if name=='K10_shift':
            diff = delta(baseline,solid)
            need(abs(solid.Volume()-baseline.Volume())<1e-6 and abs(diff-2*pi*25*20)<1e-6,
                 'equal-volume shift')
            report['shift_difference_mm3'] = round(diff,8)
        if name=='reverse':
            need(delta(baseline,solid)<1e-6 and
                 abs(row['occt'][2]['volume_mm3']-report['cases'][0]['occt'][2]['volume_mm3'])>1,
                 'reversed tool order')
        if output and name.startswith('K10'):
            path = output/(name+'.step')
            cq.exporters.export(solid,str(path))
            back = cq.importers.importStep(str(path)).val()
            need(back.isValid() and len(back.Solids())==1 and delta(back,ref)<1e-6,'STEP readback')
            (output/(name+'.json')).write_text(json.dumps(doc,indent=2)+'\n')
            (output/(name+'.CATPart')).write_bytes(raw)
        report['cases'].append(row)
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--examples',type=Path,help='new directory for four complete example sets')
    args = cli.parse_args()
    print(json.dumps(run(args.examples),indent=2,allow_nan=False))
