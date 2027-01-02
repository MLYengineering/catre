"""Reacquire physical Hole picks across STEP placements. Offline, aggregate output only."""
import argparse
from hashlib import sha256
import json
from math import dist, pi, radians
from pathlib import Path

from catre import editor, hole_match, machining, rounded_part, rounded_step, section_reader
from catre import signed_reference, step_export, step_frame, step_import as step
from catre.check_document import read_regions
from catre.scope import need
from tools import brep206, display232, gantry252, series228, stand242, transfer221


# The first pick is fixed under reflection. The second requires a cap datum.
CASES = {'A20': ((7, 4.8), (13, 4.2)), 'A28': ((4, 4.8), (7, 4.59)), 'D04': ((2, 8.), (3, 2.7))}
POSES = {'shift': ((0, 1, 0), 0), 'quarter': ((0, 1, 0), 90),
         'turnover': ((1, 0, 0), 180), 'tilt': ((2, -4, 1), 121)}


def _motion(name):
    from OCP.gp import gp_Ax1, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
    axis, degrees = POSES[name]
    motion = gp_Trsf()
    motion.SetRotation(gp_Ax1(gp_Pnt(), gp_Dir(*axis)), radians(degrees))
    motion.SetTranslationPart(gp_Vec(71, -42, 19))
    return motion


def _rebuild(solid):
    incoming = step._load_step(step_export._write(solid))
    plan, _ = section_reader.recognize(incoming, rectangular=True)
    raw, report = rounded_part.build(plan, constrain_outline=True)
    pose = rounded_step._placement(plan)
    stored = rounded_step.stored_solid(raw, report)
    machining.compare(solid, step_frame.transform(stored, pose))
    return raw, pose


def _oracle(bore, original_pose, motion, pose, plan):
    """Only this check knows the actual movement of the two ends of the axis."""
    from OCP.gp import gp_Pnt
    ends = [gp_Pnt(*bore.center, z).Transformed(original_pose).Transformed(motion)
            .Transformed(pose.Inverted()).Coord() for z in (0., plan.length)]
    hits = [i for i, b in enumerate(plan.bores, 1)
            if all(dist(p[:2], b.center) <= step._MM for p in ends)]
    need(len(hits) == 1 and step._same(sorted(p[2] for p in ends), (0., plan.length)),
         'physical axis lost')
    return f'bore{hits[0]}.diameter', 'same' if ends[0][2] < ends[1][2] else 'opposite'


def _check(raw, pose, expected, cadmpeg):
    plan, report = rounded_part.inspect(raw)
    tags = report['history']['result_bodies']
    stages = signed_reference.compare_stages(raw, plan, tags)
    world = step_frame.transform(rounded_step.stored_solid(raw, report), pose)
    result = machining.compare(expected, world)
    reread = step._load_step(step_export._write(world))
    check = machining.compare(expected, reread)
    (view,), failures = display232.read(display232.unpacked(read_regions(raw)[36].payload))
    need(not failures and not display232.check(view, brep206.shown(raw)[1], tags[-1]),
         'display mismatch')
    row = dict(volume_mm3=round(result['volume_mm3'], 8),
               difference_mm3=result['symmetric_difference_mm3'],
               step_difference_mm3=check['symmetric_difference_mm3'],
               stages=len(stages), max_stage_difference_mm3=max(s['symmetric_difference_mm3'] for s in stages),
               display_triangles=report['display']['triangles'], **gantry252._bindings(raw, len(plan.bores)))
    if cadmpeg:
        row['cadmpeg'] = stand242._reader(cadmpeg, raw, plan)
    return row, world


def _wrong_pick(target, key, diameter, pose, world, height, old):
    wrong = editor.edit(target, key, diameter)
    _, report = rounded_part.inspect(wrong)
    other = step_frame.transform(rounded_step.stored_solid(wrong, report), pose)
    prediction = pi*height*abs(old**2-diameter**2)/4
    delta = [abs(step._volume(step._cut(a, b))[0]) for a, b in ((world, other), (other, world))]
    need(abs(step._volume(world)[0]-step._volume(other)[0]) < 1e-6 and
         all(abs(d-prediction) < 1e-6 for d in delta), 'ordinal control')
    return [round(d, 8) for d in delta]


def measure(source, part, placement, cadmpeg=None):
    original, _ = section_reader.recognize(source, rectangular=True)
    original_pose = rounded_step._placement(original)
    reference, _ = rounded_part.build(original, constrain_outline=True)
    motion = _motion(placement)
    raw, pose = _rebuild(step_frame.transform(source, motion))
    rows = []
    for stage, (i, diameter) in enumerate(CASES[part]):
        plan, before = rounded_part.inspect(raw)
        key = f'bore{i}.diameter'
        # Neither the STEP shapes nor the known pose reach the matcher.
        if stage:
            try:
                hole_match.resolve(reference, raw, key)
            except ValueError as exc:
                need('ambiguous Hole' in str(exc), 'wrong refusal')
            else:
                raise ValueError('silently selected a symmetric Hole')
        face = ('opposite' if placement == 'turnover' else 'same') if stage else None
        pick = hole_match.resolve(reference, raw, key, face=face)
        bore = original.bores[i-1]
        physical, cap = _oracle(bore, original_pose, motion, pose, plan)
        need(pick['target'] == physical and (not stage or face == cap), 'wrong physical Hole')
        edited = editor.edit(raw, pick['target'], diameter, expected_sha256=pick['target_sha256'])
        _, after = rounded_part.inspect(edited)
        need(after['editable_mm'] == {**before['editable_mm'], physical: diameter} and
             after['history'] == before['history'], 'other driver or operation changed')
        source = transfer221._recut(source, original_pose, bore.center, original.length,
                                    bore.diameter, diameter)
        row, world = _check(edited, pose, step_frame.transform(source, motion), cadmpeg)
        row.update(source=key, target=physical, face=face, registrations=pick['registrations'],
                   ambiguous_without_face=bool(stage), diameter_mm=diameter)
        if key != physical and before['editable_mm'][key] == bore.diameter:
            row['ordinal_one_way_mm3'] = _wrong_pick(raw, key, diameter, pose, world, plan.length, bore.diameter)
        rows.append(row)
        if not stage:
            # The reference must describe the same revision as the next target.
            reference = editor.edit(reference, key, diameter)
            raw, pose = _rebuild(world)
    return dict(part=part, placement=placement, edits=rows)


def survey(source, part):
    """Census of candidate sets, independent of the two edits on selected designs."""
    original, _ = section_reader.recognize(source, rectangular=True)
    reference, _ = rounded_part.build(original, constrain_outline=True)
    motion = _motion('quarter')
    raw, pose = _rebuild(step_frame.transform(source, motion))
    plan, _ = rounded_part.inspect(raw)
    plain = hole_match.candidates(reference, raw)
    # A quarter turn in world coordinates need not keep local z=0.
    # Supply just the cap correspondence as external information.
    original_pose = rounded_step._placement(original)
    _, datum = _oracle(original.bores[0], original_pose, motion, pose, plan)
    marked = hole_match.candidates(reference, raw, face=datum)
    naive = marked if datum == 'same' else hole_match.candidates(reference, raw, face='same')
    changed = unique = directed = wrong = 0
    for i, bore in enumerate(original.bores, 1):
        key = f'bore{i}.diameter'
        actual, cap = _oracle(bore, original_pose, motion, pose, plan)
        broad, narrow = plain['choices'][key], marked['choices'][key]
        need(cap == datum and actual in narrow and set(narrow) <= set(broad), 'lost the known target')
        wrong += actual not in naive['choices'][key]
        changed += key != actual
        unique += len(broad) == 1
        directed += len(narrow) == 1
    return dict(part=part, holes=len(plan.bores), ordinal_changed=changed,
                known_cap=datum, lost_if_same_assumed=wrong,
                unique=unique, unique_with_face=directed, registrations=plain['registrations'])


def _inputs(folder):
    base = Path(__file__).resolve().parents[1]
    manifest = json.loads((base/'state/h221.json').read_text())
    for row in manifest['inputs']:
        p = row.get('plan')
        if not isinstance(p, dict) or p['corners'] != 4 or p['sharp'] or p['slots'] or p['pockets']:
            continue
        key = row['key']
        data = (folder/(key+'.step')).read_bytes()
        need(sha256(data).hexdigest() == row['sha256'], 'wrong H-221 input')
        yield key, data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='H-221 rounded STEP inputs named by key, e.g. A20.step')
    parser.add_argument('--cadmpeg', help='optional cadmpeg 1fed334 executable')
    args = parser.parse_args()
    counts, rows = [], []
    with series228.quiet_step():
        for key, data in _inputs(args.folder):
            counts.append(survey(step._load_step(data), key))
            if key in CASES:
                for placement in POSES if key == 'A20' else ('quarter', 'tilt'):
                    rows.append(measure(step._load_step(data), key, placement, args.cadmpeg))
    need({r['part'] for r in rows} == set(CASES), 'missing edit case')
    print(json.dumps(dict(hypothesis='H-254', native_edit_verified=False,
                          quarter_turn_survey=counts, edited_designs=len(CASES), placements=rows),
                     indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
