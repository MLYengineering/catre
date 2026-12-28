"""Review local run folders or compare through-Hole readings in named files. Never start CATIA."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from stat import S_ISREG

from catre.assembly import indexed
from catre.check_document import read_regions
from catre.graph import decode
from catre.lineage import serial_fields
from catre.scope import first_pad, need
from catre.spec_stream import parse
from catre.synchro import State
from tools import (accept106, ancestry105, audit84, consistency143, contours110, diff_k59, exchange119,
                   feature_review, floors109, identity117, k24, key80, ladder121, profile107, sketch95,
                   sketch_links94, solver77, state102, twin96)

REFERENCE = 'K5_13.CATPart'
TWIN = {f'twin_{state}.CATPart': state for state in twin96.STATES}
SAVES = (accept106.EDITED, accept106.REOPENED, accept106.FRESH)
REPORTS = {twin96.REPORT: 'twin', accept106.REPORT: 'first', accept106.RESTART: 'restart',
           ladder121.REPORT: 'ladder'}
DESIGN = twin96.Design()
TARGETS = twin96.targets(DESIGN)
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
    """Only emit stage names from the protocols, never arbitrary report text."""
    steps = ('start system open tree first_update radius edit edit_update save close reopen '
             'reopen_update resave reopen_close fresh_open fresh_update fresh_save fresh_close probe')
    if value in steps.split():
        return value
    name, _, action = (value or '').partition('.')
    if name in (*twin96.OBSERVED, 'probe') and action in (
            'create sketch_block pad sketch_circle pocket pocket_update check close measure save open edit'.split()):
        return value
    return None


def ladder_report(judged, obs):
    """Keep the first failure in the climb separate from the later controls."""
    rungs = {}
    for row in judged['rungs']:
        key = row['rung']
        item = rungs[key] = dict(run=row['run'], control=row['control'])
        if not row['run']:
            continue
        rung = ladder121.BY_KEY[key]
        end, size = row['end'], row['reported_bytes']
        item.update(end=end if end in ('complete', 'stopped', 'crashed', 'no_end_line') else 'unknown',
                    stage=stage(row['stage']), last_mark=stage(row['last_mark']),
                    left_open=twin96.flag(obs.get(f'{key}.left_open')),
                    passed=row['passed'], first_failed_step=row['first_failed_step'],
                    reported_bytes=size, size_matches=None if size is None else size == rung.bytes,
                    measured=row['measured'])
        if rung.radius:
            # A measured circle and a reported driving dimension are distinct observations.
            scale = row['dimension_scale']
            values = {}
            for step in ('updated', 'pending', 'edited'):
                value = twin96.number(obs.get(f'{key}.{step}.dimension'))
                values[step] = value/scale if scale in (1, 2) and value is not None else None
            item['radius_dimensions_mm'] = values
            item['radius_checks'] = row['radius_checks']
            item['dimension_matches'] = {
                step: row['radius_checks'].get(step, {}).get('dimension') for step in values}
    return dict(sessions=judged['sessions'], first_break=judged['first_break'],
                controls=judged['controls'], rungs=rungs)


def report(data, phase):
    """Share the check commands' parsers and judges, even for report-only returns."""
    if isinstance(data, str):
        return dict(status=data)
    api = {'twin': twin96, 'ladder': ladder121}.get(phase, accept106)
    try:
        obs = api.parse_report(data.decode('ascii', errors='replace'))
        if api is accept106 and obs['phase'] != phase:
            return dict(status='wrong_phase')
        if len(obs.get('design', '').split()) != 6 or api.read_design(obs) != DESIGN:
            return dict(status='wrong_design')
        judged = api.judge(obs)
        status = judged['result'] if judged['result'] in ('complete', 'stopped') else 'incomplete'
        out = dict(status=status, stage=stage(judged.get('stage')),
                   release=twin96.number(judged['catia']['release']),
                   service_pack=twin96.number(judged['catia']['service_pack']))
        if phase == 'ladder':
            out.update(ladder_report(judged, obs))
        elif phase == 'twin':
            out['dimension_scale_known'] = twin96.number(obs.get('first.dimension_scale')) in (1, 2)
            for key in ('twin_built', 'missing_states', 'disagreements', 'unreadable'):
                out[key] = judged[key]
        else:
            out.update(last_mark=stage(judged['last_mark']), passed=judged['passed'],
                       first_failed_step=judged['first_failed_step'], measured=judged['measured'],
                       radius_checks=judged['radius_checks'])
            if phase == 'first':
                out['reported_bytes'] = judged['file_bytes']
        json.dumps(out, allow_nan=False)
        return out
    except ERRORS:
        return dict(status='invalid')


def sketches(raw, block_only=False):
    scan = sketch_links94.scan(raw)
    need(not scan['unsupported'], 'unreadable sketch')
    if block_only:
        block, = scan['sketches']
        need(len(block['lines']) == 4 and not block['circles'], 'one block')
        return (block,)
    block, cut = sorted(scan['sketches'], key=lambda s: len(s['circles']))
    need(len(block['lines']) == 4 and not block['circles'] and
         len(cut['circles']) == 1 and not cut['lines'], 'plate and circle')
    return block, cut


def comparison(raw, reference, block_only=False):
    """Match the two distinct profiles by shape even if the history reader abstains."""
    roles = ('block',) if block_only else ('block', 'circle')
    differences = {}
    for role, left, right in zip(roles, sketches(reference, block_only), sketches(raw, block_only), strict=True):
        delta = sketch95.compare(left, right)
        differences[role] = dict(same_ordered_geometry=delta['same_ordered_geometry'],
                                 changed_dependencies=sorted(delta['dependency_delta']))
    return differences


def length_binding(spec, serial):
    """Reuse the solver's ID checks even when the circle still has its old radius."""
    try:
        book = solver77.Sketches(spec, 0)
        fields = solver77.constraint(book.rows[serial].data, book.w)
        return book.length_binding(serial, fields)
    except ERRORS:
        return None


def radius_reading(pocket, expected):
    facts = pocket['observed']
    radii = [k for k, v in facts.items() if k.startswith('ConstraintDYS.') and v['type'] == 44]
    if len(radii) != 1 or 'stored' not in facts[radii[0]]:
        return None
    label, = radii
    r = facts[label]
    # A support child can have a ConstraintDYS label too. Require the sketch's
    # own roster and solver to identify the same constraint on the same circle.
    constraints = [k for k in facts['members'] if k.startswith('ConstraintDYS.')]
    circles = [k for k in facts['members'] if k.startswith('2DCircle.')]
    match = (expected['constraints'] and constraints == facts['solver'] == [label]
             and len(circles) == 1 and r['elements'] == circles and r['stored'] == expected['radius']
             and r['radius'] == expected['circle_radius'])
    return pocket['objects'][label]['serial'], r, bool(match)


def solver_agreement(spec, rows, words, sketch, serial):
    solver = serial_fields(rows[sketch], words)['SolveManager']
    members, _ = indexed(rows[solver].data, words, 'Constraints')
    row = rows[serial]
    node = decode(spec, row.offset, row.end, words)
    return members == [(serial, node.ident)] if node else None


def pending_length_matches_resave(resave, pending, *, expected_radius=18):
    """Test the old operands against the preceding save, never relax the ID check."""
    def reading(raw, stage):
        spec = read_regions(raw)[16]
        book = solver77.Sketches(spec.payload, spec.offset)
        pocket = diff_k59.inspect(raw)['Pocket']
        expected = TARGETS[stage]
        if stage == 'pending':
            expected = dict(expected, radius=expected_radius)
        key, _, match = radius_reading(pocket, expected)
        sketch = pocket['objects']['sketch']['serial']
        solver = solver_agreement(book.data, book.rows, book.w, sketch, key)
        mode = key80.constraint_mode(book.data, book.rows[key], book.w)
        need(solver is not None and mode in (1, 2), 'radius mode or solver')
        if not (match and solver and mode == 1):
            return False
        fields = solver77.constraint(book.rows[key].data, book.w)
        (length, indexed_id), = fields['values']
        need(book.owners.get(length) == key and book.groups[key] == [length]
             and fields['_FtrList'].count((length, 0)) == 1
             and book.rows[length].role == 'Radius', 'radius owner')
        state = State(book.data, book.rows, book.w)
        operand, = [f for f in state.fields[key] if f.name == 'values']
        need(operand.reference and operand.type == 0x17, 'values operand')
        headers, _ = identity117._headers(spec, book.rows, book.w)
        for i, kind in ((key, 'ConstraintDYS'), (length, 'LENGTH')):
            need(book.oid(i, kind) == headers[i] not in identity117.MISSING
                 and list(headers.values()).count(headers[i]) == 1, 'unique radius IDs')
        return state, headers, key, length, fields, operand, indexed_id

    if not isinstance(resave, bytes) or not isinstance(pending, bytes):
        return None
    try:
        original = reading(resave, 'resave')
        edited = reading(pending, 'pending')
        if original is False or edited is False:
            return False
        a, ids, key, length, before, previous, old_index = original
        b, updated, owner, target, after, current, new_index = edited
        # Only the LENGTH header ID is renewed. Its owner's two operands still
        # identify the old LENGTH while its input has lost the synchronized bit.
        if not (key == owner and length == target and before == after
                and ids[length] == previous.operand == old_index == current.operand == new_index
                and previous.marker == 0xF4 and current.marker == 0xE4
                and not a.stale(key) and b.stale(key)
                and ids[length] != updated[length] and updated == {**ids, length: updated[length]}):
            return False
        cleared, stale, _ = a.spread(length)
        return state102.observed(a, b) == (set(cleared), stale)
    except ERRORS:
        return None


def with_radius_mode(result, raw, serial, *, sketch=None):
    """Keep measured values when the saved constraint cannot establish driving."""
    if sketch is not None:
        result.update(solver_id_agrees=None, length_binding_agrees=None)
    try:
        spec = diff_k59.payload(raw)
        rows, words = diff_k59.rows_of(spec)
        row = rows[serial]
        if sketch is not None:
            # The loose link comparison retains serials only. The strict sketch
            # reader already checks IDs but can abstain during a pending edit.
            result['length_binding_agrees'] = length_binding(spec, serial)
            result['solver_id_agrees'] = solver_agreement(spec, rows, words, sketch, serial)
        mode = key80.constraint_mode(spec, row, words)
    except ERRORS:
        mode = None
    result['radius_mode_integer'] = mode
    if result['matches_target']:
        checks = (result.get('solver_id_agrees', True), result.get('length_binding_agrees', True))
        if mode == 2 or False in checks:
            result['matches_target'] = False
        elif mode is None or None in checks:
            result['matches_target'] = None
    return result


def links(raw, reference, expected):
    delta = diff_k59.compare(reference, raw)
    result = dict(incomplete=delta['incomplete'],
                  changed_fields={k: sorted(v) for k, v in delta['differences'].items()})
    # The strict sketch reader can reject a deliberate pending edit. This decoder
    # retains both readings even when the dimension is ahead of the geometry.
    pocket = delta['control']['Pocket']
    reading = radius_reading(pocket, expected)
    if reading is None:
        return result
    key, r, match = reading
    result.update(dimension_mm=r['stored'], circle_mm=r['radius'], matches_target=match)
    return with_radius_mode(result, raw, key, sketch=pocket['objects']['sketch']['serial'])


def pad(raw):
    regions = read_regions(raw)
    features = {r.serial: r.kind for r in parse(regions[16].payload).rows}
    size = first_pad(regions[20].payload, regions[23].payload, features)['stored_mm']
    return dict(stored_mm=size, matches_target=size == [DESIGN.width, DESIGN.depth, DESIGN.height])


def roster_order(raw):
    row = audit84.observe(raw)[0]
    return row['roster'] == row['mode_members']


def inspect_part(raw, reference, state, *, rung=None):
    """Keep independent readers useful when another reader rejects the layout."""
    expected = TARGETS[state]
    radius = expected['circle_radius']
    circle = [0, 0, radius]
    block_only = rung is not None and rung.pocket is None
    through = rung is not None and rung.pocket == 'through'
    roles = ['Pad'] if block_only else ['Pad', 'Pocket']
    active = not expected['pocket_inactive']
    checks = {}

    def check(name, run):
        try:
            result = run()
            json.dumps(result, allow_nan=False)
            checks[name] = result
        except ERRORS:
            checks[name] = 'unsupported'

    def operations(rows):
        ordered = sorted(rows, key=lambda r: r['kind'])
        need([r['kind'] for r in ordered] == roles, 'unexpected operation set')
        return ordered

    def sketch():
        if block_only:
            block, = sketches(raw, True)
            return dict(closed=block['closed'])
        block, cut = sketches(raw)
        c, = cut['circles']
        radii = [d for d in cut['dimensions'] if d['type'] == 44 and d['targets'] == [c['ea']]]
        dims = [d['mm'] for d in radii]
        want = [expected['radius']] if expected['constraints'] else []
        closed = block['closed'] and cut['closed']
        centre = c['center'] == cut['axes'][0]
        result = dict(closed=closed, centre_link=centre,
                      xy_radius_mm=[*c['xy'], c['radius']], radius_dimensions_mm=dims,
                      matches_target=(closed and centre == (state not in ('stage_free', 'stage_radius'))
                                      and [*c['xy'], c['radius']] == circle and dims == want
                                      and len(cut['constraints']) == expected['constraints']))
        if len(radii) == 1:
            return with_radius_mode(result, raw, radii[0]['constraint'])
        return result

    def paths():
        rows = operations(profile107.inspect(raw)['paths'])
        return dict(wire_edges=[r['edges'] for r in rows])

    def picks():
        rows = operations(identity117.inspect(raw))
        # A HybridBody owns the operation, which owns the sketch. Its
        # roster has no fifth copy. ID equality alone cannot supply a pick.
        checks['id_count'] = {r['kind']: len(r['ids']) for r in rows}
        checks['available_ids_agree'] = {
            r['kind']: bool(r['ids']) and len(set(r['ids'].values())) == 1
            and r['ids'].get('member') not in identity117.MISSING
            and set(r['ids']) == set(identity117.NESTED if r.get('nested_sketch') else identity117.ALL)
            for r in rows}
        return {r['kind']: None if r.get('nested_sketch') else
                r['sketch_pick'] is not None and not r['problems'] and checks['available_ids_agree'][r['kind']]
                for r in rows}

    def walls():
        trial = ancestry105.trial(raw)
        observed = [list(r['wall'][:3]) for r in trial['rows']]
        return dict(xy_radii_mm=observed, matches_target=observed == [circle]*2,
                    swaps_detected=trial['with_start'], swaps=trial['swaps'])

    def planes():
        cut, = floors109.inspect(raw)

        def levels(side):
            return [loop['z'] for face in cut[side] for loop in face['loops']]
        entry, floor, exit_z = levels('entry'), levels('floor'), levels('exit')
        ends = ([], [DESIGN.height]) if through else ([DESIGN.cut], [])
        return dict(entry_mm=entry, floor_mm=floor, exit_mm=exit_z,
                    matches_target=entry == [0] and (floor, exit_z) == ends)

    def contours():
        rows = contours110.compare(raw)
        cut, = rows
        return dict(spec_equals_result=not contours110.mismatch(rows),
                    result_matches_target=list(map(list, cut['result'])) == [circle])

    def supports():
        rows = operations(exchange119.snapshot(raw).values())
        if block_only:
            return dict(block_only=rows[0]['circles'] is None)
        pad, pocket = rows
        return dict(placed_mm=pocket['circles'], matches_target=pad['circles'] is None
                    and pocket['circles'] == [[0, 0, 0, radius]])

    def keys():
        rows = key80.inspect(raw, strict=False)
        return dict(matches=sum(r['actual'] == r['expected'] for r in rows), measured=len(rows))

    check('sketch', sketch)
    baseline = 'original' if rung else 'K5_13'
    check('sketch_vs_'+baseline, lambda: comparison(raw, reference, block_only))
    if rung is None or rung.radius:
        check('links_vs_'+baseline, lambda: links(raw, reference, expected))
    if rung:
        check('pad', lambda: pad(raw))
        check('mode_order', lambda: dict(original_matches_roster=roster_order(reference),
                                         saved_matches_roster=roster_order(raw)))
    check('five_ids_agree', picks)
    check('field_keys', keys)
    if active:
        check('profiles', paths)
        check('supports', supports)
        if not block_only:
            check('planes', planes)
            check('contours', contours)
        # Bound costly in-memory counterexamples to the expected two-profile design.
        if checks['profiles'] == dict(wire_edges=[4, 2]):
            check('walls', walls)
            check('id_conflicts_withheld', lambda: identity117.measure(raw)[0]['conflicts_withheld'])
            check('edge_orders_rejected', lambda: exchange119.survey(raw)[0]['edge_orders_rejected'])
    else:
        checks['solid'] = 'skipped_expected_inactive'
    return checks


def saved(data, reference, state, known, *, rung=None, stopped=False):
    if isinstance(data, str):
        return dict(status=data)
    if not (data.startswith(b'V5_CFV2\0') and data.endswith(b'CB__END\0')):
        return dict(status='invalid_container')
    original = known.get(sha256(data).hexdigest())
    checks = inspect_part(data, reference, state, rung=rung)
    target = TARGETS[state]
    out = dict(status='unchanged_example' if original else 'unverified', example=original,
               target_mm=dict(circle=target['circle_radius'],
                              dimension=target['radius'] if target['constraints'] else None),
               checks=checks)
    if rung:
        out.update(reference=rung.file, stopped=stopped)
        if not rung.pocket or stopped:
            out['target_mm'] = None
        if stopped:
            # Park can run before the edit, between edit and Update, or after SaveAs.
            for reading in checks.values():
                if isinstance(reading, dict):
                    reading.pop('matches_target', None)
                    reading.pop('result_matches_target', None)
    elif state == 'first' and not original:
        try:
            part = k24.Part(data)
            pad = k24.inspect(part, part.pad())
            out['k24'] = dict(pad_mm=twin96.number(pad['mm']), plan_supported=pad['editable'])
        except ERRORS:
            out['k24'] = 'unsupported'
            # Package E can forecast the native twin without authorizing a write.
            from tools.pad125 import Forecast
            try:
                out['pad_prediction'] = Forecast(data).report()
            except ERRORS:
                out['pad_prediction'] = None
    return out


def ladder_parts(folder, known, rungs):
    """Compare both kinds of save to the pinned reference, never to a returned donor."""
    parts = {}
    for rung in ladder121.RUNGS:
        for suffix in ('', '_stopped'):
            name = f'ladder_{rung.key}{suffix}.CATPart'
            data = read(folder/name, ladder121.LIMIT)
            if data == 'missing':
                if not suffix and rungs.get(rung.key, {}).get('run'):
                    parts[name] = dict(status='missing')
                continue
            reference = (rung.folder/rung.file).read_bytes()
            need(known.get(sha256(reference).hexdigest()) == rung.file, 'check the shipped rung digest')
            state = 'updated' if rung.radius else 'stage_free'
            parts[name] = saved(data, reference, state, known, rung=rung, stopped=bool(suffix))
    return parts


def original_parts(folder, known, reports, ladder_run):
    """Size is an observation from each protocol. Only a digest identifies a part."""
    rungs = reports['ladder'].get('rungs', {})
    originals = []
    by_name = {r.file: r.key for r in ladder121.RUNGS}
    for name in dict.fromkeys((*accept106.SIZES, *by_name)):
        raw = read(folder/name, accept106.LIMIT)
        if isinstance(raw, bytes):
            example = known.get(sha256(raw).hexdigest())
            size = reports['first'].get('reported_bytes') if name in accept106.SIZES else None
            key = by_name.get(name)
            item = dict(example=example, name_matches=name == example,
                        reported_size_matches=None if size is None else len(raw) == size)
            if key and (ladder_run or name not in accept106.SIZES):
                item['rung'] = key
                size = rungs.get(key, {}).get('reported_bytes')
                item['ladder_size_matches'] = None if size is None else len(raw) == size
            originals.append(item)
        elif raw != 'missing':
            originals.append(dict(status=raw))
    return originals


def check(folder):
    """Report one run separately. No scanning other files or matching by size alone."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        return dict(status='invalid_folder')
    known = {digest: name for name, digest in ladder121.known().items()}
    reference = (accept106.NATIVE/REFERENCE).read_bytes()
    need(known.get(sha256(reference).hexdigest()) == REFERENCE, 'check the shipped K5.13 digest')
    reports = {phase: report(read(folder/name, 262144 if phase == 'ladder' else 65536), phase)
               for name, phase in REPORTS.items()}
    ladder = ladder_parts(folder, known, reports['ladder'].get('rungs', {}))
    ladder_run = bool(ladder) or reports['ladder']['status'] != 'missing'
    originals = original_parts(folder, known, reports, ladder_run)
    features, feature_parts, inputs = feature_review.review(folder, read)
    feature_folder = bool(feature_parts or inputs or features['status'] != 'missing')
    if feature_folder:
        reports['features'] = features
        originals.extend(inputs)
    ladder_folder = ladder_run or feature_folder or any('rung' in item for item in originals)
    parts, pair = {}, {}
    for states, phases in ((TWIN, ('twin',)), (dict.fromkeys(SAVES, 'updated'), ('first', 'restart'))):
        group = {}
        for name, state in states.items():
            raw = read(folder/name, twin96.LIMIT)
            group[name] = saved(raw, reference, state, known)
            if state in ('resave', 'pending'):
                pair[state] = raw
        # Avoid unrelated missing-file lists in a ladder folder.
        if (not ladder_folder
                or any(reports[p]['status'] != 'missing' for p in phases)
                or any(item['status'] != 'missing' for item in group.values())):
            parts.update(group)
    pending = parts.get('twin_pending.CATPart', {}).get('checks', {}).get('links_vs_K5_13')
    if isinstance(pending, dict):
        pending['pending_length_matches_resave'] = pending_length_matches_resave(**pair)
    parts.update(ladder)
    parts.update(feature_parts)
    present = {name: item for name, item in parts.items() if item['status'] != 'missing'}
    found = present or originals or any(r['status'] != 'missing' for r in reports.values())
    return dict(status='review' if found else 'empty', native_edit_verified=False,
                reports=reports, originals=originals, offline=present,
                missing_files=[name for name in parts if name not in present])


def check_part(path):
    """An explicitly named local part needs no run folder or shipped donor."""
    raw = read(Path(path), accept106.LIMIT)
    if isinstance(raw, str):
        return dict(status=raw, native_edit_verified=False, through_hole=None)
    return dict(status='review', native_edit_verified=False,
                through_hole=consistency143.inspect(raw))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--parts', action='store_true',
                     help='compare one through Hole per named CATPart instead of reviewing folders')
    cli.add_argument('paths', type=Path, nargs='+')
    args = cli.parse_args(argv)
    try:
        review = check_part if args.parts else check
        results = [review(path) for path in args.paths]
        print(json.dumps(results, indent=2, allow_nan=False))
    except (OSError, ValueError):
        cli.error('cannot evaluate the supplied inputs')
    if not all(r['status'] == 'review' for r in results):
        return 2
    if args.parts:
        states = {r['through_hole']['status'] for r in results}
        if 'unknown' in states:
            return 2
        if 'disagree' in states:
            return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
