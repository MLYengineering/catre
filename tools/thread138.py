"""H-138. Isolate a metric thread-depth change in memory. Emit measurements only."""
import argparse
from dataclasses import dataclass, replace
import json
from pathlib import Path
from struct import pack

from catre.check_document import read_regions
from catre.scope import need
from catre.synchro import State
from tools import audit55, hole58, k16, key80, lineage70, shift135
from tools.mixed55 import Experiment, UNSUPPORTED


@dataclass(frozen=True)
class Depth:
    hole: int
    length: int
    offset: int
    mm: float
    nominal: float
    pitch: float | None
    parameter: int | None


def _inspect(raw, *, height=25):
    """Resolve the target by ownership first, never by depth or record order."""
    e = Experiment(raw)
    chain = [v.kind for v in e.chain]
    plate = chain == ['Pad'] + ['Hole'] * 5 + ['Pocket']
    need(e.s[83:94] == b'V5R21SP0HF0' and (plate or chain == ['Pad', 'Hole']),
         'unsupported R21 chain')
    state = State(e.s, e.rows, e.w)
    need(all(not state.stale(i) and state.role(i) == 'synced'
             for v in e.chain for i in (v.operation, v.result)), 'pending operation')
    records = e.run()['records']
    if plate:
        stock = audit55.plate(e, records)
        need(height in (25, 27) and stock['plate_candidate_mm'] == [180, 100, height] and
             stock['conditional_volume_mm3'] is not None, 'inconsistent plate')
    # Match the wall and floor by their history parents and trimmed boundaries.
    stages = lineage70.trace(raw)['stages']
    need({s['hole'] for s in stages} == e.group('Hole'), 'unaccounted Hole')
    # H-080: frozen K16 controls have legacy display-mode keys. On the
    # native layout require every nested key, including every MFparameter.
    keys = key80.bindings(e.s, strict=plate)
    if not plate and any(b['actual'] != b['expected'] for b in keys):
        from tools.rebind81 import _plan
        _plan(e, keys)  # Only the complete historical E1 pattern is allowed.
    bindings = {b['ea']: b['target'] for b in keys if b['kind'] == 'MFparameter'}
    need(bindings.keys() == e.group('MFparameter'), 'parameter coverage')
    depths = {}
    tapped = []
    for stage in stages:
        op = stage['hole']
        fields = e.fields(op)
        length = fields['ThreadDepth']
        depth = e.length(op, 'ThreadDepth', 'ThreadingDepth')
        marker, = [f for f in state.fields[op] if f.name == 'ThreadDepth']
        need(not state.stale(length) and marker.reference and marker.marker == 0xd4
             and marker.operand == e.nodes[length].ident and not e.rows[length].data,
             'unsupported thread input')
        nominal = e.length(op, 'DiameterThread', 'DiameterThread')['mm']
        pitch = e.node(fields['Pas'], 'LENGTH')
        need(e.owners[fields['Pas']] == op and pitch.role == 'Pas', 'pitch ownership')
        metric = k16.metric(e, op)
        refs = [i for i, target in bindings.items() if target == length]
        # Check all MAvalue edges, including those outside the tapped closure.
        if metric is None:
            need(not refs, 'smooth thread binding')
            hole58.outline(e, op)
            param = None
        else:
            need(len(refs) == 1 and e.owners[refs[0]] == op and
                 e.fields(refs[0]) == {'MAvalue': length}, 'ambiguous thread binding')
            param = refs[0]
            standard = metric['markers']['standard']['ea']
            need(metric['name'] == 'M10' and metric['depth_mm'] == 15
                 and metric['rows'] == (34 if plate else 3)
                 and [f['role'] for f in stage['faces']] == ['floor', 'wall'],
                 'expected M10 blind pilot')
            tapped.append((op, standard, metric['selected']))
        depths[op] = Depth(op, length, depth['offset'], depth['mm'], nominal, pitch.value, param)
    need(len(tapped) == 1, 'expected one tapped Hole')
    op, table, row = tapped[0]
    return depths[op], depths, table, row


def _substitute(raw, slot, mm):
    """Low-level substitution, also used to build the wrong-owner control."""
    a = slot.offset
    need(raw[a:a+8] == pack('<d', slot.mm), 'unexpected source scalar')
    return raw[:a] + pack('<d', mm) + raw[a+8:]


def _verify(raw, candidate, mm, original):
    slot, depths, table, row = original
    expected = replace(slot, mm=mm)
    need(_inspect(candidate) == (expected, {**depths, slot.hole: expected}, table, row),
         'wrong owner or depth')
    a = slot.offset
    need(candidate[:a] == raw[:a] and candidate[a:a+8] == pack('<d', mm)
         and candidate[a+8:] == raw[a+8:], 'unexpected bytes outside the edit')


def _edit(raw, mm):
    """Internal comparison only. The source and synchronization flags stay intact."""
    need(type(mm) in (float, int) and 0 < mm < 15, 'thread outside pilot')
    original = _inspect(raw)
    candidate = _substitute(raw, original[0], mm)
    _verify(raw, candidate, mm, original)
    return candidate


def _controls(raw):
    original = _inspect(raw)
    slot, depths, table, row = original
    need(len(depths) == 5 and slot.mm == 10, 'expected the original five-hole plate')
    smooth, = [d for d in depths.values() if d.parameter is None and
               (d.mm, d.nominal, d.pitch) == (slot.mm, slot.nominal, slot.pitch)]
    edited = _edit(raw, 12)
    wrong = _substitute(raw, smooth, 12)
    need(_edit(edited, 10) == raw, 'inverse mismatch')
    values = [sorted(d.mm for d in _inspect(x)[1].values()) for x in (edited, wrong)]
    need(values[0] == values[1], 'control depth distribution')
    refused = []
    for name, trial in [('unchanged', raw), ('smooth_only', wrong),
                        ('both', _substitute(edited, smooth, 12))]:
        try:
            _verify(raw, trial, 12, original)
        except ValueError as exc:
            need(str(exc) == 'wrong owner or depth', 'unrelated control failure')
            refused.append(name)
        else:
            raise ValueError('accepted ' + name)
    regions = [read_regions(x) for x in (raw, edited, wrong)]
    fixed = [20, 23, 36]
    need(all(a[k] == regions[0][k] for a in regions[1:] for k in fixed), 'geometry drift')
    return edited, wrong, dict(
        hole=slot.hole, length=slot.length, parameter=slot.parameter, table=table,
        row=row, threading_depth=[slot.offset, slot.offset+8],
        smooth_hole=smooth.hole, smooth_length=smooth.length,
        smooth_span=[smooth.offset, smooth.offset+8], before_mm=slot.mm, after_mm=12,
        changed_bytes=[i for i, (a, b) in enumerate(zip(raw, edited, strict=True)) if a != b],
        exact_inverse=True, unchanged_regions=fixed, equal_depth_multiset_mm=values[0],
        rejected=refused)


def report(folder, *, solid=False, cadmpeg=None):
    raw, pending = shift135.inputs(folder)
    try:
        _edit(pending, 12)
    except ValueError as exc:
        need(str(exc) == 'pending operation', 'unexpected pending rejection')
    else:
        raise ValueError('accepted pending Pad')
    edited, wrong, result = _controls(raw)
    result.update(hypothesis='H-138', status='offline', native_edit_verified=False,
                  pending_pad_refused=True)
    if solid:
        from tools.stage135 import compare
        result['solid'] = compare(raw, edited, (-30, -25))['stages']
    if cadmpeg:
        from tools.reader138 import compare
        result['cadmpeg'] = compare(cadmpeg, raw, edited, wrong)
    return result


def main(argv=None):
    from subprocess import SubprocessError
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local digest-named H-048 pair')
    cli.add_argument('--solid', action='store_true', help='compare all stages with CadQuery')
    cli.add_argument('--cadmpeg', help='local cadmpeg 3f7773e binary for the independent check')
    args = cli.parse_args(argv)
    try:
        result = report(args.directory, solid=args.solid, cadmpeg=args.cadmpeg)
    except UNSUPPORTED + (OSError, ImportError, RuntimeError, ArithmeticError, SubprocessError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
