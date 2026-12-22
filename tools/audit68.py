"""Cross-check solved positions with readback, display rims and VTK."""
from dataclasses import replace
import json
from math import dist, hypot, pi, sin
from pathlib import Path

from catre.construct import Block
from catre.product import Identity
from catre.scope import need
from examples.interop.mesh_centroid import measure
from tools import k16
from tools.centroid62 import vtk_volume
from tools.regen66 import checked

SOURCE = Path(__file__).resolve().parents[1]/'examples/regeneration/edge_m10.json'
# Direct target dimensions independently specified in mm.
CASES = dict(base=({},180,100,40,-25),
             move_x=({'right_gap':55},180,100,35,-25),
             move_y=({'bottom_gap':30},180,100,40,-20),
             wider=({'width':200},200,100,50,-25),
             longer=({'length':120},180,120,40,-35),
             centered=({'bottom_gap':50,'right_gap':90},180,100,0,0))


def audit():
    from catpart.geometry.export import export_mesh_with_faces
    source = json.loads(SOURCE.read_text())
    out = {}
    identity = Identity(1797811200,16001)
    for name,(edit,w,l,x,y) in CASES.items():
        raw,report = checked(source,identity,edit)
        direct = k16.create(Block(w,l,25),replace(k16.BASE,x=x,y=y),identity)
        need(raw==direct,'direct build disagreement')
        row = k16.check(raw)
        point = k16.Experiment(raw).run()['records'][1]['point']
        need(row['wall']['xy']==point['xy']==[x,y],'cylinder center')
        _,vertices,triangles,_ = export_mesh_with_faces(raw)
        stock = {(a,b,z) for a in (-w/2,w/2) for b in (-l/2,l/2) for z in (0,25)}
        rims = set(vertices)-stock
        xy = {(i,j) for i,j,z in rims}
        need(len(vertices)==104 and len(rims)==96 and len(xy)==48 and stock<=set(vertices)
             and all((i,j,0) in rims and (i,j,15) in rims for i,j in xy),'rim pairing')
        center = [(min(a)+max(a))/2 for a in zip(*xy)]
        need(dist(center,(x,y))<1e-5 and
             all(abs(hypot(i-x,j-y)-4.188)<1e-5 for i,j in xy),'rim coordinates')
        mesh = measure(vertices,triangles)
        removed = 24*sin(pi/24)*4.188**2*15
        volume = w*l*25-removed
        centroid = [-x*removed/volume,-y*removed/volume,12.5+5*removed/volume]
        vtk = vtk_volume(raw)
        need(abs(vtk-mesh['volume_mm3'])<1e-5 and abs(vtk-volume)<.01 and
             dist(centroid,mesh['centroid_mm'])<1e-5,'mesh moments')
        out[name] = dict(sha256=report['sha256'],edit=edit,affected=report['affected'],
                         pad=[w,l,25],point=point,cylinder=row['wall']['xy'],rim_center=center,mesh=mesh,vtk_mm3=vtk,
                         analytic_mm3=row['analytic_mm3'])
    return out


if __name__=='__main__':
    print(json.dumps(audit(),indent=2))
