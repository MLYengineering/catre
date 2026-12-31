"""H-178-step. Aggregate an opt-in directory of development inputs. Never ship model files."""
from collections import Counter
import json
from math import pi
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from catre import editor, generator, step_export, step_frame, step_import
from catre.scope import need


def change(report):
    """Grow one diameter by 1 mm or add 1 mm of stock. Predict the signed volume change."""
    dims, values = report['design_mm'], report['editable_mm']
    if dims['hole']:
        key = 'hole1.diameter' if 'second' in dims else 'hole.diameter'
        hole = dims['hole']
        depth = hole[3] if len(hole) == 4 else dims['height']
        if report.get('floor_slot') is not None and 'second' not in dims:
            depth -= dims['pocket'][2]
    elif dims['pocket'] and len(dims['pocket']) == 2:
        key, depth = 'pocket.diameter', dims['pocket'][1]
    else:
        return 'pad.height', values['pad.height']+1, dims['width']*dims['length']
    old = values[key]
    return key, old+1, -pi*(2*old+1)*depth/4


def _reason(exc):
    # Fixed categories only. No raw parser diagnostics, paths or model identifiers.
    return {
        'STEP model or transfer check failed': 'invalid_transfer',
        'expected one transferable STEP root': 'multiple_or_missing_roots',
        'expected one solid without other shapes': 'extra_shapes',
        'expected one valid solid': 'invalid_or_non_solid',
        'nonparallel cylinder axes': 'multiple_axes',
        'unsupported STEP surface': 'other_surfaces',
        'expected three perpendicular stock directions': 'oblique_planes',
        'no supported plate in any rigid frame': 'unsupported_layout',
    }.get(str(exc), 'other')


def audit(path, *, cadmpeg=None):
    """One local file, one fresh directory. Acceptance requires a complete edited round trip."""
    path = Path(path)
    stage = 'input'
    try:
        need(path.is_file() and not path.is_symlink(), 'expected a regular file')
        with TemporaryDirectory() as folder:
            root = Path(folder)
            if path.suffix.lower() == '.catpart':
                stage = 'catpart_to_step'
                source = root/'start.step'
                step_export.convert(path, source)
            else:
                source = path
            stage = 'import'
            base, edited = root/'base.CATPart', root/'edit.CATPart'
            before = step_import.convert(source, base, normalize=True)
            stage = 'restore'
            restored = step_export.convert(base, root/'restored.step', place_like=source)['step']
            need(restored['placement_reference_checked'], 'missing source comparison')
            stage = 'edit'
            key, value, delta = change(before)
            editor.edit_file(base, key, value, edited)
            model, after = generator.inspect(edited.read_bytes())
            tol = before['step']['volume_tolerance_mm3']
            predicted = before['step']['volume_mm3']+delta
            need(abs(after['solid']['volume_mm3']-predicted) <= tol, 'unexpected edit volume')
            stage = 'edited_step'
            final = root/'edit.step'
            export = step_export.convert(edited, final, place_like=source)
            # Use the placement recovered before the edit. Refitting a new
            # frame could hide a shifted part or change thickness on a cube.
            from OCP.gp import gp_Trsf
            pose = gp_Trsf()
            pose.SetValues(*(v for row in before['step']['local_to_source_mm'] for v in row))
            local = step_frame.transform(step_import.read_solid(final), pose.Inverted())
            _, check = step_import.recognize(local)
            target = step_import._rebuild(model)
            residual = step_import._residual(local, target)+step_import._residual(target, local)
            need(residual <= tol and abs(check['volume_mm3']-predicted) <= tol, 'unexpected final STEP geometry')
            reports = before['structure'], export['structure']
            independent = Counter()
            if cadmpeg and model.positioned and not model.recess and not model.has_blind:
                from tools.axis178 import compare
                stage = 'outside_reader'
                for part in (base, edited):
                    independent.update(compare(cadmpeg, part.read_bytes()))
                    independent['files'] += 1
            return dict(status='complete', operations=before['operations'], normalized=before['step']['normalized'],
                        max_difference_mm3=max(restored['source_round_trip_mm3'], residual, check['symmetric_difference_mm3'],
                                               before['step']['symmetric_difference_mm3']),
                        driver=key, volume_before_mm3=before['step']['volume_mm3'],
                        volume_expected_mm3=predicted, volume_after_mm3=check['volume_mm3'],
                        rows=sum(r['rows_checked'] for r in reports),
                        references=sum(r['h176_references_checked'] for r in reports),
                        cadmpeg=dict(independent),
                        observations=sum(r['h176_observations'] for r in reports),
                        affected=sum(r['h176_distinct_rows'] for r in reports))
    except (ValueError, OSError) as exc:
        return dict(status=stage, reason=_reason(exc))


def _worker(path, cadmpeg=None):
    # A broken OCCT transfer must not abort the rest of the survey.
    with TemporaryDirectory() as folder:
        result = Path(folder)/'result.json'
        try:
            command = [sys.executable, '-m', 'tools.exchange178', '--one', str(path), str(result)]
            if cadmpeg:
                command.extend(['--cadmpeg', str(cadmpeg)])
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
            return json.loads(result.read_text())
        except subprocess.TimeoutExpired:
            return dict(status='timeout', reason='timeout')
        except (subprocess.CalledProcessError, ValueError, OSError):
            return dict(status='worker', reason='error')


def summarize(rows):
    passed = [r for r in rows if r['status'] == 'complete']
    failed = Counter(r['status']+'/'+r['reason'] for r in rows if r['status'] != 'complete')
    return dict(inputs=len(rows), complete=len(passed), refused=dict(sorted(failed.items())),
                layouts=dict(Counter(' '.join(r['operations']) for r in passed)),
                edits=dict(Counter(r['driver'] for r in passed)),
                normalized=sum(r['normalized'] for r in passed),
                checked_rows=sum(r['rows'] for r in passed),
                h176_references_checked=sum(r['references'] for r in passed),
                cadmpeg=dict(sum((Counter(r['cadmpeg']) for r in passed), Counter())),
                h176_observations=sum(r['observations'] for r in passed),
                h176_affected_rows=sum(r['affected'] for r in passed),
                max_difference_mm3=max((r['max_difference_mm3'] for r in passed), default=None),
                max_volume_error_mm3=max((abs(r['volume_after_mm3']-r['volume_expected_mm3'])
                                          for r in passed), default=None),
                native_edit_verified=False)


def survey(folder, *, cadmpeg=None):
    files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in ('.step', '.stp', '.catpart'))
    return summarize([_worker(path, cadmpeg) for path in files])


if __name__ == '__main__':
    import argparse
    from OCP import __version__  # ensure an available kernel before running workers
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--one', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--cadmpeg', help='also check through-Hole plates with this cadmpeg 1fed334 executable')
    args = parser.parse_args()
    if args.one:
        with args.folder.open('x') as out:
            json.dump(audit(args.one, cadmpeg=args.cadmpeg), out, allow_nan=False)
    else:
        print(json.dumps(dict(kernel=__version__, **survey(args.folder, cadmpeg=args.cadmpeg)),
                         indent=2, allow_nan=False))
