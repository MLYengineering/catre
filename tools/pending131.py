"""H-131. Generate the K5.13 pending-radius experiment for H-129, offline only.

build() starts with a fresh synthetic K5.13. No file supplied by the caller
can be used as a template. The optional native pair is for measurement only.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack

from catre.construct import integer
from catre.foundation import compact
from catre.graph import compact_at, uint, word
from catre.check_document import read_regions
from catre.k59_measure import cgm_dimensions, rep_dimensions, scene_dimensions
from catre.mounting_io import publish
from catre.scope import need
from catre.synchro import STALE, SYNCED, flag_at, next_identifier, parts
from tools import k513, pad125, returned, twin124


def _header(snapshot, length):
    """Locate the identifier, modification second and mm payload in a plain LENGTH."""
    e = snapshot.e
    row, node = e.rows[length], e.nodes[length]
    head, body, _ = parts(e.s, row)
    p = head + 2
    for _ in range(2):
        _, p = word(e.s, p, e.w)
    p += 11
    ident, q = compact_at(e.s, p)
    need(not row.data and e.s[head+1] == 0 and ident == node.ident == snapshot.ids[length]
         and e.s[q] == 0x80 and q+5 <= body and node.payload > body
         and e.s[node.payload-1] == 0xe6, 'unsupported radius header')
    return p, q, node.payload


class _Plan:
    """Predict the changed fields from the synchronized source alone."""

    def __init__(self, source, body):
        a = self.before = pad125.Snapshot(source)
        a.twin()
        e, s = a.e, a.state
        need(e.group(body) == {3} and not a.product_flag & STALE, 'body or product')
        self.native = body == 'HybridBody'
        self.length, = (i for i in e.group('LENGTH') if e.rows[i].role == 'Radius')
        owner = e.owners[self.length]
        need(e.rows[owner].kind == 'ConstraintDYS' and s.links[owner]['values'] == [self.length]
             and e.nodes[self.length].value == 15, 'radius owner')
        self.pos, self.clock, self.value = _header(a, self.length)
        self.markers, self.flags, touched = s.spread(self.length)
        # Independent roster check. The generated body publishes the Pocket result.
        pocket = e.chain[1]
        solver = s.links[pocket.sketch]['SolveManager']
        profile = s.links[pocket.operation]['Profile']
        axis = s.links[pocket.operation]['Direction']
        expected = {owner: {'values'}, solver: {'Constraints', 'OutputGeoms'},
                    pocket.sketch: {'Geometries', 'SolveManager'}, profile: {'ProfileList'},
                    axis: {'Direction'}, pocket.operation: {'Direction', 'Profile', 'ResultOUT'},
                    2: {'_FtrList'}, 3: {'_FtrList'}, 5: {'ResultIN'}}
        if not self.native:
            expected[3].add('ResultOUT')
        need(self.flags == expected.keys() and
             self.markers.keys() == {(i, k) for i in expected for k in expected[i]},
             'wrong body propagation')
        for (i, name), f in self.markers.items():
            targets = s.targets(s.links[i][name])
            need(f.operand in {a.ids[t] for t in targets & touched}, 'conflicting operand')
        ids = {a.ids[i] for i in touched}
        for i in s.opaque:
            need(not any(f.reference and f.marker & SYNCED and f.operand in ids
                         for f in s.fields[i]), 'opaque affected link')
        # Even the synchronized baseline has open geometry inputs. Preserve these bits.
        need(all(s.stale(i) == (s.role(i) == 'open') for i in s.fields if s.role(i) != 'none')
             and not any(s.stale(i) for i in self.flags), 'unsupported synchronization state')

    def bits(self):
        """Region, relative position and XOR mask. All transitions are single bits."""
        a = self.before
        for f in self.markers.values():
            yield 16, f.offset, SYNCED
        for i in sorted(self.flags):
            yield 16, flag_at(a.e.rows[i]), STALE
        yield 12, a.product_offset, STALE

    def compare(self, pending, *, expected_radius=18):
        """Read back independently. Reject even one residual byte in product or spec."""
        a, b = self.before, pad125.Snapshot(pending)
        need(_header(b, self.length) == (self.pos, self.clock, self.value), 'layout changed')
        fresh = b.ids[self.length]
        need(fresh not in (0, 0xffffffff, a.product_id) and fresh not in a.ids.values()
             and b.ids == {**a.ids, self.length: fresh}, 'radius identifier')
        old_second, new_second = (uint(x.e.s, self.clock+1) for x in (a, b))
        need(new_second > old_second and b.e.nodes[self.length].value == expected_radius,
             'time or radius')
        if self.native:
            need(b.e.s[self.pos:self.clock] == compact(fresh), 'compact identifier')
        else:
            need(fresh == a.product_id+1 and new_second == old_second+1, 'synthetic header')
        restored = {i: bytearray(b.regions[i].payload) for i in (12, 16)}
        for i, at, mask in self.bits():
            restored[i][at] ^= mask
        for start, stop in ((self.pos, self.clock+5), (self.value, self.value+8)):
            restored[16][start:stop] = a.e.s[start:stop]
        need(all(restored[i] == a.regions[i].payload for i in restored), 'unexpected pending fields')
        if self.native:
            need(all(a.regions[i].payload == b.regions[i].payload for i in (20, 23, 30)),
                 'changed solid, history or mode')
        else:
            original = bytearray(pending)
            for i, payload in restored.items():
                start = a.regions[i].offset
                original[start:start+len(payload)] = payload
            need(original == a.raw, 'change outside product or specification')
        need(returned.pending_length_matches_resave(a.raw, pending, expected_radius=expected_radius)
             is True, 'solver or old operands')
        need(twin124.cut(pending) == 15, 'changed saved cut')
        return dict(markers=len(self.markers), flags=len(self.flags),
                    product_flag_changed=b.product_flag == a.product_flag | STALE,
                    next_after_product=fresh == a.product_id+1,
                    changed_spec_bytes=sum(x != y for x, y in zip(a.e.s, b.e.s, strict=True)),
                    display_matches=pad125.same_display(a, b))


def build(uid=k513.IDENTITY, *, marked=True):
    """Return one synthetic candidate, or the dimension-only negative control."""
    source = k513.build(uid=uid)[0]
    plan = _Plan(source, 'MechanicalTool')
    a = plan.before
    raw = bytearray(source)
    offset = a.regions[16].offset
    value = offset + plan.value
    raw[value:value+8] = pack('<d', 18)
    if not marked:
        return bytes(raw)
    fresh = next_identifier([v for v in a.ids.values() if v], a.product_id)
    need(plan.clock-plan.pos == 5 and a.e.s[plan.pos] == 0x80, 'fixed identifier required')
    clock = uint(a.e.s, plan.clock+1) + 1
    raw[offset+plan.pos:offset+plan.clock+5] = integer(fresh) + integer(clock)
    for i, at, mask in plan.bits():
        raw[a.regions[i].offset+at] ^= mask
    candidate = bytes(raw)
    plan.compare(candidate)
    return candidate


def observe_twin(folder):
    """Inspect two private saves locally. Export counts only."""
    first, pending = (returned.read(folder/f'twin_{stage}.CATPart', 1024*1024)
                      for stage in ('resave', 'pending'))
    need(isinstance(first, bytes) and isinstance(pending, bytes), 'local pair required')
    return _Plan(first, 'HybridBody').compare(pending)


def report(candidate):
    source = k513.build()[0]
    plan = _Plan(source, 'MechanicalTool')
    checks = plan.compare(candidate)
    # The synchronized profile reader quite deliberately rejects a pending binding.
    result = returned.links(candidate, source, returned.TARGETS['pending'])
    need(result['solver_id_agrees'] and result['length_binding_agrees'] is False
         and result['radius_mode_integer'] == 1, 'pending constraint')
    regions = read_regions(candidate)
    display = read_regions(regions[36].payload)
    radius = dict(length=result['dimension_mm'], circle=result['circle_mm'])
    depth = {}
    radius['cgm'], depth['cgm'] = cgm_dimensions(regions[20].payload)
    radius['scene'], depth['scene'] = scene_dimensions(display[12].payload, (140, 80, 16))
    radius['surfaces'], depth['surfaces'] = rep_dimensions(display[13].payload, 16)
    need(radius == dict(length=18, circle=15, cgm=15, scene=15, surfaces=15)
         and set(depth.values()) == {10}, 'stored geometry')
    return dict(hypothesis='H-131', native_edit_verified=False,
                generated=dict(**checks, sha256=sha256(candidate).hexdigest(),
                               changed_file_bytes=sum(x != y for x, y in zip(source, candidate, strict=True)),
                               radius_mm=radius, depth_mm=depth))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--twin', type=Path, help='local step1_twin folder, read only')
    mode.add_argument('--output', type=Path, help='new synthetic pending .CATPart for offline inspection')
    args = cli.parse_args(argv)
    try:
        candidate = build()
        out = report(candidate)
        if args.twin:
            out['native_pair'] = observe_twin(args.twin)
        if args.output:
            publish(args.output, candidate)
    except pad125.ERRORS + (OSError,):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(out, indent=2))
    if args.twin and out['native_pair']['display_matches'] is not True:
        return 2 if out['native_pair']['display_matches'] is None else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
