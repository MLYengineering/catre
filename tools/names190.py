"""H-190: how a specification names faces and edges, read, predicted and written as rows.

    python3 -m tools.names190 faces PART [FEATURE]
    python3 -m tools.names190 name  PART USE FEATURE FACE [FACE]
    python3 -m tools.names190 measure                     the public parts, needs the local index

A FACE is `end`, `start` or `side:N`, N the report number of a sketch element.
USE is what the name is for, a key of the record's `uses`, such as `sketch`,
`fillet`, `chamfer`. One FACE names a face, two name the edge between them.

A name is a tree. A node is ('E', maker, key, child...) for something a maker
made, or ('S', None, None, child...) for one face that several became. The
text of the tree is the `_Label` of a ShortBrpLocation, the makers in the
order of the text are its `_SpecList`. Grammar and keys agree with section
7.7 of the cadmpeg format document. What is new here is which rows CATIA
writes around a name, and with what in them.

Nothing here writes a part. No part was opened in CATIA.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h190.json'
PRISM = ('Pad', 'Pocket')
BLEND = ('EdgeFillet', 'Chamfer', 'TritangentFillet', 'FaceFillet')
POINTS = ('2DPoint', '2DCstPoint')
FACE, EDGE = ('FeatureFSUR', 'FeatureRSUR'), ('FeatureFEDGE', 'FeatureREDGE')
WRAP = 'FeatureIntersectionEdge'         # around each edge of a fillet from R20 on
OUT_OF_PROFILE = 3          # bits of MngFlgs: 1 an axis, 2 a construction element
TAIL = bytes.fromhex('6c7f7aba6aded511804a001083ff913c06000000')     # last of the four entries in a naming row's configuration
KEYS = {'side': '0', 'start': '1', 'end': '2'}


class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


# ---------------------------------------------------------------- the text

NODE = re.compile(rb'\(([EST])(?:,([^()#]*))?')
REF = re.compile(rb'#([0-9A-F]+)')


def parse(label, makers):
    """Text and makers -> tree. A node named again by its number is the same object in the tree."""
    demand(label[:1] == b'2', 'label form')
    nodes, open_, top, at, makers = [], [], [], 1, list(makers)
    while at < len(label):
        m = NODE.match(label, at)
        if m:
            maker = None
            if m[1] == b'E':
                demand(makers, 'more nodes than makers')
                maker = makers.pop(0)
            node = [m[1].decode(), maker, None if m[2] is None else m[2].decode(), []]
            (open_[-1][3] if open_ else top).append(node)
            nodes.append(node)
            open_.append(node)
            at = m.end()
            continue
        m = REF.match(label, at)
        if m:
            k = int(m[1], 16)
            demand(open_ and 1 <= k <= len(nodes) and nodes[k-1] not in open_, 'reference in a label')
            open_[-1][3].append(nodes[k-1])
            at = m.end()
            continue
        demand(label[at:at+1] == b')' and open_, 'label')
        open_.pop()
        at += 1
    demand(len(top) == 1 and not open_, 'label is not one closed node')
    demand(not makers, 'makers that no node names')
    made = {}

    def freeze(n):
        if id(n) not in made:
            made[id(n)] = (n[0], n[1], n[2])+tuple(freeze(c) for c in n[3])
        return made[id(n)]
    return freeze(top[0])


def text(tree):
    """Tree -> text and makers. The same node in two places is written once and then named by its number in
    hexadecimal. Two nodes that only look alike, such as the halves of one circle, are written out."""
    makers, seen, count = [], {}, [0]

    def write(t):
        if id(t) in seen:
            return b'#%X' % seen[id(t)]
        count[0] += 1
        number = count[0]
        if t[0] == 'E':
            makers.append(t[1])
        out = b'('+t[0].encode()+(b'' if t[2] is None else b','+t[2].encode())
        out += b''.join(write(c) for c in t[3:])+b')'
        seen[id(t)] = number
        return out
    return b'2'+write(tree), makers


def heads(tree):
    """Who made the face: one maker, or those of every face that went into it."""
    return [tree[1]] if tree[0] == 'E' else [h for c in tree[3:] for h in heads(c)]


# ---------------------------------------------------------------- the history

def history(data):
    """CATMFBRP: the results in the order they were made, and the cells each has, with the cells they came
    from. Layout after the naming report in cadmpeg's format document, versions 10 to 16."""
    at = 0

    def take(n, b=data):
        nonlocal at
        demand(at+n <= len(b), 'end of the history')
        at += n
        return b[at-n:at]
    u = lambda n: int.from_bytes(take(n), 'little')
    words = lambda n: [u(4) for _ in range(n)]
    tags = lambda: [(kind, u(4) if kind == 4 else None) for kind in (u(2) for _ in range(u(2)))]

    def key():
        b = take(u(2))
        if not b:
            return None
        n = int.from_bytes(b[:4], 'little')
        if len(b) == 4:
            return f'*{n:X}'
        if len(b) == 4+n:
            return b[4:].decode('latin1')
        demand(len(b) == 4+4*n, 'key')
        return tuple(struct.unpack(f'<{n}I', b[4:]))

    def row(kind):
        demand(u(2) == kind, 'history row')
        return u(4), u(4)+at
    version = u(2)
    demand(10 <= version <= 16 and u(1) == 1, 'history version')
    last = u(4)
    if version >= 16:
        u(4)
    results, cells = {}, {}
    for _ in range(u(4)):
        number, stop = row(2)
        take(11)
        entity = u(4)
        u(1)
        held = words(u(4 if version > 10 else 2))
        words(u(2))
        tags()
        sources = words(u(2)) if version >= 12 else []
        take(4 if version >= 13 else 0)
        demand(at == stop, 'result end')
        results[number] = dict(entity=entity, cells=held, sources=sources)
    for _ in range(u(4)):
        number, stop = row(3)
        owner, sources = u(4), words(u(2))
        u(1)
        name = key()
        key()
        take(2 if version >= 15 else 1)
        words(u(2))
        tags()
        demand(0 <= stop-at <= 1, 'cell end')
        at = stop
        cells[number] = dict(result=owner, key=name, sources=sources)
    return dict(version=version, last=last, results=results, cells=cells)


# ---------------------------------------------------------------- a part

def listed(value):
    return value if isinstance(value, list) else [] if value is None else [value]


class Part:
    """Rows of a specification by serial, as tools.rows187 reads them, and the history beside it."""
    def __init__(self, rows, past=None):
        self.rows, self.past = {o['serial']: (o, link) for o, link in rows}, past
        self.results_of = defaultdict(list)
        for n, v in sorted(past['results'].items()) if past else ():
            self.results_of[v['entity']].append(n)
        self.result_of = {s: n[-1] for s, n in self.results_of.items()}         # the newest
        self.owned = defaultdict(list)
        for s, (_, link) in self.rows.items():
            self.owned[link['owner']].append(s)
        self._loops, self._elements, self._cells, self._near, self.form = {}, {}, {}, None, b''

    @classmethod
    def read(cls, raw):
        from tools import profile98, rows187
        if not isinstance(raw, (bytes, bytearray)):
            raw = Path(raw).read_bytes()
        streams = defaultdict(list)
        for e in profile98.catalog(raw)[0]:
            streams[e['type']].append(e['payload'])
        demand(len(streams['CATPrtCont']) == 1, 'one specification')
        doc = rows187.Spec(streams['CATPrtCont'][0])
        rows = [doc.row(i)[:2] for i in range(len(doc.spans))]
        for o, _ in rows:
            exact(o, doc.data)
        past = history(streams['CATMFBRP'][0]) if len(streams['CATMFBRP']) == 1 else None
        from tools import early_names                # parts first written long ago name faces in short rows
        return cls([r for r in rows if not r[0].get('opaque')]+early_names.rows(rows, doc.data), past)

    def kind(self, s):
        return self.rows[s][0]['kind'] if isinstance(s, int) and s in self.rows else None

    def link(self, s, name):
        return self.rows[s][1]['links'].get(name) if s in self.rows else None

    def value(self, s, name):
        """Of the object, or of the one it is a copy of."""
        for _ in range(6):
            if s not in self.rows:
                return None
            for f in self.rows[s][0]['fields']:
                if f['name'] == name:
                    return f['value']
            s = self.rows[s][1].get('model')
        return None

    def find(self, name):
        if isinstance(name, int) or name.isdigit():
            demand(int(name) in self.rows, 'no such object')
            return int(name)
        found = [s for s, (o, _) in self.rows.items() if name in (o['role'], self.value(s, 'MMAlias'))]
        demand(len(found) == 1, f'{len(found)} objects named {name}')
        return found[0]

    # names that stand in the part

    def stored(self, location):
        """The tree of a ShortBrpLocation."""
        label = self.value(location, '_Label')
        demand(self.kind(location) == 'ShortBrpLocation' and label, 'no stored name')
        return parse(label, listed(self.link(location, '_SpecList')))

    def faces_of(self, selection):
        """The faces a Feature... row names: one, or the two beside an edge."""
        label = self.link(selection, 'Label')
        if self.kind(label) == 'BrpRsur':
            return [self.stored(self.link(label, '_Support'))]
        demand(self.kind(label) == 'BrpIRedge', 'no face and no edge between faces')
        sides = listed(self.link(label, '_Supports')) or [self.link(label, n) for n in ('_LeftSupport', '_RightSupport')]
        return [self.stored(self.link(s, '_Support')) for s in sides]

    def places(self, pattern):
        """The 2DPoint rows a UserPattern goes to, in its own order, without the point of the feature itself.

        VertexList names each of them: the last number of the ReportName of the point stands in the stored name. So a
        sketch may hold more points than the pattern uses. 734 such patterns in 35 public designs name them so."""
        demand(self.kind(pattern) == 'UserPattern', 'not a UserPattern')
        home = [s for s in listed(self.link(pattern, 'ListSpec')) if self.kind(s) == 'PRTSketch']
        demand(len(home) == 1, 'its places are not in one sketch')
        known, out = {(self.value(q, 'ReportName') or [None])[-1]: q for q in self.owned.get(home[0], ()) if self.kind(q) == '2DPoint'}, []
        for v in listed(self.link(pattern, 'VertexList')):
            tree = self.stored(self.link(self.link(v, 'Label'), '_Support'))
            demand(tree[1] == home[0] and str(tree[2]).isdigit() and int(tree[2]) in known, 'a place is no point of its sketch')
            out.append(known[int(tree[2])])
        demand(out, 'it names no place')
        return out

    # names from sketch and feature rows alone

    def sketch_of(self, feature):
        demand(self.kind(feature) in PRISM, 'not a Pad or Pocket')
        profile = listed(self.link(self.link(feature, 'Profile'), 'ProfileList'))
        demand(len(profile) == 1 and self.kind(profile[0]) == 'PRTSketch', 'profile is not one sketch')
        return profile[0]

    def elements(self, sketch):
        """Report number -> element, for what goes into a profile. Points, axes and construction elements do not."""
        if sketch in self._elements:
            return self._elements[sketch]
        out = self._elements[sketch] = {}
        for s in self.owned.get(sketch, ()):
            if self.kind(s) in POINTS:
                continue
            flags = self.value(s, 'MngFlgs')
            if flags and flags[0] & OUT_OF_PROFILE:
                continue
            if self.kind(s).endswith('GeometrySet'):    # projected or cut from the solid
                out.update(self.elements(s))
            elif self.value(s, 'ReportName'):
                out[self.value(s, 'ReportName')[-1]] = s
        return out

    def end(self, feature):
        return 'E', feature, KEYS['end']

    def start(self, feature):
        return 'E', feature, KEYS['start']

    def side(self, feature, number):
        sketch = self.sketch_of(feature)
        demand(number in self.elements(sketch), f'no profile element with report number {number}')
        return 'E', feature, KEYS['side'], ('E', sketch, str(number))

    def face(self, feature, word):
        if word in ('end', 'start'):
            self.sketch_of(feature)
            return getattr(self, word)(feature)
        demand(re.fullmatch(r'side:\d+', word), 'a face is end, start or side:N')
        return self.side(feature, int(word[5:]))

    def faces(self, feature):
        """Every face of a Pad or Pocket with two stored lengths, by what it is."""
        out = {('end',): self.end(feature), ('start',): self.start(feature)}
        out.update({('side', n): self.side(feature, n) for n in self.elements(self.sketch_of(feature))})
        return out

    def limit_types(self, feature):
        return tuple(self.rows[t][0].get('value') if (t := self.link(self.link(feature, n), 'Type')) in self.rows else None
                     for n in ('EndLimit', 'StartLimit'))

    def loops(self, feature):
        """Element -> is it on an outer loop, and each loop walked with the material on the left."""
        sketch = self.sketch_of(feature)
        if sketch not in self._loops:
            self._loops[sketch] = walk({s: self._points(s) for s in self.elements(sketch).values()})
        return self._loops[sketch]

    def _points(self, s):
        v = self.value(s, 'DataBloc')
        demand(self.kind(s) in ('2DLine', '2DCircle') and v and len(v) == 7 and None not in v, 'a shape not read')
        if self.kind(s) == '2DLine':
            return [(v[0]+t*v[2], v[1]+t*v[3]) for t in v[4:6]]
        x, y, turn, r, a, b = v[:6]
        b += 2*math.pi*(b < a)
        n = max(3, int((b-a)/0.2)+2)
        return [(x+r*math.cos(turn+a+(b-a)*i/n), y+r*math.sin(turn+a+(b-a)*i/n)) for i in range(n+1)]

    def sides(self, a, b):
        """Left and right of the edge between two faces of one Pad or Pocket, from the geometry of its sketch."""
        feature = a[1]
        demand(a[0] == b[0] == 'E' and b[1] == feature and self.kind(feature) in PRISM and a != b, 'faces of two features')
        outer, rings = self.loops(feature)
        numbers = self.elements(self.sketch_of(feature))
        turn = -1 if self.value(self.link(feature, 'Direction'), 'Rev') else 1
        if self.kind(feature) == 'Pocket':
            turn = -turn
        caps = [f for f in (a, b) if f[2] in '12']
        for f in (a, b):
            demand(f in caps or len(f) == 4 and int(f[3][2]) in numbers, 'no such face')
        demand(len(caps) < 2, 'start and end have no edge')
        if caps:
            cap, side = caps[0], b if a is caps[0] else a
            first = (turn == 1) == (cap[2] == KEYS['start'])
            if not outer[numbers[int(side[3][2])]]:
                first = not first
            return (cap, side) if first else (side, cap)
        e, f = (numbers[int(t[3][2])] for t in (a, b))
        for ring in rings:
            if e in ring and f in ring:
                i, j, n = ring.index(e), ring.index(f), len(ring)
                demand(n > 2 and (i-j) % n in (1, n-1), 'elements that do not meet once')
                after = (i-j) % n == 1
                return (a, b) if after == (turn == 1) else (b, a)
        raise Refused('elements of two loops')

    # names from the history

    def made_by(self, feature):
        """The faces the history says a Pad or Pocket made. A cell without a key is an older face it only cut."""
        number, cells = self.result_of[feature], self.past['cells']
        entity = lambda c: self.past['results'][cells[c]['result']]['entity']
        return {('E', feature, cells[c]['key'])+tuple(('E', entity(q), cells[q]['key']) for q in cells[c]['sources'] if q in cells)
                for c in self.past['results'][number]['cells'] if c in cells and cells[c]['result'] == number and cells[c]['key']}

    def cell_name(self, c, depth=0):
        """The name of any cell. A change leaves the name alone. A blend is a new face of its fillet, any other
        cell of a solid with several sources is the one face they became."""
        if c not in self._cells:
            self._cells[c] = self._cell_name(c, depth)
        return self._cells[c]

    def _cell_name(self, c, depth):
        cells = self.past['cells']
        demand(c in cells and depth < 99, 'cell not in the history')
        cell = cells[c]
        entity = lambda q: self.past['results'].get(cells[q]['result'], {}).get('entity') if q in cells else None
        below = cell['sources']
        if cell['key'] is None and len(below) == 1 and self.kind(entity(below[0])) != 'PRTSketch':
            return self.cell_name(below[0], depth+1)
        names = [self.cell_name(q, depth+1) for q in below]
        if cell['key'] is None and len(below) > 1 and self.kind(entity(c)) == 'Solid' and self.kind(self.maker(entity(c))) not in BLEND:
            flat = []
            for n in names:
                flat += [q for q in (n[3:] if n[0] == 'S' else [n]) if q not in flat]
            return ('S', None, None, *flat) if len(flat) > 1 else flat[0]
        return ('E', entity(c), cell['key'], *names)

    def standing(self, solid):
        """The names of all faces a solid has."""
        return [self.cell_name(c) for c in self.past['results'][self.result_of[solid]]['cells']]

    # the rows

    def maker(self, s):
        owner = self.rows[s][1]['owner']
        # A solid that a body holds itself was made by no feature. It names its faces on its own (H-256).
        return owner if self.kind(s) == 'Solid' and self.kind(owner) not in ('MechanicalTool', 'HybridBody') else s

    def solid(self, target):
        """The object whose result a Support leads to."""
        for _ in range(50):
            if not isinstance(target, tuple):
                return target
            target = self.link(*target)
        return None

    def last_solid(self):
        made = [n for s, n in self.result_of.items() if self.kind(s) == 'Solid']
        return self.past['results'][max(made)]['entity'] if made else None

    def scope(self, support):
        return self.result_of.get(self.solid(support))

    def support(self, faces):
        """A feature that had a hand in every face: itself, the oldest where there are several. None: what the
        latest of the makers left."""
        made = [{self.maker(h) for h in heads(t)} for t in faces]
        demand(all(m in self.rows for ms in made for m in ms), 'maker not in the part')
        common = set.intersection(*made)
        return min(common) if common else (max(set.union(*made)), 'ResultOUT')

    def name(self, use, *faces, inside=None, takes=None, modern=False, table=None, keep=False):
        """The rows CATIA would write, in their order.

        use     a key of `uses` in the record
        faces   one tree for a face, two for an edge
        inside  the dress-up feature the name is for: its ResultIN is the support
        takes   what that feature takes in, where it is not in the part yet. Left out: the solid made last
        modern  the edge row of R24 and later
        keep    leave the two faces as they are given, where the side rule does not reach

        Each row: kind, flag, extra, owner, position, identifier, fields, text. A target `+N` is the N-th of these rows,
        `owner` the object that uses the name. An identifier is counted from the highest in the part.
        """
        table = table or json.loads(RECORD.read_text())['table']
        demand(use in table['uses'], f'no use {use}')
        entry = table['uses'][use]
        demand(len(faces) in (1, 2), 'one face or two')
        kind = entry['edge' if len(faces) == 2 else 'face']
        demand(kind, 'never seen for this use')
        if len(faces) == 2 and not keep:
            faces = self.sides(*faces)
        if entry['support'] == 'ResultIN':
            demand(inside is not None, 'a dress-up names faces of what goes into it')
            support = inside, 'ResultIN'
        else:
            support = self.support(faces)
        known = support if (support[0] if isinstance(support, tuple) else support) in self.rows else takes or self.last_solid()
        edge = {True: 'BrpIRedge list', False: 'BrpIRedge'}[modern]
        plan = [(f'{kind} {use}', None, support)]
        if len(faces) == 1:
            plan += [(f'BrpRsur {kind[7:]}', 0, None), ('ShortBrpLocation', 1, faces[0])]
            idents = [2, 1, 0]
        else:
            plan += [(edge, 0, None), ('BrpRsur', 1, None), ('ShortBrpLocation', 2, faces[0]),
                     ('BrpRsur', 1, None), ('ShortBrpLocation', 4, faces[1])]
            idents = [5, 4, 0, 1, 2, 3]
        children = {0: [1], 1: [2] if len(faces) == 1 else [2, 4], 2: [3], 4: [5]}
        out = []
        for i, (shape, owner, about) in enumerate(plan):
            demand(shape in table['rows'], f'no row {shape} in the table')
            t = table['rows'][shape]
            label, makers = text(about) if t['kind'] == 'ShortBrpLocation' else (None, [])
            below = [f'+{c}' for c in children.get(i, [])] if t['kind'] != 'ShortBrpLocation' else []
            fields = []
            for f in t['fields']:
                n, f = f['name'], dict(f)
                if n in ('Label', '_Support', '_LeftSupport'):
                    f['target'] = below[0]
                elif n == '_RightSupport':
                    f['target'] = below[1]
                elif n == '_Supports':
                    f['target'] = below
                elif n == 'Support':
                    f['target'] = support
                elif n == '_SpecList':
                    f['target'] = makers
                elif n == '_Label':
                    f['value'] = label
                elif n == 'CurrentResolveScopeInfo':
                    f['value'] = self.scope(known)
                elif n == '_AlgorithmConfiguration':
                    f['value'] = self.configuration(known)
                if f['operand'] == 'count':
                    f['operand'] = len(f['target'])
                fields.append(f)
            out.append(dict(kind=t['kind'], flag=t['flag'], extra=2 if i == 4 else 1, position=entry['position'] if not i else None,
                            owner='owner' if owner is None else f'+{owner}', identifier=idents[i]+1, fields=fields))
        return self.wrapped(out, faces, support, self.scope(known), table) if use == 'fillet edge' else out

    def wrapped(self, rows, faces, support, scope, table):
        """The row a fillet of R20 and later has around the name of an edge."""
        up = lambda t: f'+{int(t[1:])+1}' if isinstance(t, str) and t[0] == '+' else t
        for row in rows:
            row['owner'] = '+0' if row['owner'] == 'owner' else up(row['owner'])
            for f in row['fields']:
                if 'target' in f:
                    f['target'] = [up(t) for t in f['target']] if isinstance(f['target'], list) else up(f['target'])
        t = table['rows'][WRAP]
        fields = [dict(f) for f in t['fields']]
        given = dict(AreteInit='+1', Support=support, FirstOperand=[max(self.maker(h) for t in faces for h in heads(t))])
        for f in fields:
            if f['name'] in given:
                f['target'] = given[f['name']]
            if f['name'] == 'CurrentResolveScopeInfo':
                f['value'] = scope
        return [dict(kind=WRAP, flag=t['flag'], extra=1, position=2, owner='owner', identifier=rows[0]['identifier']+1, fields=fields)]+rows

    def configuration(self, support):
        """Three entries of the feature that is named, and a fourth of its own."""
        s = self.maker(self.solid(support))
        if self._near is None:
            held = (self.value(q, '_AlgorithmConfiguration') for q in self.rows if self.kind(q) in PRISM+FACE+EDGE)
            self._near = next((h for h in held if h and len(h) in (81, 101)), self.form)     # form: of the release, given by a writer
        held = self.value(s, '_AlgorithmConfiguration')
        held = held if held and len(held) in (81, 101) else self._near
        return bytes(held[:61])+TAIL if held else None


def exact(o, data):
    """One byte stands for 1, 0 and -1 in a list of reals (H-178). The readers leave it open."""
    short = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
    for f in o['fields']:
        if f['type'] == 7 and isinstance(f['value'], list) and len(f['value']) == len(f['places']):
            f['value'] = [short.get(data[at]) if v is None else v for v, at in zip(f['value'], f['places'])]


def walk(shapes):
    close = lambda p, q: abs(p[0]-q[0]) < 1e-3 and abs(p[1]-q[1]) < 1e-3
    left, rings = dict(shapes), []
    while left:
        s, points = left.popitem()
        ring, line = [s], list(points)
        while not close(line[0], line[-1]):
            for q, p in left.items():
                if close(p[0], line[-1]) or close(p[-1], line[-1]):
                    line += p[1:] if close(p[0], line[-1]) else p[::-1][1:]
                    ring.append(q)
                    del left[q]
                    break
            else:
                raise Refused('a profile that is not closed')
        rings.append((ring, line))

    def within(q, line):
        odd = False
        for (x1, y1), (x2, y2) in zip(line, line[1:]):
            if (y1 > q[1]) != (y2 > q[1]) and q[0] < (x2-x1)*(q[1]-y1)/(y2-y1)+x1:
                odd = not odd
        return odd
    outer, out = {}, []
    for ring, line in rings:
        deep = sum(within(line[0], other) for r, other in rings if r is not ring) % 2
        area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(line, line[1:]))
        outer.update({s: not deep for s in ring})
        out.append(ring if (area > 0) != bool(deep) else ring[::-1])
    return outer, out


# ---------------------------------------------------------------- measured on what CATIA wrote

def consumers(part):
    """selection -> (kind, field) of what uses it. The list of owned objects is not a use."""
    out = defaultdict(list)
    for s, (o, link) in part.rows.items():
        for name, found in link['links'].items():
            if name != '_FtrList':
                for t in listed(found):
                    t = t[0] if isinstance(t, tuple) else t
                    if isinstance(t, int):
                        out[t].append((o['kind'], name, s))
    return out


def misplaced(part):
    """(support, face) where a sketch stands on a face whose identifier is above that of the support. CATIA makes
    the name first, so the support, the sketch and the feature come after it."""
    found = ((s, part.link(s, 'GenerElts')) for s in part.rows if part.kind(s) == 'SketchSupport')
    return [(s, f) for s, f in found if part.kind(f) == 'FeatureFSUR' and part.rows[f][0]['ident'] >= part.rows[s][0]['ident']]


# What the uses are called here, and the field CATIA puts the name in.
USES = {('SketchSupport', 'GenerElts'): 'sketch', (WRAP, 'AreteInit'): 'fillet edge',
        ('CstEdgeRibbon', 'ObjectList'): 'fillet', ('ChamferRibbon', 'ObjectList'): 'chamfer',
        ('VarEdgeRibbon', 'ObjectList'): 'variable fillet', ('Limit', 'Init'): 'limit',
        ('R7ProjectedGeometrySet', 'ImportedGeometry'): 'projection', ('R7IntersectedGeometrySet', 'ImportedGeometry'): 'cut',
        ('RectPattern', 'Line1'): 'pattern', ('CircPattern', 'Direction'): 'circular pattern', ('Mirror', 'SymPlane'): 'mirror',
        ('Thread', 'FaceSupport'): 'thread', ('Thread', 'FaceLimit'): 'thread limit', ('Shell', 'FaceList'): 'shell',
        ('Draft', 'SupportToDraft'): 'draft', ('Draft', 'Neutral'): 'draft neutral', ('PullDir', 'PullDirSpec'): 'draft direction',
        ('Thickness', 'FaceList'): 'thickness'}


def shape_of(part, s, count=None):
    """The make of a row without what is particular to it."""
    o, link = part.rows[s]
    fields = []
    for f in o['fields']:
        t = link['links'].get(f['name'])
        one = t[0] if isinstance(t, tuple) else t
        operand = f['operand']
        if isinstance(one, int) and part.kind(one) and operand == part.rows[one][0]['ident']:
            operand = 'identifier'
        elif f['name'] == 'Support' and operand > 2:
            operand = 'identifier'
        elif isinstance(t, list) and operand == len(t):
            operand = 'count'
        elif isinstance(t, list) and t and operand == part.rows.get(t[-1] if isinstance(t[-1], int) else None, [{}])[0].get('ident'):
            operand = 'identifier'
        elif f['name'] == 'CurrentResolveScopeInfo' or operand > 1200:
            operand = 'counter'
        free = f['name'] in ('_Label', '_AlgorithmConfiguration', 'CurrentResolveScopeInfo')
        fields.append((f['name'], f['type'], f['marker'], f['mode'], f['tag'], operand, None if free else f['value']))
    return o['kind'], o['flag'], tuple(fields)


def learn(parts):
    """The table a writer needs: per use the kind, support and mark, per row its fields. Counted in designs."""
    rows, uses, seen = defaultdict(lambda: defaultdict(lambda: (set(), set()))), defaultdict(lambda: defaultdict(Counter)), set()
    ranks, usual = defaultdict(set), defaultdict(Counter)
    for design, producer, part in parts:
        used = consumers(part)
        for s, (o, link) in part.rows.items():
            kind = o['kind']
            if 'model' in link:
                continue
            parent = part.kind(link['owner'])
            if kind in FACE+EDGE:
                by = {USES[k, f] for k, f, _ in used[s] if (k, f) in USES}
                if len(by) != 1:
                    continue
                use = by.pop()
                name = f'{kind} {use}'
                e = uses[use]
                support = part.link(s, 'Support')
                e['edge' if kind in EDGE else 'face'][kind] += (design, use, kind) not in seen
                seen.add((design, use, kind))
                e['support'][support[1] if isinstance(support, tuple) and support[1] == 'ResultIN' else 'the feature'] += 1
                e['position']['owner' if link.get('position') == link['owner'] else link.get('position')] += 1
                ranks[use].add(producer)
            elif kind == 'BrpRsur':
                name = 'BrpRsur' if parent == 'BrpIRedge' else f'BrpRsur {parent[7:]}' if parent in FACE else None
            elif kind == 'BrpIRedge':
                name = 'BrpIRedge list' if part.value(s, '_ManifoldType') else 'BrpIRedge'
            elif kind == WRAP:
                name = WRAP
            else:
                name = 'ShortBrpLocation' if kind == 'ShortBrpLocation' and parent == 'BrpRsur' else None
            if name is None:
                continue
            shape = shape_of(part, s)
            designs, producers = rows[name][shape]
            for n, f in enumerate(o['fields']):
                if design not in designs and shape[2][n][5] == 'counter':
                    usual[name, shape, n][f['operand']] += 1
            designs.add(design)
            producers.add(producer)
    table = dict(uses={}, rows={})
    for name, shapes in rows.items():
        use = name.split(' ', 1)[-1]
        if ' ' in name and name.startswith('Feature') and len(ranks[use]) < 3:
            continue
        # the shape most producers have. Where two are level, the fuller one
        shape = max(shapes, key=lambda x: (len(shapes[x][1]), len(x[2]), len(shapes[x][0]), str(x)))
        kind, flag, fields = shape
        keep = []
        for i, (n, t, m, mode, tag, op, v) in enumerate(fields):
            keep.append(dict(name=n, type=t, marker=m, mode=mode, tag=tag, operand=op, value=v))
            if op == 'counter':
                keep[-1]['usual'] = usual[name, shape, i].most_common(1)[0][0]
        table['rows'][name] = dict(kind=kind, flag=flag, designs=len(shapes[shape][0]), producers=len(shapes[shape][1]),
                                   of=[len(set().union(*(a for a, _ in shapes.values()))), len(set().union(*(b for _, b in shapes.values())))],
                                   fields=keep)
    for use, e in uses.items():
        if len(ranks[use]) < 3:
            continue
        most = lambda c: c.most_common(1)[0][0] if c else None
        table['uses'][use] = dict(field='.'.join(next(k for k, v in USES.items() if v == use)), face=most(e['face']), edge=most(e['edge']),
                                  support=most(e['support']), position=most(e['position']), producers=len(ranks[use]))
    for use in table['uses'].values():
        for side in ('face', 'edge'):
            name = use[side] and f'{use[side]} {next(u for u in table["uses"] if table["uses"][u] is use)}'
            if name and (name not in table['rows'] or use['support'] != 'ResultIN' and use[side] not in ('FeatureFSUR', 'FeatureFEDGE')):
                use[side] = None
    return table


def chain(part, selection):
    """The rows CATIA wrote for one name, in the order `name` gives them."""
    label = part.link(selection, 'Label')
    out = [selection, label]
    if part.kind(label) == 'BrpRsur':
        return out+[part.link(label, '_Support')]
    for b in listed(part.link(label, '_Supports')) or [part.link(label, n) for n in ('_LeftSupport', '_RightSupport')]:
        out += [b, part.link(b, '_Support')]
    return out


OLDER, ORDER = 'an older result of the same object', 'order of fields'


def held_support(part, s):
    return part.link(s, 'Support')


def compare(part, serials, made):
    """What of the made rows is not what CATIA wrote. Identifiers by their order, counters left out."""
    out = []
    if len(serials) != len(made) or [part.kind(s) for s in serials] != [m['kind'] for m in made]:
        return ['the chain of rows']
    if serials != list(range(serials[0], serials[0]+len(serials))):
        out.append('serials not in a row')
    top = part.rows[serials[0]][1]['owner']
    real = lambda t: serials[int(t[1:])] if isinstance(t, str) and t[0] == '+' else t
    ids = [part.rows[s][0]['ident'] for s in serials]
    rank = lambda v: [sorted(v).index(x) for x in v]
    if rank(ids) != rank([m['identifier'] for m in made]):
        out.append('order of identifiers')
    for i, (s, m) in enumerate(zip(serials, made)):
        o, link = part.rows[s]
        tell = lambda what: out.append(f'{"selection" if m["kind"] in FACE+EDGE else m["kind"]}: {what}')
        if o['flag'] & ~4 != m['flag'] & ~4:
            tell('flag')
        if link['owner'] != (top if m['owner'] == 'owner' else real(m['owner'])):
            tell('owner')
        if i and o.get('extra') != m['extra']:
            tell('number among its siblings')
        mine = {f['name']: f for f in m['fields']}
        names = [f['name'] for f in o['fields']]
        if sorted(names) != sorted(mine):
            tell('set of fields')
            continue
        if names != [f['name'] for f in m['fields']]:
            tell(ORDER)
        _, _, shape = shape_of(part, s)
        for f, (n, kind, marker, mode, tag, operand, _) in zip(o['fields'], shape):
            g = mine[n]
            if (kind, marker & ~0x10, mode, tag) != (g['type'], g['marker'] & ~0x10, g['mode'], g['tag']):
                tell(f'make of {n}')
            want = g.get('target')
            want = [real(t) for t in want] if isinstance(want, list) else real(want)
            held = link['links'].get(n)
            if (held or None) != (want or None):
                tell(f'target of {n}')
            if f['value'] != g['value'] and not (n == 'CurrentResolveScopeInfo' and g['value'] is None):
                older = n == 'CurrentResolveScopeInfo' and f['value'] in part.results_of.get(part.solid(held_support(part, s)), ())
                tell(OLDER if older else f'value of {n}')
    return out


def beside(part, s, made, around):
    """The number in front of each field: the identifier of the target, a length, or a fixed number. Counters left out."""
    for q, m in zip(([] if around is None else [around])+chain(part, s), made):
        held = {n: operand for n, *_, operand, _ in shape_of(part, q)[2]}
        for f in m['fields']:
            want = f['operand'] if isinstance(f['operand'], str) else 'count' if isinstance(f.get('target'), list) and f['name'] in ('_SpecList', '_Supports') else f['operand']
            if 'counter' not in (want, held[f['name']]) and want != held[f['name']]:
                return False
    return True


def as_request(part, tree):
    """(feature, word) of a face of a Pad or Pocket, so that its name can be predicted and not copied."""
    if tree[0] != 'E' or part.kind(tree[1]) not in PRISM:
        return None
    if len(tree) == 3 and tree[2] in ('1', '2'):
        return tree[1], 'start' if tree[2] == '1' else 'end'
    if len(tree) == 4 and tree[2] == '0' and len(tree[3]) == 3 and part.kind(tree[3][1]) == 'PRTSketch' and (tree[3][2] or '').isdigit():
        return tree[1], f'side:{tree[3][2]}'
    return None


class Count(dict):
    """key -> rows, designs, producers"""
    def add(self, key, part):
        e = self.setdefault(key, [0, set(), set()])
        e[0] += 1
        e[1].add(part[0])
        e[2].add(part[1])

    def plain(self):
        return {k: [n, len(d), len(p)] for k, (n, d, p) in sorted(self.items(), key=lambda kv: str(kv[0]))}


def dress(part, s):
    """The feature around a selection that takes a result in."""
    for _ in range(8):
        s = part.rows[s][1]['owner'] if s in part.rows else None
        if part.link(s, 'ResultIN') is not None:
            return s
    return None


def survey(who, part, table, count, misses):
    """One part against the rules. `count` takes every check, `misses` what a remade chain got wrong."""
    used, merged = consumers(part), None
    for s, (o, link) in part.rows.items():
        kind = o['kind']
        if kind == 'ShortBrpLocation' and 'model' not in link and part.value(s, '_Label'):
            try:
                good = text(part.stored(s)) == (part.value(s, '_Label'), listed(link['links'].get('_SpecList')))
            except Refused:
                good = False
            count.add(f'text read and written again: {good}', who)
            if good and part.past and part.stored(s)[0] == 'S':
                if merged is None:
                    merged = set()
                    for solid in part.result_of:
                        if part.kind(solid) == 'Solid':
                            for c in part.past['results'][part.result_of[solid]]['cells']:
                                try:
                                    merged.add(frozenset(part.cell_name(c)[3:]))
                                except Refused:
                                    pass
                count.add(f'name of a merged face is that of a cell of a solid: {frozenset(part.stored(s)[3:]) in merged}', who)
        if kind in PRISM and part.past and s in part.result_of:
            try:
                want = set(part.faces(s).values())
            except Refused:
                continue
            if part.value(s, 'Thin') or part.limit_types(s) != (0, 0):
                continue
            own = part.made_by(s)
            count.add(f'faces of a {kind} with two lengths, predicted set is the whole set: {own == want}', who)
            for right, what in ((own & want, 'predicted and there'), (want-own, 'predicted and not there'), (own-want, 'there and not predicted')):
                for _ in right:
                    count.add(f'single faces of a {kind} with two lengths: {what}', who)
        if kind == 'SketchSupport' and 'model' not in link and part.kind(link['links'].get('GenerElts')) == 'FeatureFSUR':
            face = link['links']['GenerElts']
            count.add(f'sketch on a face: identifier of the face below that of the support: {part.rows[face][0]["ident"] < o["ident"]}', who)
            count_geometry(who, part, s, face, count)
        if kind not in FACE+EDGE or 'model' in link:
            continue
        try:
            faces = part.faces_of(s)
        except Refused:
            count.add('selection whose name is not a text', who)
            continue
        support, scope = part.link(s, 'Support'), part.value(s, 'CurrentResolveScopeInfo')
        if scope is not None and part.past:
            if scope in part.past['results']:
                count.add(f'scope number is a result of the support: {part.past["results"][scope]["entity"] == part.solid(support)}', who)
                count.add(f'scope number is the newest result of the support: {scope == part.scope(support)}', who)
            else:
                count.add('scope number is not in the history', who)
        limits = [q for q in chain(part, s) for n in ('_Limits', '_BeginLimits', '_EndLimits') if part.link(q, n)]
        count.add(f'selection with limits: {bool(limits)}', who)
        words = [as_request(part, t) for t in faces]
        by = {USES[k, f] for k, f, _ in used[s] if (k, f) in USES}
        if None not in words:
            known = []
            for (feature, word), tree in zip(words, faces):
                try:
                    known.append(part.face(feature, word) == tree)
                except Refused:
                    known.append(None)
            word = 'not decided' if None in known and len(faces) and not decided(part, words) else all(known)
            count.add(f'name of a Pad or Pocket face in use, predicted: {word}', who)
        if len(faces) == 2 and None not in words and words[0][0] == words[1][0]:
            try:
                count.add(f'left and right of an edge of one Pad or Pocket, predicted: {part.sides(*faces) == tuple(faces)}', who)
            except Refused as why:
                count.add(f'left and right of an edge of one Pad or Pocket, not predicted: {why}', who)
        if len(by) != 1 or limits or not by <= set(table['uses']):
            count.add('chain not remade: '+('limits' if limits else 'use not in the table'), who)
            continue
        use, which = by.pop(), 'Pad or Pocket' if None not in words else 'other'
        if table['uses'][use]['edge' if kind in EDGE else 'face'] != kind:
            count.add('chain not remade: the kind this use rarely has', who)
            continue
        try:
            made = part.name(use, *(part.face(*w) if w else t for w, t in zip(words, faces)), inside=dress(part, s), table=table,
                             modern=bool(part.value(part.link(s, 'Label'), '_ManifoldType')), keep=True)
        except Refused as why:
            count.add(f'chain refused, {which}: {why}'.replace(str(words), ''), who)
            continue
        wrong = compare(part, ([link['owner']] if use == 'fillet edge' else [])+chain(part, s), made)
        if not wrong:
            count.add(f'exact chain, numbers beside the fields as in the table too: {beside(part, s, made, link["owner"] if use == "fillet edge" else None)}', who)
        hard = [w for w in wrong if not w.endswith((OLDER, ORDER))]
        count.add(f'chain remade, {which}: '+('differs' if hard else 'exact but for the order of fields or an older result' if wrong else 'exact'), who)
        for w in set(wrong):
            misses.add(f'{which}: {w}', who)


def decided(part, words):
    """Can the elements of the sketch be read at all."""
    return all(part.kind(f) in PRISM and listed(part.link(part.link(f, 'Profile'), 'ProfileList')) for f, _ in words)


def frame(v):
    cross = (v[1]*v[5]-v[2]*v[4], v[2]*v[3]-v[0]*v[5], v[0]*v[4]-v[1]*v[3])
    return v[:3], v[3:6], v[6:], cross


def count_geometry(who, part, support, face, count):
    """The plane of a sketch on a named face, against the sketch and the lengths of the feature that made it."""
    dot = lambda a, b: sum(x*y for x, y in zip(a, b))
    try:
        (tree,) = part.faces_of(face)
        request = as_request(part, tree)
        feature, word = request or (None, None)
        base = part.sketch_of(feature) if request else None
    except Refused:
        return
    if not request:
        return
    a, b = (part.value(s, 'DataBloc') for s in (part.link(base, 'AbsoluteAxis'), support))
    axis = part.link(feature, 'Direction')
    if not a or not b or len(a) != 9 or len(b) != 9 or None in a+b or part.kind(part.link(axis, 'Direction')) != 'Profile':
        return
    a, b = frame(a), frame(b)
    if word in ('start', 'end'):
        limit = part.link(feature, 'EndLimit' if word == 'end' else 'StartLimit')
        if part.limit_types(feature)[word == 'start'] != 0:
            return
        length = part.rows.get(part.link(limit, 'Length'), [{}])[0].get('value')
        far = dot([q-p for p, q in zip(a[2], b[2])], a[3])*(-1 if part.value(axis, 'Rev') else 1)*(1 if word == 'end' else -1)
        good = abs(far-length) < 1e-3 if length is not None else min(abs(far), abs(far-1)) < 1e-3
        count.add(f'sketch on the {word} face lies at that limit: {good}', who)
        return
    s = part.elements(base).get(int(word[5:]))
    v = part.value(s, 'DataBloc') if part.kind(s) == '2DLine' else None
    if not v or None in v:
        return
    ends = [(v[0]+t*v[2], v[1]+t*v[3]) for t in v[4:6]]
    off = [dot([a[2][i]+x*a[0][i]+y*a[1][i]-b[2][i] for i in range(3)], b[3]) for x, y in ends]
    count.add(f'sketch on a side face holds the line with that number: {max(map(abs, off)) < 1e-3}', who)


def _load(job):
    from tools import corpus187, profile98, rows187
    key, r = job
    try:
        doc, rows, bad = corpus187.rows(key)
        if bad:
            return None
        for o, _ in rows:
            exact(o, doc.data)
        raw = (corpus187.WORK/r['file']).read_bytes()
        past = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATMFBRP']
    except (rows187.Stop, struct.error, IndexError, KeyError, ValueError, OSError):
        return None
    try:
        past = history(past[0]) if len(past) == 1 else None
    except Refused:
        past = None
    return (r['design_number'], r['producer']), Part(rows, past)


def _learn(job):
    got = _load(job)
    return got and [(*got[0], keep(got[1]))]


def keep(part):
    """Only what `learn` looks at, so that it can be sent back."""
    used = consumers(part)
    want = {s for s, (o, _) in part.rows.items() if o['kind'] in FACE+EDGE+(WRAP, 'BrpRsur', 'BrpIRedge', 'ShortBrpLocation')}
    near = {part.rows[s][1]['owner'] for s in want} | {q for s in want for _, _, q in used[s]} | {part.link(s, 'Support') for s in want}
    near |= {t[0] for t in near if isinstance(t, tuple)}
    return Part([part.rows[s] for s in sorted(want | {n for n in near if isinstance(n, int) and n in part.rows})])


def kept(before, after, who, count):
    """Two saves that follow each other. CATIA does not give a serial again (H-183), so rows are met by serial."""
    top = max(before.rows)
    for s in before.rows:
        if before.kind(s) not in FACE+EDGE:
            continue
        user = before.rows[s][1]['owner']
        if before.kind(user) != after.kind(user):
            count.add(f'owner gone, selection gone: {after.kind(s) != before.kind(s)}', who)
        elif after.kind(s) != before.kind(s):
            count.add('owner kept, selection gone', who)
        else:
            try:
                same = before.faces_of(s) == after.faces_of(s)
            except Refused:
                continue
            count.add(f'owner kept, selection kept, same name: {same}', who)
    fresh = [s for s in after.rows if s > top and after.kind(s) in FACE+EDGE]
    for s in fresh:
        rows = chain(after, s)
        count.add(f'new selection: all its rows are new: {all(isinstance(q, int) and q > top for q in rows)}', who)


def _kept(job):
    a, b = _load(job[0]), _load(job[1])
    if not a or not b:
        return None
    count = Count()
    kept(a[1], b[1], a[0], count)
    return count, Count()


TABLE = None


def _survey(job):
    got = _load(job)
    if not got:
        return None
    count, misses = Count(), Count()
    survey(got[0], got[1], TABLE, count, misses)
    return count, misses


def gather(pool, work, jobs):
    total, misses, n = Count(), Count(), 0
    for got in pool.imap_unordered(work, jobs, 16):
        if got:
            n += 1
            for a, b in zip((total, misses), got):
                for k, (rows, designs, producers) in b.items():
                    e = a.setdefault(k, [0, set(), set()])
                    e[0] += rows
                    e[1] |= designs
                    e[2] |= producers
    return total.plain(), misses.plain(), n


HEAD = dict(hypothesis='H-190', status='candidate', catia_tested=False, releases='R19 to R34, mostly R21',
            counts='every list of three is rows, designs, producers',
            split='the table is learned from producers with an odd number, and tested on those with an even one. The rules in the '
                  'program were found by looking at all of them, so the split tests the table, not the idea',
            table='operand: identifier is that of the target, count the length of the list, counter a number that grows with '
                  'changes, usual the one seen in most designs')


def measure(processes=2, sample=1):
    """Learn from the producers with an odd number, test on those with an even one."""
    from multiprocessing import Pool
    from tools import corpus187
    global TABLE
    held = corpus187.parts({f'R{n}' for n in range(19, 35)})
    jobs = sorted(held.items())[::sample]
    with Pool(processes) as pool:
        lessons = [x for got in pool.imap_unordered(_learn, [j for j in jobs if j[1]['producer'] % 2], 16) if got for x in got]
    TABLE = learn(lessons)
    out = dict(HEAD, table=TABLE)
    for side, odd in (('derived on', 1), ('tested on', 0)):
        with Pool(processes) as pool:
            checks, misses, n = gather(pool, _survey, [j for j in jobs if j[1]['producer'] % 2 == odd])
        out[side] = dict(parts=n, checks=checks, what_differs=misses)
    pairs = [((a, held[a]), (b, held[b])) for a, b in corpus187.pairs(set(r['release'] for r in held.values()))][::sample]
    with Pool(processes) as pool:
        checks, _, n = gather(pool, _kept, pairs)
    out['two saves'] = dict(pairs=n, checks=checks)
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('faces')
    p.add_argument('part')
    p.add_argument('feature', nargs='?')
    p = sub.add_parser('name')
    p.add_argument('part')
    p.add_argument('use')
    p.add_argument('feature')
    p.add_argument('face', nargs='+')
    p.add_argument('--inside', help='the dress-up feature, where it is in the part')
    p = sub.add_parser('measure')
    p.add_argument('--sample', type=int, default=1)
    args = parser.parse_args(argv)
    if args.command == 'measure':
        print(json.dumps(measure(sample=args.sample), indent=1))
        return
    part = Part.read(args.part)
    plain = lambda v: v.decode('latin1') if isinstance(v, bytes) else v
    if args.command == 'faces':
        for s in [part.find(args.feature)] if args.feature else [s for s in part.rows if part.kind(s) in PRISM]:
            for what, tree in part.faces(s).items():
                label, makers = text(tree)
                print(s, part.kind(s), ':'.join(map(str, what)), label.decode(), makers)
        return
    feature = part.find(args.feature)
    made = part.name(args.use, *(part.face(feature, f) for f in args.face), inside=part.find(args.inside) if args.inside else 'the new feature')
    for i, row in enumerate(made):
        print(f'+{i}', row['kind'], *(f'{k}={row[k]}' for k in ('owner', 'position', 'flag', 'extra', 'identifier')))
        for f in row['fields']:
            print('     ', f['name'], *(f'{k}={plain(f[k])}' for k in ('type', 'marker', 'mode', 'operand', 'value', 'target') if f.get(k) is not None))


if __name__ == '__main__':
    main()
