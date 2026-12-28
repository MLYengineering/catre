"""H-126. Private, read-only review of the eight H-123 returns."""
from hashlib import sha256
import json
from math import pi, prod

from catre.cgm_check import check_solid
from catre.check_document import read_regions
from catre.scope import need, read_graph
from tools import bore56, consistency143, features123 as kit, k16, lineage70, solver77, twin96
from tools.mixed55 import Experiment, UNSUPPORTED

ERRORS = UNSUPPORTED + (ArithmeticError, AssertionError, StopIteration, RecursionError)
# Disjoint circular cuts as (x, y, radius, bottom Z, top Z) in mm.
MIXED = ((0, 0, 15, 0, 10), (-55, -25, 5, 0, 25))
CUTS = {
    'through': ((-22, 13, 7, 0, 16),),
    'blind': ((-22, 13, 7, 0, 9),),
    'counterbore': ((5, -25, 9, 0, 5), (5, -25, 5, 5, 15)),
    'thread': ((40, -25, 4.188, 0, 15),),
    'two': ((-65, -25, 5, 0, 12), (-30, -25, 5, 0, 25)),
    'mixed': MIXED, 'positioned': MIXED,
}


def moments(stock, cuts):
    """The rectangular cutter is centered and starts on Z = 0."""
    volume = prod(stock)
    total = [0., 0., volume*stock[2]/2]
    removed = [(60*30*10, (0, 0, 5))] if cuts is None else [
        (pi*r*r*(hi-lo), (x, y, (lo+hi)/2)) for x, y, r, lo, hi in cuts]
    for v, center in removed:
        volume -= v
        for axis, x in enumerate(center):
            total[axis] -= x*v
    need(volume > 0, 'empty result')
    return volume, [v/volume for v in total]


def expected(rung):
    volume, center = moments(rung.stock, CUTS.get(rung.key))
    need(abs(volume-rung.volume) < 1e-6, 'volume disagreement')
    return center


def reading(raw, target, height):
    values = [twin96.number(v) for v in (raw or '').split()]
    if len(values) != 3 or None in values:
        return None
    # Match the convention of the twin and acceptance protocols, using one scale for XYZ.
    scale = 1000 if abs(values[2]) < height/100 else 1
    xyz = [v*scale for v in values]
    return dict(mm=xyz, disagree=[axis for axis, x, y in zip('xyz', xyz, target)
                                  if abs(x-y) > .01])


def report(raw):
    """Project only fixed labels, numeric observations and booleans. Never echo test text."""
    if isinstance(raw, str):
        return dict(status=raw)
    try:
        obs = kit.parse_report(raw.decode('ascii', errors='replace'))
        judged = kit.judge(obs)
        rows = {}
        for row in judged['rungs']:
            key = row['rung']
            if not row['run']:
                continue
            rung = kit.BY_KEY[key]
            center = expected(rung)
            end = row['end']
            item = dict(end=end if end in ('complete', 'stopped', 'crashed', 'no_end_line') else 'unknown',
                        last_mark=row['last_mark'] if row['last_mark'] in ('open', 'update', 'save') else None,
                        left_open=twin96.flag(obs.get(key+'.left_open')),
                        size_matches=row['reported_bytes'] == rung.bytes,
                        h123_passed=row['passed'], first_failed_step=row['first_failed_step'],
                        predicted_mm3=row['predicted_mm3'], expected_center_mm=center)
            for phase in ('opened', 'updated'):
                cog = reading(obs.get(f'{key}.{phase}.cog'), center, rung.stock[2])
                item[phase] = dict(volume_mm3=row[phase+'_mm3'], center=cog)
            rows[key] = item
        result = dict(status='complete' if judged['result'] == 'complete' else 'incomplete',
                      sessions=judged['sessions'], release=twin96.number(judged['catia']['release']),
                      service_pack=twin96.number(judged['catia']['service_pack']), rungs=rows)
        json.dumps(result, allow_nan=False)
        return result
    except ERRORS:
        return dict(status='invalid')


def geometry(raw, e):
    """Read the actual stock and cutter bounds, independently of the shape count or report."""
    regions = read_regions(raw)
    scopes, _, _ = read_graph(regions[23].payload)

    def box(feature):
        scope, = [s for s in scopes.values() if s.feature == feature]
        faces = check_solid(regions[20].payload, scope.body)
        points = {p for face in faces for p in face}
        axes = [sorted(set(a)) for a in zip(*points)]
        need(len(points) == 8 and len(axes) == 3 and all(len(a) == 2 for a in axes), 'box')
        (x, u), (y, v), (z, w) = axes
        need(x == -u and y == -v and z == 0, 'stock or cut origin')
        return [u-x, v-y, w]

    stock = box(e.chain[0].result)
    walls = bore56.trims(raw)
    if not walls:
        need([s.kind for s in e.chain] == ['Pad', 'Pocket']
             and box(e.chain[1].operation) == [60, 30, 10], 'rectangular pocket')
        return stock, None
    return stock, sorted((*w['xy'], w['radius'], *w['trim_z']) for w in walls)


def positions(raw, e):
    """Return the signed center and positive axis distances in operation order."""
    rows = [s for s in solver77.trace(raw) if s['role'] == 'position']
    holes = [s.operation for s in e.chain if s.kind == 'Hole']
    need(sorted(s['operation'] for s in rows) == sorted(holes), 'position coverage')
    out = []
    for op in holes:
        s, = [s for s in rows if s['operation'] == op]
        dims = s['dimensions']
        if s['types']:
            need(s['indexed'] and s['types'] == [33, 33] and len(dims) == 2
                 and [list(d['targets']) for d in dims] ==
                 [[axis, s['point']] for axis in s['axes'][:0:-1]], 'unsupported position constraints')
        need(len(dims) == len(s['types']), 'position dimensions')
        out.append(dict(xy_mm=s['xy'], axis_distances_mm=[d['mm'] for d in dims]))
    return out


def threads(e):
    results = []
    for s in e.chain:
        if s.kind == 'Hole':
            metric = k16.metric(e, s.operation)
            results.append(None if metric is None else
                           [metric[k] for k in ('nominal_mm', 'pitch_mm', 'pilot_mm', 'thread_mm', 'depth_mm')])
    return results


def saved(raw, reference, stopped, known):
    """Keep the geometry, solver and thread checks independent. A stopped copy has no target."""
    if isinstance(raw, str):
        return dict(status=raw)
    if not (raw.startswith(b'V5_CFV2\0') and raw.endswith(b'CB__END\0')):
        return dict(status='invalid_container')
    example = known.get(sha256(raw).hexdigest())
    item = dict(status='unchanged_example' if example else 'unverified', example=example, stopped=stopped)
    try:
        e, ref = Experiment(raw), Experiment(reference)
    except ERRORS:
        return dict(item, checks='unsupported')
    kinds = [s.kind for s in e.chain]
    # Do not publish arbitrary operation names from a private file.
    checks = dict(chain_matches=None if stopped else kinds == [s.kind for s in ref.chain])
    item['checks'] = checks
    try:
        stock, cuts = geometry(raw, e)
        same = (stock, cuts) == geometry(reference, ref)
        checks['geometry'] = dict(stock_mm=stock, cuts=cuts, matches=None if stopped else same)
    except ERRORS:
        checks['geometry'] = None
    for name, read in [('position', lambda data, part: positions(data, part)),
                       ('thread', lambda data, part: threads(part))]:
        try:
            seen = read(raw, e)
            checks[name] = dict(values=seen, matches=None if stopped else seen == read(reference, ref))
        except ERRORS:
            checks[name] = None
    if 'Hole' in kinds:
        try:
            stages = lineage70.trace(raw, after_pocket=kinds[1] == 'Pocket')['stages']
            checks['openings'] = [len(stage['replacements']) for stage in stages]
        except ERRORS:
            checks['openings'] = None
    return item


def review(folder, read):
    """Read only protocol files. A feature return can arrive without its report."""
    result = report(read(folder/kit.REPORT, 262144))
    parts, originals = {}, []
    sums = kit.known()
    known = {digest: name for name, digest in sums.items()}
    for rung in kit.RUNGS:
        key = rung.key
        if key in result.get('rungs', {}):
            parts[f'features_{key}.CATPart'] = dict(status='missing')
        for suffix in ('', '_stopped'):
            name = f'features_{key}{suffix}.CATPart'
            raw = read(folder/name, kit.LIMIT)
            if raw != 'missing':
                reference = (rung.folder/rung.file).read_bytes()
                need(sha256(reference).hexdigest() == sums[rung.file], 'feature reference')
                parts[name] = saved(raw, reference, bool(suffix), known)
                if key in ('through', 'two', 'mixed', 'positioned') and isinstance(raw, bytes):
                    # Separate from any comparison to a shipped reference, even on a stopped save.
                    parts[name]['through_hole'] = consistency143.inspect(raw)
        if key == 'rect':  # K5.7 is already in the original-parts review.
            continue
        source = read(folder/rung.file, kit.LIMIT)
        if isinstance(source, bytes):
            example = known.get(sha256(source).hexdigest())
            originals.append(dict(feature=key, example=example, name_matches=example == rung.file))
        elif source != 'missing':
            originals.append(dict(feature=key, status=source))
    return result, parts, originals
