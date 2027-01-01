"""Survey bounded CGM charts in the H-156 development cohort, locally."""
import argparse
from collections import Counter
import json
from math import isfinite, pi
from pathlib import Path
from struct import unpack

from catre.cgm_check import counted, decode_targets, objects
from tools import audit165, profile98

TOL = 1e-8


def charts(book):
    """Count records, including intermediate results. Do not infer their design intent."""
    counts = Counter()
    supports = set()
    for tag, (kind, body) in book.items():
        if kind == 0x5f and body and body[0] >= 128:
            refs, _ = counted(tag, body)
            if refs:
                supports.add(refs[0])
    for tag, (kind, body) in book.items():
        if kind == 0x19:
            try:
                (plane,), tail = decode_targets(tag, body, 1)
            except ValueError:
                continue
            if len(tail) != 49 or plane not in book or book[plane][0] != 0x27:
                continue
            _, _, r, lo, hi, flag, trailer = unpack('<5dBd', tail)
            if flag != 1:
                continue
        elif kind == 0x28 and len(body) == 90:
            _, _, _, _, _, _, r, lo, hi, a, b, flag, trailer = unpack('<3dB7dBd', body)
        else:
            continue
        if not (r > 0 and lo < hi and all(map(isfinite, (r, lo, hi, trailer)))):
            continue
        angle = (hi-lo)/r
        error = trailer-((lo+hi)/2-pi*r)
        if kind == 0x19 and abs(angle-pi) < TOL:
            counts['planar_half'] += 1
            if abs(error) < TOL:
                counts['half_match'] += 1
            elif abs(abs(error)-pi*r/2) < TOL:
                counts['half_shift_by_quarter'] += 1
        if abs(angle-pi/2) >= TOL:
            continue
        if kind == 0x19:
            counts['planar_quarter'] += 1
            counts['quarter_match'] += int(abs(error) < TOL)
            counts['quarter_outside_one_turn'] += int(lo < -TOL or hi > 2*pi*r+TOL)
        else:
            counts['quarter_cylinder'] += 1
            counts['cylinder_match'] += int(flag == 3 and abs(error) < TOL)
            if tag in supports:
                counts['face_cylinder'] += 1
                counts['face_centered'] += int(a < 0 < b and abs(a+b) < TOL)
    return counts


def survey(manifest, folder):
    cohort = json.loads((profile98.ROOT/'state/h156.json').read_text())['survey']
    selected = set(cohort['sha256_of_the_originals_with_a_verified_edit'])
    rows = [r for r in profile98.manifest_rows(manifest.read_text()) if r['sha256'] in selected]
    if len(rows) != 372 or {r['sha256'] for r in rows} != selected or len(selected) != len(rows):
        raise ValueError('incomplete or duplicated development selection')
    groups = {'R21': Counter(), 'other': Counter()}
    sources = set()
    for row in rows:
        result = groups['R21' if row['release'] == 'R21' else 'other']
        raw = audit165.original(folder, row['sha256'])
        try:
            stream, = [b['payload'] for b in profile98.catalog(raw)[0] if b['type'] == 'CGMGeom']
            book = objects(stream)
            if not book:
                raise ValueError('no allocations')
            hits = charts(book)
        except audit165.ERRORS:
            result['unavailable'] += 1
            continue
        result['with_records'] += 1
        if hits['planar_quarter']:
            sources.add(row['repo'])
            result['with_planar_quarter'] += 1
        result.update(hits)
    return dict(parts=len(rows), quarter_sources=len(sources), counts=groups)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    print(json.dumps(survey(args.manifest, args.folder), indent=2, sort_keys=True))
