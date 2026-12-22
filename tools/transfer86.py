"""Cross-check a native thickness edit with cylinder trims and a separate display reader."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import atan2, fsum, hypot, isclose, pi
from pathlib import Path

from catre.scope import need
from tools import k511
from tools.bore56 import trims
from tools.revisions85 import PAIRS

# Independent construction script, in mm. Each key is (x, y, radius).
THROUGH = (0, -20, 10)
FIXED = {(-45,-20,12):9, (38,15,22):14, (38,15,8):14, (-35,25,8):6, (-5,25,8):6}
CONTROL = Path(__file__).resolve().parents[1]/'examples/native/K5_9.CATPart'


def walls(raw, height):
    rows = trims(raw)
    expected = {**FIXED, THROUGH:height}
    actual = {(*w['xy'],w['radius']):w for w in rows}
    need(len(actual)==len(rows) and actual.keys()==expected.keys(), 'cylinder geometry')
    for key, depth in expected.items():
        need(actual[key]['trim_z']==[0,depth], 'cylinder limit')
    return {f'{x},{y},r{r}':dict(tag=w['tag'], allocation=w['allocation'],
                                  trim=w['trim_z'], domain=w['domain_z'])
            for (x,y,r),w in sorted(actual.items())}


def predict(points):
    """Distinguish the through rim from the exterior using the source mesh alone."""
    top = [(x,y) for x,y,z in points if z==25]
    corners = {(x,y) for x in (-75,75) for y in (-50,50)}
    need(corners<=set(top) and len(top)==len(set(top)), 'exterior')
    cx,cy,r = THROUGH
    ring = [(x-cx,y-cy) for x,y in top if (x,y) not in corners]
    need(len(ring)>=3 and all(abs(hypot(x,y)-r)<1e-5 for x,y in ring), 'through rim')
    ring.sort(key=lambda xy: atan2(xy[1],xy[0]))
    area = fsum(x*v-y*u for (x,y),(u,v) in zip(ring,ring[1:]+ring[:1]))/2
    need(0<area<=pi*r*r+1e-4, 'rim area')
    expected = [(x,y,31 if z==25 else z) for x,y,z in points]
    return expected, len(ring), 6*(150*100-area)


def check_mesh(plan, faces, points, triangles):
    expected,_,_ = plan
    need(expected==points, 'vertex prediction')
    need(faces==triangles, 'triangle prediction')


def audit(folder):
    from catpart.geometry.export import export_mesh_with_faces
    from catpart.diff.version_diff import diff_versions

    def load(pair,i):
        digest = PAIRS[pair][i]
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest, 'development digest')
        return raw

    first = load('version',0)
    _,points,faces,_ = export_mesh_with_faces(first)
    plan = predict(points)
    before = walls(first,25)
    second = load('version',1)
    after = walls(second,31)
    _,target,triangles,_ = export_mesh_with_faces(second)
    check_mesh(plan,faces,target,triangles)
    delta = diff_versions(first,second).to_dict()['geometry']['volume_delta']
    need(isclose(delta,plan[2],abs_tol=1e-6,rel_tol=0), 'faceted volume')

    def unchanged(a,b):
        left,right = [export_mesh_with_faces(raw)[1:3] for raw in (a,b)]
        need(left[0] and left[1] and left[0]==right[0] and Counter(left[1])==Counter(right[1]),
             'different vertices or oriented triangles')
        return dict(vertices=len(left[0]),triangles=len(left[1]),
                    reordered_positions=sum(u!=v for u,v in zip(left[1],right[1],strict=True)))

    stale = unchanged(load('plate',0),load('plate',1))
    original, candidate = CONTROL.read_bytes(), k511.build()[0]
    example = unchanged(original,candidate)
    report = diff_versions(original,candidate).to_dict()
    for key in ('features','parameters'):
        group = report[key]
        need(group['status']=='ok' and not any(v for k,v in group.items() if k!='status'),
             'different '+key)
    return dict(native_pair=PAIRS['version'],source_walls=before,target_walls=after,
                vertices=len(target),unchanged=sum(a==b for a,b in zip(points,target,strict=True)),
                moved_rim=plan[1],triangles=len(faces),
                target_z_counts={str(z):n for z,n in sorted(Counter(p[2] for p in target).items())},
                predicted_mesh_delta_mm3=round(plan[2],6),measured_mesh_delta_mm3=round(delta,6),
                analytic_delta_mm3=round(6*(150*100-pi*THROUGH[2]**2),6),
                stale_pair_unchanged=stale, k59_k511_unchanged=example, native_edit_tested=False)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(audit(cli.parse_args().directory),indent=2))
