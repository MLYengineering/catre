"""Offline R29 FTC-07 control for cadmpeg #5093. Never writes a document."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from catre.lineage import serial_fields
from catre.scope import need
from tools import dependencies113 as dep, loops116

MARK = 234147
DESCRIPTOR = bytes.fromhex('e8e00a378281')


def line_role(bits):
    """Python transcription of marks and has_unread_mark for a Line at ec97259."""
    if bits & 3 == 1:
        return 'centerline_construction'
    if bits & 2:
        return 'other_construction'
    return 'unread' if bits & ~0x4b else 'unmarked_or_known'


def observe(raw):
    streams = dep.streams(raw)
    spec = streams['CATPrtCont']
    book = dep.solver77.Sketches(spec, 0)
    bits, pos = dep._field(book, 2186, 'MngFlgs', DESCRIPTOR)
    need(pos == 104577 and raw.index(spec) + pos == MARK and raw[MARK] == bits, 'mark location')
    plan = loops116.predict(book, 2110)
    wires = loops116.match(book, plan, streams['CATMFBRP'], streams['CGMGeom'])
    uses, order = dep._projected_targets(book, 2110, 2186)
    axis = serial_fields(book.rows[2110], book.w).get('CurrentCenterLine')
    return bits, (plan, wires, uses, order, axis)


def sweep(raw):
    need(sha256(raw).hexdigest() == dep.state102.FTC07, 'expected pinned FTC-07')
    original, baseline = observe(raw)
    plan, wires, uses, _, axis = baseline
    need(original == 2 and axis is None and plan['omitted'] == [2186]
         and len(wires) == 2 and all(w['closed'] and len(w['lines']) == 3 for w in wires)
         and uses == [dict(constraint=2189, targets=[2141, 2186])], 'baseline')
    counts = Counter()
    for value in range(256):
        trial = raw[:MARK] + bytes([value]) + raw[MARK+1:]
        actual, evidence = observe(trial)
        need(actual == value and evidence == baseline, f'divergence at {value:02x}')
        counts[line_role(actual)] += 1
    return dict(source=dep.state102.FTC07, span=[MARK, MARK+1], original=original,
                explicit_axis=axis, omitted=plan['omitted'], solver=uses,
                routes=[w['lines'] for w in wires], same_evidence_by_role=dict(counts))


if __name__ == '__main__':
    print(json.dumps(sweep(Path(sys.argv[1]).read_bytes()), indent=2))
