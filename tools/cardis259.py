"""Replay the Cardis #86 proposal on frozen CC0 inputs. No CATIA or permanent CAD output."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PIN = '292b56578222c9424d71c3e0d44304d73d962e22'
# Input, catre driver, Cardis owner suffix, old/new mm, optional analytic H-144 row.
CASES = (
    ('ladder/L1_block', 29, 'Pad_Block > FirstLimit > Length', 16, 20, None),
    ('ladder/L2_through', 64, 'Pocket_Circle > FirstLimit > Depth', 16, 11, None),
    ('ladder/L3_blind', 64, 'Pocket_Circle > FirstLimit > Depth', 10, 12, None),
    ('native/K5_13', 76, 'Sketch_Circle > ConstraintDYS.5 > Radius', 15, 18, 'E01'),
    ('features/K13_blind', 68, 'Bore_Blind > HoleLimit.1 > Depth', 9, 11, 'E06'),
    ('features/K14_through', 72, 'Bore_Through > Diameter', 14, 16, 'E08'),
    ('features/K15_counterbore', 78, 'Bore_Counterbored > HoleCounterBoredType.1 > Diameter', 18, 20, 'E11'),
    ('features/K16_thread', 68, 'Bore_Metric > HoleLimit.1 > Depth', 15, 17, 'E13'),
    ('features/K18_two_holes', 109, 'Bore_Through > Diameter', 10, 14, 'E18'),
    ('features/K20_positioned', 117, 'Bore_Through > Position_Bore > ConstraintDYS.10 > Offset', 55, 50, 'E27'),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_cc0(stem):
    path = ROOT / 'examples' / (stem + '.CATPart')
    raw = path.read_bytes()
    lines = Path(str(path) + '.license').read_text(encoding='utf-8').splitlines()
    require('SPDX-License-Identifier: CC0-1.0' in lines and 'SHA-256: ' + sha(raw) in lines, stem)
    return raw


def endpoints(stem, old, new, key):
    if key:
        row = json.loads((ROOT / 'state/h144.json').read_text())['cases'][key]
        family = 'K5.13' if stem == 'native/K5_13' else Path(stem).stem.split('_')[0]
        require((row['family'], row['from_mm'], row['to_mm']) == (family, old, new), key)
        return [{k: row[side][k] for k in ('volume_mm3', 'centroid_mm')} for side in ('original', 'edited')]

    def ladder(mm):
        height, depth = (mm, 0) if stem == 'ladder/L1_block' else (16, mm)
        stock = 140 * 80 * height
        cut = math.pi * 15**2 * depth
        z = (stock * height - cut * depth) / (2 * (stock - cut))
        return dict(volume_mm3=round(stock - cut, 8), centroid_mm=[0, 0, round(z, 9)])

    return [ladder(old), ladder(new)]


def check_number(raw, made, offset, old, new):
    require(raw[offset:offset+8] == struct.pack('<d', old) and old != new, 'wrong original')
    require(made == raw[:offset] + struct.pack('<d', new) + raw[offset+8:], 'wrong field or extra change')
    return [i for i, (a, b) in enumerate(zip(raw, made)) if a != b]


def pending(case, folder):
    from tools import crosscheck165, editor156, pending149

    stem, serial, owner, old, new, key = case
    raw = read_cc0(stem)
    driver, = [p for p in editor156.parameters(raw) if p['serial'] == serial]
    require(driver['editable'] and driver['value'] == old and driver['role'] == owner.split(' > ')[-1], stem)
    part = pending149.Part(raw)
    offset = part.spec_at + part.header(serial).value_at
    marked = editor156.edit(raw, serial, new)
    source = crosscheck165.Source(raw)
    report = source.check(marked, serial, new)
    number = raw[:offset] + struct.pack('<d', new) + raw[offset+8:]
    try:
        source.check(number, serial, new)
    except ValueError as exc:
        require(str(exc) in ('identifier reused', 'unexpected byte or missing change'), str(exc))
        rejection = str(exc)
    else:
        raise ValueError('number-only copy accepted as pending')
    if stem == 'native/K5_13':
        require(marked == read_cc0('ablate/A6_pending'), 'A6 mismatch')
        require(number == read_cc0('ablate/A7_number_only'), 'A7 mismatch')
    (folder / Path(stem).name).write_bytes(marked)
    before, after = endpoints(stem, old, new, key)
    return dict(input=stem + '.CATPart', sha256=sha(raw), serial=serial, owner=owner, offset=offset,
                old_mm=old, new_mm=new, before=before, target=after, pending_sha256=sha(marked),
                flags=report['flags'], markers=report['markers'], number_as_pending=rejection,
                pending_extra_bytes=sum(a != b for a, b in zip(marked, number, strict=True)))


def replay(row, folder):
    # Runs only in the isolated process with the optional upstream checkout.
    from catpart import patch
    from catpart.diff import diff_versions

    stem = row['input'].removesuffix('.CATPart')
    raw, marked = read_cc0(stem), (folder / Path(stem).name).read_bytes()
    old, new, owner = row['old_mm'], row['new_mm'], row['owner']
    slots = [s for s in patch.list_editable_slots(raw, typed=True) if s.kind == patch.KIND_TYPED_REAL]
    slot, = [s for s in slots if s.name.endswith(' > ' + owner)]
    require(slot.current_value == old, stem)

    def edit(data, field, value):
        return patch.apply_patches(data, [patch.PatchEdit(field.slot_id, value)]).data

    number = edit(raw, slot, new)
    row['slot'] = slot.slot_id
    row['number_sha256'] = sha(number)
    row['changed_offsets'] = check_number(raw, number, row['offset'], old, new)
    require(edit(number, slot, old) == raw, 'reverse mismatch')
    if stem == 'features/K18_two_holes':
        sibling, = [s for s in slots if s.name.endswith(' > Bore_Blind > Diameter')]
        require(sibling.current_value == old, 'unequal sibling')
        wrong = edit(raw, sibling, new)
        check_number(raw, wrong, 15537, old, new)
        try:
            check_number(raw, wrong, row['offset'], old, new)
        except ValueError:
            row['rejected_sibling'] = sibling.slot_id
        else:
            raise ValueError('wrong hole accepted')

    a, b = [diff_versions(raw, data).to_dict() for data in (number, marked)]
    for diff in (a, b):
        change, = diff['typed_values']['changed']
        require((change['old'], change['new']) == (old, new), stem)
        require((change['path'] + ' > ' + change['name']).endswith(' > ' + owner), stem)
        geometry = diff['geometry']
        require(geometry['status'] == 'ok' and geometry['mesh_a'] == geometry['mesh_b'], stem)
    row['parameters_changed'] = [len(d['parameters']['changed']) for d in (a, b)]
    row['different_sections'] = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
    return row


def run(cardis):
    cardis = cardis.resolve()

    def git(*args):
        return subprocess.check_output(['git', '-C', str(cardis), *args], text=True).strip()

    require(git('rev-parse', 'HEAD') == PIN, 'wrong Cardis revision')
    require(not git('status', '--porcelain', '--', 'src/catpart'), 'modified Cardis source')
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        rows = [pending(case, folder) for case in CASES]
        require(len({r['sha256'] for r in rows}) == 10, 'duplicate input')
        result = subprocess.run([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
                                 '--reader', str(cardis / 'src')], cwd=folder, input=json.dumps(rows),
                                text=True, stdout=subprocess.PIPE, check=True)
    return dict(cardis=PIN, native_runs=0, cases=json.loads(result.stdout))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--cardis', type=Path, help='clean Cardis checkout at ' + PIN)
    mode.add_argument('--reader', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.reader:
        sys.path.insert(0, str(args.reader))
        import catpart
        require(Path(catpart.__file__).resolve().is_relative_to(args.reader), 'wrong reader')
        print(json.dumps([replay(row, Path.cwd()) for row in json.load(sys.stdin)]))
    else:
        print(json.dumps(run(args.cardis), indent=2))
