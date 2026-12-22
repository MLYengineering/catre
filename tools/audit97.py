"""H-097. Test a scripted slot, its independent wire and the frozen mode cohort."""
import argparse
from collections import Counter
import json
from math import cos, dist, sin, tau
from pathlib import Path
from struct import pack

from catre.foundation import compact
from catre.scope import need
from tools import audit83, native94, report97, sketch_links94, slot97
from tools.mixed55 import UNSUPPORTED

ROOT = Path(__file__).resolve().parents[1]


def compare_plan(rows, calls):
    """Preserve positive sweep and call order. Compare the stored angle branch separately."""
    literal = []
    for row, call in zip(rows, calls, strict=True):
        if row['kind'] == 'line':
            need(native94.matches([call], [('Line', *row['a'], *row['b'])]), 'script line')
            continue
        kind, x, y, r, start, stop = call
        need(kind == 'Circle' and dist([x,y,r], [*row['center'],row['radius']]) < slot97.TOL,
             'script circle')
        need(abs((stop-start)-row['sweep_rad']) < slot97.TOL, 'script sweep')
        literal.append([start, stop] == row['stored_rad'])
        need(dist([start % tau, stop % tau], row['stored_rad']) < slot97.TOL, 'script limits')
    return literal


def display_check(points, calls, depth):
    """Measure both rims separately. Eight subdivisions per half turn in this display."""
    errors = []
    for kind, *values in calls:
        if kind == 'Line':
            continue
        cx, cy, r, lo, hi = values
        for z in (0, depth):
            ring = [p for p in points if abs(p[2]-z) < 1e-5 and abs(dist(p[:2], (cx,cy))-r) < 1e-5]
            need(len(ring) == 9, 'display rim count')
            for j in range(9):
                theta = lo + j*(hi-lo)/8
                target = (cx+r*cos(theta), cy+r*sin(theta), z)
                errors.append(min(dist(target, p) for p in ring))
    need(errors and max(errors) < 1e-5, 'display rim side or spacing')
    return dict(samples=len(errors), max_error_mm=round(max(errors), 10), z_mm=[0,depth])


def controls(raw, result):
    """Fixed-width in-memory mutations only. Never send damaged data to an external reader."""
    spec = result['spec']
    ea = spec['sketch']
    book = sketch_links94._doc(raw)
    rows = spec['rows']
    failures = {}

    def reject(label, data, expected):
        try:
            slot97.inspect(data, ea)
        except ValueError as exc:
            need(str(exc) == expected, 'unexpected rejection for '+label)
            failures[label] = str(exc)
        else:
            raise ValueError('accepted '+label)

    def replace(data, start, old, new):
        end = start + len(old)
        need(len(old) == len(new) and old != new and data[start:end] == old, 'control field')
        return data[:start]+new+data[end:]

    # Same XY within tolerance. Borrow the adjacent line's endpoint.
    right = rows[spec['traversal'][1]-1]
    a, b = book.link(right['ea'])
    old = compact(right['start'])
    need(raw[a:b].count(old) == 1, 'unique endpoint serial')
    wrong = replace(raw, raw.index(old, a, b), old, compact(rows[0]['end']))
    reject('reused_endpoint', wrong, 'expected eight distinct endpoints')

    lo, hi = right['stored_rad']
    r = book.rows[right['ea']]
    old = pack('<BdBd', 230, lo, 230, hi)
    need(book.data.count(old, r.offset, r.end) == 1, 'unique angle pair')
    pos = book.data.index(old, r.offset, r.end)
    reversed_arc = replace(raw, book.base+pos, old, pack('<BdBd', 230, hi, 230, lo))
    reject('complementary_half', reversed_arc, 'arc endpoint disagreement')

    # A permutation check and even direct agreement of both vectors miss this.
    start, stop = result['mode_span']
    before = spec['ranks']
    after = [before[1], before[0], *before[2:]]
    swapped = replace(raw, book.regions[30].offset+start, pack('<4i', *before), pack('<4i', *after))
    reject('mode_only', swapped, 'mode geometry disagreement')
    for (at, end), u, v in zip(spec['report_spans'][:2], before[:2], after[:2]):
        need(end-at == len(compact(u)), 'report field width')
        swapped = replace(swapped, book.base+at, compact(u), compact(v))
    report97.compare(sketch_links94._doc(swapped))
    reject('matching_false_ranks', swapped, 'report order contradicts endpoint cycle')

    edge = result['wire']['edges'][1]
    offset = book.regions[20].offset+edge['trim_span'][0]
    stale = replace(raw, offset, raw[offset:offset+1], bytes([raw[offset]^1]))
    reject('one_bit_cgm_trim', stale, 'slot incidence limits')
    return dict(rejected=failures, paired_rank_check_alone_accepted=True,
                arc_limits_span=[pos, pos+len(old)], mode_span=[start,stop])


def audit(folder, *, display=False):
    plans = json.loads((ROOT/'state/h093.json').read_text())['plans']
    baseline = native94.inventory(folder, plans)
    counts, kinds = Counter(), Counter()
    extra, remaining = [], []
    for digest, name, raw in audit83.inputs(folder):
        record = baseline['files'][digest]
        if any(x['ea'] is None for x in record['unsupported']):
            counts['unreadable'] += 1
            continue
        book = sketch_links94._doc(raw)
        tables = report97.compare(book)
        if not tables['sketches']:
            counts['empty'] += 1
            continue
        counts['comparable'] += 1
        counts['profiles'] += len(tables['sketches'])
        kinds.update(book.rows[i].kind for i in tables['geometry'])
        counts['nonsequential'] += tables['ordinals'] != [i+1 for n in tables['counts'] for i in range(n)]
        try:
            old, candidate = report97.project(book)
        except UNSUPPORTED:
            counts['encoder_excluded'] += 1
        else:
            actual = book.regions[30].payload
            counts['previous_full_match'] += old == actual
            counts['full_match'] += candidate == actual
            counts['still_different'] += candidate != actual
            need(old != actual or candidate == actual, 'mode regression')
        for item in record['unsupported']:
            ea = item['ea']
            if item['reason'] != 'unsupported trimmed circle':
                remaining.append(dict(digest=digest, **item))
                continue
            producer, = record['producers']
            recipe = plans[name]['recipes'][producer]
            plan, = [s for s in recipe if s['alias'] == book.nodes[ea].alias]
            result = slot97.inspect(raw, ea)
            spec = result['spec']
            literal = compare_plan(spec['rows'], plan['geometry'])
            trial = dict(digest=digest, producer=producer, call_line=plan['line'], literal_limits=literal,
                         **result, controls=controls(raw, result))
            if display:
                from catpart.geometry.export import export_mesh_with_faces
                # The operation limit comes from the core producer, line 211.
                trial['display'] = display_check(export_mesh_with_faces(raw)[1], plan['geometry'], 12)
            extra.append(trial)
    base = baseline['counts']
    return dict(catia_tested=False, modes=dict(counts), members=dict(kinds),
                named=dict(total=base['named_expected'], before=base['matched'],
                           with_slot=base['matched']+len(extra)),
                remaining=remaining, slots=extra)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    cli.add_argument('--display', action='store_true', help='also run the pinned mesh reader')
    args = cli.parse_args()
    print(json.dumps(audit(args.directory, display=args.display), indent=1, allow_nan=False))
