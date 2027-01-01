"""Experimental STEP to unbuilt R21 specification for orthogonal line/arc plates.

The strict complete writer is unchanged. An explicit fit budget applies only
to the source caps. A fitted profile is a proposal, never an exact STEP match.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import dist, isfinite, pi
from pathlib import Path

from catre import machining, mounting_io, section_profile as sketch, section_reader as reader
from catre import step_frame, step_import as step, studio
from catre.machining import Bore, Plan
from catre.scope import need
from tools import constraints191, outline182, reader141, tangent185


def _corners(edges, limit, reference=None):
    """Use intersecting supports, not averages of the two ends of a gap."""
    n = len(edges)
    need(8 <= n <= 32 and all((e[2] is None) != (edges[i-1][2] is None)
                              for i, e in enumerate(edges)), 'expected alternating lines and arcs')
    corners = []
    errors = []
    for i, (a, b, center, radius, sweep) in enumerate(edges):
        errors.append(dist(edges[i-1][1], a))
        if center is None:
            need(min(abs(a[0]-b[0]), abs(a[1]-b[1])) < 1e-8, 'oblique side')
            continue
        need(abs(sweep-pi/2) < 1e-8 and radius > .01, 'expected a quarter turn')
        xy = sketch._vertex(edges[i-1], edges[(i+1) % n])
        corners.append(sketch.Corner(xy, round(radius, 9)))
    # Match the upper end against the chosen lower profile directly.
    # Otherwise two successive fits can each spend the same tolerance.
    if reference is not None:
        need(len(reference) == len(corners), 'different corner counts')
        matches = [i for i, c in enumerate(reference) if dist(c.xy, corners[0].xy) <= limit]
        need(len(matches) == 1, 'ambiguous upper section')
        choices = [[reference[(matches[0]+sign*i) % len(corners)] for i in range(len(corners))]
                   for sign in (-1, 1)]
        def error(candidate):
            return max(max(dist(a.xy, b.xy), abs(a.radius-b.radius))
                       for a, b in zip(candidate, corners, strict=True))
        aligned = min(choices, key=error)
        errors.append(error(aligned))
        corners = aligned
    for j, i in enumerate(i for i, e in enumerate(edges) if e[2] is not None):
        a, b, center, radius, _ = edges[i]
        start, _, stop, expected = sketch.tangent(corners, j)
        errors.extend((dist(a, start), dist(b, stop), dist(center, expected),
                       dist(edges[i-1][1], start), dist(edges[(i+1) % n][0], stop),
                       abs(radius-corners[j].radius)))
    need(max(errors) <= limit, 'profile exceeds the requested fit budget')
    need(len({c.xy for c in corners}) == len(corners), 'duplicate support intersection')
    return tuple(corners), max(errors)


def _cap(face, limit, reference=None):
    from OCP.BRep import BRep_Tool
    from OCP.BRepTools import BRepTools, BRepTools_WireExplorer

    wire = BRepTools.OuterWire_s(face)
    edges = list(sketch._segments(wire))
    walk = BRepTools_WireExplorer(wire)
    for i, (a, *_) in enumerate(edges):
        gap = dist(a, edges[i-1][1])
        need(gap <= BRep_Tool.Tolerance_s(walk.CurrentVertex()) + 1e-9,
             'open junction exceeds its imported vertex tolerance')
        walk.Next()
    corners, error = _corners(edges, limit, reference)
    holes = []
    for inner in reader._inners(face):
        kind, data = sketch.recover(inner)
        need(kind == 'hole', 'only circular openings')
        center, diameter = data
        for a, b, axis, radius, _ in sketch._segments(inner):
            error = max(error, dist(axis, center), abs(radius-diameter/2),
                        abs(dist(a, center)-radius), abs(dist(b, center)-radius))
        need(error <= limit, 'opening exceeds fit budget')
        holes.append(Bore(2, *data))
    need(1 <= len(holes) <= 8, 'expected one to eight through bores')
    return corners, tuple(sorted(holes, key=lambda b: b.center)), error


def fit(source, limit):
    """One solid in its source pose. Each side must span both end planes."""
    from OCP.GeomAbs import GeomAbs_Plane

    need(isfinite(limit) and 0 < limit <= 1e-5, 'fit budget outside (0, 0.00001] mm')
    axes = reader._axes(source)
    need(len(axes) == 1, 'expected parallel cylinders')
    placement = reader._placement(source, axes[0])
    local = step_frame.transform(source, placement)
    height = round(step._bounds(local)[5], 9)
    ends, sides = [], 0
    for face, surface in reader._faces(local):
        z, top = step._bounds(face)[2::3]
        if surface.GetType() == GeomAbs_Plane and abs(top-z) < 1e-8:
            ends.append((z, face))
        else:
            need(abs(z) < 1e-7 and abs(top-height) < 1e-7, 'partial wall')
            sides += 1
    ends.sort(key=lambda e: e[0])
    need(len(ends) == 2 and abs(ends[0][0]) < 1e-7 and abs(ends[1][0]-height) < 1e-7,
         'expected two unbroken end planes')
    section, holes, low = _cap(ends[0][1], limit)
    _, far, high = _cap(ends[1][1], limit, section)
    need(holes == far, 'bore positions differ between ends')
    plan = Plan(height, section, (), holes, (), tuple(map(tuple, step_frame.matrix(placement.Inverted()))))
    nominal = plan.local()
    volume, center = step._volume(local)
    built, centroid = step._volume(nominal)
    need(abs(volume-built) <= limit*height*sum(dist(c.xy, section[i-1].xy) for i, c in enumerate(section))
         and dist(center, centroid) <= limit, 'material outside the fit budget')
    # Only an unmodified exact comparison earns an exact result.
    try:
        machining.compare(local, nominal)
        exact = True
    except ValueError:
        exact = False
    return plan, dict(budget_mm=limit, cap_errors_mm=[low, high],
                      source_mm3=volume, nominal_minus_source_mm3=built-volume,
                      exact_source_match=exact, side_faces=sides)


def _design(plan):
    ring = sketch.indexed_ring(plan.section)
    points = [list(p) for p in ring['points']]
    edges, constraints = [], []
    for i, e in enumerate(ring['edges']):
        edges.append([e['kind'], *e.get('via', ())])
        if e['kind'] == 'arc':
            constraints.append(['radius', i])
        else:
            a, b = points[i], points[e['end']]
            vertical = a[0] == b[0]
            need(vertical or a[1] == b[1], 'non-orthogonal support')
            need(abs(a[0 if vertical else 1]) > 1e-6, 'support on an axis')
            constraints.extend([['vertical' if vertical else 'horizontal', i],
                                ['distance', f'p{i}', 'V' if vertical else 'H']])
    profile = dict(points=points, edges=edges, constraints=constraints)
    pad = {'kind': 'pad', 'profile': profile, 'from': 0., 'to': plan.length}
    holes = [dict(kind='hole', x=b.center[0], y=b.center[1], diameter=b.diameter) for b in plan.bores]
    return dict(schema=studio.SCHEMA, name='Transfer', operations=[pad, *holes])


def _radius_defaults(part, owner):
    """Check both fields. The H-191 population rule uses Range as a proxy."""
    count = 0
    for serial in part.constraints(owner):
        if part.rows[serial].get('number') != 0x2c:
            continue
        shown = part.links(serial, 'CstAttr_Dimension')
        held = part.links(serial, 'values')
        need(len(shown) == len(held) == 1 and part.rows[shown[0]]['value'] == 1
             and part.rows[held[0]]['role'] == 'Radius', 'unsupported radius mode')
        for field in ('Tolerance', 'Range'):
            markers = [f['marker'] for f in part.rows[held[0]]['fields'] if f['name'] == field]
            need(markers == [0xe0], 'missing or repeated radius '+field)
        need(part.value(held[0], 'Tolerance') is None and part.value(held[0], 'Range') == [0.]*4,
             'unexpected radius defaults')
        count += 1
    return count


def _audit(raw, n, cadmpeg=None, *, tied=False):
    """Measure the serialized constraints. Do not infer success from the request."""
    doc = tangent185.specification(raw)
    owner = doc.find('Sketch_Block' if tied else 'Sketch.Pad.1')
    drawn = outline182.Sketch(doc, owner)
    order, _ = outline182.loop(drawn, only_ties=False)
    contacts = outline182.smooth(drawn, order)
    hits = tangent185.inspect(doc)
    need(len(set(contacts)) == 2*n and all(h['contact'] == 'smooth_join' for h in hits)
         and Counter(h['operands'] for h in hits) == Counter(contacts), 'tangent coverage')
    part = constraints191.Part(doc.spec)
    need(not part.unread, 'incomplete readback')
    rules, ranks = constraints191.check(part)
    rank = ranks[owner]
    for serial in part.constraints(owner):
        residuals = constraints191.fit(part, serial)
        need(part.value(serial, 'mode_integer') == constraints191.DRIVING and residuals
             and max(map(abs, residuals)) < 1e-6, 'unverified driving constraint')
    need(_radius_defaults(part, owner) == n, 'radius coverage')
    need(all(not failures for _, _, failures in rules.values()), 'broken constraint references')
    fit_count, total, _ = rules['the geometry fits the constraint']
    need(not rank['free'] and fit_count == total and len(part.constraints(owner)) == (7 if tied else 5)*n,
         'constraint fit or outline rank')
    counts = Counter(outline182.kind_of(doc, s) for s in drawn.constraints)
    need(counts == Counter(tangency=2*n, radius=n, distance=n, vertical=n//2, horizontal=n//2,
                           coincidence=2*n if tied else 0),
         'lost a driving relation')
    result = dict(outline=rank, constraints=dict(counts), smooth_pairs=len(hits),
                  checked_pad_relations=len(part.constraints(owner)), radius_field_pairs=n,
                  geometric_fits=fit_count, exceptions={k: len(v[2]) for k, v in rules.items() if v[2]})
    if cadmpeg:
        (design, _, _), findings = reader141._read(cadmpeg, raw)
        match = tangent185.compare_rust(doc, raw, hits, design)
        need(not findings and match == {'ordered_match': 2*n}, 'cadmpeg operands')
        result['cadmpeg_ordered_pairs'] = match['ordered_match']
    return result


def _read(raw, cadmpeg=None, *, tied=False):
    """Recover a local plan from this experiment's serialized specification."""
    design, notes = studio.read(raw)
    need(not notes and design['operations'], 'unread feature')
    pad, *holes = design['operations']
    need(pad['kind'] == 'pad' and pad['plane'] == 'XY' and pad['from'] == 0 and holes,
         'expected local pad and bores')
    edges = []
    profile = pad['profile']
    points = profile['points']
    for i, (kind, *via) in enumerate(profile['edges']):
        a, b = points[i], points[(i+1) % len(points)]
        if kind == 'line':
            edges.append((a, b, None, 0., 0.))
        else:
            x, y, radius, _, sweep = studio.arc(a, via, b)
            edges.append((a, b, (x, y), radius, abs(sweep)))
    section, _ = _corners(edges, 1e-7)
    need(all(h['kind'] == 'hole' and h['depth'] is None and
             set(h)-{'free', 'held'} == {'kind', 'name', 'x', 'y', 'diameter', 'depth'} for h in holes),      # what holds the place cuts nothing
         'expected plain through bores')
    bores = tuple(Bore(2, (h['x'], h['y']), h['diameter']) for h in holes)
    local_pose = ((1., 0., 0., 0.), (0., 1., 0., 0.), (0., 0., 1., 0.))
    plan = Plan(pad['to'], section, (), bores, (), local_pose)
    # Compare the actual endpoints and arc midpoints before treating them
    # as a parametric profile. Do not silently refit a displaced segment.
    lines = [(a, tuple(edge[1:]) if edge[0] == 'arc' else None, b)
             for (a, b, *_), edge in zip(edges, profile['edges'], strict=True)]
    actual = sketch.prism(lines, 0, pad['to'])
    for bore in bores:
        actual = machining._sub(actual, machining._bore(bore, pad['to']))
    machining.compare(actual, plan.local())
    return plan, _audit(raw, len(section), cadmpeg, tied=tied)


def _same(expected, actual):
    """Preserve the winding-independent virtual corner and the signed Hole order."""
    by_point = lambda p: sorted((c.xy, c.radius) for c in p.section)
    need(by_point(expected) == by_point(actual), 'changed corner binding')
    need(expected.length == actual.length and expected.bores == actual.bores,
         'changed thickness or signed bore binding')
    return machining.compare(expected.local(), actual.local())


def write(plan, cadmpeg=None):
    need(not plan.slots and not plan.recesses and all(b.axis == 2 and b.span is None
         for b in plan.bores), 'unsupported cut')
    raw, _ = studio.write(_design(plan), route='specification')
    recovered, report = _read(raw, cadmpeg)
    material = _same(plan, recovered)
    report.update(nominal_readback_mm3=material['volume_mm3'],
                  nominal_difference_mm3=material['symmetric_difference_mm3'],
                  holes=len(recovered.bores))
    return raw, report


def edit(raw, changes, cadmpeg=None):
    """Rebuild a new specification from this tool's own output without STEP."""
    plan, _ = _read(raw)
    return write(plan.edit(changes), cadmpeg)


def _revision(source, target, original, changed, limit):
    """Cut the untouched input at the centers and diameters from the saved edit."""
    from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder

    need(original.length == changed.length and
         sorted((c.xy, c.radius) for c in original.section) ==
         sorted((c.xy, c.radius) for c in changed.section), 'revision requires unchanged profile')
    body = source
    removed = 0.
    for a, b in zip(original.bores, changed.bores, strict=True):
        need(a.center == b.center and b.diameter >= a.diameter, 'only enlargements in place')
        if a.diameter == b.diameter:
            continue
        x, y = b.center
        pose = original.pose
        start = gp_Pnt(*(u*x+v*y-w+t for u, v, w, t in pose))
        normal = gp_Dir(*(row[2] for row in pose))
        cutter = BRepPrimAPI_MakeCylinder(gp_Ax2(start, normal), b.diameter/2, original.length+2)
        body = step._single(step._cut(body, cutter.Shape()))
        removed += pi/4*original.length*(b.diameter**2-a.diameter**2)
    # Two distinct questions. Does the nominal revision match the saved
    # specification? Does cutting the original give the exact released solid?
    other, fit_report = fit(target, limit)
    nominal = _same(other, changed)
    target_volume, center = step._volume(target)
    observed = step._volume(source)[0]-target_volume
    need(removed > 0 and abs(removed-observed) < nominal['volume_tolerance_mm3'], 'lost material')
    recut_volume, centroid = step._volume(body)
    need(step._same(center, centroid) and step._same(step._bounds(target), step._bounds(body)),
         'revision placement mismatch')
    # Both cuts must be empty even when mass integration disagrees.
    residual = step._residual(target, body)+step._residual(body, target)
    try:
        machining.compare(target, body)
        strict = True
    except ValueError as exc:
        if str(exc) != 'material volume mismatch':
            raise
        strict = False
    return dict(predicted_removal_mm3=removed, observed_removal_mm3=observed,
                nominal_difference_mm3=nominal['symmetric_difference_mm3'],
                reference_fit=fit_report, recut_difference_mm3=residual,
                recut_minus_reference_mm3=recut_volume-target_volume,
                recut_tolerance_mm3=max(1e-6, target_volume*1e-10), strict_recut_match=strict)


def _input(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink(), 'expected a regular STEP file')
    with path.open('rb') as stream:
        data = stream.read(step.MAX_BYTES+1)
    return step._load_step(data), sha256(data).hexdigest()


def transfer(source, limit, *, changes=None, reference=None, cadmpeg=None):
    solid, digest = _input(source)
    plan, budget = fit(solid, limit)
    raw, before = write(plan, cadmpeg)
    report = dict(route='specification', release='V5R21', native_edit_verified=False,
                  stored_result_verified=False, display_verified=False, source_fit=budget,
                  source_sha256=digest, before=before)
    if changes:
        raw, report['after'] = edit(raw, changes, cadmpeg)
        actual, _ = _read(raw)
        _same(plan.edit(changes), actual)
        report['changes_mm'] = changes
    if reference is not None:
        need(changes, 'a revision requires a change')
        target, report['reference_sha256'] = _input(reference)
        report['revision'] = _revision(solid, target, plan, actual, limit)
    return raw, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--fit-mm', type=float, required=True, help='maximum cap fit deviation in mm')
    parser.add_argument('--set', nargs=2, action='append', default=[], metavar=('DRIVER', 'MM'))
    parser.add_argument('--reference', type=Path, help='verify a known STEP revision with enlarged holes')
    parser.add_argument('--cadmpeg', help='path to the optional independent reader')
    parser.add_argument('--out', type=Path, help='new unbuilt specification only, no verified body')
    args = parser.parse_args()
    try:
        changes = {key: float(v) for key, v in args.set}
        need(len(changes) == len(args.set), 'duplicate change')
        raw, report = transfer(args.source, args.fit_mm, changes=changes,
                               reference=args.reference, cadmpeg=args.cadmpeg)
        result = json.dumps(report, indent=2, allow_nan=False)
        if args.out:
            need(args.reference is None or report['revision']['strict_recut_match'],
                 'strict recut mismatch, omit --out to see the measurements')
            mounting_io.publish(args.out, raw)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(result)


if __name__ == '__main__':
    main()
