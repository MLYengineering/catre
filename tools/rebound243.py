"""H-243. Regenerate spline bounds, with offline comparisons to the H-241 selection."""
import argparse
from copy import copy
from collections import Counter
from dataclasses import replace
from fractions import Fraction as F
import json
from math import atan2, ceil, floor, isfinite, pi
from pathlib import Path
import struct

from tools import boxes241 as saved, limits243 as lim, owners239 as o, roots227
from tools.faces215 import dev209, need


def move(surface, i, j, delta):
    """Move one Euclidean pole, keeping its weight. Leave the input object intact."""
    net = [list(row) for row in surface.poles]
    need(0 <= i < len(net) and 0 <= j < len(net[i]) and len(delta) == 3
         and all(map(isfinite, delta)), 'move')
    *xyz, w = net[i][j]
    net[i][j] = (*(v+d*w for v, d in zip(xyz, delta)), w)
    return replace(surface, poles=tuple(map(tuple, net)))


def jet_segments(s, curve, a, b):
    """Exact quintic Bernstein nets in XYZ using knot positions and their two derivatives."""
    a, b = sorted((F(a), F(b)))
    knots = list(map(F, curve.knots))
    need(knots[0] <= a < b <= knots[-1], 'jet_range')
    for i, (l, r) in enumerate(zip(knots, knots[1:])):
        if l >= b or r <= a:
            continue
        def end(row, h):
            u, v, du, dv, ddu, ddv = map(F, row)
            base = tuple(F(x)+u*F(y)+v*F(z) for x, y, z in zip(s.origin, s.x, s.y))
            t = tuple(h*(du*F(y)+dv*F(z))/5 for y, z in zip(s.x, s.y))
            q = tuple(h*h*(ddu*F(y)+ddv*F(z))/20 for y, z in zip(s.x, s.y))
            return [(base+(F(1),),), (tuple(x+y for x, y in zip(base, t))+(F(1),),),
                    (tuple(x+2*y+z for x, y, z in zip(base, t, q))+(F(1),),)]
        points = end(curve.a[i], r-l)+end(curve.a[i+1], l-r)[::-1]
        _, rows = lim.trim([l]*6+[r]*6, points, 5, max(a, l), min(b, r), True)
        yield lim.transpose(rows)


def arc_points(s, curve, a, b):
    """Endpoints and the stationary angles of each projected coordinate."""
    a, b = sorted((a, b))
    scale = curve.radius/curve.turn
    lo, hi = sorted((a/scale, b/scale))
    need(0 < hi-lo <= 2*pi+1e-8, 'arc')
    yield s.at(*curve.at(a))
    yield s.at(*curve.at(b))
    for x, y in zip(s.x, s.y):
        angle = atan2(y, x)
        for k in range(ceil((lo-angle)/pi), floor((hi-angle)/pi)+1):
            yield s.at(*curve.at((angle+k*pi)*scale))


def end_extent(h, face, s, g):
    loop, = (item for item in face.loops if item.outer)
    arcs, curves, bounds = [], [], []
    for j, use in enumerate(loop.uses):
        c = h.curves[use.curve]
        a, b = h.limits[loop.tag, j][:2]
        if c.kind == g.CIRCLE:
            arcs.extend(arc_points(s, c, a, b))
        else:
            need(c.kind == g.JET, 'end_curve')
            curves.extend(jet_segments(s, c, a, b))
    if arcs:
        bounds.append(tuple(map(F, saved.m.bounds(arcs))))
    if curves:
        bounds.append(lim.enclose(curves, F(1, 1000000), 100000).outer)
    return lim.combine(bounds)


def geometry_book(x, adapter):
    g = adapter.b
    if x.family == 'compact':
        records = {t: g.Record(t, r.kind, x.cgm[r.start+1], r.start, r.payload, r.end,
                               x.cgm[r.payload:r.end]) for t, r in x.records.items()}
        book = g.Book(records, min(r.start for r in records.values()),
                      max(r.end for r in records.values()), len(x.cgm))
    else:
        book = adapter.book(x.cgm)[0]
    return book


def shape(x, volume, adapter):
    g = adapter.b
    book = geometry_book(x, adapter)
    h = g.shape(book, g.solid(book, volume))
    need(not g.check(h, book), 'shape')
    return h


def rebuild(h, g, change=None):
    """Return fresh extents and an independent saved-format estimate from placed geometry."""
    patches, planes, ends = {}, [], []
    changed = False
    for shell in h.solid.shells.values():
        for face in shell:
            s = h.surfaces[face.tag]
            if s.kind == g.PLANE:
                planes.append(saved.plane(h, face, s, g, True, True))
                ends.append(end_extent(h, face, s, g))
                continue
            need(s.kind == 0x34, 'carrier')
            d = saved.z.rectangle(h, face, s, g.LINE)
            tag = face.loops[0].tag
            if change and change[0] == tag:
                s = move(s, *change[1:])
                changed = True
            patches[tag] = (s, d, lim.measure(s, d), lim.estimate(s, d))
    need(len(planes) == 2 and patches and (not change or changed), 'scope')
    model = lim.combine(ends+[extent.outer for _, _, extent, _ in patches.values()])
    predicted = lim.combine(planes+[box for _, _, _, box in patches.values()])
    return patches, model, predicted


def selected(x, comparison=True):
    seen = {}
    if x.family == 'E5':
        return
    for key in x.past['results']:
        if len(x.tags[key]) != 1:
            continue
        tag = x.tags[key][0][1]
        if tag not in x.records or x.records[tag].kind != 0x5b:
            continue
        vs = o.children(x, tag)
        if len(vs) != 1 or x.records[vs[0]].kind != 0x65:
            continue
        kinds = Counter(x.records[o.children(x, face)[0]].kind for r in o.children(x, vs[0])
                        for sh in o.children(x, r) for face in o.children(x, sh))
        if set(kinds) != {0x27, 0x2e} or kinds[0x27] != 2:
            continue
        if not comparison:
            if vs[0] not in seen:
                seen[vs[0]] = None
                yield vs[0], None
            continue
        box = roots227.group_data(x, tag)[2]
        if box is None:
            continue
        if vs[0] in seen:
            need(seen[vs[0]] == box, 'repeat')
            continue
        seen[vs[0]] = box
        yield vs[0], box


def compare(counts, name, model, target):
    actual = saved.m.packed(target)
    packed = saved.m.packed(tuple(map(float, model)), .1)
    counts[name+'_exact'] += packed == actual
    counts[name+'_fields'] += sum(packed[j:j+4] == actual[j:j+4] for j in range(0, 24, 4))


def masked(x, volume):
    """Blank the measured fields in a transient copy before loading any Geometry objects."""
    raw = bytearray(x.cgm)
    for region in o.children(x, volume):
        for shell in o.children(x, region):
            for face in o.children(x, shell):
                support, *loops = o.children(x, face)
                if x.records[support].kind != 0x2e:
                    continue
                for tag in loops:
                    end = x.records[tag].end
                    need(end-24 >= x.records[tag].payload, 'loop_length')
                    raw[end-24:end] = bytes(24)
    for tag, record in x.records.items():
        if record.kind != 0x5b or o.children(x, tag) != [volume]:
            continue
        _, _, box, tail = roots227.group_data(x, tag)
        if box is not None:
            end = record.end-len(tail)
            need(raw[end-24:end] == saved.m.packed(box), 'group_offset')
            raw[end-24:end] = bytes(24)
    out = copy(x)
    out.cgm = bytes(raw)
    return out


def stress(s, d, original, counts):
    """Force an interior pole to move the midpoint beyond the previous Z limit.

    This is an in-memory sensitivity test. It makes no claim of CAD validity.
    """
    a, b, c, e = d
    u, v = (a+b)/2, (c+e)/2
    i, j = (max(range(start, start+len(values)), key=lambda k: values[k-start])
            for start, values, _ in (s.basis(flat, degree, t)
                                     for flat, degree, t in zip(s.flat, s.degree, (u, v))))
    need(0 < i < len(s.poles)-1 and 0 < j < len(s.poles[0])-1, 'interior')
    before = s.at(u, v)[2]
    response = move(s, i, j, (0, 0, 1)).at(u, v)[2]-before
    need(response > 0, 'response')
    delta = (float(original.outer[5])+1-before)/response
    changed = move(s, i, j, (0, 0, delta))
    point = changed.at(u, v)[2]
    fresh = lim.measure(changed, d)
    need(point > float(original.outer[5])+.99 and point <= float(fresh.outer[5])+1e-8
         and fresh.packed(.1) != original.packed(.1), 'stale')
    counts['changed_patches'] += 1


def check(x, volume, target, adapter, counts):
    h = shape(masked(x, volume), volume, adapter)
    patches, model, predicted = rebuild(h, adapter.b)
    counts['volumes'] += 1
    compare(counts, 'group', predicted, target)
    compare(counts, 'geometry_group', model, target)
    for tag, (s, d, extent, box) in patches.items():
        counts['loops'] += 1
        counts['clipped'] += d != s.domain
        counts['subdivision_nodes'] += extent.visited
        stress(s, d, extent, counts)
        observed = saved.patch_box(x, tag)
        compare(counts, 'support', box, observed)
        compare(counts, 'bezier', lim.estimate(s, d, True), observed)
        compare(counts, 'geometry', extent.outer, observed)
        compare(counts, 'full_hull', lim.hull(p for row in s.poles for p in row), observed)
        need(lim.combine((box, extent.outer)) == box, 'outside_support')
        need(lim.combine((observed, extent.outer)) == observed, 'outside_saved')
        # Independent check using H-216 at a grid including the boundary.
        a, b, c, e = d
        for i in range(9):
            for j in range(9):
                point = s.at(a+(b-a)*i/8, c+(e-c)*j/8)
                need(all(float(lo)-1e-8 <= v <= float(hi)+1e-8
                         for lo, hi, v in zip(extent.outer[::2], extent.outer[1::2], point)), 'grid')
                counts['grid_points'] += 1


def survey(inputs, adapter):
    counts, families = Counter(), {}
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if o.f.release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            x = o.Document(raw)
            rows = list(selected(x))
            if rows:
                stats = families.setdefault(x.family, Counter())
                stats['files'] += 1
                for volume, target in rows:
                    check(x, volume, target, adapter, stats)
    return dict(hypothesis='H-243', counts=counts, families=families,
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('inspect')
    part.add_argument('part', type=Path)
    part.add_argument('--move', nargs=6, metavar=('LOOP', 'I', 'J', 'DX', 'DY', 'DZ'))
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    args = parser.parse_args()
    from tools import older233
    if args.command == 'survey':
        out = survey(dev209.selection(args.manifest, *args.directories), older233)
    else:
        x = o.Document(args.part.read_bytes())
        out = []
        change = None
        if args.move:
            t, i, j, *delta = args.move
            change = (int(t), int(i), int(j), tuple(map(float, delta)))
        for v, _ in selected(x, comparison=False):
            h = shape(x, v, older233)
            if change and not any(l.tag == change[0] for fs in h.solid.shells.values()
                                  for face in fs for l in face.loops):
                continue
            patches, model, predicted = rebuild(h, older233.b, change)
            out.append(dict(volume=v, bounds_mm=lim.floats(model),
                            estimate_24_bytes=saved.m.packed(tuple(map(float, predicted)), .1).hex(),
                            loops=[dict(loop=tag, bounds_mm=lim.floats(extent.outer),
                                        conservative_24_bytes=extent.packed(.1).hex())
                                   for tag, (_, _, extent, _) in patches.items()]))
        if not out:
            parser.error('No eligible two-plane patch volume or requested loop.')
    print(json.dumps(out, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
