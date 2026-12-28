"""H-136. Rebuild the H-135 split through Hole display in memory on one R21 plate."""
import argparse
from collections import defaultdict
import json
from math import dist, hypot, pi, sin, sqrt
from pathlib import Path
from struct import pack_into, unpack_from

from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display import WRAP
from catre.scope import count, need, read_graph, unpack
from tools import display90, mesh136, shift135

TARGETS = ((-25, -25), (-30, -20))
EPS = 1e-5


def _samples(scene, m, fields, moving, points, center):
    """Check that the two openings share XY words only with each other."""
    need(all(a == sorted(a) for a in (points[:m], points[m:])), 'point order')
    need(all(size for _, size in fields[:max(moving)+1]), 'aliased normal')
    end, size = fields[-1]
    normal = end+size*4+5
    masks = normal+2*count(scene, normal-4)
    for i, (p, size) in enumerate(fields):
        if size < 3:
            need((i in moving) == (i-1 in moving), 'prefix crosses wall')
        if i not in moving:
            continue
        need(i < m and size in (1, 3), 'unsupported rim code')
        x, y, z = points[i]
        need(abs(dist((x, y), center)-5) < EPS and min(abs(z), abs(z-25)) < EPS, 'rim sample')
        # This wall precedes any duplicate ranks in the normal band.
        flag = (scene[masks+i//2] >> (4*(i % 2))) & 15
        vec = [v/32767 for v in unpack(scene, normal+i*4, '2h')]
        need(flag < 6, 'normal mask')
        vec.insert(flag//2, (-1 if flag & 1 else 1)*sqrt(1-sum(v*v for v in vec)))
        need(dist(vec, ((center[0]-x)/5, (center[1]-y)/5, 0)) < .0001, 'wall normal')
        if size == 3:
            yield p


def _wall(reps, q, chart, samples, center):
    need(chart and chart[:2] == center and abs(chart[2]-.1) < EPS
         and chart[3:] == (0, 0, 5), 'wall chart')
    bounds = unpack(reps, q+32, '10f')
    spans = [(min(a), max(a)) for a in zip(*samples)]
    need(dist(bounds[:3], [(lo+hi)/2 for lo, hi in spans]) < EPS
         and dist(bounds[3:6], [(hi-lo)/2 for lo, hi in spans]) < EPS, 'half wall bounds')
    need(bounds[6:9] == (*center, 12.5) and abs(bounds[9]-hypot(5, 12.5)) < EPS,
         'wall sphere')


def _edges(scene, p, edges, faces, uses):
    """Match the two scene edge groups to both face rosters, retaining stored order."""
    paths, seen = [], set()
    for group in (1, 2):
        need(scene[p:p+2] == bytes((1, group)), 'edge group')
        p += 3
        for _ in range(scene[p-1]):
            tag, curve, pair = edges[len(seen)]
            need(tag not in seen and tag in uses and sorted(pair) == sorted(uses[tag]),
                 'edge neighbors')
            seen.add(tag)
            size = scene[p+1]
            ranks = scene[p+2:p+2+size]
            need(scene[p] == 2 and len(ranks) == size >= 2 and set(ranks) <= faces[pair[0]],
                 'primary ranks')
            paths.append((tag, curve, pair, ranks))
            p += 2+size
        need(scene[p:p+8] == WRAP, 'edge trailer')
        p += 8
    need(len(seen) == len(edges) and seen == uses.keys(), 'edge roster')
    return paths, p


def _layout(raw, original):
    """Locate stored XY pairs and adjacent planar fans by CGM incidence."""
    from catre.display_check import records

    info, chain, _, _ = original
    center = info['xy']
    stage = chain['stages'][1]
    walls = set(stage['faces'][0]['faces'])
    arcs = {e for r in stage['replacements'] for e in r['edges']}
    outer = read_regions(raw)
    book = objects(outer[20].payload)
    body = [s for s in read_graph(outer[23].payload)[0].values() if s.flag][-1].body
    root = body
    for kind in (91, 101, 96):
        (root,), _ = counted(root, payload(book, root, kind))
    roster, _ = counted(root, payload(book, root, 97))
    uses, vertices = display90.incidence(book, roster)
    ends = {e: {a, b} for f in walls for _, loop in face_cycles(book, f)
            for e, a, b, _, _ in loop}
    seam = set.union(*ends.values())
    need(len(walls) == 2 and len(ends) == 6 and arcs < ends.keys() and len(seam) == 4,
         'split wall incidence')

    nested = read_regions(outer[36].payload)
    scene, reps = nested[12].payload, nested[13].payload
    s, r = (outer[36].offset+nested[i].offset for i in (12, 13))
    surfaces, edges, tags, vertex_start = records(reps)
    need([tag for tag, _, _ in surfaces] == sorted(roster) and tags == vertices,
         'face or vertex roster')
    inner = scene.index(b'\x95\xff')
    need(count(scene, 2) == len(scene)-2 and inner+2+count(scene, inner+2) == len(scene)-4
         and count(scene, inner+37) == body, 'display body')
    points, fields, p = display90._coordinates(scene, inner+41)
    faces, p, fans = display90._facet_layout(scene, p, len(points))
    need(len(faces) == len(surfaces), 'face count')
    slots = defaultdict(list)
    moving = set()
    q = 14
    for (tag, chart, _), ranks in zip(surfaces, faces):
        if tag in walls:
            _wall(reps, q, chart, [points[i] for i in ranks], center)
            slots['wall'].append(r+q+8)
            slots['box'].append(r+q+32)
            slots['sphere'].append(r+q+56)
            moving.update(ranks)
        q += 73 if chart else 49
    need(len(moving) == 24, 'incomplete walls')
    samples = _samples(scene, scene[inner+47], fields, moving, points, center)
    slots['sample'] = [s+at for at in samples]

    # Each opening consists of two opposite half-arcs shared with a planar face.
    paths, p = _edges(scene, p, edges, faces, uses)
    endpoints = {}
    covered = set()
    planes = {}
    for tag, curve, pair, ranks in paths:
        if tag in ends:
            need(set(ranks) <= faces[pair[1]], 'edge intersection')
            endpoints[tag] = {points[ranks[0]], points[ranks[-1]]}
            if tag in arcs:
                need(curve and curve[:2] == center and curve[3] == 5
                     and len(set(ranks)) == len(ranks) == 7
                     and all(abs(points[i][2]-curve[2]) < EPS for i in ranks), 'arc chart')
                need(all(abs(dist(points[a], points[b])-10*sin(pi/12)) < EPS
                         for a, b in zip(ranks, ranks[1:])), 'arc order')
                slots['arc'].append(r+q+9)
                plane, = [i for i in pair if surfaces[i][0] not in walls]
                need(surfaces[plane][1] is None and planes.get(plane, curve[2]) == curve[2],
                     'inconsistent opening plane')
                planes[plane] = curve[2]
                covered.update(ranks)
            else:
                need(not curve and len(ranks) == 2, 'seam')
        q += 27 if curve else 11
    need(covered == moving and q == vertex_start, 'opening coverage')
    need(len(planes) == 2 and set(planes.values()) == {0, 25}, 'opening planes')
    need(scene[p:p+3] == bytes((1, 6, len(tags))), 'vertex pool')
    p += 3
    pool = {}
    for tag in tags:
        xyz = unpack(scene, p+3, '3f')
        need(scene[p:p+3] == bytes((5, 8, 1)) and xyz in points, 'vertex sample')
        if tag in seam:
            slots['vertex'].append(s+p+3)
            pool[tag] = xyz
        p += 15
    need(scene[p:-4] == WRAP+bytes(1), 'scene trailer')
    need(all(endpoints[e] == {pool[v] for v in ends[e]} for e in ends), 'edge endpoints')
    return dict(slots), points, [(planes[i], normal, s+lo, s+hi)
                                 for i, normal, lo, hi in fans if i in planes]


def _slots(raw, original):
    return _layout(raw, original)[0]


def _translate(model, slots, delta):
    work = bytearray(model)
    end = 0
    for at, kind in sorted((p, k) for k, offsets in slots.items() for p in offsets):
        need(end <= at and at+8 <= len(work), 'overlapping display fields')
        fmt = '>2f' if kind in ('wall', 'arc') else '<2f'
        x, y = unpack_from(fmt, model, at)
        pack_into(fmt, work, at, x+delta[0], y+delta[1])
        end = at+8
    return bytes(work)


def _translated(raw, model, targets):
    original = shift135._inspect(raw)
    source = original[0]['xy']
    target = shift135.motion115.locate(model)[0]['xy']
    need(source == mesh136.SOURCE and target in targets, 'unsupported display move')
    shift135._verify(raw, model, target, original)
    slots = _slots(raw, original)
    delta = tuple(y-x for x, y in zip(source, target))
    result = _translate(model, slots, delta)
    layout = _layout(result, shift135._inspect(result))
    need(layout[0] == slots, 'display readback')
    need(_translate(result, slots, tuple(-v for v in delta)) == model, 'display inverse')
    return result, target, layout


def _rebuild(raw, model):
    result, target, _ = _translated(raw, model, TARGETS)
    mesh = mesh136.compare(raw, result, target)
    need(mesh, 'missing mesh comparison')
    return result, mesh


def report(folder):
    raw, pending = shift135.inputs(folder)
    try:
        shift135._inspect(pending)
    except ValueError as exc:
        need(str(exc) == 'pending operation', 'unexpected sibling refusal')
    else:
        raise ValueError('pending Pad accepted')
    slots = _slots(raw, shift135._inspect(raw))
    trials = []
    for xy in TARGETS:
        model = shift135._move(raw, xy)
        fresh, mesh = _rebuild(raw, model)
        before = mesh.pop('before')
        changed = sum(a != b for a, b in zip(model, fresh, strict=True))
        trials.append(dict(target_mm=list(xy), display_bytes_changed=changed,
                           exact_display_inverse=True, **mesh))
    return dict(hypothesis='H-136', status='offline_display', native_edit_verified=False,
                pending_pad_refused=True, source_mm=list(mesh136.SOURCE), before=before,
                xy_pairs={k: len(v) for k, v in slots.items()}, trials=trials)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local SHA-named H-048 inputs')
    args = cli.parse_args(argv)
    try:
        result = report(args.directory)
    except shift135.UNSUPPORTED + (ImportError, OSError, ArithmeticError, RuntimeError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
