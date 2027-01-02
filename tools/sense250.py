"""H-250. Compare saved left/right walls with their edge and sketch directions."""
import argparse
from collections import Counter, defaultdict
import json
from math import dist

from tools import names190 as names, owners239 as o, rebound243
from tools.faces215 import dev209, need, Open


def unit(v):
    size = dist(v, (0, 0, 0))
    need(size > 1e-8, 'zero')
    return tuple(x/size for x in v)


def sign(x):
    return 1 if x > .99999 else -1 if x < -.99999 else 0


def order(part, a, b):
    """Return older, newer indices only for an unambiguous ResultIN chain."""
    def prior(s):
        seen = set()
        while s is not None:
            need(s not in seen, 'history_cycle')
            seen.add(s)
            s = part.maker(part.solid(part.link(s, 'ResultIN')))
        return seen
    if a == b:
        return None
    if a in prior(b):
        return 0, 1
    if b in prior(a):
        return 1, 0
    return None


def walls(part):
    for e in part.rows:
        if part.kind(e) != 'FeatureREDGE':
            continue
        try:
            a, b = part.faces_of(e)
        except (ValueError, KeyError, TypeError):
            continue
        if a[2] == b[2] == '0' and names.as_request(part, a) and names.as_request(part, b):
            yield e, a, b


def wire(x, e):
    """The selection's result, distinct from the solid in its resolution scope."""
    groups = [t for key in x.part.results_of[e] for _, t in x.tags[key] if t in x.records]
    need(len(groups) == 1, 'selection_group')
    tags = o.children(x, groups[0])
    need(len(tags) == 1 and x.records[tags[0]].kind == (0x1f6 if x.family == 'E5' else 0x5c), 'wire')
    edges = o.children(x, tags[0])
    need(len(edges) == 1, 'wire_size')
    return edges[0]


def locate(x, book, g, solids, e, a, b):
    scope = x.part.value(e, 'CurrentResolveScopeInfo')
    need(scope in x.past['results'], 'no_scope')
    need(len(x.tags[scope]) == 1, 'scope_tags')
    group = x.tags[scope][0][1]
    need(group in book.records, 'absent_group')
    cells = defaultdict(set)
    for c in x.past['results'][scope]['cells']:
        if len(x.tags[c]) == 1:
            cells[x.part.cell_name(c)].add(x.tags[c][0][1])
    need(cells[a] and cells[b], 'missing_face')
    target = wire(x, e)
    pairs = []
    for v in g.refs(book.get(group, g.BODY))[0]:
        if v not in solids:
            solids[v] = g.solid(book, v)
        solid = solids[v]
        for faces in solid.shells.values():
            sides = [[(f, u) for f in faces if f.tag in cells[face]
                      for q in f.loops for u in q.uses] for face in (a, b)]
            for lf, lu in sides[0]:
                for rf, ru in sides[1]:
                    if lf.tag != rf.tag and lu.edge == ru.edge:
                        pairs.append((solid.edges[lu.edge], (lf, lu), (rf, ru)))
    exact = [pair for pair in pairs if pair[0].tag == target]
    need(len(exact) == 1, 'wire_mismatch' if not exact else 'ambiguous')
    return (*exact[0], len(pairs) > 1)


def sense(face, use):
    return face.member*face.sign*(1 if use.forward else -1)


def direction(part, face):
    feature, sketch = face[1], face[3][1]
    axis = part.link(feature, 'Direction')
    need(part.kind(part.link(axis, 'Direction')) == 'Profile', 'custom_axis')
    block = part.value(part.link(sketch, 'AbsoluteAxis'), 'DataBloc')
    need(block and len(block) == 9 and None not in block, 'axis')
    normal = unit(names.frame(block)[3])
    rev = -1 if part.value(axis, 'Rev') else 1
    pocket = -1 if part.kind(feature) == 'Pocket' else 1
    return normal, rev, pocket


def sample(book, g, edge, side):
    f, u = side
    surface, curve = g.surface(book, f.surface), g.pcurve(book, u.curve)
    params = g.mapped(book, edge, curve)
    need(params, 'unmapped')
    a, b = params[:2]
    uv = [curve.at((a*(4-i)+b*i)/4) for i in range(5)]
    points = [surface.at(*p) for p in uv]
    chord = g.add(points[-1], points[0], -1)
    need(all(dist(p, g.add(points[0], chord, i/4)) <= 1e-5
             for i, p in enumerate(points)), 'nonlinear')
    normal = unit(surface.jacobian(*uv[2]))
    return points, tuple(f.sign*f.member*x for x in normal)


def classify(g, d, axes, normals, age):
    """The label supplies the direction to test. No fallback to serial order."""
    alignment = sign(g.dot(axes[0][0], axes[1][0]))
    out = {'alignment': 'parallel' if alignment else 'transverse'}
    if age is None:
        out['history'] = 'unresolved'
        return out
    old, new = age
    out['history'] = 'resolved'
    if alignment:
        values = [sign(g.dot(d, axis)) for axis, _, _ in axes]
        for j, key in enumerate(('sketch', 'pull', 'pocket_corrected')):
            if j:
                values = [x*axis[j] for x, axis in zip(values, axes)]
            if 0 in values:
                verdict = 'off_axis'
            elif values[old] == values[new]:
                verdict = 'both' if values[old] > 0 else 'neither'
            else:
                verdict = 'older' if values[old] > 0 else 'newer'
            out[key] = verdict
    else:
        for i, key in ((old, 'older_tangent'), (new, 'newer_tangent')):
            axis, _, pocket = axes[i]
            tangent = unit(g.cross(axis, normals[i]))
            dot = pocket*g.dot(tangent, d)
            out[key] = 'along' if dot > 1e-8 else 'against' if dot < -1e-8 else 'perpendicular'
    return out


def line_directions(part, face):
    """Stored line direction and, where H-190 resolves it, the material-left direction."""
    feature, sketch = face[1], face[3][1]
    element = part.elements(sketch).get(int(face[3][2]))
    if part.kind(element) != '2DLine':
        return None, None
    x, y, _, _ = names.frame(part.value(part.link(sketch, 'AbsoluteAxis'), 'DataBloc'))
    start, end = part._points(element)
    raw = unit(tuple((end[0]-start[0])*u+(end[1]-start[1])*v for u, v in zip(x, y)))
    try:
        _, rings = part.loops(feature)
        ring, = [r for r in rings if element in r]
        points = part._points(ring[(ring.index(element)+1) % len(ring)])
        first, last = [min(dist(t, q) for q in (points[0], points[-1])) < .001 for t in (start, end)]
    except (ValueError, KeyError, TypeError):
        return raw, None
    if first == last:
        return raw, None
    return raw, raw if last else tuple(-x for x in raw)


def projection(dot, vector, direction):
    if direction is None:
        return 'unresolved'
    x = dot(vector, direction)
    return 'positive' if x > 1e-8 else 'negative' if x < -1e-8 else 'zero'


def measure(x, out, adapter):
    p, g = x.part, adapter.b
    rows = list(walls(p))
    if not rows:
        return
    book = rebound243.geometry_book(x, adapter)
    solids, documents = {}, set()
    wrapped = {p.link(i, 'AreteInit') for i in p.rows if p.kind(i) == 'FeatureIntersectionEdge'}
    for e, a, b in rows:
        mode = 'same' if a[1] == b[1] else 'different'
        stats = out[mode]
        stats['rows'] += 1
        stats[x.release] += 1
        documents.add(mode)
        try:
            edge, left, right, split = locate(x, book, g, solids, e, a, b)
            turn = sense(*left)
            need(turn == -sense(*right), 'winding')
            stats['wire_matches'] += 1
            stats['resolved_by_wire'] += split
            stats['against_edge'] += turn == -1
            stats['with_edge'] += turn == 1
            stats['scope_agrees'] += p.scope(p.link(e, 'Support')) == p.value(e, 'CurrentResolveScopeInfo')
            first, nl = sample(book, g, edge, left)
            second, nr = sample(book, g, edge, right)
            need(max(map(dist, first, second)) <= .001, 'disagree')
            d = unit(g.add(first[-1], first[0], -1))
            d = tuple(-turn*x for x in d)
            axes = [direction(p, face) for face in (a, b)]
            if mode == 'different':
                age = order(p, a[1], b[1])
                result = classify(g, d, axes, (nl, nr), age)
                if age and result['alignment'] == 'transverse':
                    cross = g.cross(nl, nr)
                    for label, i in zip(('older', 'newer'), age):
                        lines = line_directions(p, (a, b)[i])
                        for key, line in zip(('stored', 'oriented'), lines):
                            result[label+'_'+key+'_cross'] = projection(g.dot, cross, line)
                            result[label+'_'+key+'_direction'] = projection(g.dot, d, line)
                for key, value in result.items():
                    out[key][value] += 1
                    if e in wrapped:
                        out['wrapped_'+key][value] += 1
            else:
                axis, rev, pocket = axes[0]
                out['control'][str(sign(g.dot(d, axis))*rev*pocket)] += 1
            stats['placed'] += 1
            stats['placed_against'] += turn == -1
            stats['placed_wrapped'] += e in wrapped
            stats['placed_wrapped_against'] += e in wrapped and turn == -1
            documents.add(mode+'_placed')
        except Open as exc:
            out[mode+'_excluded'][str(exc)] += 1
        except g.Open:
            out[mode+'_excluded']['geometry'] += 1
    for name in documents:
        out['documents'][name] += 1


def survey(inputs, adapter):
    out = defaultdict(Counter)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            data = dev209.stream(raw, 'CATPrtCont')
            release = o.f.release(data)
            out['files']['selected'] += 1
            if release not in ('R19', 'R20', 'R21'):
                out['files']['outside'] += 1
                continue
            x = o.Document(raw)
            for obj, _ in x.part.rows.values():
                names.exact(obj, data)
            measure(x, out, adapter)
    return dict(hypothesis='H-250', selections=[dev209.fingerprint(g) for g in inputs], **out)


if __name__ == '__main__':
    from tools import older233
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest')
    parser.add_argument('directories', nargs='+')
    args = parser.parse_args()
    print(json.dumps(survey(dev209.selection(args.manifest, *args.directories), older233),
                     indent=2, sort_keys=True))
