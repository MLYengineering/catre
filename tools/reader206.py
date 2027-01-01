"""H-206 against cadmpeg, a separate reader in Rust. Aggregate numbers only.

    python3 -m tools.reader206 CADMPEG DEV MANIFEST.csv [LARGEST_FILE]

Compares the volume of every visible body that brep206 places, in files up to LARGEST_FILE bytes
(700,000). Both read the same record grammar: brep206 follows its published text for the framing.
The orientation rules, the placement and the integrals are separate.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
from pathlib import Path
import subprocess
import sys

from tools import brep206
from tools.brep206 import Open


def measure(program, path):
    run = subprocess.run([program, 'measure', str(path), '--json'], capture_output=True, timeout=120)
    return json.loads(run.stdout)


def compare(program, folder, manifest, largest=700_000):
    with open(manifest, encoding='utf8', newline='') as file:
        listed = {r['sha256'] for r in csv.DictReader(file) if r['split'] == 'dev' and r['kind'] == 'part'}
    jobs = []
    for path in sorted(p for p in Path(folder).iterdir() if p.name in listed and p.stat().st_size < largest):
        try:
            jobs.append((path, brep206.shown(path.read_bytes())[1].integrate()['volume']))
        except Open:
            continue
    with ThreadPoolExecutor(3) as pool:
        answers = list(pool.map(lambda j: measure(program, j[0]), jobs))
    count, worst, conflicts = Counter(), 0., []
    for (path, mine), answer in zip(jobs, answers):
        found = [b['volume'] for b in answer['measure']['bodies'] if b.get('volume')]
        values = [v['value'] for v in found if v.get('status') == 'measured']
        if values:
            near = min(abs(v-mine)/mine for v in values)
            worst = max(worst, near)
            count['measured by both'] += 1
            count['within 1e-6 of the volume'] += near < 1e-6
            continue
        for v in found:
            count[v['reason']] += 1
            if v.get('candidates'):
                conflicts.append(dict(sha256=path.name[:12], stored_signs_mm3=round(mine, 6),
                                      **{c['reading']: round(c['value'], 6) for c in v['candidates']}))
    return dict(reader=answers[0]['generator'], bodies=len(jobs), counts=dict(count),
                largest_relative_difference=float('%.1e' % worst), conflicts=conflicts)


if __name__ == '__main__':
    print(json.dumps(compare(*sys.argv[1:4], *map(int, sys.argv[4:5])), indent=1))
