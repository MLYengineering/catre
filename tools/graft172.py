"""H-172: move a feature from one part into another, in the specification.

A feature of a donor part is a group of rows: the feature object, what it
owns, and what it needs that the host has no counterpart for, such as its
sketch. The group is written again behind the rows of the host with new
serials, identifiers, type tags and dictionary indices. What the group
refers to outside itself is bound to the host: the part, the body, a
reference plane, the result of the feature before it, or an object of the
same kind and name.

Only the specification changes. Solid and display stay those of the host.
The new feature is marked as pending, so that CATIA would build it at
Update. Whether CATIA does has not been tested. Every part made here is a
candidate.

A row that does not read to its last byte, or a reference that finds no
counterpart, stops the transplant. Nothing is guessed.
"""
import argparse
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import re
from struct import pack, pack_into, unpack_from

from catre.check_document import read_regions
from catre.synchro import STALE, SYNCED
from tools import rows172
from tools.older162 import Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h172.json'
SPEC, PRODUCT = 16, 12
PLANES = ('xy-plane', 'yz-plane', 'zx-plane')
BODIES = ('MechanicalTool', 'HybridBody')


class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


def compact(n, like=None):
    """A number in the shortest form, or in five bytes where the original stood in five."""
    if like == 5 or n >= 5120:
        return b'\x80'+pack('<I', n)
    return bytes([0x81+n]) if n < 80 else bytes([0xd1+n//256, n % 256])


def word_ref(k):
    return bytes([0x34+k]) if k < 202 else b'\x32'+pack('<I', k+1)


def entry(text):
    """A word as the dictionary holds it: up to 48 bytes behind a length byte, longer ones behind 00 and four bytes.

    A length byte of 32 or more would read as the index of another word. Corpus found the boundary in H-192.
    """
    raw = text.encode('utf8')
    return (bytes([len(raw)+1]) if len(raw) < 0x31 else b'\0'+pack('<I', len(raw)))+raw


def catalogue(record):
    """The catalogue a type record belongs to: the bytes behind its number that name the catalogue document."""
    return bytes(record[3:19])


def numbering(doc):
    """catalogue -> the number it has in a part, and every number the part has given (H-188 of Corpus)."""
    known = {}
    for record in doc.cut.types:
        demand(len(record) > 19 and record[1] == 0xe5 and 0x81 <= record[0] < 0xd1, 'a type record is not in its plain form')
        known.setdefault(catalogue(record), record[0])
    taken = set(known.values())
    for f in doc.rows[0][0]['fields']:
        if f['name'] == 'catalogLinks' and isinstance(f['value'], list):
            taken |= {0x81+entry[0] for entry in f['value'] if isinstance(entry, tuple) and isinstance(entry[0], int) and entry[0] < 80}
    return known, taken


def _rows(spec, form):
    cut = form(spec)
    return cut, [cut.row(i) for i in range(len(cut.spans))]


@lru_cache(maxsize=8)
def _kept(spec):
    """The rows for a writer. One transplant reads the same bytes several times, and no writer changes what comes back. Readers
    do, so they get rows of their own."""
    return _rows(spec, rows172.Spec)


class Doc:
    """A specification with every row read. form: the reader of its rows, tools.rows187.Spec where it is only read."""
    def __init__(self, spec, form=rows172.Spec):
        try:
            self.spec = spec
            self.cut, self.rows = _kept(bytes(spec)) if form is rows172.Spec else _rows(spec, form)
        except (Stop, IndexError) as exc:
            raise Refused('a row does not read: '+getattr(exc, 'why', type(exc).__name__)) from exc
        self.words = self.cut.words
        self.objects = {o['serial']: o for o, _, _, _ in self.rows}
        self.links = {o['serial']: link for o, link, _, _ in self.rows}
        self.index = {o['serial']: i for i, (o, _, _, _) in enumerate(self.rows)}
        # CATIA leaves gaps where it removed rows (H-183). The count is the highest serial ever given.
        demand(list(self.objects) == sorted(self.objects) and len(self.objects) == len(self.rows)
               and max(self.objects) <= self.cut.count, 'serials do not rise, or pass the count of the part')
        self.owner = {s: link['owner'] for s, link in self.links.items()}
        self.kids = {}
        for s, owner in self.owner.items():
            self.kids.setdefault(owner, []).append(s)

    def alias(self, serial):
        for f in self.objects[serial]['fields']:
            if f['name'] == 'MMAlias' and isinstance(f['value'], str) and f['value']:
                return f['value']
        return None

    def called(self, serial):
        o = self.objects[serial]
        return self.alias(serial) or o['role']

    def below(self, serial):
        out, todo = [], [serial]
        while todo:
            s = todo.pop()
            out.append(s)
            todo.extend(self.kids.get(s, ()))
        return out

    def find(self, name):
        found = [s for s in self.objects if self.alias(s) == name]
        demand(len(found) == 1, f'{len(found)} objects are called {name!r}')
        return found[0]

    def part(self):
        found = [s for s, o in self.objects.items() if o['kind'] == 'MechanicalPart']
        demand(len(found) == 1, 'one part object is needed')
        return found[0]

    def serials(self, found):
        """Every serial a link value names."""
        if isinstance(found, list):
            return [s for one in found for s in self.serials(one)]
        if isinstance(found, tuple):
            return self.serials(found[0])
        return [found] if isinstance(found, int) else []


def several(feature):
    """One name, or the names of features that follow each other in the donor and move together."""
    return [feature] if isinstance(feature, str) else list(feature)


def group(donor, *features):
    """The serials that move with one feature or several, and donor serial -> what it has to be bound to in the host."""
    body = donor.owner[features[0]]
    demand(body is not None and donor.objects[body]['kind'] in BODIES and all(donor.owner[f] == body for f in features), 'the feature has to stand directly in a body')
    part = donor.part()
    chosen, outside = {s for f in features for s in donor.below(f)}, {body: ('body',), part: ('part',)}
    again = True
    while again:
        again = False
        for s in sorted(chosen):
            for name, found in donor.links[s]['links'].items():
                for t in donor.serials(found):
                    if t in chosen or t in outside:
                        continue
                    o = donor.objects.get(t)
                    demand(o is not None, f'a link of {donor.called(s)} names no object')
                    if t == part:
                        outside[t] = ('part',)
                    elif t == body:
                        outside[t] = ('body',)
                    elif o['kind'] == 'GSMPlane' and o['role'] in PLANES:
                        outside[t] = ('plane', o['role'])
                    elif name == 'ResultIN' and s == features[0]:
                        outside[t] = ('previous',)
                    elif donor.owner[t] == body and o['kind'] == 'PRTSketch':
                        # A sketch stands in the body beside its feature. It moves along.
                        chosen.update(donor.below(t))
                        again = True
                    elif donor.alias(t):
                        outside[t] = ('named', o['kind'], donor.alias(t))
                    else:
                        raise Refused(f'{donor.called(s)}.{name} leads to {o["kind"]} {o["role"]}, '
                                      'which is outside the feature and has no name to find it by in the host')
    for s in chosen:
        owner = donor.owner[s]
        demand(owner in chosen or owner == body, f'{donor.called(s)} is owned from outside the feature')
    return sorted(chosen), outside


def last_result(doc, body):
    """The feature of a body whose result nothing has taken yet: the last in its list that has one.

    Not the current feature of the part. CATIA leaves that at an earlier feature in parts it built (H-177).
    """
    listed = doc.links[body]['links'].get('_FtrList')
    found = [s for s in (listed if isinstance(listed, list) else []) if isinstance(s, int)
             and 'ResultOUT' in doc.links[s]['links']]
    return found[-1] if found else None


def takers(doc):
    """For every feature result: the features that take it as their input."""
    out = {}
    for s, link in doc.links.items():
        found = link['links'].get('ResultIN')
        if isinstance(found, tuple) and isinstance(found[0], int) and doc.objects[s]['kind'] != 'MechanicalPartProperties':
            out.setdefault(found[0], []).append(s)
    return out


def bind(host, outside):
    """donor serial -> host serial for everything the group refers to outside itself."""
    part = host.part()
    main = host.links[part]['links'].get('MainTool')
    current = host.links[part]['links'].get('CurrentFeature')
    demand(isinstance(main, int) and isinstance(current, int), 'the host has no main body or no current feature')
    last = last_result(host, main)
    out = {}
    for t, how in outside.items():
        if how[0] == 'part':
            out[t] = part
        elif how[0] == 'body':
            out[t] = main
        elif how[0] == 'previous':
            out[t] = last if last is not None else current
        elif how[0] == 'plane':
            found = [s for s, o in host.objects.items() if o['kind'] == 'GSMPlane' and o['role'] == how[1]]
            demand(len(found) == 1, f'the host has no single {how[1]}')
            out[t] = found[0]
        else:
            found = [s for s, o in host.objects.items() if o['kind'] == how[1] and host.alias(s) == how[2]]
            demand(len(found) == 1, f'the host has {len(found)} objects {how[1]} called {how[2]!r}, one is needed')
            out[t] = found[0]
    return out, main, current


def names(host, donor, chosen, body, rename=None):
    """old name -> new name for what will stand directly in the body: the feature and its sketch.

    A name the host already has there gets the next free number behind it, as CATIA would not allow two.
    """
    rename = dict(rename or {})
    taken = {host.alias(s) for s in host.objects if host.owner[s] == body} - {None}
    for s in chosen:
        old = donor.alias(s)
        if old is None or donor.objects[donor.owner[s]]['kind'] not in BODIES:
            continue
        new = rename.get(old, old)
        if old in rename:
            demand(new not in taken, f'the host already has something called {new!r}')
        n = 2
        while new in taken:
            new = f'{old}_{n}'
            n += 1
        taken.add(new)
        if new != old:
            rename[old] = new
    return rename


def features(spec):
    """What stands in the main body of a part, in order: (name, kind)."""
    doc = Doc(spec)
    body = doc.links[doc.part()]['links'].get('MainTool')
    demand(isinstance(body, int), 'no main body')
    listed = doc.links[body]['links'].get('_FtrList')
    order = [s for s in (listed if isinstance(listed, list) else []) if isinstance(s, int)]
    return [(doc.alias(s), doc.objects[s]['kind']) for s in order if doc.alias(s)]


def rewrite(source, start, stop, tokens, frames, change, extra=()):
    """The bytes of one row with tokens replaced. `change` gives new bytes for a token or None."""
    pieces = [(t.start, t.end, new) for t in tokens for new in [change(t)] if new is not None]
    pieces += list(extra)
    pieces.sort(key=lambda piece: (piece[0], piece[1]))
    out, at = bytearray(), start
    for a, b, new in pieces:
        demand(at <= a <= b <= stop, 'overlapping tokens')
        out += source[at:a]+new
        at = b
    out += source[at:stop]
    for a, b in frames:
        before = sum(len(new)-(q-p) for p, q, new in pieces if p < a)
        inside = sum(len(new)-(q-p) for p, q, new in pieces if a <= p < b)
        pack_into('<I', out, a-start+before+2, b-a+inside)
    return bytes(out)


def framed(code, payload):
    return bytes((0x7c, code))+pack('<I', len(payload)+6)+payload


def mark(made, changed, never_built=()):
    """A part with everything marked that depends on the changed objects. Returns bytes, part, references, objects."""
    from catre.synchro import flag_at
    from tools import pending149
    part = pending149.Part(made)
    cleared, stale = pending149.plan(part, set(changed), never_built=never_built)
    demand(part.product_flag_at is not None, 'the product node is not read')
    out = bytearray(made)
    for f in cleared.values():
        out[part.spec_at+f.offset] &= ~SYNCED & 0xff
    for i in stale:
        out[part.spec_at+flag_at(part.rows[i])] |= STALE
    out[part.product_at+part.product_flag_at] |= STALE
    return out, part, cleared, stale


def append(host_raw, host_regions, host, donor, chosen, bound, rename, speak, relink=None):
    """The host with rows of the donor written behind its own. Nothing is marked.

    chosen: the donor rows that move. bound: donor serial -> host serial for what they refer to outside.
    speak: donor serial -> host serial of objects whose lists name the moved rows, so that the host's
    lists name them too. relink: (host row, old target) -> donor row, for a link of the host that has to
    lead to a moved row instead.
    Returns the bytes, donor serial -> new serial, and counts.
    """
    from tools import k24, pending149
    # New numbers for everything that moves.
    count = host.cut.count
    serial = {s: count+1+i for i, s in enumerate(chosen)}
    serial.update(bound)
    try:
        product = pending149.Part(host_raw).product_ident
    except Exception:
        product = None
    demand(product is not None, 'the identifier of the product node is not read')
    used = {o['ident'] for o in host.objects.values()} | {product, 0, 0xffffffff}
    top = max(n for n in used if n != 0xffffffff)
    ident, clashes = {}, Counter(o['ident'] for o in donor.objects.values())
    for s in chosen:
        old = donor.objects[s]['ident']
        if old:
            demand(clashes[old] == 1, 'an identifier of the donor is not unique')
            top += 1
            ident[old] = top
    for t, h in bound.items():
        old = donor.objects[t]['ident']
        if old and clashes[old] == 1 and host.objects[h]['ident']:
            ident[old] = host.objects[h]['ident']
    # A reference through a field of a bound object, such as the result of the feature before, keeps the
    # identifier of what that field leads to. In the host that is another object.
    through = {}

    def note(found):
        if isinstance(found, list):
            for one in found:
                note(one)
        elif isinstance(found, tuple) and isinstance(found[0], int) and found[0] in bound:
            there, here = donor.links[found[0]]['links'].get(found[1]), host.links[bound[found[0]]]['links'].get(found[1])
            if isinstance(there, int) and isinstance(here, int):
                through[there] = here

    for s in chosen:
        for found in donor.links[s]['links'].values():
            note(found)
    for there, here in through.items():
        old = donor.objects[there]['ident']
        if old and clashes[old] == 1 and host.objects[here]['ident']:
            ident[old] = host.objects[here]['ident']
    elsewhere = {o['ident'] for s, o in donor.objects.items()
                 if s not in serial and s not in through and o['ident'] and clashes[o['ident']] == 1}
    stamps = [t.value for _, _, a, b in host.rows for t in a if t.kind == 'stamp']
    stamp = max(stamps, default=0)

    words, index = list(host.words), {w: i for i, w in enumerate(host.words)}

    def word(text):
        text = rename.get(text, text)
        if text not in index:
            index[text] = len(words)
            words.append(text)
        return index[text]

    types, tag = list(host.cut.types), {}
    numbers, taken = numbering(host)
    for record in donor.cut.types:
        demand(len(record) > 19 and record[1] == 0xe5 and 0x81 <= record[0] < 0xd1, 'a type record of the donor is not in its plain form')
    new_objects, new_links = [], []
    for s in chosen:
        o, link, otokens, ltokens = donor.rows[donor.index[s]]
        demand(not o.get('opaque'), 'a short row cannot be moved')
        descriptor = donor.cut.types[o['tag']-1]
        # One number for each catalogue: the host's own, or the next free one. The donor may number otherwise.
        if catalogue(descriptor) not in numbers:
            numbers[catalogue(descriptor)] = max(taken | set(numbers.values()), default=0x81)+1
            demand(numbers[catalogue(descriptor)] < 0xd1, 'too many catalogues')
        descriptor = bytes([numbers[catalogue(descriptor)]])+descriptor[1:]
        if descriptor not in types:
            types.append(descriptor)
        tag[o['tag']] = types.index(descriptor)+1

        def change(t, s=s):
            nonlocal stamp
            if t.kind == 'word':
                return word_ref(word(donor.words[t.value]))
            if t.kind == 'serial' and t.role == 'own':
                return pack('<I', serial[s])
            if t.kind == 'serial':
                demand(t.value in serial, f'{donor.called(s)} names an object that does not move and is not bound')
                return compact(serial[t.value], t.end-t.start)
            if t.kind == 'ident':
                if t.role != 'own' and t.value in elsewhere:
                    raise Refused(f'{donor.called(s)} holds the identifier of an object that does not move')
                return compact(ident[t.value], t.end-t.start) if t.value in ident else None
            if t.kind == 'tag':
                return compact(tag[t.value], t.end-t.start)
            if t.kind == 'stamp':
                stamp += 1
                return b'\x80'+pack('<I', stamp)
            return None

        a, b = donor.cut.spans[donor.index[s]]
        new_objects.append(rewrite(donor.spec, a, b, otokens, o['frames'], change))
        a, b = donor.cut.link_spans[donor.index[s]]
        new_links.append(rewrite(donor.spec, a, b, ltokens, link['frames'], change))

    # What the donor's part and body say about the group, the host's part and body have to say too.
    edits, object_edits = {}, {}
    for key, fresh in (relink or {}).items():
        row, old = key[:2]
        _, hlink, _, ltokens = host.rows[host.index[row]]
        a, b = hlink['spans'][key[2]] if len(key) > 2 else host.cut.link_spans[host.index[row]]
        found = [k for k in ltokens if k.kind == 'serial' and k.role == 'target' and k.value == old and a <= k.start < b]
        demand(found, 'a link that was to lead elsewhere is not there')
        edits.setdefault(row, []).extend((k.start, k.end, compact(serial[fresh])) for k in found)
    for t, h in speak.items():
        dlink, hlink = donor.links[t], host.links[h]
        for name, found in dlink['links'].items():
            mine = [s for s in donor.serials(found) if s in chosen]
            if not mine:
                continue
            _, _, _, ltokens = host.rows[host.index[h]]
            if name not in hlink['links'] and isinstance(found, list):
                # The list of the host is empty: it is not in the link row, and its field says so (H-183).
                fields = host.objects[h]['fields']
                at = next((k for k, f in enumerate(fields) if f['name'] == name), None)
                demand(at is not None and len(hlink['frames']) == 2, f'the host has no {name} where the donor enters the feature')
                later = [hlink['spans'][f['name']][0] for f in fields[at+1:] if f['name'] in hlink['spans']]
                a, b = host.cut.link_spans[host.index[h]]
                demand(host.spec[b-1] == 0xfe, 'a link row does not end as expected')
                if later:
                    place = max((k for k in ltokens if k.kind == 'word' and k.end <= min(later)), key=lambda k: k.end).start
                else:
                    place = b-1
                edits.setdefault(h, []).append((place, place, word_ref(word(name))+compact(len(mine))+b'\x81'
                                                + b''.join(compact(serial[s])+b'\x81' for s in mine)))
                f = fields[at]
                if f['mode'] == 4:
                    demand(host.spec[f['marker_at']-1] == 0xe9 and host.spec[f['marker_at']+2] == 4, 'the field of an empty list is not in its plain form')
                    object_edits.setdefault(h, []).extend([(f['marker_at']-1, f['marker_at'], b'\xe8'), (f['marker_at']+2, f['marker_at']+3, b'')])
                continue
            demand(name in hlink['links'], f'the host has no {name} where the donor enters the feature')
            a, b = hlink['spans'][name]
            inside = [k for k in ltokens if a <= k.start < b]
            pieces = edits.setdefault(h, [])
            if isinstance(found, list):
                demand(isinstance(hlink['links'][name], list) and inside and inside[0].kind == 'number',
                       f'{name} of the host is no list')
                pieces.append((inside[0].start, inside[0].end, compact(inside[0].value+len(mine))))
                # Each entry is a serial and the identifier last seen there: none yet.
                pieces.append((b, b, b''.join(compact(serial[s])+b'\x81' for s in mine)))
            else:
                targets = [k for k in inside if k.kind == 'serial']
                demand(len(targets) == 1 and len(mine) == 1, f'{name} of the host is not one reference')
                pieces.append((targets[0].start, targets[0].end, compact(serial[mine[0]], targets[0].end-targets[0].start)))

    cut = host.cut
    old_links = bytearray()
    for i, (o, link, _, ltokens) in enumerate(host.rows):
        a, b = cut.link_spans[i]
        old_links += rewrite(host.spec, a, b, [], link['frames'], None, edits[o['serial']]) \
            if o['serial'] in edits else host.spec[a:b]
    total = count+len(chosen)
    type_frame = framed(0x0c, compact(len(types))+b''.join(types))
    old_objects, at = bytearray(), cut.objects_at+6
    for h in sorted(object_edits):
        a, b = cut.spans[host.index[h]]
        old_objects += host.spec[at:a]+rewrite(host.spec, a, b, [], host.objects[h]['frames'], None, object_edits[h])
        at = b
    old_objects += host.spec[at:cut.objects_end-1]
    objects = framed(4, bytes(old_objects)+b''.join(new_objects)+b'\xde')
    links = framed(8, bytes(old_links)+b''.join(new_links))
    visual = framed(11, host.spec[cut.visual_at+6:cut.visual_end]+b'\x81'*len(chosen))
    extra_words = words[len(host.words):]
    old_count = cut.directory+6
    after = rows172.Row(host.spec, old_count, cut.dictionary_end, [])
    rows172.older162.Reader.compact(after)
    dictionary = framed(2, compact(len(words))+host.spec[after.p:cut.dictionary_end]+b''.join(map(entry, extra_words)))
    head = host.spec[:cut.types_at-4]
    middle = type_frame+compact(total, cut.count_at[1]-cut.count_at[0])+objects+links+visual+b'\xfe'
    spec = head+pack('<I', len(head)+4+len(middle))+middle+dictionary+host.spec[cut.dictionary_end:]

    made = k24.assemble(host_regions, {SPEC: spec})
    return made, serial, dict(rows_before=count, rows_after=total, words_added=len(extra_words),
                              types_added=len(types)-len(cut.types))


def lead_result(raw, feature, before):
    """The input of a feature led to the result before it, where it leads to another feature of the part.

    A dress-up names the feature whose faces it works on. That is bound by name, and its input went with it.
    The input is the result of the last feature, whatever the faces belong to.
    """
    from tools import k24, outline182
    regions = read_regions(raw)
    doc = Doc(regions[SPEC].payload)
    found = doc.links[feature]['links'].get('ResultIN')
    if not isinstance(found, tuple) or found[0] == before:
        return raw
    i = doc.index[feature]
    o, link, tokens, ltokens = doc.rows[i]
    a, b = link['spans']['ResultIN']
    target = [t for t in ltokens if t.kind == 'serial' and a <= t.start < b]
    field = next(f for f in o['fields'] if f['name'] == 'ResultIN')
    seen = [t for t in tokens if t.kind == 'ident' and field['at'] < t.start < field['marker_at']]
    result = next((f for f in doc.objects[before]['fields'] if f['name'] == 'ResultOUT'), None)
    demand(len(target) == 1 and len(seen) == 1 and result is not None, 'the input of the feature is not in its known form')
    p, q = doc.cut.spans[i]
    row = rewrite(doc.spec, p, q, [], o['frames'], None, [(seen[0].start, seen[0].end, compact(result['operand'], seen[0].end-seen[0].start))])
    p, q = doc.cut.link_spans[i]
    links = rewrite(doc.spec, p, q, [], link['frames'], None, [(target[0].start, target[0].end, compact(before))])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, {i: row}, {i: links})})


def take_result(raw, feature, before):
    """A feature that was the first of its part takes the result of the feature before it in this one.

    Its field and its link are written as another feature of the part writes its own input.
    """
    from tools import k24, outline182
    regions = read_regions(raw)
    doc = Doc(regions[SPEC].payload)
    like = [s for s in doc.objects if s != feature and isinstance(doc.links[s]['links'].get('ResultIN'), tuple)
            and doc.objects[s]['kind'] != 'MechanicalPartProperties']
    field = next((f for f in doc.objects[feature]['fields'] if f['name'] == 'ResultIN'), None)
    result = next((f for f in doc.objects[before]['fields'] if f['name'] == 'ResultOUT'), None)
    demand(like and field is not None and result is not None, 'no feature of the part shows how an input is written')
    demand(field is not doc.objects[feature]['fields'][-1],
           'this feature was the first of its part and its input stands last in its row: giving it one is not written')
    other = like[0]
    theirs = next(f for f in doc.objects[other]['fields'] if f['name'] == 'ResultIN')
    data = outline182.field_bytes(doc, other, 'ResultIN')
    old, new = compact(theirs['operand'], 5), compact(result['operand'], 5)
    demand(data.count(old) == 1, 'the input of another feature is not in its known form')
    i = doc.index[feature]
    o, link, _, tokens = doc.rows[i]
    a, b = doc.cut.spans[i]
    row = rewrite(doc.spec, a, b, [], o['frames'], None,
                  [(field['at'], field['at']+len(outline182.field_bytes(doc, feature, 'ResultIN')), data.replace(old, new))])
    word = outline182.name_token(doc, other, 'ResultIN')
    p, q = doc.links[other]['spans']['ResultIN']
    target = next(t for t in doc.rows[doc.index[other]][3] if t.kind == 'serial' and p <= t.start < q)
    text = doc.spec[word.start:target.start]+compact(before)+doc.spec[target.end:q]
    a, b = doc.cut.link_spans[i]
    demand(len(link['frames']) == 2 and doc.spec[b-1] == 0xfe, 'a link row does not end as expected')
    fields = [f['name'] for f in o['fields']]
    later = [link['spans'][n][0] for n in fields[fields.index('ResultIN')+1:] if n in link['spans']]
    place = max((t for t in tokens if t.kind == 'word' and t.end <= min(later)), key=lambda t: t.end).start if later else b-1
    links = rewrite(doc.spec, a, b, [], link['frames'], None, [(place, place, text)])
    return k24.assemble(regions, {SPEC: outline182.rebuild(doc, {i: row}, {i: links})})


FORMS = ('open', 'settled')


def transplant(host_raw, donor_raw, feature, rename=None, form='open'):
    """host with the named feature of the donor appended and marked as pending -> (bytes, report).

    feature: its name, or the names of several that follow each other there. They move in one step.
    form: how the new feature is marked. 'open': it is stale and every reference of it is open, as if it
    had seen none of its inputs (H-177). 'settled': as CATIA marks an edit, by tools.unbuilt193 of Corpus:
    its dimensions get new identifiers and only what leads to them is open. Neither was shown to CATIA.
    """
    demand(form in FORMS, 'no such form')
    from tools import k24, pending149
    try:
        host_regions, donor_regions = read_regions(host_raw), read_regions(donor_raw)
    except Exception as exc:
        raise Refused('the container does not read') from exc
    host, donor = Doc(host_regions[SPEC].payload), Doc(donor_regions[SPEC].payload)
    moving = [donor.find(f) for f in several(feature)]
    chosen, outside = group(donor, *moving)
    bound, body, current = bind(host, outside)
    rename = names(host, donor, chosen, body, rename)

    # How CATIA adds a feature, from public saves before and after (H-189 of Corpus): the part works on the
    # new feature, and the result of a body of the older kind is the result of its last feature.
    first, moved = moving[0], moving[-1]
    relink, part = {}, host.part()
    says = lambda row, name: donor.serials(donor.links[row]['links'].get(name)) if row is not None and name in donor.links[row]['links'] else []
    # Both rules are for a feature with a result. A sketch moved on its own changes neither.
    solid = 'ResultOUT' in donor.links[moved]['links']
    if solid and isinstance(current, int) and moved not in says(donor.part(), 'CurrentFeature'):
        relink[part, current, 'CurrentFeature'] = moved
    before = last_result(host, body)
    result = host.links[body]['links'].get('ResultOUT')
    if host.objects[body]['kind'] == 'MechanicalTool' and isinstance(result, tuple) and isinstance(result[0], int) \
            and 'ResultOUT' in donor.links[moved]['links'] and moved not in says(donor.owner[moved], 'ResultOUT'):
        relink[body, result[0], 'ResultOUT'] = moved
    made, serial, counts = append(host_raw, host_regions, host, donor, chosen, bound, rename,
                                  {t: h for t, h in bound.items() if outside[t][0] in ('part', 'body')}, relink)
    if solid and 'ResultIN' not in donor.links[first]['links'] and before is not None \
            and any(f['name'] == 'ResultIN' for f in donor.objects[first]['fields']):
        made = take_result(made, serial[first], before)
    elif solid and before is not None:
        made = lead_result(made, serial[first], before)
    # The feature has never been built in this part: everything that depends on its rows is pending.
    new = [serial[s] for s in chosen]
    out, part, cleared, stale = mark(made, new, never_built={serial[s] for s in moving})
    if form == 'settled':
        from tools import unbuilt193
        out = unbuilt193.settle(bytes(out), min(new))
    called = [rename.get(f, f) for f in several(feature)]
    report = dict(feature=called[0] if isinstance(feature, str) else called, renamed=rename, rows_moved=len(chosen), rows_before=counts['rows_before'], rows_after=counts['rows_after'],
                  kinds=dict(Counter(donor.objects[s]['kind'] for s in chosen).most_common()),
                  bound={donor.called(t): ' '.join(map(str, outside[t])) for t in bound},
                  words_added=counts['words_added'], types_added=counts['types_added'],
                  references_marked=len(cleared), objects_marked=len(stale),
                  part_is_marked=any(part.rows[i].kind == 'MechanicalPart' for i in stale),
                  new_serials=[new[0], new[-1]], form=form, catia_tested=False,
                  state='the feature is pending: CATIA has to build it at Update. Not tested in CATIA.')
    return bytes(out), report


def normal(doc, serials, label):
    """The rows of a group with every serial, identifier, tag and name replaced by what it means."""
    position = {s: i for i, s in enumerate(serials)}
    idents = {doc.objects[s]['ident']: position[s] for s in serials if doc.objects[s]['ident']}

    def serial_of(s):
        return ('row', position[s]) if s in position else ('outside', label.get(s, '?'))

    def value(found):
        if isinstance(found, list):
            return [value(one) for one in found]
        if isinstance(found, tuple):
            return (value(found[0]), found[1])
        return serial_of(found) if isinstance(found, int) else 'described'

    out = []
    for s in serials:
        o, link = doc.objects[s], doc.links[s]
        fields = [(f['name'], ('row', idents[f['operand']]) if f['operand'] in idents else 'x', f['marker'] | SYNCED, f['type'],
                   f['tag'], f['value'] if not isinstance(f['value'], (bytes, bytearray)) else f['value'].hex())
                  for f in o['fields']]
        out.append(dict(kind=o['kind'], role=o['role'], flag=o['flag'] & ~STALE, fields=fields, value=o.get('value'),
                        magnitude=o.get('magnitude'), kind_of_type=doc.cut.types[o['tag']-1][1:].hex(),       # without the number of its catalogue
                        owner=serial_of(link['owner']) if link['owner'] is not None else None,
                        links={k: value(v) for k, v in link['links'].items()}))
    return out


def check(host_raw, donor_raw, made, feature, rename=None, form='open'):
    """Checks of a transplant that read the result anew."""
    from tools import complete169, editor156, pending149
    host_regions, made_regions = read_regions(host_raw), read_regions(made)
    host, donor, result = Doc(host_regions[SPEC].payload), Doc(read_regions(donor_raw)[SPEC].payload), \
        Doc(made_regions[SPEC].payload)
    moving = [donor.find(f) for f in several(feature)]
    chosen, outside = group(donor, *moving)
    bound, body, current = bind(host, outside)
    rename = names(host, donor, chosen, body, rename)
    n = host.cut.count
    new = list(range(n+1, n+1+len(chosen)))
    checks = {}
    checks['every_row_of_the_result_reads'] = len(result.rows) == len(host.rows)+len(chosen)
    checks['every_other_stream_is_the_hosts'] = all(
        made_regions[i].payload == r.payload or (i == PRODUCT and sum(a != b for a, b in zip(made_regions[i].payload, r.payload)) == 1)
        for i, r in host_regions.items() if i != SPEC and r.kind == 2)
    # The group in the result means what it meant in the donor.
    label_donor = {t: outside[t] for t in bound}
    label_result = {h: outside[t] for t, h in bound.items()}
    a = normal(donor, chosen, label_donor)
    b = normal(result, new, label_result)
    for row in a:
        for f in row['fields']:
            pass
    swap = lambda text: rename.get(text, text)
    for row in a:
        row['fields'] = [(n_, op, m, t, tag, swap(v) if isinstance(v, str) else v) for n_, op, m, t, tag, v in row['fields']]
    # The input of the feature is set apart: it is the result before it in this part, whatever it was in the
    # donor, and has a check of its own below.
    first = chosen.index(moving[0])
    for rows in (a, b):
        rows[first]['fields'] = [f for f in rows[first]['fields'] if f[0] != 'ResultIN']
        rows[first]['links'].pop('ResultIN', None)
        if form == 'settled':
            # Its dimensions carry new identifiers, so what a field last saw is no longer compared.
            for row in rows:
                row['fields'] = [(f[0], 'x', *f[2:]) for f in row['fields']]
    checks['the_group_means_what_it_meant_in_the_donor'] = a == b
    # The rows of the host are untouched but for marks, and for the links of part and body.
    same = True
    touched = []
    for i, (o, link, _, _) in enumerate(host.rows):
        p, q = host.cut.spans[i]
        r_, s_ = result.cut.spans[i]
        x, y = host.spec[p:q], result.spec[r_:s_]
        if len(x) != len(y) or any(u != v and (u ^ v) not in (STALE, SYNCED) for u, v in zip(x, y)):
            same = False
        p, q = host.cut.link_spans[i]
        r_, s_ = result.cut.link_spans[i]
        if host.spec[p:q] != result.spec[r_:s_]:
            touched.append(o['serial'])
    checks['host_objects_differ_in_marks_only'] = same
    checks['host_links_differ_only_at_part_and_body'] = set(touched) <= {host.part(), body}
    idents = [o['ident'] for o in result.objects.values() if o['ident']]
    old = Counter(o['ident'] for o in host.objects.values() if o['ident'])
    fresh = [result.objects[s]['ident'] for s in new if result.objects[s]['ident']]
    checks['new_identifiers_are_new'] = len(set(fresh)) == len(fresh) and not set(fresh) & set(old)
    checks['every_reference_names_a_row'] = all(
        t in result.objects for s in result.objects for found in result.links[s]['links'].values()
        for t in result.serials(found)) and all(o is None or o in result.objects for o in result.owner.values())
    part = pending149.Part(made)
    checks['the_writer_of_pending_edits_reads_the_result'] = bool(part.pending)
    listed = {p['name']: p for p in editor156.parameters(made) if p['name']}
    there = {p['name']: p for p in editor156.parameters(donor_raw) if p['name']}
    # A default name such as HoleLimit.2 carries a running number that depends on the part around it.
    plain = lambda name: re.sub(r'\.\d+', '', name.split('\\', 2)[-1])
    values = lambda held, name, back: sorted((plain(k).replace(name, back, 1), v['value']) for k, v in held.items() if f'\\{name}\\' in k)
    checks['its_parameters_are_listed_under_the_host_with_their_values'] = all(values(there, f, f) == values(listed, rename.get(f, f), f) for f in several(feature))
    checks['no_result_is_taken_twice'] = all(len(v) == 1 for v in takers(result).values())
    roots = [new[chosen.index(s)] for s in moving]
    root = roots[-1]
    # Its references that lead somewhere: none may claim to have seen its target.
    checks['the_feature_itself_is_pending'] = all(result.objects[r]['flag'] & STALE and (form == 'settled' or not any(
        f['marker'] & SYNCED for f in result.objects[r]['fields'] if f['marker'] & 0x0c and f['name'] in result.links[r]['links'])) for r in roots)
    # Four things CATIA does when it adds a feature, which Corpus found missing here (H-188, H-189).
    solid = 'ResultOUT' in result.links[root]['links']
    checks['the_part_works_on_the_new_feature'] = not solid or result.links[result.part()]['links'].get('CurrentFeature') == root
    out = result.links[body]['links'].get('ResultOUT')
    checks['the_result_of_an_older_body_is_that_of_its_last_feature'] = result.objects[body]['kind'] != 'MechanicalTool' \
        or not isinstance(out, tuple) or out[0] == last_result(result, body)
    earlier = last_result(host, body)
    taken_in = [result.links[r]['links'].get('ResultIN') for r in roots]
    checks['the_feature_takes_the_result_before_it'] = earlier is None or not solid \
        or all(isinstance(t, tuple) and t[0] == e for t, e in zip(taken_in, [earlier, *roots]))
    by_catalogue = {}
    for record in result.cut.types:
        by_catalogue.setdefault(catalogue(record), set()).add(record[0])
    by_number = {}
    for key, found in by_catalogue.items():
        for n in found:
            by_number.setdefault(n, set()).add(key)
    checks['one_number_for_each_catalogue'] = all(len(v) == 1 for v in by_catalogue.values()) and all(len(v) == 1 for v in by_number.values())
    before = pending149.Part(host_raw)
    for way in ('links', 'identifier'):
        x = complete169.left(complete169.gaps(before, complete169.WAYS[way]))
        y = complete169.left(complete169.gaps(part, complete169.WAYS[way]))
        checks[f'no_reference_is_left_at_a_changed_object_by_{way}'] = y[0] <= x[0] and y[1] <= x[1]
    return dict(ok=all(checks.values()), checks=checks)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('host', type=Path)
    parser.add_argument('donor', type=Path)
    parser.add_argument('feature', help='the name of the feature in the donor, as in the tree')
    parser.add_argument('output', type=Path)
    parser.add_argument('--as', dest='new_name', help='another name for it in the host')
    parser.add_argument('--form', choices=FORMS, default='open', help='how the new feature is marked')
    args = parser.parse_args(argv)
    host, donor = args.host.read_bytes(), args.donor.read_bytes()
    rename = {args.feature: args.new_name} if args.new_name else None
    try:
        made, report = transplant(host, donor, args.feature, rename, args.form)
        found = check(host, donor, made, args.feature, rename, args.form)
    except (Refused, Stop) as exc:
        parser.exit(2, f'refused: {exc}\n')
    report['checks'] = found['checks']
    if not found['ok']:
        parser.exit(2, json.dumps(report, indent=1)+'\n')
    if args.output.exists():
        parser.exit(2, f'refused: {args.output.name} exists\n')
    args.output.write_bytes(made)
    print(json.dumps(report, indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
