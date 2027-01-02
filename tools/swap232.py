"""H-232. Write the stored bodies of a part anew with tools.body232, and leave the rest of the part as it is.

    python3 -m tools.swap232 write PART OUT [--tags-only] [--own]   OUT must not exist. --tags-only keeps the bodies and renumbers
                                                            them. --own makes OUT a document of its own, else it has the identity of PART
    python3 -m tools.swap232 compare PART [--tags-only]     what changes, stream by stream and byte range by byte range
    python3 -m tools.swap232 check PART [BEFORE]            what the readers say, and whether every name leads where it led in BEFORE
    python3 -m tools.swap232 survey [--every 12]            both for public parts of R21, needs the index of tools.corpus187
    python3 -m tools.swap232 rules [--every 1]              how often those keep each rule of tools.judge232, same need

    raw = write(raw)                   the new part alone
    made = swap(raw)                   made.raw, made.tags {old tag: new tag}, made.gone

Each body is read by tools.brep206, reduced to corners, edges, faces and loops, and written by tools.body232, which
never sees the old records. New tags begin above the limit in the foot of CGMGeom, as CATIA does it (H-226). The old
records go, as far as no sketch, axis or plane uses them. Then the new tags are put where the old ones were named:
history, CATSeeBodyCont, the list in the head of CGMGeom, scene and SurfacicReps of the display. Rows, modes,
catalogue, sources of faces and stored outlines are not touched.

Where several bodies share a face, as the results of two steps do, it is written once and shared again.
What is not understood raises `Open`. Nothing here was opened in CATIA.
"""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from math import dist
from pathlib import Path
import re
import struct

from tools import body232, brep206, built226, display232, judge232
from tools.brep206 import BODY, CIRCLE, EDGE, FACE, LINE, LOOP, REGION, SHELL, SOLID, VERTEX, Open, need

FOOT = bytes.fromhex('0000010100000080010100000080')        # behind the last number of a foot without attributes
NONE = {0x27, 0x28, 0x29, 0x2a, 0x2b, 0x0e, 0x02}           # records that name no other
ONE = {LINE, CIRCLE, 0x20, VERTEX, 0x2e, 0x30, 0x64}        # 64, a point, has the number 3 behind its corner: 03 00, or 0D in short
COUNTED = {BODY, SOLID, REGION, SHELL, FACE, LOOP, 0x5c, 0x23, 0x24, 0x25, 5, 6, 0x37, 0x38, 0x3b}
STREAMS = ('CGMGeom', 'CATMFBRP', 'CATSeeBodyCont', 'CATCGRCont')
ERRORS = (*built226.ERRORS, OverflowError)
u32 = lambda b, p: struct.unpack_from('<I', b, p)[0]
word = lambda n: struct.pack('<I', n)


# The file -----------------------------------------------------------------------------------------

def layout(raw):
    """{sequence number: (name, kind, parent, payload, [(place of the extent in the catalogue, from, size)], place of the size)}"""
    from tools import profile98
    rows = profile98.entries(raw)                                   # raises where the catalogue does not read
    at = int.from_bytes(raw[8:12], 'big')
    p, out = at+64+int.from_bytes(raw[at+64:at+68], 'big')+87, {}
    for name, kind, payload, seq, parent in rows:
        p += 2+int.from_bytes(raw[p:p+2], 'little')
        n, held = raw[p+84], []
        for k in range(n):
            q = p+85+20*k
            held.append((q, int.from_bytes(raw[q:q+4], 'big'), int.from_bytes(raw[q+4:q+8], 'big')))
        out[seq] = name, kind, parent, payload, held, p+13
        p += int.from_bytes(raw[p:p+3], 'big')+78
    return out


def repack(raw, changes):
    """The file with other payloads, {sequence number: bytes}. All else keeps its order, its gaps and its stamps.

    The largest piece of a stream takes up a new length, and every later piece moves."""
    rows, big = layout(raw), lambda n: n.to_bytes(4, 'big')
    at, end = int.from_bytes(raw[8:12], 'big'), raw.rfind(b'CB__END\0')+8
    tail, pieces = bytearray(raw[at:end]), []
    for seq, (_, _, _, payload, held, size_at) in rows.items():
        new, k = changes.get(seq, payload), max(range(len(held)), key=lambda i: held[i][2])
        need(len(held) == 1 or sum(s for _, _, s in held) == len(payload), 'pieces of a stream')
        sizes = [s for _, _, s in held]
        sizes[k] += len(new)-len(payload)
        need(sizes[k] > 0, 'a stream too short for its pieces')
        tail[size_at-at:size_at-at+4] = big(len(new))
        p = 0
        for (q, a, s), size in zip(held, sizes):
            pieces.append((a, s, q, new[p:p+size], p))
            p += size
    pieces.sort()
    need(all(a+s <= b for (a, s, *_), (b, *_) in zip(pieces, pieces[1:])), 'pieces overlap')
    out, done = bytearray(raw[:64]), 64
    for a, s, q, data, logical in pieces:
        out += raw[done:a]
        tail[q-at:q-at+4] = big(len(out))
        tail[q-at+4:q-at+12] = big(len(data))*2
        if int.from_bytes(tail[q-at+12:q-at+16], 'big'):
            tail[q-at+12:q-at+16] = big(logical)
        out += data
        done = a+s
    out += raw[done:at]
    more = sum(len(new)-len(rows[seq][3]) for seq, new in changes.items())
    tail[27:31] = big(int.from_bytes(tail[27:31], 'big')+more)      # all streams together
    tail[31:35] = big(int.from_bytes(tail[31:35], 'big')+more)      # the file
    out[8:12] = big(len(out))
    return bytes(out+tail+raw[end:])


def containers(raw):
    """{type: (sequence number, payload)} of the streams that name tags. One of each has to be there."""
    from tools import profile98
    rows, found = layout(raw), defaultdict(list)
    for seq, (name, _, parent, payload, _, _) in rows.items():
        if name == 'CATStorageProperty':
            kind = profile98.storage_type(payload)
            if kind in STREAMS:
                found[kind] += [(s, r[3]) for s, r in rows.items() if r[2] == parent and r[0].startswith('Cont_')]
    for kind in STREAMS:
        need(len(found[kind]) == 1, f'{len(found[kind])} streams {kind}')
    return {k: v[0] for k, v in found.items()}


# The identity of the document ------------------------------------------------------------------------

def identities(raw):
    """The numbers with which CATIA names the document and each container: [(machine, number)], the document first.

    They stand in the names of the directories, as text, and the one of the document as the bytes of its first directory."""
    out = []
    for rows in [layout(raw)]+[layout(r[3]) for r in layout(raw).values() if r[3][:7] == b'V5_CFV2']:
        for name, *_ in rows.values():
            if re.fullmatch(r'\.[0-9a-f]{32}', name):
                out.append(tuple(int.from_bytes(bytes.fromhex(name[k:k+8]), 'little') for k in (1, 9)))
            elif re.fullmatch('_'.join(['[0-9a-f]{1,8}']*4), name):
                out.append(tuple(int(x, 16) for x in name.split('_')[:2]))
    need(out, 'no identity')
    return list(dict.fromkeys(out))


def spellings(pair):
    """The ways in which a file writes such a pair: as bytes, and as text in both forms of a directory name."""
    a, b = pair
    little = ''.join(x.to_bytes(4, 'little').hex() for x in pair)
    return (struct.pack('>II', a, b), *(text.encode('utf-16le') for text in (f'{a:x}_{b:x}_', little)))


def renamed_to(raw, pairs):
    """The file with other identities, {(machine, number): (machine, number)}, at every place where one stands. No length changes."""
    for old, new in pairs.items():
        for x, y in zip(spellings(old), spellings(new)):
            need(len(x) == len(y), 'an identity of another length')
            raw = raw.replace(x, y)
    return raw


def own(raw):
    """The same part as a document of its own. CATIA takes two files of one identity for one document.

    Every number in the names of its directories becomes another one of as many digits. Two proofs: none of the old ones
    is left in the file, and the way back gives the same bytes."""
    from zlib import crc32
    taken, pairs = set(identities(raw)), {}
    for a, b in identities(raw):
        low = 16**(len(f'{b:x}')-1) if b > 15 else 0
        for k in range(1000):
            new = a, low+crc32(f'H232 own {k} {b}'.encode(), crc32(raw)) % (15*low or 16)
            if new not in taken and not any(x in raw for x in spellings(new)):
                break
        else:
            raise Open('no free identity')
        pairs[a, b] = new
        taken.add(new)
    made = renamed_to(raw, pairs)
    need(not any(x in made for p in pairs for x in spellings(p)), 'an identity that is left')
    need(renamed_to(made, {n: o for o, n in pairs.items()}) == raw, 'an identity that does not lead back')
    return made


# The records --------------------------------------------------------------------------------------

def links(r):
    """(tags a record names, what stands behind them)."""
    if r.kind in NONE:
        return [], r.data
    if r.kind in COUNTED or r.kind in ONE:
        found, i = brep206.refs(r, 1 if r.kind in ONE else None)
        return found, r.data[i:]
    need(r.kind == EDGE, f'a record of class {r.kind:02x}')
    found, i = [], 0
    while i < len(r.data)-1:
        t, i = brep206.token(r.tag, r.data, i)
        found.append(t)
    return found, r.data[i:]


def frame(kind, flags, step, payload):
    token = bytes([4*step+1]) if step < 64 else bytes([4*((step.bit_length()+7)//8)])+step.to_bytes((step.bit_length()+7)//8, 'little')
    need(len(token) < 5, 'distance between two records')
    head = bytes([0xb1+len(token), flags, kind, len(payload)]) if len(payload) < 256 else \
        bytes([0xa4+len(token), flags, kind])+struct.pack('<I', len(payload))
    return head+token+payload


def below(book, roots):
    seen, todo = set(), list(roots)
    while todo:
        t = todo.pop()
        if t not in seen:
            seen.add(t)
            todo += links(book.get(t))[0]
    return seen


@dataclass
class Row:
    kind: int
    flags: int
    refs: list                         # names, which are tuples
    tail: bytes


def named(made, v, faces, rings):
    """The records of one written body under names that hold for the whole part: [(name, Row)], in their order."""
    book = brep206.walk(body232.stream(made))
    need(book.end == book.size, 'the written records do not read to their end')
    held = {t: links(r) for t, r in book.records.items() if t > 1}
    name = {made.group+1: ('group', v), made.solid+1: ('volume', v), made.shell+1: ('shell', v), held[made.solid+1][0][0]: ('region', v)}
    for tags, kind in ((made.points, 'corner'), (made.edges, 'edge')):
        name |= {t+1: (kind, old) for old, t in tags.items()}
    for old, t in made.points.items():
        name[held[t+1][0][0]] = 'roster', old
    for old, t in made.edges.items():
        for end, station in enumerate(held[t+1][0][2:]):
            name[station] = 'station', old, end
            name[held[station][0][0]] = 'map', old
    for old, t in zip(faces, made.faces):
        name[t+1] = 'face', old
        surface, *loops = held[t+1][0]
        name[surface] = 'surface', old
        for k, q in enumerate(loops):
            name[q] = 'loop', old, k
            for curve, edge in zip(held[q][0][::2], held[q][0][1::2]):
                name[curve] = 'curve', old, name[edge][1]
                rings[old, k] = rings.get((old, k), [])+[name[edge][1]]
    need(len(name) == len(held), 'a written record without a name')
    return [(name[t], Row(book.records[t].kind, book.records[t].flags, [name[x] for x in held[t][0]], held[t][1])) for t in held]


def bodies(book, volumes, groups, first):
    """(records with tags from `first` on, {old tag: new tag}, the tags of the shapes that were read).

    volumes: old tags of the bodies. groups: {old tag of a group: old tag of its body}."""
    rows, rings, sides, members, lie, shapes, memo = {}, {}, {}, {}, {}, {}, {}
    near = defaultdict(list)            # {old surface: new records of it}
    for v in volumes:
        h = shapes[v] = brep206.shape(book, brep206.solid(book, v), memo=memo)
        body, stored = body232.neutral(h), [f for fs in h.solid.shells.values() for f in fs]
        # Corners, edges and faces in the order of their old tags, so that lists that go by tag keep their order.
        order = sorted(range(len(stored)), key=lambda i: stored[i].tag)
        body = body232.Body({k: body.points[k] for k in sorted(body.points)}, {k: body.edges[k] for k in sorted(body.edges)},
                            [body.faces[i] for i in order])
        made, faces = body232.write(body), [stored[i].tag for i in order]
        found = named(made, v, faces, rings)
        mine, same, found_here = dict(found), {}, defaultdict(list)
        new = [f.tag for f in stored if ('face', f.tag) not in rows]
        lie |= {f.tag: h.surfaces[f.tag].tag for f in stored if f.tag in new}
        # A new face on an old surface shares its record where both see it in one chart. Where it also meets an old
        # edge it has to, for the edge names one curve on each side. That is how a face is cut from one or two old ones.
        for f in new:
            met = {e for (g, _), ring in rings.items() if g == f for e in ring if ('map', e) in rows}
            old = [[c for c in rows['map', e].refs if lie[c[1]] == lie[f] and rows[c].tail == mine['curve', f, e].tail] for e in met]
            need(all(old), 'a new face meets an old edge on another surface, or in another chart')
            at = lambda c: rows[c].refs[0]
            fit = [s for s in ([at(c) for c in old[0]] if met else near[lie[f]]) if all(any(at(c) == s for c in cs) for cs in old)
                   and _wider(rows[s], mine['surface', f])]
            need(fit or not met, 'a new face cut from old ones that do not share a surface')
            if fit:
                same['surface', f] = s = fit[0]
                same.update({('curve', f, e): next(c for c in cs if at(c) == s) for e, cs in zip(met, old)})
                rows[s].tail = _wider(rows[s], mine['surface', f])
            else:
                found_here[lie[f]].append(('surface', f))
        for k, more in found_here.items():
            near[k] += more
        for name, row in found:
            what, old = name[0], name[1]
            if what in ('face', 'loop', 'surface') and old not in new or what == 'curve' and old not in new or name in same:
                continue
            if what in ('corner', 'edge', 'map', 'station') and name in rows:
                continue
            if what == 'roster' and name in rows:
                rows[name].refs += [x for x in row.refs if x not in rows[name].refs]
                continue
            if what == 'loop':                  # bit 1 compares with the first curve of the edge, which an old edge has from before
                turned = [k for k, e in enumerate(rings[old, name[2]]) if rows.get(('edge', e), mine['edge', e]).tail != mine['edge', e].tail]
                n, i = brep206.counter(row.tail, 0)
                bits = int.from_bytes(row.tail[i+1:-2], 'little') ^ sum(2 << 3*k for k in turned)
                row.tail = row.tail[:i+1]+bits.to_bytes(len(row.tail)-i-3, 'little')+row.tail[-2:]
            row.refs = [same.get(x, x) for x in row.refs]
            rows[name] = row
        for f, side in zip(faces, made.sides):
            member = next(x.member for x in stored if x.tag == f)
            if f in new:
                sides[f], members[f] = side, member
        # The shell lists the faces in the order of the old one. Its bits say on which side the material lies.
        bits = 1 | sum(1 << 4+i for i, f in enumerate(stored) if sides[f.tag]*f.member*members[f.tag] < 0)
        rows['shell', v].refs = [('face', f.tag) for f in stored]
        rows['shell', v].tail = bits.to_bytes((len(stored)+11)//8, 'little')+b'\xff\xff'
        # Every result has a group of its own. It keeps its form: with a box or without one, and its last two bytes.
        mould = rows.pop(('group', v))
        box = mould.tail[5:29]
        for k, g in enumerate(sorted(t for t, x in groups.items() if x == v)):
            tail = links(book.get(g))[1]
            need(len(tail) == 7 and tail[4] == 0 or len(tail) == 31 and tail[4] == 1, 'form of a group')
            row = Row(BODY, mould.flags, mould.refs, tail if len(tail) == 7 else tail[:5]+box+tail[29:])
            rows['group', g] = row
            if not k:                           # the first one stands in front of its body
                items = list(rows.items())
                start = list(rows).index(('volume', v))
                rows = dict([*items[:start], items[-1], *items[start:-1]])
    tag = {name: first+k for k, name in enumerate(rows)}
    out = []
    for name, row in rows.items():
        t = tag[name]
        refs = b''.join(body232.number(tag[x]-t-1, True) if tag[x] > t else body232.number(t-tag[x]) for x in row.refs)
        out.append((t, row.kind, row.flags, (body232.count(len(row.refs)) if row.kind in COUNTED else b'')+refs+row.tail))
    return out, {n[1]: t for n, t in tag.items() if n[0] in ('group', 'volume', 'face', 'edge', 'corner')}, shapes


def moved(book, gone, first):
    """The old records themselves under new tags, with the steps between them. Only what they say of records that stay changes."""
    far, out = first-min(gone), []
    for t in sorted(gone):
        r = book.records[t]
        named_, tail = links(r)
        refs = b''.join(body232.number(x-t-1, True) if x > t else body232.number(t-x) for x in (x+far*(x in gone)-far for x in named_))
        out.append((t+far, r.kind, r.flags, (body232.count(len(named_)) if r.kind in COUNTED else b'')+refs+tail))
    return out, {t: t+far for t in gone}


def _wider(a, b):
    """What a record of a surface has to hold for two faces, None in two charts. That of a cylinder states a range."""
    if a.kind != b.kind or a.tail == b.tail:
        return a.tail if a.kind == b.kind else None
    if a.kind != brep206.CYLINDER or len(a.tail) != len(b.tail) or a.tail[:-41] != b.tail[:-41]:
        return None
    p, q = (struct.unpack_from('<4d', x.tail, len(x.tail)-41) for x in (a, b))
    low, high = min(p[0], q[0]), max(p[1], q[1])
    radius, = struct.unpack_from('<d', a.tail, len(a.tail)-49)
    return a.tail[:-41]+struct.pack('<4d', low, high, min(p[2], q[2]), max(p[3], q[3]))+b'\3'+struct.pack('<d', (low+high)/2-brep206.pi*radius)


def stale(book, gone):
    """A corner that stays, because a sketch or an axis uses it too, lists the stations of edges that go.

    Native parts do hold such rests, 126 of 512 that were read (formats/h232.md). But no pair of saves shows what CATIA
    leaves in the list when it makes a body anew, so this is refused."""
    used = defaultdict(list)
    for t, r in book.records.items():
        if r.kind == EDGE:
            for s in links(r)[0][-2:]:
                used[s].append(t in gone)
    for t, r in book.records.items():
        if r.kind == VERTEX and t not in gone:
            need(not any(used[s] and all(used[s]) for s in links(book.get(links(r)[0][0]))[0]),
                 'a corner that stays lists the station of an edge that goes')


@dataclass(frozen=True)
class Head:
    count_at: int                      # where the count of records begins, behind the version texts
    count: int
    listed: tuple                      # tags of the shown bodies
    rest: bytes                        # from behind the list up to the length of the records
    limit: int                         # the number in the foot. No tag lies above it
    foot: bytes                        # behind that number


def head(cgm, book):
    """The parts of CGMGeom that are no records. A foot with attributes of records is not taken."""
    p = 5
    for _ in range(2):
        p += 4+u32(cgm, p)
    need(cgm[p:p+2] in (b'\xb5\x77', b'\xb5\x75'), 'head of the geometry')
    count, q = brep206.counter(cgm, p+2)
    n, q = brep206.counter(cgm, q)
    listed = []
    for _ in range(n):
        t, q = brep206.counter(cgm, q)
        listed.append(t)
    rest, foot = cgm[q:book.begin-4], cgm[book.end:]
    need(count == len(book.records) and len(rest) == 9 and rest[2:5] == b'\xa8\x06\x7a' and u32(cgm, book.begin-4) == book.end-book.begin,
         'head of the geometry, or records that do not read to their end')
    need(foot[:1] == b'\x80', 'foot of the geometry')
    limit, i = brep206.counter(foot, 1)
    need(u32(rest, 5) == len(foot)-12 and foot[-len(FOOT):] == FOOT, 'a foot with attributes of records')
    need(limit >= max(book.records), 'a tag above the limit in the foot')
    return Head(p+2, count, tuple(listed), rest[:5], limit, foot[i:])


def geometry(cgm, history, anew=True):
    """(the stream with new bodies, {old: new}, removed tags, {new tag of a group: {face: side}})."""
    book = brep206.walk(cgm)
    top = head(cgm, book)
    groups = {}
    for v in (v for all_ in history[0].values() for v in all_):
        r = book.records.get(v['body'])
        if r and r.kind == BODY:
            inside = links(r)[0]
            if any(book.get(t).kind == SOLID for t in inside):
                need(len(inside) == 1, 'a result with several volumes')
                groups[r.tag] = inside[0]
    need(groups, 'no body of a feature')
    held = below(book, groups)
    kept = below(book, [t for t in book.records if t not in held])
    gone = held-kept
    need(not gone & set(top.listed)-set(groups), 'the head lists a record inside a body')
    stale(book, gone)
    if anew:
        made, tags, shapes = bodies(book, sorted(set(groups.values())), groups, top.limit+1)
    else:
        made, tags = moved(book, gone, top.limit+1)
        shapes = {v: brep206.shape(book, brep206.solid(book, v)) for v in set(groups.values())}
    out, last = [], 0
    for t, r in book.records.items():
        if t not in gone:
            out.append(frame(r.kind, r.flags, t-last, r.data))
            need(t-last != 1 or out[-1] == cgm[r.start:r.end], 'a record framed in another way')
            last = t
    for t, kind, flags, data in made:
        out.append(frame(kind, flags, t-last, data))
        last = t
    records, listed = b''.join(out), sorted(tags.get(t, t) for t in top.listed)
    foot = b'\x80'+body232.count(last)+top.foot
    body = cgm[5:top.count_at]+body232.count(len(out))+body232.count(len(listed))+b''.join(map(body232.count, listed)) + \
        top.rest+word(len(foot)-12)+word(len(records))+records+foot
    new = b'\1'+word(len(body))+body
    again = brep206.walk(new)
    head(new, again)
    sides = {}
    for v, h in shapes.items():
        k = brep206.shape(again, brep206.solid(again, tags[v]))
        bad, off = body232.findings(k, again) if anew else [], body232.same(h, k)
        need(not bad, 'a written body does not hold: '+'; '.join(bad[:2]))
        size = h.integrate()                # the corners of native bodies are stated up to some 1e-6 mm apart
        need(off['volume']*size['volume'] < 1e-7*size['volume']+1e-5*size['area'] and off['centroid_mm'] < 1e-4, 'a written body is another one')
        sides |= {(tags[v], f.tag): f.member for fs in k.solid.shells.values() for f in fs}
    return new, tags, gone, {g: {f: x for (v, f), x in sides.items() if v == tags[groups[o]]} for o, g in tags.items() if o in groups}


# The streams that name tags ------------------------------------------------------------------------

def spots(blob, at):
    """Places of the tags in a list of the history: a count, then 4 and a tag for each."""
    out, p = [], at+2
    for _ in range(int.from_bytes(blob[at:at+2], 'little')):
        four = blob[p:p+2] == b'\4\0'
        out += [p+2]*four
        p += 2+4*four
    return out


def put(blob, places, tags, gone, what):
    out = bytearray(blob)
    for p in places:
        old = u32(blob, p)
        need(old in tags or old not in gone, f'{what} names a record that goes and has no successor')
        out[p:p+4] = word(tags.get(old, old))
    return bytes(out)


def history_places(blob):
    """[(where a tag stands, what it is for)]. Results first."""
    _, _, _, _, _, at = built226.results(blob)
    return [(q, (kind, n)) for kind in ('body', 'tag') for (k, n), p in at.items() if k == kind for q in spots(blob, p-4)]


def display(payload, tags, gone, sides):
    """The display with new tags. Rows of faces, edges and corners go by tag, so they are sorted again.

    A row of a face also holds the side that the shell gives it. sides: {new tag of a group: {new tag of a face: +1 or -1}}, or None to keep
    what is there."""
    rows = layout(payload)
    seqs = [s for s, r in rows.items() if r[0] == 'SurfacicReps']
    tree = [s for s, r in rows.items() if r[0] == 'MainDataStream' and rows[r[2]][0] == 'SceneGraph']
    need(len(tree) == 1 and len(seqs) < 2, 'streams of the display')
    scene, reps = bytearray(rows[tree[0]][3]), bytearray(rows[seqs[0]][3] if seqs else b'')
    done = set()
    for _, a, b in display232.spans(bytes(scene)):
        block = display232.decode_block(bytes(scene[a:b]))
        if block['tag'] not in tags:
            need(block['tag'] not in gone, 'a mesh on a record that goes')
            continue
        p = block['reps']
        need(p not in done and p+5 <= len(reps), 'a mesh without tags')
        done.add(p)
        end = p+u32(reps, p+1)
        x = display232.decode_reps(bytes(reps[p:end]))
        need(display232.encode_block(block) == scene[a:b] and display232.encode_reps(x) == reps[p:end], 'a mesh that is not written as it was read')
        block, x = renamed(block, x, tags, sides and sides[tags[block['tag']]])
        block, x = display232.encode_block(block), display232.encode_reps(x)
        need(len(block) == b-a and len(x) == end-p, 'a mesh of another length')
        scene[a:b], reps[p:end] = block, x
    return repack(payload, {tree[0]: bytes(scene)} | ({seqs[0]: bytes(reps)} if seqs else {}))


def renamed(block, x, tags, sides):
    try:
        faces = [(tags[f[0]], *f[1:-1], sides[tags[f[0]]] if sides else f[-1]) for f in x['faces']]
        edges, corners = [(tags[e[0]], *e[1:]) for e in x['edges']], [tags[t] for t in x['corners']]
    except KeyError:
        raise Open('the display names a face, an edge or a corner that the body does not have') from None
    rising = lambda row: all(a < b for a, b in zip(row, row[1:]))

    def order(old, new):
        """A list that did not go by tag stays as it is."""
        return sorted(range(len(new)), key=new.__getitem__) if rising(old) else list(range(len(new)))
    way = order([f[0] for f in x['faces']], [f[0] for f in faces])
    rank = {i: k for k, i in enumerate(way)} | {display232.NONE: display232.NONE}
    edges = [(*e[:3], tuple(sorted((rank[i] for i in e[3]), reverse=True)) if way != sorted(way) else e[3]) for e in edges]
    groups, lines, p = [], [], 0
    for g, drawn in block['groups']:
        old, new = (x['corners'], corners) if g == 6 else ([e[0] for e in x['edges'][p:p+len(drawn)]], [e[0] for e in edges[p:p+len(drawn)]])
        turn = order(old, new)
        groups.append((g, [drawn[i] for i in turn]))
        if g == 6:
            corners = [corners[i] for i in turn]
        else:
            lines += [edges[p+i] for i in turn]
            p += len(drawn)
    return dict(block, tag=tags[block['tag']], faces=[block['faces'][i] for i in way], looks=[block['looks'][i] for i in way], groups=groups), \
        dict(x, faces=[faces[i] for i in way], edges=lines, corners=corners)


# The part -----------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Made:
    raw: bytes
    tags: dict                         # {old: new} of groups, volumes, faces, edges and corners
    gone: set                          # old tags of the records that left


def seen_places(blob):
    """Where CATSeeBodyCont holds a tag. Its lists are a count and the tags."""
    p, out = 0, []
    while p < len(blob):
        n = u32(blob, p)
        out += range(p+4, p+4+4*n, 4)
        p += 4+4*n
    return out


def renumber(held, tags, gone, sides):
    """The three streams behind the solid with new tags."""
    history, seen, drawn = (held[k][1] for k in STREAMS[1:])
    return dict(CATMFBRP=put(history, [p for p, _ in history_places(history)], tags, gone, 'the history'),
                CATSeeBodyCont=put(seen, seen_places(seen), tags, gone, 'the list of shown bodies'),
                CATCGRCont=display(drawn, tags, gone, sides))


def swap(raw, anew=True):
    """anew=False keeps the old bodies and gives them new tags. That is the control for everything but the bodies."""
    try:
        held = containers(raw)
        cgm, tags, gone, sides = geometry(held['CGMGeom'][1], built226.results(held['CATMFBRP'][1]), anew)
        out = dict(renumber(held, tags, gone, sides if anew else None), CGMGeom=cgm)
        return Made(repack(raw, {held[k][0]: v for k, v in out.items()}), tags, gone)
    except ERRORS as why:
        if isinstance(why, Open):
            raise
        raise Open(f'{type(why).__name__}: {why}') from None


def write(raw, anew=True, apart=False):
    """The same part with every stored body of a feature written anew. apart=True gives it an identity of its own."""
    made = swap(raw, anew).raw
    return own(made) if apart else made


# What is the same, and what is not -------------------------------------------------------------------

def spans(pairs):
    """Half-open ranges of bytes from a list of (from, to), joined where they touch."""
    out = []
    for a, b in pairs:
        if out and out[-1][1] == a:
            out[-1][1] = b
        else:
            out.append([a, b])
    return out


def compare(raw, new):
    """The two parts stream by stream. Positions are those of the logical streams, before and after."""
    a, b, held, made = layout(raw), layout(new), containers(raw), containers(new)
    need(a.keys() == b.keys() and all(a[s][:3] == b[s][:3] for s in a), 'another directory')
    label = {held[k][0]: k for k in STREAMS}
    out = dict(streams=sum(r[1] == 2 for r in a.values()), other=sorted(label.get(s, a[s][0]) for s in a if a[s][3] != b[s][3]))

    def other(x, y):
        need(len(x) == len(y), 'two lengths')
        return spans((i, i+1) for i in range(len(x)) if x[i] != y[i])
    sides = []
    for blob in (held['CGMGeom'][1], made['CGMGeom'][1]):
        book = brep206.walk(blob)
        sides.append((blob, book, head(blob, book)))
    (x, p, one), (y, q, two) = sides
    stay = [t for t in p.records if t in q.records]
    said = lambda r: (r.kind, r.flags, r.data)              # the step from the record before may be another one
    need(all(said(p.records[t]) == said(q.records[t]) for t in stay), 'a record that should stay')
    lost, more = ([r for t, r in k.records.items() if t not in z.records] for k, z in ((p, q), (q, p)))
    plain = lambda rows: Counter((r.kind, r.flags, links(r)[1]) for r in rows)
    out['CGMGeom'] = dict(
        size=(len(x), len(y)), length=(1, 5), versions=dict(at=(5, one.count_at-2), same=x[5:one.count_at] == y[5:two.count_at]),
        head=dict(at=(one.count_at, p.begin), records=(one.count, two.count), shown=(one.listed, two.listed), rest_same=one.rest == two.rest),
        kept=dict(records=len(stay), before=spans((p.records[t].start, p.records[t].end) for t in stay),
                  after=spans((q.records[t].start, q.records[t].end) for t in stay)),
        bodies=dict(records=(len(lost), len(more)), tags=[(r[0].tag, r[-1].tag) for r in (lost, more)],
                    before=spans((r.start, r.end) for r in lost), after=spans((r.start, r.end) for r in more),
                    same_but_for_references=sum((plain(lost) & plain(more)).values())),
        foot=dict(at=((p.end, len(x)), (q.end, len(y))), limit=(one.limit, two.limit), rest_same=one.foot == two.foot))
    for k in STREAMS[1:3]:
        out[k] = dict(size=len(held[k][1]), other=other(held[k][1], made[k][1]))
    a, b = layout(held['CATCGRCont'][1]), layout(made['CATCGRCont'][1])
    out['CATCGRCont'] = {a[s][0] if a[s][0] == 'SurfacicReps' else 'scene': dict(size=len(a[s][3]), other=other(a[s][3], b[s][3]))
                         for s in a if a[s][3] != b[s][3]}
    return out


def forms(raw):
    """How the records of the bodies say what they say, {form: records}. No number and no tag, so bodies of any shape compare."""
    book, held, _, _ = shapes_of(raw)
    inside = below(book, held)
    outside = below(book, [t for t in book.records if t not in inside])
    say = {}
    for g, h in held.items():
        say[g] = 'group '+('with' if len(links(book.get(g))[1]) == 31 else 'without')+' a box'
        for shell, faces in h.solid.shells.items():
            say[shell] = 'shell, '+('a' if any(f.member < 0 for f in faces) else 'no')+' normal into the material'
            for f in faces:
                if h.surfaces[f.tag].kind == brep206.PLANE:
                    r = book.get(f.surface)
                    say[f.surface] = f'plane {"without" if r.data[24] >> 6 == 3 else "with"} a range'+', also of a sketch or plane'*(f.surface in outside)
                for u in (u for q in f.loops for u in q.uses):
                    r = book.get(u.curve)
                    _, tail = links(r)
                    if r.kind == LINE:
                        form, low, high = tail[0], *struct.unpack_from('<2d', tail, len(tail)-16)
                        say[u.curve] = ('line by point and direction' if form == 0 else 'line along an axis of the chart') + \
                            (', runs up to 0' if high <= 0 and form else '')
        for e, x in h.solid.edges.items():
            say[e] = f'edge {links(book.get(e))[1].hex()}'
            for w in {w for end in x.stations for w in end if book.get(w).kind in brep206.WRAPPER}:
                names, tail = links(book.get(w))
                if len(names) != 2 or tail[0] not in (10, 11) or tail[1] not in (1, 3) or len(tail) < (75 if tail[1] == 3 else 43):
                    say[w] = 'tie of an edge, another form'
                    continue
                v = struct.unpack_from('<9d' if tail[1] == 3 else '<5d', tail, 3)
                ends = abs(v[0]-v[-2]) < 1e-9 and abs(v[1]-v[-1]) < 1e-9
                way = 'with one number' if tail[1] == 1 else 'with factor -1' if v[5] == -1 else 'with factor 1' if v[5] == 1 else 'with another factor'
                say[w] = f'tie of an edge {way}, range '+('of the edge' if ends else '10 km' if v[1]-v[0] > 1e6 else 'between')
    return Counter(say.values())


# The checks ---------------------------------------------------------------------------------------------

def shapes_of(raw):
    """(book, {group: the placed body}) for every result with a volume, and the history."""
    held = containers(raw)
    book, history, out, memo = brep206.walk(held['CGMGeom'][1]), built226.results(held['CATMFBRP'][1]), {}, {}
    for v in (v for all_ in history[0].values() for v in all_):
        r = book.records.get(v['body'])
        if r and r.kind == BODY and book.get(links(r)[0][0]).kind == SOLID:
            out[r.tag] = brep206.shape(book, brep206.solid(book, links(r)[0][0]), memo=memo)
    return book, out, history, held


class Grid:
    """One number for all points within two micrometres. Shared by the parts that are compared."""
    def __init__(self):
        self.cells, self.count = defaultdict(list), 0

    def __call__(self, p):
        near = [(int(x // .01)-1, int(x // .01), int(x // .01)+1) for x in p]
        for q, n in (x for i in near[0] for j in near[1] for k in near[2] for x in self.cells.get((i, j, k), ())):
            if dist(p, q) < .002:
                return n
        self.count += 1
        self.cells[tuple(x[1] for x in near)].append((p, self.count))
        return self.count


def places(raw, round_):
    """Where everything lies that a stream names, without a tag. This does not use what `swap` knows. round_ is a Grid.

    An edge is given by its ends and its middle, a face by its edges. {(stream, who names it): place}."""
    book, held, history, streams = shapes_of(raw)
    at = {}
    for g, h in held.items():
        edges = {}
        for faces in h.solid.shells.values():
            for f in faces:
                for q in f.loops:
                    for k, u in enumerate(q.uses):
                        a, b, _ = h.limits[q.tag, k]
                        e = h.solid.edges[u.edge]
                        edges.setdefault(u.edge, (*sorted((round_(h.places[e.start]), round_(h.places[e.end]))),
                                                  round_(h.surfaces[f.tag].at(*h.curves[u.curve].at((a+b)/2)))))
                at[f.tag] = 'face', tuple(sorted(edges[u.edge] for q in f.loops for u in q.uses))
        at |= {e: ('edge', x) for e, x in edges.items()} | {v: ('corner', round_(x)) for v, x in h.places.items()}
        at[g] = 'body', tuple(sorted(at[f.tag] for fs in h.solid.shells.values() for f in fs))
    say = lambda t: at.get(t, ('kept', t) if t in book.records else ('no record',))
    out = {('history', *who): say(u32(streams['CATMFBRP'][1], p)) for p, who in history_places(streams['CATMFBRP'][1])}
    for k, row in enumerate(built226.lists(streams['CATSeeBodyCont'][1])):
        out['CATSeeBodyCont', k] = tuple(sorted(map(say, row), key=str))
    out['head of CGMGeom'] = tuple(sorted(map(say, head(streams['CGMGeom'][1], book).listed), key=str))
    for n, view in enumerate(_views(streams)):
        t = view.tags
        out['display', n, 'body'] = say(t.group)
        out['display', n, 'rest'] = tuple(sorted((say(x) for x in (*t.faces, *t.edges.values(), *t.points.values())), key=str))
    return out


def _views(streams):
    found, shut = display232.read(display232.unpacked(streams['CATCGRCont'][1]))
    need(not shut, 'a mesh that does not read')
    return found


def untouched(raw, before):
    """What differs from the part before, beyond its bodies and the tags that name them. [text], empty as it has to be.

    A part with an identity of its own gets the old one back first. So a place that was forgotten shows as well."""
    ours, theirs = identities(raw), identities(before)
    bad = []
    if ours != theirs:
        need(len(ours) == len(theirs), 'another number of identities')
        bad += ['identity: one of the document before is left']*any(x in raw for p in set(theirs)-set(ours) for x in spellings(p))
        raw = renamed_to(raw, dict(zip(ours, theirs)))
    a, b, held, made = layout(before), layout(raw), containers(before), containers(raw)
    if a.keys() != b.keys() or any(a[s][:3] != b[s][:3] for s in a):
        return bad+['another directory']
    bad += [f'another stream {a[s][0]}' for s in a if a[s][3] != b[s][3] and s not in {held[k][0] for k in STREAMS}]

    def blank(blob, at):
        out = bytearray(blob)
        for p in at:
            out[p:p+4] = bytes(4)
        return bytes(out)
    for k, at in (('CATMFBRP', lambda x: [p for p, _ in history_places(x)]), ('CATSeeBodyCont', seen_places)):
        bad += [f'another {k}, apart from its tags']*(blank(held[k][1], at(held[k][1])) != blank(made[k][1], at(made[k][1])))
    one, two = brep206.walk(held['CGMGeom'][1]), brep206.walk(made['CGMGeom'][1])
    first, second = head(held['CGMGeom'][1], one), head(made['CGMGeom'][1], two)
    bad += ['another head or foot of the solid stream']*((first.rest, first.foot) != (second.rest, second.foot))
    said = lambda r: (r.kind, r.flags, r.data)
    bad += ['a record of a sketch or a plane is another one']*any(said(r) != said(two.records[t]) for t, r in one.records.items() if t in two.records)
    a, b = layout(held['CATCGRCont'][1]), layout(made['CATCGRCont'][1])
    drawn, texts = lambda s: s == 'SurfacicReps' or s == 'MainDataStream', []
    if a.keys() != b.keys() or any(a[s][:3] != b[s][:3] or a[s][3] != b[s][3] and not drawn(a[s][0]) for s in a):
        return bad+['another display, apart from its meshes']
    for payload in (held['CATCGRCont'][1], made['CATCGRCont'][1]):
        streams_ = display232.unpacked(payload)
        scene, reps, out, p = streams_['scene'], streams_['reps'], [], 0
        for _, x, y in display232.spans(scene):
            q = display232.decode_block(scene[x:y])
            out.append(scene[p:x])
            r = display232.decode_reps(reps[q['reps']:q['reps']+u32(reps, q['reps']+1)])
            # Rows go by tag, so they can stand in another order. The side of a face is that of the new shell.
            out.append([{k: v for k, v in q.items() if k not in ('tag', 'faces', 'looks', 'groups')}, sorted(map(repr, q['faces'])), sorted(map(repr, q['looks'])),
                        [(g, sorted(map(repr, rows))) for g, rows in q['groups']], r['head'], sorted(repr(f[1:-1]) for f in r['faces']),
                        sorted(repr(e[1:3]) for e in r['edges']), len(r['corners'])])
            p = y
        texts.append(out+[scene[p:]])
    return bad+['another mesh, apart from its tags']*(texts[0] != texts[1])


def rested(raw, before):
    """Leads of tools.judge232 in the new part that the part before does not explain.

    A record that stayed has those that it had. New ones have none, or as many as the old ones, where only the tags are new."""
    one, two = (containers(x)['CGMGeom'][1] for x in (before, raw))
    then, now = judge232.judge(one), judge232.judge(two)
    a, b = set(brep206.walk(one).records), set(brep206.walk(two).records)
    bad = []
    for rule in judge232.LEADS:
        old, new = then.where[rule], now.where[rule]
        more, fewer = [t for t in new if t not in a], [t for t in old if t not in b]
        if set(new) & a & b-set(old) or len(more) not in (0, len(fewer)):
            bad.append(f'{rule}, {len(new)} times, {len(old)} before')
    return bad


def boxed(raw, before=None):
    """Boxes of bodies. Each holds its corners. With the part before it is also that of the faces, or the one it was."""
    book, held, history, _ = shapes_of(raw)
    if before is None:
        return [x for h in {h.solid.tag: h for h in held.values()}.values() for x in body232.boxes(book, h)]
    was, _, then, _ = shapes_of(before)
    old = {v['key']: v['body'] for all_ in then[0].values() for v in all_}
    same = {v['body'] for all_ in history[0].values() for v in all_ if v['body'] in held and v['key'] in old and
            body232.held_box(book.get(v['body'])) == body232.held_box(was.get(old[v['key']]))}
    return [x for h in {h.solid.tag: h for h in held.values()}.values() for x in body232.boxes(book, h, close=True)
            if 'elsewhere' in x or not any(f' {g} ' in x for g in same)]


def check(raw, before=None):
    """`_check`, and a stream no reader gets through is a finding and not an error."""
    try:
        return _check(raw, before)
    except (ValueError, LookupError, struct.error, StopIteration, TypeError, ZeroDivisionError) as why:
        return {'bad': [f'a stream is not read: {type(why).__name__} {why}']}


def _check(raw, before=None):
    """What every reader says. Empty `bad` says that the streams agree, not that CATIA takes the part."""
    from catre.check_document import read_regions
    from tools import recipes194, ring232, unbuilt229
    out, bad = {}, []
    try:
        read_regions(raw)
    except ValueError as why:                               # CATIA leaves gaps and splits streams, so a native part may say this
        bad.append(f'regions: {why}')
    try:
        bad += ['file: '+x for x in judge232.frame(raw)]
        own_ = judge232.judge(containers(raw)['CGMGeom'][1])
        bad += ['judge232: '+x for x in own_.bad]
        if own_.leads:
            out['leads'] = own_.leads           # native parts leave these rules too
    except ERRORS as why:
        bad.append(f'judge232: not read, {why}')
    try:
        built = built226.check(raw)
        out['built226'] = built['verdict']
        bad += [f'built226: {built["verdict"]}, {f["first"]}' for f in built['features'] if f['missing'] or f['open']]
        bad += [f'built226: {k}' for part in ('between_the_streams', 'not_read', 'leads') for k in built[part]]
        bad += [f'recipes194: {kind}' for _, kind, found in recipes194.check(raw) if found]
        bad += [f'unbuilt229: {k}' for k in unbuilt229.check(raw)[0]]
        book, held, _, streams = shapes_of(raw)
        volumes = {h.solid.tag: h for h in held.values()}
        out['volumes_mm3'] = [round(h.integrate()['volume'], 6) for h in volumes.values()]
        bad += ['brep206: '+x for h in volumes.values() for x in body232.findings(h, book)]
        for view in _views(streams):
            if view.tags.group in held:
                bad += ['display232: '+x for x in display232.check(view, held[view.tags.group], view.tags.group)]
            elif view.tags.group not in book.records:
                bad.append('display232: a mesh on a record that is not there')
        bad += ['box: '+x for x in boxed(raw, before)]
        plain = {k: v[0] for k, v in built226.streams(raw).items()}
        rows = ring232.empty192.read(plain['CATPrtCont'], loose=True)
        bad += ['modes: '+x for x in ring232.paired(plain['CATBRepModeContainer'], rows)]
        bad += ['history: '+x for x in ring232.ages(plain['CATMFBRP'], rows)]
        bad += ['catalogue: '+x for x in ring232.catalogued(plain['CATDocumentProperty'], plain['CATProdCont'])[0]]
        bad += ['preview: '+x for x in ring232.pictured(plain['CATPreview'])] if 'CATPreview' in plain else []
        if before is not None:
            grid = Grid()
            then, now = places(before, grid), places(raw, grid)
            bad += [f'places: {k} leads elsewhere' for k in dict.fromkeys(k[0] for k in then if now.get(k) != then[k])]
            bad += ['before: '+x for x in untouched(raw, before)]
            bad += ['leads: '+x for x in rested(raw, before)]
    except ERRORS as why:
        bad.append(f'open: {why}')
    return dict(out, bad=bad)


def survey(every=12, most=1_500_000):
    """One save of each public design of R21. Counts only."""
    from tools import corpus187
    rows = [r for r in body232.last() if r['release'] == 'R21'][::every]
    why, before, steps, seen = Counter(), Counter(), Counter(), Counter()
    sums, who, makers = Counter(designs=len(rows)), defaultdict(set), set()
    for r in rows:
        raw = (corpus187.WORK/r['file']).read_bytes()
        if len(raw) > most:
            sums['larger than asked'] += 1
            continue
        try:
            for k in forms(raw) if len(raw) < 300_000 else ():      # the large ones take minutes
                seen[k] += 1
                who[k].add(r['producer'])
            sums['forms read'] += len(raw) < 300_000
        except ERRORS:
            pass
        try:
            made = swap(raw)
        except Open as stop:
            sums['refused'] += 1
            why[' '.join(w for w in str(stop).split() if not any(c.isdigit() for c in w))] += 1
            continue
        old, new = check(raw)['bad'], check(made.raw, raw)['bad']
        fresh = [x for x in new if x not in old]
        sums.update({'written': 1, 'written, a new finding': bool(fresh), 'written, not checked to the end': any(x.startswith('open') for x in new),
                     'written, a finding before': bool(old)})
        before.update(re.sub(r'\d+', 'n', x) for x in old)
        why.update('after writing, '+x for x in fresh)
        makers.add(r['producer'])
        steps[min(4, sum(brep206.walk(containers(raw)['CGMGeom'][1]).get(t).kind == SOLID for t in made.tags))] += 1
    return dict(counts=sums, producers_written=len(makers), bodies_in_a_part={str(k): n for k, n in sorted(steps.items())},
                why=dict(why.most_common()), findings_before=dict(before.most_common()),
                forms={k: dict(designs=n, producers=len(who[k])) for k, n in seen.most_common()}, catia_tested=False)


def rules(every=1, most=200_000):
    """How often native parts of R21 keep each rule of tools.judge232: {rule: [parts asked, parts that leave it, producers of those,
    times asked, times left]}, and what was not read. One save of each public design up to `most` bytes, half a minute."""
    from tools import corpus187
    table, unread, not_read, parts = defaultdict(lambda: [0, 0, set(), 0, 0]), Counter(), Counter(), 0
    for r in [r for r in body232.last() if r['release'] == 'R21' and r['bytes'] < most][::every]:
        raw = (corpus187.WORK/r['file']).read_bytes()
        parts += 1
        try:
            found = judge232.judge(judge232.geometry(raw))
            found.asked['the frame of the file'] += 1
            found.where['the frame of the file'] += judge232.frame(raw)
        except (judge232.Unread, struct.error, IndexError) as why:
            not_read[str(why)] += 1
            continue
        unread.update(found.unread)
        for rule, n in found.asked.items():
            row, left = table[rule], len(found.where[rule])
            row[0], row[1], row[3], row[4] = row[0]+1, row[1]+(left > 0), row[3]+n, row[4]+left
            row[2] |= {r['producer']} if left else set()
    return dict(parts=parts, read=parts-sum(not_read.values()), not_read=dict(not_read), skipped=dict(unread),
                rules={k: [v[0], v[1], len(v[2]), v[3], v[4]] for k, v in sorted(table.items(), key=lambda x: (x[1][1], x[0]))})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('what', choices=('write', 'compare', 'check', 'survey', 'rules'))
    parser.add_argument('files', nargs='*', type=Path)
    parser.add_argument('--every', type=int, help='survey, rules: each n-th design, 12 and 1 where nothing is said')
    parser.add_argument('--own', action='store_true', help='write: a document of its own, so that CATIA can open it beside PART')
    parser.add_argument('--tags-only', action='store_true', help='write, compare: the old bodies under new tags')
    args = parser.parse_args(argv)
    if len(args.files) not in dict(write=(2,), compare=(1,), check=(1, 2), survey=(0,), rules=(0,))[args.what]:
        parser.error('files')
    raw, *more = [p.read_bytes() for p in args.files[:1 if args.what == 'write' else 2]] or [None]
    if args.what == 'survey':
        out = survey(args.every or 12)
    elif args.what == 'rules':
        out = rules(args.every or 1)
    elif args.what == 'check':
        out = check(raw, *more)
    else:
        new = write(raw, not args.tags_only, args.own)
        if args.what == 'write':
            with args.files[1].open('xb') as f:
                f.write(new)
            out = dict(check(new, raw), identity='its own' if args.own else 'that of the part before, so close one before the other is opened')
        else:
            out = dict(compare(raw, new), forms=dict(before=forms(raw), after=forms(new)))
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
