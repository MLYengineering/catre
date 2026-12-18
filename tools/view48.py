"""Generate the K9 page data from the four audited CATPart and STEP pairs."""
import argparse
from hashlib import sha256
import json
from math import atan2, cos, degrees, sin
from pathlib import Path

from catre.scope import need
from tools.audit48 import SOURCE


def tessellate(shape):
    vertices, triangles = shape.tessellate(.04,.18)
    return [[list(map(lambda x: round(x,5),v.toTuple())) for v in vertices],triangles]


def build(folder):
    import cadquery as cq
    from catpart.geometry.export import export_mesh_with_faces

    cases = json.loads((SOURCE.parents[2]/'state/h048.json').read_text())['cases']
    out = []
    for case in cases[:4]:
        name,doc = case['case'],case['source']
        raw = (folder/(name+'.CATPart')).read_bytes()
        need(sha256(raw).hexdigest()==case['sha256'],'unexpected CATPart')
        _,vertices,triangles,_ = export_mesh_with_faces(raw)
        full = [[[round(float(v),5) for v in point] for point in vertices],triangles]
        solid = cq.importers.importStep(str(folder/(name+'.step'))).val()
        need(solid.isValid() and abs(solid.Volume()-case['occt'][-1]['volume_mm3'])<1e-5,
             'unexpected STEP')
        _,_,a,b = doc['sketches']
        angle = atan2(b['y']-a['y'],b['x']-a['x'])
        offset = cos(angle)*a['y']-sin(angle)*a['x']
        aligned = solid.rotate((0,0,0),(0,0,1),-degrees(angle)).translate((0,-offset,0))
        section = aligned.intersect(cq.Solid.makeBox(300,150,80,(-150,-150,-10)))
        need(section.isValid() and len(section.Solids())==1,'invalid section')
        stock = case['stock']
        out.append(dict(name=name,stock=[stock[k] for k in ('width','depth','height')],
                        d=stock['height']-doc['operations'][1]['roof_mm'],doc=doc,
                        volume=round(solid.Volume(),3),geometry=[full,tessellate(section)]))
    return 'const plates = '+json.dumps(out,separators=(',',':'),allow_nan=False)+';'


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    print(build(cli.parse_args().folder))
