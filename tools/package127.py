"""H-127. Rebuild one dimension from a generated R21 part, or prepare four offline pairs."""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import dist, pi, prod
from pathlib import Path
import secrets
from struct import error as StructError, unpack
import time

from catre import advanced, mounting
from catre.check_document import read_regions
from catre.design import Design
from catre.mounting_io import MAX_BYTES, load, publish
from catre.pocket import Boss
from catre.product import Identity
from catre.scope import need
from tools import k11, k12

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Case:
    source: str
    dimension: str
    before: float
    after: float
    nonce: int


CASES = {
    'K7': Case('graph/K7.json', 'First Pad length', 16, 22, 12700),
    'K9': Case('mounting/K9.json', 'Rectangular Pocket depth', 14, 11, 12702),
    'K11': Case('mounting/K10.json', 'First circular Pocket radius', 5, 4, 12704),
    'K12': Case('mounting/K12.json', 'Circle distance to vertical axis', 78, 63, 12706),
}


def rebuild(key, raw, mm, uid):
    """Use only the bytes and the selected edit. Never infer a roof rule from a depth."""
    need(key in CASES and type(mm) in (float, int)
         and .01 <= mm <= 100000, 'invalid case or length')
    need(isinstance(raw, bytes) and 0 < len(raw) <= MAX_BYTES, 'expected a small generated part')
    try:
        regions = read_regions(raw)
        host, nonce, epoch, slot = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
        need((host, slot) == (0x56c00008, 0x3b), 'unsupported document family')
        original = Identity(epoch, nonce)
        need(original.uid(slot) != uid.uid(slot), 'new document identity required')
        if key == 'K7':
            model = advanced.verify(raw)['model']
            need(isinstance(model, Boss) and advanced.create(model, original) == raw,
                 'canonical two-Pad document required')
            need(mm != model.base.height, 'unchanged Pad length')
            changed = replace(model, base=replace(model.base, height=mm))
            result = advanced.create(changed, uid)
            need(advanced.verify(result)['model'] == changed, 'second Pad did not follow its support')
            return result

        design, info = mounting.inspect(raw)
        base, recess, *cuts = design.operations
        if key == 'K9':
            need('radius_dimensions' not in info and len(cuts) == 2 and
                 all(c.length == base.length for c in cuts), 'K9 through pair required')
            need(mm != recess.length, 'unchanged recess depth')
            plan = Design(design.sketches.values(), [base, replace(recess, length=mm), *cuts])
            return mounting.compile_design(plan, uid)[0]
        if key == 'K11':
            need(len(info.get('radius_dimensions', [])) == 6 and 'positions' not in info,
                 'K11 radius chain required')
            return k11.rebuild(raw, uid, 'A', radius=mm)[0]

        need(len(info.get('positions', [])) == 1, 'K12 single positioned cut required')
        axis, = [a for a in info['positions'][0]['axes']
                 if a['reference_kind'] == '2DAxis_VDirection']
        return k12.drive(raw, uid, axis['constraint'], mm)[0]
    except (StructError, KeyError, IndexError, TypeError, AttributeError,
            ArithmeticError, RecursionError, AssertionError) as exc:
        raise ValueError('unsupported generated document') from exc


def source(key, edited=False):
    """The source path uses a roof, a signed coordinate and the separate K7_22 graph."""
    path = ROOT/'examples'/CASES[key].source
    if key == 'K7':
        if edited:
            path = path.with_name('K7_22.json')
        return Design.from_dict(json.loads(path.read_text(encoding='utf8')))
    doc = json.loads(path.read_text(encoding='utf8'))
    if edited:
        if key == 'K9':
            doc['operations'][1]['roof_mm'] = 13
        elif key == 'K11':
            doc['sketches'][2]['dimensions'] = [4]
        else:
            doc['sketches'][2]['x'] = -63
    return mounting.parse_design(json.dumps(doc))


def compile_source(key, design, uid):
    if key == 'K7':
        return design.compile(uid)[0]
    return mounting.compile_design(design, uid, radial_chain=key == 'K11', positioned=key == 'K12')[0]


def moments(design):
    """Analytic volume and signed centroid after each disjoint cut or top-mounted Pad."""
    total = 0.
    first = [0., 0., 0.]
    for op in design.operations:
        sk = design.sketches[op.sketch]
        area = prod(sk.dimensions) if sk.shape == 'rectangle' else pi*sk.dimensions[0]**2
        volume = area*op.length*(1 if op.kind == 'Pad' else -1)
        bottom = design.operations[0].length if sk.support == 'base.top' else 0
        total += volume
        for i, value in enumerate((sk.x, sk.y, bottom + op.length/2)):
            first[i] += volume*value
        yield total, [v/total for v in first]


def measure(raw, design, solid, mesh):
    stages = list(moments(design))
    volume, center = stages[-1]
    result = dict(sha256=sha256(raw).hexdigest(), bytes=len(raw), shapes=len(stages),
                  volume_mm3=round(volume, 8), centroid_mm=[round(v, 9) for v in center])
    if solid:
        from tools.audit47 import delta
        from tools.audit48 import recorded
        for i, (shape, (v, xyz)) in enumerate(zip(recorded(raw), stages, strict=True), 1):
            ops = design.operations[:i]
            reference = Design([design.sketches[o.sketch] for o in ops], ops).reference()
            need(abs(shape.Volume()-v) <= 1e-6 and dist(shape.Center().toTuple(), xyz) <= 1e-6,
                 f'CGM tool mismatch at operation {i}')
            need(delta(shape, reference) <= 1e-6, f'solid difference at operation {i}')
        result['cgm_stages_checked'] = len(stages)
    if mesh:
        from tools.audit_display import mesh_readback
        surface = mesh_readback(raw)
        if design.operations[1].kind == 'Pad':
            expected = volume
            bounds = surface['bounds']
            need(bounds['min'][2] == 0 and
                 bounds['max'][2] == sum(o.length for o in design.operations), 'display height')
        else:
            from tools.audit50 import external
            expected = external(raw, design)['polygon_target_mm3']
        need(not surface['warnings'] and abs(surface['volume_mm3']-expected) < .1, 'display mismatch')
        result['display'] = dict(triangles=surface['triangles'], volume_mm3=round(surface['volume_mm3'], 5))
    return result


def prepare(folder, *, solid=False, mesh=False):
    """Only inputs belong in a future test. Keep rebuilt targets out of the input directory."""
    need(not folder.exists(), 'new folder required')
    rows, files = {}, {}
    for key, case in CASES.items():
        uid = Identity(1798400000, case.nonce)
        target = replace(uid, nonce=case.nonce+1)
        design = source(key)
        raw = compile_source(key, design, uid)
        edited = rebuild(key, raw, case.after, target)
        goal = source(key, edited=True)
        need(edited == compile_source(key, goal, target), f'{key} differs from fresh build')
        need(rebuild(key, edited, case.before, uid) == raw, f'{key} reverse edit differs from input')
        rows[key] = dict(dimension=case.dimension, from_mm=case.before, to_mm=case.after,
                         original=measure(raw, design, solid, mesh), edited=measure(edited, goal, solid, mesh),
                         matches_fresh_build=True, restores_original=True)
        files[f'inputs/{key}.CATPart'] = raw
        files[f'offline/{key}_edited.CATPart'] = edited

    report = dict(hypothesis='H-127', catia_tested=False, cases=rows)
    folder.mkdir(parents=True, exist_ok=False)
    for name in ('inputs', 'offline'):
        (folder/name).mkdir()
    for path, data in files.items():
        publish(folder/path, data)
    with (folder/'manifest.json').open('x', encoding='utf8') as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write('\n')
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='command', required=True)
    kit = modes.add_parser('prepare', help='build the four controls and their offline targets')
    kit.add_argument('folder', type=Path)
    kit.add_argument('--solid', action='store_true', help='also reconstruct all CGM stages with CadQuery')
    kit.add_argument('--mesh', action='store_true', help='also check the display with catpart-parser')
    edit = modes.add_parser('edit', help='rebuild a supported synthetic file from its stored dimensions')
    edit.add_argument('case', choices=CASES, help=', '.join(f'{k} = {v.dimension}' for k, v in CASES.items()))
    edit.add_argument('input', type=Path)
    edit.add_argument('output', type=Path)
    edit.add_argument('--mm', required=True, type=float)
    args = cli.parse_args()
    try:
        if args.command == 'prepare':
            report = prepare(args.folder, solid=args.solid, mesh=args.mesh)
        else:
            need(not args.input.is_symlink(), 'use a regular input')
            uid = Identity(int(time.time()), 4096+secrets.randbelow(61440))
            raw = rebuild(args.case, load(args.input), args.mm, uid)
            publish(args.output, raw)
            report = dict(dimension=CASES[args.case].dimension, mm=args.mm,
                          sha256=sha256(raw).hexdigest(), catia_tested=False)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError, ImportError) as exc:
        cli.error(str(exc))


if __name__ == '__main__':
    main()
