"""H-189: what CATIA writes when a designer changes a part.

Two saves of one public part that follow each other are laid side by side.
Rows are matched by serial. The comparison is by meaning: names and not
dictionary indices, types and not their place in the table. It reads only.

    python3 -m tools.revisions189 classes     every pair, by what happened in it
    python3 -m tools.revisions189 added       what changes outside the new rows of an added feature
    python3 -m tools.revisions189 order       the canonical order of a save, and the two forms of a body
    python3 -m tools.revisions189 streams     the other streams, by name
    python3 -m tools.revisions189 transplant  the added feature moved with graft172, against CATIA
    python3 -m tools.revisions189 across      features of native parts moved into a shipped part by graft172 as it is
    python3 -m tools.revisions189 compare BEFORE AFTER     two parts

Counts are given as rows or pairs, designs, producers. Nothing here ran in CATIA.
"""
import argparse
from collections import Counter, defaultdict
import json
from multiprocessing import Pool
from pathlib import Path
import re
import struct
from unittest import mock

from catre.synchro import STALE, SYNCED
from tools import corpus187, rows172, rows187
from tools.older162 import Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h189.json'
BODIES = ('MechanicalTool', 'HybridBody')
BOXES = BODIES+('GSMTool', 'MechanicalPart')
SKETCH = ('PRTSketch', 'SolveManager', 'SketchSupport', '2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection')
ELEMENT = re.compile(r'2D|ConstraintDYS$')
# What CATIA derives when it builds: names of faces and edges, results, projected curves, defaults last used.
DERIVED = re.compile(r'Feature[A-Z]|Brp|ShortBrp|MfInput$|R\d|Imported|Solid$|MFparameter$|DefaultValuesBag$')
# Listed beside features in the tree, and no features: parameters and their sets.
PLAIN = ('String', 'ParameterSet', 'RelationSet', 'LENGTH', 'ANGLE', 'Real', 'Integer', 'Boolean')
# Values that count or date something and do not describe the part.
COUNTING = ('ShowNoShowStamp', 'LastReportName', 'CurrentResolveScopeInfo', 'ReportName', 'ReportNote')
NUMBERS = ('number', 'seen', 'ident', 'second', 'third', 'closing', 'order')
OWN = ('kind', 'role', 'flag', 'ident', 'second', 'third', 'key', 'value', 'magnitude')
LATE = ('R17', 'R18', 'unknown')


class Unread(ValueError):
    pass


def several(found):
    return found if isinstance(found, list) else [] if found is None else [found]


def serials(found):
    """Every serial a link names."""
    if isinstance(found, list):
        return [s for one in found for s in serials(one)]
    if isinstance(found, tuple):
        return serials(found[0])
    return [found] if isinstance(found, int) else []


class Save:
    """One save, every row read. `rows`: serial -> {what: value}."""
    def __init__(self, spec):
        try:
            self.doc = rows187.Spec(spec)
            self.read = [self.doc.row(i) for i in range(len(self.doc.spans))]
        except (Stop, struct.error, IndexError, KeyError, ValueError) as exc:
            raise Unread(getattr(exc, 'why', type(exc).__name__)) from exc
        self.count = self.doc.count
        self.rows = {o['serial']: self.flat(o, link, tokens) for o, link, _, tokens in self.read}

    @staticmethod
    def flat(o, link, tokens):
        out = {k: o[k] for k in OWN if o.get(k) is not None}
        out['closing'] = o.get('closing'), o.get('closing_number'), o.get('closing_byte')
        for f in o['fields']:
            n, v = f['name'], f['value']
            out['number', n] = f['operand']             # what stands in front of the marker
            out['marker', n] = f['marker']
            out['type', n] = f['type'], f['mode'], f['tag'], f.get('label')
            if v is not None:
                out['field', n] = bytes(v) if isinstance(v, (bytes, bytearray)) else v
        out['order'] = tuple(f['name'] for f in o['fields']), tuple(link['links'])
        if link['owner'] is not None:
            out['owner'] = link['owner']
        for n, found in link['links'].items():
            out['link', n] = found
            a, b = link['spans'][n]
            out['seen', n] = tuple(t.value for t in tokens if t.kind == 'ident' and a <= t.start < b)
        return out

    def kind(self, s):
        return self.rows[s]['kind'] if s in self.rows else None

    def link(self, s, name):
        return self.rows.get(s, {}).get(('link', name))

    def listed(self, s):
        return [t for t in several(self.link(s, '_FtrList')) if isinstance(t, int)]

    def part(self):
        found = [s for s in self.rows if self.kind(s) == 'MechanicalPart']
        return found[0] if len(found) == 1 else None

    def solid(self, s):
        """A feature that gives the body a new solid."""
        return self.link(s, 'ResultOUT') is not None and not self.kind(s).startswith('GSM') and self.kind(s) not in BOXES

    def below(self, tops):
        """tops and every row that hangs under one of them."""
        if not hasattr(self, 'kids'):
            self.kids = defaultdict(list)
            for s, row in self.rows.items():
                self.kids[row.get('owner')].append(s)
        out, todo = set(), list(tops)
        while todo:
            s = todo.pop()
            if s not in out:
                out.add(s)
                todo += self.kids[s]
        return out


class Change:
    """From save a to save b."""
    def __init__(self, a, b):
        self.a, self.b = a, b
        self.new = {s for s in b.rows if s not in a.rows}
        self.gone = {s for s in a.rows if s not in b.rows}
        self.rows = {}
        for s, x in a.rows.items():
            y = b.rows.get(s)
            if y is not None and x != y:
                self.rows[s] = {k: (x.get(k), y.get(k)) for k in {*x, *y} if x.get(k) != y.get(k)}

    def one_line(self):
        """Is b a later save of a? Not if the count falls, a low serial is new, or a row has become another kind."""
        return (self.b.count >= self.a.count and all(s > self.a.count for s in self.new)
                and not any('kind' in c for c in self.rows.values()))

    def features(self, side):
        """Features that came into the lists of the tree (side b), or left them (side a): serial -> list."""
        here, there = (self.b, self.a) if side == 'b' else (self.a, self.b)
        fresh, out = self.new if side == 'b' else self.gone, {}
        todo = [s for s in here.rows if here.kind(s) in BOXES and s not in fresh]
        while todo:
            box = todo.pop()
            for t in here.listed(box):
                if t in fresh and here.kind(t) not in PLAIN and t not in out:
                    out[t] = box
                    if here.kind(t) in BOXES:
                        todo.append(t)
        return out

    def meant(self, s):
        """What changed in a row, without numbers that count or date, and without marks of the update state."""
        out = {}
        for k, (u, v) in self.rows.get(s, {}).items():
            group, name = k if isinstance(k, tuple) else (k, None)
            if group in NUMBERS or name in COUNTING or name == 'VisuGraph':
                continue
            if k == 'flag' and (u ^ v) & ~0x0c == 0:
                continue
            if group == 'marker' and u is not None and v is not None and (u ^ v) & ~(SYNCED | STALE) == 0:
                continue
            out[k] = u, v
        return out

    def happened(self):
        """The sorts of change in this pair."""
        if not self.one_line():
            return {'another line'}
        a, b, out = self.a, self.b, set()
        came, left = self.features('b'), self.features('a')
        if came:
            out.add('features added')
        if left:
            out.add('features removed')
        for save, rows, tops in ((b, self.new, came), (a, self.gone, left)):
            inside = save.below(tops)
            for s in rows:
                if s in inside:
                    continue
                if DERIVED.match(save.kind(s)):
                    out.add('derived rows')
                    continue
                out.add('sketch rows' if ELEMENT.match(save.kind(s)) else 'other rows')
        for s in self.rows:
            k = a.kind(s)
            if k in BOXES:
                x, y = a.listed(s), b.listed(s)
                if [t for t in x if t in y] != [t for t in y if t in x]:
                    out.add('reordered')
            for what, (u, v) in self.rows[s].items():
                if what in (('field', 'ShowNoShowStamp'), ('field', 'VisuGraph')):
                    out.add('view')
                elif what == 'flag' and (u ^ v) & STALE or what[0] == 'marker' and u and v and (u ^ v) & SYNCED:
                    out.add('update state')
            if DERIVED.match(k):
                if self.meant(s):
                    out.add('derived rows')
                continue
            for what in self.meant(s):
                group, name = what if isinstance(what, tuple) else (what, None)
                if what == 'value':
                    out.add('values')
                elif name == 'NewActivity':
                    out.add('switched')
                elif k in SKETCH or ELEMENT.match(k):
                    if what == ('field', 'DataBloc'):
                        out.add('sketch geometry')
                elif k in BOXES+('MechanicalPartProperties',) and name in ('_FtrList', 'CurrentFeature', 'ResultIN', 'ResultOUT'):
                    pass
                else:
                    out.add('other fields')
        return out


CLASSES = (('another line', 'the later file is no later save of the earlier one'),
           ('features added and removed', ''), ('features added', ''), ('features removed', ''),
           ('switched', 'features switched on or off, or listed in another order'),
           ('sketch rows', 'rows of a sketch added or removed'), ('other rows', 'parameters, relations and the like'),
           ('sketch geometry', 'points and curves moved, no row added'), ('values', 'values of parameters only'),
           ('other fields', 'another field or link'), ('update state', ''), ('view', ''),
           ('derived rows', 'only what CATIA derives: names of faces, projected curves, default values'),
           ('nothing', 'only numbers, dates and the order of names'))


def largest(happened):
    if {'features added', 'features removed'} <= happened:
        return 'features added and removed'
    if 'reordered' in happened:
        happened = happened | {'switched'}
    return next((name for name, _ in CLASSES if name in happened), 'nothing')


DESIGN = ('features added', 'features removed', 'switched', 'reordered', 'sketch rows', 'other rows', 'sketch geometry',
          'values', 'other fields')


def clean(happened):
    """Features were added and nothing else was designed. What follows from it may differ."""
    return 'features added' in happened and not happened & set(DESIGN)-{'features added', 'other fields'}


# the dates and identifiers of a save

def stamps(change):
    """How identifiers and seconds move: counts."""
    a, b, out = change.a, change.b, Counter()
    plain = lambda save, k: [r[k] for r in save.rows.values() if r.get(k) and r[k] < 0xffffffff]
    top, last = max(plain(a, 'ident'), default=0), max(plain(a, 'second'), default=0)
    fresh = [s for s, c in change.rows.items() if 'ident' in c]
    for s in fresh+sorted(change.new):
        if not b.rows[s].get('ident'):
            continue
        sort = 'new row' if s in change.new else 'changed row'
        out[f'{sort}s with a new identifier'] += 1
        out[f'{sort}s with one above all earlier'] += b.rows[s]['ident'] > top
        out[f'{sort}s dated no earlier than the save before'] += b.rows[s].get('second', 0) >= last
    for s, c in change.rows.items():
        if 'value' in c:
            out['parameters with a new value'] += 1
            out['of them with a new identifier and second'] += 'ident' in c and 'second' in c
    return out


# the canonical order of a save

def order(save):
    """Is the dictionary in the order of first use, is the type table, and are the numbers of its documents sound?"""
    seen, tags, types, short = {}, [], save.doc.types, False
    for o, _, tokens, _ in save.read:
        short |= bool(o.get('opaque'))
        for t in tokens:
            if t.kind == 'word':
                seen.setdefault(t.value, len(seen))
        if o.get('tag') and o['tag'] <= len(types) and o['tag'] not in tags:
            tags.append(o['tag'])
    for _, _, _, tokens in save.read:
        for t in tokens:
            if t.kind == 'word':
                seen.setdefault(t.value, len(seen))
    numbers, documents = defaultdict(set), defaultdict(set)
    for number, body in types:
        numbers[number].add(body[2:18])
        documents[body[2:18]].add(number)
    first = save.read[0][0]['fields'] if save.read else []
    catalogues = {entry[0] for f in first if f['name'] == 'catalogLinks' for entry in f['value'] or []}
    return dict(short_rows=short, words_in_order=all(k == v for k, v in seen.items()),
                types_in_order=tags == list(range(1, len(types)+1)),
                one_number_per_document=all(len(v) == 1 for v in [*numbers.values(), *documents.values()]),
                numbers_apart_from_catalogues=not catalogues & set(numbers),
                numbers={body.hex(): min(n) for body, n in documents.items()},
                link_rows=sum(len(r['order'][1]) > 1 for r in save.rows.values()),
                links_in_field_order=sum(len(r['order'][1]) > 1 and
                                         tuple(n for n in r['order'][0] if n in r['order'][1]) == r['order'][1]
                                         for r in save.rows.values()))


def document_numbers(host, donor):
    """document -> the number its types have to carry in the host: the host's own, or the next free one.

    The number in front of a type record names the catalogue document of the type. It belongs to the part, and
    the entries of catalogLinks are counted in the same row of numbers.
    """
    known = {body[2:18]: n for n, body in host.doc.types}
    first = host.read[0][0]['fields']
    taken = set(known.values()) | {entry[0] for f in first if f['name'] == 'catalogLinks' for entry in f['value'] or []}
    out = {}
    for _, body in donor.doc.types:
        document = body[2:18]
        if document not in known:
            known[document] = max(taken, default=0)+1
            taken.add(known[document])
        out[document] = known[document]
    return out


def forms(save):
    """How a body holds its result and its sketches, for each of the two kinds of body."""
    out = Counter()
    for s, row in save.rows.items():
        k = row['kind']
        if k not in BODIES:
            continue
        listed = save.listed(s)
        solids = [t for t in listed if t in save.rows and save.solid(t)]
        if not solids:
            continue
        out[k, 'bodies with solids'] += 1
        found = save.link(s, 'ResultOUT')
        out[k, 'ResultOUT leads to', 'nothing' if found is None else 'the ResultOUT of the last feature'
            if found == (solids[-1], 'ResultOUT') else 'something else'] += 1
        for before, t in zip([None]+solids, solids):
            found = save.link(t, 'ResultIN')
            if before is not None:
                out[k, 'later features'] += 1
                out[k, 'ResultIN is the ResultOUT of the feature before'] += found == (before, 'ResultOUT')
            profile = save.link(t, 'Profile')
            for q in serials(save.link(profile, 'ProfileList')) if isinstance(profile, int) else []:
                if save.kind(q) != 'PRTSketch':
                    continue
                owner = save.rows[q].get('owner')
                out[k, 'sketches of features'] += 1
                out[k, 'sketch owned by', 'its feature' if owner == t else 'the body' if owner == s else 'another'] += 1
                if owner == s and q in listed:
                    here, there = listed.index(q), listed.index(t)
                    out[k, 'sketch in the list of the body', 'directly before' if here == there-1 else
                        'before' if here < there else 'behind'] += 1
    for s, row in save.rows.items():
        if row['kind'] == 'MechanicalPartProperties' and save.part():
            main, found = save.link(save.part(), 'MainTool'), save.link(s, 'ResultIN')
            out[save.kind(main), 'properties read', 'the body' if found == main else 'ResultOUT of the body'
                if found == (main, 'ResultOUT') else 'something else'] += 1
    return out


# what changes outside the new rows

def outside(change):
    """(where, what) -> True for everything that differs outside the new rows, and facts about the lists."""
    a, b, out = change.a, change.b, {}
    came = change.features('b')
    boxes = set(came.values())
    for s, c in change.rows.items():
        k = a.kind(s)
        where = ('part' if k == 'MechanicalPart' else 'list it came into' if s in boxes else 'another body or set' if k in BOXES
                 else 'properties' if k == 'MechanicalPartProperties' else 'default values' if k == 'DefaultValuesBag'
                 else 'another feature' if a.kind(a.rows[s].get('owner')) in BOXES else 'another row')
        for what in c:
            if what in ('order', 'closing'):
                continue
            group, name = what if isinstance(what, tuple) else (what, None)
            if where == 'default values' and name:
                what = (group, 'any field')
            elif where in ('another row', 'another feature') and name:
                what = (group, name if group == 'link' else 'any field')
            out[where, ' '.join(what) if isinstance(what, tuple) else what] = True
    solids = {s: box for s, box in came.items() if b.solid(s)}
    part = b.part()
    facts = Counter()
    for box in set(solids.values()):
        row = [s for s in b.listed(box) if s in b.rows and b.solid(s)]
        new = [s for s in row if s in solids]
        facts['lists with a new solid feature'] += 1
        if box in change.new:
            facts['the body is new too'] += 1
            continue
        facts['the new ones stand last among the solid features'] += row[-len(new):] == new
        first, at = new[0], row.index(new[0])
        if at:
            facts['there was a solid feature before'] += 1
            facts['the first new one takes the ResultOUT of the one before'] += b.link(first, 'ResultIN') == (row[at-1], 'ResultOUT')
        after = row[row.index(new[-1])+1:]
        if after and after[0] not in change.new:
            facts['inserted in front of an old feature'] += 1
            facts['that one now takes the result of the new one'] += b.link(after[0], 'ResultIN') == (new[-1], 'ResultOUT')
        if b.kind(box) == 'MechanicalTool':
            facts['new last feature in a MechanicalTool'] += row[-1] in new
            facts['ResultOUT of the body led to its result'] += row[-1] in new and \
                b.link(box, 'ResultOUT') == (row[-1], 'ResultOUT')
    if solids and part:
        facts['pairs with a new solid feature'] += 1
        facts['CurrentFeature is a new feature'] += b.link(part, 'CurrentFeature') in came
        facts['CurrentFeature is the last new solid feature of a list'] += b.link(part, 'CurrentFeature') in {
            [t for t in b.listed(box) if t in solids][-1] for box in set(solids.values())}
        facts['count is the highest serial'] += b.count == max(b.rows)
        facts['the first new serial is the old count and one'] += min(change.new) == a.count+1
        facts['serials left out among the new'] += max(change.new)-min(change.new)+1 != len(change.new)
    return out, facts


def other_acts(change):
    """Features switched on or off, and solid features removed: counts."""
    a, b, out = change.a, change.b, Counter()
    for s, c in change.rows.items():
        u, v = c.get(('field', 'NewActivity'), (None, None))
        if {u, v} == {0, 1} and a.kind(s) not in BOXES:
            out['features switched on or off'] += 1
            out['switched, and no other field or link of the row'] += set(change.meant(s)) == {('field', 'NewActivity')}
    gone = [s for s in change.gone if a.kind(a.rows[s].get('owner')) in BODIES and a.solid(s)]
    out['solid features removed'] = len(gone)
    for s, c in change.rows.items():
        was, now = c.get(('link', 'ResultIN'), (None, None))
        if isinstance(was, tuple) and was[0] in gone:
            while isinstance(was, tuple) and was[0] in gone:
                was = a.link(was[0], 'ResultIN')
            out['features behind a removed one'] += 1
            out['of them now on the result before it'] += was == now
    for s in gone:
        if a.kind(a.rows[s]['owner']) != 'MechanicalTool' or not isinstance(a.link(s, 'Profile'), int):
            continue
        for q in serials(a.link(a.link(s, 'Profile'), 'ProfileList')):
            if a.kind(q) == 'PRTSketch':
                out['sketches of features removed from a MechanicalTool'] += 1
                out['of them gone too'] += q in change.gone
    return out


# the display section, by the grammar of the neighbour project (cadmpeg, catia.md 7.4)

def display(save):
    """serial -> [(name, bytes)] in the order of the rows. Raises Unread where a byte is left over."""
    doc = save.doc
    r = rows172.Row(doc.data, doc.visual_at, len(doc.data), doc.words)

    def value(depth=0):
        v = r.byte()
        if v == 0x81:
            return
        if 0x83 <= v <= 0x86:
            r.compact()
        elif v == 0x87:
            r.real()
        elif v in (0x8c, 0x8f):
            if r.peek() in (0x01, 0xfe):
                r.p += 1
            else:
                words.append(r.word())          # an index of the dictionary: kept as the word
        elif v == 0x8d:
            for _ in range(r.compact()):
                value(depth+1)
        elif v == 0x8e:
            code = r.byte()
            r.p += r.uint() if code == 0xe5 else code-0xe6
            r.need(code == 0xe5 or 0xe8 <= code <= 0xfd, 'display value')
        elif v == 0xe5:
            r.p += r.uint()
        else:
            r.need(False, 'display value')

    try:
        end, out, words = r.frame(11), {}, []
        for o, _, _, _ in save.read:
            group = []
            for _ in range(r.compact()):
                name, start = r.word(), r.p
                words.clear()
                value()
                group.append((name, ' '.join(words).encode() or bytes(doc.data[start:r.p])))
            out[o['serial']] = group
        r.need(r.p == end, 'display section')
    except (Stop, IndexError, struct.error) as exc:
        raise Unread('display: '+getattr(exc, 'why', type(exc).__name__)) from exc
    return out


# the falsifiable test: the added feature moved with graft172

def donor_doc(spec):
    """A graft172.Doc read by rows187, which reads rows the older reader stops at. Rows without a frame get a blank
    identifier, and the type table is held as raw records, as graft172 expects."""
    from tools import graft172
    save = Save(spec)
    cut = save.doc
    if cut.inline:
        raise Unread('the types stand in the rows')
    r = rows187.Row(spec, cut.types_at+6, len(spec), cut.words)
    raw = []
    for _ in range(r.compact()):
        start = r.p
        r.compact()
        rows187.record(r)
        if r.peek() == 0xe5:
            rows187.record(r)
        else:
            r.p += 1
        r.p += 1
        raw.append(spec[start:r.p])
    cut.types = raw
    doc = graft172.Doc.__new__(graft172.Doc)
    doc.spec, doc.cut, doc.rows, doc.words = spec, cut, save.read, cut.words
    for o, _, _, _ in doc.rows:
        o.setdefault('ident', 0)
    doc.objects = {o['serial']: o for o, _, _, _ in doc.rows}
    doc.links = {o['serial']: link for o, link, _, _ in doc.rows}
    doc.index = {s: i for i, s in enumerate(doc.objects)}
    doc.owner = {s: link['owner'] for s, link in doc.links.items()}
    doc.kids = {}
    for s, owner in doc.owner.items():
        doc.kids.setdefault(owner, []).append(s)
    return doc


def moving(change):
    """The new features, what they own and every new row they lead to, as graft172.group gathers them."""
    b, chosen = change.b, set()
    todo = list(change.features('b'))
    while todo:
        s = todo.pop()
        if s in chosen:
            continue
        chosen.add(s)
        for t in [*b.below([s]), b.rows[s].get('owner'), *(t for k, v in b.rows[s].items()
                                                           if k[0] == 'link' for t in serials(v))]:
            if t in change.new and t not in chosen:
                todo.append(t)
    return sorted(chosen)


def transplant(before, after):
    """`before` with the rows CATIA added, moved there from `after` by graft172.append on specifications alone.

    Everything outside the new rows is bound by serial, which is right because both are saves of one part. So
    what this tests is what the writer does to the host, and not how it finds a counterpart.
    Returns the specification and donor serial -> new serial.
    """
    from tools import graft172, k24, pending149
    host, donor = donor_doc(before), donor_doc(after)
    change = Change(Save(before), Save(after))
    chosen = moving(change)
    graft172.demand(chosen, 'no feature was added')
    bound = {s: s for s in host.objects if s in donor.objects}
    speak = {host.part(): host.part(), **{s: s for s in set(change.features('b').values()) if s in bound}}
    for s in speak:
        # A list the host leaves empty or a link it lacks is no place to enter a row. It is left and counted.
        donor.links[s]['links'] = {n: v for n, v in donor.links[s]['links'].items()
                                   if n in host.links[s]['links'] and host.links[s]['links'][n] != []}
    top = max((o['ident'] for o in host.objects.values() if o['ident'] < 0xffffffff), default=0)
    with mock.patch.object(k24, 'assemble', lambda regions, edits: edits[graft172.SPEC]), \
            mock.patch.object(pending149, 'Part', lambda raw: mock.Mock(product_ident=top)):
        made, serial, _ = graft172.append(b'', None, host, donor, chosen, bound, {}, speak)
    return made, {s: serial[s] for s in chosen}


def meaning(row, where):
    """A row without numbers and marks, its links led through `where`."""
    def led(found):
        if isinstance(found, list):
            return [led(one) for one in found]
        if isinstance(found, tuple):
            return led(found[0]), found[1]
        return where.get(found, found) if isinstance(found, int) else 'described'

    out = {}
    for k, v in row.items():
        group, name = k if isinstance(k, tuple) else (k, None)
        if group in NUMBERS or name in COUNTING:
            continue
        if k == 'owner' or group == 'link':
            v = led(v)
        elif k == 'flag':
            v &= ~0x0c
        elif group == 'marker':
            v &= ~(SYNCED | STALE)
        out[k] = v
    return out


def sort_of(kind, what, want, got):
    """What a difference is about, without the names of a hundred default values."""
    group, name = what if isinstance(what, tuple) else (what, None)
    if kind == 'DefaultValuesBag':
        return 'default values last used'
    if name == 'VisuGraph':
        return 'the field VisuGraph, a mark of the display'
    if name == 'catalogLinks':
        return 'the list of catalogues in the first row'
    if name in ('ExternalPartInputs', 'BodyForExternalReferences'):
        return f'{kind} {name}'
    if name == '_FtrList':
        if want and got and group == 'link' and sorted(serials(want)) == sorted(serials(got)):
            return f'{kind} _FtrList, the same entries in another order'
        return f'{kind} _FtrList, entries'
    return f'{kind} {name or group}'


def against(host, made, native, moved):
    """Object by object. Left: what differs between the made part and CATIA's. Done: what CATIA changed outside the
    new rows and the made part has too. Each as sort -> rows."""
    left, done, out = Counter(), Counter(), Counter()
    for s, row in native.rows.items():
        if s not in host.rows and s not in moved:
            out['new rows that belong to no new feature'] += 1
            continue
        want, got = meaning(row, moved), meaning(made.rows[moved.get(s, s)], {})
        wrong = {k for k in {*want, *got} if want.get(k) != got.get(k)}
        where = 'moved rows' if s in moved else 'rows of the host'
        out[where] += 1
        out[where+' as CATIA wrote them'] += not wrong
        kind = row['kind']
        left.update({where+': '+sort_of(kind, k, want.get(k), got.get(k)) for k in wrong})
        if s in host.rows:
            was = meaning(host.rows[s], {})
            changed = {k for k in {*want, *was} if want.get(k) != was.get(k)}
            out['rows of the host CATIA changed'] += bool(changed)
            out['of them as CATIA wrote them here'] += bool(changed) and not wrong
            out['rows of the host only the transplant changed'] += bool(wrong) and not changed
            done.update({sort_of(kind, k, want.get(k), was.get(k)) for k in changed-wrong})
    return out, left, done


# surveys

def _pair(job):
    key, other, todo = job
    try:
        change = Change(Save(corpus187.spec(key)), Save(corpus187.spec(other)))
    except Unread as stop:
        return key, other, dict(unread=str(stop))
    happened = change.happened()
    out = dict(happened=sorted(happened))
    if 'another line' in happened:
        return key, other, out
    out['stamps'] = stamps(change)
    came, left = change.features('b'), change.features('a')
    out['came'] = Counter(change.b.kind(s) for s in came)
    out['left'] = Counter(change.a.kind(s) for s in left)
    words = lambda save: save.doc.words
    out['words'] = ('same' if words(change.a) == words(change.b) else 'another order'
                    if set(words(change.a)) == set(words(change.b)) else 'other words')
    out['fields in another order'] = any('order' in c for c in change.rows.values())
    a, b = change.a.doc.types, change.b.doc.types
    numbers = [{body[2:18]: n for n, body in t} for t in (a, b)]
    out['numbers'] = [sum(numbers[0][d] == numbers[1][d] for d in numbers[0] if d in numbers[1]),
                      sum(d in numbers[1] for d in numbers[0])]
    out['facts'] = other_acts(change)
    if came:
        out['outside'], facts = outside(change)
        out['facts'] = out['facts']+facts
    return key, other, out


def spread(held, found):
    """rows or pairs, designs, producers of a list of keys."""
    return [len(found), len({held[k]['design_number'] for k in found}), len({held[k]['producer'] for k in found})]


def _pairs():
    held = corpus187.parts()
    known = {k for k, r in held.items() if r['release'] not in LATE}
    return held, sorted({(a, b, None) for a, b in corpus187.pairs() if a in known and b in known})


def survey():
    """classes and added in one run."""
    held, jobs = _pairs()
    with Pool(2) as pool:
        got = pool.map(_pair, jobs, chunksize=8)
    read = [(a, out) for a, _, out in got if 'unread' not in out]
    table, sorts, words, moved = defaultdict(list), defaultdict(list), defaultdict(list), Counter()
    where, facts, kinds, numbers = defaultdict(list), defaultdict(list), defaultdict(list), [0, 0]
    release = defaultdict(list)
    of_stamps, cleans, cf = defaultdict(list), [], Counter()
    for a, out in read:
        happened = set(out['happened'])
        name = largest(happened)
        table[name].append(a)
        release[held[a]['release'], name].append(a)
        for one in happened:
            sorts[one].append(a)
        if name == 'another line':
            continue
        if len(happened & set(DESIGN)) > 1:
            sorts['two or more of these at once'].append(a)
        words[out['words']].append(a)
        words['fields of some row in another order'] += [a]*out['fields in another order']
        numbers[0] += out['numbers'][0]
        numbers[1] += out['numbers'][1]
        for k, v in out['stamps'].items():
            moved[k] += v
        if name == 'values':
            for k, v in out['stamps'].items():
                of_stamps[k] += [a]*v
        for k in out['came']:
            kinds['added', k].append(a)
        for k in out['left']:
            kinds['removed', k].append(a)
        for k, v in out.get('facts', {}).items():
            facts[k] += [a]*v
        if clean(happened):
            cleans.append(a)
            for k in out['outside']:
                where[k].append(a)
    say = lambda d: {k if isinstance(k, str) else ' · '.join(k): spread(held, v) for k, v in
                     sorted(d.items(), key=lambda kv: -len(kv[1]))}
    public = lambda d: {k: v for k, v in say(d).items() if v[2] >= 3}
    return dict(pairs=len(jobs), read=spread(held, [a for a, _ in read]), classes=say(table), sorts=say(sorts), words=say(words),
                by_release={r: {n: len(v) for (q, n), v in release.items() if q == r} for r in sorted({r for r, _ in release})},
                numbers_of_documents_kept=numbers, stamps=dict(moved), stamps_values_only=say(of_stamps),
                kinds=public(kinds), facts=say(facts), clean_pairs=spread(held, cleans), outside=public(where))


def rules(save, o, f):
    """rule -> (kept, asked) for one save."""
    get = lambda *k: f.get(k, 0)
    out = {'the type table is in the order of first use': (o['types_in_order'], 1),
           'a document has one number, and no catalogue has it': (
               o['one_number_per_document'] and o['numbers_apart_from_catalogues'], 1)}
    if not o['short_rows']:
        out['the dictionary is in the order of first use'] = o['words_in_order'], 1
    h, m = 'HybridBody', 'MechanicalTool'
    out['HybridBody: no ResultOUT'] = get(h, 'ResultOUT leads to', 'nothing'), get(h, 'bodies with solids')
    out['HybridBody: the feature owns its sketch'] = get(h, 'sketch owned by', 'its feature'), get(h, 'sketches of features')
    out['HybridBody: the properties read the body'] = get(h, 'properties read', 'the body'), \
        sum(v for k, v in f.items() if k[:2] == (h, 'properties read'))
    out['MechanicalTool: ResultOUT leads to the ResultOUT of the last feature'] = \
        get(m, 'ResultOUT leads to', 'the ResultOUT of the last feature'), get(m, 'bodies with solids')
    out['MechanicalTool: the body owns the sketch'] = get(m, 'sketch owned by', 'the body'), get(m, 'sketches of features')
    out['MechanicalTool: the properties read ResultOUT of the body'] = get(m, 'properties read', 'ResultOUT of the body'), \
        sum(v for k, v in f.items() if k[:2] == (m, 'properties read'))
    out['a later feature takes the ResultOUT of the one before'] = tuple(
        get(h, k)+get(m, k) for k in ('ResultIN is the ResultOUT of the feature before', 'later features'))
    return out


def _one(key):
    try:
        save = Save(corpus187.spec(key))
    except Unread:
        return key, None, None, None
    o, f = order(save), forms(save)
    try:
        o['display_read'] = len(display(save)) == len(save.rows)
    except Unread:
        o['display_read'] = False
    return key, o, f, rules(save, o, f)


def singles():
    """order and forms, on one save of every design."""
    held = {k: r for k, r in corpus187.parts().items() if r['release'] not in LATE}
    last = {held[k]['design_number']: k for k in sorted(held)}
    with Pool(2) as pool:
        got = [g for g in pool.map(_one, sorted(last.values()), chunksize=8) if g[1]]
    lines, body, numbers = defaultdict(list), defaultdict(list), defaultdict(Counter)
    halves = {half: defaultdict(lambda: [0, 0, set(), set()]) for half in ('producers of odd number', 'producers of even number')}
    for k, _, _, kept in got:
        for rule, (right, asked) in kept.items():
            line = halves['producers of even number' if held[k]['producer'] % 2 == 0 else 'producers of odd number'][rule]
            if asked:
                line[0] += right
                line[1] += asked
                line[2].add(held[k]['design_number'])
                line[3].add(held[k]['producer'])
    for k, o, f, _ in got:
        late = 'R19, R20' if held[k]['release'] in ('R19', 'R20') else 'R21 and later'
        lines[late, 'parts'].append(k)
        for name in ('words_in_order', 'types_in_order', 'one_number_per_document', 'numbers_apart_from_catalogues', 'display_read'):
            lines[late, name] += [k]*o[name]
        lines[late, 'words out of order without a short row'] += [k]*(not o['words_in_order'] and not o['short_rows'])
        lines[late, 'link rows with two or more'] += [k]*o['link_rows']
        lines[late, 'links in the order of the fields'] += [k]*o['links_in_field_order']
        for d, n in o['numbers'].items():
            numbers[d][n] += 1
        for name, n in f.items():
            body[name] += [k]*n
    say = lambda d: {' · '.join(map(str, k)): spread(held, v) for k, v in sorted(d.items(), key=lambda kv: str(kv[0]))}
    later = [(k, o['numbers']) for k, o, _, _ in got if held[k]['release'] not in ('R19', 'R20')]
    two = [(x, y) for i, (_, x) in enumerate(later) for _, y in later[i+1:]]
    clash = sum(any(x[d] != y[d] for d in x if d in y) for x, y in two)
    common = sorted(numbers.items(), key=lambda kv: -sum(kv[1].values()))[:7]
    return dict(rules={h: {r: [a, b, len(c), len(d)] for r, (a, b, c, d) in v.items()} for h, v in halves.items()},
                order=say(lines), forms=say(body), two_designs_number_a_common_document_differently=[clash, len(two)], numbers={d: {str(n): c for n, c in v.most_common(6)} for d, v in common})


def _streams(job):
    from tools import profile98
    key, other, files = job
    try:
        happened = Change(Save(corpus187.spec(key)), Save(corpus187.spec(other))).happened()
    except Unread:
        return None
    name = 'features added, clean' if clean(happened) else largest(happened)
    if name not in ('features added, clean', 'values', 'nothing'):
        return None
    sides = []
    for path in files:
        found = defaultdict(list)
        try:
            for e in profile98.catalog((corpus187.WORK/path).read_bytes())[0]:
                found[e['type']].append(e['payload'])
        except (ValueError, IndexError, KeyError, struct.error, OSError):
            return None
        sides.append(found)
    a, b = sides
    return key, name, {t: 'new' if t not in a else 'gone' if t not in b else 'same' if a[t] == b[t] else 'same length'
                       if [*map(len, a[t])] == [*map(len, b[t])] else 'changed' for t in {*a, *b} if t}


def streams():
    held, jobs = _pairs()
    with Pool(2) as pool:
        got = [g for g in pool.map(_streams, [(a, b, (held[a]['file'], held[b]['file'])) for a, b, _ in jobs], chunksize=8) if g]
    out = defaultdict(lambda: defaultdict(list))
    for key, name, states in got:
        out[name]['pairs', ''].append(key)
        for t, state in states.items():
            out[name][t, state].append(key)
    clear = {n: {t for (t, _), v in d.items() if spread(held, v)[2] >= 3} for n, d in out.items()}
    return {n: {t: {s: spread(held, v) for (q, s), v in d.items() if q == t} for t in sorted(clear[n])} for n, d in out.items()}


REASONS = ('does not read', 'stand directly in a body', 'has no name to find it by', 'holds the identifier', 'one is needed',
           'product node is not read', 'container does not read', 'owned from outside', 'one part object', 'identifier of the donor')


def as_it_stands(a, b, feature):
    """What tools.graft172.transplant says to the two files as they are. Names of a part stay out of the answer."""
    from tools import graft172
    doc, named = Save(rows172.specification(b)), ''
    name = doc.rows[feature].get(('field', 'MMAlias'))
    if not isinstance(name, str) or not name:
        named = 'has no name of its own, and apart from that: '
    try:
        # CATIA gives a feature no MMAlias until somebody renames it, so the tool cannot find it. It is told here.
        with mock.patch.object(graft172.Doc, 'find', lambda self, _: feature):
            graft172.transplant(a, b, name or '-')
    except Exception as stop:
        return named+next((r for r in REASONS if r in str(stop)), type(stop).__name__)
    return named+'made'


def _bench(job):
    from tools import graft172
    key, other, files = job
    x, y = corpus187.spec(key), corpus187.spec(other)
    try:
        a, b = Save(x), Save(y)
    except Unread:
        return None
    change = Change(a, b)
    if not clean(change.happened()):
        return None
    solids = [s for s in change.features('b') if b.solid(s)]
    try:
        plain = as_it_stands(*((corpus187.WORK/f).read_bytes() for f in files), solids[0]) if len(solids) == 1 else None
        made, moved = transplant(x, y)
        made = Save(made)
    except (Unread, graft172.Refused, Stop) as stop:
        return key, str(stop), None
    shown, kept = Counter(), None
    try:
        now, was, here = display(b), display(a), display(made)
        for s in moved:
            shown[b.kind(s), ' '.join(n+'='+v.hex() for n, v in sorted(now[s])) or 'nothing'] += 1
        kept = [sum(sorted(now[s]) == sorted(was[s]) for s in a.rows if s in now), sum(s in now for s in a.rows),
                sum(sorted(here[moved[s]]) == sorted(now[s]) for s in moved), len(moved)]
    except Unread:
        pass
    return key, None, (against(a, made, b, moved), plain, shown, kept)


def bench():
    """Every clean pair of R21 and later."""
    held, jobs = _pairs()
    jobs = [(a, b, (held[a]['file'], held[b]['file'])) for a, b, _ in jobs if held[a]['release'] not in ('R19', 'R20')]
    with Pool(2) as pool:
        got = [g for g in pool.map(_bench, jobs, chunksize=4) if g]
    refused, total, plain, kept = defaultdict(list), Counter(), defaultdict(list), [0]*4
    left, done, tried, whole, shown = defaultdict(list), defaultdict(list), [], [], defaultdict(list)
    left_rows = Counter()
    for key, stop, found in got:
        if stop:
            refused[re.sub(r'^.* (names|holds|leads)', r'a row \1', stop)].append(key)
            continue
        (counts, wrong, right), said, look, same = found
        tried.append(key)
        total.update(counts)
        whole += [key]*(not wrong)
        kept = [x+y for x, y in zip(kept, same or kept and [0]*4)]
        left_rows.update(wrong)
        for k in wrong:
            left[k].append(key)
        for k in right:
            done[k].append(key)
        for k, n in look.items():
            shown[k] += [key]*n
        if said:
            plain[said].append(key)
    say = lambda d: {k if isinstance(k, str) else ' · '.join(k): spread(held, v) for k, v in
                     sorted(d.items(), key=lambda kv: -len(kv[1]))}
    public = lambda d: {k: v for k, v in say(d).items() if v[2] >= 3}
    rare = lambda d: sum(spread(held, v)[2] < 3 for v in d.values())
    return dict(tried=spread(held, tried), refused=say(refused), rows=dict(total), nothing_left=spread(held, whole),
                left=public(left), left_rows={k: left_rows[k] for k in public(left)},
                left_rows_of_other_sorts=sum(n for k, n in left_rows.items() if k not in public(left)), left_sorts_of_fewer_than_three_producers=rare(left), done=public(done),
                graft172_as_it_stands=say(plain), display_entries=dict(zip(
                    ('old rows with the same display', 'old rows', 'moved rows with CATIA\'s display', 'moved rows'), kept)),
                display_of_new_rows=public(shown))


def _across(job):
    """Features of one native part moved into a shipped part by graft172 as it is: what the result keeps."""
    from tools import graft172
    key, path, host = job
    try:
        save = Save(corpus187.spec(key))
    except Unread:
        return None
    main = save.link(save.part(), 'MainTool') if save.part() else None
    out, donor = Counter(), (corpus187.WORK/path).read_bytes()
    for feature in [f for f in save.listed(main) if f in save.rows and save.solid(f)][:4]:
        out['features'] += 1
        try:
            with mock.patch.object(graft172.Doc, 'find', lambda self, _: feature):
                made, _ = graft172.transplant(host, donor, '-')
            made = Save(rows172.specification(made))
        except Exception as stop:
            out['refused: '+next((r for r in REASONS if r in str(stop)), type(stop).__name__)] += 1
            continue
        out['made'] += 1
        for rule, (kept, asked) in rules(made, order(made), forms(made)).items():
            out['breaks: '+rule] += kept != asked
    return key, save.kind(main), out


def across(most=150_000):
    """graft172 as it is: the first four features of one R21 save per design, into the shipped plate K14."""
    held = corpus187.parts(['R21'], most=most)
    last = {held[k]['design_number']: k for k in sorted(held)}
    host = (ROOT/'examples/features/K14_through.CATPart').read_bytes()
    with Pool(2) as pool:
        got = [g for g in pool.map(_across, [(k, held[k]['file'], host) for k in sorted(last.values())], chunksize=8) if g and g[2]]
    out = defaultdict(lambda: defaultdict(list))
    for key, body, counts in got:
        for k, n in counts.items():
            if n:
                out[f'donor body {body}'][k] += [key]*n
    return {b: {k: spread(held, v) for k, v in sorted(d.items())} for b, d in out.items()}


def compare(before, after):
    change = Change(Save(before), Save(after))
    happened = change.happened()
    return dict(happened=sorted(happened), largest=largest(happened), rows_new=len(change.new), rows_gone=len(change.gone),
                rows_changed=len(change.rows), rows_that_mean_something_else=sum(bool(change.meant(s)) for s in change.rows),
                stamps=dict(stamps(change)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('classes', 'added', 'order', 'streams', 'transplant', 'across', 'compare'))
    parser.add_argument('files', nargs='*', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'compare':
        if len(args.files) != 2:
            parser.error('two parts are needed')
        out = compare(*(rows172.specification(f.read_bytes()) for f in args.files))
    elif args.command in ('classes', 'added'):
        out = survey()
        mine = ('kinds', 'facts', 'clean_pairs', 'outside')
        out = {k: v for k, v in out.items() if (k in mine) == (args.command == 'added')}
    else:
        out = dict(order=singles, streams=streams, transplant=bench, across=across)[args.command]()
    print(json.dumps(out, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
