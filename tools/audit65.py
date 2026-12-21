"""K16 comparison with the R21 dev pair, CAAclean, STEP and display readers."""
from hashlib import sha256
import json
from math import pi, sin
from pathlib import Path
import shutil
import sys
from struct import pack, unpack
from tempfile import TemporaryDirectory

from catre.scope import need
from examples.interop import k16_caa, k16_radius, mesh_centroid
from tools.centroid62 import vtk_volume
from tools.k16 import CASES, build, check, metric, Experiment
from tools.reader_check import inspect_step, run, screen
from tools.roster48 import DEV


def source(folder):
    samples = {}
    for digest,_,_ in DEV[3:5]:
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'input hash')
        e = Experiment(raw)
        holes = sorted(e.group('Hole'))
        states = [metric(e,i) for i in holes]
        need([v and v['name'] for v in states]==[None,None,None,'M10',None],'thread selection')
        keys = ('ThreadDepth','DiameterThread','Pas')
        triples = [[e.nodes[e.fields(i)[k]].value for k in keys] for i in holes[-2:]]
        need(triples[0]==triples[1]==[10,10,1.5],'smooth neighbour')
        samples[digest] = dict(holes=holes,states=states,last_two_mm=triples)
    return samples


def audit(folder):
    import cadquery as cq
    from catpart.geometry.export import export_mesh_with_faces
    exe = shutil.which('cadmpeg')
    need(exe,'cadmpeg required')
    dev = source(folder)
    results = {}
    # Geometry targets specified independently of decoded EA values.
    targets = dict(base=(40,8.376,15),longer_thread=(40,8.376,15),deeper=(40,8.376,17),
                   shifted=(35,8.376,15),m8=(40,6.647,15),m12=(40,10.106,15))
    with TemporaryDirectory() as tmp:
        for name,b in CASES.items():
            raw = build(name)
            row = check(raw)
            need(row['bore_mm']==vars(b) and all(v['states'][3]['signature']==row['metric']['signature']
                 for v in dev.values()),'native closure or input mismatch')
            x,d,h = targets[name]
            stock = cq.Workplane('XY').box(180,100,25,centered=(True,True,False))
            tool = cq.Workplane('XY',origin=(x,-25,-1)).circle(d/2).extrude(h+1)
            target = Path(tmp)/(name+'.step')
            cq.exporters.export(stock.cut(tool).val(),str(target))
            path = Path(tmp)/(name+'.CATPart')
            path.write_bytes(raw)
            result = screen(path,exe,reference=target)
            need(result['geometry']=='one_valid_step_solid','invalid solid '+name)
            # Retain exact failures. Test the separate binary32 prediction against
            # both cylindrical surfaces of the actual translation.
            radius, = unpack('<f',pack('<f',d/2))
            converted = Path(tmp)/(name+'-converted.step')
            rewrite = Path(tmp)/(name+'-rewrite.step')
            for src,dst in ((path,converted),(target,rewrite)):
                proc = run([exe,'convert','--limits','service',str(src),'-o',str(dst)])
                need(proc.returncode==0,'translation failure')
            probe = k16_radius.compare(raw,converted.read_text('ascii'),row)
            _,control = inspect_step(rewrite)
            radii = [f._geomAdaptor().Radius() for f in control.Faces() if f.geomType()=='CYLINDER']
            need(radii==[d/2],'STEP to STEP control')
            rounded = Path(tmp)/(name+'-binary32.step')
            cylinder = cq.Workplane('XY',origin=(x,-25,-1)).circle(radius).extrude(h+1)
            cq.exporters.export(stock.cut(cylinder).val(),str(rounded))
            trial = screen(path,exe,reference=rounded)
            need(trial['geometry']=='one_valid_step_solid' and probe['matches_binary32'],
                 'unexpected STEP radius '+name)
            def comparison(item):
                return {k:v for k,v in item['reference'].items() if k!='sha256'}
            _,vertices,triangles,groups = export_mesh_with_faces(raw)
            mesh = mesh_centroid.measure(vertices,triangles)
            vtk = vtk_volume(raw)
            expected = 450000-24*sin(pi/24)*(d/2)**2*h
            need(abs(vtk-mesh['volume_mm3'])<1e-5 and abs(vtk-expected)<.01,'mesh volume')
            caa = k16_caa.compare(row)
            need(caa['pilot']==caa['smooth_same_pilot'] and caa['pilot']['status']=='verified'
                 and len(caa['pilot']['body'])==2 and caa['pilot']['bottom']==['floor']
                 and all(caa[k]['status']!='verified' for k in ('nominal_as_pilot','thread_as_bore_depth')),
                 'unexpected CAAclean result')
            row.update(caa=caa,mesh=mesh,vtk_mm3=vtk,groups=len(groups),solid=result['occt'],
                       cadmpeg=result['cadmpeg'],radius_probe=probe,step_control_mm=radii,
                       exact=comparison(result),binary32=comparison(trial))
            results[name] = row
        wrong = screen(Path(tmp)/'base.CATPart',exe,reference=Path(tmp)/'deeper.step')
        delta = wrong['reference']['symmetric_difference_mm3']
        need(not wrong['reference']['match'] and abs(delta-2*pi*4.188**2)<1e-5,'wrong solid')
    return dict(dev=dev,cases=results,wrong_depth_mm3=delta)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
