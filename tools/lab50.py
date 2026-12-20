"""Rebuild the four viewer meshes from the exact pairs used by catpart-diff."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from catre.scope import need
from tools.bridge49 import ROOT, NATIVE
from catre.k59_edit import edit_radius


def build(folder):
    from catpart.geometry.export import export_mesh_with_faces
    baseline = (NATIVE/'K5_9.CATPart').read_bytes()
    shapes = []
    for n,raw,name in [(50,(folder/'K10.CATPart').read_bytes(),'a'),
                       (50,(folder/'K10_shift.CATPart').read_bytes(),'b'),
                       (49,baseline,'a'),(49,edit_radius(baseline,18),'b')]:
        report = json.loads((ROOT/f'state/h0{n}_parser.json').read_text())['version_diff']
        need(sha256(raw).hexdigest()==report['inputs'][name]['sha256'],'unexpected input')
        summary,v,t,g = export_mesh_with_faces(raw)
        m = report['geometry']['mesh_'+name]
        need(not summary['warnings'] and summary['mesh']['closed'] and
             (len(v),len(t),len(g))==(m['vertex_count'],m['triangle_count'],m['face_group_count']),
             'reader mismatch')
        vertices = [[round(c,6) for c in p] for p in v]
        # Highlight the controlled opening by its two rim circles.
        x,y,r = ((-78 if name=='a' else -63),-40,5) if n==50 else (0,0,15 if name=='a' else 18)
        rim = [i for i,(a,b,_) in enumerate(vertices) if abs((a-x)**2+(b-y)**2-r*r)<.001]
        need(len(rim)==(32 if n==50 else 96),'unexpected highlighted rim')
        shapes.append(dict(stock=[b-a for a,b in zip(m['bbox_min'],m['bbox_max'])],
                           volume=round(m['volume'],3),groups=len(g),geometry=[[vertices,t]],rim=rim))
    return 'const plates = '+json.dumps(shapes,separators=(',',':'),allow_nan=False)+';'


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    print(build(cli.parse_args().folder))
