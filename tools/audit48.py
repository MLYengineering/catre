"""H-048. Compare all four CGM stages, the embedded display and optional STEP controls."""
import argparse
from copy import deepcopy
import json
from math import pi, sin, tau
from pathlib import Path
from random import Random

from catre.cgm_check import check_solid, counted, objects
from catre.check_document import read_regions
from catre.circle_check import read_cylinder
from catre.design import Design
from catre.lineage import confirmed
from catre.mounting import compile_design, inspect, parse_design
from catre.product import Identity
from catre.scope import allocations, need, read_graph
from catre.spec_stream import parse
from tools.audit47 import delta, equations

SOURCE = Path(__file__).resolve().parents[1]/'examples/mounting/K9.json'


def samples():
    source = json.loads(SOURCE.read_text())
    yield 'K9',source
    for name in ('K9_MoveA','K9_SizeB','K9_Thick','swap_order','on_axis','same_radius'):
        doc = deepcopy(source)
        _,_,a,b = doc['sketches']
        if name=='K9_MoveA':
            a['y'] = 12
        if name=='K9_SizeB':
            b['dimensions'] = [12]
        if name=='K9_Thick':
            doc['operations'][0]['length'] = 30
        if name=='swap_order':
            ca,cb = doc['operations'][2:]
            ca['sketch'],cb['sketch'] = cb['sketch'],ca['sketch']
        if name=='on_axis':
            a['y'] = b['y'] = 0
        if name=='same_radius':
            b['dimensions'] = [8]
        yield name,doc
    rng = Random(4800)
    for i in range(9):
        doc = deepcopy(source)
        stock,rect,a,b = doc['sketches']
        stock['dimensions'] = [rng.randint(180,240), rng.randint(105,135)]
        rect['dimensions'] = [rng.randint(55,79),rng.randint(30,48)]
        doc['operations'][0]['length'] = rng.randint(20,36)
        doc['operations'][1]['roof_mm'] = rng.randint(4,14)
        for sk,sign in ((a,-1),(b,1)):
            sk.update(x=sign*rng.randint(56,73),y=rng.randint(-30,30),
                      dimensions=[rng.randint(4,12)+.25])
        yield 'trial_'+str(i),doc


def recorded(raw):
    """Build a second solid from decoded CGM tools, without using JSON dimensions."""
    import cadquery as cq
    regions = read_regions(raw)
    p,cgm,g = (regions[i].payload for i in (16,20,23))
    scopes,cells,_ = read_graph(g)
    by = {v.feature:v for v in scopes.values()}
    def tags(scope):
        return [int.from_bytes(cells[i].details[-5:-1],'little') for i in scope.nodes]
    solid = None
    for step in confirmed(p,g):
        sk,tool = by[step.sketch], by[step.operation]
        if len(sk.nodes)==4:
            faces = [cq.Face.makeFromWires(cq.Wire.makePolygon(poly,close=True))
                     for poly in check_solid(cgm,tool.body)]
            shape = cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        else:
            f = tags(tool)
            c = read_cylinder(cgm,sk.body,tool.body,None,tags(sk),[f[i] for i in (3,0,1,2)])
            shape = cq.Solid.makeCylinder(c['radius'],c['height'],(*c['center'],0))
        need(shape.isValid() and len(shape.Solids())==1,'invalid decoded tool')
        need(step.kind in ('Pad', 'Pocket'), 'unsupported CGM operation')
        if solid is None:
            need(step.kind == 'Pad', 'initial Pad required')
            solid = shape
        else:
            solid = solid.fuse(shape) if step.kind == 'Pad' else solid.cut(shape)
        need(solid.isValid() and len(solid.Solids())==1,'invalid stage')
        yield solid


def external(raw,design):
    from catpart.geometry.export import export_mesh_with_faces
    from catre.display_check import check
    summary,v,t,groups = export_mesh_with_faces(raw)
    mesh = summary['mesh']
    need(not summary['warnings'] and mesh['manifold'] and mesh['closed'] and mesh['oriented']
         and not mesh['boundary_edge_count'] and not summary['degenerate_triangle_count'],
         'reader reported damaged display')
    need((len(v),len(t),len(groups))==(208,420,15),'unexpected display complexity')
    def term(tri):
        (x,y,z),(a,b,c),(d,e,f) = [v[i] for i in tri]
        return x*(b*f-c*e)-y*(a*f-c*d)+z*(a*e-b*d)
    volume = sum(map(term,t))/6
    ops = design.operations
    plate,window = [design.sketches[o.sketch].dimensions for o in ops[:2]]
    expected = plate[0]*plate[1]*ops[0].length-window[0]*window[1]*ops[1].length
    # Compare against 48-gons, not exact circles. Also check location, which volume cannot see.
    for op in ops[2:]:
        sk = design.sketches[op.sketch]
        radius, = sk.dimensions
        expected -= 24*radius**2*sin(tau/48)*op.length
        for z in (0,op.length):
            rim = [(x,y) for x,y,h in v if abs(h-z)<1e-5 and
                   abs(((x-sk.x)**2+(y-sk.y)**2)**.5-radius)<1e-4]
            need(len(rim)==48,'reader rim differs from source placement')
    need(abs(volume-expected)<.1,'reader volume mismatch')
    r = read_regions(read_regions(raw)[36].payload)
    probe = check(r[12].payload,r[13].payload)
    return dict(vertices=len(v),triangles=len(t),groups=len(groups),warnings=summary['warnings'],
                display_mm3=round(volume,5),polygon_target_mm3=round(expected,5),
                normals_checked=probe['normal_matches'], **mesh)


def ranges(raw):
    r = read_regions(raw)
    spec,cgm = r[16].payload,r[20].payload
    book = objects(cgm)
    rosters = []
    for frame in allocations(cgm):
        if frame.kind==97:
            ids,ctrl = counted(frame.tag,book[frame.tag][1])
            if len(ids)>6:
                rosters.append(dict(count=len(ids),control=ctrl.hex(),span=[frame.start,frame.end]))
    return dict(regions={i:[r[i].offset,r[i].offset+len(r[i].payload)] for i in (16,20,23,36)},
                profiles=[dict(serial=row.serial,span=[row.offset,row.end])
                          for row in parse(spec).rows if row.kind=='2DCircle'], shells=rosters)


def run(output=None):
    import cadquery as cq
    if output:
        output.mkdir(parents=True,exist_ok=False)
    report = dict(cadquery=cq.__version__,reader_pin='231d15444908726dcb8db1e288e9b5adbe409f4b',
                  catia_tested=False,cases=[])
    for i,(name,doc) in enumerate(samples()):
        uid = Identity(1797680000+i,42000+i)
        text = json.dumps(doc,indent=2)+'\n'
        design = parse_design(text)
        raw,row = compile_design(design,uid)
        decoded,_ = inspect(raw)
        need(compile_design(decoded,uid)[0]==raw,'resolved recompile drift')
        spec = read_regions(raw)[16].payload
        row.update(case=name,source=doc,reader=external(raw,design),ranges=ranges(raw),
                   ranks=[equations(spec,k)['rank'] for k in (15,55)],occt=[])
        for j,solid in enumerate(recorded(raw)):
            ops = design.operations[:j+1]
            ref = Design([design.sketches[o.sketch] for o in ops],ops).reference()
            error = delta(solid,ref)
            need(error<1e-6 and abs(solid.Volume()-ref.Volume())<1e-6,'stage delta')
            if j:
                need(abs(solid.Volume()-row['stages'][j-1]['expected_mm3'])<1e-6,'volume')
            row['occt'].append(dict(volume_mm3=round(solid.Volume(),8),delta_mm3=round(error,10)))
        if i==0:
            baseline,base_spec,base_uid = solid,spec,uid
        if name=='K9_MoveA':
            diff = delta(baseline,solid)
            need(abs(solid.Volume()-baseline.Volume())<1e-6 and abs(diff-2*pi*8**2*24)<1e-6,
                 'equal-volume control')
            report['moved_difference_mm3'] = round(diff,8)
        if name=='swap_order':
            swapped,_ = compile_design(design,base_uid)
            need(delta(baseline,solid)<1e-6 and read_regions(swapped)[16].payload!=base_spec
                 and abs(row['occt'][2]['volume_mm3']-report['cases'][0]['occt'][2]['volume_mm3'])>1,
                 'commuting cuts')
            report['swapped_order_same_shape'] = True
        if output and name.startswith('K9'):
            path = output/(name+'.step')
            cq.exporters.export(solid,str(path))
            back = cq.importers.importStep(str(path)).val()
            need(back.isValid() and len(back.Solids())==1 and delta(back,ref)<1e-6,'STEP readback')
            (output/(name+'.json')).write_text(text)
            (output/(name+'.CATPart')).write_bytes(raw)
        report['cases'].append(row)
    return report


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--examples',type=Path,help='new directory for four complete example sets')
    args = cli.parse_args()
    print(json.dumps(run(args.examples),indent=2,allow_nan=False))
