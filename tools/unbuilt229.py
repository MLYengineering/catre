"""H-229: the other streams of a part whose features were never built, made to agree with its specification.

    python3 -m tools.unbuilt229 check PART [--json]   what the streams of a part say against each other
    python3 -m tools.unbuilt229 fix IN OUT [--stock]  the part again, without those contradictions
    python3 -m tools.unbuilt229 measure               how public parts do in both, needs the local corpus

A general part of catre CAD starts as a stock plate. Its sketch is replaced and features are added, so the
specification describes the design and every other stream still the plate. `consistent` keeps the specification
byte for byte. What was built from rows that are gone leaves the history (CATMFBRP), the solid (CGMGeom), the
list of shown bodies (CATSeeBodyCont) and the display (CATCGRCont). The modes (CATBRepModeContainer) are written
anew from the specification. Each sketch gets the one result that every public sketch has, that of its plane.
Axes and profile are not written: CATIA stores none for a sketch it has not solved, and it used a stored profile
without comparing it to the specification (A2 and A3 of H-129).

Made for the last step of catre/studio.py, on a file it has just written. A part that is built and sound comes back
as the same object. What is shown goes only if rows it was built from are gone and the part waits. Else `Refused` says why.
With `stock=True` the plate stays, as the older result of the first pad and of its redrawn sketch.

Nothing here starts CATIA. That the streams agree does not say that CATIA takes the part.
"""
import argparse
from collections import Counter, defaultdict
from functools import wraps
import json
from math import dist, sqrt
from pathlib import Path
import struct

from catre import empty_display
from catre.archive import Entry, pack
from catre.cgm_pad import LIMIT, Journal, body, box_curves, doubles, loop, scalar, wire
from catre.check_document import read_regions
from catre.display import floats
from catre.scope import allocations
from catre.synchro import STALE
from tools import combine196, pending149, place198, profile98, rows172
from tools.unbuilt193 import State

SPEC, HISTORY, SOLID, MODES, SEEN, DISPLAY, PRODUCT = STREAMS = (
    'CATPrtCont', 'CATMFBRP', 'CGMGeom', 'CATBRepModeContainer', 'CATSeeBodyCont', 'CATCGRCont', 'CATProdCont')
ERRORS = (ValueError, IndexError, KeyError, TypeError, StopIteration, RecursionError, struct.error)
GROUP = 0x5b
BODIES, SETS = ('MechanicalTool', 'HybridBody'), ('GSMTool',)
BOOLEANS = ('Add', 'Remove', 'Assemble', 'Intersect', 'AssyPrtADD', 'AssyPrtREMOVE', 'AssyPrtASSEMBLE', 'AssyPrtINTERSECT')
# Children of the part or of a body that never stand in the modes.
PLAIN = ('String', 'ParameterSet', 'RelationSet', 'LENGTH', 'ANGLE', 'Real', 'Integer', 'Boolean', 'MechanicalPartProperties', 'CATCstSet',
         'ConstraintSet')
CURVES = ('2DLine', '2DCircle', '2DEllipse', '2DSpline', '2DNurbs', '2DParabola', '2DHyperbola')
# What a record of CGMGeom refers to, R21: a fixed number of references, or a count in front of them.
FIXED = {2: 0, 14: 0, 24: 1, 25: 1, 39: 0, 40: 0, 93: 1, 94: 4, 100: 2}
COUNTED = {5, 6, 36, 91, 92, 95, 96, 97, 98, 101}
WIDE = 1 << 32
ORIGIN = {'xy-plane': 0, 'yz-plane': 1, 'zx-plane': 2}
HIDDEN = b'\x8e\xe9\x84\x09\x00'      # VPGlobal of a row that is hidden
# What a check says of the modes alone. Without one of these they stay as they are.
MODAL = ('modes of rows that are gone', 'modes with an old identifier', 'modes with another current feature',
         'features or solids missing in the modes')
BARE = 'plane features without a result'
LISTS = 'bodies shown in only one of history and solid'
REDRAWN = ('rows drawn that are gone', 'faces drawn that the solid does not hold', 'a mesh although no solid is shown')
LARGEST = 120_000               # bytes of a specification, in `measure`


class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


def refusing(work):
    """Whatever stops a reader below comes out as `Refused`."""
    @wraps(work)
    def run(*args, **more):
        try:
            return work(*args, **more)
        except Refused:
            raise
        except Exception as stop:
            raise Refused(f'the part does not read: {type(stop).__name__}: {stop}') from stop
    return run


def many(v):
    return v if isinstance(v, list) else [] if v is None else [v]


def first(v):
    return v[0] if isinstance(v, tuple) else v


# ---------------------------------------------------------------- CATMFBRP

class History:
    """Results and cells in the order of the stream, each with its bytes. Reads versions 10 to 16, writes 13 (R21)."""
    def __init__(self, blob):
        u = lambda p, n: int.from_bytes(blob[p:p+n], 'little')
        self.version = version = u(0, 2)
        demand(10 <= version <= 16 and blob[2:3] == b'\1', 'history version')
        self.head, self.start = u(3, 4), blob[7:11] if version >= 16 else b''
        self.results, self.cells = {}, {}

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
        p = 7+len(self.start)
        for kind, table in ((2, self.results), (3, self.cells)):
            count, p = u(p, 4), p+4
            for _ in range(count):
                start, key, q = p, u(p+2, 4), p+10
                end = q+u(p+6, 4)
                demand(u(p, 2) == kind and end <= len(blob) and key not in self.results and key not in self.cells, 'history row')
                if kind == 2:
                    row = dict(key=key, second=u(q+1, 4), tick=u(q+5, 4), serial=u(q+11, 4), shown=blob[q+15] == 1)
                    row['cells'], q = words(q+16, 4 if version > 10 else 2)
                    _, q = words(q, 2)
                    row['tags'], q = tags(q)
                    row['inputs'], q = words(q, 2) if version >= 12 else ((), q)
                    demand(q+4*(version >= 13) == end, 'history row')
                else:
                    row = dict(key=key, owner=u(q, 4))
                    row['inputs'], q = words(q+4, 2)
                    q += 1
                    for _ in range(2):
                        q += 2+u(q, 2)
                    row['mark_at'] = q-start
                    row['mark'] = u(q, 2 if version >= 15 else 1)
                    _, q = words(q+(2 if version >= 15 else 1), 2)
                    row['tags'], q = tags(q)
                    demand(0 <= end-q <= 1, 'history row')
                table[key], p = dict(row, raw=blob[start:end]), end
        self.rest = blob[p:]
        demand(len(self.rest) >= 8, 'end of the history')

    def bytes(self):
        out = struct.pack('<HBI', self.version, 1, self.head)+self.start
        for table in (self.results, self.cells):
            out += struct.pack('<I', len(table))+b''.join(r['raw'] for r in table.values())
        return out+self.rest

    def of(self, serial):
        """The newest result of an object."""
        return max((r for r in self.results.values() if r['serial'] == serial), key=lambda r: r['key'], default=None)

    def drop(self, gone):
        """Take results out, the newest first, each followed by the cells it owns. The last record moves into the
        empty place. That is the order CATIA leaves when features are switched off (H-132)."""
        rows, cells = list(self.results), list(self.cells)

        def out(order, key):
            order[order.index(key)] = order[-1]
            order.pop()
        for key in sorted(gone, reverse=True):
            out(rows, key)
            for c in self.results[key]['cells']:
                if c in cells and self.cells[c]['owner'] == key:
                    out(cells, c)
        self.results, self.cells = {k: self.results[k] for k in rows}, {k: self.cells[k] for k in cells}

    def name(self, key, serial):
        """Give a result to another object. The number of the object stands behind the time."""
        r = self.results[key]
        demand(r['raw'][19:25] == struct.pack('<HI', 4, r['serial']), 'a result without the number of its object')
        r.update(raw=r['raw'][:21]+struct.pack('<I', serial)+r['raw'][25:], serial=serial)

    def add(self, key, serial, tag, cells, stamp, inputs=(), shown=False):
        """A result. `cells` is [(name or None, tag)]."""
        numbers = range(key+1, key+1+len(cells))
        raw = struct.pack('<BIIHIBI', 0, *stamp, 4, serial, shown, len(cells))+struct.pack(f'<{len(cells)}I', *numbers)
        raw += struct.pack('<HHHIH', 0, 1, 4, tag, len(inputs))+struct.pack(f'<{len(inputs)}I', *inputs)+bytes(4)
        self.results[key] = dict(key=key, second=stamp[0], tick=stamp[1], serial=serial, shown=shown, cells=tuple(numbers), tags=(tag,),
                                 inputs=tuple(inputs), raw=struct.pack('<HII', 2, key, len(raw))+raw)
        for n, (name, t) in zip(numbers, cells):
            name = b'' if name is None else str(name).encode()
            name = struct.pack('<I', len(name))+name if name else b''
            raw = struct.pack('<IHBH', key, 0, 0, len(name))+name
            mark_at = 10+len(raw)+2
            raw += struct.pack('<HBHHHIB', 0, shown, 0, 1, 4, t, 0)
            self.cells[n] = dict(key=n, owner=key, inputs=(), mark_at=mark_at, mark=int(shown), tags=(t,), raw=struct.pack('<HII', 3, n, len(raw))+raw)
        return key+1+len(cells)


# ---------------------------------------------------------------- CGMGeom

def counter(n):
    """80 + n in one byte, or a mask of the bytes that are not zero, and those."""
    if n < 128:
        return bytes([128+n])
    held = [(8 << i, n >> 8*i & 255) for i in range(3)]
    return bytes([sum(bit for bit, x in held if x)])+bytes(x for _, x in held if x)


def counted(blob, at):
    lead, at, n = blob[at], at+1, 0
    if lead >= 0x80:
        return lead-0x80, at
    demand(lead and lead & 7 == 0 and lead <= 0x38, 'count')
    for k in range(3):
        if lead >> 3+k & 1:
            n, at = n | blob[at] << 8*k, at+1
    return n, at


def envelope(blob):
    """One or two version texts and two bytes, then how many records there are and the tags of the shown bodies.
    Gives (end of the texts, count, tags, end)."""
    at = 5
    for _ in range(2):
        at += 4+struct.unpack_from('<I', blob, at)[0]
        try:
            count, p = counted(blob, at+2)
            n, p = counted(blob, p)
            demand(n <= len(blob)-p, 'list of shown bodies')
            tags = []
            for _ in range(n):
                tag, p = counted(blob, p)
                tags.append(tag)
        except (Refused, IndexError):
            continue
        if blob[p:p+1] == b'\x17' and blob[p+1] in (0, 1):
            return at+2, count, tags, p
    raise Refused('envelope of the geometry')


class Solid:
    """CGMGeom of R21, as frames. References are distances, so a record keeps its bytes while its tag stays."""
    def __init__(self, blob, loose=False):
        self.frames, self.limit = {}, 0
        if not blob:
            return
        found = list(allocations(blob))
        for f in found:
            lead = blob[f.start]
            short = lead >= 0xb2
            at = f.start+(4+lead-0xb1 if short else 7+lead-0xa4)
            self.frames[f.tag] = f.kind, blob[f.start+1], blob[at:f.end], short
        if loose:
            return                              # for reading what is there, not for writing
        text, count, self.listed, p = envelope(blob)
        self.version, self.flags = blob[5:text], blob[p:p+5]
        self.foot = blob[found[-1].end:]
        sizes = struct.unpack_from('<2I', blob, p+5)
        demand(count == len(found) and p+13 == found[0].start
               and sizes == (len(self.foot)-12, found[-1].end-found[0].start) and self.foot[:1] == b'\x80', 'envelope of the geometry')
        self.limit, self.foot_at = counted(self.foot, 1)

    def bytes(self):
        out, last = [], 0
        for tag, (kind, flags, data, short) in self.frames.items():
            step = scalar(tag-last)
            last = tag
            head = bytes([0xb1+len(step), flags, kind, len(data)]) if short else bytes([0xa4+len(step), flags, kind])+struct.pack('<I', len(data))
            out.append(head+step+data)
        records = b''.join(out)
        limit = max(self.limit, last)
        foot = self.foot if limit == self.limit else b'\x80'+counter(limit)+self.foot[self.foot_at:]
        text = self.version+counter(len(self.frames))+counter(len(self.listed))+b''.join(map(counter, self.listed))+self.flags
        text += struct.pack('<2I', len(foot)-12, len(records))+records+foot
        return b'\1'+struct.pack('<I', len(text))+text

    def links(self, tag):
        """What a record refers to, and the bytes behind that."""
        kind, _, data, _ = self.frames[tag]
        demand(kind in FIXED or kind in COUNTED, f'a record of class {kind:02X}')
        n, p = (FIXED[kind], 0) if kind in FIXED else counted(data, 0)
        out = []
        for _ in range(n):
            lead, p = data[p], p+1
            wide = 0 if lead & 1 else lead >> 2
            step = lead >> 2 if lead & 1 else int.from_bytes(data[p:p+wide], 'little')
            p += wide
            out.append(tag+1+step if lead & 2 else tag-step)
        return out, data[p:]

    def refs(self, tag):
        return self.links(tag)[0]

    def below(self, roots):
        """Every record these lead to, themselves included."""
        seen, todo = set(), list(roots)
        while todo:
            tag = todo.pop()
            demand(tag in self.frames, 'a reference to a record that is not there')
            if tag not in seen:
                seen.add(tag)
                todo += self.refs(tag)
        return seen

    def append(self, journal):
        """New records above every tag that was ever given: the last one that is there, and the limit the stream
        names. Gives what each name of the journal became."""
        top, data, p, tag = max(next(reversed(self.frames), 0), self.limit), journal.encode(), 0, 0
        while p < len(data):
            wide = data[p]-0xb1
            token, end = data[p+4:p+4+wide], p+4+wide+data[p+3]
            tag += token[0] >> 2 if wide == 1 else int.from_bytes(token[1:], 'little')
            self.frames[top+tag] = data[p+2], data[p+1], data[p+4+wide:end], True
            p = end
        return {name: top+tag for name, tag in journal.ids.items()}


def plane_record(o, h, v):
    """A plane without bounds: origin, one bit for each coordinate of both directions that is 0, then the others."""
    zero, held = 0xc0, b''
    for i, c in enumerate((*h, *v)):
        if c:
            held += struct.pack('<d', c)
        else:
            zero |= 1 << i
    return doubles(*o)+bytes([zero])+held


def support(frame):
    """The 33 records of a sketch plane: a square of 20 km on the plane its nine numbers say."""
    j = Journal()
    j.add('plane', 0x27, data=plane_record(frame.o, frame.h, frame.v), step=34)
    body(j, 'body', 'shell')
    box_curves(j, 'c', 'plane', LIMIT, LIMIT)
    j.add('shell', 0x61, ['face'], b'\x13\xff\xff', counted=True)
    j.add('face', 0x5f, ['plane', 'loop'], b'\1\0', counted=True, flags=0x83)
    loop(j, 'loop', 'plane', [(f'c{i}', f'e{i}') for i in range(4)])
    wire(j, '', LIMIT, LIMIT, sketch=False)
    return j


# ---------------------------------------------------------------- what the specification says

def signed(n):
    return -1 if n is None else (n+WIDE//2) % WIDE-WIDE//2


class Rows:
    """The specification as the other streams need it."""
    def __init__(self, spec):
        self.spec, self.state = spec, State(spec, b'')
        demand(not self.state.unread and self.state.part is not None, 'the specification does not read to the end')
        self.part, self.objects, self.links = self.state.part, self.state.objects, self.state.links
        self.place = place198.Part.of_spec(spec)
        self.sketches = [s for s, o in self.objects.items() if o['kind'] == 'PRTSketch']

    def kind(self, s):
        return self.objects[s]['kind'] if s in self.objects else None

    def link(self, s, name):
        return self.links[s]['links'].get(name) if s in self.links else None

    def listed(self, s):
        return [t for t in many(self.link(s, '_FtrList')) if isinstance(t, int) and t in self.objects]

    def value(self, s, name):
        return next((f['value'] for f in self.objects[s]['fields'] if f['name'] == name), None)

    def ident(self, s):
        return signed(self.objects[s]['ident'])

    @property
    def current(self):
        return first(self.link(self.part, 'CurrentFeature'))

    def support(self, sketch):
        s = self.link(sketch, 'AbsoluteAxis')
        return s if self.kind(s) == 'SketchSupport' else None

    def frame(self, sketch):
        return place198.frame(self.place, sketch)

    def planes(self):
        """{plane feature: (the plane it is moved from, Frame)} for those with an offset, whose stored form is known, and
        None for the others: an angle, a plane through points."""
        out = {}
        for s in self.objects:
            if self.kind(s) != 'GSMPlane' or self.objects[s]['role'] in ORIGIN:
                continue
            how, out[s] = self.link(s, 'TypeObject'), None
            of = self.link(how, 'RefPlane') if self.kind(how) == 'GSMPlaneOffset' else None
            if self.kind(of) == 'GSMPlane':
                try:
                    p = place198.plane(self.place, s)
                    out[s] = (of, place198.Frame(p.p, p.u, p.v, p.n)) if p.u and p.v else None
                except ERRORS:
                    pass                        # it stands on something the rows do not place
        return out

    def hidden(self, serials):
        """Which of these rows say that they are hidden."""
        if not serials:
            return set()
        cut = rows172.Spec(self.spec)
        try:
            return {s for s, (a, b, _) in zip([cut.row(i)[0]['serial'] for i in range(len(cut.spans))], cut.visual())
                    if s in serials and HIDDEN in self.spec[a:b]}
        except (*ERRORS, rows172.Stop) as stop:
            raise Refused('the display attributes of the rows do not read') from stop

    def solid(self, s):
        """The Solid an object ends in, or None."""
        return self.state.target(s, 'ResultOUT')[0]

    def host(self, s):
        """The body that takes this one or holds this boolean, or None."""
        if self.kind(s) in BOOLEANS:
            return self.links[s]['owner']
        return next((self.links[b]['owner'] for b in self.links if self.kind(b) in BOOLEANS
                     and s in map(first, many(self.link(b, 'ToolList'))+many(self.link(b, 'SecondOperand')))), None)

    def named(self):
        """Numbers of the results that names of faces and edges were resolved in."""
        found = [f['value'] for o in self.objects.values() for f in o['fields'] if f['name'] == 'CurrentResolveScopeInfo']
        return [v for v in found if isinstance(v, int) and v]


def modes(rows):
    """CATBRepModeContainer from the specification: the current feature, the bodies with their last solids, the
    features with theirs, and the numbered elements of each sketch. Eight lists, then seven."""
    kind, listed, box = rows.kind, rows.listed, BODIES+SETS
    roots, serials, homes, last = [], [], [], {}

    def visit(b):
        for t in listed(b):
            if kind(t) in box:
                visit(t)
                continue
            inner = [q for q in listed(t) if kind(q) in box] if kind(t) not in PLAIN else []
            if inner or kind(t) in BOOLEANS:
                for q in inner:
                    visit(q)
                if t not in roots:
                    roots.append(t)
        roots.append(b)
    for s in sorted([s for s in listed(rows.part) if kind(s) in box], key=lambda s: kind(s) == 'MechanicalTool'):
        visit(s)

    def four(result, s, home):
        serials.extend([result, -1, s, -1])
        homes.extend([-1, -1, home, home])

    def run(s):
        if kind(s) in SETS:
            for t in listed(s):
                if kind(t) in box:
                    run(t)
                elif kind(t) not in PLAIN:
                    serials.append(t)
                    homes.append(s)
            return
        end, later = -1, []
        for t in listed(s):
            if kind(t) in PLAIN:
                continue
            if kind(t) in box:
                later.append(t)
                continue
            solid = rows.solid(t) if kind(t) != 'PRTSketch' and not kind(t).startswith('GSM') else None
            four(-1 if solid is None else solid, t, s)
            end = solid if solid is not None else t if kind(t) != 'PRTSketch' else end
            for q in listed(t):
                if kind(q) in box:
                    later.append(q)
                elif kind(q) == 'PRTSketch' and kind(t) != 'Hole' or kind(q).startswith('GSM'):
                    four(-1, q, s)
        last[s] = end
        for q in later:
            run(q)
    for s in listed(rows.part):
        if kind(s) in box:
            run(s)
        elif kind(s) not in PLAIN:
            serials.append(s)
            homes.append(-1)
    owned = defaultdict(list)
    for q, link in rows.links.items():
        owned[link['owner']].append(q)
    drawn = []
    for s in serials:
        if kind(s) == 'PRTSketch':
            below = sorted({q for t in listed(s) for q in [t]+owned[t]})
            number = {q: many(rows.value(q, 'ReportName')) for q in below}
            number = {q: n[-1] for q, n in number.items() if n and isinstance(n[-1], int)}
            if not number and rows.state.stale(s):          # never solved, so its curves are only counted
                number = {q: n for n, q in enumerate([q for q in listed(s) if kind(q) in CURVES], 1)}
            if number:
                drawn.append((s, number))
    ident = lambda s: rows.ident(s) if s > 0 else -1
    main = [rows.part]+roots
    host = [rows.host(s) for s in main]
    axes = [rows.support(s) for s, _ in drawn]
    elements = [q for _, number in drawn for q in number]
    heads = [[rows.part, 2, 0, -1 if rows.current is None else rows.current], main, [last.get(s, -1) for s in main], [-1]*len(main),
             [-1 if h is None else h for h in host], [ident(s) for s in main+serials], serials, homes]
    tables = [[s for s, _ in drawn], list(map(ident, axes)), axes, [len(n) for _, n in drawn], [v for _, n in drawn for v in n.values()],
              list(map(ident, elements)), elements]
    return heads, tables


def encode(heads, tables):
    def line(v):
        return struct.pack(f'<I{len(v)}i', len(v), *v)
    return b''.join(map(line, heads))+struct.pack('<I', len(tables))+b''.join(map(line, tables))


def decode(blob):
    at = 0

    def line():
        nonlocal at
        n, = struct.unpack_from('<I', blob, at)
        demand(n <= (len(blob)-at-4)//4, 'mode list')
        at += 4+4*n
        return list(struct.unpack_from(f'<{n}i', blob, at-4*n))
    heads = [line() for _ in range(8)]
    n, = struct.unpack_from('<I', blob, at)
    at += 4
    demand(n <= 16, 'mode tables')
    return heads, [line() for _ in range(n)]


def rosters(blob):
    """CATSeeBodyCont: lists of body tags, the shown ones first."""
    at, out = 0, []
    while at < len(blob):
        n, = struct.unpack_from('<I', blob, at)
        demand(n <= (len(blob)-at-4)//4, 'list of shown bodies')
        out.append(list(struct.unpack_from(f'<{n}I', blob, at+4)))
        at += 4+4*n
    return out


# ---------------------------------------------------------------- CATCGRCont

def nested(blob):
    """The streams of the display by the name of their directory."""
    found = profile98.entries(blob)
    name = {number: text for text, kind, _, number, _ in found if kind == 1}
    out = {name.get(parent): data for text, kind, data, _, parent in found if kind == 2 and text == 'MainDataStream'}
    return dict(out, **{text: data for text, kind, data, _, _ in found if kind == 2 and text == 'SurfacicReps'})


def faces_drawn(reps):
    """The tags of the faces that have a mesh."""
    size, at, tags = {0x32: 0, 0x33: 24, 0x34: 24, 0x35: 16, 0x38: 28}, 0, set()
    while at < len(reps):
        stop = at+struct.unpack_from('<I', reps, at+1)[0]
        demand(reps[at] == 255 and at+14 < stop <= len(reps), 'block of faces')
        p = at+14
        while p+47 <= stop:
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
        at = stop
    return tags


def symbol(feature, body, carrier, plane):
    """The square CATIA draws for a plane, 15 mm to each corner. `carrier` is the tag of the plane in the solid."""
    corners = [[sign(a, b)/sqrt(2) for a, b in zip(plane.u, plane.v)] for sign in (float.__add__, float.__sub__)]
    extent = floats(0, 11, *plane.p)
    inner = empty_display._node(body, True, extent)+bytes((255, 255, 2, 0, 1, 0x56))+struct.pack('<IH', carrier, 0)
    inner += floats(*plane.p, *corners[0], *corners[1], 15)+bytes((0, 0, 0x14, 4))+b'\xff'*5
    return empty_display._node(feature, True, extent)+empty_display._children(1)+bytes((0, 0x64, 255))+struct.pack('<i', -102)+b'\0'+inner


def around(a, b):
    """The smallest sphere around two: radius, size on the screen, centre."""
    if a is None or b is None:
        return a or b
    far, wide = dist(a[2:], b[2:]), max(a[1], b[1])
    for x, y in ((a, b), (b, a)):
        if far+y[0] <= x[0]:
            return (x[0], wide, *x[2:])
    r = (far+a[0]+b[0])/2
    return (r, wide, *(p+(q-p)*(r-a[0])/far for p, q in zip(a[2:], b[2:])))


def empty_scene(rows, planes, kernel=None, meshes=None):
    """What CATIA draws of a part without a solid: the shown planes and an empty node for each body, a body that a
    boolean takes under the one that takes it. `planes` is [(serial, tag)]. A plane feature hangs on its body, and
    `kernel` says where it lies. `meshes` of solids without a feature: {serial: (mesh, sphere)}, see tools.solid256."""
    branch = bytes((0, 0x62, 0))
    bodies = [s for s in rows.listed(rows.part) if rows.kind(s) in BODIES+SETS]
    own = defaultdict(list)
    for s, tag in planes:
        demand(rows.kind(s) == 'GSMPlane', 'something other than a plane is shown')
        if rows.objects[s]['role'] not in ORIGIN:
            demand(kernel and rows.links[s]['owner'] in bodies, 'a shown plane stands in no body')
            own[rows.links[s]['owner']].append((s, tag))

    def node(s):
        """(bytes, extent or None)"""
        parts, extent = [], None
        for plane, tag in sorted(own[s], key=lambda x: rows.listed(s).index(x[0])):
            shape, shell = kernel.shape(tag), kernel.refs(tag)[0]
            parts.append(symbol(plane, tag, kernel.refs(kernel.refs(shell)[0])[0], shape))
            extent = around(extent, (0., 11., *shape.p))
        for q in [q for q in rows.listed(s) if q in (meshes or ())]:
            data, size = meshes[q]
            parts.append(b'\x30'+empty_display._node(q, True, floats(*size))[1:]+empty_display._children(1)+data)
            extent = around(extent, size)
        for b in bodies:
            if rows.host(b) == s:
                data, size = node(b)
                parts.append(data)
                extent = around(extent, size)
        head = empty_display._node(s, extent is not None, floats(*(extent or (1, 0, 0, 0, 0))))
        head = b'\x30'+head[1:] if meshes else head
        return head+empty_display._children(len(parts))+b''.join(branch+x for x in parts), extent
    top = [b for b in bodies if rows.host(b) not in bodies]
    drawn = [(empty_display._plane(s, tag, ORIGIN[rows.objects[s]['role']]), (0., 11., 0., 0., 0.))
             for s, tag in planes if rows.objects[s]['role'] in ORIGIN]
    drawn += map(node, top)
    extent = None
    for _, size in drawn:
        extent = around(extent, size)
    data = b'\0'+empty_display._node(rows.part, True, floats(*(extent or (0, 11, 0, 0, 0))))+empty_display._children(len(drawn))
    data += b''.join(branch+x for x, _ in drawn)+floats(1)
    return bytes((0xa3, 255))+struct.pack('<I', len(data)+4)+data


def without_mesh(blob, rows, planes, kernel):
    """The display with no extent, no faces and the empty scene."""
    r = read_regions(blob)
    keep = [i for i, e in r.items() if e.name != 'SurfacicReps']
    demand(keep == list(range(2, len(keep)+2)), 'order of the display')
    edits = {}
    for i in keep:
        above = r[r[i].parent].name if i > 2 else None
        if r[i].name == 'MainDataStream' and above == 'Header':
            demand(len(r[i].payload) == 63, 'header of the display')
            edits[i] = r[i].payload[:27]+bytes(24)+r[i].payload[51:]
        elif r[i].name == 'MainDataStream' and above == 'SceneGraph':
            edits[i] = empty_scene(rows, planes, kernel)
    demand(len(edits) == 2, 'streams of the display')
    entries = [Entry(r[i].name, r[i].parent, edits.get(i, r[i].payload) if r[i].kind == 2 else None, r[i].marker) for i in keep]
    return pack(entries, r[2].name, 0, nested=True, region_stamps={i: r[i].times for i in keep})


# ---------------------------------------------------------------- the file

def containers(raw):
    held = defaultdict(list)
    for e in profile98.catalog(raw)[0]:
        held[e['type']].append(e['payload'])
    demand(all(len(held[k]) == 1 for k in STREAMS), 'one stream of each kind is needed')
    return {k: held[k][0] for k in STREAMS}


def replaced(raw, edits):
    """The file with other streams. Refuses a file whose directory it does not write again byte for byte."""
    r, found = read_regions(raw), {}
    for i, e in r.items():
        if e.kind == 2 and e.name.startswith('Cont_'):
            kind = next((profile98.storage_type(x.payload) for x in r.values() if x.parent == e.parent and x.name == 'CATStorageProperty'), None)
            if kind in edits:
                found[i] = edits[kind]
    demand(len(found) == len(edits), 'the streams are not found in the directory')

    def file(new):
        return pack([Entry(e.name, e.parent, new.get(i, e.payload) if e.kind == 2 else None, e.marker) for i, e in r.items()], r[2].name, 0,
                    region_stamps={i: e.times for i, e in r.items()})
    demand(file({}) == raw, 'a directory this writer does not know')
    return file(found)


# ---------------------------------------------------------------- the check

def tags_of(history, r):
    return r['tags']+tuple(t for c in r['cells'] if c in history.cells for t in history.cells[c]['tags'])


def whole(history, r, tags):
    """Are the body of a result and all its faces, edges and corners in the solid?"""
    return tags is not None and all(t in tags for t in tags_of(history, r))


def faded(history, tags):
    """Older results whose body is gone. CATIA keeps them with all their cells, as what a later result was made
    from. They are not shown, and the same object has a newer result."""
    newest = {}
    for k, r in history.results.items():
        newest[r['serial']] = max(k, newest.get(r['serial'], 0))
    return {k for k, r in history.results.items() if tags is not None and not r['shown'] and newest[r['serial']] > k
            and not any(t in tags for t in r['tags'])}


def after(history, gone):
    """These results and every one that was made from them."""
    gone = set(gone)
    while True:
        cells = {c for c, v in history.cells.items() if v['owner'] in gone or v['owner'] not in history.results}
        while more := {c for c, v in history.cells.items() if c not in cells and any(i in cells or i not in history.cells for i in v['inputs'])}:
            cells |= more
        more = {k for k, r in history.results.items() if k not in gone and
                (any(i in gone or i not in history.results for i in r['inputs']) or any(c in cells or c not in history.cells for c in r['cells']))}
        if not more:
            return gone
        gone |= more


def rootless(history, rows):
    """Results of rows that are gone."""
    return {k for k, r in history.results.items() if r['serial'] not in rows.objects}


def lost(history, rows, tags):
    """Results that cannot stay: their row is gone, or their body, or something they were made from."""
    old = faded(history, tags)
    return after(history, rootless(history, rows) |
                 {k for k, r in history.results.items() if tags is not None and k not in old and not whole(history, r, tags)})


@refusing
def check(raw):
    """(contradictions, notes). A contradiction is one stream saying what another denies: a sentence and a count.
    Notes are true of parts that CATIA saved or took as well."""
    held = containers(raw)
    rows, history, kernel = Rows(held[SPEC]), History(held[HISTORY]), place198.Kernel(held[SOLID])
    out, notes, results, cells = {}, {}, history.results, history.cells

    def say(what, found, where=out):
        found = found if isinstance(found, int) else len(found)
        if found:
            where[what] = found
    here = lambda r: r['serial'] in rows.objects
    of = defaultdict(list)
    for r in results.values():
        of[r['serial']].append(r)
    try:
        _, count, listed, _ = envelope(held[SOLID])
        tags = set(kernel.book) if count == len(kernel.book) else None
    except ERRORS:
        listed, tags = None, None
    say('the solid does not read to the end', int(tags is None), notes)
    # history
    say('results of rows that are gone', [r for r in results.values() if not here(r)])
    old = faded(history, tags)
    dangling = {k for k, r in results.items() if here(r) and k not in old and not whole(history, r, tags)} if tags else set()
    say('results with a body, face, edge or corner that the solid does not hold', dangling)
    say('results made from one that is gone', {k for k in lost(history, rows, tags)-dangling if here(results[k])})
    say('older results whose body is gone', {k for k in old if here(results[k])}, notes)
    say('cells that no result lists', set(cells)-{c for r in results.values() for c in r['cells']})
    supports = {rows.support(s): s for s in rows.sketches if rows.support(s) is not None}
    say('sketch planes without a result', [s for s in supports if s not in of])
    moved = []
    for s in supports:
        try:
            stored, said = kernel.shape(history.of(s)['tags'][0]), rows.frame(supports[s])
            if max(place198.far(stored.p, said.o), place198.far(stored.u, said.h), place198.far(stored.v, said.v)) > 1e-6:
                moved.append(s)
        except (*ERRORS, AttributeError):
            continue                            # no plane to compare with
    say('sketch planes stored elsewhere than the specification says', moved)
    say('sketches up to date whose axes have no result',
        [s for s in supports if not rows.state.stale(supports[s]) and not any(t in of for t in rows.listed(s))])
    planes = rows.planes()
    bare = [s for s in planes if s not in of]
    reach = lambda s: planes[s] is not None and (planes[s][0] in of or planes[s][0] in planes and reach(planes[s][0]))
    say(BARE, [s for s in bare if reach(s) or not rows.state.stale(s)])
    say('planes without a result, and not of the one form that is known', [s for s in bare if rows.state.stale(s) and not reach(s)], notes)
    say('features on and up to date without a result', [s for s in rows.state.features() if rows.state.active(s) == 1
                                                        and not rows.state.stale(s) and s not in of and rows.solid(s) not in of])
    shown = [r for r in results.values() if r['shown']]
    solid = [r for r in shown if rows.kind(r['serial']) == 'Solid']
    other = [r for r in shown if here(r) and rows.kind(r['serial']) != 'GSMPlane']
    built = any(s in of or rows.solid(s) in of for s in rows.links if rows.link(s, 'ResultOUT') is not None) or any(rows.kind(s) == 'Solid' and rows.kind(rows.links[s]['owner']) in BODIES for s in of)
    say('the head of the history names a result although no solid has one', int(bool(history.head) and not built))
    ends = [history.of(rows.solid(b)) for b in rows.listed(rows.part) if rows.kind(b) == 'MechanicalTool' and rows.host(b) is None]
    say('a body ends in a stored solid, and no solid is shown or named as the head',
        [r for r in ends if r and not history.head and not solid and whole(history, r, tags)])
    say('a part that says it is up to date, with a stored solid and none shown or named as the head',
        int(not rows.state.pending and not history.head and not solid
            and any(rows.kind(r['serial']) == 'Solid' and whole(history, r, tags) for r in results.values())))
    say('the head of the history names no result', int(bool(history.head) and history.head not in results), notes)
    lit = {c for r in shown for c in r['cells']}
    say('faces, edges or corners with the wrong mark for shown', [c for c, v in cells.items() if (c in lit) != (v['mark'] == 1)], notes)
    # solid and its list
    told = {t for r in results.values() for t in r['tags']}
    bright = {t for r in shown for t in r['tags']}
    groups = {t for t in tags or () if kernel.kind(t) == GROUP}
    say('bodies that no result names', groups-told)
    past = {t for t in listed or () if t not in (tags or bright)}          # where the solid does not read, nobody can tell
    say(LISTS, (set(listed) ^ bright)-past if listed is not None else 0)
    say('the solid lists shown bodies that are gone', past if tags else 0, notes)
    try:
        full = Solid(held[SOLID])
        say('records that no body leads to', set(full.frames)-full.below(groups))
    except ERRORS:
        pass                                    # another release, or a class of record whose references are not known here
    dark = {t for v in rosters(held[SEEN]) for t in v}-bright
    say('shown bodies that the history does not know', dark-told)
    say('hidden bodies in the list of shown ones', dark & told, notes)
    # modes
    heads, tables = decode(held[MODES])
    wanted = modes(rows)
    pairs = list(zip(heads[1]+heads[6], heads[5]))
    if len(tables) == 7:
        pairs += [*zip(tables[2], tables[1]), *zip(tables[6], tables[5])]
    pairs = {(a, b) for a, b in pairs if a > 0}
    say('modes of rows that are gone', {a for a, _ in pairs if a not in rows.objects})
    say('modes with an old identifier', {a for a, b in pairs if a in rows.objects and rows.ident(a) != b})
    say('modes with another current feature', int(heads[0][-1:] != wanted[0][0][-1:]))
    solids = {s for s in wanted[0][6] if s > 0 and (rows.kind(s) == 'Solid' or rows.solid(s) is not None)}
    say('features or solids missing in the modes', solids-set(heads[6]))
    say('the modes differ from those the specification gives', int((heads, tables) != wanted), notes)
    # display
    try:
        seen = nested(held[DISPLAY])
        tree, mesh = combine196.scene(seen['SceneGraph']), faces_drawn(seen.get('SurfacicReps', b''))
    except ERRORS as stop:
        notes[f'the display does not read: {stop}'] = 1
    else:
        say('rows drawn that are gone', {s for s, *_ in tree if s and s not in rows.objects})
        past = mesh-tags if tags else set()     # CATIA leaves up to 6 in 1,239
        say('faces drawn that the solid does not hold', past, notes if 100*len(past) <= len(mesh) else out)
        say('a mesh although no solid is shown', int(bool(mesh) and not other))
        say('a solid shown without a mesh', int(bool(solid) and not mesh))
    at, _ = pending149.product_node(held[PRODUCT])
    say('part and product disagree on waiting for an update', int(at is not None and bool(held[PRODUCT][at] & STALE) != rows.state.pending))
    named = rows.named()
    say('names of faces or edges resolved in a result that is gone', [v for v in named if v not in results], notes)
    return out, notes


# ---------------------------------------------------------------- the writer

@refusing
def consistent(raw, stock=False, solids=None):
    """The part with every stream following its specification, which keeps its bytes. A part without a contradiction
    comes back as the same object. R21 only. Refuses what it cannot write, and what would cost a built solid.

    With `stock` the plate stays. Its results become the older ones of the first pad and of the sketch that was
    drawn in place of the old one, as in a part whose first sketch was redrawn and that waits for an update.

    solids: {serial: body232.Body} of the rows `Solid` that no feature made and whose solid is not stored yet (tools.solid256)."""
    wrong, _ = check(raw)
    if not wrong:
        return raw
    held = containers(raw)
    rows, history = Rows(held[SPEC]), History(held[HISTORY])
    demand(history.version == 13, 'a history of another release')
    solid = Solid(held[SOLID])
    had = {k for k, r in history.results.items() if r['shown'] and rows.kind(r['serial']) != 'GSMPlane'}
    # Numbers go on above everything that was ever used or is still named. A name must not meet a stranger. What is named in a solid
    # that comes now has its number already, see tools.solid256.numbered.
    key = max([history.head, *history.results, *history.cells, *(() if solids else rows.named())])+1
    stamp = max(((r['second'], r['tick']) for r in history.results.values()), default=(0, 0))
    if stock:
        for k, serial in redrawn(rows, history, held[SOLID]).items():
            history.name(k, serial)
    gone = lost(history, rows, solid.frames)
    # What is whole may go only with the rows it was built from, and only if the part says that it waits.
    intact = {k for k in gone if history.results[k]['serial'] in rows.objects and whole(history, history.results[k], solid.frames)}
    demand(intact <= after(history, rootless(history, rows)), 'a built result would be lost although every row it was built from is there: '
           'something it was made from is not whole in the solid')
    demand(rows.state.pending or not intact & had, 'the shown solid was built from rows that are gone, and the part says it is up to date')
    # What is shown goes only with rows that are gone. Damage in its own result is no reason to take it away.
    roots = after(history, rootless(history, rows))
    # Where neither a mesh nor a body is left, nothing is lost.
    drawing = 'SurfacicReps' in nested(held[DISPLAY])
    there = {k for k in had & gone if drawing or any(t in solid.frames for t in history.results[k]['tags'])}
    demand(there <= roots, 'what the part shows would be lost: its own result is not whole')
    history.drop(gone)
    told = {t for r in history.results.values() for t in r['tags']}
    if gone or 'bodies that no result names' in wrong or 'records that no body leads to' in wrong:
        keep = solid.below(sorted(t for t in told if t in solid.frames))
        solid.frames = {t: f for t, f in solid.frames.items() if t in keep}
    demand(solid.frames, 'nothing is left of the geometry')
    new, planes, stored = [], rows.planes(), []
    if solids:
        from tools import solid256
        key, stamp, stored = solid256.store(solid, history, rows, solids, key, stamp)
        new += [tag for _, tag, *_ in stored]
    bare = [s for s in planes if history.of(s) is None and planes[s] is not None]
    hidden = rows.hidden(bare)
    while ready := [s for s in bare if history.of(planes[s][0]) is not None]:
        for serial in ready:
            bare.remove(serial)
            of, frame = planes[serial]
            at, stamp = solid.append(support(frame)), (stamp[0], stamp[1]+1000)
            key = history.add(key, serial, at['body'], [(str(i+1), at[f'e{i}']) for i in (3, 2, 1, 0)]+[(None, at['face'])], stamp,
                              [history.of(of)['key']], serial not in hidden)
            new += [at['body']]*(serial not in hidden)
    supports = {rows.support(s): s for s in rows.sketches if rows.support(s) is not None}
    for serial in sorted(supports):
        if history.of(serial) is None:
            at, stamp = solid.append(support(rows.frame(supports[serial]))), (stamp[0], stamp[1]+1000)
            key = history.add(key, serial, at['body'], [(None, at['face'])]+[(i+2, at[f'e{i}']) for i in range(4)], stamp)
    shown = [r for r in history.results.values() if r['shown']]
    told = {t for r in history.results.values() for t in r['tags']}
    if gone or new or LISTS in wrong:
        solid.listed = sorted(t for r in shown for t in r['tags'])
    left = {r['key'] for r in shown if rows.kind(r['serial']) != 'GSMPlane'}
    if gone or stock:
        if history.head not in history.results and not stored:
            history.head = max((k for k in left if rows.kind(history.results[k]['serial']) == 'Solid'), default=0)
        lit = {c for r in shown for c in r['cells']}
        for c, v in history.cells.items():
            v['mark'] = int(c in lit)
            v['raw'] = v['raw'][:v['mark_at']]+bytes([v['mark']])+v['raw'][v['mark_at']+1:]
    demand(any(rows.kind(history.results[k]['serial']) == 'Solid' for k in left)
           or not any(rows.kind(r['serial']) == 'Solid' and whole(history, r, solid.frames) for r in history.results.values()),
           'a solid that is still there has to be shown, and no mesh of it is at hand')
    lists = [[t for t in v if t in told] for v in rosters(held[SEEN])] or [[]]
    lists[0] += new
    edits = {HISTORY: history.bytes(), SOLID: solid.bytes(), SEEN: b''.join(struct.pack(f'<I{len(v)}I', len(v), *v) for v in lists)}
    if any(w in wrong for w in MODAL):
        edits[MODES] = encode(*modes(rows))
    stale = any(w in wrong for w in REDRAWN)
    demand(stored or not left or had == left and not stale, 'another solid is left to show, and no mesh of it is at hand')
    demand(stored or not left or not new, 'a shown plane would have to be drawn beside a solid')
    demand(len(left) == len(stored) if stored else True, 'the part shows a solid besides')
    if stored:
        drawn = [(r['serial'], r['tags'][0]) for r in sorted(shown, key=lambda r: r['key']) if rows.kind(r['serial']) == 'GSMPlane']
        edits[DISPLAY] = solid256.drawn(held[DISPLAY], rows, drawn, place198.Kernel(edits[SOLID]), stored)
    elif stale or new or not left and 'SurfacicReps' in nested(held[DISPLAY]):
        drawn = [(r['serial'], r['tags'][0]) for r in sorted(shown, key=lambda r: r['key'])]
        edits[DISPLAY] = without_mesh(held[DISPLAY], rows, drawn, place198.Kernel(edits[SOLID]))
    if drawing and DISPLAY in edits and 'SurfacicReps' not in nested(edits[DISPLAY]):
        demand(rows.state.pending and roots or not gone and 'bodies that no result names' not in wrong, 'the part shows something that no result explains')
    at, _ = pending149.product_node(held[PRODUCT])
    if at is not None:
        flag = held[PRODUCT][at] & ~STALE & 0xff | STALE*rows.state.pending
        edits[PRODUCT] = held[PRODUCT][:at]+bytes([flag])+held[PRODUCT][at+1:]
    out = replaced(raw, {k: v for k, v in edits.items() if v != held[k]})
    demand(containers(out)[SPEC] == held[SPEC], 'the specification changed')
    still, _ = check(out)
    demand(not still, 'contradictions that stay: '+', '.join(still))
    return out


def redrawn(rows, history, blob):
    """{result: row} that hands the five results of the sketch of the plate to the sketch in its place: plane, origin,
    both directions and curves. Only if the first pad still has its result and both sketches lie on one plane."""
    kernel, gone = place198.Kernel(blob), rootless(history, rows)
    shown = [r for r in history.results.values() if r['shown'] and rows.kind(r['serial']) == 'Solid']
    demand(len(shown) == 1 and len(shown[0]['inputs']) == 1, 'the plate is not the one shown solid')
    pad = history.results[shown[0]['inputs'][0]]
    serial = pad['serial']
    demand(rows.kind(serial) == 'Pad' and rows.solid(serial) == shown[0]['serial'], 'the first feature is no pad, so the plate is nobody\'s older result')
    demand(rows.state.stale(serial) and rows.state.pending, 'the first pad says it is up to date')
    drawn = [first(t) for t in many(rows.link(rows.link(serial, 'Profile'), 'ProfileList'))]
    demand(len(drawn) == 1 and rows.kind(drawn[0]) == 'PRTSketch' and rows.state.stale(drawn[0]), 'the first pad has no single sketch that waits')
    sketch, support = drawn[0], rows.support(drawn[0])
    frame, axes = rows.frame(sketch), {rows.kind(t): t for t in rows.listed(support)}
    want = {support: place198.Plane(frame.o, frame.n, frame.h, frame.v), axes.get('2DAxis_Origin'): tuple(frame.o),
            axes.get('2DAxis_HDirection'): place198.Line(frame.o, frame.h), axes.get('2DAxis_VDirection'): place198.Line(frame.o, frame.v)}
    demand(len(want) == 4 and None not in want and len(gone) == 5 and not any(history.of(s) for s in (sketch, *want)),
           'the results without a row are not those of one sketch')
    demand(len(pad['inputs']) == 1 and pad['inputs'][0] in gone, 'the plate was not made from the sketch that is gone')
    out = {pad['inputs'][0]: sketch}
    flat = lambda shape: [x for v in shape for x in (v if isinstance(v, tuple) else (v,))]
    for k in gone-set(out):
        shape = kernel.shape(history.results[k]['tags'][0])
        fits = [s for s, w in want.items() if type(w) is type(shape) and place198.far(flat(w), flat(shape)) < 1e-9]
        demand(len(fits) == 1, 'the new first sketch lies on another plane than the one of the plate')
        out[k] = fits[0]
    demand(len(set(out.values())) == 5, 'the results without a row are not those of one sketch')
    return out


# ---------------------------------------------------------------- public parts

def _stored(solid, tag, frame):
    """Does the plane of a sketch stand in the solid as `support` writes it?"""
    new = Solid(b'')
    root = new.append(support(frame))['body']

    def tree(where, root):
        """The records below a body in the order they are met, without their tags. The plane is apart."""
        met, out, plane = [root], [], None
        for t in met:
            refs, rest = where.links(t)
            met += [x for x in dict.fromkeys(refs) if x not in met]
            if where.frames[t][0] == 0x27:
                plane, rest = rest, b''
            out.append((where.frames[t][0], where.frames[t][1], [met.index(x) for x in refs], rest))
        return out, plane
    (there, old), (mine, plane) = tree(solid, tag), tree(new, root)
    if there != mine:
        return 'other records'
    order = [solid.frames.get(tag-1+i) for i in range(len(new.frames))][1:] == list(new.frames.values())[1:]
    if old != plane:
        a, b = (place198.Kernel.plane(_One(x), 0) for x in (old, plane))
        if max(place198.far(x, y) for x, y in zip(a, b)) > 1e-9:
            return 'another plane'
    return ('byte for byte' if old == plane else 'but for the sign of a zero or the last digit')+('' if order else ', in another order')


class _One(place198.Kernel):
    def __init__(self, data):
        self.book, self.form = {0: (0x27, data)}, 'B2'


def _public(job):
    from tools import corpus187
    key, row = job
    try:
        raw = (corpus187.WORK/row['file']).read_bytes()
        found, notes = check(raw)
        held = containers(raw)
        rows, history = Rows(held[SPEC]), History(held[HISTORY])
        out = dict(row=row, found=found, notes=notes, history=history.version != 13 or history.bytes() == held[HISTORY],
                   modes=encode(*modes(rows)) == held[MODES], supports=sum(rows.support(s) is not None for s in rows.sketches),
                   plain=not any(o['kind'].startswith(('GSM', 'Sfd', 'Str', 'Elec', 'Assy', 'CATS')) and o['kind'] not in ('GSMPlane', 'GSMInternal', 'GSMTool')
                                 for o in rows.objects.values()))
    except ERRORS as stop:
        return dict(row=row, stop=str(stop))
    out['writer'], out['shown'], out['taken'] = _writer(raw, rows, history, held[SOLID])
    if row['release'] == 'R21':
        out['stored'] = _planes(rows, history, held[SOLID])
        out['offset'] = _offsets(rows, history, held)
        out['faults'] = _faults(raw, rows, held) if out['shown'] and out['writer'] == 'the same object' else Counter()
    try:
        solid = Solid(held[SOLID])
    except ERRORS:
        return dict(out, solid=None)
    return dict(out, solid=solid.bytes() == held[SOLID])


def _shown(rows, history, blob):
    """The solids that are shown and whole."""
    try:
        tags = set(place198.Kernel(blob).book)
    except ERRORS:
        return set()
    return {r['serial'] for r in history.results.values() if r['shown'] and rows.kind(r['serial']) == 'Solid' and whole(history, r, tags)}


def _faults(raw, rows, held):
    """Three faults put into a sound public part. The writer has to mend it with its solid, or to refuse."""
    before, out, tags = _shown(rows, History(held[HISTORY]), held[SOLID]), Counter(), set(place198.Kernel(held[SOLID]).book)

    def told(name, edits):
        try:
            bad = replaced(raw, edits)
        except ERRORS:
            out[name+': not put in, the file is not written again'] += 1
            return
        if not check(bad)[0]:
            out[name+': NOT SEEN'] += 1
            return
        try:
            new = containers(consistent(bad))
        except Refused as stop:
            out[name+': refused'+(', the solid is not written again' if any(w in str(stop) for w in ('geometry', 'does not read', 'record')) else '')] += 1
            return
        kept = before <= _shown(rows, History(new[HISTORY]), new[SOLID])
        out[name+(': mended, CATIA\'s bytes' if new == held else ': mended, the solid stays' if kept else ': THE SOLID WENT')] += 1
    heads, tables = decode(held[MODES])
    heads[0][-1] = 1
    told('another current feature', {MODES: encode(heads, tables)})
    history = History(held[HISTORY])
    made = next((history.results[i] for r in history.results.values() if r['serial'] in before for i in r['inputs']
                 if i in history.results and history.results[i]['cells'] and whole(history, history.results[i], tags)), None)
    cell = made and history.cells.get(made['cells'][0])
    if cell and cell['tags']:
        cell['raw'] = cell['raw'].replace(struct.pack('<I', cell['tags'][0]), struct.pack('<I', 0xfffffff), 1)
        told('a corner of an older result gone', {HISTORY: history.bytes()})
    history = History(held[HISTORY])
    for r in history.results.values():
        if r['serial'] in before:
            r['raw'] = r['raw'][:25]+b'\0'+r['raw'][26:]
    history.head = 0
    told('the solid hidden in the history', {HISTORY: history.bytes()})
    return out


def _writer(raw, rows, history, blob):
    """What the writer makes of a part CATIA saved: (outcome, does it show a whole solid, did that solid go)."""
    before = _shown(rows, history, blob)
    try:
        out = consistent(raw)
    except Refused as stop:
        return f'refused: {stop}'.split(': something')[0].split(', ')[0], bool(before), False
    if out is raw:
        return 'the same object', bool(before), False
    held = containers(out)
    return 'written', bool(before), bool(before-_shown(rows, History(held[HISTORY]), held[SOLID]))


def _offsets(rows, history, held):
    """Planes with an offset against what the writer would store: records, cells, and the symbol if the plane is shown."""
    out = Counter()
    try:
        solid, kernel, scene = Solid(held[SOLID], loose=True), place198.Kernel(held[SOLID]), nested(held[DISPLAY])['SceneGraph']
    except ERRORS:
        return out
    for s, known in rows.planes().items():
        r = history.of(s)
        if known is None or r is None or len(r['inputs']) != 1 or history.results.get(r['inputs'][0], {}).get('serial') != known[0]:
            continue
        try:
            out['planes'] += 1
            tag, past = r['tags'][0], History(held[HISTORY])
            new = Solid(b'')
            at = new.append(support(known[1]))
            old = {at['body']-tag+t: f for t, f in solid.frames.items() if at['body']-tag+t in new.frames}
            same = [t for t, f in new.frames.items() if old.get(t) == f]
            out['records byte for byte'] += len(same) == len(new.frames)
            out['but for the box kept with the body'] += set(new.frames)-set(same) == {at['body']}
            past.add(r['key'], s, tag, [(str(i+1), tag+at[f'e{i}']-at['body']) for i in (3, 2, 1, 0)]+[(None, tag+at['face']-at['body'])],
                     (r['second'], r['tick']), r['inputs'], r['shown'])
            out['history row byte for byte'] += past.results[r['key']]['raw'] == r['raw']
            out['cells byte for byte'] += all(past.cells[c]['raw'] == history.cells[c]['raw'] for c in r['cells'])
            if r['shown']:
                shell = kernel.refs(tag)[0]
                out['shown'] += 1
                out['symbol in the display'] += symbol(s, tag, kernel.refs(kernel.refs(shell)[0])[0], kernel.shape(tag)) in scene
        except ERRORS:
            out['not read'] += 1
    return out


def _planes(rows, history, blob):
    """How the sketch planes of a part stand in its solid."""
    try:
        solid, out = Solid(blob, loose=True), Counter()
    except ERRORS:
        return Counter({'not read': len(rows.sketches)})
    for s in rows.sketches:
        try:
            out[_stored(solid, history.of(rows.support(s))['tags'][0], rows.frame(s))] += 1
        except ERRORS:
            out['not read'] += 1
    return out


def _empty(job):
    """A part without a solid: are its streams those the writer makes of its specification?"""
    from tools import corpus187
    key, row = job
    try:
        rows = Rows(corpus187.spec(key))
        if any(o['kind'] == 'Solid' for o in rows.objects.values()):
            return None
        held = containers((corpus187.WORK/row['file']).read_bytes())
        history, solid, out = History(held[HISTORY]), Solid(held[SOLID]), dict(design=row['design_number'])
    except ERRORS:
        return None
    kinds = Counter(rows.kind(r['serial']) for r in history.results.values())
    if set(kinds) == {'GSMPlane', 'SketchSupport'}:             # a sketch that was never solved, and no solid
        later = [r for r in history.results.values() if rows.kind(r['serial']) == 'SketchSupport']
        history.drop({r['key'] for r in later})
        keep = solid.below(t for r in history.results.values() for t in r['tags'])
        solid.frames = {t: f for t, f in solid.frames.items() if t in keep}
        solid.limit = max(solid.frames)         # what the stream said before this sketch is not known
        for r in sorted(later, key=lambda r: r['key']):
            at = solid.append(support(rows.frame(next(s for s in rows.sketches if rows.support(s) == r['serial']))))
            history.add(r['key'], r['serial'], at['body'], [(None, at['face'])]+[(i+2, at[f'e{i}']) for i in range(4)], (r['second'], r['tick']))
        out['again'] = dict(history=history.bytes() == held[HISTORY], solid=solid.bytes() == held[SOLID], modes=encode(*modes(rows)) == held[MODES])
    if set(map(rows.kind, rows.listed(rows.part))) <= {*BODIES, *SETS, 'GSMPlane', 'MechanicalPartProperties'} \
            and {rows.objects[r['serial']]['role'] for r in history.results.values() if r['shown']} == {'xy-plane', 'yz-plane', 'zx-plane'}:
        out['scene'] = empty_scene(rows, [(r['serial'], r['tags'][0]) for r in history.results.values() if r['shown']]) == nested(held[DISPLAY])['SceneGraph']
    return out


def measure():
    """One save of each public design: how often the check finds something, and how often the writer gives CATIA's bytes."""
    from multiprocessing import Pool
    from tools import corpus187
    of = {}
    for k, r in sorted(corpus187._index()['parts'].items()):
        if r['form'] == 'OSMX' and r['bytes'] <= LARGEST:
            of[r['design_number']] = k, r
    with Pool(2) as pool:
        got = pool.map(_public, of.values(), chunksize=8)
        empty = [x for x in pool.map(_empty, corpus187.parts(('R21',), most=LARGEST).items(), chunksize=8) if x]
    read = [x for x in got if 'stop' not in x]
    r21 = [x for x in read if x['row']['release'] == 'R21']
    who = lambda rows: [len(rows), len({x['row']['producer'] for x in rows})]
    tables = {}
    for name, rows in (('all', read), ('R21', r21)):
        names = sorted({k for x in rows for k in (*x['found'], *(n for n in x['notes'] if not n.startswith('the display does')))})
        tables[name] = dict(designs_producers=who(rows), free_of_contradictions=who([x for x in rows if not x['found']]),
                            designs_producers_with={k: who([x for x in rows if k in x['found'] or k in x['notes']]) for k in names})
    writer = {}
    for name, rows in (('all', read), ('R21', r21)):
        built = [x for x in rows if x['shown']]
        writer[name] = dict(designs=len(rows), showing_a_whole_solid=len(built), outcome_of_those=dict(Counter(x['writer'] for x in built)),
                            outcome_of_the_others=dict(Counter(x['writer'] for x in rows if not x['shown'])), lost_a_shown_solid=sum(x['taken'] for x in rows))
    solid = [x for x in r21 if x.get('solid') is not None]
    plain = [x for x in r21 if x['plain']]
    return dict(designs_tried=len(got), not_read=len(got)-len(read), sketch_planes=sum(x['supports'] for x in read),
                sketch_planes_without_a_result=sum(x['found'].get('sketch planes without a result', 0) for x in read), check=tables,
                as_a_last_step=writer, faults_put_in_r21=dict(sorted(sum((x['faults'] for x in r21), Counter()).items())),
                offset_planes_r21=dict(sum((x['offset'] for x in r21), Counter())),
                written_again_r21=dict(
                    history=[sum(x['history'] for x in r21), len(r21)], solid=[sum(x['solid'] for x in solid), len(solid)],
                    modes=[sum(x['modes'] for x in r21), len(r21)], modes_without_surfaces=[sum(x['modes'] for x in plain), len(plain)],
                    sketch_planes=dict(sum((x['stored'] for x in r21), Counter())),
                    never_solved=[x['again'] for x in empty if 'again' in x],
                    empty_scene_saves_designs=[sum(x['scene'] for x in empty if 'scene' in x), sum('scene' in x for x in empty),
                                               len({x['design'] for x in empty if 'scene' in x})]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    c = sub.add_parser('check', help='what the streams of a part say against each other')
    c.add_argument('part', type=Path)
    c.add_argument('--json', action='store_true')
    f = sub.add_parser('fix', help='write the part without those contradictions')
    f.add_argument('source', type=Path)
    f.add_argument('output', type=Path)
    f.add_argument('--stock', action='store_true', help='keep the plate as the older result of the first pad')
    sub.add_parser('measure', help='the public parts, needs the local index of tools.corpus187')
    args = parser.parse_args(argv)
    if args.command == 'measure':
        print(json.dumps(measure(), indent=1))
        return 0
    try:
        if args.command == 'fix':
            raw = args.source.read_bytes()
            demand(not args.output.exists(), 'the output exists already')
            out = consistent(raw, args.stock)
            args.output.write_bytes(out)
            print('unchanged, no contradiction' if out == raw else f'{len(raw)} to {len(out)} bytes, {sum(check(raw)[0].values())} contradictions gone')
            return 0
        found, notes = check(args.part.read_bytes())
    except ERRORS as stop:
        print(f'refused: {stop}')
        return 2
    if args.json:
        print(json.dumps(dict(contradictions=found, notes=notes, catia_tested=False), indent=1))
    else:
        for title, lines in (('', found), ('note: ', notes)):
            for k, n in lines.items():
                print(f'{title}{k} ({n})')
        print(f'{sum(found.values())} contradictions of {len(found)} kinds' if found else 'no contradiction')
    return 1 if found else 0


if __name__ == '__main__':
    raise SystemExit(main())
