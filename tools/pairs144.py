"""H-144. Build matched editor inputs locally for the proposed second session."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path

from catre import editor
from catre.check_document import read_regions
from catre.construct import Block
from catre.mounting_io import publish
from catre.product import Identity
from catre.scope import need
from tools import features123, k513, moments144, package127, profile98, saved122
from tools.mixed55 import Experiment

ROOT = features123.ROOT
FROZEN = ROOT/'state/h144.json'
# Stable IDs for the native and offline legs. Always start from the baseline.
TARGETS = (
    ('K5.13', 'pocket.radius', 18), ('K5.13', 'pocket.depth', 12),
    ('K5.7', 'pad.height', 20), ('K5.7', 'pocket.depth', 12),
    ('K13', 'hole.diameter', 16), ('K13', 'hole.depth', 11),
    ('K14', 'pad.height', 20), ('K14', 'hole.diameter', 16),
    ('K15', 'hole.diameter', 12), ('K15', 'hole.depth', 17),
    ('K15', 'hole.head_diameter', 20), ('K15', 'hole.head_depth', 7),
    ('K16', 'hole.depth', 17), ('K16', 'hole.thread_depth', 12),
    ('K18', 'pad.height', 27), ('K18', 'hole1.diameter', 12),
    ('K18', 'hole1.depth', 16), ('K18', 'hole2.diameter', 14),
    ('K19', 'pad.height', 27), ('K19', 'pocket.diameter', 36),
    ('K19', 'pocket.depth', 16), ('K19', 'hole.diameter', 14),
    ('K20', 'pad.height', 27), ('K20', 'pocket.diameter', 36),
    ('K20', 'pocket.depth', 16), ('K20', 'hole.diameter', 14),
    ('K20', 'hole.offset_x', 50), ('K20', 'hole.offset_y', 20),
)
EXTRA = {'K7': 'pad.height', 'K9': 'pocket.depth',
         'K11': 'pocket.A.radius', 'K12': 'pocket.offset_x'}
HOLES = {'K13': 'Bore_Blind', 'K14': 'Bore_Through', 'K15': 'Bore_Counterbored',
         'K16': 'Bore_Metric', 'K19': 'Bore_Through', 'K20': 'Bore_Through'}


def access(family, key, start, end):
    """Proposed selectors for the native leg. These are not observed CATIA names."""
    owner, *_, field = key.split('.')
    if owner == 'pad':
        feature = 'Pad_Block'
    elif owner == 'pocket':
        feature = 'Pocket_Rect' if family in ('K5.7', 'K9') else 'Pocket_Circle'
    elif family == 'K18':
        feature = {'hole1': 'Bore_Blind', 'hole2': 'Bore_Through'}[owner]
    else:
        feature = HOLES[family]

    if field.startswith('offset_'):
        axis = 'V' if field == 'offset_x' else 'H'
        return dict(kind='axis_distance', feature=feature, axis=axis, from_mm=start, to_mm=end,
                    conditional=True, sketch='Position_Bore' if family == 'K20' else 'Pocket profile')
    if owner == 'pocket' and field in ('diameter', 'radius'):
        scale = 2 if field == 'diameter' else 1
        return dict(kind='sketch_radius', feature=feature, from_mm=start/scale, to_mm=end/scale,
                    conditional=family == 'K11')
    member = 'FirstLimit.Dimension' if owner in ('pad', 'pocket') else {
        'diameter': 'Diameter', 'depth': 'BottomLimit.Dimension',
        'head_diameter': 'HeadDiameter', 'head_depth': 'HeadDepth',
        'thread_depth': 'ThreadDepth'}[field]
    return dict(kind='feature_length', feature=feature, member=member,
                from_mm=start, to_mm=end, conditional=False)


def _fresh(family, d, uid):
    """Direct constructors, bypassing the editor's decoding and parameter dispatch."""
    from tools import k13, k14, k15, k16, k18, k19, k57

    if family == 'K5.13':
        return k513.build(d['pocket.radius'], d['pocket.depth'], uid)[0]
    if family == 'K5.7':
        return k57.build((140, 80, d['pad.height']), (60, 30, d['pocket.depth']), uid)[0]
    if family in ('K13', 'K15', 'K16'):
        module = {'K13': k13, 'K15': k15, 'K16': k16}[family]
        cut = replace(module.BASE, **{k.removeprefix('hole.'): v for k, v in d.items()})
        return module.create(module.STOCK, cut, uid)
    if family == 'K14':
        return k14.create(Block(140, 80, d['pad.height']), k14.Through(-22, 13, d['hole.diameter']), uid)
    block = Block(180, 100, d['pad.height'])
    if family == 'K18':
        blind = k18.Blind(-65, -25, d['hole1.diameter'], d['hole1.depth'])
        return k18.create(block, blind, k18.Through(-30, -25, d['hole2.diameter']), uid)
    need(family in ('K19', 'K20'), 'unknown family')
    plate = k19.Plate(block, d['pocket.diameter']/2, d['pocket.depth'])
    bore = k19.Through(-d.get('hole.offset_x', 55), -d.get('hole.offset_y', 25), d['hole.diameter'])
    return k19.create(plate, bore, uid, positioned=family == 'K20')


def _expected(family, values):
    m = moments144.predict(family, values)
    return dict(shapes=m['shapes'], volume_mm3=round(m['volume_mm3'], 8),
                centroid_mm=[round(v, 9) for v in m['centroid_mm']])


def _case(family, key, target, uid, baseline):
    start = baseline[key]
    other = replace(uid, nonce=uid.nonce+1)
    original = _fresh(family, baseline, uid)
    edited, model = editor._change(original, key, target, uid=other, family=family)
    wanted = {**baseline, key: target}
    need(model.values == wanted and edited == _fresh(family, wanted, other), 'fresh build differs')
    restored, prior = editor._change(edited, key, start, uid=uid, family=family)
    need(restored == original and prior.values == baseline, 'inverse differs')
    return [(original, uid, _expected(family, baseline)), (edited, other, _expected(family, wanted))]


def _extra(family, key, frozen):
    """Reuse the H-127 identities and compare both outputs with the frozen observations."""
    case = package127.CASES[family]
    uid = Identity(1798400000, case.nonce)
    other = replace(uid, nonce=case.nonce+1)
    original = package127.compile_source(family, package127.source(family), uid)
    edited, _ = editor._change(original, key, case.after, family=family, uid=other)
    need(edited == package127.compile_source(family, package127.source(family, True), other),
         'H-127 build differs')
    need(package127.rebuild(family, edited, case.before, uid) == original, 'H-127 inverse differs')
    rows = []
    for role, raw, identity in [('original', original, uid), ('edited', edited, other)]:
        row = frozen[role]
        need(sha256(raw).hexdigest() == row['sha256'], 'H-127 digest changed')
        rows.append((raw, identity, {k: row[k] for k in ('shapes', 'volume_mm3', 'centroid_mm')}))
    return rows


def _lengths(before, after, selector):
    """Serial and stored role in this pair only. A single driver may have dependent copies."""
    a, b = Experiment(before), Experiment(after)
    changed = {}
    for i, row in a.rows.items():
        if row.kind != 'LENGTH' or not a.nodes.get(i):
            continue
        need(b.rows[i].role == row.role and b.rows[i].kind == row.kind, 'length roster changed')
        x, y = a.nodes[i].value, b.nodes[i].value
        if x != y:
            need((x, y) == (selector['from_mm'], selector['to_mm']), 'unexplained length change')
            changed[str(i)] = row.role
    need(changed, 'missing dimension change')
    return changed


def build():
    """Return the manifest, parts and population exceptions without writing any files."""
    baseline = json.loads((ROOT/'state/h128.json').read_text(encoding='utf8'))['baseline_mm']
    previous = json.loads((ROOT/'state/h127.json').read_text(encoding='utf8'))['cases']
    rules = json.loads((ROOT/'state/h098_rules.json').read_text(encoding='utf8'))
    families = {f for f, _, _ in TARGETS}
    need(EXTRA.keys() == previous.keys() == package127.CASES.keys(), 'H-127 roster changed')
    need(len(families) == 9 and len(TARGETS) == 28 and
         {(f, k) for f, k, _ in TARGETS} == {(f, k) for f in families for k in baseline[f]},
         'incomplete editor matrix')
    jobs = list(TARGETS)+[(f, key, package127.CASES[f].after) for f, key in EXTRA.items()]
    cases, files, profiles, identities = {}, {}, {}, set()
    for i, (family, key, target) in enumerate(jobs, 1):
        case = f'E{i:02}'
        start = baseline[family][key]
        if family in EXTRA:
            pair = _extra(family, key, previous[family])
        else:
            # Even K19 and K20 share an identity in the shipped feature kit.
            # Give both legs of every trial distinct document identities.
            uid = Identity(1798588800, 14400+2*i, line_id=k513.LINE_ID if family == 'K5.13' else 4096)
            pair = _case(family, key, target, uid, baseline[family])
        row = dict(family=family, dimension=key, from_mm=start, to_mm=target,
                   access=access(family, key, start, target), source='H-127' if family in EXTRA else 'H-128')
        for role, (raw, identity, expected) in zip(('original', 'edited'), pair, strict=True):
            doc = read_regions(raw)[2].name
            need(doc not in identities, 'document identity reused')
            identities.add(doc)
            name = f'{case}_{role}.CATPart'
            files[name] = raw
            sig = profile98.signature(raw)
            found = profile98.violations(rules, sig)
            checked = sum(profile98.checked(rules, sig).values())
            profiles[name] = dict(checked=checked, violations=len(found), rules=found)
            row[role] = dict(file=name, sha256=sha256(raw).hexdigest(), bytes=len(raw),
                             epoch=identity.epoch, nonce=identity.nonce, line_id=identity.line_id,
                             **expected, profile98_violations=len(found), profile98_checked=checked)
        row['offline_changes'] = saved122.compare(pair[0][0], pair[1][0])['specification']['changed']
        row['length_records'] = _lengths(pair[0][0], pair[1][0], row['access'])
        need(len(row['length_records']) == row['offline_changes'].get('LENGTH: suffix'),
             'different length counts')
        cases[case] = row
    return dict(schema='catre.pairs/1', hypothesis='H-144', catia_tested=False, cases=cases), files, profiles


def prepare(folder):
    """Require the reviewed matrix before publishing any parts. Never replace a folder."""
    folder = Path(folder)
    need(not folder.exists() and not folder.is_symlink(), 'new folder required')
    report, files, profiles = build()
    need(report == json.loads(FROZEN.read_text(encoding='utf8')), 'reviewed manifest differs')
    folder.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        publish(folder/name, data)
    for name, obj in [('population.json', profiles), ('manifest.json', report)]:
        with (folder/name).open('x', encoding='utf8') as out:
            json.dump(obj, out, indent=2, allow_nan=False)
            out.write('\n')
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path, help='new local folder for 32 pairs and their measurements')
    try:
        result = prepare(cli.parse_args().folder)
        print(f"{len(result['cases'])} matched pairs verified against state/h144.json. Offline only.")
    except (OSError, ValueError) as exc:
        cli.error(str(exc))
