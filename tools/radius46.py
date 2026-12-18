"""Reproduce the H-046 comparison or write one coherent synthetic K5.9 variant."""
import argparse
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.k59_edit import edit_pocket, edit_radius
from catre.k59_measure import depth_slot, measure, radius_slots
from catre.scope import allocations, need
from tools.catia_k59 import REFERENCE
from tools.k59 import Identity, build


def spans(raw, depth=False):
    """Absolute half-open ranges. The two scalar tags are excluded."""
    r = read_regions(raw)
    inner = read_regions(r[36].payload)
    ranges = {}
    for key, tag in radius_slots(r[16].payload).items():
        start = r[16].offset + tag + 1
        ranges[key] = [start, start+8]
    if depth:
        start = r[16].offset + depth_slot(r[16].payload)
        ranges = {'limit': [start, start+8]}
    start = r[20].offset
    ranges['cgm'] = [start, start+len(r[20].payload)]
    for key, i in [('scene', 12), ('surfaces', 13)]:
        start = r[36].offset + inner[i].offset
        ranges[key] = [start, start+len(inner[i].payload)]
    return ranges


def matrix(a, b, depth=False):
    ranges = spans(a, depth)
    before, after = (10, 12) if depth else (15, 18)
    field = 'depth_mm' if depth else 'radius_mm'
    active, stable = 'consistent_radii', 'consistent_depths'
    if depth:
        active, stable = stable, active
    need(ranges == spans(b, depth) and len(a) == len(b), 'incompatible layouts')
    difference = {i for i, (x, y) in enumerate(zip(a, b)) if x != y}
    counts = {k: len(difference.intersection(range(*v))) for k, v in ranges.items()}
    need(all(counts.values()) and sum(counts.values()) == len(difference), 'diff coverage')
    base = ranges['cgm'][0]
    frames = []
    for frame in allocations(read_regions(a)[20].payload):
        start, stop = base+frame.start, base+frame.end
        offsets = sorted(difference.intersection(range(start, stop)))
        if offsets:
            frames.append(dict(tag=frame.tag, kind=frame.kind, span=[start, stop],
                               changed=len(offsets)))
    need(sum(f['changed'] for f in frames) == counts['cgm'], 'unexplained CGM delta')
    cases = []
    for bits in product((0, 1), repeat=len(ranges)):
        buf = bytearray(a)
        for enabled, (lo, hi) in zip(bits, ranges.values()):
            if enabled:
                buf[lo:hi] = b[lo:hi]
        mixed = bytes(buf)
        result = measure(mixed)
        observed = [result[field][name] for name in ranges]
        need(observed == [after if bit else before for bit in bits], 'wrong measurement')
        need(result[active] == (len(set(bits)) == 1), 'wrong classification')
        need(result[stable], 'other dimension mismatch')
        cases.append(dict(mask=''.join(map(str, bits)), measured_mm=observed,
                          consistent=result[active], sha256=sha256(mixed).hexdigest()))
    return dict(order=list(ranges), absolute_ranges=ranges, changed_bytes=counts,
                total_changed=len(difference), cgm_frames=frames, cases=cases)


def audit():
    raw = REFERENCE.read_bytes()
    target = edit_radius(raw, 18)
    results = matrix(raw, target)
    comparisons = []
    trials = [(18, 10), (10, 10), (5, 0.5), (35, 6), (13.375, 12),
              (15.123456, 15.5), (16, 10), (22, 10)]
    for i, (radius, depth) in enumerate(trials):
        uid = Identity(1750000000, 40300) if i else Identity(1797670000, 39700)
        source = build(15, depth, uid)[0] if i else raw
        edited = edit_radius(source, radius) if i else target
        direct = build(radius, depth, uid)[0]
        same = edited == direct
        reverse = edit_radius(edited, 15) == source
        need(same and reverse, 'round trip or generator mismatch')
        comparisons.append(dict(radius_mm=radius, depth_mm=depth, direct_match=same,
                                reverse_match=reverse, sha256=sha256(edited).hexdigest()))
    deeper = edit_pocket(raw, depth_mm=12)
    combined = edit_pocket(raw, radius_mm=18, depth_mm=12)
    uid = Identity(1797670000, 39700)
    need(deeper == build(15, 12, uid)[0] and edit_pocket(deeper, depth_mm=10) == raw,
         'depth round trip')
    need(combined == edit_pocket(target, depth_mm=12) == edit_radius(deeper, 18) ==
         build(18, 12, uid)[0] and edit_pocket(combined, radius_mm=15, depth_mm=10) == raw,
         'edit order mismatch')
    return dict(depth_matrix=matrix(raw, deeper, depth=True),
                depth_target_sha256=sha256(deeper).hexdigest(),
                combined_sha256=sha256(combined).hexdigest(), commutes=True,
                scope='K5.9 synthetic R21 only', native_edit_verified=False,
                source_sha256=sha256(raw).hexdigest(), target_sha256=sha256(target).hexdigest(),
                bytes_each=len(raw), comparisons=comparisons, **results)


def write_variant(path, radius, depth=None):
    need(path.suffix.lower() == '.catpart', 'expected a .CATPart filename')
    raw = edit_pocket(REFERENCE.read_bytes(), radius_mm=radius, depth_mm=depth)
    with path.open('xb') as f:
        f.write(raw)
    return dict(sha256=sha256(raw).hexdigest(), **measure(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--audit', action='store_true')
    parser.add_argument('--depth', type=float, help='blind pocket depth in mm')
    parser.add_argument('--radius', type=float, help='radius in mm, not diameter')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    change = args.radius is not None or args.depth is not None
    if args.audit == bool(args.out) or args.audit == change:
        parser.error('use --audit alone or --out with --radius and/or --depth')
    try:
        result = audit() if args.audit else write_variant(args.out, args.radius, args.depth)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
