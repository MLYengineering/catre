"""H-226: does every stream of a part hold what a built feature has? Read-only.

    python3 -m tools.built226 PART [--json]    one line for each solid feature, with the first gap
    python3 -m tools.built226 survey           one save of each public design, needs the local index of tools.corpus187
    python3 -m tools.built226 swap             public saves with one stream of the save before in them, same need
    python3 -m tools.built226 controls         one link broken at a time in public saves, same need
    python3 -m tools.built226 reach            how many public designs each step of the plan covers, same need

Streams, in the order a writer fills them: specification (CATPrtCont), catalogue (CATDocumentProperty), history
(CATMFBRP), solid (CGMGeom), modes (CATBRepModeContainer), shown (CATSeeBodyCont), display (CATCGRCont).
A stream that does not read is an open question, never a finding. The best verdict is "no gap found". It means
that the checks listed in CHECKED found nothing, and says nothing about what NOT_CHECKED lists. It is no CATIA
result. tools.rebuild199 and tools.brep206 look at the shape.
"""
import argparse
from collections import Counter, defaultdict
import json
from math import sqrt
from multiprocessing import Pool
from pathlib import Path
import re
import struct

from tools import display232, place198, profile98, rows187
from tools.combine196 import scene
from tools.empty192 import OCTETS
from tools.unbuilt193 import State

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h226.json'
STREAMS = ('specification', 'catalogue', 'history', 'solid', 'modes', 'shown', 'display')
NAMES = dict(specification='CATPrtCont', catalogue='CATDocumentProperty', history='CATMFBRP', solid='CGMGeom', modes='CATBRepModeContainer',
             shown='CATSeeBodyCont', display='CATCGRCont')
FIXED = ('CATDocumentProperty', 'GesToler', 'Data', 'Indexe', 'CATPreview')         # streams of the document, not containers
FINE, GAP = 'no gap found', 'gap found'
CHECKED = (
    'specification: no mark for an update, no failed update, a Solid as its result',
    'catalogue: the type of each row leads to a place, and the place to the same family',
    'history: a result for the tool and the solid, the solid made from the tool and from the solid before, every source of a face there and '
    'listed in an input, result numbers in the names of faces there',
    'solid: a body for both, listed faces below it, every record below a face there and of the right kind, planes and cylinders readable, each '
    'edge of the solid between two faces, a cut face on the surface of a face it came from',
    'solid, for sketches, axes and planes: edges and corners below the body of their result',
    'modes: feature and solid listed with their current identifiers',
    'shown: the body of a shown solid is listed, and every listed body is a record',
    'display: a mesh under the solid that is shown, its faces under the tags of that body',
    'lengths of Data and Indexe in GesToler, CATProdCont there')
NOT_CHECKED = (
    'whether the shape is the one the dimensions ask for, in the solid, the sketch outlines and the mesh',
    'which element of an outline a wall came from',
    'limits, charts and signs of faces and edges, and surfaces other than planes and cylinders beyond their class',
    'the product, the preview and the other streams, beyond being there',
    'use counts of the catalogue and the other rules under leads: some saves by CATIA break them too',
    'bytes nobody has read')
# Surfaces, as the book of place198.Kernel names them. A fillet, chamfer, offset or alias names what it results in.
SURFACES = {0x27: 'plane', 0x28: 'cylinder', 0x29: 'cone', 0x2a: 'sphere', 0x2b: 'torus',
            0xc8: 'plane', 0xc9: 'cylinder', 0xca: 'cone', 0xcb: 'sphere', 0xcc: 'torus'}
NAMED = {0x2e, 0x30, 0x37, 0x38, 0x3b}, {0xd6, 0xef, 0xf0, 0xf1, 0xf2, 0xf3, 0xf4, 0xf5}     # B2 and B5, E5
TOOL = {'Pad', 'Pocket', 'Hole', 'Shaft', 'Groove'}         # these keep the body they add or cut, beside the solid
COPIES = {'RectPattern', 'CircPattern', 'UserPattern', 'Mirror'}         # their solid does not always name the solid before
PLAINLY = {'PRTSketch', 'SketchSupport', '2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection', 'GSMPlane'}
GROUP, FACE = 0x5b, 0x5f
# What a record is, by its class. E5 writes classes of its own.
ROLE = {0x5b: 'group', 0x65: 'volume', 0x60: 'region', 0x61: 'shell', 0x5c: 'wire', 0x64: 'point', 0x5f: 'face', 0x62: 'loop', 0x5e: 'edge', 0x5d: 'corner'}
ROLE_E5 = {0x1f4: 'group', 0x20d: 'volume', 0x201: 'region', 0x208: 'shell', 0x1f6: 'wire', 0x20c: 'point', 0x200: 'face', 0x209: 'loop',
           0x1ff: 'edge', 0x1fe: 'corner'}
BELOW = dict(group={'volume', 'shell', 'wire', 'point'}, volume={'region'}, region={'shell'}, shell={'face'}, wire={'edge'}, point={'corner'})
ERRORS = (ValueError, IndexError, KeyError, TypeError, StopIteration, RecursionError, struct.error, rows187.Stop)
WIDE = 1 << 32


class Open(ValueError):
    """Something this reader does not read. Nothing follows for the part."""


def demand(ok, why):
    if not ok:
        raise Open(why)


def vectors(blob):
    """CATBRepModeContainer: eight lists, a count, then that many lists."""
    at, out = 0, []

    def take():
        nonlocal at
        n, = struct.unpack_from('<I', blob, at)
        demand(n <= (len(blob)-at-4)//4, 'mode list')
        at += 4+4*n
        return struct.unpack_from(f'<{n}i', blob, at-4*n)
    head = [take() for _ in range(8)]
    n, = struct.unpack_from('<I', blob, at)
    at += 4
    demand(n <= 16, 'mode tables')
    out = [take() for _ in range(n)]
    demand(len(head[5]) == len(head[1])+len(head[6]), 'mode identifiers')
    return head, out


def results(blob):
    """CATMFBRP: {object: its results, oldest first}, {cell: tags of its record in CGMGeom}, {cell: its mark}, the head,
    {cell: (the result it was made for, the cells it came from)}, and where a number stands, for the controls.

    The layout of names190.history, versions 10 to 16, with what it drops: second, shown, the tags and the marks.
    unbuilt193.history stops at a result without a body, such as that of an imported curve.
    """
    u = lambda p, n: int.from_bytes(blob[p:p+n], 'little')
    version, of, cells, marks, made_from, spots = u(0, 2), defaultdict(list), {}, {}, {}, {}
    demand(10 <= version <= 16 and blob[2:3] == b'\1', 'history version')

    def words(p, wide):
        n, p = u(p, wide), p+wide
        demand(p+4*n <= len(blob), 'history list')
        return struct.unpack_from(f'<{n}I', blob, p), p+4*n

    def tags(p):
        found, n, p = [], u(p, 2), p+2
        for _ in range(n):
            four = u(p, 2) == 4
            found += [u(p+2, 4)]*four
            p += 2+4*four
        return tuple(found), p
    p = 11 if version >= 16 else 7
    for kind in (2, 3):
        count, p = u(p, 4), p+4
        for _ in range(count):
            number, q = u(p+2, 4), p+10
            end = q+u(p+6, 4)
            demand(u(p, 2) == kind and end <= len(blob), 'history row')
            if kind == 2:
                second, serial, shown = u(q+1, 4), u(q+11, 4), blob[q+15] == 1
                nodes, q = words(q+16, 4 if version > 10 else 2)
                _, q = words(q, 2)
                spots['body', number] = q+4
                held, q = tags(q)
                spots['inputs', number] = q+2
                made, q = words(q, 2) if version >= 12 else ((), q)
                demand(q+4*(version >= 13) == end, 'history row')
                of[serial].append(dict(key=number, second=second, shown=shown, nodes=nodes, body=held[0] if held else None, inputs=made))
            else:
                owner = u(q, 4)
                sources, q = words(q+4, 2)
                spots['sources', number], made_from[number] = q-4*len(sources), (owner, sources)
                q += 1
                for _ in range(2):
                    q += 2+u(q, 2)
                wide = 2 if version >= 15 else 1
                marks[number] = u(q, wide)
                _, q = words(q+wide, 2)
                spots['tag', number] = q+4
                cells[number], q = tags(q)
                demand(0 <= end-q <= 1, 'history row')
            p = end
    demand(p+4 <= len(blob), 'end of the history')
    if not u(p, 4):                     # no table of imported names. Then the rows of attributes, and a closing list
        count, p = u(p+4, 4), p+8
        for _ in range(count):
            demand(u(p, 2) == 5, 'attribute row')
            p += 10+u(p+6, 4)
        demand(p+6 <= len(blob), 'end of the history')
    return {k: sorted(v, key=lambda r: r['key']) for k, v in of.items()}, cells, marks, u(3, 4), made_from, spots


def places(blob):
    """CATDocumentProperty: {place: (family or None, use count)}. Place 0 is the document.

    The layout of tools.catalog151.locators, which reads the symbols of R21 that our writers make and refuses any other.
    Here only the identifier of the family and the count behind it are read, in every release seen.
    """
    found, end = [], 0
    for m in OCTETS.finditer(blob):
        if m.start() < end:
            continue
        n, = struct.unpack('<I', m[1])
        octets, end = blob[m.end():m.end()+3*n], m.end()+3*n
        demand(octets[::3] == b';'*n and blob[end:end+2] == b'\x9f\x22' and blob[end+6:end+7] == b'\x22' and blob[end+11:end+12] in (b'\x22', b'\x23'),
               'an entry of the catalogue')
        text = octets[2::3]
        found.append((text[2:18] if text[:2] == b'\x11\x03' else None, struct.unpack_from('<I', blob, end+12)[0]))
    numbers = [struct.unpack('<I', x)[0] for x in re.findall(rb'\$(....)', blob[end:], re.S)]
    demand(found and len(numbers)+1 == len(found) and len({0, *numbers}) == len(found), 'the places of the catalogue')
    return dict(zip([0]+numbers, found))


def lists(blob):
    """CATSeeBodyCont: five lists of tags. The first names the shown bodies."""
    at, out = 0, []
    while at < len(blob):
        n, = struct.unpack_from('<I', blob, at)
        demand(n <= (len(blob)-at-4)//4, 'list of shown bodies')
        out.append(struct.unpack_from(f'<{n}I', blob, at+4))
        at += 4+4*n
    return out


def counter(data, at):
    """80 + n in one byte, or a mask of the bytes that follow."""
    lead, at, n = data[at], at+1, 0
    if lead >= 0x80:
        return lead-0x80, at
    demand(lead and lead & 7 == 0 and lead <= 0x38, 'count')
    for k in range(3):
        if lead >> 3+k & 1:
            n |= data[at] << 8*k
            at += 1
    return n, at


class Solids:
    """CGMGeom: the records by tag, the tags its header lists as shown, and the faces below a group."""
    def __init__(self, blob):
        demand(len(blob) > 5 and struct.unpack_from('<I', blob, 1)[0] == len(blob)-5, 'length of the geometry')
        self.kernel = place198.Kernel(blob)
        self.book, self.listed, self.whole, self.plain, self.known = self.kernel.book, None, False, {}, {}
        if self.kernel.form == 'E5':
            p = min(j for a in (3, 0x13, 0x43, 0x53) if (j := blob.find(bytes((0xe5, 0x0d, a, 0xc8, 0)), 0, 4200)) > 0)
            while blob[p:p+2] == b'\xe5\x0d' and p+13 <= len(blob):
                kind, size, tag = struct.unpack_from('<HHxxI', blob, p+3)
                self.plain[tag] = kind
                p += 13+size
        at = 5
        for lists in (1, 2):                    # one or two version texts, then the count of records and the list
            at += 4+struct.unpack_from('<I', blob, at)[0]
            try:
                count, p = counter(blob, at+2)
                n, p = counter(blob, p)
                demand(n <= len(blob)-p, 'list')
                found = []
                for _ in range(n):
                    tag, p = counter(blob, p)
                    found.append(tag)
            except (Open, IndexError):
                continue
            if blob[p:p+1] == b'\x17' and blob[p+1] in (0, 1):
                self.listed, self.whole = tuple(found), count == len(self.book)
                break

    @staticmethod
    def near(tag, data, at):
        """A distance, back or forward."""
        mask, at = data[at], at+1
        wide = 0 if mask & 1 else mask >> 2
        step = mask >> 2 if mask & 1 else int.from_bytes(data[at:at+wide], 'little')
        return tag+1+step if mask & 2 else tag-step, at+wide

    def members(self, tag):
        data = self.book[tag][1]
        n, at = counter(data, 0)
        out = []
        for _ in range(n):
            if self.kernel.form == 'B2':
                found, at = self.near(tag, data, at)
                out.append(found)
            else:
                found, at = counter(data, at)
                out.append(found)
        return out

    def code(self, tag):
        """The class byte as it stands in the stream. place198 translates those of E5 and drops their upper byte."""
        return self.plain.get(tag, self.kernel.kind(tag))

    def role(self, tag):
        return (ROLE_E5 if self.kernel.form == 'E5' else ROLE).get(self.code(tag)) if tag in self.book else None

    def links(self, tag):
        """What a record names. An edge: a curve or none, two corners, two stations. R21 writes no count for it."""
        role = self.role(tag)
        if self.kernel.form != 'B2' or role not in ('edge', 'corner', 'point'):
            return self.members(tag)
        data, at, out = self.book[tag][1], 0, []
        while at < len(data)-1 and (role == 'edge' or not out):
            found, at = self.near(tag, data, at)
            out.append(found)
        demand(out and (role != 'edge' or at == len(data)-1), 'references of a record')
        return out

    def carrier(self, face):
        tag = self.members(face)[0]
        for _ in range(8):
            if self.code(tag) not in NAMED[self.kernel.form == 'E5']:
                break
            bare = self.kernel.form == 'B2' and self.code(tag) in (0x2e, 0x30)          # these two have no count in front
            tag = self.kernel.refs(tag, 1)[0] if bare else self.members(tag)[0]
        return tag

    def surface(self, face):
        return SURFACES.get(self.code(self.carrier(face)), 'free')

    def below(self, group):
        """{'face', 'edge', 'corner': tags below a group}, the faces beside each edge, and what is broken on the way.

        A record that is not there is a finding only where the stream reads to its end.
        """
        if group in self.known:
            return self.known[group]
        out, sides, broken, seen, todo = dict(face=set(), edge=set(), corner=set()), Counter(), Counter(), set(), [group]
        while todo:
            tag = todo.pop()
            if tag in seen:
                continue
            seen.add(tag)
            role = self.role(tag)
            if role in out:
                out[role].add(tag)
            try:
                named = self.links(tag)
                if any(t not in self.book for t in named):
                    if not self.whole:
                        break
                    broken[f'a record names one that is not there: {role}'] += 1
                    continue
                if role in BELOW:
                    good, down = named and all(self.role(t) in BELOW[role] for t in named), named
                elif role == 'face':
                    good, down = len(named) > 1 and all(self.role(t) == 'loop' for t in named[1:]) and self.sound(tag), named[1:]
                elif role == 'loop':            # a curve in the chart and an edge for each side, then the surface
                    good, down = len(named) % 2 and all(self.role(t) == 'edge' for t in named[1::2]), named[1::2]
                    sides.update(down)
                elif role == 'edge':
                    good, down = len(named) in (4, 5) and all(self.role(t) == 'corner' for t in named[-4:-2]), named[-4:-2]
                else:
                    good, down = role == 'corner' and self.role(named[0]) is None, ()
                # Only a point at the origin is all zeros.
                good = good and any(self.book[tag][1]) and all(any(self.book[t][1]) or self.kernel.kind(t) == 2 for t in named)
            except ERRORS:
                good, down = False, ()
            if not good:
                broken[f'a record does not read: {role}' if role else 'a record of another class'] += 1
            todo += [t for t in down if t in self.book]
        else:
            self.known[group] = out, sides, broken
            return self.known[group]
        raise Open('the records end early')

    def sound(self, face):
        """A plane or cylinder has to read. Of any other surface only the class is known, or not even that."""
        try:
            tag = self.carrier(face)
        except ERRORS:
            tag = self.members(face)[0]
        found = {0x27: self.kernel.plane, 0x28: self.kernel.cylinder}.get(self.kernel.kind(tag))
        return bool(found(tag) if found else any(self.book[tag][1]))

    def same_surface(self, a, b):
        """Two faces on one plane or cylinder. None where neither the record nor its values can say it."""
        try:
            a, b = self.carrier(a), self.carrier(b)
        except ERRORS:
            return None
        if a == b or self.book[a] == self.book[b]:
            return True
        k, kind = self.kernel, self.kernel.kind(a)
        if kind != k.kind(b):
            return False
        dot = place198.dot
        if kind == 0x27:
            p, q = k.plane(a), k.plane(b)
            return abs(dot(p.n, q.n)) > 1-1e-6 and abs(dot(place198.sub(p.p, q.p), p.n)) < 1e-3
        if kind == 0x28:
            (p, r), (q, t) = k.cylinder(a), k.cylinder(b)
            way = place198.sub(q.p, p.p)
            return abs(dot(p.d, q.d)) > 1-1e-6 and abs(r-t) < 1e-3 and sqrt(max(0, dot(way, way)-dot(way, p.d)**2)) < 1e-3
        return None


def drawn(blob):
    """CATCGRCont: {serial: meshes on it}, and the face tags of each block of SurfacicReps."""
    found = profile98.entries(blob)
    name = {number: text for text, kind, _, number, _ in found if kind == 1}
    tree = next(data for text, kind, data, _, parent in found if kind == 2 and text == 'MainDataStream' and name.get(parent) == 'SceneGraph')
    hangs = Counter()
    for serial, _, _, meshes in scene(tree):
        hangs[serial] += meshes
    sets, reps = [], next((data for text, kind, data, _, _ in found if kind == 2 and text == 'SurfacicReps'), b'')
    size = {0x32: 0, 0x33: 24, 0x34: 24, 0x35: 16, 0x38: 28}
    at = 0
    while at < len(reps):
        demand(reps[at] == 255, 'block of faces')
        stop = at+struct.unpack_from('<I', reps, at+1)[0]
        demand(at+14 < stop <= len(reps), 'block of faces')
        p, tags = at+14, set()
        while p+47 <= stop:
            if tags and display232.shared(reps[at:stop], p-at, len(tags)):
                break                           # the first edge, which can look like a face where its curve is a free one
            if reps[p+5:p+7] == b'\0\x33' and reps[p+7] in size and reps[p+4] == 2+size[reps[p+7]]:
                end = p+8+size[reps[p+7]]+41
            elif reps[p+4:p+6] in (b'\0\0', b'\xff\xff'):
                end = p+47
            else:
                break                           # edges begin
            if end > stop or reps[end-1] not in (1, 255):
                break
            tags.add(struct.unpack_from('<I', reps, p)[0])
            p = end
        sets.append(tags)
        at = stop
    return hangs, sets


def streams(raw):
    held = defaultdict(list)
    containers, fixed = profile98.catalog(raw)
    for e in containers:
        held[e['type']].append(e['payload'])
    for key, data in fixed.items():
        if key.split('/')[-1] in FIXED:
            held[key.split('/')[-1]].append(data)
    return held


class Part:
    """`held` is {type: [streams]}, so that a control can put the stream of another save into it."""
    def __init__(self, held):
        demand(len(held['CATPrtCont']) == 1, 'one specification is needed')
        self.held, self.unread = held, {}
        self.state = State(held['CATPrtCont'][0], (held['CATMFBRP'] or [b''])[0])
        demand(self.state.part is not None, 'no part object')
        if self.state.unread:
            self.unread['specification'] = f'{self.state.unread} rows do not read'

        def read(stream, work):
            if not held[NAMES[stream]]:
                return None                     # not there: each feature says so
            try:
                found = work(held[NAMES[stream]][0])
                demand(found is not None, 'the table does not read')
                return found
            except ERRORS as stop:
                self.unread[stream] = str(stop) or type(stop).__name__
        self.history, self.cells, self.marks, self.head, self.made_from, self.spots = read('history', results) or (None,)*6
        self.solids = read('solid', Solids)
        self.modes = read('modes', vectors)
        self.display = read('display', drawn)
        self.places, self.seen = read('catalogue', places), read('shown', lists)
        self.results = {v['key']: v for all_ in (self.history or {}).values() for v in all_}
        # R19 writes version 10 or 11 of the history. It says from which faces a face came, not from which results a result.
        self.named_inputs = any(v['inputs'] for v in self.results.values())
        self.beyond = 0                         # results whose records lie behind the point where the stream still reads
        self.under = defaultdict(list)          # feature: the rows below it
        for row in self.state.objects:
            at, n = row, 0
            while at in self.state.links and n < 30:
                if self.state.kind(at) == 'PRTSketch' or 'NewActivity' in self.state.fields[at]:
                    self.under[at].append(row)
                    break
                at, n = self.state.links[at]['owner'], n+1
        for f in self.state.features():         # and below the sketches of its outline
            profile = self.state.target(f, 'Profile')[0]
            drawn_ = self.state.links[profile]['links'].get('ProfileList') if profile is not None else None
            self.under[f] += [x for s in drawn_ if isinstance(s, int) for x in self.under.get(s, ())] if isinstance(drawn_, list) else []

    def features(self):
        """Solid features, in the order of the rows: what stands in a body and has a solid as its result."""
        s = self.state
        for f in s.features():
            solid, _ = s.target(f, 'ResultOUT')
            if solid is None and 'ResultIN' not in s.fields[f]:
                continue
            if solid is None or s.kind(solid) == 'Solid':
                yield f, solid

    def _specification(self, f, solid):
        s = self.state
        if solid is None:
            return 'its result leads to no solid'
        if '__UpdateError' in s.fields[f]:
            return 'its last update failed'
        if s.stale(f):
            return 'it waits for an update'
        return None

    def misplaced(self, rows):
        """Rows whose type leads to no place of the catalogue, or to the place of another family."""
        types, out = self.state.doc.types, []
        for s in rows:
            tag = self.state.objects[s].get('tag')
            if tag and self.state.kind(s) != 'CATCatalogManager':
                demand(tag <= len(types), 'type of a row')
                place, body = types[tag-1]
                if place not in self.places or self.places[place][0] != bytes(body[2:18]):
                    out.append(s)
        return out

    def _catalogue(self, f, solid):
        lost = self.misplaced(self.under[f])
        return f'{len(lost)} rows have a type without a place in the catalogue' if lost else None

    def scopes(self, f, solid):
        """The result of the feature itself, its tool, and the one of its solid. The newest of each."""
        return tuple((self.history.get(x) or [None])[-1] for x in (f, solid))

    def faces(self, v):
        """The tags of the faces that a result lists."""
        demand(self.solids is not None, 'no body to compare with')
        tags = [t for n in v['nodes'] for t in self.cells.get(n, ())]
        if any(t not in self.solids.book for t in tags):
            demand(self.solids.whole, 'the records end early')
        return {t for t in tags if self.solids.kernel.kind(t) == FACE}

    def _history(self, f, solid):
        tool, result = self.scopes(f, solid)
        if self.state.kind(f) in TOOL and tool is None:
            return 'no result for its tool'
        if result is None and tool is None:
            return 'no result for its solid'
        known = {v['key'] for all_ in self.history.values() for v in all_}
        for what, v in (('tool', tool), ('solid', result)):
            if v is None:
                continue
            if v['body'] is None or not v['nodes'] and what == 'solid':
                return f'the result of its {what} has no '+('body' if v['body'] is None else 'faces')
            if any(n not in self.cells for n in v['nodes']):
                return f'the result of its {what} lists a face that is not there'
            if any(n not in known for n in v['inputs']):
                return f'the result of its {what} is made from one that is not there'
        if self.state.kind(f) in TOOL and result and result['inputs'] and tool['key'] not in result['inputs']:
            return 'its solid is not made from its tool'
        before = [v['key'] for v in self.history.get(self.state.target(f, 'ResultIN')[0], ())]
        if result and before and result['inputs'] and self.state.kind(f) not in COPIES and max(before) not in result['inputs']:
            return 'its solid is not made from the solid before'
        for what, v in (('tool', tool), ('solid', result)):
            sources = {c for n in v['nodes'] if self.made_from[n][0] == v['key'] for c in self.made_from[n][1]} if v else set()
            if sources-set(self.cells):
                return f'a face of its {what} comes from a cell that is not there'
            if v and v['inputs'] and sources-{n for i in v['inputs'] for n in self.results[i]['nodes']}:
                return f'a face of its {what} comes from a cell that none of its inputs lists'
        if self.state.active(f) == 1:
            held = [x['CurrentResolveScopeInfo']['value'] for s in self.under[f] if not self.state.stale(s)
                    for x in (self.state.fields[s],) if 'CurrentResolveScopeInfo' in x]
            if any(isinstance(n, int) and n not in known for n in held):
                return 'a name of a face below it holds the number of a result that is not there'
        return None

    def _solid(self, f, solid):
        book = self.solids.book
        for what, v in zip(('tool', 'solid'), self.scopes(f, solid)):
            if v is None:
                continue
            missing = [t for n in v['nodes'] for t in self.cells.get(n, ()) if t not in book]
            if v['body'] not in book or missing:
                demand(self.solids.whole, 'the records end early')
                return f'no body for its {what}' if v['body'] not in book else f'{len(missing)} faces or edges of its {what} are not there'
            if self.solids.role(v['body']) != 'group':
                return f'the body of its {what} is another record'
            below, sides, broken = self.solids.below(v['body'])
            if broken:
                return f'below the body of its {what}: {min(broken)}'
            if not below['face']:
                return f'the body of its {what} leads to no faces'
            tags = [t for n in v['nodes'] for t in self.cells[n]]
            if len(tags) != len(set(tags)):
                return f'two faces of its {what} are one record'
            if set(tags)-below['face']:
                return f'the body of its {what} has other faces than the history lists'
            if what == 'solid' and below['face'] != set(tags):
                return 'the body of its solid has other faces than the history lists'
            if what == 'solid' and any(n % 2 for n in sides.values()):
                return 'an edge of its solid is not between two faces'
            if what == 'solid' and self.state.kind(f) in TOOL:
                for n in v['nodes']:
                    owner, sources = self.made_from[n]
                    from_ = [self.cells[c][0] for c in sources if self.cells.get(c)] if owner == v['key'] and self.cells[n] else []
                    # Faces merged within the tolerance come from several. One of them gives the surface.
                    if from_ and all(self.solids.role(t) == 'face' for t in from_) and \
                            all(self.solids.same_surface(self.cells[n][0], t) is False for t in from_):
                        return 'a face of its solid lies on another surface than the face it came from'
        return None

    def _modes(self, f, solid):
        head, _ = self.modes
        ident = {s: o['ident'] for s, o in self.state.objects.items()}
        listed = list(zip(head[1]+head[6], head[5]))
        for what, s in (('the feature', f), ('its solid', solid)):
            held = [i for t, i in listed if t == s]
            if not held:
                return f'{what} is not listed'
            if any(i % WIDE != ident[s] % WIDE for i in held):
                return f'{what} is listed with an old identifier'
        return None

    def shown(self, f, solid):
        return any(v is not None and v['shown'] for v in self.scopes(f, solid))

    def _shown(self, f, solid):
        """The list of what is shown. An earlier feature needs nothing here."""
        listed = {t for one in self.seen for t in one}
        return 'its solid is shown and its body is not in the list' if any(
            v is not None and v['shown'] and v['body'] not in listed for v in self.scopes(f, solid)) else None

    def _display(self, f, solid):
        """Only the solid that the history shows is drawn. An earlier feature needs nothing here."""
        if not self.shown(f, solid):
            return None
        hangs, sets = self.display
        owner = self.state.links[f]['owner']
        if not any(hangs.get(s) for s in (f, solid, owner)):
            return 'its solid is shown and has no mesh'
        if not any(self.faces(v) in sets for v in self.scopes(f, solid) if v is not None and v['shown']):
            return 'the mesh belongs to another body'
        return None

    def judge(self, f, solid):
        """{stream: None when nothing was found, else the first gap}, and the streams left open."""
        out, unknown = {}, {}
        for stream in STREAMS:
            needs = {'catalogue': ('specification', 'catalogue'), 'solid': ('history', 'solid'), 'shown': ('history', 'shown'),
                     'display': ('history', 'solid', 'display')}.get(stream, (stream,))
            shut = next((self.unread[n] for n in needs if n in self.unread), None)
            if shut is not None:
                unknown[stream] = shut
            elif not self.held[NAMES[stream]]:
                out[stream] = 'the stream is not there'
            elif stream == 'specification':
                out[stream] = self._specification(f, solid)
            elif solid is None and stream != 'catalogue':
                out[stream] = 'no solid to look for'
            elif stream in ('solid', 'shown', 'display') and self.history is None:
                out[stream] = 'no history that leads to it'
            elif stream in ('solid', 'shown', 'display') and not any(self.scopes(f, solid)):
                out[stream] = 'no result that leads to it'
            else:
                try:
                    out[stream] = getattr(self, '_'+stream)(f, solid)
                except ERRORS as stop:
                    unknown[stream] = str(stop) or type(stop).__name__
        return out, unknown

    def report(self):
        s, rows = self.state, []
        for f, solid in self.features():
            row = dict(serial=f, kind=s.kind(f), name=next((v['value'] for v in s.objects[f]['fields'] if v['name'] == 'MMAlias' and
                                                          isinstance(v['value'], str)), None) or s.objects[f]['role'])
            if s.active(f) == 0:
                rows.append(dict(row, state='off', first=None, missing={}, open={}))
                continue
            found, unknown = self.judge(f, solid)
            missing = {k: v for k, v in found.items() if v}
            rows.append(dict(row, state=GAP if missing else 'open' if unknown else FINE,
                             first=next(iter(missing), None), missing=missing, open=unknown))
        between = self.between()
        states = {r['state'] for r in rows}
        skipped = [] if self.named_inputs or not self.results else ['this history does not say which results a result was made from']
        skipped += [f'{self.beyond} sketches, axes or planes: their records do not read'] if self.beyond else []
        return dict(verdict=GAP if GAP in states or between else 'open' if 'open' in states or self.unread else FINE, features=rows,
                    between_the_streams=between, leads=self.leads(), habits=self.habits(), not_read=dict(self.unread),
                    checked=list(CHECKED), not_checked=skipped+list(NOT_CHECKED), catia_tested=False)

    def between(self):
        """What the streams say about each other, whatever the feature. Empty in a part without a contradiction."""
        s, out = self.state, {}
        if self.history is not None and not self.state.unread:
            lost = [x for x in self.history if x not in s.objects]
            if lost:
                out['history names rows that do not exist'] = len(lost)
        if self.modes:
            head, tables = self.modes
            pairs = [(a, b) for a, b in zip(head[1]+head[6], head[5]) if a > 0]
            if len(tables) == 7:
                pairs += list(zip(tables[6], tables[5]))+list(zip(tables[2], tables[1]))
            lost = {a for a, _ in pairs if a not in s.objects}
            if lost and not s.unread:
                out['modes name rows that do not exist'] = len(lost)
            old = {a for a, b in pairs if a in s.objects and s.objects[a]['ident'] % WIDE != b % WIDE}
            if old:
                out['modes hold old identifiers'] = len(old)
            now = s.links[s.part]['links'].get('CurrentFeature')
            now = now[0] if isinstance(now, tuple) else now
            if len(head[0]) == 4 and isinstance(now, int) and head[0][-1] != now:         # R17 writes three numbers and no feature
                out['modes name another current feature'] = 1
        if self.history is not None and self.solids is not None and self.solids.listed is not None and 'history' not in self.unread:
            shown = {v['body'] for all_ in self.history.values() for v in all_ if v['shown']}
            if shown != set(self.solids.listed):
                out['solid lists other bodies than the history shows'] = len(shown ^ set(self.solids.listed))
        if self.places and not s.unread:
            lost = self.misplaced(s.objects)
            if lost:
                out['types without a place in the catalogue'] = len({s.objects[x]['tag'] for x in lost})
        if self.seen and self.solids is not None and self.solids.whole:
            lost = {t for one in self.seen for t in one if t not in self.solids.book}
            if lost:
                out['the list of shown bodies names records that do not exist'] = len(lost)
        if self.seen and len(self.seen) != 5:
            out['CATSeeBodyCont does not hold five lists'] = 1
        for name in ('CATProdCont', 'CATSeeBodyCont', 'CATDocumentProperty'):
            if not self.held[name]:
                out[f'{name} is not there'] = 1
        if self.held['GesToler'] and self.held['Data'] and self.held['Indexe'] and struct.unpack_from('<2I', self.held['GesToler'][0]+bytes(20), 12) != \
                (len(self.held['Data'][0])//8+1, len(self.held['Indexe'][0])//8+1):
            out['GesToler holds other lengths than those of Data and Indexe'] = 1
        if self.history is not None:
            lost = sum(c not in self.cells for _, sources in self.made_from.values() for c in sources)
            if lost:
                out['faces, edges or corners come from a cell that is not there'] = lost
            if self.solids is not None:
                strange = self.strange()
                if strange:
                    out['edges or corners of a sketch, axis or plane that its body does not have'] = strange
        return out

    def strange(self):
        """Cells of sketches, their axes and planes, against the body of the result they belong to."""
        out = self.beyond = 0
        for v in (v for s, all_ in self.history.items() if s in self.state.objects and self.state.kind(s) in PLAINLY for v in all_):
            if v['body'] is None or self.solids.role(v['body']) != 'group':
                continue
            try:
                below, _, broken = self.solids.below(v['body'])
            except Open:
                self.beyond += 1
                continue
            tags = [t for n in v['nodes'] for t in self.cells.get(n, ())]
            every = set().union(*below.values())
            out += sum(t not in every for t in tags)+len(tags)-len(set(tags))+len(below['edge']-set(tags))+sum(broken.values())
        return out

    def leads(self):
        """Rules that some saves by CATIA break too. How often stands in state/h226.json. Nothing follows from one alone."""
        s, out = self.state, {}
        if self.places and not s.unread:
            uses = Counter()
            for o in s.objects.values():
                if o.get('tag') and o['kind'] != 'CATCatalogManager' and o['tag'] <= len(s.doc.types):
                    uses[s.doc.types[o['tag']-1][0]] += 2+(o['kind'] == 'ConstraintDYS')
            held = {p: self.places[p][1]-n for p, n in uses.items() if p in self.places and self.places[p][0]}
            for words, n in (('use counts below the number of rows', sum(d < 0 for d in held.values())),
                             ('use counts above the number of rows', sum(d > 0 for d in held.values()))):
                if n:
                    out[words] = n
        if self.seen and self.history is not None:
            listed, shown = {t for one in self.seen for t in one}, {v['body'] for v in self.results.values() if v['shown']}-{None}
            for words, n in (('bodies shown in the history and not in CATSeeBodyCont', len(shown-listed)),
                             ('bodies in CATSeeBodyCont that the history does not show', len(listed-shown))):
                if n:
                    out[words] = n
        if self.solids is not None and self.solids.whole and self.history is not None:
            more = 0
            for f, solid in self.features():
                tool = self.scopes(f, solid)[0]
                if tool and self.state.kind(f) in TOOL and self.solids.role(tool['body']) == 'group':
                    more += len(self.solids.below(tool['body'])[0]['face'])-sum(len(self.cells.get(n, ())) for n in tool['nodes']) > 0
            bare = sum(v is not None and not v['inputs'] and self.state.target(f, 'ResultIN')[0] is not None
                       for f, solid in self.features() for v in self.scopes(f, solid)[1:]) if self.named_inputs else 0
            if bare:
                out['solids that do not say what they were made from'] = bare
            if more:
                out['tools whose body has faces the history does not list'] = more
        return out

    def habits(self):
        """Rules that held in every public part read and that CATIA let pass in our parts (formats/h226.md)."""
        out = {} if self.held['CATPreview'] else {'there is no preview': 1}
        if self.history is None:
            return out
        every = [v for all_ in self.history.values() for v in all_]
        if self.head and self.head not in {v['key'] for v in every}:
            out['the head of the history names no result'] = 1
        shown = {n for v in every if v['shown'] for n in v['nodes']}
        wrong = sum((n in shown) != (mark == 1) for n, mark in self.marks.items())
        if wrong:
            out['faces, edges or corners with the wrong mark for shown'] = wrong
        return out


def check(raw):
    return Part(streams(raw)).report()


# ---------------------------------------------------------------- one broken link at a time

def payloads(blob, form):
    """{tag: where its record begins behind the header}, by a walk of its own."""
    u = lambda p, n: int.from_bytes(blob[p:p+n], 'little')
    first = {'E5': [b'\xe5\x0d'+bytes((a, 0xc8, 0)) for a in (3, 0x13, 0x43, 0x53)],
             'B5': [b'\xb5\x03\x27']}.get(form, [b'\xa8\x06\x7a', b'\xb2\x03\x27', b'\xb2\x13\x27'])
    at, out, tag = min(j for lead in first if (j := blob.find(lead, 0, 4200)) > 0), {}, 0
    at += 11*(blob[at] == 0xa8)
    while at+5 <= len(blob):
        if form == 'E5':
            if blob[at:at+2] != b'\xe5\x0d':
                break
            tag, begin, size = u(at+9, 4), at+13, u(at+5, 2)
        else:
            lead = blob[at]
            if blob[at+1] not in (3, 19, 131) or not (0xa5 <= lead <= 0xa8 or 0xb2 <= lead <= 0xb5):
                break
            wide, number, size = (lead-0xb1, at+4, blob[at+3]) if lead >= 0xb2 else (lead-0xa4, at+7, u(at+3, 4))
            begin = number+wide
            tag = u(number, 4) if form == 'B5' else tag+(blob[number] >> 2 if wide == 1 else u(number+1, wide-1))
        out[tag] = begin
        at = begin+size
    return out


def compact(data):
    """(a number as the specification writes it, its width), or (None, 0)."""
    try:
        r = rows187.Row(data, 0, len(data), [])
        return r.compact(), r.p
    except ERRORS:
        return None, 0


def breaks(held, f=None):
    """(link, stream, the whole set of streams with that one link broken), for the last Pad, Pocket, Hole, Shaft or Groove with both results.

    Every control changes one number, or the bytes of one record, and nothing else.
    """
    p = Part(held)
    f, solid = [(a, b) for a, b in p.features() if p.state.active(a) != 0 and p.state.kind(a) in TOOL and all(p.scopes(a, b)) and f in (None, a)][-1]
    tool, result = p.scopes(f, solid)
    nowhere, k, history = 0x0ffffff0, p.solids, held['CATMFBRP'][0]

    def put(stream, *changes, where=None):
        data = held[NAMES.get(stream, stream)][0]
        for at, new in changes:
            new = new if isinstance(new, bytes) else new.to_bytes(4, 'little')
            data = data[:at]+new+data[at+len(new):]
        out = defaultdict(list, held)
        out[NAMES.get(stream, stream)] = [data]
        return out

    def gone(stream):
        out = defaultdict(list, held)
        out[NAMES.get(stream, stream)] = []
        return out
    spot = p.spots
    # specification to catalogue
    row = p.state.objects[f]
    place, body = p.state.doc.types[row['tag']-1]
    entry = held['CATDocumentProperty'][0].find(b''.join(b';\1'+bytes((x,)) for x in b'\x11\3'+bytes(body[2:18])))
    yield 'catalogue: another family at the place of a type', 'catalogue', put('catalogue', (entry+8, bytes((body[3] ^ 1,))))
    tail = held['CATDocumentProperty'][0].rfind(b'$'+place.to_bytes(4, 'little'))
    yield 'catalogue: the place of a type is gone', 'catalogue', put('catalogue', (tail+1, nowhere))
    count = entry+3*int.from_bytes(held['CATDocumentProperty'][0][entry-4:entry], 'little')+12
    for words, step in (('one too few', -1), ('one too many', 1)):
        yield f'lead, catalogue: a use count {words}', 'leads', put('catalogue', (count, p.places[place][1]+step))
    # specification to history
    data = held['CATPrtCont'][0]
    for s in p.under[f]:
        x = p.state.fields[s].get('CurrentResolveScopeInfo')
        if x and isinstance(x['value'], int) and not p.state.stale(s) and p.state.active(f) == 1:
            at, = x['places']
            width = compact(data[at:at+8])[1]
            for last in range(256):             # the same width, and a number no result has
                new = data[at:at+width-1]+bytes((last,))
                number, wide = compact(new+bytes(8))
                if wide == width and number not in p.results:
                    yield 'specification: a name of a face holds another result number', 'history', put('specification', (at, new))
                    break
            break
    # history
    own = [(v, n) for v in (tool, result) for n in v['nodes'] if p.made_from[n][0] == v['key'] and p.made_from[n][1]]
    yield 'history: a face comes from a cell that is not there', 'history', put('history', (spot['sources', own[0][1]], nowhere))
    yield 'history: every face comes from a cell that is not there', 'history', put('history', *((spot['sources', n], nowhere) for _, n in own))
    plane = next((n for s, all_ in p.history.items() if s in p.state.objects and p.state.kind(s) == 'GSMPlane' for n in all_[-1]['nodes']), None)
    if p.named_inputs and plane:
        yield 'history: a face comes from an edge of a plane', 'history', put('history', (spot['sources', own[0][1]], plane))
    cut = [n for v, n in own if v is result and len(p.made_from[n][1]) == 1 and k.role(p.cells[p.made_from[n][1][0]][0]) == 'face']
    for n in cut:
        wrong = [m for i in result['inputs'] for m in p.results[i]['nodes'] if k.same_surface(p.cells[n][0], p.cells[m][0]) is False]
        if wrong:
            yield 'history: a cut face comes from another face of the solid before', 'solid', put('history', (spot['sources', n], wrong[0]))
            break
    # A first feature has one volume under both bodies, and some saves by CATIA one body for both. Then there is nothing to break.
    apart = k.below(tool['body'])[0]['face'] != k.below(result['body'])[0]['face']
    if apart:
        yield 'history: the tool has the body of the solid', 'solid', put('history', (spot['body', tool['key']], result['body']))
        yield 'history: the solid has the body of the tool', 'solid', put('history', (spot['body', result['key']], tool['body']))
    for i, n in enumerate(result['inputs']):
        other = [m for m in result['inputs'] if m != n]
        if other:
            what = 'the tool' if n == tool['key'] else 'the solid before' if n in {v['key'] for v in p.history.get(p.state.target(f, 'ResultIN')[0], ())} else None
            if what:
                yield f'history: the solid is not made from {what}', 'history', put('history', (spot['inputs', result['key']]+4*i, other[0]))
    if result['inputs']:
        yield 'history: the solid is made from a result that is not there', 'history', put('history', (spot['inputs', result['key']], nowhere))
    faces = [n for n in tool['nodes'] if p.cells[n]]
    yield 'history: two faces of the tool under one record', 'solid', put('history', (spot['tag', faces[0]], p.cells[faces[1]][0]))
    for role in ('edge', 'corner'):
        held_by = [[n for n in v['nodes'] if p.cells.get(n) and k.role(p.cells[n][0]) == role] for s, all_ in p.history.items()
                   if s in p.state.objects and p.state.kind(s) in PLAINLY for v in all_]
        held_by = [x for x in held_by if len(x) > 1]
        if held_by:
            a, b = held_by[0][:2]
            yield f'history: one {role} under the record of another', 'between', put('history', (spot['tag', a], p.cells[b][0]))
            yield f'history: one {role} under a record that is not there', 'between', put('history', (spot['tag', a], nowhere))
            yield f'history: one {role} under a face', 'between', put('history', (spot['tag', a], p.cells[faces[0]][0]))
    # solid
    begin, face = payloads(held['CGMGeom'][0], k.kernel.form), min(k.below(result['body'])[0]['face'])
    surface, loop = k.members(face)[:2]
    edge = k.members(loop)[1]
    corner = k.links(edge)[-4]
    for name, tag in (('face', face), ('surface', surface), ('loop', loop), ('curve of a face', k.members(loop)[0]), ('edge', edge), ('corner', corner)):
        if tag in begin and (name != 'surface' or k.code(tag) in SURFACES):
            yield f'solid: the record of one {name} is empty', 'solid', put('solid', (begin[tag], bytes(len(k.book[tag][1]))))
    # modes
    head, _ = p.modes
    words = lambda i: sum(4+4*len(v) for v in head[:i])+4
    at = len(head[1])+head[6].index(f)
    yield 'modes: an old identifier', 'modes', put('modes', (words(5)+4*at, (head[5][at]-1) % WIDE))
    yield 'modes: another serial', 'modes', put('modes', *((words(6)+4*i, nowhere) for i, s in enumerate(head[6]) if s == f))
    # shown list, display, document
    if p.shown(f, solid):
        seen = held['CATSeeBodyCont'][0]
        at = [j for j in range(0, len(seen)-3, 4) if int.from_bytes(seen[j:j+4], 'little') == result['body']]
        if apart:
            yield 'shown: the list names the body of the tool', 'shown', put('shown', *((j, tool['body']) for j in at))
        yield 'shown: the list names a record that is not there', 'shown', put('shown', *((j, nowhere) for j in at))
        yield 'shown: the list is zeros', 'shown', put('shown', (0, bytes(len(seen))))
        mesh, tag = held['CATCGRCont'][0], face.to_bytes(4, 'little')
        spots_ = [i for i in range(len(mesh)-8) if mesh[i:i+4] == tag and mesh[i+5:i+7] == b'\0\x33']
        if len(spots_) == 1:
            yield 'display: one face of the mesh under another tag', 'display', put('display', (spots_[0], nowhere))
    yield 'document: GesToler holds another length', 'between', put('GesToler', (12, nowhere))
    yield 'document: CATProdCont is gone', 'between', gone('CATProdCont')
    for stream in STREAMS[1:]:
        yield f'{stream}: the stream is gone', stream, gone(stream)


def found_in(report, stream):
    """Does the report name the stream in which the link was broken?"""
    if stream in ('leads', 'between'):
        return bool(report['leads' if stream == 'leads' else 'between_the_streams'])
    return any(stream in f['missing'] for f in report['features'])


def _controls(row):
    try:
        held = _held(row)
        if Part(held).report()['verdict'] != FINE:
            return None
        todo = list(breaks(held))
    except (*ERRORS, AttributeError):
        return None
    out = []
    for link, stream, made in todo:
        try:
            now = Part(made).report()
        except ERRORS:
            out.append((link, 'the part does not read'))
            continue
        out.append((link, 'named' if found_in(now, stream) else 'a gap in another stream' if now['verdict'] == GAP else
                    'open' if now['verdict'] == 'open' else 'missed'))
    return row, out


def controls(pool, step=12):
    """Every single link broken by itself, in one public design of `step` that has no gap."""
    index, last = _last()
    got = [x for x in pool.map(_controls, [index['parts'][k] for k in last[::step]], chunksize=2) if x]
    table = defaultdict(Counter)
    for _, rows in got:
        for link, verdict in rows:
            table[link][verdict] += 1
    return dict(designs=len(got), producers=len({r['producer'] for r, _ in got}), releases=dict(Counter(r['release'] for r, _ in got)),
                links={k: dict(v) for k, v in table.items()})


# ---------------------------------------------------------------- public parts

def _last():
    """(index, one save per design: the last of a chain of saves where there is one)."""
    from tools import corpus187
    index = corpus187._index()
    before, of = {a for a, _ in index['pairs']}, {}
    for k, r in sorted(index['parts'].items()):
        if r['form'] == 'OSMX' and r['bytes'] <= 600_000:
            held = of.get(r['design_number'])
            if held is None or held in before and k not in before:
                of[r['design_number']] = k
    return index, [of[n] for n in sorted(of)]


def _held(row):
    from tools import corpus187
    return streams((corpus187.WORK/row['file']).read_bytes())


def plainly(words):
    return ' '.join(w for w in words.split() if not w.isdigit())


def _survey(row):
    try:
        p = Part(_held(row))
        found = p.report()
    except ERRORS as stop:
        return row, str(stop) or type(stop).__name__
    found.update(has_inputs=p.named_inputs)
    return row, dict(found, state=p.state.pending_class(), history=p.history is not None, read=p.history is not None and bool(p.solids and p.solids.listed is not None))


def survey(pool):
    index, last = _last()
    got = pool.map(_survey, [index['parts'][k] for k in last], chunksize=4)
    read = [(r, x) for r, x in got if not isinstance(x, str)]
    who = lambda rows: [len(rows), len({r['design_number'] for r in rows}), len({r['producer'] for r in rows})]
    states, missing, kinds, unknown = Counter(), defaultdict(list), defaultdict(Counter), Counter()
    between, habits, leads, verdicts, alarms = defaultdict(list), defaultdict(list), defaultdict(list), Counter(), []
    for r, x in read:
        for k in x['between_the_streams']:
            between[k].append(r)
        for k in x['habits']:
            habits[k].append(r)
        for k in x['leads']:
            leads[k].append(r)
        if x['state'] != 'up to date':
            continue
        verdicts[x['verdict']] += 1
        if x['verdict'] == GAP:
            alarms.append(r)
        for f in x['features']:
            states[f['state']] += 1
            kinds[f['kind']][f['state']] += 1
            for k, v in f['missing'].items():
                missing[f"{f['kind']} | {k} | {plainly(v)}"].append(r)
            unknown.update(f['open'].keys())
    return dict(designs=len(last), not_read=len(got)-len(read), part_state=dict(Counter(x['state'] for _, x in read)),
                history_read=sum(x['history'] for _, x in read), history_and_body_read=sum(x['read'] for _, x in read),
                features_of_parts_up_to_date=dict(states), by_kind={k: dict(v) for k, v in sorted(kinds.items(), key=lambda q: -sum(q[1].values()))},
                missing_features_designs_producers={k: who(v) for k, v in sorted(missing.items(), key=lambda q: -len(q[1]))},
                open_streams=dict(unknown), between_the_streams={k: who(v) for k, v in between.items()},
                habits={k: who(v) for k, v in habits.items()}, leads={k: who(v) for k, v in leads.items()},
                history_names_inputs=sum(x['has_inputs'] for _, x in read),
                parts_up_to_date=dict(verdicts), false_alarms_parts_designs_producers=who(alarms))


def _swap(job):
    before, after = job
    try:
        old, new = _held(before), _held(after)
        a, b = Part(old), Part(new)
        was, now = a.report(), b.report()
    except ERRORS:
        return None
    added = [f['serial'] for f in now['features'] if f['serial'] not in a.state.objects and f['state'] != 'off']
    if not added or a.state.pending or b.state.pending or any(f['state'] not in (FINE, 'off') for f in was['features']+now['features']):
        return None
    out = []
    for stream in STREAMS[1:]:
        mixed = defaultdict(list, new)
        mixed[NAMES[stream]] = old[NAMES[stream]]
        found = {f['serial']: f for f in Part(mixed).report()['features']}
        for s in added:
            drawn_ = b.shown(s, b.state.target(s, 'ResultOUT')[0])
            f = found[s]
            out.append((stream, drawn_, 'caught' if f['first'] == stream else 'open' if f['state'] == 'open' else
                        'caught elsewhere' if f['first'] else 'passes'))
    return after['design_number'], after['producer'], len(added), out


def swap(pool, step=4):
    """Two saves in which a feature was added. The later one with one stream of the earlier one has to fail there."""
    from tools import corpus187
    parts = corpus187._index()['parts']
    jobs = [(parts[a], parts[b]) for a, b in corpus187.pairs(most=400_000)[::step]]
    got = [x for x in pool.map(_swap, jobs, chunksize=4) if x]
    table = defaultdict(Counter)
    for *_, rows in got:
        for stream, drawn_, verdict in rows:
            table[stream if stream not in ('shown', 'display') else stream+', the new solid is '+('shown' if drawn_ else 'not the last')][verdict] += 1
    return dict(pairs_tried=len(jobs), pairs_with_an_added_feature=len(got), designs=len({d for d, *_ in got}),
                producers=len({p for _, p, *_ in got}), added_features=sum(n for _, _, n, _ in got),
                the_earlier_stream={k: dict(v) for k, v in table.items()})


PLAIN, ROUND = {'plane', 'cylinder'}, {'plane', 'cylinder', 'cone', 'torus', 'sphere'}
# Curves in the chart of a face that are neither line nor circle: a fitted one, a spline, an ellipse, a great circle. Then those of R19.
CURVED = {0x20, 0x21, 0x1a, 0x1d, 0x98, 0x9b, 0xa0, 0xaa}
CUTS = {'Pad', 'Pocket'}
MANY = {'RectPattern', 'CircPattern', 'UserPattern', 'Mirror', 'Add', 'Remove', 'Assemble', 'Intersect'}
STEPS = [  # name, kinds allowed so far, faces named, several bodies, surfaces, only lines and circles
    ('1 a disc: one Pad from one circle', {'Pad'}, False, False, PLAIN, True),
    ('1 a ring: one Pad from two circles', {'Pad'}, False, False, PLAIN, True),
    ('2 one Pad from any outline of lines and arcs', {'Pad'}, False, False, PLAIN, True),
    ('3 further Pads and Pockets on planes', CUTS, False, False, PLAIN, True),
    ('4 sketches and limits on faces', CUTS, True, False, PLAIN, True),
    ('5 Holes and threads', CUTS | {'Hole', 'Thread'}, True, False, PLAIN, True),
    ('6 patterns, mirrors, further bodies, booleans', CUTS | {'Hole', 'Thread'} | MANY, True, True, PLAIN, True),
    ('7 Shaft, Groove, Chamfer: cones, tori, spheres', CUTS | {'Hole', 'Thread', 'Shaft', 'Groove', 'Chamfer'} | MANY, True, True, ROUND, True),
    ('8 fitted curves', CUTS | {'Hole', 'Thread', 'Shaft', 'Groove', 'Chamfer'} | MANY, True, True, ROUND, False),
    ('9 EdgeFillet, with its free faces', CUTS | {'Hole', 'Thread', 'Shaft', 'Groove', 'Chamfer', 'EdgeFillet'} | MANY, True, True, None, False)]


def _reach(row):
    try:
        p = Part(_held(row))
    except ERRORS:
        return None
    s, on = p.state, []
    for f, solid in p.features():
        if s.active(f) != 0:
            on.append((f, solid))
    if not on:
        return None
    rows = s.objects
    out = dict(design=row['design_number'], producer=row['producer'], release=row['release'], kinds={s.kind(f) for f, _ in on}, count=len(on),
               bodies=len({s.links[f]['owner'] for f, _ in on}), named=any(o['kind'].startswith('Feature') for o in rows.values()),
               plain=any(o['kind'] == 'Solid' and s.links[q]['owner'] in rows and s.kind(s.links[q]['owner']) in ('MechanicalTool', 'HybridBody')
                         for q, o in rows.items()), surfaces=None)
    try:                                    # every stored body, tools and earlier results with it
        surfaces, curves, last = set(), set(), None
        for f, solid in on:
            for v in p.scopes(f, solid):
                if v is not None:
                    last = Counter()
                    for face in p.faces(v):
                        last[p.solids.surface(face)] += 1
                        for loop in p.solids.members(face)[1:]:
                            curves |= {p.solids.code(t) for t in p.solids.members(loop)}
                    surfaces |= set(last)
        circles = sum(o['kind'] == '2DCircle' for o in rows.values())
        out.update(surfaces=surfaces, simple=not curves & CURVED, one={(1, 2): 'disc', (2, 4): 'ring'}.get((circles, last['cylinder'])) if last and len(on) == 1 and last['plane'] == 2 and len(last) == 2 else None)
    except ERRORS:
        pass
    return out


def reach(pool):
    index, last = _last()
    got = [x for x in pool.map(_reach, [index['parts'][k] for k in last], chunksize=4) if x]
    steps, held = {}, set()
    for i, (name, kinds, named, many, surfaces, simple) in enumerate(STEPS):
        rows = [x for x in got if x['surfaces'] and x['kinds'] <= kinds and not x['plain'] and (named or not x['named']) and (many or x['bodies'] == 1)
                and (surfaces is None or x['surfaces'] <= surfaces) and (x['simple'] or not simple)
                and (i > 2 or x['count'] == 1) and (i > 1 or x['one'] == ('disc', 'ring')[i])]
        now = {x['design'] for x in rows}
        steps[name] = dict(designs=len(now), new=len(now-held), producers=len({x['producer'] for x in rows}),
                           r21=sum(x['release'] == 'R21' for x in rows))
        held |= now
    rest = [x for x in got if x['design'] not in held]
    last_kinds = STEPS[-1][1]
    return dict(designs_with_an_active_solid_feature=len(got), steps=steps, not_covered=len(rest),
                why_not=dict(holds_an_imported_solid=sum(x['plain'] for x in rest), a_body_that_does_not_read=sum(x['surfaces'] is None for x in rest),
                             another_kind=sum(not x['kinds'] <= last_kinds for x in rest)),
                other_kinds_designs=dict(Counter(k for x in rest for k in x['kinds']-last_kinds).most_common(14)))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('what', help='a CATPart, or survey, swap, controls, reach')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.what in ('survey', 'swap', 'controls', 'reach'):
        with Pool(2) as pool:
            print(json.dumps(dict(survey=survey, swap=swap, controls=controls, reach=reach)[args.what](pool), indent=1))
        return 0
    try:
        found = check(Path(args.what).read_bytes())
    except ERRORS as stop:
        print(f'not read: {stop}')
        return 2
    if args.json:
        print(json.dumps(found, indent=1))
    else:
        for f in found['features']:
            first = f' | first: {f["first"]}, {f["missing"][f["first"]]}' if f['first'] else ''
            more = [k for k in f['missing'] if k != f['first']]
            print(f"{f['serial']:>6} {f['kind']:<14} {f['name']:<20} {f['state']}{first}"+(f" | then: {', '.join(more)}" if more else '')
                  + (f" | open: {', '.join(f['open'])}" if f['open'] else ''))
        for title in ('between_the_streams', 'leads', 'habits', 'not_read'):
            for k, n in found[title].items():
                print(f"{title.replace('_', ' ')}: {k} ({n})")
        print('verdict: '+found['verdict']+'. Nothing ran in CATIA')
        for title in ('checked', 'not_checked'):
            print(title.replace('_', ' ')+':')
            for line in found[title]:
                print('  '+line)
    return 0 if found['verdict'] == FINE else 1


if __name__ == '__main__':
    raise SystemExit(main())
