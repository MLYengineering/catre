"""H-235. First-stage evidence, never a replacement for a missing Solid record."""
import argparse
from collections import Counter, defaultdict
import json
from math import dist, pi, remainder, tau
from pathlib import Path
import struct

from tools import bounds230 as m, envelope235 as env
from tools.faces215 import Part, dev209, need, release

s = m.root.s
ERRORS = (ValueError, KeyError, IndexError, struct.error)


def active(p, i):
    values = [f['value'] for f in p.rows[i][0]['fields'] if f['name'] == 'NewActivity']
    if values == [1]:
        return 'new'
    ref = p.link(i, 'Activity')
    need(values in ([], [None]) and p.kind(ref) == 'Boolean'
         and p.rows[ref][0].get('value') in (0, 2), 'activity')
    return 'boolean'


def evidence(x, i, history):
    """Report where the feature's own faces go. Refuse an inconsistent or ambiguous chain."""
    p = x.part
    owner = p.rows[i][1]['owner']
    solid = p.link(i, 'ResultOUT')
    need(history is not None and not p.results_of.get(solid) and
         all(r['entity'] != solid for r in x.past['results'].values()), 'solid_index')
    checks = s.examine(x, i, s.index(x), history)
    need(checks.get('candidate') and checks['stamp_matches'], 'candidate')
    switch = active(p, i)
    stage = x.stage(i)
    cells = {f['cell'] for f in stage['faces']}
    need(all(f['defined_by'] == stage['result'] for f in stage['faces']), 'cell_owner')
    link = (i, 'ResultOUT')
    terminal = p.link(owner, 'ResultOUT') == link
    users = [j for j in p.rows if p.link(j, 'ResultIN') == link]
    need(checks['shown'] == terminal and (x.listed is None or checks['listed'] == terminal),
         'visibility')
    out = dict(solid='no_result', feature_group=stage['group'], feature_key=stage['result'],
               activity=switch, terminal=terminal, cells=len(cells))
    if terminal:
        need(not users, 'also_consumed')
    else:
        need(len(users) == 1 and p.rows[users[0]][1]['owner'] == owner, 'consumer')
        after = x.output(users[0])
        same = cells.intersection(f['cell'] for f in after['faces'])
        sources = cells.intersection(t for f in after['faces'] for t in f['sources'])
        need(same or sources, 'unlinked_cells')
        out.update(reused=len(same), via_sources=len(sources-same), stopped=len(cells-same-sources))
    return out


def sphere_limits(a, carrier, loop):
    """A cap half has one parallel and two meridians ending at a common pole."""
    srf = a.surface(carrier)
    refs, _ = a.refs(loop)
    need(len(refs) == 7 and refs[-1] == carrier, 'cap_loop')
    lines = [a.line(c) for c in refs[:-1:2]]
    sides = []
    for tag, u, v, du, dv, lo, hi in lines:
        need(tag == carrier and not (du and dv), 'cap_line')
        sides.append(((u+du*lo, v+dv*lo), (u+du*hi, v+dv*hi)))
    ends = [point for side in sides for point in side]
    us = [u for _, u, _, du, _, _, _ in lines if du == 0]
    need(len(us) == 2, 'meridians')
    vs = [v for _, v in ends]
    a0, a1, b0, b1 = min(us), max(us), min(vs), max(vs)
    su, sv = srf.scale
    need(abs((a1-a0)/su-pi) < 1e-8 and -pi/2-1e-8 <= b0/sv < b1/sv <= pi/2+1e-8,
         'cap_span')
    pole, rim = (b0, b1) if abs(b0) > abs(b1) else (b1, b0)
    need(abs(abs(pole/sv)-pi/2) < 1e-8, 'cap_pole')
    # The parallel may carry the complementary half-period. Its ends must
    # still meet both meridians modulo one complete turn.
    parallel, = [side for line, side in zip(lines, sides) if line[3]]
    need(abs(abs(parallel[0][0]-parallel[1][0])/su-pi) < 1e-8 and
         all(abs(y-rim) < 1e-7 for _, y in parallel) and
         all(any(abs(remainder(x-u, tau*su)) < 1e-7 for x, _ in parallel) for u in us),
         'parallel')
    expected = [((a0, rim), (a0, pole)), ((a1, rim), (a1, pole))]
    for edge in expected:
        need(any(all(dist(p, q) < 1e-7 for p, q in zip(edge, order))
                 for side in sides for order in (side, side[::-1])), 'cap_edges')
    return list(m.rectangle(srf, a0, a1, b0, b1)), srf.origin, srf.minor


def shafts(x, stage, target, geo):
    a = m.Older(x, geo)
    faces = [f['path'][-1] for f in stage['faces']]
    caps = []
    for f in faces:
        (carrier, *loops), _ = a.refs(f)
        if a.kind(carrier) == 0xcb:
            need(len(loops) == 1, 'cap_holes')
            caps.append(sphere_limits(a, carrier, loops[0]))
    if not caps:
        return None
    uses, extra = a.edges(faces)
    _, points, _ = a.measure(list(a.endpoints(uses)))
    before = m.bounds(points+extra)
    box = m.bounds(points+extra+[p for grid, _, _ in caps for p in grid])
    full = m.bounds(points+extra+[tuple(z+sign*r for z in o)
                                 for _, o, r in caps for sign in (-1, 1)])
    padded = struct.unpack('<6f', m.packed(full, .1))
    excess = max(padded[4]-target[4], target[5]-padded[5])
    return dict(charts=len(caps), same_as_edges=m.packed(before, .1) == m.packed(box, .1),
                exact=m.packed(box, .1) == m.packed(target), beyond_z=excess > 0,
                excess_um=round(1000*excess))


def seam_count(edges):
    """Match the two parameterizations of each common chart edge, allowing reversal."""
    seams = 0
    for uses in edges.values():
        need(len(uses) in (1, 2), 'edge_count')
        if len(uses) == 2:
            a, b = uses
            need(any(max(map(dist, a, direction)) < 1e-6 for direction in (b, b[::-1])), 'seam')
            seams += 1
    return seams


def ribs(x, volumes, target, adapter):
    geo = adapter.b
    book = geo.walk(x.cgm) if x.family == 'compact' else adapter.book(x.cgm)[0]
    need(len(volumes) == 1, 'volumes')
    h = geo.shape(book, geo.solid(book, volumes[0]))
    need(not geo.check(h, book), 'shape')
    if not any(z.kind == 0x34 for z in h.surfaces.values()):
        return None
    edges, caps = defaultdict(list), Counter()
    blocks, sides = [], []
    for shell in h.solid.shells.values():
        for f in shell:
            surface = h.surfaces[f.tag]
            if surface.kind == geo.PLANE:
                caps.update(use.edge for loop in f.loops for use in loop.uses)
                continue
            need(surface.kind == 0x34, 'mixed_surface')
            keys = env.patch_edges(h, f, surface, geo.LINE)
            a, b, c, d = surface.domain
            corners = ((a, c), (b, c), (b, d), (a, d))
            for j, edge in enumerate(keys):
                edges[edge].append([surface.at(*env.mix(corners[j], corners[(j+1) % 4], k/8))
                                    for k in range(9)])
            interior, boundary = env.split_patch(surface)
            blocks.extend(interior)
            sides.extend(boundary)
    need(caps == Counter(edge for edge, uses in edges.items() if len(uses) == 1), 'cap_edges')
    seams = seam_count(edges)
    body = env.envelope(blocks)
    rim = env.envelope(sides)
    low, high = m.common_margin(body, target)
    return dict(patches=sum(len(v) for v in edges.values())//4, seams=seams,
                interior=any(abs(x-y) > 2*env.EPS for x, y in zip(body, rim)),
                outside=all((y-x)*(1 if j % 2 else -1) > env.EPS
                            for j, (x, y) in enumerate(zip(body, target))),
                no_uniform=low-high > 2*env.EPS, separation_um=round((low-high)*1000))


def placed(x, stage, adapter):
    """Use a second graph reader to validate the feature's own volume and signed integral."""
    geo = adapter.b
    tag = stage['group']
    volumes = m.root.group_data(x, tag)[0]
    need(len(volumes) == 1, 'single_volume')
    result = {}
    if x.family == 'compact':
        book = geo.walk(x.cgm)
    else:
        book, listed, _ = adapter.book(x.cgm)
        need(frozenset(listed) == x.listed, 'preface')
        result['last_matches'] = tuple(adapter.last(book, listed)) == volumes
        result['older'] = True
    need(tuple(geo.refs(book.records[tag])[0]) == volumes, 'volume_refs')
    h = geo.shape(book, geo.solid(book, volumes[0]))
    need(Counter(f.tag for shell in h.solid.shells.values() for f in shell) ==
         Counter(face['path'][-1] for face in stage['faces']), 'placed_faces')
    size = h.integrate()
    result.update(placed=True, checked=not geo.check(h, book),
                  positive=size['area'] > 0 and size['volume'] > .001*size['area'])
    return result


def inspect(raw, serial, adapter=None):
    x = Part(raw)
    out = evidence(x, serial, s.unbuilt193.history(dev209.stream(raw, 'CATMFBRP')))
    if adapter is not None:
        out['geometry'] = placed(x, x.stage(serial), adapter)
    return out


def survey(inputs, adapter):
    counts, groups, files = Counter(), defaultdict(Counter), Counter()
    residuals = defaultdict(list)
    for group in inputs:
        for path in group.values():
            raw = dev209.read(path)
            counts['selected'] += 1
            if release(dev209.stream(raw, 'CATPrtCont')) not in ('R19', 'R20', 'R21'):
                counts['outside'] += 1
                continue
            try:
                x = Part(raw)
            except ERRORS:
                counts['unsupported'] += 1
                continue
            counts['read'] += 1
            p = x.part
            stages = [i for i in p.rows if p.kind(i) in s.KINDS and p.link(i, 'ResultIN') is None
                      and p.kind(p.link(i, 'ResultOUT')) == 'Solid']
            if not stages:
                continue
            seen = set()
            listed_outputs = []
            history = s.unbuilt193.history(dev209.stream(raw, 'CATMFBRP'))
            for i in stages:
                counts['first'] += 1
                kind = p.kind(i)
                missing = not p.results_of.get(p.link(i, 'ResultOUT'))
                name = 'absent' if missing else 'control'
                seen.add(name)
                stats = groups[name+'.'+kind]
                stats['stages'] += 1
                owner = p.rows[i][1]['owner']
                stats['direct'] += p.link(owner, 'ResultOUT') == (i, 'ResultOUT')
                stats['no_keep'] += not any(f['name'] == 'FeatureKeep' for f in p.rows[i][0]['fields'])
                try:
                    stage = x.stage(i)
                    if history is not None:
                        stats['shown'] += s.checked_scope(history, stage)['shown']
                        stats['scope'] += 1
                    if missing:
                        obs = evidence(x, i, history)
                        stats['verified'] += 1
                        stats[obs['activity']] += 1
                        if obs['terminal']:
                            stats['direct_cells'] += obs['cells']
                        else:
                            for key in ('reused', 'via_sources', 'stopped'):
                                stats[key] += obs[key]
                        shape = placed(x, stage, adapter)
                        stats.update(shape)
                        if obs['terminal'] and shape.get('older'):
                            listed_outputs.append((m.root.group_data(x, stage['group'])[0], shape['last_matches']))
                        continue
                    out = x.output(i)
                    need(stage['group'] != out['group'] and s.signature(stage) == s.signature(out), 'control')
                    stats['two_groups'] += 1
                    if kind == 'Pad':
                        continue
                    target = m.root.group_data(x, out['group'])[2]
                    if target is None:
                        continue
                    volumes, _, src, _ = m.root.group_data(x, stage['group'])
                    sample = 'shared' if src is not None else 'target'
                    if kind == 'Shaft' and x.family == 'E5':
                        result = shafts(x, stage, target, adapter.b)
                    elif kind == 'Rib' and src is None and x.family in ('AB', 'compact'):
                        result = ribs(x, volumes, target, adapter)
                    else:
                        continue
                    if result:
                        category = '.'.join((kind, x.family, sample))
                        seen.add(category)
                        groups[category]['stages'] += 1
                        for key, value in result.items():
                            if key.endswith('_um'):
                                residuals[category+'.'+key].append(value)
                            else:
                                groups[category][key] += int(value)
                except ERRORS as exc:
                    stats['open'] += 1
                    if isinstance(exc, m.Open) and str(exc).isidentifier():
                        stats['open_'+str(exc)] += 1
            if listed_outputs:
                outputs = {v for v, _ in listed_outputs}
                files['listed_terminal'] += 1
                files['multiple_terminal_volumes'] += int(len(outputs) > 1)
                counts['distinct_terminal_volumes'] += len(outputs)
                counts['terminal_last_matches'] += sum(match for _, match in listed_outputs)
            files.update(seen)
    return dict(hypothesis='H-235', counts=counts, files=files, groups=groups,
                ranges={k: [min(v), max(v)] for k, v in residuals.items()},
                selections=[dev209.fingerprint(g) for g in inputs])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    part = commands.add_parser('inspect')
    part.add_argument('serial', type=int)
    part.add_argument('part', type=Path)
    part.add_argument('--geometry', action='store_true')
    batch = commands.add_parser('survey')
    batch.add_argument('manifest')
    batch.add_argument('directories', nargs='+')
    args = parser.parse_args()
    older233 = None
    if args.command == 'survey' or args.geometry:
        try:
            from tools import older233
        except ImportError:
            parser.error('Use the pinned H-233 checkout in formats/h235.md.')
    if args.command == 'inspect':
        try:
            result = inspect(args.part.read_bytes(), args.serial, older233)
        except ERRORS as exc:
            parser.error(str(exc))
    else:
        result = survey(dev209.selection(args.manifest, *args.directories), older233)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
