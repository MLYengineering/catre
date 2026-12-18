"""Attended CATIA V5 experiment. Never starts or shuts down CATIA. See docs/ORACLE.md."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / 'examples/native/K5_9.CATPart'
# Identify the sole authorized generated input, independent of geometry checks.
SOURCE_SHA = 'f70f6445ece83f8a276eedbabcd95ba637c0aff8323cde16ff184d4f5a99fee9'
REPORT = 'k59.catre-report.json'
SAVED = 'edited.CATPart'
BASE = 140 * 80 * 16


class Stop(Exception):
    """Fixed diagnostic codes only. Never copy COM exception text to reports."""


def require(ok, code):
    if not ok:
        raise Stop(code)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(x):
    require(type(x) in (float, int) and math.isfinite(x), 'nonfinite_or_missing')
    return float(x)


def near(x, y, tol=0.001):
    return abs(number(x) - y) <= tol


def expected(radius):
    cut = math.pi * radius ** 2 * 10
    volume = BASE - cut
    return volume, (BASE * 8 - cut * 5) / volume


def validate(m, r, scale=None):
    """CATIA length readings in mm and SPA volume in m³. Reject unit ambiguity."""
    require(m['constraint_count'] == 1, 'radius_missing_or_ambiguous')
    require(m['mode'] == 0, 'not_driving')
    require(m['constraint_status'] == 0, 'constraint_unsatisfied')
    require(m['up_to_date'] is True, 'not_updated')
    if scale is None:
        scale = next((s for s in (1, 2) if near(m['dimension_mm'], s * r)), None)
    require(scale in (1, 2) and near(m['dimension_mm'], scale * r), 'dimension_mismatch')
    require(near(m['radius_mm'], r), 'circle_mismatch')
    require(len(m['center_mm']) == 2 and all(near(v, 0) for v in m['center_mm']), 'off_center')
    require(near(m['depth_mm'], 10), 'depth_changed')
    volume, z = expected(r)
    require(near(m['volume_mm3'], volume, 0.1), 'volume_mismatch')
    x0, y0, z0 = m['cog_mm']
    require(near(z0, z, 0.01), 'wrong_side_or_depth')
    # Infer missing material centroid for this one centered rectangular stock only.
    ratio = m['volume_mm3'] / (BASE - m['volume_mm3'])
    require(all(near(v * ratio, 0, 0.01) for v in (x0, y0)), 'solid_off_center')
    return scale


def unique(items, code):
    require(len(items) == 1, code)
    return items[0]


def members(collection):
    return [collection.item(i) for i in range(1, collection.count + 1)]


class Catia:
    """pycatia 0.11.1 wrappers, attached only to an already-running instance."""
    def __init__(self):
        from win32com.client import GetActiveObject
        from pycatia.in_interfaces.application import Application
        self.app = Application(GetActiveObject('CATIA.Application'))
        self.docs = self.app.documents
        self.doc = None
        self.empty()

    def empty(self):
        require(self.docs.count == 0, 'session_not_empty')

    def system(self):
        cfg = self.app.system_configuration
        return dict(version=int(cfg.version), release=int(cfg.release), service_pack=int(cfg.service_pack))

    def open(self, path):
        from pycatia.mec_mod_interfaces.part_document import PartDocument
        self.empty()
        self.doc = PartDocument(self.docs.com_object.Open(str(path)))
        self.path = path
        self.guard()

    def guard(self):
        require(self.docs.count == 1 and Path(self.doc.full_name).samefile(self.path),
                'unexpected_document')

    def update(self):
        self.guard()
        self.doc.part.update()

    def feature(self):
        from pycatia.part_interfaces.pocket import Pocket
        self.guard()
        shapes = members(self.doc.part.main_body.shapes)
        kinds = [self.app.vba_type_name(item) for item in shapes]
        require(kinds == ['Pad', 'Pocket'], 'unexpected_feature_sequence')
        pocket = Pocket(shapes[1].com_object)
        sketch = pocket.sketch
        drivers = [c for c in members(sketch.constraints) if int(c.type) == 14]
        return pocket, sketch, unique(drivers, 'radius_missing_or_ambiguous')

    def measure(self):
        from pycatia.sketcher_interfaces.circle_2D import Circle2D
        from pycatia.space_analyses_interfaces.spa_workbench import SPAWorkbench
        pocket, sketch, c = self.feature()
        elements = members(sketch.geometric_elements)
        circles = [e for e in elements if self.app.vba_type_name(e) == 'Circle2D']
        circle = Circle2D(unique(circles, 'circle_missing_or_ambiguous').com_object)
        part = self.doc.part
        spa = SPAWorkbench(self.doc.get_workbench('SPAWorkbench').com_object)
        solid = spa.get_measurable(part.create_reference_from_object(part.main_body))
        return dict(constraint_count=1, mode=int(c.mode), constraint_status=int(c.status),
                    dimension_mm=number(c.dimension.value), radius_mm=number(circle.radius),
                    center_mm=[number(x) for x in circle.get_center()[:2]],
                    depth_mm=number(pocket.first_limit.dimension.value),
                    up_to_date=bool(part.is_up_to_date(pocket)),
                    volume_mm3=number(solid.volume) * 1e9,
                    cog_mm=[number(x) for x in solid.get_cog()])

    def edit(self, scale):
        _, _, c = self.feature()
        require(c.mode == 0 and c.status == 0 and near(c.dimension.value, scale * 15),
                'driver_changed_before_edit')
        c.dimension.value = float(18 * scale)

    def save(self, path):
        self.guard()
        require(not path.exists(), 'destination_exists')
        self.doc.com_object.SaveAs(str(path))
        self.path = path
        self.guard()
        require(path.is_file() and self.doc.saved, 'save_not_confirmed')

    def close(self):
        self.guard()
        self.doc.close()
        self.doc = None
        self.empty()


def write_report(folder, report):
    pending = folder / 'pending.json'
    pending.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf8')
    pending.replace(folder / REPORT)


def run(folder, connect=Catia, recheck=None):
    out = dict(schema='catre.k59/1', case='K5_9', source_sha256=SOURCE_SHA,
               result='incomplete', stage='input', measurements={},
               run='separate_recheck' if recheck else 'edit_and_reopen')

    def at(stage):
        out['stage'] = stage
        write_report(folder, out)

    def snapshot(key, radius, factor=None):
        at(key + '_update')
        cad.update()
        at(key + '_measure')
        data = cad.measure()
        out['measurements'][key] = data
        at(key + '_validate')
        return validate(data, radius, factor)

    try:
        require(digest(REFERENCE) == SOURCE_SHA, 'unexpected_original')
        if recheck:
            prior = json.loads((recheck / REPORT).read_text(encoding='utf8'))
            require(prior['result'] == 'same_session_pass' and prior['source_sha256'] == SOURCE_SHA,
                    'missing_prior_pass')
            raw = (recheck / SAVED).read_bytes()
            require(hashlib.sha256(raw).hexdigest() == prior['saved_sha256'], 'saved_hash_mismatch')
            scale = prior['scale']
            require(type(scale) is int and scale in (1, 2), 'bad_prior_scale')
            out['saved_sha256'] = prior['saved_sha256']
        else:
            raw = REFERENCE.read_bytes()
            require(hashlib.sha256(raw).hexdigest() == SOURCE_SHA, 'unexpected_original')
        trial = folder / 'trial.CATPart'
        with trial.open('xb') as f:
            f.write(raw)
        at('attach_empty_session')
        cad = connect()
        at('system_info')
        out['catia'] = cad.system()
        at('open')
        cad.open(trial)
        if recheck:
            snapshot('recheck', 18, scale)
        else:
            scale = snapshot('baseline', 15)
            out['scale'] = scale
            at('edit_existing_dimension')
            cad.edit(scale)
            snapshot('edited', 18, scale)
            target = folder / SAVED
            at('save_as')
            cad.save(target)
            at('close_saved')
            cad.close()
            out['saved_sha256'] = digest(target)
            require(out['saved_sha256'] != SOURCE_SHA, 'unchanged_file')
            at('reopen')
            cad.open(target)
            snapshot('reopened', 18, scale)
        at('close_checked')
        cad.close()
        require(digest(REFERENCE) == SOURCE_SHA and trial.read_bytes() == raw, 'input_changed')
        out.update(stage='complete', result='recheck_pass' if recheck else 'same_session_pass')
    except Stop as exc:
        out.update(result='stopped', reason=str(exc))
    except Exception as exc:
        out.update(result='inconclusive', reason='operation_failed')
        if isinstance(getattr(exc, 'hresult', None), int):
            out['hresult'] = hex(exc.hresult & 0xffffffff)
    write_report(folder, out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--isolated', action='store_true', required=True,
                        help='Confirm an authorized empty CATIA test session outside production')
    parser.add_argument('--recheck', type=Path, help='Your own earlier run folder after restarting CATIA')
    parser.add_argument('--timeout', type=int, default=180)
    args = parser.parse_args()
    if sys.platform != 'win32' or not 30 <= args.timeout <= 900:
        parser.error('Requires Windows and a timeout of 30 to 900 seconds.')
    base = ROOT / 'catia-runs'
    base.mkdir(exist_ok=True)
    prior = args.recheck.resolve() if args.recheck else None
    if prior and (prior.parent != base.resolve() or not prior.is_dir()):
        parser.error('Recheck only your own unmodified run under catia-runs.')
    folder = Path(tempfile.mkdtemp(dir=base, prefix='k59-')).resolve()
    print('Local run:', folder, flush=True)
    # A blocked COM call must not hang the supervisor. Never terminate CATIA.
    worker = ('from pathlib import Path; import sys; from tools.catia_k59 import run; '
              'run(Path(sys.argv[1]), recheck=Path(sys.argv[2]) if sys.argv[2] else None)')
    write_report(folder, dict(schema='catre.k59/1', stage='start', result='incomplete'))
    try:
        proc = subprocess.run([sys.executable, '-c', worker, str(folder), str(prior or '')],
                              timeout=args.timeout, cwd=ROOT)
        reason = 'worker_aborted' if proc.returncode else None
    except subprocess.TimeoutExpired:
        reason = 'timeout'
    report = json.loads((folder / REPORT).read_text(encoding='utf8'))
    if reason:
        report.update(result='inconclusive', reason=reason)
        write_report(folder, report)
    print(report['result'], report['stage'], report.get('reason', ''))
    if report['result'] not in ('same_session_pass', 'recheck_pass'):
        print('Stop. Inspect CATIA manually. Discard unsaved test changes. Do not retry a hang.')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
