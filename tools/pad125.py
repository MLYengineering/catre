"""Read-only Pad dependency forecast and pending-save check for the R21 twin."""
import argparse
from collections import Counter
from copy import copy
import json
from pathlib import Path

from catre.cgm_check import check_solid
from catre.check_document import read_regions
from catre.graph import compact_at, word
from catre.scope import need, read_graph
from catre.synchro import State, STALE, SYNCED, flag_at
from tools import audit103, floors109, identity117, k24, revisions85, sketch_links94, solver77
from tools.mixed55 import Experiment, UNSUPPORTED

ERRORS = UNSUPPORTED + (ArithmeticError, AssertionError, StopIteration, RecursionError)


class Mismatch(ValueError):
    """Fixed diagnostic strings only. Keep names and installation data private."""


def match(ok, label):
    if not ok:
        raise Mismatch(label)


class Snapshot:
    """One save. In a pending save the Limit can still name the prior LENGTH ID."""

    def __init__(self, raw):
        self.raw = raw
        self.regions = read_regions(raw)
        self.e = e = Experiment(raw)
        need(e.s[83:95] == k24.RELEASE + b' ' and e.chain[0].kind == 'Pad', 'R21 SP0 Pad')
        self.state = State(e.s, e.rows, e.w)
        self.ids = k24.headers(e)
        self.limit, self.length, _ = revisions85.height(e)
        self.mm = e.nodes[self.length].value
        product = self.regions[k24.PRODUCT].payload
        row, self.product_id = k24.product_node(product)
        self.product_offset = flag_at(row)
        self.product_flag = product[self.product_offset]

    def twin(self):
        """Check the two profiles and cached solid independently of the spread."""
        e = self.e
        pad, pocket = e.chain
        need([pad.kind, pocket.kind] == ['Pad', 'Pocket'] and pocket.prior == pad.result
             and e.group('Pad', 'Pocket', 'Hole') == {pad.operation, pocket.operation}
             and self.mm == 16, 'twin operation chain')
        limit = e.link(pocket.operation, 'EndLimit', 'Limit')
        need(e.length(limit, 'Length', 'Depth')['mm'] == 10, 'Pocket depth')
        scan = sketch_links94.scan(self.raw)
        block, cut = sorted(scan['sketches'], key=lambda s: len(s['circles']))
        circle, = cut['circles']
        dim, = cut['dimensions']
        corners = Counter((x, y) for x in (-70, 70) for y in (-40, 40))
        need(all(Counter(tuple(line[end]) for line in block['lines']) == corners for end in ('a', 'b'))
             and all((line['a'][0] == line['b'][0]) != (line['a'][1] == line['b'][1])
                     for line in block['lines']), 'block outline')
        need(not scan['unsupported'] and (block['ea'], cut['ea']) == (pad.sketch, pocket.sketch)
             and block['closed'] and cut['closed'] and len(block['lines']) == 4
             and not block['circles'] and not cut['lines'] and circle['center'] == cut['axes'][0]
             and circle['xy'] == [0, 0] and circle['radius'] == 15
             and (dim['type'], dim['targets'], dim['mm']) == (44, [circle['ea']], 15), 'profiles')
        scopes, _, _ = read_graph(self.regions[23].payload)
        solid, = [s for s in scopes.values() if s.feature == pad.result]
        faces = check_solid(self.regions[20].payload, solid.body)
        bounds = [(min(q), max(q)) for q in zip(*(p for face in faces for p in face))]
        wall, = floors109.inspect(self.raw)
        need(bounds == [(-70, 70), (-40, 40), (0, 16)] and wall['kind'] == 'single'
             and wall['operation'] == pocket.operation and wall['circles'] == [(0, 0, 15)]
             and [[loop['z'] for face in wall[k] for loop in face['loops']]
                  for k in ('entry', 'floor')] == [[0], [10]], 'stored twin')

    def hybrid(self):
        """Cross-check H-102 against the history chain and this body's direct members."""
        self.twin()
        e, s = self.e, self.state
        pad, pocket = e.chain
        p, q = pad.operation, pocket.operation
        body, = e.group('HybridBody')
        root, = e.group('MechanicalPart')
        props, = e.group('MechanicalPartProperties')
        need(not e.group('MechanicalTool') and s.links[root]['MainTool'] == body
             and s.links[root]['_PartProperties'] == props and s.links[root]['CurrentFeature'] == q
             and s.links[body]['_FtrList'] == [p, q] and s.links[props]['ResultIN'] == body
             and s.links[q]['ResultIN'] == (p, 'ResultOUT'), 'HybridBody roster')
        roster = identity117._members(e.rows[body], e.w, '_FtrList', e.base)
        slots, roots, sketches, mode_ids = identity117._modes(self.regions[30])
        need(roots[body] == 1 and set(e.groups[body]) == set(roster), 'body membership')
        for op in (pad, pocket):
            profile = e.link(op.operation, 'Profile', 'Profile')
            (member, (oid, _)), = identity117._members(e.rows[profile], e.w, 'ProfileList', e.base).items()
            mode, = slots[op.sketch]
            need(member == op.sketch and mode[0] == body and mode[1] == oid == self.ids[member]
                 and sketches[member] == mode_ids[oid] == 1 and oid not in identity117.MISSING
                 and roster[op.operation][0] == self.ids[op.operation]
                 and e.node(profile, 'Profile').refs['ProfileList'] == oid, 'profile identity')
            support, = e.group('SketchSupport').intersection(e.groups[op.sketch])
            plane = s.links[support]['GenerElts']
            plane_id = e.node(plane, 'GSMPlane').ident
            need(e.owners[op.operation] == body and e.owners[op.sketch] == op.operation
                 and sorted(s.links[op.operation]['_FtrList']) == sorted(e.groups[op.operation])
                 and e.rows[plane].role == 'xy-plane'
                 and plane_id == e.node(support, 'SketchSupport').refs['GenerElts'], 'sketch ownership or support')
        kind = e.rows[e.fields(self.limit)['Type']]
        n = e.nodes[self.length]
        need(kind.kind == 'PrismLimitType' and e.s[kind.end-3:kind.end] == b'\x81\x81I'
             and not e.rows[self.length].data and e.s[n.payload-1] == 0xe6, 'plain Pad length')
        need(all(s.stale(i) == (s.role(i) == 'open') for i in s.fields if s.role(i) != 'none'),
             'H-114 input exception')
        markers, flags, changed = s.spread(self.length)
        # Each roster has one operand. Use the member it actually names on this twin.
        expected = {(self.limit, 'Length'): self.length, (p, 'EndLimit'): self.limit,
                    (p, 'ResultOUT'): pad.result, (q, 'ResultIN'): pad.result,
                    (q, 'ResultOUT'): pocket.result, (body, '_FtrList'): q,
                    (props, 'ResultIN'): body, (root, '_FtrList'): props}
        need(markers.keys() == expected.keys() and flags == {root, body, props, p, q, self.limit}
             and changed == flags | {self.length, pad.result, pocket.result}, 'incomplete or extra spread')
        touched = {self.ids[i] for i in changed}
        counts = Counter(self.ids.values())
        need(not touched.intersection(identity117.MISSING) and all(counts[self.ids[i]] == 1 for i in changed),
             'ambiguous ID')
        for (i, key), target in expected.items():
            f = markers[i, key]
            tag = {'_FtrList': 0xf4, 'ResultOUT': 0xd8}.get(key, 0xd4)
            need(sum(v.name == key for v in s.fields[i]) == 1
                 and f.type == (0x1a if key == '_FtrList' else 0x17)
                 and f.marker == tag and f.operand == self.ids[target]
                 and target in s.targets(s.links[i][key]), 'reference disagreement')
        need(not any(f.reference and f.marker & SYNCED and f.operand in touched and f.name not in s.links[i]
                     for i in s.fields for f in s.fields[i]), 'unresolved dependency')
        return markers, flags


class Forecast:
    """Freeze a plan from the source alone. MechanicalTool supplies comparison controls."""

    def __init__(self, raw):
        self.source = a = Snapshot(raw)
        need(a.product_flag == 0, 'product already pending')
        if a.e.group('HybridBody'):
            self.markers, self.flags = a.hybrid()
        else:
            part = k24.Part(raw)
            self.markers, self.flags = part.plan(part.pad())
        need(not any(a.state.stale(i) for i in self.flags), 'already pending')
        need(self.markers[a.limit, 'Length'].operand == a.ids[a.length], 'old Length operand')

    def report(self):
        a = self.source
        need(a.e.group('HybridBody'), 'expected the native twin layout')
        return dict(pad_mm=a.mm, target_mm=20, read_only=True,
                    features=[s.kind for s in a.e.chain if s.operation in self.flags],
                    length=[a.e.nodes[a.length].payload, a.e.nodes[a.length].payload+8],
                    markers=[[i, name, f.offset, f.marker, f.marker & ~SYNCED]
                             for (i, name), f in sorted(self.markers.items())],
                    flags=[[i, flag_at(a.e.rows[i])] for i in sorted(self.flags)],
                    product_flag=a.product_offset)

    def compare(self, raw, target=20):
        """Compare a separate save to the frozen plan. No write or predicted object ID."""
        a, b = self.source, Snapshot(raw)
        match(target != a.mm and b.mm == target and (a.limit, a.length) == (b.limit, b.length),
             'wrong Pad change')
        match(a.e.owners == b.e.owners and a.e.rows.keys() == b.e.rows.keys()
             and [(s.operation, s.prior, s.result, s.sketch) for s in a.e.chain] ==
                 [(s.operation, s.prior, s.result, s.sketch) for s in b.e.chain], 'different chain')
        fresh = b.ids[b.length]
        match(fresh not in (0, 0xffffffff, a.product_id) and fresh not in a.ids.values()
             and b.ids == {**a.ids, a.length: fresh}, 'expected one new LENGTH ID')
        match(b.product_id == a.product_id and b.product_flag == a.product_flag | STALE, 'product')
        match(all(a.regions[i].payload == b.regions[i].payload for i in (20, 23, 30)), 'CGM, history or mode')

        # Cancel only the predicted bits on a private copy of the logical stream.
        # Look up fields by name again because CATIA can reorder them on Save As.
        restored = bytearray(b.e.s)
        for (i, name), old in self.markers.items():
            f, = [v for v in b.state.fields[i] if v.name == name]
            match(f.marker == old.marker & ~SYNCED and f.operand == old.operand, 'marker or prior operand')
            restored[f.offset] = old.marker
        for i in self.flags:
            match(b.state.stale(i), 'missing flag')
            restored[flag_at(b.e.rows[i])] &= ~STALE
        view = copy(b.e)
        view.s = bytes(restored)
        for i in a.e.rows:
            left = audit103.content(a.e, i, a.state)
            right = audit103.content(view, i, b.state)
            if i == a.length:
                left, right = driver(left), driver(right)
            match(left == right, 'other specification change')
            if i in a.state.links and i not in a.state.opaque:
                match(link_details(a, i) == link_details(b, i), 'other link change')
        return same_display(a, b)


def link_details(snapshot, i):
    """H-103 compares serials. Also keep every vector's second operands and the solver type."""
    e = snapshot.e
    data = e.rows[i].data
    at, details = 0, {}
    while at < len(data):
        name, at = word(data, at, e.w)
        if name == 'ftype':
            need(name not in details and at+52 <= len(data), 'constraint type')
            details[name], at = data[at:at+52], at+52
        elif isinstance(snapshot.state.links[i][name], list):
            details[name], at = solver77.vector(data, at)
        elif data[at] == 253:
            _, at = compact_at(data, at+1)
            _, at = word(data, at, e.w)
        else:
            _, at = compact_at(data, at)
    return details


def driver(record):
    """Exclude exactly the LENGTH ID, modification second and measured binary64."""
    (tags, kind, role, data), attrs, prefix, suffix, links, refs = record
    _, p = compact_at(data, 11)
    need(tags == b'\0\0' and data[p] == 0x80 and p+8 == len(data)
         and len(suffix) == 15 and suffix[4] == 0xe6, 'LENGTH layout')
    return (tags, kind, role, data[:11], data[p+5:]), attrs, prefix, suffix[:5]+suffix[13:], links, refs


def same_display(a, b):
    """The native display can reorder triangles. Use the separate reader in that case."""
    if a.regions[36].payload == b.regions[36].payload:
        return True
    try:
        from catpart.geometry.export import export_mesh_with_faces
    except ImportError:
        return None
    (p, f), (q, g) = [export_mesh_with_faces(x.raw)[1:3] for x in (a, b)]
    return bool(p and f and p == q and Counter(f) == Counter(g))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('--pending', type=Path, help='separate manual 20 mm save before Update')
    args = cli.parse_args(argv)
    try:
        plan = Forecast(args.source.read_bytes())
        out = plan.report()
        out['pending_matches'] = None
        if args.pending is not None:
            try:
                out['pending_matches'] = plan.compare(args.pending.read_bytes())
                if out['pending_matches'] is not True:
                    out['check'] = 'display'
            except Mismatch as exc:
                out.update(pending_matches=False, check=str(exc))
            except ERRORS + (OSError,):
                out['check'] = 'unsupported pending save'
    except ERRORS + (OSError,):
        print(json.dumps(dict(status='unsupported', pending_matches=None)))
        return 2
    print(json.dumps(out, indent=2))
    if args.pending is not None:
        return {True: 0, False: 1, None: 2}[out['pending_matches']]
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
