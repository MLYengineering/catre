"""H-140. Lift the top and the R5 exit in the stored display of the H-055 plate."""
from math import dist, hypot
from struct import pack

from catre.cgm_check import counted, objects, payload
from catre.check_document import read_regions
from catre.scope import count, need, read_graph, unpack
from examples.interop.mesh_centroid import measure
from tools import combine139, display90, display136, mesh136

CENTERS = (combine139.SOURCE, combine139.TARGET)
CORNERS = {(x, y) for x in (-90, 90) for y in (-50, 50)}


def _top(points, height):
    top = {i for i, v in enumerate(points) if v[2] == height}
    xy = {points[i][:2] for i in top}
    need(len(top) == len(xy) == 16 and CORNERS <= xy, 'incomplete top or rim')
    center, = [c for c in CENTERS if all(abs(dist(p, c)-5) < 1e-5 for p in xy-CORNERS)]
    need(all(-1e-5 <= p[2] <= height for p in points), 'stock height')
    # Reuse the two-ring check at H-136's reference height. It checks seam angles too.
    slots = mesh136._rings([(x, y, mesh136.HEIGHT if z == height else z)
                            for x, y, z in points], center)
    return top, center, set(slots)


def _nodes(scene, inner):
    """The root has three axis groups and a part containing extra Hole children."""
    need(scene[:2] == b'\xa3\xff' and count(scene, 2) == len(scene)-2 and
         count(scene, 47) == 4 and inner+2+count(scene, inner+2) == len(scene)-4,
         'scene frames')
    part = 7+47
    for _ in range(3):
        axis = part+45
        size, = unpack(scene, axis+2, 'i')
        need(scene[axis:axis+2] == b'\x64\xff' and size == -102, 'axis group')
        part = axis+1-size+2
    need(count(scene, part+30) == 3 and count(scene, part+40) == 6 and
         count(scene, inner-5) == 1, 'part or feature children')
    return 7, part, inner-45, inner+7


def _plan(raw, old, new):
    """Derive scalar sites from the tagged shell and its nested scene graph."""

    need((old, new) in ((25, 27), (27, 25)), 'unsupported height')
    from catre.display_check import records
    outer = read_regions(raw)
    nested = read_regions(outer[36].payload)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    h, s, r = (outer[36].offset+nested[i].offset for i in (9, 12, 13))
    changes = {}

    def field(at, a, b, fmt='<f'):
        need(at not in changes and raw[at:at+4] == pack(fmt, a), 'display scalar mismatch')
        changes[at] = pack(fmt, b)

    need(len(header) == 63 and dist(unpack(header, 27, '6f'), (-90, -50, 0, 90, 50, old)) < 1e-6,
         'stock bounds')
    field(h+47, old, new)
    sag, = unpack(header, 11, 'f')

    def radius(z):
        return hypot(90+sag/2, 50+sag/2, (z+sag)/2)

    need(scene.count(b'\x95\xff') == 1, 'ambiguous display body')
    inner = scene.index(b'\x95\xff')
    for p in _nodes(scene, inner):
        field(s+p+10, radius(old), radius(new))
        field(s+p+26, old/2, new/2)

    book = objects(outer[20].payload)
    body = [v for v in read_graph(outer[23].payload)[0].values() if v.flag][-1].body
    need(count(scene, inner+37) == body, 'display body')
    for kind in (91, 101, 96):
        (body,), _ = counted(body, payload(book, body, kind))
    roster, _ = counted(body, payload(book, body, 97))
    uses, vertices = display90.incidence(book, roster)
    surfaces, edges, tags, end = records(reps)
    need([v[0] for v in surfaces] == sorted(roster) and tags == vertices, 'display roster')
    points, fields, p = display90._coordinates(scene, inner+41)
    top, center, rim = _top(points, old)
    for i in top:
        at, size = fields[i]
        need(size == 1, 'expected Z-only code')
        field(s+at, old, new)

    faces, p = display90._facets(scene, p, len(points))
    q = 14
    sides = walls = caps = 0
    for (tag, chart, _), ranks in zip(surfaces, faces, strict=True):
        q += 32 if chart else 8
        if ranks & top:
            dx, dy, dz = unpack(reps, q+12, '3f')
            if ranks == top:
                need(not chart and (dx, dy, dz) == (90, 50, 0), 'upper face')
                caps += 1
                field(r+q+8, old, new)
                field(r+q+32, old, new)
            else:
                if chart:
                    support = counted(tag, payload(book, tag, 95))[0][0]
                    axis = unpack(payload(book, support, 40), 0, '2d')
                    need(chart[:2] == axis == center and abs(chart[2]-.1) < 1e-6 and
                         chart[3:] == (0, 0, 5) and len(ranks & top) == 7 and
                         len(ranks) == 14 and ranks <= rim, 'through chart')
                    bounds = unpack(reps, q, '10f')
                    spans = [(min(a), max(a)) for a in zip(*(points[i][:2] for i in ranks))]
                    need(dist(bounds[:2], [(lo+hi)/2 for lo, hi in spans]) < 1e-5 and
                         dist(bounds[3:5], [(hi-lo)/2 for lo, hi in spans]) < 1e-5 and
                         bounds[6:8] == center, 'through bounds')
                    span = 5
                    walls += 1
                else:
                    need(len(ranks) == 4 and len(ranks & top) == 2 and
                         (dx, dy) in ((90, 0), (0, 50)), 'exterior wall')
                    span = hypot(dx, dy)
                    sides += 1
                for delta in (8, 20, 32):
                    field(r+q+delta, old/2, new/2)
                field(r+q+36, hypot(span, old/2), hypot(span, new/2))
        q += 41
    need((sides, walls, caps) == (4, 2, 1), 'top incidence')

    paths, p = display136._edges(scene, p, edges, faces, uses)
    arcs = 0
    covered, tips = set(), set()
    for _, curve, _, ranks in paths:
        if curve and rim.intersection(ranks):
            upper = bool(top.intersection(ranks))
            need(set(ranks) <= (rim & top if upper else rim - top) and
                 len(set(ranks)) == len(ranks) == 7 and curve[:2] == center and
                 abs(curve[2] - (old if upper else 0)) < 1e-5 and curve[3] == 5, 'rim arc')
            covered.update(ranks)
            arcs += 1
            if upper:
                field(r+q+17, old, new, '>f')
        tips.update(points[i] for i in (ranks[0], ranks[-1]) if i in top)
        q += 27 if curve else 11
    need(q == end and len(tips) == 6 and scene[p:p+3] == bytes((1, 6, len(tags))),
         'vertex pool')
    p += 3
    for _ in tags:
        xyz = unpack(scene, p+3, '3f')
        need(scene[p:p+3] == bytes((5, 8, 1)) and xyz in points, 'vertex sample')
        if xyz[2] == old:
            need(xyz in tips, 'unexpected top endpoint')
            tips.remove(xyz)
            field(s+p+11, old, new)
        p += 15
    need(not tips and arcs == 4 and covered == rim, 'display coverage')
    return changes


def rebuild(raw: bytes, old: float, new: float) -> bytes:
    """Change only region 36, retaining the cylinder's fixed 0.1 mm chart origin."""
    out = bytearray(raw)
    for at, data in _plan(raw, old, new).items():
        out[at:at+4] = data
    return bytes(out)


def verify(before, after, old, new):
    """Check all display words and independently decode the two triangle meshes."""
    from catpart.geometry.export import export_mesh_with_faces

    need(read_regions(rebuild(before, old, new))[36] == read_regions(after)[36] and
         read_regions(rebuild(after, new, old))[36] == read_regions(before)[36],
         'display mismatch')
    left, points, tris, _ = export_mesh_with_faces(before)
    right, lifted, faces, _ = export_mesh_with_faces(after)
    top, center, _ = _top(points, old)
    need(_top(lifted, new)[1] == center, 'moved center')
    need(tris == faces and [(x, y, new if i in top else z)
                             for i, (x, y, z) in enumerate(points)] == lifted, 'mesh mismatch')
    quality = right['quality']
    warnings = [w['class'] for w in right['warnings']]
    pins = quality['dup_pin_loops']
    need(left['quality'] == quality and warnings == ([mesh136.DUP_PIN] if pins else []) and
         quality['status'] == ('inferred' if pins else 'complete') and
         not any(quality[k] for k in ('declined_total', 'filtered_degenerate',
                                      'inferred_grid_meshes', 'untrimmed_bspline_surfaces')) and
         not right['degenerate_triangle_count'] and
         all(right['mesh'][k] for k in ('manifold', 'closed', 'oriented')), 'mesh quality')
    a, b = measure(points, tris), measure(lifted, faces)
    # A regular dodecagon with circumradius 5 has area 75 mm².
    gain = b['volume_mm3']-a['volume_mm3']
    need(abs(gain-(180*100-75)*(new-old)) < .001, 'display volume gain')
    return dict(vertices=len(lifted), moved=len(top), triangles=len(faces),
                volume_mm3=round(b['volume_mm3'], 6), gain_mm3=round(gain, 6),
                warnings=warnings, dup_pin_loops=pins)
