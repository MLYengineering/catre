"""Cross-check H-221 STEP bore edits with three separately pinned R21 readers.

python3 -m tools.bridge223
python3 -m tools.bridge223 --step LOCAL.step
All four Git objects must already exist locally. No network or native CAD session.
"""
import argparse
import json
from math import dist, isclose
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from tools.read223 import require

ROOT = Path(__file__).resolve().parents[1]
PINS = {
    'writer': 'da3dbedd44bfd56decd724dda8fe012e68ddcea2',   # #87
    'sdk': '6fd3fd72cdf9da378f26ceb5bd4e5e4512881fef',      # #98
    'geometry': 'b59bf69c99dfe051c03a51953037bcf99db21063', # #121
    'faces': 'b77d7196d433c62d7c26caa0ce4e4dc46e33169c',    # #126 includes #123
}
AXES = ['2DAxis_VDirection', '2DAxis_HDirection']


def unpack(root, readers=PINS):
    for name in readers:
        commit = PINS[name]
        paths = ['catre', 'tools']
        if name == 'writer':
            paths.extend(['examples/interop/mesh_centroid.py', 'state/h176.json'])
        archive = root/(name+'.zip')
        cmd = ['git', '--no-replace-objects', 'archive', '--format=zip',
               '--output='+str(archive), commit, '--', *paths]
        if subprocess.run(cmd, cwd=ROOT).returncode:
            raise ValueError(f'Cannot export {name} at {commit}. See formats/h223.md.')
        with ZipFile(archive) as source:
            source.extractall(root/name)


def worker(task, folder, *names):
    revision = 'writer' if task == 'generate' else task
    cmd = [sys.executable, '-I', '-B', str(ROOT/'tools/read223.py'), task, str(folder), *names]
    # Open CASCADE can emit transfer statistics on stdout. Keep the report separate.
    subprocess.run(cmd, cwd=folder.parent/revision, stdout=subprocess.DEVNULL, check=True)
    return json.loads((folder/(task+'.json')).read_text())


def matches(a, b):
    return isclose(a, b, rel_tol=0, abs_tol=1e-7)


def inspect(positions, holes, stages, body):
    """Join through serials within a file. Never choose a Hole by diameter."""
    require(len(positions) == len(holes) == len(stages) == 2, 'expected exactly two Holes')
    require(holes[1]['previous'] == holes[0]['solid'], 'broken Hole chain')
    final, = (s for s in stages if s['hole'] == holes[1]['hole'])
    owners = dict(final['members'])
    require(len(final['members']) == len(owners) and sorted(owners) == body['faces'],
            'final face IDs disagree')
    result = []
    for h in holes:
        serial = h['hole']
        pos, = (p for p in positions if p['hole'] == serial)
        stage, = (s for s in stages if s['hole'] == serial)
        require(stage['solid'] == h['solid'] and pos['sketch'] == h['sketch'], 'wrong result or sketch')
        offsets = h['offsets']
        require([o['axis'] for o in offsets] == AXES, 'wrong axis order')
        xy = pos['xy']
        require(len(xy) == len(pos['offsets']) == 2, 'missing coordinate or constraint')
        for d, peer, coord in zip(offsets, pos['offsets'], xy, strict=True):
            require(d['targets'] == peer['targets'] and d['targets'][1] == pos['point']
                    and d['length'] == peer['length'] and matches(d['mm'], peer['mm'])
                    and matches(d['mm'], abs(coord)), 'position binding')
        tags = sorted(t for t, owner in owners.items() if owner == serial)
        require(len(tags) == 2 and tags == sorted(t for t, owner in stage['members'] if owner == serial),
                'expected two surviving wall halves')
        for tag in tags:
            wall, = (w for w in body['walls'] if w['face'] == tag)
            require(dist(wall['xy'], xy) <= 1e-7 and dist(wall['axis'][:2], [0., 0.]) <= 1e-7
                    and matches(abs(wall['axis'][2]), 1.)
                    and matches(wall['mm'], h['mm']), 'stored wall disagrees with specification')
        result.append(dict(hole=serial, sketch=h['sketch'], point=pos['point'], xy=xy,
                           offsets=offsets, diameter=h['diameter'], mm=h['mm'], faces=tags))
    require(dist(result[0]['xy'], result[1]['xy']) > 1e-7, 'ambiguous centers')
    return result


def requested(before, after, center, start, target):
    """Fixed identity test for a single diameter edit. A moved or rebound bore fails."""
    require(len(before) == len(after) == 2, 'missing bore')
    require(all(matches(h['mm'], start) for h in before) and not matches(start, target),
            'expected an edit of one of two equal bores')
    selected, = (i for i, h in enumerate(before) if dist(h['xy'], center) <= 1e-7)
    for i, (old, new) in enumerate(zip(before, after, strict=True)):
        require({**old, 'mm': new['mm']} == new, 'identity, position or wall tags changed')
        if not matches(new['mm'], target if i == selected else start):
            return False
    return True


def source_check(body, reference, pose):
    xyz = [sum(a*b for a, b in zip(row, [*body['centroid_mm'], 1.], strict=True)) for row in pose]
    require(dist(xyz, reference['centroid_mm']) <= 1e-7, 'source centroid mismatch')
    require(isclose(body['volume_mm3'], reference['volume_mm3'], abs_tol=1e-6, rel_tol=1e-10),
            'source volume mismatch')
    require(reference['step_difference_mm3'] == reference['symmetric_difference_mm3'] == 0,
            'H-221 material difference')


def trial(root, example, source=None):
    folder = root/example
    folder.mkdir()
    if source is not None:
        shutil.copyfile(source, folder/'source.step')
    control = worker('generate', folder, example)
    names = ('base', 'edited', 'opposite')
    observations = {reader: worker(reader, folder, *names) for reader in PINS}
    bodies = observations['geometry']
    states = {}
    for key in names:
        rows = inspect(*(observations[r][key] for r in ('writer', 'sdk', 'faces', 'geometry')))
        body = bodies[key]
        states[key] = dict(holes=rows, faces=len(body['faces']), volume_mm3=body['volume_mm3'],
                           centroid_mm=body['centroid_mm'])
    for key, ref in [('base', 'original'), ('edited', 'edited')]:
        source_check(bodies[key], control[ref], control['local_to_source_mm'])
    before = states['base']['holes']
    center = control['local_center_mm']
    other, = (h['xy'] for h in before if dist(h['xy'], center) > 1e-7)
    for key in ('edited', 'opposite'):
        passed = requested(before, states[key]['holes'], center,
                           control['before_mm'], control['after_mm'])
        states[key]['matches_request'] = passed
        require(passed == (key == 'edited'), 'could not distinguish edits')
    require(requested(before, states['opposite']['holes'], other,
                      control['before_mm'], control['after_mm']), 'bad opposite control')
    require(matches(bodies['edited']['volume_mm3'], bodies['opposite']['volume_mm3']),
            'control does not preserve volume')
    return dict(transfer=control, states=states)


def studio(root):
    """Check Studio's report against the axis targets in the actual files."""
    from catre import studio as cad
    folder = root/'studio'
    folder.mkdir()
    plans, names, changes, bindings = [], [], {}, {}
    for key, filename in [('K19', 'K19_pocket_hole'), ('K20', 'K20_positioned')]:
        raw = (ROOT/'examples/features'/(filename+'.CATPart')).read_bytes()
        plan, notes = cad.read(raw)
        require(not notes, 'incomplete Studio read')
        hole, = (op for op in plan['operations'] if op['kind'] == 'hole')
        binding, = (role for role in ('free', 'held') if hole.get(role))
        bindings[key] = binding
        plans.append(plan)
        (folder/key).write_bytes(raw)
        names.append(key)
        for route in ('complete', 'specification'):
            name = key+'-'+route
            rebuilt, report = cad.write(plan, None if route == 'complete' else route)
            require(report['route'] == route, 'Studio route changed')
            changes[name] = [field for field in ('dimensioned', 'not_dimensioned')
                             if report.get(field)]
            for field in changes[name]:
                require(report[field] == [hole['name']], 'report names a different Hole')
            (folder/name).write_bytes(rebuilt)
            names.append(name)
    records = worker('sdk', folder, *names)
    distances = {}
    for name in names:
        hole, = records[name]
        offsets = hole['offsets']
        if offsets:
            require([o['axis'] for o in offsets] == AXES and
                    len({o['targets'][1] for o in offsets}) == 1, 'incomplete position binding')
        distances[name] = [[o['axis'], o['mm']] for o in offsets]
    for key, binding in bindings.items():
        before = distances[key]
        require((binding == 'held') == bool(before), 'source binding disagrees with SDK')
        for route in ('complete', 'specification'):
            name = key+'-'+route
            after = distances[name]
            if before and after:
                require(before == after, 'axis or length changed')
            expected = [] if before == after else ['dimensioned' if after else 'not_dimensioned']
            require(changes[name] == expected, 'Studio report disagrees with SDK')
    return dict(equal_plans=plans[0] == plans[1], bindings=bindings, distances=distances,
                reported_changes=changes)


def run(source=None):
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        unpack(root)
        result = dict(revisions=PINS, native_edit_verified=False)
        if source is not None:
            result['local'] = trial(root, 'local', source)
        else:
            result['studio'] = studio(root)
            for name in ('rectangle', 'signed'):
                result[name] = trial(root, name)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--step', type=Path, help='one local STEP with two equal, positioned through bores')
    args = parser.parse_args()
    try:
        result = run(args.step)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'H-223 incomplete: {exc}\n')
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
