"""Read one or more flat twin / acceptance folders locally. Never start CATIA."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from stat import S_ISREG

from catre.scope import need
from tools import (accept106, ancestry105, contours110, diff_k59, exchange119, floors109,
                   identity117, k24, key80, profile107, sketch95, sketch_links94, twin96)

REFERENCE = 'K5_13.CATPart'
TWIN = {f'twin_{state}.CATPart': state for state in twin96.STATES}
SAVES = (accept106.EDITED, accept106.REOPENED, accept106.FRESH)
REPORTS = {twin96.REPORT: 'twin', accept106.REPORT: 'first', accept106.RESTART: 'restart'}
TARGETS = twin96.targets(twin96.Design())
ERRORS = (*sketch_links94.UNSUPPORTED, ArithmeticError, AssertionError, StopIteration, RecursionError)


def read(path, limit):
    """Only protocol names in a local, stationary folder. Never follow a file link."""
    try:
        info = path.lstat()
        if not S_ISREG(info.st_mode) or info.st_size > limit:
            return 'refused'
        with path.open('rb') as stream:
            data = stream.read(limit+1)
        return data if len(data) == info.st_size else 'refused'
    except FileNotFoundError:
        return 'missing'
    except OSError:
        return 'unreadable'


def stage(value):
    """Only emit stage names from the two protocols, never arbitrary report text."""
    steps = ('start system open tree first_update radius edit edit_update save close reopen '
             'reopen_update resave reopen_close fresh_open fresh_update fresh_save fresh_close probe')
    if value in steps.split():
        return value
    name, _, action = (value or '').partition('.')
    if name in (*twin96.OBSERVED, 'probe') and action in (
            'create sketch_block pad sketch_circle pocket pocket_update check close measure save open edit'.split()):
        return value
    return None


def report(data, phase):
    """Share the two check commands' parsers and judges, even for report-only returns."""
    if isinstance(data, str):
        return dict(status=data)
    api = twin96 if phase == 'twin' else accept106
    try:
        obs = api.parse_report(data.decode('ascii', errors='replace'))
        if phase != 'twin' and obs['phase'] != phase:
            return dict(status='wrong_phase')
        if len(obs.get('design', '').split()) != 6 or api.read_design(obs) != twin96.Design():
            return dict(status='wrong_design')
        judged = api.judge(obs)
        status = judged['result'] if judged['result'] in ('complete', 'stopped') else 'incomplete'
        out = dict(status=status, stage=stage(judged['stage']),
                   release=twin96.number(obs.get('catia.release')),
                   service_pack=twin96.number(obs.get('catia.service_pack')))
        if phase == 'twin':
            out['dimension_scale_known'] = twin96.number(obs.get('first.dimension_scale')) in (1, 2)
            for key in ('twin_built', 'missing_states', 'disagreements', 'unreadable'):
                out[key] = judged[key]
        else:
            out.update(last_mark=stage(judged['last_mark']), passed=judged['passed'],
                       first_failed_step=judged['first_failed_step'], measured=judged['measured'])
            if phase == 'first':
                out['reported_bytes'] = judged['file_bytes']
        json.dumps(out, allow_nan=False)
        return out
    except ERRORS:
        return dict(status='invalid')


def sketches(raw):
    scan = sketch_links94.scan(raw)
    need(not scan['unsupported'] and len(scan['sketches']) == 2, 'two readable sketches')
    block, cut = sorted(scan['sketches'], key=lambda s: len(s['circles']))
    need(len(block['lines']) == 4 and not block['circles'] and
         len(cut['circles']) == 1 and not cut['lines'], 'plate and circle')
    return block, cut


def comparison(raw, reference):
    """Match the two distinct profiles by shape even if the history reader abstains."""
    actual = sketches(raw)
    differences = {}
    for role, left, right in zip(('block', 'circle'), sketches(reference), actual):
        delta = sketch95.compare(left, right)
        differences[role] = dict(same_ordered_geometry=delta['same_ordered_geometry'],
                                 changed_dependencies=sorted(delta['dependency_delta']))
    return differences


def links(raw, reference, expected):
    delta = diff_k59.compare(reference, raw)
    result = dict(incomplete=delta['incomplete'],
                  changed_fields={k: sorted(v) for k, v in delta['differences'].items()})
    # The strict sketch reader can reject a deliberate pending edit. This decoder
    # retains both readings even when the dimension is ahead of the geometry.
    facts = delta['control']['Pocket']['observed']
    radii = [v for k, v in facts.items() if k.startswith('ConstraintDYS.') and v['type'] == 44]
    if len(radii) == 1 and 'stored' in radii[0]:
        r = radii[0]
        result.update(dimension_mm=r['stored'], circle_mm=r['radius'],
                      matches_target=bool(expected['constraints'] and r['stored'] == expected['radius']
                                          and r['radius'] == expected['circle_radius']))
    return result


def pair(rows):
    need(sorted(r['kind'] for r in rows) == ['Pad', 'Pocket'], 'one Pad and one Pocket')
    return sorted(rows, key=lambda r: r['kind'])


def inspect_part(raw, reference, state):
    """Keep independent readers useful when another reader rejects the layout."""
    expected = TARGETS[state]
    radius = expected['circle_radius']
    circle = [0, 0, radius]
    active = not expected['pocket_inactive']
    checks = {}

    def check(name, run):
        try:
            result = run()
            json.dumps(result, allow_nan=False)
            checks[name] = result
        except ERRORS:
            checks[name] = 'unsupported'

    def sketch():
        block, cut = sketches(raw)
        c, = cut['circles']
        dims = [d['mm'] for d in cut['dimensions']
                if d['type'] == 44 and d['targets'] == [c['ea']]]
        want = [expected['radius']] if expected['constraints'] else []
        closed = block['closed'] and cut['closed']
        centre = c['center'] == cut['axes'][0]
        return dict(closed=closed, centre_link=centre,
                    xy_radius_mm=[*c['xy'], c['radius']], radius_dimensions_mm=dims,
                    matches_target=(closed and centre == (state not in ('stage_free', 'stage_radius'))
                                    and [*c['xy'], c['radius']] == circle and dims == want
                                    and len(cut['constraints']) == expected['constraints']))

    def paths():
        pad, pocket = pair(profile107.inspect(raw)['paths'])
        return dict(wire_edges=[pad['edges'], pocket['edges']])

    def picks():
        rows = pair(identity117.inspect(raw))
        return {r['kind']: r['sketch_pick'] is not None and not r['problems']
                and len(r['ids']) == 5 and None not in r['ids'].values()
                and len(set(r['ids'].values())) == 1 for r in rows}

    def walls():
        trial = ancestry105.trial(raw)
        observed = [list(r['wall'][:3]) for r in trial['rows']]
        return dict(xy_radii_mm=observed, matches_target=observed == [circle]*2,
                    swaps_detected=trial['with_start'], swaps=trial['swaps'])

    def planes():
        cut, = floors109.inspect(raw)

        def levels(side):
            return [loop['z'] for face in cut[side] for loop in face['loops']]
        entry, floor = levels('entry'), levels('floor')
        return dict(entry_mm=entry, floor_mm=floor, matches_target=entry == [0] and floor == [10]
                    and not cut['exit'])

    def contours():
        rows = contours110.compare(raw)
        cut, = rows
        return dict(spec_equals_result=not contours110.mismatch(rows),
                    result_matches_target=list(map(list, cut['result'])) == [circle])

    def supports():
        pad, pocket = pair(list(exchange119.snapshot(raw).values()))
        return dict(placed_mm=pocket['circles'], matches_target=pad['circles'] is None
                    and pocket['circles'] == [[0, 0, 0, radius]])

    def keys():
        rows = key80.inspect(raw, strict=False)
        return dict(matches=sum(r['actual'] == r['expected'] for r in rows), measured=len(rows))

    check('sketch', sketch)
    check('sketch_vs_K5_13', lambda: comparison(raw, reference))
    check('links_vs_K5_13', lambda: links(raw, reference, expected))
    check('five_ids_agree', picks)
    check('field_keys', keys)
    if active:
        check('profiles', paths)
        check('planes', planes)
        check('contours', contours)
        check('supports', supports)
        # Bound costly in-memory counterexamples to the expected two-profile design.
        if checks['profiles'] == dict(wire_edges=[4, 2]):
            check('walls', walls)
            check('id_conflicts_withheld', lambda: identity117.measure(raw)[0]['conflicts_withheld'])
            check('edge_orders_rejected', lambda: exchange119.survey(raw)[0]['edge_orders_rejected'])
    else:
        checks['solid'] = 'skipped_expected_inactive'
    return checks


def saved(data, reference, state, known):
    if isinstance(data, str):
        return dict(status=data)
    if not (data.startswith(b'V5_CFV2\0') and data.endswith(b'CB__END\0')):
        return dict(status='invalid_container')
    original = known.get(sha256(data).hexdigest())
    checks = inspect_part(data, reference, state)
    out = dict(status='unchanged_example' if original else 'unverified', example=original,
               target_mm=dict(circle=TARGETS[state]['circle_radius'],
                              dimension=TARGETS[state]['radius'] if TARGETS[state]['constraints'] else None),
               checks=checks)
    if state == 'first' and not original:
        try:
            part = k24.Part(data)
            pad = k24.inspect(part, part.pad())
            out['k24'] = dict(pad_mm=twin96.number(pad['mm']), plan_supported=pad['editable'])
        except ERRORS:
            out['k24'] = 'unsupported'
    return out


def check(folder):
    """Report one run separately. No scanning other files or matching by size alone."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return dict(status='invalid_folder')
    known = accept106.known()
    reference = (accept106.NATIVE/REFERENCE).read_bytes()
    need(known.get(sha256(reference).hexdigest()) == REFERENCE, 'check the shipped K5.13 digest')
    reports = {phase: report(read(folder/name, 65536), phase) for name, phase in REPORTS.items()}
    parts = {name: saved(read(folder/name, twin96.LIMIT), reference, state, known)
             for name, state in {**TWIN, **dict.fromkeys(SAVES, 'updated')}.items()}
    originals = []
    for name in accept106.SIZES:
        raw = read(folder/name, accept106.LIMIT)
        if isinstance(raw, bytes):
            example = known.get(sha256(raw).hexdigest())
            size = reports['first'].get('reported_bytes')
            originals.append(dict(example=example, name_matches=name == example,
                                  reported_size_matches=None if size is None else len(raw) == size))
        elif raw != 'missing':
            originals.append(dict(status=raw))
    present = {name: item for name, item in parts.items() if item['status'] != 'missing'}
    found = present or originals or any(r['status'] != 'missing' for r in reports.values())
    return dict(status='review' if found else 'empty', native_edit_verified=False,
                reports=reports, originals=originals, offline=present,
                missing_files=[name for name in parts if name not in present])


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folders', type=Path, nargs='+')
    args = cli.parse_args(argv)
    try:
        results = [check(folder) for folder in args.folders]
        print(json.dumps(results, indent=2, allow_nan=False))
    except (OSError, ValueError):
        cli.error('cannot evaluate folders with the local K5.13 reference')
    return 0 if all(r['status'] == 'review' for r in results) else 2


if __name__ == '__main__':
    raise SystemExit(main())
