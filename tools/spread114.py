"""Read-only propagation on the H-077 shaft. No new K24 input or writer."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack_into

from catre.scope import named_stream, need
from catre.synchro import INPUT, SYNCED, Field, State, flag_at
from tools import k20, revisions85, solver77, state102
from tools.mixed55 import Experiment


def checked(folder, digest):
    raw = (folder/digest).read_bytes()
    need(sha256(raw).hexdigest() == digest, 'development digest')
    return raw


def shaft_stream(folder):
    from catpart.containers import parse_container_table
    raw = checked(folder, solver77.DEV[1][0])
    entry, = [c for c in parse_container_table(raw) if c.name == 'CATPrtCont']
    return named_stream(raw, bytes.fromhex(entry.guid))[0]


class FormulaInput(Field):
    """Local exception for an H-077-validated argument list. Keep the actual type."""

    @property
    def reference(self):
        return self.name == 'paramin' and self.type == 0x0b and not self.empty


def field(state, owner, name):
    item, = [f for f in state.fields[owner] if f.name == name]
    return item


def result_path(book, state, sketch):
    """Check both indirect uses of the same Solid and the containing rosters."""
    op = sketch['operation']
    body = book.owners[op]
    part = book.owners[body]
    props = state.links[part]['_PartProperties']
    solid = state.links[op]['ResultOUT']
    oid = book.oid(solid, 'Solid')
    need(book.owners[solid] == op and book.owners[sketch['sketch']] == body
         and book.owners[props] == part and book.rows[props].kind == 'MechanicalPartProperties'
         and state.links[body]['ResultOUT'] == (op, 'ResultOUT')
         and state.links[props]['ResultIN'] == (body, 'ResultOUT'), 'result path')
    for owner, name, marker in ((op, 'ResultOUT', 0xd8), (body, 'ResultOUT', 0xd8),
                                (props, 'ResultIN', 0xd4)):
        f = field(state, owner, name)
        need((f.type, f.marker, f.empty, f.operand) == (0x17, marker, False, oid), 'result identity')
    for owner, kind in ((body, 'MechanicalTool'), (part, 'MechanicalPart')):
        roster = state.links[owner]['_FtrList']
        f = field(state, owner, '_FtrList')
        # The part operand identifies a member before the end of the list.
        need(book.rows[owner].kind == kind and roster == book.groups[owner]
             and (f.type, f.marker, f.empty) == (0x1a, 0xf4, False)
             and f.operand in {book.oid(i, book.rows[i].kind) for i in roster}, 'result roster')
    return solid


def project(book, sketch):
    """Supply only verified input/output lists to a private H-102 traversal."""
    state = State(book.data, book.rows, book.w)
    solver, op = sketch['solver'], sketch['operation']
    need(sketch['role'] == 'Shaft' and not sketch['indexed'], 'unindexed shaft required')
    profile = state.links[op]['Profile']
    need(book.owners[profile] == op and
         book.nodes[op].refs.get('Profile') == book.oid(profile, 'Profile') and
         book.nodes[profile].refs.get('ProfileList') == book.oid(sketch['sketch'], 'PRTSketch'),
         'profile identity')
    # Sketches.all() verified both link lists, their terminals and the owning rosters.
    state.links[solver] = dict(Constraints=sketch['constraints'], OutputGeoms=sketch['axes'],
                               AbsoluteAxis=sketch['support'])
    state.links[profile] = dict(ProfileList=[sketch['sketch']])
    for dim in sketch['dimensions']:
        length, key, formula = dim['length'], dim['constraint'], dim['formula']
        relation, args = formula['relation'], formula['inputs']
        need(state.links[length].get('Valby') == relation, 'relation back link')
        for i in args:
            book.oid(i, 'LENGTH')
            need(not book.rows[i].data, 'source length')
        state.links[key] = dict(values=[length])
        state.links[relation] = dict(paramin=args, paramout=[length])
        incoming = field(state, relation, 'paramin')
        outgoing = field(state, relation, 'paramout')
        need((incoming.type, incoming.marker, incoming.empty) == (0x0b, 0xf4, False)
             and (outgoing.type, outgoing.marker, outgoing.empty) == (0x0b, 0xe8, False),
             'relation descriptor')
        # paramout already lacks 0x10. The dimension's Valby input carries the change.
        state.fields[relation] = [FormulaInput(**vars(f)) if f is incoming else f
                                  for f in state.fields[relation]]
    return state


def changed_lengths(book, outputs, increments):
    """Perturb only sources. Which original scalars fail H-077 arithmetic?"""
    data = bytearray(book.data)
    for i, delta in increments.items():
        node = book.nodes[i]
        need(node.payload is not None and data[node.payload-1] == 0xe6, 'input scalar')
        pack_into('<d', data, node.payload, node.value+delta)
    trial = solver77.Sketches(bytes(data), 0)
    changed = []
    for length in sorted(outputs):
        try:
            trial.formula(length)
        except ValueError as exc:
            if str(exc) != 'formula result':
                raise
            changed.append(length)
    return changed


def trace(state, start):
    markers, flags, reached = state.spread(start)
    need(not any(state.stale(i) for i in flags), 'pre-existing flag on path')
    return dict(markers=sorted(f.offset for f in markers.values()),
                flags=sorted(flags), reached=sorted(reached))


def disagreements(state):
    """Report disagreements with the original input rule before projecting links."""
    tested, failures = 0, []
    for i in state.fields:
        role = state.role(i)
        if role == 'none':
            continue
        tested += 1
        if (role == 'open') != state.stale(i):
            failures.append(dict(serial=i, kind=state.rows[i].kind, header=flag_at(state.rows[i]),
                                 flagged=state.stale(i), open_inputs=[
                                     [f.name, f.offset] for f in state.fields[i]
                                     if f.marker & INPUT and not f.marker & SYNCED]))
    return dict(tested=tested, failures=failures)


def shaft(data):
    book = solver77.Sketches(data, 0)
    sketch, = book.all()
    state = project(book, sketch)
    stock = State(data, book.rows, book.w)
    dimensions = sketch['dimensions']
    outputs = {d['length']: d['constraint'] for d in dimensions}
    sources = sorted({i for d in dimensions for i in d['formula']['inputs']})
    solver, op = sketch['solver'], sketch['operation']
    profile = state.links[op]['Profile']
    solid = result_path(book, state, sketch)
    trials = []
    for i in sources:
        try:
            baseline = trace(stock, i)
        except ValueError as exc:
            if str(exc) != 'missing indirect result':
                raise
            baseline = dict(error=str(exc))
        trials.append(dict(source=i, baseline=baseline))
    original_flags = disagreements(stock)
    stock.links[solver] = state.links[solver]
    for trial in trials:
        i = trial['source']
        trial['solver_only'] = trace(stock, i)['reached']
        full = trace(state, i)
        lengths = sorted(outputs.keys() & set(full['reached']))
        changed = changed_lengths(book, outputs, {i: 1})
        need(lengths == changed and lengths, 'arithmetic mismatch')
        need({solver, sketch['sketch'], profile, op} <= set(full['flags']) and solid in full['reached'],
             'incomplete downstream path')
        need(set(outputs.values()) & set(full['flags']) == {outputs[k] for k in lengths},
             'constraint mismatch')
        trial.update(full, lengths=lengths, arithmetic=changed)
    pair = {17: 3, 19: -6}
    reached = sorted({k for t in trials if t['source'] in pair for k in t['lengths']})
    cancellation = dict(inputs=[[i, v] for i, v in pair.items()], reached=reached,
                        arithmetic=changed_lengths(book, outputs, pair))
    return dict(input_rule=original_flags, opaque_on_entry=sorted(stock.opaque),
                solver=solver, sketch=sketch['sketch'], profile=profile, operation=op, solid=solid,
                trials=trials, cancellation=cancellation)


def hole(case='base'):
    """Compare speculative marker reach to actual value records in direct K20 rebuilds."""
    raw = k20.build(case)
    base = Experiment(raw)
    state = State(base.s, base.rows, base.w)
    position, = [s for s in solver77.trace(raw) if s['role'] == 'position']
    trials = []
    for d in position['dimensions']:
        length = d['length']
        pending = trace(state, length)
        edited = Experiment(k20.drive(raw, d['constraint'], d['mm']-5))
        need(base.rows.keys() == edited.rows.keys(), 'different K20 roster')
        changed = []
        for i, row in base.rows.items():
            other = edited.rows[i]
            if base.s[row.offset:row.end] != edited.s[other.offset:other.end]:
                changed.append(i)
        trials.append(dict(source=length, constraint=d['constraint'], **pending,
                           rebuilt_records=sorted(changed),
                           outside_reach=sorted(set(changed)-set(pending['reached']))))
    return trials


def plate(folder):
    before, after = [Experiment(checked(folder, d)) for d in revisions85.PAIRS['plate']]
    a, b = [State(e.s, e.rows, e.w) for e in (before, after)]
    _, start, _ = revisions85.height(before)
    markers, flags = state102.observed(a, b)
    predicted, stale, _ = a.spread(start)
    need(set(predicted) == markers and flags == stale, 'plate control')
    return dict(source=start, matched_markers=len(markers), matched_flags=len(flags))


def audit(folder):
    digest, release, _ = solver77.DEV[1]
    return dict(sha256=digest, release=release, shaft=shaft(shaft_stream(folder)),
                k20=hole(), plate=plate(folder), native_session=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local SHA-named H-048 inputs')
    print(json.dumps(audit(cli.parse_args().directory), indent=1, allow_nan=False))
