"""H-193: what CATIA stores for features it has not built.

    python3 -m tools.unbuilt193 state PART       what of a part is pending, failed, switched off or without a result
    python3 -m tools.unbuilt193 compare PART     the states in it that no part saved by CATIA was seen to hold
    python3 -m tools.unbuilt193 settle IN OUT --from SERIAL
                                                 a moved feature again, marked as CATIA marks an edited one
    python3 -m tools.unbuilt193 writers          what our writers make of the shipped parts, against the record
    python3 -m tools.unbuilt193 measure          the public parts (local corpus of tools.corpus187)

The specification says what is stale. The container of face names, CATMFBRP, holds one scope for each object
that has a result, with the second it was built in. Put side by side they say which features were never built.
It reads. `settle` writes a candidate at fixed width. Nothing here starts CATIA.
"""
import argparse
from collections import Counter, defaultdict
import json
from multiprocessing import Pool
from pathlib import Path
import struct

from catre.synchro import INPUT, OUTPUT, STALE, SYNCED
from tools import profile98, rows187

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h193.json'
BODIES = ('MechanicalTool', 'HybridBody')
ONE, MANY, RELATION = 0x17, 0x1a, 0x0b
SMALL = 5200            # a reference that never saw its target holds a number of the start model, far below the part's own
PLANES = ('xy-plane', 'yz-plane', 'zx-plane')
HOUR = 3600


class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


def history(blob):
    """CATMFBRP: serial of the object -> its scopes, or None where the table does not read.

    A scope holds the second of its build, the cells of its result, the body in the solid and the scopes
    it was made from. R19 (version 0A) counts the cells in two bytes and names no inputs. From version 10
    (R29) the table starts four bytes later. The reader in catre.scope knows R21 only.
    """
    try:
        version = blob[0]
        demand(blob[1:3] == b'\0\1', 'version')
        at = 11 if version >= 0x10 else 7
        count, = struct.unpack_from('<I', blob, at)
        demand(count <= len(blob)//20, 'count')
        at += 4
        out = {}
        for _ in range(count):
            kind, key, size = struct.unpack_from('<HII', blob, at)
            at += 10
            demand(kind == 2 and at+size <= len(blob), 'scope record')
            lead, second, tick, four, serial, shown = struct.unpack_from('<BIIHIB', blob, at)
            demand(four == 4, 'scope header')
            p = at+16
            if version < 0x0b:
                cells, = struct.unpack_from('<H', blob, p)
                p += 2
            else:
                cells, = struct.unpack_from('<I', blob, p)
                p += 4
            nodes = struct.unpack_from(f'<{cells}I', blob, p)
            p += 4*cells
            more, = struct.unpack_from('<H', blob, p)
            p += 2+4*more
            demand(blob[p:p+4] == b'\1\0\4\0', 'body of a scope')
            body, = struct.unpack_from('<I', blob, p+4)
            p += 8
            inputs = ()
            if version >= 0x0c:
                n, = struct.unpack_from('<H', blob, p)
                inputs = struct.unpack_from(f'<{n}I', blob, p+2)
            at += size
            out.setdefault(serial, []).append(dict(key=key, second=second, shown=shown == 1, nodes=nodes, body=body,
                                                   inputs=inputs))
        if struct.unpack_from('<I', blob, at)[0]:
            demand(struct.unpack_from('<H', blob, at+4)[0] == 3, 'cells')
        return out
    except (struct.error, IndexError, Refused):
        return None


class State:
    """One part: its rows, and which of them have a result in the container of face names."""
    def __init__(self, spec, names):
        self.doc = rows187.Spec(spec)
        self.objects, self.links, self.unread = {}, {}, 0
        for i in range(len(self.doc.spans)):
            try:
                o, link, a, b = self.doc.row(i)
            except (rows187.Stop, struct.error, IndexError, KeyError, ValueError):
                self.unread += 1
                continue
            if o.get('opaque'):
                continue
            o['tokens'] = a
            self.objects[o['serial']], self.links[o['serial']] = o, link
        self.fields = {s: {f['name']: f for f in o['fields']} for s, o in self.objects.items()}
        self.history = history(names)
        self.part = next((s for s, o in self.objects.items() if o['kind'] == 'MechanicalPart'), None)
        # Generated parts count their identifiers from about 4,080 on, with the planes first.
        self.small = min([SMALL]+[o['ident'] for o in self.objects.values() if o['role'] in PLANES and o['ident']])

    @classmethod
    def of(cls, raw):
        streams = defaultdict(list)
        for e in profile98.catalog(raw)[0]:
            streams[e['type']].append(e['payload'])
        demand(len(streams['CATPrtCont']) == len(streams['CATMFBRP']) == 1, 'one specification and one CATMFBRP are needed')
        return cls(streams['CATPrtCont'][0], streams['CATMFBRP'][0])

    def kind(self, s):
        return self.objects[s]['kind']

    def stale(self, s):
        return bool(self.objects[s]['flag'] & STALE)

    def scopes(self, s):
        return self.history.get(s, []) if self.history and isinstance(s, int) else []

    @property
    def pending(self):
        return self.part is not None and self.stale(self.part)

    def target(self, s, name):
        """Where a single reference ends, through fields of other objects, and whether one on the way is stale."""
        found, via, n = self.links[s]['links'].get(name), False, 0
        while isinstance(found, tuple) and n < 50:
            if found[0] not in self.links:
                return None, via
            via |= self.stale(found[0])
            found, n = self.links[found[0]]['links'].get(found[1]), n+1
        return (found if isinstance(found, int) and found in self.objects else None), via

    def features(self):
        """Solid features: what stands in a body and gives a result."""
        return [s for s, f in self.fields.items() if 'ResultOUT' in f and self.kind(s) not in BODIES
                and self.links[s]['owner'] in self.objects and self.kind(self.links[s]['owner']) in BODIES]

    def active(self, s):
        """NewActivity: 1, 0, or None where the feature does not say."""
        f = self.fields[s].get('NewActivity')
        return f['value'] if f and f['value'] in (0, 1) else None

    def failed(self):
        """Objects that carry the mark of an update that failed."""
        return [s for s, f in self.fields.items() if '__UpdateError' in f]

    def unsolved(self):
        """Sketches whose axes have no result: 20,000 of 20,000 sketches of parts that are up to date have one."""
        out = []
        for s in self.objects:
            if self.kind(s) == '2DAxis_Origin' and not self.scopes(s):
                support = self.links[s]['owner']
                if support in self.objects and self.links[support]['owner'] in self.objects:
                    out.append(self.links[support]['owner'])
        return out

    def never_built(self):
        """Features that are on and have no result."""
        return [s for s in self.features() if self.active(s) == 1 and not self.scopes(self.target(s, 'ResultOUT')[0])
                and self.stale(s)]

    def pending_class(self):
        if not self.pending:
            return 'up to date'
        if '__UpdateError' in self.fields[self.part]:
            return 'the last update failed'
        if self.never_built():
            return 'a feature was never built'
        if any(self.stale(s) for s in self.features()):
            return 'a feature built before is pending'
        if self.unsolved():
            return 'a sketch was never solved'
        if any(self.stale(s) for s in self.objects if self.kind(s) in BODIES):
            return 'only a body is pending, its features are built'
        return 'only the part is pending'

    def states(self):
        """What every stale or open thing looks like, in words that two parts can be compared by."""
        for s, o in self.objects.items():
            owner = 'stale' if self.stale(s) else 'up to date'
            yield '|'.join((o['kind'], owner, 'has a result' if self.scopes(s) else 'no result'))
            for f in o['fields']:
                synced = bool(f['marker'] & SYNCED)
                if f['mode'] is not None or not f['marker'] & (INPUT | OUTPUT):
                    continue
                if synced and owner != 'stale':
                    yield o['kind']+'.'+f['name']+'|up to date|synchronized'
                    continue
                words = [o['kind']+'.'+f['name'], owner, 'synchronized' if synced else 'open']
                if f['type'] in (ONE, MANY, RELATION):
                    found = self.links[s]['links'].get(f['name'])
                    if isinstance(found, list):
                        words += ['list', 'names something stale' if any(t in self.objects and self.stale(t) for t in found if isinstance(t, int))
                                  else 'names nothing stale']
                    else:
                        t, _ = self.target(s, f['name'])
                        if t is None:
                            words.append('no target')
                        else:
                            words += [self.seen(f['operand'], t), 'target stale' if self.stale(t) else 'target up to date']
                else:
                    words.append('value')
                yield '|'.join(words)

    def seen(self, operand, target):
        now = self.objects[target]['ident']
        return 'identifier of the target' if operand == now else 'start number' if operand < self.small else \
            'older identifier' if operand < now else 'later identifier'

    def reason(self, s, name):
        """Why an input is open: the identifier differs, or something it leads to is stale. None if neither."""
        t, via = self.target(s, name)
        f = self.fields[s][name]
        if f['operand'] != self.objects[t]['ident']:
            return 'another identifier'
        owner = self.links[t]['owner']
        if self.stale(t) or via or self.kind(t) == 'Solid' and owner in self.objects and self.stale(owner):
            return 'the target is stale'
        return None

    def open_inputs(self):
        for s, o in self.objects.items():
            for f in o['fields']:
                if f['type'] in (ONE, MANY) and f['mode'] is None and f['marker'] & INPUT and not f['marker'] & SYNCED \
                        and self.target(s, f['name'])[0] is not None:
                    yield s, f['name']


def describe(raw):
    p = State.of(raw)
    demand(p.part is not None and p.history is not None, 'no part object, or a container of face names that does not read')
    name = lambda s: dict(serial=s, kind=p.kind(s), name=next((f['value'] for f in p.objects[s]['fields'] if f['name'] == 'MMAlias'
                                                               and isinstance(f['value'], str)), None) or p.objects[s]['role'])
    return dict(state=p.pending_class(), stale_objects=sum(map(p.stale, p.objects)),
                failed_at_the_last_update=[name(s) for s in p.failed() if p.stale(s)],
                features_never_built=[name(s) for s in p.never_built()],
                features_pending=[name(s) for s in p.features() if p.stale(s)],
                features_switched_off=[dict(name(s), has_a_result=bool(p.scopes(p.target(s, 'ResultOUT')[0])))
                                       for s in p.features() if p.active(s) == 0],
                sketches_never_solved=[name(s) for s in p.unsolved()],
                open_inputs=dict(Counter(p.reason(*x) or 'no reason' for x in p.open_inputs())))


def compare(raw, table=None):
    """States of this part that the public parts hold in no design, or in fewer than three producers.

    A kind or field the table does not know at all is listed apart: nothing follows for it.
    """
    table = table or json.loads(RECORD.read_text())['states']
    p = State.of(raw)
    demand(p.history is not None, 'the container of face names does not read')
    known = {k.split('|')[0] for k in table}
    never, rare, unknown = {}, {}, {}
    for k, n in Counter(p.states()).items():
        if k in table:
            if table[k][2] < 3:
                rare[k] = [n, *table[k]]
        elif k.split('|')[0] in known:
            never[k] = n
        else:
            unknown[k] = n
    return dict(never_seen=never, fewer_than_three_producers=rare, kind_or_field_not_in_the_table=unknown)


def settle(raw, first):
    """The rows from serial `first` on, a feature moved in by tools.graft172, marked as CATIA marks an edit.

    The transplant opens every reference of the new feature, also those at a dimension that is up to date and
    whose identifier they hold. In public parts CATIA never leaves one of those open. Here the marks of the
    group are first taken back. Then each dimension of it gets a new identifier, as if it had been edited, and
    the marks spread from there. The support of its sketch, which has no result here, is stale with its
    plane unseen, as in the sketches CATIA saved unsolved. Only marks and identifiers change.

    A number below 5120 stands in two bytes and a larger one in five. Where the new ones of a large part pass that
    line, the rows are written anew with them first, and everything behind them moves.
    """
    from tools import graft172, pending149
    p = State.of(raw)
    demand(p.pending, 'the part is not pending')
    group = [s for s in p.objects if s >= first]
    demand(group, 'no such rows')
    part = pending149.Part(raw)
    # Every dimension of the group that has an identifier gets a new one. Without one it was never changed. ThickThin: the
    # wall of a feature that has none. What the formulas last saw of a parameter of the user holds, nobody edited it.
    own = lambda s: next(t for t in p.objects[s]['tokens'] if t.kind == 'ident' and t.role == 'own')
    top = max({o['ident'] for o in p.objects.values()} | {part.product_ident, 0} - {0xffffffff})
    dimensions = [s for s in group for o in [p.objects[s]] if o['kind'] in pending149.SCALARS and o['ident'] and not o['role'].startswith('ThickThin')
                  and not (p.links[s].get('owner') in p.objects and p.kind(p.links[s]['owner']) == 'ParameterSet')]
    fresh = dict(zip(dimensions, range(top+1, 0xffffffff)))
    if any(len(graft172.compact(n, own(s).end-own(s).start)) != own(s).end-own(s).start for s, n in fresh.items()):
        from tools import native212
        rows = native212.Rows(raw)
        for s, n in fresh.items():
            rows.rows[s]['ident'] = n
        raw = rows.raw()
        p, part = State.of(raw), pending149.Part(raw)
    out = bytearray(raw)
    base = part.spec_at
    # 1. Take the marks of the group back. Objects without an input keep their flag: it follows their kind.
    # The symmetry relation is open in parts that are up to date too, and stays as it is.
    for s in group:
        touched = False
        for f in p.objects[s]['fields']:
            if f['type'] in (ONE, MANY) and f['mode'] is None and f['marker'] & (INPUT | OUTPUT) and not f['marker'] & SYNCED:
                out[base+f['marker_at']] |= SYNCED
                touched |= bool(f['marker'] & INPUT)
        if touched:
            out[base+p.objects[s]['flag_at']] &= ~STALE & 0xff
    # 2. The new identifiers.
    changed = list(fresh)
    for s, n in fresh.items():
        t = own(s)
        new = graft172.compact(n, t.end-t.start)
        demand(len(new) == t.end-t.start, 'an identifier of another width')
        out[base+t.start:base+t.end] = new
    # 3. A sketch support without a result: stale, and its plane as if never seen.
    for s in group:
        if p.kind(s) == 'SketchSupport' and not p.scopes(s):
            out[base+p.objects[s]['flag_at']] |= STALE
            changed.append(s)
            f = p.fields[s].get('GenerElts')
            if f and f['mode'] is None:
                t = next(t for t in p.objects[s]['tokens'] if t.role == 'operand' and f['at'] < t.start < f['marker_at'])
                number = graft172.compact(835, t.end-t.start)
                demand(len(number) == t.end-t.start, 'the identifier of the plane is too short for the start number')
                out[base+t.start:base+t.end] = number
                out[base+f['marker_at']] &= ~SYNCED & 0xff
    made, *_ = graft172.mark(bytes(out), changed)
    # A Boolean of two imported solids, or a mirror of one: nothing it takes in was edited, and never built it waits all the same (H-256).
    p = State.of(bytes(made))
    new = [s for s in p.features() if s in group and p.active(s) != 0 and not p.stale(s) and not p.scopes(p.target(s, 'ResultOUT')[0])]
    demand(changed or new, 'the feature has no dimension and no sketch of its own')
    if new:
        made, *_ = graft172.mark(bytes(made), [], never_built=new)
    demand(len(made) == len(raw), 'the length changed')
    if new:                                         # its inputs have nothing to wait for, as in the one feature CATIA left unbuilt
        again, made = State.of(bytes(made)), bytearray(made)
        for s in new:
            for f in again.objects[s]['fields']:
                if f['type'] in (ONE, MANY) and f['mode'] is None and f['marker'] & INPUT and not f['marker'] & SYNCED:
                    found = again.links[s]['links'].get(f['name'])
                    found = [again.target(s, f['name'])[0]] if not isinstance(found, list) else found
                    made_by = lambda t: again.links[t]['owner'] if again.kind(t) == 'Solid' and again.kind(again.links[t]['owner']) not in BODIES else t
                    if all(isinstance(t, int) and t in again.objects and not again.stale(t) and not again.stale(made_by(t)) for t in found):
                        made[base+f['marker_at']] |= SYNCED
        made = bytes(made)
    return made


# The public parts

def _facts(key):
    from tools import corpus187
    row = corpus187.parts()[key] if not _facts.held else _facts.held[key]
    raw = (ROOT/'work'/row['file']).read_bytes()
    try:
        p = State.of(raw)
    except (Refused, rows187.Stop, struct.error, IndexError, KeyError, ValueError):
        return key, None
    if p.part is None or p.history is None:
        return key, dict(unread=True, pending=p.part is not None and p.pending)
    out = dict(pending=p.pending, cls=p.pending_class(), states=Counter(p.states()), n=Counter())
    n = out['n']
    n['scopes'] = sum(map(len, p.history.values()))
    n['scopes of a row that is there'] = sum(len(v) for s, v in p.history.items() if s in p.objects)
    for s, name in p.open_inputs():
        why = p.reason(s, name)
        n['open input: '+(why or 'no reason')] += 1
        if not why:
            n['open input without a reason, at a '+('Solid' if p.kind(p.target(s, name)[0]) == 'Solid' else 'other kind')] += 1
    features = {}
    for s in p.features():
        solid = p.target(s, 'ResultOUT')[0]
        mine, on = p.scopes(solid), p.active(s)
        features[s] = on, bool(mine), max((x['second'] for x in mine), default=0), p.stale(s)
        if on is None or p.stale(s):
            continue
        before = p.target(s, 'ResultIN')[0]
        there = p.scopes(before)
        word = 'on' if on else 'off'
        what = f'{word}, the feature before has '+('a result' if there else 'none')
        n[what] += 1
        n[what+': has a result'] += bool(mine)
        if mine and there:
            n[what+': a result with the cells of the one before'] += any(set(a['nodes']) == set(b['nodes']) for a in mine for b in there)
    for s in p.features():
        if p.pending and p.stale(s) and p.active(s) == 1:
            n['pending feature that is on'] += 1
            n['pending feature that is on, with an older result'] += bool(features[s][1])
    solids = [s for s in p.objects if p.kind(s) == 'Solid' and any(x['shown'] for x in p.scopes(s))]
    if p.pending:
        main = p.links[p.part]['links'].get('MainTool')
        listed = p.links[main]['links'].get('_FtrList') if main in p.links else None
        results = [p.target(s, 'ResultOUT')[0] for s in listed if s in p.links] if isinstance(listed, list) else []
        results = [s for s in results if s is not None and p.scopes(s)]
        n['pending part with a result in its main body'] += bool(results)
        n['pending part that shows the last result of its main body'] += bool(results and results[-1] in solids)
        tip = p.links[p.part]['links'].get('CurrentFeature')
        if tip in p.objects:
            end = p.target(tip, 'ResultOUT')[0]
            n['pending part, current feature without a result'] += not (p.scopes(tip) or p.scopes(end))
            n['pending part, current feature read'] += 1
    err = p.failed()
    n['part object with __UpdateError, pending' if p.pending else 'part object with __UpdateError, up to date'] += p.part in err
    n['solid feature with __UpdateError, pending'] += sum(s in err and p.stale(s) for s in features)
    n['solid feature with __UpdateError, up to date'] += sum(s in err and not p.stale(s) for s in features)
    out['features'] = features
    out['count'], out['unsolved'] = p.doc.count, Counter()
    for sketch in p.unsolved():
        rows = [sketch, *(s for s in p.objects if p.links[s]['owner'] == sketch and p.kind(s) in ('SolveManager', 'SketchSupport'))]
        rows += [s for s in p.objects if p.links[s]['owner'] in rows[1:] and p.kind(s).startswith('2DAxis')]
        for s in rows:
            for f in p.objects[s]['fields']:
                if f['type'] in (ONE, MANY) and f['mode'] is None and f['marker'] & (INPUT | OUTPUT):
                    out['unsolved'][f"{p.kind(s)}.{f['name']} holds {f['operand']}, "+('synchronized' if f['marker'] & SYNCED else 'open')] += 1
    out['born'] = {o['third'] for o in p.objects.values() if 1e9 < o['third'] < 2e9}
    return key, out


_facts.held = None


def _start():
    from tools import corpus187
    _facts.held = corpus187.parts()


class Count:
    """Rows, designs and producers."""
    def __init__(self, held):
        self.held, self.rows, self.designs, self.producers = held, Counter(), defaultdict(set), defaultdict(set)
        self.by = defaultdict(Counter)          # what -> producer -> rows

    def add(self, what, key, n=1):
        if n:
            self.rows[what] += n
            self.by[what][self.held[key]['producer']] += n
            self.designs[what].add(self.held[key]['design_number'])
            self.producers[what].add(self.held[key]['producer'])

    def get(self, what):
        return [self.rows[what], len(self.designs[what]), len(self.producers[what])]

    def table(self, name='rows'):
        return {k: {name: a, 'designs': b, 'producers': c, 'outside_the_largest_producer': a-max(self.by[k].values())}
                for k in sorted(self.rows) for a, b, c in [self.get(k)]}


def recovery(a, b):
    """A pending save and the next save of that part, which is up to date: what became of what was pending."""
    from tools import corpus187
    held = corpus187.parts()
    p, q = (State.of((ROOT/'work'/held[k]['file']).read_bytes()) for k in (a, b))
    if p.history is None or q.history is None:
        return None
    last = max([x['second'] for v in p.history.values() for x in v]+[o['second'] for o in p.objects.values() if 1e9 < o['second'] < 2e9])
    later = sorted(x['second'] for v in q.history.values() for x in v if x['second'] > last)
    waiting = [s for s in p.features() if p.stale(s)]
    built = [s for s in waiting if s in q.objects and not q.stale(s)
             and max((x['second'] for x in q.scopes(q.target(s, 'ResultOUT')[0])), default=0)
             > max((x['second'] for x in p.scopes(p.target(s, 'ResultOUT')[0])), default=0)]
    sketches = p.unsolved()
    return dict(cls=p.pending_class(), gap=later[0]-last if later else None,
                same=set(p.objects) == set(q.objects) and all(p.objects[s].get('value') == q.objects[s].get('value') for s in p.objects),
                waiting=len(waiting), built=len(built), never=len(p.never_built()), never_then_built=sum(s in built for s in p.never_built()),
                sketches=len(sketches), solved=sum(s in q.objects and s not in q.unsolved() and not q.stale(s) for s in sketches),
                sketches_gone=sum(s not in q.objects for s in sketches))


def measure():
    from tools import corpus187
    held = corpus187.parts()
    held = {k: r for k, r in held.items() if r['release'] not in ('R15', 'R16', 'R17', 'R18', 'unknown')}
    with Pool(2, _start) as pool:
        facts = dict(pool.imap_unordered(_facts, sorted(held), chunksize=8))
    n, cls, states, kinds, start, read = Count(held), Count(held), Count(held), Count(held), Count(held), {}
    by_release = Count(held)
    for k in sorted(facts):
        f = facts[k]
        if f is None or f.get('unread'):
            n.add('parts whose face names do not read', k)
            continue
        read[k] = f
        n.add('parts read', k)
        by_release.add(held[k]['release'], k)
        for what, c in f['n'].items():
            n.add(what, k, c)
        if f['pending']:
            n.add('parts saved pending', k)
            cls.add(f['cls'], k)
        for what, c in f['unsolved'].items():
            start.add(what, k, c)
        for what, c in f['states'].items():
            states.add(what, k, c)
            kinds.add(what.split('|')[0], k)
            kinds.add(what.split('|')[0].split('.')[0], k)
    # Names of kinds and fields that fewer than three producers hold stay local.
    table = {w: states.get(w) for w in sorted(states.rows) if len(kinds.producers[w.split('|')[0]]) >= 3
             and len(kinds.producers[w.split('|')[0].split('.')[0]]) >= 3}
    # Next saves
    chain = Count(held)
    switch, fresh = Count(held), Count(held)     # fresh: features added since the save before, in a part saved pending
    got = []
    for a, b in dict.fromkeys(corpus187.pairs()):
        if a not in read or b not in read:
            continue
        x, y = read[a], read[b]
        chain.add(('pending' if x['pending'] else 'up to date')+', then '+('pending' if y['pending'] else 'up to date'), a)
        if y['pending']:
            for s, (on, has, _, stale) in y['features'].items():
                if s > x['count']:
                    fresh.add(('stale' if stale else 'up to date')+', '+('has a result' if has else 'no result'), b)
        for s, (on, has, second, stale) in x['features'].items():
            if s in y['features']:
                on2, has2, second2, _ = y['features'][s]
                if on == 0 and on2 == 1:
                    switch.add(('with' if has else 'without')+' a stored result, switched on: '+('built' if has2 and second2 > second else 'not built'), a)
                if on == 1 and on2 == 0:
                    switch.add('switched off: '+('has a result' if has2 else 'has none'), a)
        if x['pending'] and not y['pending']:
            r = recovery(a, b)
            if r:
                got.append((a, r))
    back = Count(held)
    for a, r in got:
        for what in ('all', r['cls']):
            back.add(what+': recoveries', a)
            back.add(what+': same rows and values, so nothing but the update', a, int(r['same']))
            for hours, word in ((8, '8 hours'), (72, '3 days')):
                back.add(f'{what}: first build more than {word} after the pending save', a, int(r['gap'] is not None and r['gap'] > hours*HOUR))
        for what in ('waiting', 'built', 'never', 'never_then_built', 'sketches', 'solved', 'sketches_gone'):
            back.add('objects: '+{'waiting': 'features pending', 'built': 'of them built in the next save', 'never': 'features never built',
                                  'never_then_built': 'of them built in the next save, never built before', 'sketches': 'sketches never solved',
                                  'solved': 'of them solved in the next save', 'sketches_gone': 'of them removed in the next save'}[what], a, r[what])
    # Designs that are copies of each other: half of their creation seconds in common.
    born = {}
    for a, _ in got:
        born.setdefault(held[a]['design_number'], set()).update(read[a]['born'])
    family = {d: d for d in born}
    for d in sorted(born):
        for e in sorted(born):
            if e < d and len(born[d] & born[e]) > .5*min(len(born[d]), len(born[e])):
                family[d] = family[e]
                break
    return dict(parts=n.table(), by_release=by_release.table('parts'), pending=cls.table('parts'), next_save=chain.table('pairs'),
                recoveries=back.table('count'), recovered_designs_without_copies=len(set(family.values())),
                switched=switch.table(), new_in_a_pending_save=fresh.table('features'),
                sketch_never_solved={k: v for k, v in start.table().items() if v['producers'] >= 3}, states=table)


def writers():
    """The states never seen in public parts, in what the writers of this repository make of the shipped parts."""
    from tools import editor156, graft172, sketch178
    shipped = {p.stem: p.read_bytes() for p in [*sorted((ROOT/'examples/features').glob('*.CATPart')),
                                                ROOT/'examples/native/K5_13.CATPart']}
    table = json.loads(RECORD.read_text())['states']
    out = {}
    def note(what, made, before):
        known = Counter()
        for raw in before:
            known.update(compare(raw, table)['never_seen'])
        row = out.setdefault(what, dict(parts=0, with_an_open_input_without_a_reason=0, such_inputs=0, with_a_new_state=0, never_seen={}))
        p = State.of(made)
        bare = sum(p.reason(*x) is None for x in p.open_inputs())
        row['with_an_open_input_without_a_reason'] += bool(bare)
        row['such_inputs'] += bare
        new = {k: n for k, n in compare(made, table)['never_seen'].items() if k not in known}
        row['parts'] += 1
        row['with_a_new_state'] += bool(new)
        for k in new:
            row['never_seen'][k] = row['never_seen'].get(k, 0)+1
    for name, raw in shipped.items():
        note('generated, up to date', raw, [])
        for item in [q for q in editor156.parameters(raw) if q.get('editable', True) and q['value'] and q['value'] > 1][:6]:
            try:
                note('pending edit', editor156.edit(raw, item['serial'], item['value']*1.01), [raw])
            except (editor156.Refused, KeyError):
                continue
        try:
            spec = State.of(raw)
            block = next(f['value'] for o in spec.objects.values() if o['kind'] == 'PRTSketch' for f in o['fields'] if f['name'] == 'MMAlias')
            note('a sketch scaled', sketch178.resize(raw, block, (1.5, .75))[0], [raw])
            note('a sketch given new corners', sketch178.polygon(raw, block, [(-70, -40), (70, -40), (90, 0), (70, 40), (-70, 40)])[0], [raw])
        except (ValueError, StopIteration):
            pass
        for other, donor in shipped.items():
            if other == name:
                continue
            count = State.of(raw).doc.count
            for feature, kind in graft172.features(graft172.read_regions(donor)[graft172.SPEC].payload):
                if kind == 'PRTSketch':
                    continue
                try:
                    made, _ = graft172.transplant(raw, donor, feature)
                except (ValueError, rows187.Stop):
                    continue
                note('transplant', made, [raw, donor])
                try:
                    note('transplant, settled', settle(made, count+1), [raw, donor])
                except (ValueError, StopIteration) as why:
                    out.setdefault('settle refused', Counter())[str(why)] += 1
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('state', 'compare'):
        sub.add_parser(name).add_argument('part', type=Path)
    s = sub.add_parser('settle')
    s.add_argument('part', type=Path)
    s.add_argument('output', type=Path)
    s.add_argument('--from', dest='first', type=int, required=True, help='serial of the first row that was moved in')
    sub.add_parser('measure')
    sub.add_parser('writers', help='what the writers of this repository make, against the record')
    args = parser.parse_args(argv)
    try:
        if args.command == 'measure':
            found = measure()
        elif args.command == 'writers':
            found = writers()
        elif args.command == 'settle':
            demand(not args.output.exists(), f'{args.output.name} exists')
            args.output.write_bytes(settle(args.part.read_bytes(), args.first))
            found = compare(args.output.read_bytes())
        else:
            found = (describe if args.command == 'state' else compare)(args.part.read_bytes())
    except Refused as why:
        parser.exit(2, f'refused: {why}\n')
    print(json.dumps(found, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
