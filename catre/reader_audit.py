"""Cross-check the local R21 rectangular-pocket subset against an external STEP solid."""
from .k5 import read_window
from .cgm_check import check_solid
from .scope import read_graph, need


def compare_window(spec, cgm, mapping, solid):
    import cadquery as cq
    model = read_window(spec)
    a, b = model.base, model.cutter
    scopes, _, _ = read_graph(mapping)
    by_feature = {s.feature: s for s in scopes.values()}
    need(len(scopes) == len(by_feature), 'ambiguous scope')
    # Serial numbers are part of the narrow layout validated by read_window.
    def bounds(serial):
        polys = check_solid(cgm, by_feature[serial].body)
        pts = {p for poly in polys for p in poly}
        lo, hi = zip(*[(min(xs), max(xs)) for xs in zip(*pts)])
        from itertools import product
        need(len(pts) == 8 and pts == set(product(*zip(lo, hi))), 'box vertices')
        need(lo[2] == 0 and lo[0] == -hi[0] and lo[1] == -hi[1], 'box placement')
        return [v-u for u, v in zip(lo, hi)]

    # Both profiles may now be constrained. Their variable lengths move the cut.
    from .spec_stream import parse
    pocket,=[r.serial for r in parse(spec).rows if r.kind=='Pocket']
    base, tool = bounds(26), bounds(pocket)
    expected = [[q.width, q.depth, q.height] for q in (a, b)]
    result = dict(spec_mm=expected, cgm_operands_mm=[base, tool],
                  spec_matches_cgm_operands=expected == [base, tool], consistent=None)
    if solid is None:
        return result

    def box(dims):
        w, d, h = dims
        return cq.Workplane('XY').rect(w, d).extrude(h).val()

    def compare(pair):
        reference = box(pair[0]).cut(box(pair[1]))
        need(reference.isValid() and len(reference.Solids()) == 1, 'reference boolean')
        pieces = [reference.cut(solid), solid.cut(reference)]
        need(all(p.isValid() for p in pieces), 'invalid difference')
        return sum(abs(s.Volume()) for part in pieces for s in part.Solids())

    e1, e2 = compare(expected), compare([base, tool])
    # Equivalent pocket depth is inferred from volume for this family only.
    estimated = (a.width*a.depth*a.height - solid.Volume()) / (b.width*b.depth)
    result.update(step_equivalent_depth_mm=round(estimated, 6),
                  step_vs_spec_mm3=round(e1, 8), step_vs_cgm_operands_mm3=round(e2, 8),
                  consistent=result['spec_matches_cgm_operands'] and max(e1, e2) < 1e-6)
    return result
