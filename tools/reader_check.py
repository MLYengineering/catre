"""Offline cadmpeg + Open Cascade single-solid screen. No writer dependencies.
Run with python reader_check.py FILE.CATPart [FILE.CATPart ...].
"""
import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run(cmd, timeout=90):
    return subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)


def checked(path, exe):
    proc = run([exe, 'check', '--limits', 'service', '--json', str(path)])
    if not proc.stdout:
        raise ValueError(f'cadmpeg check exit {proc.returncode}, no JSON')
    data = json.loads(proc.stdout)
    dec = data.get('decode_report') or {}
    report = data.get('check_report') or {}
    counts = report.get('entity_counts') or {}
    primary = dec.get('identity', {}).get('dialects', {}).get('primary', {})
    losses = []
    for item in dec.get('losses', []):
        code = item.get('code', {})
        detail = code.get('value') if isinstance(code, dict) else code
        losses.append([item.get('severity'), detail.get('code') if isinstance(detail, dict) else str(code)])
    keys = ('bodies', 'faces', 'edges', 'vertices', 'surfaces_unknown_geometry',
            'design.features', 'design.sketches', 'design.sketch_entities',
            'design.sketch_constraints', 'design.parameters')
    return dict(generator=data.get('generator'), dialect=primary.get('dialect'),
                check_exit=proc.returncode, status=data.get('status'),
                transferred=dec.get('transfer', {}).get('geometry_transferred'),
                findings=len(report['findings']) if 'findings' in report else None,
                counts={k: counts.get(k) for k in keys}, losses=losses)


def eligible(info):
    c = info['counts']
    return (info['check_exit'] == 0 and info['status'] == 'ok' and info['findings'] == 0
            and (info['dialect'] or '').startswith('catia:') and info['transferred'] is True
            and c['bodies'] == 1 and (c['faces'] or 0) > 0 and c['surfaces_unknown_geometry'] == 0)


def inspect_step(path):
    import cadquery as cq
    shapes = cq.importers.importStep(str(path)).vals()
    solids = [s for q in shapes for s in q.Solids()]
    out = dict(cadquery=cq.__version__, solids=len(solids), valid=False)
    if len(solids) != 1:
        return out, None
    s = solids[0]
    vol, area = s.Volume(), s.Area()
    if not (all(q.isValid() for q in shapes) and s.isValid() and len(s.Shells()) > 0
            and all(shell.Closed() for shell in s.Shells()) and 0 < vol < math.inf and 0 < area < math.inf):
        return out, None
    out.update(valid=True, volume_mm3=round(vol, 6), area_mm2=round(area, 6),
               centroid_mm=[round(x, 6) for x in s.Center().toTuple()], faces=len(s.Faces()))
    return out, s


def reference_check(solid, path):
    info, other = inspect_step(path)
    if other is None:
        raise ValueError('Reference is not one valid solid')
    pieces = [solid.cut(other), other.cut(solid)]
    if not all(p.isValid() for p in pieces):
        raise ValueError('Invalid Boolean result')
    delta = sum(abs(s.Volume()) for part in pieces for s in part.Solids())
    if not math.isfinite(delta):
        raise ValueError('Non-finite volume difference')
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                volume_mm3=info['volume_mm3'], symmetric_difference_mm3=round(delta, 8),
                match=delta < 1e-6 and abs(solid.Volume()-other.Volume()) < 1e-6)


def screen(path, exe, extra=None, reference=None):
    row = dict(file=path.name, geometry='unverified', catia_edit='untested')
    try:
        if path.suffix.lower() != '.catpart':
            raise ValueError('Expected CATPart')
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / 'input.CATPart'
            step = Path(folder) / 'body.step'
            raw = path.read_bytes()
            row['sha256'] = hashlib.sha256(raw).hexdigest()
            copy.write_bytes(raw)
            info = row['cadmpeg'] = checked(copy, exe)
            conv = run([exe, 'convert', '--limits', 'service', str(copy), '-o', str(step)])
            row['convert_exit'] = conv.returncode
            solid = None
            if conv.returncode == 0 and step.is_file():
                row['step_sha256'] = hashlib.sha256(step.read_bytes()).hexdigest()
                row['occt'], solid = inspect_step(step)
                if solid is not None and eligible(info) and info['counts']['faces'] == row['occt']['faces']:
                    row['geometry'] = 'one_valid_step_solid'
            if reference is not None:
                row['reference'] = (reference_check(solid, reference) if solid is not None
                                    else dict(match=None))
            if extra:
                row['local'] = extra(raw, solid)
    except Exception as exc:
        row['error'] = type(exc).__name__ + ' ' + str(exc)[:240]
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parts', type=Path, nargs='+')
    parser.add_argument('--cadmpeg', default='cadmpeg')
    parser.add_argument('--reference-dir', type=Path, help='Require same-stem .step files in this folder')
    parser.add_argument('--local-r21', action='store_true', help='Additional checks from the catre research checkout')
    args = parser.parse_args()
    exe = shutil.which(args.cadmpeg)
    if not exe:
        parser.error('cadmpeg missing. Set --cadmpeg to the installed executable.')
    local = None
    if args.local_r21:
        from reader_lab import local
    rows = [screen(p, exe, local, args.reference_dir / (p.stem + '.step') if args.reference_dir else None)
            for p in args.parts]
    print(json.dumps(rows, indent=2, allow_nan=False))
    if any('error' in r for r in rows):
        return 2
    return int(any(r['geometry'] != 'one_valid_step_solid'
                   or ('reference' in r and r['reference']['match'] is not True)
                   or r.get('local', {}).get('flags') for r in rows))


if __name__ == '__main__':
    sys.exit(main())
