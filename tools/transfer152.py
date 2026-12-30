"""H-152. Binary transport and owner-selected R21 edits in temporary copies.

The public survey uses synthetic inputs. The optional return check never
publishes a file or reports input paths, values, names or identifiers.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field
from io import BytesIO
import json
from math import isfinite
from pathlib import Path
from shutil import copyfileobj
from struct import error as StructError, pack
from tempfile import TemporaryFile
from zipfile import ZipFile

from catre.check_document import read_regions
from catre.foundation import compact
from catre.graph import decode, header_id, uint
from catre.scope import need, read_graph
from catre.synchro import STALE, SYNCED, flag_at, parts
from tools import bold146, di54, identity117, key80, pending149, saved122, session2


def select(raw, access):
    """Select by alias, ownership and field, before consulting the value."""
    need(isinstance(raw, bytes) and 0 < len(raw) <= session2.LIMIT, 'source size')
    part = pending149.Part(raw)
    spec, rows, words = part.spec, part.rows, part.words
    streams = saved122.containers(raw)
    need(spec[83:95] == b'V5R21SP0HF0 ' and streams['CATPrtCont'] == spec, 'release')
    offsets = {r.offset: r.payload for r in read_regions(raw).values() if r.kind == 2}
    need(offsets.get(part.spec_at) == spec and offsets.get(part.product_at) == part.product,
         'container disagreement')
    need(not part.product[part.product_flag_at] & STALE, 'pending source')
    _, _, _, owners, *_ = di54.graph(spec)
    links = part.state.links
    ids = {}
    for i, row in rows.items():
        need(row.kind != 'CATSpecObject_Broken', 'broken object')
        if i in part.state.fields:
            start, body, _ = parts(spec, row)
            ids[i] = header_id(spec[start:body-6], words)
    counts = Counter(ids.values())

    def node(i):
        r = rows[i]
        n = decode(spec, r.offset, r.end, words)
        need(n and n.kind == r.kind and n.ident == ids[i] and counts[n.ident] == 1
             and not part.state.stale(i), 'ambiguous or stale object')
        return n

    def follow(parent, name, kind, owner=None):
        target = links[parent][name]
        if isinstance(target, list):
            target, = target
        need(rows[target].kind == kind and owners[target] == (parent if owner is None else owner),
             'link owner')
        members = links[owners[target]]['_FtrList']
        need(members.count(target) == 1, 'owner roster')
        operands = [f.operand for f in part.state.fields[parent] if f.name == name and f.reference]
        need(node(parent).refs.get(name) == node(target).ident and operands == [ids[target]],
             'link identifier')
        return target

    root, = (i for i in rows if rows[i].kind == 'MechanicalPart')
    body, = (i for i in rows if rows[i].kind in ('HybridBody', 'MechanicalTool'))
    need(links[root]['MainTool'] == body and owners[body] == root, 'body')
    roster = identity117._members(rows[body], words, '_FtrList', part.spec_at)
    ops = [i for i in roster if rows[i].kind in ('Pad', 'Pocket', 'Hole')]
    need(sum(rows[i].kind == 'Pad' for i in ops) == 1, 'single base Pad')
    op, = (i for i in ops if node(i).alias == access['feature'])
    need(owners[op] == body and roster[op][0] == ids[op], 'feature roster')
    kind = rows[op].kind
    member = access.get('member')
    if access['kind'] == 'feature_length' and member == 'FirstLimit.Dimension':
        need(kind in ('Pad', 'Pocket'), 'limit owner')
        limit = follow(op, 'EndLimit', 'Limit')
        mode = rows[links[limit]['Type']]
        need(mode.kind == 'PrismLimitType' and owners[mode.serial] == limit
             and spec[mode.end-3:mode.end] == b'\x81\x81I', 'dimension limit')
        driver = follow(limit, 'Length', 'LENGTH')
        role = 'Length' if kind == 'Pad' else 'Depth'
    elif access['kind'] == 'feature_length' and member == 'Diameter':
        need(kind == 'Hole', 'diameter owner')
        driver = follow(op, 'Diameter', 'LENGTH')
        role = 'Diameter'
    else:
        need(access['kind'] == 'sketch_radius' and kind == 'Pocket', 'unsupported driver')
        profile = follow(op, 'Profile', 'Profile')
        parent = body if rows[body].kind == 'MechanicalTool' else op
        sketch = follow(profile, 'ProfileList', 'PRTSketch', parent)
        pick = identity117._members(rows[profile], words, 'ProfileList', part.spec_at)
        need(pick[sketch][0] == ids[sketch] and sketch in links[parent]['_FtrList'], 'profile')
        if parent == body:
            need(roster[sketch][0] == ids[sketch], 'sketch roster')
        # Two same-sized profiles can exchange their links and still pass
        # every local identity check. Follow the saved operation as well.
        scopes, _, _ = read_graph(streams['CATMFBRP'])
        history, = (s for s in scopes.values() if s.feature == op)
        need(history.inputs and scopes[history.inputs[-1]].feature == sketch, 'history sketch input')
        members = links[sketch]['_FtrList']
        c, = (i for i in members if rows[i].kind == 'ConstraintDYS' and links[i].get('values'))
        circle, = links[c]['elts']
        need(owners[c] == owners[circle] == sketch and circle in members
             and rows[circle].kind == '2DCircle' and key80.constraint_mode(spec, rows[c], words) == 1,
             'driving circle')
        driver = follow(c, 'values', 'LENGTH')
        role = 'Radius'
    n = node(driver)
    h = part.header(driver)
    need(n.role == role and not rows[driver].data and n.payload == h.value_at
         and n.ident == h.ident and n.payload is not None, 'plain length')
    old, new = access['from_mm'], access['to_mm']
    need(all(type(v) in (float, int) and isfinite(v) and 0 < v <= 1e8 for v in (old, new))
         and old == n.value, 'source or target value')
    # A symmetric extent or formula can require a second scalar. Refuse when
    # the explicit links and the relation-aware walk disagree.
    markers, flags, _ = part.state.spread(driver)
    need((markers, flags) == pending149.plan(part, {driver}), 'extra dependency')
    return Transfer(part, driver, part.spec_at+n.payload, float(new), frozenset(ids.values()))


@dataclass(frozen=True)
class Transfer:
    part: pending149.Part = field(repr=False)
    driver: int
    offset: int
    target: float
    ids: frozenset = field(repr=False)

    def verify(self, candidate, *, pending=False):
        """Reconstruct the only permitted byte changes from the source graph."""
        a = self.part
        need(len(candidate) == len(a.raw), 'size changed')
        expected = bytearray(a.raw)
        expected[self.offset:self.offset+8] = pack('<d', self.target)
        if pending:
            need(self.target != a.value(self.driver), 'identity cannot be pending')
            h = a.header(self.driver)
            width = h.clock_at-h.ident_at
            fresh = pending149.fresh_identifier(a, width)
            need(fresh not in self.ids | {0, 0xffffffff, a.product_ident}, 'identifier collision')
            encoded = b'\x80'+pack('<I', fresh) if width == 5 else compact(fresh)
            need(len(encoded) == width, 'identifier width')
            base = a.spec_at
            expected[base+h.ident_at:base+h.clock_at] = encoded
            stamp = h.clock_at+1
            expected[base+stamp:base+stamp+4] = pack('<I', uint(a.spec, stamp)+1)
            markers, flags, _ = a.state.spread(self.driver)
            need(markers and flags, 'empty propagation')
            for f in markers.values():
                expected[base+f.offset] &= ~SYNCED
            for i in flags:
                expected[base+flag_at(a.rows[i])] |= STALE
            expected[a.product_at+a.product_flag_at] |= STALE
        need(candidate == expected, 'unexpected byte difference')

    def trial(self, source, *, pending=False):
        """Copy once, verify before patching, reread and undo. No persistent output."""
        a = self.part
        need(source == a.raw, 'source changed')
        edits = {self.driver: self.target}
        with TemporaryFile('w+b') as out:
            copyfileobj(BytesIO(source), out)
            out.seek(0)
            need(out.read() == source, 'copy changed')
            if pending:
                proposed = pending149.apply(source, edits)
                self.verify(proposed, pending=True)
                out.seek(0)
                out.write(proposed)
            else:
                out.seek(self.offset)
                out.write(pack('<d', self.target))
            out.seek(0)
            stored = out.read()
            self.verify(stored, pending=pending)
            need(pending149.Part(stored).value(self.driver) == self.target, 'driver readback')
            for pos, (old, new) in enumerate(zip(source, stored, strict=True)):
                if old != new:
                    out.seek(pos)
                    out.write(bytes([old]))
            out.seek(0)
            need(out.read() == source, 'undo failed')
            return stored


def measure(raw, access, count=1, *, reference=None):
    """Compare the historical occurrence choice only after the owner has been resolved."""
    plan = select(raw, access)
    result = plan.trial(raw)
    if count == 0:
        need(result == raw, 'identity failed')
        return dict(identity=True)
    marked = plan.trial(raw, pending=True)
    need(marked != result, 'missing pending control')
    old, new = (pack('<d', access[k]) for k in ('from_mm', 'to_mm'))
    hits = raw.count(old)
    need(hits >= count, 'occurrence count')
    if reference is not None:
        edited = saved122.containers(reference)['CATPrtCont']
        book = saved122.layout(edited)
        row, = (r for r in book['rows'] if r.serial == plan.driver)
        node = decode(edited, row.offset, row.end, book['words'])
        need(node and node.kind == 'LENGTH' and node.role == plan.part.rows[plan.driver].role
             and node.value == plan.target, 'different target in regenerated control')
    return dict(driver_rank=1+raw[:plan.offset].count(old), occurrences=hits,
                occurrence_matches=raw.replace(old, new, count) == result,
                changed=sum(x != y for x, y in zip(raw, result)),
                pending_changed=sum(x != y for x, y in zip(raw, marked)))


def synthetic():
    cases = {}
    with ZipFile(session2.SHIPPED/session2.BUNDLE) as z:
        for key, pair in session2.PAIRS.items():
            access = pair['access']
            if access['kind'] != 'sketch_radius' and access.get('member') not in ('FirstLimit.Dimension', 'Diameter'):
                continue
            if pair['family'] == 'K7':  # Historical invalid OSM control, outside the single-Pad scope.
                continue
            raw = z.read(key+'_original.CATPart')
            cases[key] = measure(raw, access, reference=z.read(key+'_edited.CATPart'))
    return dict(scope='synthetic R21, one Pad', native_trial='open', cases=cases)


# H-130 requests known before seeing the saved target. No serials, offsets
# or identifiers are taken from the pending side.
HARVEST = {
    'pad_len': ('p_pad', 20, 25), 'twin_pad': ('p_pad', 16, 20),
    'pocket_depth': ('p_pocket', 10, 12), 'circle_radius': ('p_radius1', 15, 18),
    'plate_big': ('p_radius1', 25, 30),
    **{key: ('p_hole', 10, 12) for key in ('hole_blind', 'hole_v', 'hole_through', 'hole_taper')}
}


def compare_save(raw, access, reference):
    """Call reference only after selecting the driver and predicting the file."""
    plan = select(raw, access)
    made = pending149.Part(plan.trial(raw, pending=True))
    saved = pending149.Part(reference())
    need(saved.value(plan.driver) == plan.target, 'wrong saved target')
    if not saved.product[saved.product_flag_at] & STALE:
        return 'product_not_pending'
    h, k = made.header(plan.driver), saved.header(plan.driver)
    if (h.ident_at, h.clock_at, len(made.spec)) != (k.ident_at, k.clock_at, len(saved.spec)):
        return 'layout_differs'
    if (made.spec[:h.ident_at] != saved.spec[:k.ident_at]
            or made.spec[h.clock_at+5:] != saved.spec[k.clock_at+5:]):
        return 'other_bytes_differ'
    return 'matches_except_identifier_and_second'


def local_bytes(folder, case, stage):
    path = folder/session2.saved(case, stage)
    need(path.resolve().is_relative_to(folder.resolve()) and path.is_file()
         and path.stat().st_size <= session2.LIMIT, 'unsupported file')
    return path.read_bytes()


def harvest(folder):
    results = {}
    for key, (request, old, new) in HARVEST.items():
        access = dict(bold146.PATCH[request].access, from_mm=old, to_mm=new)
        raw = local_bytes(folder, 'h_'+key, 'built')
        results[key] = compare_save(raw, access, lambda: local_bytes(folder, 'h_'+key, 'pending'))
    return results


def returns(folder):
    """Local only. The rejected historical copies are compared as opaque bytes."""
    total = Counter()
    for patch in bold146.PATCHES:
        raw = local_bytes(folder, patch.key, 'built')
        result = measure(raw, patch.access, patch.count)
        total['transport_verified'] += 1
        if patch.count:
            total['pending_checked'] += 1
            total['occurrence_matches'] += int(result['occurrence_matches'])
        failed = local_bytes(folder, patch.key, 'patched')
        plan = select(raw, patch.access)
        try:
            plan.verify(failed)
        except ValueError:
            total['rejected_return_copies'] += 1
    return dict(total)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--harvest', type=Path, help='local comparison with nine built and pending saves')
    mode.add_argument('--returns', type=Path, help='local Session 2 folder with built and patched copies')
    args = cli.parse_args()
    try:
        if args.harvest:
            report = harvest(args.harvest)
        else:
            report = returns(args.returns) if args.returns else synthetic()
    except (OSError, ValueError, IndexError, KeyError, TypeError, OverflowError, StructError):
        cli.exit(2, 'Missing input, unsupported layout or failed verification. No verdict.\n')
    print(json.dumps(report, indent=2, sort_keys=True))
