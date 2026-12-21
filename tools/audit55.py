"""Reproduce the mixed-history comparison on the five pinned H-048 dev inputs."""
import argparse
from hashlib import sha256
import json
from math import dist, pi, tau
from pathlib import Path

from catre.lineage import attribute
from catre.scope import need
from tools.bridge49 import NATIVE, paths
from tools.mixed55 import Experiment, UNSUPPORTED, numbers, observe
from tools.roster48 import DEV


def plate(e, records):
    """Fixture-level analytic check under documented XY and limit assumptions."""
    pad, *holes, pocket = records
    need(pad['kind'] == 'Pad' and pocket['kind'] == 'Pocket' and
         all(r['kind'] == 'Hole' for r in holes), 'plate family')
    op = pad['operation']['ea']
    limit = e.fields(op)['EndLimit']
    need(e.owners[limit] == op and attribute(e.s, e.rows[op], e.w, 'EndLimit')[0] ==
         e.node(limit, 'Limit').ident, 'plate limit')
    slot = e.fields(limit)['Length']
    need(e.owners[slot] == limit and e.fields(limit)['_FtrList'].count(slot) == 1, 'length roster')
    dim = e.node(slot, 'LENGTH')
    stored, tag = attribute(e.s, e.rows[limit], e.w, 'Length')
    binding = dict(ea=slot, stored_oid=stored, target_oid=dim.ident, tag=tag,
                   agreement=stored == dim.ident)
    height = dim.value
    need(height > 0 and dim.role == 'Length', 'height')
    group = e.groups[pad['sketch']['ea']]
    pts = {i: tuple(e.point(i)['xy']) for i in group if e.rows[i].kind == '2DPoint'}
    edges = [e.fields(i) for i in group if e.rows[i].kind == '2DLine']
    xs = sorted({x for x, y in pts.values()})
    ys = sorted({y for x, y in pts.values()})
    need(len(xs) == len(ys) == 2 and len(edges) == 4, 'rectangle bounds')
    corners = [(xs[0],ys[0]), (xs[1],ys[0]), (xs[1],ys[1]), (xs[0],ys[1])]
    need({(pts[v['StartPoint']], pts[v['EndPoint']]) for v in edges}
         == set(zip(corners, corners[1:]+corners[:1])), 'rectangle edges')
    i, = [j for j in e.groups[pocket['sketch']['ea']] if e.rows[j].kind == '2DCircle']
    data, base = e.value(i)
    tag = bytes.fromhex('d53de8e407378881')
    need(data.count(tag) == 1, 'circle packet')
    idx = data.index(tag)+len(tag)
    (cx, cy, zero, radius, start, end), size = numbers(data[idx:], 6)
    need((zero, start, end) == (0, 0, tau) and data[idx+size:idx+size+2] == b'\xe7\xfe',
         'full circle')
    length = e.length(e.link(pocket['operation']['ea'], 'EndLimit', 'Limit'), 'Length', 'Depth')
    width, breadth = xs[1]-xs[0], ys[1]-ys[0]
    cuts = [([cx,cy], radius, length['mm'])]
    for h in holes:
        xy, r, depth = h['point']['xy'], h['diameter']['mm']/2, h['length']['mm']
        cuts.append((xy,r,depth))
        if 'counterbore_depth' in h:
            cuts.append((xy,h['counterbore_diameter']['mm']/2,h['counterbore_depth']['mm']))
    # Only the documented coaxial shoulder may share its center.
    sites = {}
    total = 0
    for (x,y), r, d in cuts:
        need(0 < d <= height and 0 < r < min(x-xs[0], xs[1]-x, y-ys[0], ys[1]-y),
             'outside plate')
        inner = sites.get((x,y), 0)
        need(inner < r, 'cut order')
        total += pi*(r*r-inner*inner)*d
        sites[x,y] = r
    need(len(sites) == len(holes)+1 and all(dist(a,b) > sites[a]+sites[b]
         for a in sites for b in sites if a != b), 'overlap')
    short, = [h for h in holes if len(h['section_points']) == 2]
    # The fixture producer documents Up To Last. Do not infer this from shape alone.
    same = short['length']['mm'] == height
    return dict(plate_candidate_mm=[width,breadth,height], height_offset=e.base+dim.payload,
                height_binding=binding,
                pocket=dict(center_mm=[cx,cy], radius_mm=radius, depth=length,
                            circle_slots=[base+idx,base+idx+size]),
                documented_through_length_matches_stock=same,
                conditional_volume_mm3=round(width*breadth*height-total,9) if same and binding['agreement'] else None)


def run(directory):
    results = []
    for digest, release, _ in DEV:
        raw = (directory/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'development input hash mismatch')
        try:
            before = len(paths(raw)['paths'])
        except UNSUPPORTED as exc:
            before = str(exc)
        result = dict(release=release, h049=before, **observe(raw))
        if result.get('hole_pairs'):
            result['fixture_check'] = plate(Experiment(raw), result['records'])
        results.append(result)
    examples = {}
    for name in ('K5_7', 'K5_9'):
        raw = (NATIVE/(name+'.CATPart')).read_bytes()
        now = observe(raw)
        examples[name] = dict(h049=len(paths(raw)['paths']), h055=now['paths'])
    return dict(schema='catre-mixed-r21-v1', examples=examples, dev=results)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(run(cli.parse_args().directory), indent=2, allow_nan=False))
