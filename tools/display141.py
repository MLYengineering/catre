"""H-141. Raise the generated K20 display in memory, retaining the stored XY ranks."""
from math import dist, hypot
from struct import pack, unpack_from

from catre.centered import scene_links
from catre.cgm_check import counted, objects, payload
from catre.check_document import read_regions
from catre.scope import count, need, unpack
from tools import display90, display136

CORNERS = {(x, y) for x in (-90, 90) for y in (-50, 50)}
EPS = 1e-5  # mm at binary32 precision


def _plan(raw, old, new):
    """Return absolute four-byte sites without reconstructing the product or cache."""
    need((old, new) in ((25, 27), (27, 25)), 'unsupported display height')
    outer = read_regions(raw)
    nested = read_regions(outer[36].payload)
    header, scene, reps = (nested[i].payload for i in (9, 12, 13))
    h, s, r = (outer[36].offset+nested[i].offset for i in (9, 12, 13))
    changes = {}

    def field(at, a, b, fmt='<f'):
        need(at not in changes and raw[at:at+4] == pack(fmt, a), 'display scalar mismatch')
        changes[at] = pack(fmt, b)

    need(len(header) == 63 and unpack(header, 27, '6f') == (-90, -50, 0, 90, 50, old),
         'stock bounds')
    field(h+47, old, new)
    body = scene_links(scene, outer[23].payload, 94)['body']
    # K20 has two 47-byte group headers, a 45-byte feature and a framed body.
    feature = 7+2*47
    inner = feature+45
    need(inner+2+count(scene, inner+2) == len(scene)-4, 'body frame')
    for p in (7, 7+47, feature, inner+7):
        need(scene[p+1:p+10] == bytes.fromhex('0404fdff0000000100'), 'scene node')
        field(s+p+10, hypot(90, 50, old/2), hypot(90, 50, new/2))
        field(s+p+26, old/2, new/2)

    points, fields, p = display90._coordinates(scene, inner+41)
    faces, p = display90._facets(scene, p, len(points))
    top = {i for i, v in enumerate(points) if v[2] == old}
    xy = {points[i][:2] for i in top}
    need(len(xy) == len(top) == 52 and CORNERS <= xy, 'exit samples')
    for i in top:
        at, size = fields[i]
        need(size == 1, 'expected paired Z samples')
        field(s+at, old, new)

    book = objects(outer[20].payload)
    for kind in (91, 101, 96):
        (body,), _ = counted(body, payload(book, body, kind))
    roster, _ = counted(body, payload(book, body, 97))
    uses, vertices = display90.incidence(book, roster)
    need(reps[0] == 255 and count(reps, 1) == len(reps), 'representations frame')
    q = 14
    sides = caps = 0
    centers = []
    for tag, ranks in zip(sorted(roster), faces, strict=True):
        uid, size = unpack(reps, q, 'IH')
        need(uid == tag and size in (2, 26), 'display face')
        q += 6+size
        if ranks & top:
            bounds = unpack(reps, q, '10f')
            spans = [(min(a), max(a)) for a in zip(*(points[i] for i in ranks))]
            mid = tuple((lo+hi)/2 for lo, hi in spans)
            half = tuple((hi-lo)/2 for lo, hi in spans)
            need(dist(bounds[:9], mid+half+mid) < EPS, 'face bounds')
            if ranks == top:
                need(size == 2 and half == (90, 50, 0), 'stock upper cap')
                for delta in (8, 32):
                    field(r+q+delta, old, new)
                caps += 1
            else:
                if size == 26:
                    # Unlike the native example, these half-cylinders use mid-height
                    # charts and spheres centered on each sampled half-box.
                    chart = unpack_from('>6f', reps, q-24)
                    surface = counted(tag, payload(book, tag, 95))[0][0]
                    axis = unpack(payload(book, surface, 40), 0, '2d')
                    need(dist(chart[:2], axis) < EPS and chart[3:] == (0, 0, -5)
                         and len(ranks) == 50 and len(ranks & top) == 25
                         and all(abs(dist(points[i][:2], axis)-5) < EPS for i in ranks),
                         'through wall')
                    centers.append(chart[:2])
                    field(r+q-16, old/2, new/2, '>f')
                else:
                    need(len(ranks) == 4 and len(ranks & top) == 2 and
                         half[:2] in ((90, 0), (0, 50)), 'exterior wall')
                    sides += 1
                for delta in (8, 20, 32):
                    field(r+q+delta, old/2, new/2)
                field(r+q+36, hypot(*half), hypot(*half[:2], new/2))
        q += 41
    need((sides, caps, len(centers)) == (4, 1, 2) and centers[0] == centers[1],
         'missing top incidence')

    edges, offsets = [], {}
    for _ in uses:
        tag, size = unpack(reps, q+1, 'IH')
        need(reps[q] == 96 and size in (2, 18), 'edge descriptor')
        arc = unpack_from('>4f', reps, q+9) if size == 18 else None
        offsets[tag] = r+q+17
        q += size+9
        edges.append((tag, arc, unpack(reps, q-2, '2B')))
    paths, p = display136._edges(scene, p, edges, faces, uses)
    exit_rim, tips = set(), set()
    for tag, arc, _, ranks in paths:
        if arc and top.intersection(ranks):
            need(set(ranks) <= top and len(set(ranks)) == len(ranks) == 25 and
                 arc == (*centers[0], old, 5), 'exit arc')
            exit_rim.update(points[i][:2] for i in ranks)
            field(offsets[tag], old, new, '>f')
        tips.update(points[i] for i in (ranks[0], ranks[-1]) if i in top)
    need(exit_rim == xy-CORNERS and len(tips) == 6 and
         scene[p:p+3] == bytes((1, 6, len(vertices))), 'rim coverage')
    p += 3
    for tag in vertices:
        need(reps[q] == 84 and count(reps, q+1) == tag, 'vertex descriptor')
        xyz = unpack(scene, p+3, '3f')
        need(scene[p:p+3] == bytes((5, 8, 1)) and xyz in points, 'vertex sample')
        if xyz[2] == old:
            need(xyz in tips, 'unexpected endpoint')
            tips.remove(xyz)
            field(s+p+11, old, new)
        p += 15
        q += 7
    need(not tips and q == len(reps) and scene[p:-4] == display90.WRAP+bytes(1), 'vertex pool')
    return changes


def rebuild(raw: bytes, old: float, new: float) -> bytes:
    """Edit region 36 only. The caller handles K20 specifications and stored solids."""
    out = bytearray(raw)
    changes = _plan(raw, old, new)
    for at, word in changes.items():
        out[at:at+4] = word
    result = bytes(out)
    need(_plan(result, new, old).keys() == changes.keys(), 'changed display layout')
    return result
