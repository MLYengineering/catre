"""H-142. Move a K20 display rim and retriangulate only its two incident caps."""
from math import atan2, cos, sin, tau
from struct import pack, pack_into

from catre.archive import Entry, pack as archive
from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display import as_fans, floats
from catre.display_check import records
from catre.display_mesh import circular_cap, f32, normal
from catre.scope import need, read_graph, unpack
from tools import display90, display136, display141


def _replace(regions, replacements, nested):
    entries = [Entry(r.name, r.parent, replacements.get(i, r.payload) if r.kind == 2 else None,
                     r.marker) for i, r in regions.items()]
    return archive(entries, regions[2].name, 0, nested=nested,
                   region_stamps={i: r.times for i, r in regions.items()})


def _sample(point, source, target):
    # Re-quantize once. Translation of a rounded XY can miss by one binary32 step.
    x, y, z = point
    k = round(48*atan2(y-source[1], x-source[0])/tau) % 48
    u, v = cos(k*tau/48), sin(k*tau/48)
    if k % 24 == 0:
        u, v = round(u), round(v)
    need(point == f32((source[0]+5*u, source[1]+5*v, z)), 'unexpected rim sample')
    return f32((target[0]+5*u, target[1]+5*v, z))


def _cap(book, tag, reverse, edges, points):
    """Trace the CGM cycles in their own order, including the fixed Pocket rim."""
    contours = []
    for _, loop in face_cycles(book, tag):
        ring = []
        for edge, _, _, _, direction in loop:
            path = edges[edge]
            oriented = path if direction == 7 else path[::-1]
            ring.extend(points[i] for i in oriented[:-1])
        contours.append(ring[::-1] if reverse else ring)
    need(list(map(len, contours)) in ([4, 48], [4, 48, 48]), 'unexpected cap')
    fans = as_fans(circular_cap(contours), limit=64)
    need(fans and max(map(len, fans)) < 255, 'unsupported cap runs')
    rank = {xyz: i for i, xyz in enumerate(points)}
    strip = [p for fan in fans for p in fan]
    return (pack('<4BI', 1, 76, len(fans), 255, len(strip)) + floats(*normal(*strip[:3]))
            + bytes(map(len, fans)) + bytes(rank[v] for v in strip))


def _runs(scene, start, roster):
    p = start+9
    for tag in sorted(roster):
        lead, kind, n, marker, words = unpack(scene, p, '4BI')
        need((lead, marker) == (1, 255) and kind in (66, 74, 76), 'facet encoding')
        end = p+(8 if kind == 66 else 20)+n+words
        yield tag, kind, p, end
        p = end


def rebuild(raw, model, source, target, height):
    """Retain the sample ranks, normal codes and every unaffected surface strip."""
    display141._plan(raw, height, 27 if height == 25 else 25)
    outer = read_regions(model)
    nested = read_regions(outer[36].payload)
    scene, reps = (bytearray(nested[i].payload) for i in (12, 13))
    surfaces, edges, vertices, vertex_at = records(reps)
    book = objects(outer[20].payload)
    body = [s for s in read_graph(outer[23].payload)[0].values() if s.flag][-1].body
    for kind in (91, 101, 96):
        (body,), _ = counted(body, payload(book, body, kind))
    roster, bits = counted(body, payload(book, body, 97))
    labels = sorted(roster)
    uses, tags = display90.incidence(book, roster)
    need([tag for tag, _, _ in surfaces] == labels and vertices == tags, 'display roster')
    inner = 7+2*47+45  # two group headers and the feature node, as in H-141
    points, fields, start = display90._coordinates(scene, inner+41)
    faces, p = display90._facets(scene, start, len(points))
    paths, p = display136._edges(scene, p, edges, faces, uses)
    need(len(points) == 200 and scene[inner+47] == 192, 'K20 sample count')
    q, moving, rims, caps = 14, set(), set(), set()
    for (tag, chart, _), ranks in zip(surfaces, faces, strict=True):
        if chart and chart[:2] == source:
            need(chart[2:] == (height/2, 0, 0, -5), 'unexpected wall')
            moving.update(ranks)
            pack_into('>2f', reps, q+8, *target)
            # The two half cylinders have separate sampled bounds.
            moved = [_sample(points[i], source, target) for i in ranks]
            center = [(min(ax)+max(ax))/2 for ax in zip(*moved)]
            for delta in (32, 56):
                pack_into('<2f', reps, q+delta, *center[:2])
        q += 73 if chart else 49
    for _, arc, pair, ranks in paths:
        if arc and arc[:2] == source:
            need(arc[2] in (0, height) and arc[3] == 5 and len(ranks) == 25,
                 'unexpected opening')
            cap, = [labels[i] for i in pair if not surfaces[i][1]]
            caps.add(cap)
            rims.update(ranks)
            pack_into('>2f', reps, q+9, *target)
        q += 27 if arc else 11
    need(q == vertex_at and len(caps) == 2 and rims == moving and len(moving) == 96,
         'missing through rim')
    translated = {points[i]: _sample(points[i], source, target) for i in moving}
    for i in sorted(moving):
        at, size = fields[i]
        points[i] = translated[points[i]]
        first = 3-size
        need(size and (not i or points[i-1][:first] == points[i][:first]),
             'rank compression changed')
        if size > 1:
            pack_into('<2f' if size == 3 else '<f', scene, at, *points[i][first:2])
    need(points[:192] == sorted(set(points[:192])), 'sample reorder required')
    written = 0
    for i in range(len(vertices)):
        off = p+6+15*i
        vertex = unpack(scene, off, '3f')
        if vertex in translated:
            pack_into('<2f', scene, off, *translated[vertex][:2])
            written += 1
    need(written == 4, 'seam vertex count')

    lines = {edge: path for edge, _, _, path in paths}
    mask = int.from_bytes(bits[:-2], 'little')
    # Replace from the end. A new fan count changes the frame and both catalogs.
    for tag, kind, lo, hi in reversed(list(_runs(scene, start, roster))):
        if tag in caps:
            need(kind == 76, 'expected a planar fan')
            flip = mask >> (4+roster.index(tag)) & 1
            scene[lo:hi] = _cap(book, tag, flip, lines, points)
    pack_into('<I', scene, inner+2, len(scene)-inner-6)
    pack_into('<I', scene, 2, len(scene)-2)
    display = _replace(nested, {12: bytes(scene), 13: bytes(reps)}, True)
    return _replace(outer, {36: display}, False)
