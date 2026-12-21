"""K15 evidence. Keep malformed records in memory. All dependencies run offline."""
import json
import shutil
from math import dist, hypot, pi, sin
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory

from catre.scope import need, read_graph
from examples.interop import k15_caa, k15_step, mesh_centroid
from tools.reader_check import screen
from tools.centroid62 import vtk_volume
from tools.k15 import CASES, Experiment, build, check, read_regions


def controls(raw):
    e = Experiment(raw)
    regions = read_regions(raw)
    _,cells,_ = read_graph(regions[23].payload)
    edits = {name:(e.base+e.nodes[i].payload,pack('<d',value)) for name,i,value in
             [('head_depth',79,7),('head_diameter',78,20),('depth',68,17),('diameter',72,12)]}
    edits['ancestor'] = (regions[23].offset+cells[111].offset+16,pack('<I',103))
    edits['binding'] = (e.base+e.rows[97].link_end-2,bytes([129+78]))
    edits['type'] = (e.base+e.rows[67].end-3,b'\x84')
    alt = read_regions(build('deeper_head'))
    for i,name in ((20,'solid'),(36,'display')):
        need(len(regions[i].payload)==len(alt[i].payload),'layout mismatch')
        edits[name] = (regions[i].offset,alt[i].payload)
    results = {}
    for name,(p,data) in edits.items():
        end = p+len(data)
        bad = raw[:p]+data+raw[end:]
        need(bad!=raw and len(raw)==len(bad),'ineffective control')
        try:
            check(bad)
        except (ValueError,KeyError) as err:
            results[name] = dict(replaced=[p,end],reason=str(err))
        else:
            raise ValueError('accepted '+name)
    return results


def translations(folder, exe):
    # Compare actual CATPart translations with independent design targets.
    step = k15_step.references(folder/'step')
    for case in CASES:
        path = folder/(case+'.CATPart')
        path.write_bytes(build(case))
        result = screen(path,exe,reference=folder/'step'/(case+'.step'))
        need(result['geometry']=='one_valid_step_solid' and result['reference']['match']
             and result['occt']['faces']==12,'STEP mismatch '+case)
        # STEP timestamps vary between exports. Record the input hash separately.
        step[case]['translation'] = dict(cadmpeg=result['cadmpeg'],solid=result['occt'],
            symmetric_difference_mm3=result['reference']['symmetric_difference_mm3'])
    wrong = screen(folder/'base.CATPart',exe,reference=folder/'step'/'deeper_head.step')
    delta = wrong['reference']['symmetric_difference_mm3']
    need(not wrong['reference']['match'] and abs(delta-112*pi)<1e-5,'wrong STEP control')
    return step,delta


def audit():
    from catpart.geometry.export import export_mesh_with_faces
    cases = {}
    exe = shutil.which('cadmpeg')
    need(exe, 'cadmpeg is required for translation checks')
    with TemporaryDirectory() as tmp:
        step,delta = translations(Path(tmp),exe)
    base = build('base')
    for case,b in CASES.items():
        raw = build(case)
        row = check(raw)
        need(row['bore_mm']==vars(b) and abs(row['analytic_mm3']-step[case]['volume_mm3'])<1e-5,
             'design mismatch')
        _,vertices,triangles,groups = export_mesh_with_faces(raw)
        mesh = mesh_centroid.measure(vertices,triangles)
        stock = {(i,j,z) for i in (-90,90) for j in (-50,50) for z in (0,25)}
        rims = set(vertices)-stock
        need(len(vertices)==200 and stock<=set(vertices) and len(groups)==12,'display layout')
        h,d = b.head_depth,b.depth
        for radius,lo,hi in [(b.head_diameter/2,0,h),(b.diameter/2,h,d)]:
            xy = {(x,y) for x,y,z in rims if abs(hypot(x-b.x,y-b.y)-radius)<1e-5}
            need(len(xy)==48 and all((x,y,lo) in rims and (x,y,hi) in rims for x,y in xy),
                 'incorrect paired rims')
        scale = 24*sin(pi/24)/4
        head,pilot = scale*b.head_diameter**2*h,scale*b.diameter**2*(d-h)
        volume = 450000-head-pilot
        center = [-b.x*(head+pilot)/volume,-b.y*(head+pilot)/volume,
                  (450000*12.5-head*h/2-pilot*(d+h)/2)/volume]
        vtk = vtk_volume(raw)
        need(abs(vtk-mesh['volume_mm3'])<1e-5 and abs(mesh['volume_mm3']-volume)<.01 and
             dist(center,mesh['centroid_mm'])<1e-5,'polygonal moments')
        comparison = k15_caa.compare(row)
        need([k for k,v in comparison.items() if v['all_six_connected']]==['complete'],
             'unexpected six-face match')
        row.update(caa=comparison,step=step[case],mesh=mesh,vtk_mm3=vtk,polygon_mm3=volume,
                   vertices=len(vertices),triangles=len(triangles),face_groups=len(groups))
        if case!='base':
            row['from_base'] = mesh_centroid.compare(base,raw)
        cases[case] = row
    return dict(cases=cases,controls=controls(base),wrong_step_mm3=delta,native_observations=[])


if __name__=='__main__':
    print(json.dumps(audit(),indent=2,allow_nan=False))
