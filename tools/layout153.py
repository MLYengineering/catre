"""H-153. Project a pending R21 dimension across changing record widths in memory."""
import argparse
import json
from pathlib import Path
from struct import error as StructError, pack, pack_into

from catre.check_document import read_regions
from catre.foundation import compact
from catre.graph import header_id, tables, uint
from catre.scope import need
from catre.spec_stream import HEADER
from catre.synchro import STALE, SYNCED, flag_at, next_identifier, parts
from tools import bold146, crosscheck150, di54, k24, pending149, saved122, session2, transfer152


def identifier(ids, product, old):
    """Distinguish a fixed encoding from a compact header before allocating."""
    used = ids - {0, 0xffffffff}
    need(used and 0 < product < 0xfffffffe and product not in used, 'product')
    if len(old) == 5:
        need(old[0] == 0x80, 'fixed identifier')
        fresh = max(max(used), product)+1
        need(fresh < 0xffffffff, 'identifier exhausted')
        return fresh, b'\x80'+pack('<I', fresh)
    need(len(old) in (1, 2), 'compact identifier')
    fresh = next_identifier(used, product)
    return fresh, compact(fresh)


def check_frames(spec, touched):
    """Check the directory pointer and both nested frames of each affected object."""
    (_, stop, words), = tables(spec)
    need(spec.startswith(HEADER) and uint(spec, len(HEADER)) == stop, 'directory')
    rows, _, _, _, first, _ = di54.graph(spec)
    for i in touched:
        row = rows[i]
        head, body, end = parts(spec, row)
        header_id(spec[head:body-6], words)
        # A stale 7C07 size can still end inside the row, one byte into its tail.
        tail = {'ConstraintDYS': 6, 'LENGTH': 15}.get(row.kind)
        need(end > body and spec[end-1] == 0xfe and row.end-end == tail, 'value frame extent')
    return first


def reframe(data, first, row, inner, start, stop, replacement):
    """Splice inside a 7C06 or 7C07. Apply splices from right to left."""
    delta = len(replacement)-(stop-start)
    for at in (len(HEADER), first+2, row.offset+2, inner+2):
        pack_into('<I', data, at, uint(data, at)+delta)
    data[start:stop] = replacement


def activity(part, driver, markers, data):
    """Return one bounded body splice and its companion clock, if needed."""
    if part.rows[driver].role != 'Radius':
        return None
    i, = (i for i, name in markers if name == 'values' and part.rows[i].kind == 'ConstraintDYS')
    links = part.state.links[i]
    need(links['values'] == [driver] and 'Activity' not in links, 'constraint links')
    f, = (f for f in part.state.fields[i] if f.name == 'Activity')
    axis, = (x for x in part.state.fields[i] if x.name == 'CstAttr_DimensionAxis')
    need(part.spec[axis.offset-1:axis.offset+4] == bytes.fromhex('e8 d4 17 37 fe')
         and part.rows[links['CstAttr_DimensionAxis']].kind == 'CstAttr_DimensionAxis',
         'axis descriptor')
    if not f.empty:
        need(axis.operand == f.operand+14 and
             part.spec[f.offset-1:f.offset+4] == bytes.fromhex('e8 d4 17 37 fe'), 'present activity')
        return None
    need(axis.operand == f.operand+16, 'activity operand')
    row = part.rows[i]
    head, body, stop = parts(part.spec, row)
    header = part.spec[head:body-6]
    header_id(header, part.words)
    stamp = part.header(driver).clock_at
    need(header[-12:-2:5] == b'\x80\x80' and header[-12:-7] == part.spec[stamp:stamp+5],
         'constraint clock')
    value = data[body:stop]
    crosscheck150.companion(value, f.offset-body, f)
    return (row, body-6, body, stop, value), body-17


def repack(part, spec, product):
    """Check all container payloads, then reverse the two replacements exactly."""
    regions = read_regions(part.raw)
    keys = {r.offset: k for k, r in regions.items() if r.kind == 2}
    s, p = keys[part.spec_at], keys[part.product_at]
    made = k24.assemble(regions, {s: spec, p: product})
    actual = read_regions(made)
    need(k24.assemble(actual, {s: part.spec, p: part.product}) == part.raw, 'undo')
    expected = saved122.containers(part.raw)
    expected.update(CATPrtCont=spec, CATProdCont=product)
    need(saved122.containers(made) == expected, 'container change')
    return made


def project(plan, *, clock=None):
    """Use only the selected source. A synthetic clock advances by one second."""
    a, i = plan.part, plan.driver
    need(abs(plan.target-a.value(i)) > 1e-9, 'same value')
    h = a.header(i)
    old = a.spec[h.ident_at:h.clock_at]
    need(old == compact(h.ident) or old == b'\x80'+pack('<I', h.ident), 'identifier form')
    fresh, encoded = identifier(plan.ids, a.product_ident, old)
    before = uint(a.spec, h.clock_at+1)
    if clock is None:
        clock = before+1
    need(type(clock) is int and before < clock <= 0xffffffff, 'edit clock')
    markers, flags, _ = a.state.spread(i)
    need(markers and flags and not any(a.state.stale(j) for j in flags), 'propagation')
    data, product = bytearray(a.spec), bytearray(a.product)
    for f in markers.values():
        data[f.offset] &= ~SYNCED
    for j in flags:
        data[flag_at(a.rows[j])] |= STALE
    product[a.product_flag_at] |= STALE
    pack_into('<d', data, h.value_at, plan.target)
    pack_into('<I', data, h.clock_at+1, clock)
    edits = [(a.rows[i], a.rows[i].offset+7, h.ident_at, h.clock_at, encoded)]
    companion = activity(a, i, markers, data)
    if companion:
        edit, at = companion
        edits.append(edit)
        pack_into('<I', data, at, clock)
    touched = {row.serial for row, *_ in edits}
    first = check_frames(a.spec, touched)
    for edit in sorted(edits, key=lambda x: x[2], reverse=True):
        reframe(data, first, *edit)
    spec = bytes(data)
    check_frames(spec, touched)
    made = repack(a, spec, bytes(product))
    b = pending149.Part(made)
    need(b.value(i) == plan.target and b.header(i).ident == fresh
         and b.state.links == a.state.links and b.words == a.words, 'driver or links')
    return made


def compare(raw, access, reference):
    """Freeze both predictions before seeing the target. Fit one clock only."""
    plan = transfer152.select(raw, access)
    candidate = pending149.Part(project(plan))
    i = plan.driver
    original = plan.part
    stamp = candidate.header(i).clock_at+1
    old = uint(original.spec, original.header(i).clock_at+1)
    first = bytearray(candidate.spec)
    markers, _, _ = original.state.spread(i)
    extra = activity(original, i, markers, bytearray(original.spec))
    mirror = None
    if extra:
        row = extra[0][0]
        mirror = parts(candidate.spec, candidate.rows[row.serial])[1]-17
        need(uint(candidate.spec, mirror) == uint(candidate.spec, stamp), 'predicted clocks')
        pack_into('<I', first, mirror, old)  # initial prediction left this unchanged
    saved = pending149.Part(reference())
    need(saved.header(i).clock_at+1 == stamp and saved.value(i) == plan.target, 'target layout')
    observed = uint(saved.spec, stamp)
    need(observed > old, 'clock did not advance')
    pack_into('<I', first, stamp, observed)
    initial = first == saved.spec
    if mirror is not None:
        pack_into('<I', first, mirror, observed)
    return dict(initial=initial, shared_clock=first == saved.spec,
                product=candidate.product == saved.product)


def harvest(folder):
    totals = dict(cases=0, initial=0, shared_clock=0, product=0)
    for key, (request, old, new) in transfer152.HARVEST.items():
        access = dict(bold146.PATCH[request].access, from_mm=old, to_mm=new)
        raw = transfer152.local_bytes(folder, 'h_'+key, 'built')
        result = compare(raw, access, lambda: transfer152.local_bytes(folder, 'h_'+key, 'pending'))
        totals['cases'] += 1
        for name, ok in result.items():
            totals[name] += int(ok)
    return totals


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--harvest', type=Path, required=True, help='authorized local Session 2 folder')
    args = cli.parse_args()
    try:
        result = harvest(args.harvest)
        print(json.dumps(result, sort_keys=True))
        if not result['shared_clock'] == result['product'] == result['cases']:
            cli.exit(1)
    except (OSError, ValueError, IndexError, KeyError, TypeError, OverflowError, StructError):
        cli.exit(2, 'Missing input, unsupported layout or failed verification. No verdict.\n')
