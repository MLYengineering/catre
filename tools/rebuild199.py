"""H-199: read the feature tree of a part into the feature document of catre CAD, build the solid from that
document alone, and compare it with the geometry CATIA stored in the same file.

    python3 -m tools.rebuild199 read    PART            the document as JSON, or why it was refused
    python3 -m tools.rebuild199 compare PART            read, build, compare with the stored display mesh
    python3 -m tools.rebuild199 steps   PART            every feature against the solid stored behind it, no mesh
    python3 -m tools.rebuild199 decide  PART            each choice of the reader turned round, and which one fits
    python3 -m tools.rebuild199 sharp   PART            spoil the document on purpose and see what is noticed
    python3 -m tools.rebuild199 survey  FOLDER          last save of each public design, needs the local index
    python3 -m tools.rebuild199 rules                   the choices the survey decided, from the record

Parts that do not know each other. `Reader` needs the standard library and the rows of H-187. It never asks for
the solid of a feature. Where a feature refers to a plane, line or point that has no definition in the rows, it takes the stored
place of that element and says so under `given`. `Builder` needs OCP and reads the document only. It does what
docs/cad/js/kernel.js does, so a document without an entry under `beyond` opens in the program. `compare` holds the
solid beside the stored mesh, `Exact` beside the stored planes and cylinders, `Masses` beside volume, area, centroid and
corners of the exact solid. Where that one reads, it decides. What the reader does not cover it refuses with a reason.

Nothing here ran in CATIA. An equal solid says that our reading of the features explains the stored geometry.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import re
import struct

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h199.json'
SHORT = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}
MINUS = 0xffffffff
PRISM, TURN, DRESS = ('Pad', 'Pocket'), ('Shaft', 'Groove'), ('EdgeFillet', 'Chamfer')
PATTERN = ('RectPattern', 'CircPattern', 'Mirror', 'UserPattern')
MULTI, SWEEP = ('MultiPad', 'MultiPocket'), ('Rib', 'Slot')
JOINS = dict(Add='booladd', Remove='boolremove', Intersect='boolintersect', Assemble='booladd')
MOVES = dict(GSMTranslate='translate', GSMRotate='rotate', GSMSymmetry='symmetry', GSMScaling='scaling')
LATER = ('Shell', 'Split', 'Draft', 'Thickness')
COVERED = (*PRISM, 'Hole', *TURN, *PATTERN, *DRESS, *MULTI, *SWEEP, *JOINS, *MOVES, *LATER)
HOLLOW = ('Pocket', 'Hole', 'Groove', 'MultiPocket', 'Slot')                         # take away, also as the first in a body
BODIES = ('HybridBody', 'MechanicalTool')
LOUD = ('Solid', 'GSMScaling', 'GSMTranslate', 'GSMRotate', 'GSMSymmetry', 'GSMAffinity')     # no feature, and yet in the solid
FEATURES_BUILT = dict(Pad='pad', Pocket='pocket', Hole='hole', Shaft='shaft', Groove='groove', RectPattern='rectpattern',
                      CircPattern='circpattern', Mirror='mirror', EdgeFillet='fillet', Chamfer='chamfer', UserPattern='userpattern',
                      Rib='rib', Slot='slot', Shell='shell', Split='split', Draft='draft', Thickness='thickness', **JOINS, **MOVES)
PLANES = {'XY': ((0., 0., 0.), (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)),            # o, h, v, n as in geom.js
          'YZ': ((0., 0., 0.), (0., 1., 0.), (0., 0., 1.), (1., 0., 0.)),
          'ZX': ((0., 0., 0.), (-1., 0., 0.), (0., 0., 1.), (0., 1., 0.))}
AXES = {'X': (1., 0., 0.), 'Y': (0., 1., 0.), 'Z': (0., 0., 1.)}
DRESS_UP = ('fillet', 'chamfer')
MODES = {2: 'next', 3: 'last', 6: 'thru'}                                            # of a limit. 0 and 1 are a length
HOLES = {0: 'simple', 1: 'tapered', 2: 'counterbored', 3: 'countersunk', 4: 'counterdrilled'}


class Refused(ValueError):
    """The reader does not cover this. `why` is one of few words, `where` the kind it was met in."""
    def __init__(self, why, where=''):
        super().__init__(f'{where}: {why}' if where else why)
        self.why, self.where = why, where


def demand(ok, why, where=''):
    if not ok:
        raise Refused(why, where)


# ---------------------------------------------------------------- vectors, as in geom.js

def add(a, b): return tuple(x+y for x, y in zip(a, b))
def sub(a, b): return tuple(x-y for x, y in zip(a, b))
def mul(a, k): return tuple(x*k for x in a)
def dot(a, b): return sum(x*y for x, y in zip(a, b))
def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def size(a): return math.sqrt(dot(a, a))
def unit(a): return mul(a, 1/(size(a) or 1))
def near(a, b, e=1e-9): return all(abs(x-y) <= e for x, y in zip(a, b))
def clean(x): return 0. if abs(x) < 1e-12 else x


def frame_for(point, normal):
    """frameFor of geom.js."""
    n = tuple(clean(x) for x in unit(normal))
    if abs(n[2]) > 0.9999:
        h = (1., 0., 0.)
        v = cross(n, h)
    else:
        v = unit(sub((0., 0., 1.), mul(n, n[2])))
        h = cross(v, n)
    return mul(n, dot(point, n)), unit(h), unit(v), n


def turned(w, k, a):
    return add(add(mul(w, math.cos(a)), mul(cross(k, w), math.sin(a))), mul(k, dot(k, w)*(1-math.cos(a))))


def to3(f, x, y, z=0.):
    return add(add(add(f[0], mul(f[1], x)), mul(f[2], y)), mul(f[3], z))


def to2(f, p):
    d = sub(p, f[0])
    return dot(d, f[1]), dot(d, f[2])


# ---------------------------------------------------------------- the reader

EARLY = re.compile(rb'\x81\x81\x81\x81[\x85-\xd0]([\x81-\xd0])\x81\x81\x81(.*?)\x81\x20\xdd\x00\x81', re.S)


def early(obj, links):
    """(owner, maker, key, children) of a BrpLocation, the name of a face as parts first written long ago keep it, or None.

    The object holds the key as text, each letter 0x81 above its code and its length in front. The links hold the owner,
    the maker and the names this one is made of. A ShortBrpLocation says the same in one text and one list."""
    m = EARLY.search(obj)
    if m and m[1][0]-0x81 == len(m[2]):
        key = bytes(b-0x81 for b in m[2]).decode('latin1')
    elif b'\x81'*6+b'\x20\xdd\x00\x81' in obj:
        key = None
    else:
        return None

    def number(at):
        b = links[at]
        if 0x81 <= b <= 0xd0:
            return b-0x81, at+1
        if 0xd1 <= b <= 0xe0:
            return (b-0xd1)*256+links[at+1], at+2
        raise ValueError
    try:
        at = links.index(0x10, 5)+1
        at += links[at] == 0xfe
        owner, at = number(at)
        if links[at] != 0x82:
            return None
        for wide in ((a, b) for a in (1, 5, 2) for b in (1, 5, 2)):         # two words name the list and the kind
            try:
                q = at+1+sum(wide)
                if links[q] != 0x82:
                    continue
                maker, q = number(q+1)
                count, q = links[q]-0x81, q+1
                kids = []
                for _ in range(count):
                    k, q = number(q)
                    kids.append(k)
                if count >= 0 and links[q:] == b'\x06':
                    return owner, maker, key, kids
            except (ValueError, IndexError):
                pass
    except (ValueError, IndexError):
        pass
    return None


def old_names(rows, data, names190):
    """Rows of kind ShortBrpLocation in place of the BrpLocation rows of an older release."""
    found = {}
    for o, link in rows:
        if o.get('opaque') and o['kind'] in ('BrpLocation', ''):
            got = early(data[slice(*o['frames'][0])], data[slice(*link['frames'][0])])
            if got:
                found[o['serial']] = got

    def tree(s, deep=0):
        demand(s in found and deep < 30, 'old name of a face', 'rows')
        _, maker, key, kids = found[s]
        return ('E', maker, key, *(tree(k, deep+1) for k in kids))
    out = []
    for s, (owner, *_) in found.items():
        try:
            label, makers = names190.text(tree(s))
        except Refused:
            continue
        label = label.encode() if isinstance(label, str) else label
        out.append((dict(serial=s, kind='ShortBrpLocation', role='BrpLocation', fields=[dict(name='_Label', value=label)]),
                    dict(owner=owner, links={'_SpecList': list(makers)})))
    return out


def load(raw):
    """The rows of a part with the one byte numbers in place, and its history (names190.Part)."""
    from tools import names190, profile98, rows187
    if not isinstance(raw, (bytes, bytearray)):
        raw = Path(raw).read_bytes()
    streams = defaultdict(list)
    for e in profile98.catalog(raw)[0]:
        streams[e['type']].append(e['payload'])
    demand(len(streams['CATPrtCont']) == 1, 'not one specification')
    doc = rows187.Spec(streams['CATPrtCont'][0])
    demand(not doc.early, 'before R19')
    rows, unread = [], 0
    for i in range(len(doc.spans)):
        try:
            rows.append(doc.row(i)[:2])
        except (rows187.Stop, struct.error, IndexError, KeyError, ValueError):
            unread += 1
    for o, _ in rows:
        names190.exact(o, doc.data)
        if o.get('value') is None and 'value_at' in o:
            o['value'] = SHORT.get(doc.data[o['value_at']])
    past = None
    if len(streams['CATMFBRP']) == 1:
        try:
            past = names190.history(streams['CATMFBRP'][0])
        except (ValueError, struct.error, IndexError):
            pass
    part = names190.Part([r for r in rows if not r[0].get('opaque')]+old_names(rows, doc.data, names190), past)
    part.unread = unread
    part.exact = lambda: Exact(raw, part)
    return part


def many(x):
    return x if isinstance(x, list) else [] if x is None else [x]


class Reader:
    """One part -> one document. `beyond` lists what the document says that kernel.js cannot build.
    `choice` overrides a rule by name, for the survey that tests the rules."""
    def __init__(self, part, choice=None):
        self.p, self.choice = part, dict(choice or {})
        self.features, self.beyond, self.seen, self.used = [], [], {}, []
        self.frames, self.planes, self.sketches, self.outlines, self.from3d = {}, {}, {}, {}, {}
        self.data, self.store, self.taken_over, self.defined = {}, None, [], set()
        found = [s for s in part.rows if part.kind(s) == 'MechanicalPart']
        demand(len(found) == 1, 'not one part')
        self.root = found[0]
        self.body = part.link(self.root, 'MainTool')
        demand(part.kind(self.body) in BODIES, 'no main body')
        base = many(part.link(self.root, '_ReferencePlanes'))
        demand(len(base) == 3, 'not three reference planes')
        self.base = set(base)
        for s, name in zip(base, ('XY', 'YZ', 'ZX')):
            self.planes[s] = name
            self.frames[name] = PLANES[name]

    # small readers

    def kind(self, s): return self.p.kind(s)
    def link(self, s, name):
        x = self.p.link(s, name)
        return x[0] if isinstance(x, tuple) else x

    def links(self, s, name): return [x[0] if isinstance(x, tuple) else x for x in many(self.p.link(s, name))]
    def number(self, s): return self.p.rows[s][0].get('value') if s in self.p.rows else None
    def held(self, s, name): return self.number(self.link(s, name))

    def real(self, s, name, where):
        x = self.held(s, name)
        demand(isinstance(x, (int, float)), f'{name} holds no number', where)
        return float(x)

    def on(self, s):
        """Switched on. Without NewActivity an own Boolean says it: 1 is off and 2 is on, 0 was never touched and is on."""
        a = self.p.value(s, 'NewActivity')
        return bool(a) if a is not None else self.held(s, 'Activity') != 1

    def rule(self, f, name, default):
        """A choice the survey tests, for feature f. Every use is noted, so a fit can be counted by rule."""
        value = self.choice.get((f, name), default)
        self.used.append((f, name, value))
        return value

    # planes and axes, written with the features the program has

    def _put(self, fid, frame, **fields):
        self.features.append(dict(id=fid, type='plane', name=fid, **fields))
        self.frames[fid] = frame
        return fid

    def plane_at(self, n, d, tag):
        """A plane of the document with normal n at distance d from the origin: a reference plane, or up to three
        plane features."""
        n = tuple(clean(x) for x in unit(n))
        base = next((k for k, f in PLANES.items() if near(n, f[3], 1e-9)), None)
        if base is None:
            key = f'n{tag}'
            turn = math.atan2(n[1], n[0]) if size(n[:2]) > 1e-12 else 0.
            tilt = math.atan2(size(n[:2]), n[2])
            m = (-math.sin(turn), math.cos(turn), 0.)
            axis = 'Y' if near(m, AXES['Y'], 1e-12) else None
            if axis is None:
                k = frame_for((0, 0, 0), m)
                axis = self._put(key+'a', k, mode='angle', ref='ZX', axis='Z', angle=math.degrees(turn))
            base = self._put(key+'b', frame_for((0, 0, 0), turned((0., 0., 1.), m, tilt)),
                             mode='angle', ref='XY', axis=axis, angle=math.degrees(tilt))
        if abs(d) < 1e-9:
            return base
        o, h, v, q = self.frames[base]
        return self._put(f'n{tag}c', (add(o, mul(q, d)), h, v, q), mode='offset', ref=base, offset=d)

    def given(self, s, where, why=None):
        """What an element without a definition is: a plane, line or face taken over from another part, or one cut loose from
        what made it. Its rows say nothing, so this is read from the stored geometry of that element alone. The same for a
        definition the reader does not compute. It is an input
        of the features, never their solid. ('plane', normal, distance), ('axis', point, direction) or ('point', point).
        `defined` keeps those whose rows do have a definition."""
        if s not in self.data:
            self.data[s] = None
            try:
                self.store = self.store or self.p.exact()
                self.data[s] = self.store.datum(s)
            except (Refused, AttributeError, TypeError):
                pass
        demand(self.data[s], why or f'{self.kind(s)} without a definition', where)
        self.taken_over.append(s)
        if self.kind(s) in ('GSMPlane', 'GSMLine', 'GSMPoint') and self.kind(self.link(s, 'TypeObject')) not in (None, '', 'GSMInternal'):
            self.defined.add(s)
        return self.data[s]

    def plane_of(self, s, where):
        """(normal, distance) of a plane feature, from its definition."""
        if s in self.planes:
            f = self.frames[self.planes[s]]
            return f[3], dot(f[0], f[3])
        if self.kind(s) == 'GSMBiDim':
            got = self.given(s, where)
            demand(got[0] == 'plane', 'plane is a round face of another part', where)
            return got[1:]
        demand(self.kind(s) == 'GSMPlane', f'plane is a {self.kind(s)}', where)
        how = self.link(s, 'TypeObject')
        kind = self.kind(how)
        if kind == 'GSMPlaneOffsetPt':
            n, _ = self.plane_of(self.link(how, 'RefPlane'), where)
            return n, dot(n, self.point_of(self.link(how, 'RefPoint'), where))
        if kind == 'GSMPlaneOffset':
            base = self.link(how, 'RefPlane')
            n, d = self.plane_of(base, where)
            step = self.real(how, 'Distance', where)*(-1 if self.p.value(how, 'Orientation') == 1 else 1)
            return n, d+step
        # a sketch that stands on the plane says where it is
        for q in self.p.rows:
            if self.kind(q) == 'SketchSupport' and self.link(q, 'GenerElts') == s:
                b = self.p.value(q, 'DataBloc')
                if b and len(b) == 9 and None not in b:
                    n = unit(cross(b[:3], b[3:6]))
                    return n, dot(n, b[6:9])
        got = self.given(s, where, f'plane defined by {kind}')
        demand(got[0] == 'plane', 'plane without a definition', where)
        return got[1:]

    def point_of(self, s, where):
        kind = self.kind(s)
        if kind == 'FeatureFVERTEX':
            label = self.link(s, 'Label')
            demand(self.kind(label) == 'BrpVertex' and len(self.links(label, '_Supports')) == 3, 'corner of more or less than three faces', where)
            return self.meeting([self.p.stored(self.link(q, '_Support')) for q in self.links(label, '_Supports')], where)
        demand(kind == 'GSMPoint', f'point is a {kind}', where)
        how = self.link(s, 'TypeObject')
        if self.kind(how) != 'GSMPointCoord' or self.link(how, 'RefPoint') or self.link(how, 'RefAxis'):
            got = self.given(s, where, f'point defined by {self.kind(how)}')
            demand(got[0] == 'point', 'point without a definition', where)
            return got[1]
        v = [self.number(x) for x in self.links(how, 'Values')]
        demand(len(v) == 3 and None not in v, 'point without numbers', where)
        return tuple(map(float, v))

    def line_of(self, s, where):
        """(point, direction) of something straight, and a word for how its sense is known."""
        kind = self.kind(s)
        if kind == 'GSMAxisExplicit':
            k = self.p.value(s, 'AxisReferenceNumber')
            demand(k in (1, 2, 3), 'axis without its number', where)
            return (0., 0., 0.), AXES['XYZ'[k-1]], 'axis'
        if kind == 'GSMLine':
            how = self.link(s, 'TypeObject')
            if self.kind(how) == 'GSMLinePtPt':
                a, b = (self.point_of(self.link(how, n), where) for n in ('FirstPoint', 'SecondPoint'))
                return a, unit(sub(b, a)), 'line'
            if self.kind(how) in ('GSMInternal', None):
                got = self.given(s, where)
                demand(got[0] == 'axis', 'line without a definition', where)
                return got[1], got[2], 'line'
            if self.kind(how) == 'GSMLineNormal':
                over = self.link(how, 'RefSkin')
                turn = -1 if self.p.value(how, 'Orientation') == 1 else 1
                if over in self.planes or self.kind(over) == 'GSMPlane':
                    n = self.plane_of(over, where)[0]
                else:
                    n = self.flat(self.p.faces_of(over)[0], where)[0]
                return self.point_of(self.link(how, 'RefPoint'), where), mul(n, turn), 'line'
            got = self.given(s, where, f'line defined by {self.kind(how)}')
            demand(got[0] == 'axis', 'line without a definition', where)
            return got[1], got[2], 'line'
        if kind == 'FeatureAXIS':
            over = self.link(s, 'Support')
            return (*self.round_axis(self.p.faces_of(over)[0], where), 'round face')
        if kind in ('FeatureFEDGE', 'FeatureREDGE', 'FeatureRWIREDGE') and self.kind(self.link(s, 'Label')) == 'BrpIRedge':
            d, faces, word = self.edge_line(s, where)
            (n, p), (m, q) = (self.flat(t, where) for t in faces)
            p, q = p(), q()
            c = dot(n, m)
            a, b = (dot(n, p)-c*dot(m, q))/(1-c*c), (dot(m, q)-c*dot(n, p))/(1-c*c)
            return add(mul(n, a), mul(m, b)), d, word
        if kind in ('2DAxis_HDirection', '2DAxis_VDirection'):
            f = self.native_frame(self.link(s, 'PlanarSupport'), where)
            return f[0], f[1 if kind == '2DAxis_HDirection' else 2], 'sketch axis'
        raise Refused(f'direction is a {kind}', where)

    def native_frame(self, support, where):
        b = self.p.value(support, 'DataBloc')
        demand(b and len(b) == 9 and None not in b, 'sketch without its plane', where)
        h, v = unit(b[:3]), unit(b[3:6])
        if abs(dot(h, v)) >= 1e-6:                          # written by one producer's imports. What is right is a choice
            demand(abs(dot(h, v)) < .5, 'sketch axes not square', where)
            if self.rule(support, 'skew sketch axes', 'H holds') == 'H holds':
                v = unit(sub(v, mul(h, dot(h, v))))
            else:
                h = unit(sub(h, mul(v, dot(h, v))))
        return tuple(map(float, b[6:9])), h, v, cross(h, v)

    # names of faces, for the document

    def face_name(self, tree, where):
        """The name kernel.js gives the face a stored name stands for."""
        if tree[0] == 'S':
            return self.face_name(tree[3], where)
        _, maker, key, *kids = tree
        kind = self.kind(maker)
        owner = self.p.rows[maker][1]['owner'] if maker in self.p.rows else None
        if kind == 'Solid':
            maker, kind = owner, self.kind(owner)
        if kind == 'MechanicalShapeFeature':
            maker, kind = owner, self.kind(owner)
        fid, copy = f'f{maker}', ''
        if self.kind(owner) == 'GenerativeTool':            # a Mirror keeps a copy of each listed feature
            mirror = self.p.rows[owner][1]['owner']
            demand(self.kind(mirror) == 'Mirror', 'face of a copy in a pattern', where)
            copies = [x for x in self.links(owner, '_FtrList') if self.kind(x) != 'PRTSketch']
            seeds = [x for x in self.links(mirror, 'ListSpec') if self.kind(x) != 'PRTSketch']
            demand(len(copies) == len(seeds) and maker in copies and self.kind(seeds[copies.index(maker)]) == kind,
                   'copy without its original', where)
            fid, copy = f'f{seeds[copies.index(maker)]}', f'@f{mirror}.1'
        if kind in MULTI:
            return self.multi_face(maker, key, kids, where)
        if kind in PRISM and key in ('1', '2'):
            return f'{fid}:{"start" if key == "1" else "end"}{copy}'
        if kind in (*PRISM, *TURN) and len(kids) == 1 and self.kind(kids[0][1]) == 'PRTSketch' and kids[0][2]:
            return f'{fid}:side:e{kids[0][2]}{copy}'
        if kind in TURN and key in ('1', '2'):
            return f'{fid}:{"start" if key == "1" else "end"}'
        if kind in DRESS and key is None and len(kids) > 1:
            return f'{fid}:({"|".join(sorted(self.face_name(k, where) for k in kids))})'
        if kind in ('RectPattern', 'CircPattern') and key and len(kids) == 1:
            i, j = (int(x) for x in key.split('-')) if key.count('-') == 1 else (None, None)
            demand(i is not None, 'copy of a copy', where)
            n = i+j*int(self.held(maker, 'Nb1')) if kind == 'RectPattern' else j
            return f'{self.face_name(kids[0], where)}@{fid}.{n}'
        if kind == 'Hole' and len(kids) == 1 and kids[0][2] and self.p.owned.get(kids[0][1]):
            return f'{fid}:{self.hole_face(maker, kids[0], where)}:1'
        if kind == 'Mirror' and len(kids) == 1 and key is None:
            return f'{self.face_name(kids[0], where)}@{fid}.1'
        if len(kids) == 1 and key is None:
            return self.face_name(kids[0], where)
        raise Refused(f'face of a {kind} with key {key} and {len(kids)} sources', where)

    def multi_face(self, f, key, kids, where):
        """A face of a MultiPad. Key 0 is a wall, named by an element of the sketch. 1 and 2 are the start and the end of
        the outlines whose results are listed. A wall two outlines share is named without an outline, which only the builder here takes."""
        domains = self.links(f, 'DomainList')
        if key == '0' and len(kids) == 1 and self.kind(kids[0][1]) == 'PRTSketch':
            found = [n for n, d in enumerate(domains, 1) if kids[0][2] in self.picks(d, where)[1]]
            if len(found) != 1:
                self.beyond.append('wall of several outlines')
            return f'f{f}_{found[0]}:side:e{kids[0][2]}' if len(found) == 1 else f'f{f}:side:e{kids[0][2]}'
        if key in ('1', '2') and kids:
            found = [n for n, d in enumerate(domains, 1) if self.link(d, 'Result') == kids[0][1]]
            demand(found, 'end of an outline that is not there', where)
            return f'f{f}_{found[0]}:{"start" if key == "1" else "end"}'
        raise Refused(f'face of a {self.kind(f)} with key {key} and {len(kids)} sources', where)

    def hole_face(self, f, tree, where):
        """Which face of a hole comes from an element of its section, drawn as depth and radius."""
        for e in self.p.owned[tree[1]]:
            d = self.p.value(e, 'DataBloc')
            if self.kind(e) == '2DLine' and (self.p.value(e, 'ReportName') or [None])[-1] == int(tree[2]) and d and None not in d:
                if abs(d[3]) < 1e-9:
                    return 'wall' if abs(abs(d[1])-self.real(f, 'Diameter', where)/2) < 1e-6 else 'head'
                return 'sink' if abs(d[2]) > 1e-9 else 'seat'
        raise Refused('face of a hole without its section', where)

    def faces_named(self, s, where):
        """Names of the faces a selection stands for: one face, or the two beside an edge."""
        if self.kind(s) == 'FeatureIntersectionEdge':
            s = self.link(s, 'AreteInit')
        return [self.face_name(t, where) for t in self.p.faces_of(s)]

    # sketches

    def sketch(self, s, where, hole=False, places=False):
        """Add the sketch, return its id. Elements keep their report number in their id, e17."""
        key = f's{s}'
        if key in self.sketches:
            return key
        p = self.p
        frame = self.native_frame(self.link(s, 'AbsoluteAxis'), where)
        support = self.plane_at(frame[3], dot(frame[0], frame[3]), s)
        home = self.frames[support]
        move = lambda x, y: to2(home, to3(frame, x, y))
        entities, points, inner, taken3d = [], [], set(), set()

        def point(xy, **more):
            q = move(*xy)
            for old in points:
                if not more and math.hypot(old['x']-q[0], old['y']-q[1]) < CLOSED:
                    return old['id']
            points.append(dict(id=f'p{len(points)+1}', type='point', x=q[0], y=q[1], **more))
            return points[-1]['id']

        def take(e):
            kind = self.kind(e)
            flags = p.value(e, 'MngFlgs')
            out = bool(flags and flags[0] & 3)
            if kind.endswith('GeometrySet'):                # the flag of the set says nothing about the pieces in it
                for x in sorted(p.owned.get(e, ())):
                    take(x)
                return
            sort = {'2DLine': 2, '2DCircle': 20}.get(kind, p.value(e, 'DataType') if 'mported' in kind else None)
            if kind in ('2DPoint', '2DCstPoint') or kind in IGNORED or kind.startswith('Feature'):
                return
            d = p.value(e, 'DataBloc')
            if sort in (1,):
                return
            if kind == '2DSplineCurve' and not out and not hole:
                from tools import sketch197
                pts = [p.value(q, 'DataBloc') for q in self.links(e, '_FtrList') if self.kind(q) == '2DCstPoint']
                demand(len(pts) > 1 and all(q and len(q) == 2 and None not in q for q in pts), 'spline without its points', where)
                try:
                    flat = [[move(*q) for q in piece] for piece in sketch197.beziers([tuple(q) for q in pts])]
                except ValueError:
                    raise Refused('spline that is not solved', where) from None
                report = p.value(e, 'ReportName')
                entities.append(dict(id=f'e{report[-1]}' if report else f'x{e}', type='spline', pts=[point(q) for q in pts], bezier=flat))
                self.beyond.append('spline as CATIA draws it')
                return
            if sort == 24 and not out and not hole and not places and 'Projected' in (self.kind(p.rows[e][1]['owner']) or ''):
                # the outline of a whole face in one piece. The rows give its length only, so the builder takes it from the face
                d = p.value(e, 'DataBloc')
                over = self.link(p.rows[e][1]['owner'], 'ImportedGeometry')
                demand(d and len(d) == 3 and None not in d and self.kind(over) in ('FeatureRSUR', 'FeatureFSUR'), 'outline of something else than a face', where)
                entities.append(dict(id=f'x{e}', type='outline', face=dict(k='face', f=self.faces_named(over, where)[0]), length=abs(d[1]-d[0])))
                self.beyond.append('projected outline of a face')
                return
            if sort not in (2, 20):
                demand(out or hole or places, f'sketch holds a {kind}'+(f' of sort {sort}' if sort else ''), where)
                return
            if out and not (d and None not in d):
                return
            demand(d and len(d) == 7 and None not in d, 'sketch element without numbers', where)
            report = p.value(e, 'ReportName')
            name = f'e{report[-1]}' if report and not out else f'x{e}'
            row = dict(id=name)
            if out:
                row['construction'] = True
            if sort == 2:
                a, b = ((d[0]+t*d[2], d[1]+t*d[3]) for t in d[4:6])
                if math.dist(a, b) < 1e-9 or max(map(abs, d[4:6])) > 1e6:
                    return
                row.update(type='line', p1=point(a), p2=point(b))
                if e == p.link(s, 'CurrentCenterLine'):
                    row['axis'] = True
            else:
                x, y, turn, r, a, b, way = d
                if way < 0:                                 # drawn with the clock: the arc of the program runs the other way
                    a, b = b, a
                demand(r > 0, 'circle without a radius', where)
                if min(abs(b-a), abs(abs(b-a)-2*math.pi)) < 1e-9:         # from and to the same angle: the whole circle
                    row.update(type='circle', c=point((x, y)), r=r)
                else:
                    if b < a:
                        b += 2*math.pi
                    ends = [(x+r*math.cos(turn+t), y+r*math.sin(turn+t)) for t in (a, b)]
                    row.update(type='arc', c=point((x, y)), p1=point(ends[0]), p2=point(ends[1]))
            if 'mported' in kind:
                taken3d.add(row['id'])
            entities.append(row)

        for e in sorted(p.owned.get(s, ())):
            take(e)
        for q in p.owned.get(s, ()):
            for n in ('StartPoint', 'EndPoint', 'Center'):
                inner.update(self.links(q, n))
        if hole:
            bits = lambda q: (p.value(q, 'MngFlgs') or b'\0')[0]
            free = [q for q in sorted(p.owned.get(s, ())) if self.kind(q) == '2DPoint' and bits(q) & 0x80]
            if not free:                                    # the point a hole is drilled at carries bit 0x80
                free = [q for q in sorted(p.owned.get(s, ())) if self.kind(q) == '2DPoint' and q not in inner and not bits(q) & 3]
            demand(len(free) == 1, f'{"no" if not free else "several"} free points in the sketch of a hole', where)
            xy = p.value(free[0], 'DataBloc')
            demand(xy and len(xy) == 2 and None not in xy, 'point without numbers', where)
            for e in entities:
                e['construction'] = True
            point(xy, hole=True)
        ids = Counter(e['id'] for e in entities)
        for e in entities:
            if ids[e['id']] > 1:
                e['id'] += '_'+str(entities.index(e))
        self.features.append(dict(id=key, type='sketch', name=key, support=support, entities=points+entities, constraints=[]))
        self.sketches[key], self.from3d[key] = self.features[-1], taken3d
        self.seen[s] = frame
        return key

    def profile(self, f, where):
        found = self.links(self.link(f, 'Profile'), 'ProfileList')
        demand(len(found) == 1, 'profile of several elements', where)
        demand(self.kind(found[0]) == 'PRTSketch', f'profile is a {self.kind(found[0])}', where)
        return found[0]

    # features

    def limit(self, f, name, where, first=None):
        """A limit record of a Pad, Pocket or Hole -> the limit of the document."""
        row = self.link(f, name)
        kind = self.held(row, 'Type')
        demand(isinstance(kind, int), 'limit without a type', where)
        if kind in (0, 1):
            return dict(mode='dim', value=self.real(row, 'Length', where))
        off = self.held(row, 'OffsetFromSurface')
        if kind in MODES:
            mode = self.rule(f, f'{self.kind(f)} {name} type {kind}', MODES[kind])
            demand(not off, f'offset on a limit of type {kind}', where)
            if mode != 'last':
                self.beyond.append(f'limit {mode}')
            out = dict(mode=mode)
            if name == ('StartLimit' if self.kind(f) == 'Hole' else 'EndLimit') and where in ('Pocket', 'Hole', 'MultiPocket'):
                # Seen in the stored solids: where nothing lies ahead CATIA cut the other way, against Rev. Only the solid so far
                # says whether that is so, so the document allows it and the builder keeps a list of where it happened
                if self.rule(f, f'{where} limit type {kind} turns round where nothing lies ahead', True):
                    out['turns'] = True
            return out
        if kind == 4:
            return dict(mode='plane', ref=self.plane_ref(self.link(row, 'Init'), where), value=float(off or 0))
        raise Refused(f'limit type {kind}', where)

    def plane_ref(self, s, where):
        """A plane for a limit or a mirror, as the document names it."""
        if s in self.planes:
            return self.planes[s]
        if self.kind(s) in ('GSMPlane', 'GSMBiDim'):
            n, d = self.plane_of(s, where)
            self.planes[s] = self.plane_at(n, d, s)
            return self.planes[s]
        if self.kind(s) in ('FeatureFSUR', 'FeatureRSUR'):
            tree = self.p.faces_of(s)[0]
            if self.kind(tree[1]) == 'GSMBiDim':
                return self.plane_ref(tree[1], where)
            if self.kind(tree[1]) == 'AxisSystem':
                o, axes = self.axis_system(tree[1], where)
                n = axes[{'1': 2, '2': 0, '3': 1}[tree[2]]]     # its planes are 1 XY, 2 YZ, 3 ZX
                return self.plane_at(n, dot(n, o), s)
            return dict(k='face', f=self.faces_named(s, where)[0])
        raise Refused(f'plane is a {self.kind(s)}', where)

    def axis_system(self, s, where):
        v = [self.number(x) for x in self.links(s, '_Coord')]
        demand(len(v) == 12 and None not in v, 'axis system without numbers', where)
        return tuple(v[:3]), [unit(v[i:i+3]) for i in (3, 6, 9)]

    def along(self, f, where):
        """Rev of the direction of a Pad, Pocket, MultiPad or MultiPocket that runs along the normal of its sketch."""
        along = self.link(f, 'Direction')
        over = self.link(along, 'Direction')
        rev = self.p.value(along, 'Rev')
        demand(over is None or over == self.link(f, 'Profile'), 'direction is not the normal of the sketch', where)
        demand(rev in (0, 1), 'direction without its side', where)
        return rev

    def ends(self, f, where, reverse):
        """The two limits and the side."""
        out = dict(limit1=self.limit(f, 'EndLimit', where), limit2=self.limit(f, 'StartLimit', where), reverse=reverse)
        lengths = [out[k] for k in ('limit1', 'limit2')]
        if all(q['mode'] == 'dim' for q in lengths) and sum(q['value'] for q in lengths) < 0:
            out['reverse'] = not out['reverse']             # a length below zero puts the end behind the start
            for q in lengths:
                q['value'] = -q['value']
        return out

    def prism(self, f):
        where, kind = self.kind(f), self.kind(f)
        thin = self.p.value(f, 'Thin') == 1
        sk = self.profile(f, where)
        rev = self.along(f, where)
        out = dict(sketch=self.sketch(sk, where), **self.ends(f, where, self.rule(f, f'{kind} Rev {rev}', (rev == 1) == (kind == 'Pad'))))
        if thin:
            demand(not self.p.value(f, 'MergeThin') and not self.p.value(f, 'Outer'), 'thin wall with an option', where)
            demand(not self.loose(out['sketch']), 'thin wall of an open profile', where)
            one, two = (self.real(f, n, where) for n in ('ThickThin1', 'ThickThin2'))
            if self.p.value(f, 'Sym') == 1:
                one = two = one/2
            out['thin'] = [one, two] if self.rule(f, 'thin wall, first thickness inside', True) else [two, one]
            self.beyond.append('thin wall')
        self.shut(out['sketch'], where)
        if self.held(self.link(f, 'SymRel'), 'active') == 2:
            out['symmetric'] = True
        if self.p.value(f, 'Outer') == 1:                   # "Reverse side": what lies outside the profile goes
            demand(kind == 'Pocket', 'outer side', where)
            out['outer'] = True
            self.beyond.append('outer side of a profile')
        return out

    def picks(self, domain, where):
        """(sketch, report numbers) of the outline a domain of a MultiPad names: the element picked and all it grew to."""
        found = self.links(self.link(domain, 'Profile'), 'ProfileList')
        out = []
        for w in found:
            demand(self.kind(w) == 'FeatureWIREREDGE', f'domain is a {self.kind(w)}', where)
            for b in [self.link(w, 'Label'), *self.links(self.link(w, 'SuperBRep'), 'Inits')]:
                tree = self.p.stored(self.link(b, '_Support'))
                demand(self.kind(tree[1]) == 'PRTSketch' and tree[2], 'domain is not of a sketch', where)
                out.append((tree[1], tree[2]))
        demand(out and len({s for s, _ in out}) == 1, 'domain of several sketches', where)
        return out[0][0], [n for _, n in out]

    def multi(self, f):
        """One Pad or Pocket for each outline. The region of an outline is what it holds less the outlines next inside."""
        where = self.kind(f)
        kind = 'Pad' if where == 'MultiPad' else 'Pocket'
        rev = self.along(f, where)
        for n, d in enumerate(self.links(f, 'DomainList'), 1):
            sk, picked = self.picks(d, where)
            fields = self.ends(d, where, self.rule(f, f'{where} Rev {rev}', (rev == 1) == (kind == 'Pad')))
            if all(fields[k] == dict(mode='dim', value=0.) for k in ('limit1', 'limit2')):
                continue                                    # an outline left at zero is not used
            self.add(f'f{f}_{n}', kind.lower(), f, dict(sketch=self.region(self.sketch(sk, where), picked, f'{f}_{n}', where), **fields))

    def region(self, key, picked, tag, where):
        """A copy of a sketch in which only one outline and those next inside take part."""
        sk = json.loads(json.dumps(self.sketches[key]))
        sk['id'] = sk['name'] = f's{tag}'
        take = {f'e{n}' for n in picked}
        part = lambda ids: dict(sk, entities=[e for e in sk['entities'] if e['type'] == 'point' or e['id'] in ids])
        free = {e['id'] for e in sk['entities'] if e['type'] != 'point' and not e.get('construction') and not e.get('axis')}
        if not take <= free:                                # named after an element that is gone. The outline is that of the one picked
            demand(f'e{picked[0]}' in free, 'outline that is not in the sketch', where)
            take = next(({c[3] for c in r[1]} for r in self.closed_rest(part, sk, free) if f'e{picked[0]}' in {c[3] for c in r[1]}), None)
            demand(take, 'outline that is not in the sketch', where)
        try:
            outer = nested(part(take))
        except Failed as why:
            raise Refused(f'outlines: {why}', where) from None
        demand(outer and all(r[3] == [0] for r in outer[1:]), 'domain is not one outline', where)
        if len(outer) == 1:                                 # the outlines inside may be named as well. If not, they count all the same
            size_, _, poly, _ = outer[0]
            within = [r for r in self.closed_rest(part, sk, free-take) if r[0] < size_ and inside(r[2][0], poly)]
            for r in within:
                if not any(q is not r and q[0] > r[0] and inside(r[2][0], q[2]) for q in within):
                    take |= {c[3] for c in r[1]}
        for e in sk['entities']:
            if e['id'] in free-take:
                e['construction'] = True
        self.features.append(sk)
        self.sketches[sk['id']] = sk
        return sk['id']

    def closed_rest(self, part, sk, ids):
        """Closed outlines among other elements of a sketch. What borders on a neighbour is none of its own."""
        group = {e['id']: {e['id']} for e in sk['entities'] if e['id'] in ids}
        ends = defaultdict(list)
        for e in sk['entities']:
            if e['id'] in ids and e['type'] != 'circle':
                for q in ((e['pts'][0], e['pts'][-1]) if e['type'] == 'spline' else (e['p1'], e['p2'])):
                    ends[q].append(e['id'])
        for same in ends.values():
            for x in same[1:]:
                if group[x] is not group[same[0]]:
                    group[same[0]] |= group[x]
                    for y in list(group[x]):
                        group[y] = group[same[0]]
        out = []
        for found in {id(g): g for g in group.values()}.values():
            try:
                out += nested(part(found))
            except Failed:
                pass
        return out

    def rib(self, f):
        where = self.kind(f)
        demand(self.p.value(f, 'Thin') != 1, 'thin wall', where)
        for n in ('EndLimit', 'StartLimit'):
            demand(self.held(self.link(f, n), 'Type') in (0, None), 'limit of a sweep', where)
        demand(self.link(self.link(f, 'Direction'), 'Direction') is None, 'pulling direction', where)
        demand(self.link(f, 'ReferenceCurve') is None and self.link(f, 'Support') is None, 'reference surface', where)
        found = self.links(self.link(f, 'ExtendedProfile'), 'ProfileList')
        path = self.link(self.link(f, 'ExtendedCenterCurve'), 'Item')
        demand(len(found) == 1, 'profile of several elements', where)
        for x in (found[0], path):
            demand(self.kind(x) == 'PRTSketch', f'sweeps along a {self.kind(x)}' if x == path else f'profile is a {self.kind(x)}', where)
        out = dict(sketch=self.sketch(found[0], where), path=self.sketch(path, where))
        self.shut(out['sketch'], where)
        return out

    def user(self, f):
        where = 'UserPattern'
        demand(self.link(f, 'AnchorPoint') is None, 'anchor of its own', where)
        home = [s for s in self.links(f, 'ListSpec') if self.kind(s) == 'PRTSketch']
        demand(len(home) == 1, 'places not in one sketch', where)
        key = self.sketch(home[0], where, places=True)
        sk = json.loads(json.dumps(self.sketches[key]))
        sk['id'] = sk['name'] = f's{f}_p'
        put = self.seen[home[0]], self.frames[sk['support']]
        points = {(self.p.value(q, 'ReportName') or [None])[-1]: q for q in self.p.owned.get(home[0], ()) if self.kind(q) == '2DPoint'}
        for v in self.links(f, 'VertexList'):
            tree = self.p.stored(self.link(self.link(v, 'Label'), '_Support'))
            while len(tree) > 3 and not tree[2]:
                tree = tree[3]
            demand(tree[1] == home[0] and tree[2] and int(tree[2]) in points, 'place is not a point of the sketch', where)
            xy = self.p.value(points[int(tree[2])], 'DataBloc')
            x, y = to2(put[1], to3(put[0], *xy))
            sk['entities'].append(dict(id=f'at{tree[2]}', type='point', x=x, y=y, hole=True))
        self.features.append(sk)
        self.sketches[sk['id']] = sk
        out = dict(features=self.objects(f, where), sketch=sk['id'])
        demand(out['features'], 'repeats the solid', where)
        return out

    def shell(self, f):
        where = 'Shell'
        demand(not self.links(f, 'NonOffsetIn') and not self.links(f, 'NonOffsetOut'), 'faces with another thickness', where)
        out = dict(thickness=self.real(f, 'IntOffset', where), outside=self.real(f, 'ExtOffset', where), faces=[])
        for s in self.links(f, 'FaceList'):
            out['faces'] += [dict(k='face', f=n) for n in self.faces_named(s, where)]
        return out

    def split(self, f):
        where = 'Split'
        plane = self.link(f, 'SplitPlane')
        demand(plane in self.planes or self.kind(plane) == 'GSMPlane', f'splits with a {self.kind(plane)}', where)
        kind = self.p.value(f, 'SplitType')
        demand(kind in (0, 1), 'split without its side', where)
        ref = self.plane_ref(plane, where)
        same = self.faces_way(plane, ref, where)
        # `reverse` keeps the side the normal does not point to
        return dict(plane=ref, reverse=self.rule(f, f'split SplitType {kind}', kind == 1) == same)

    def faces_way(self, s, ref, where):
        """Does the plane of the document look where the native one does? Orientation 1 of an offset plane does not turn its normal (H-198)."""
        return dot(self.frames[ref][3], self.plane_of(s, where)[0]) > 0

    def draft(self, f):
        where = 'Draft'
        for n in ('BothSidesType', 'Mode', 'Mode2', 'Propagation', 'PartingEqualNeutral', 'Variation', 'NeutralPropagation'):
            demand(not self.p.value(f, n), f'{n} is set', where)
        demand(self.link(f, 'Parting') is None, 'parting element', where)
        neutral = self.links(f, 'NeutralList') or [self.link(f, 'Neutral')]
        demand(len(neutral) == 1, 'several neutral elements', where)
        pull = self.link(f, 'PullDir')
        spec = self.link(pull, 'PullDirSpec')
        out = dict(faces=[], neutral=self.plane_ref(neutral[0], where), angle=self.real(f, 'Angle', where))
        if spec is not None:
            out['pull'] = self.plane_ref(spec, where)
        out['reverse'] = self.rule(f, f'draft Orientation {self.p.value(pull, "Orientation")}', self.p.value(pull, 'Orientation') == MINUS)
        for s in self.links(f, 'SupportToDraft'):
            out['faces'] += [dict(k='face', f=n) for n in self.faces_named(s, where)]
        demand(out['faces'], 'no face', where)
        return out

    def thickness(self, f):
        where = 'Thickness'
        demand(not self.links(f, 'NonOffset'), 'faces with another thickness', where)
        out = dict(thickness=self.real(f, 'Thickness', where), faces=[])
        for s in self.links(f, 'FaceList'):
            out['faces'] += [dict(k='face', f=n) for n in self.faces_named(s, where)]
        return out

    def direction_of(self, s, where):
        """The unit vector of a GSMDirection."""
        if self.kind(s) != 'GSMDirection':
            return self.line_of(s, where)[1]
        over = self.link(s, 'ElementDir')
        if over is not None:
            if over in self.planes or self.kind(over) == 'GSMPlane':
                return self.plane_of(over, where)[0]
            return self.line_of(over, where)[1]
        v = [self.held(s, n) for n in ('RatioX', 'RatioY', 'RatioZ')]
        demand(None not in v and size(v) > 0, 'direction without numbers', where)
        return unit(tuple(map(float, v)))

    def move(self, f):
        """A transformation of the whole body."""
        where, kind = self.kind(f), MOVES[self.kind(f)]
        what = self.p.link(f, 'ToTransfor')
        demand(isinstance(what, tuple) and what[1] == 'ResultOUT' or self.kind(what) in MOVES, 'moves no solid', where)
        if kind == 'translate':
            how = self.p.value(f, 'Type')
            if how == 0:
                v = mul(self.direction_of(self.link(f, 'Direction'), where), self.real(f, 'Distance', where))
            elif how == 1:
                v = sub(*(self.point_of(self.link(f, n), where) for n in ('SecondPoint', 'FirstPoint')))
            else:
                demand(self.link(f, 'RefAxis') is None, 'move in another axis system', where)
                v = tuple(self.real(f, n, where) for n in ('CoordX', 'CoordY', 'CoordZ'))
            return dict(zip(('dx', 'dy', 'dz'), v))
        if kind == 'rotate':
            demand(not self.p.value(f, 'RotationType'), 'turn defined by elements', where)
            at, d, _ = self.line_of(self.link(f, 'Axis'), where)
            ref, flip = self.axis_ref(at, d, where, f)
            return dict(axis=ref, angle=self.real(f, 'Angle', where)*(-1 if flip else 1))
        if kind == 'symmetry':
            return dict(plane=self.plane_ref(self.link(f, 'Reference'), where))
        at = self.point_of(self.link(f, 'Reference'), where) if self.kind(self.link(f, 'Reference')) == 'GSMPoint' else None
        demand(at is not None, f'scaled about a {self.kind(self.link(f, "Reference"))}', where)
        if size(at) > 1e-9:
            self.beyond.append('scaled about another point')
        return dict(ratio=self.real(f, 'Ratio', where), at=list(at))

    def turn(self, f):
        where = self.kind(f)
        demand(self.p.value(f, 'Thin') != 1, 'thin wall', where)
        one, two = self.held(f, 'EndAngle'), self.held(f, 'StartAngle')
        demand(one is not None and two is not None, 'no two angles', where)
        sk = self.profile(f, where)
        key = self.sketch(sk, where)
        out = dict(sketch=key, angle1=float(one), angle2=float(two), axis='')
        axis = self.link(f, 'Axis')
        line = self.link(axis, 'Direction') if axis else None
        rev = self.p.value(axis, 'Rev') if axis else 0
        if line is None:
            demand(any(e.get('axis') for e in self.sketches[key]['entities']), 'no axis', where)
        elif self.kind(line) in ('2DAxis_HDirection', '2DAxis_VDirection') and \
                self.p.rows[self.link(line, 'PlanarSupport')][1]['owner'] == sk:
            # The program measures along the frame of its own plane. An axis through the native origin may lie elsewhere.
            word = 'H' if self.kind(line) == '2DAxis_HDirection' else 'V'
            frame, home = self.seen[sk], self.frames[self.sketches[key]['support']]
            at, way = to2(home, frame[0]), to2(home, add(home[0], frame[1 if word == 'H' else 2]))
            if near(at, (0, 0), 1e-9) and near(way, (1, 0) if word == 'H' else (0, 1), 1e-9):
                out['axis'] = word
            else:
                e = self.sketches[key]['entities']
                e += [dict(id='ax1', type='point', x=at[0], y=at[1]), dict(id='ax2', type='point', x=at[0]+way[0], y=at[1]+way[1]),
                      dict(id='axis', type='line', p1='ax1', p2='ax2', axis=True, construction=True)]
                out['axis'] = 'axis'
        elif self.kind(line) in ('FeatureWIREREDGE', 'FeatureRWIREDGE'):
            tree = self.p.stored(self.link(self.link(line, 'Label'), '_Support'))
            while len(tree) == 4 and self.kind(tree[1]) != 'PRTSketch':
                tree = tree[3]
            demand(self.kind(tree[1]) == 'PRTSketch' and tree[1] == sk and tree[2], 'axis is not a line of the sketch', where)
            found = [e for e in self.sketches[key]['entities'] if e['id'] == f'e{tree[2]}'] or \
                    [e for e in self.sketches[key]['entities'] if e['id'].startswith('x') and
                     (self.p.value(int(e['id'][1:].split('_')[0]), 'ReportName') or [None])[-1] == int(tree[2])]
            demand(len(found) == 1 and found[0]['type'] == 'line', 'axis is not a line of the sketch', where)
            out['axis'] = found[0]['id']
        elif self.kind(line) in ('GSMAxisExplicit', 'GSMLine', 'FeatureAXIS', 'FeatureFEDGE', 'FeatureREDGE'):
            at, way, _ = self.line_of(line, where)
            home = self.frames[self.sketches[key]['support']]
            demand(abs(dot(sub(at, home[0]), home[3])) < 1e-6 and abs(dot(way, home[3])) < 1e-9, 'axis outside the sketch', where)
            a, b = to2(home, at), to2(home, add(at, way))
            self.sketches[key]['entities'] += [dict(id='ax1', type='point', x=a[0], y=a[1]), dict(id='ax2', type='point', x=b[0], y=b[1]),
                                               dict(id='axis', type='line', p1='ax1', p2='ax2', axis=True, construction=True)]
            out['axis'] = 'axis'
        else:
            raise Refused(f'axis is a {self.kind(line)}', where)
        if abs(one+two-360) > 1e-9 and self.rule(f, f'{where} part of a turn, Rev {rev}', bool(rev)):
            out['angle1'], out['angle2'] = out['angle2'], out['angle1']
        self.closed(key, out, where)
        return out

    def loose(self, key):
        """Points of a profile where not exactly two curves end."""
        ends = Counter()
        for e in self.sketches[key]['entities']:
            if e['type'] in ('line', 'arc', 'spline') and not e.get('construction') and not e.get('axis'):
                ends.update([e['pts'][0], e['pts'][-1]] if e['type'] == 'spline' else [e['p1'], e['p2']])
        return [q for q, n in ends.items() if n != 2]

    def shut(self, key, where):
        """CATIA lets a Pocket end an open profile at the walls of the solid. The program has no word for it."""
        loose = set(self.loose(key))
        if loose:                                           # a projected edge that closes nothing is a help, not a part of the outline
            sk = self.sketches[key]
            live = [e for e in sk['entities'] if e['type'] in ('line', 'arc', 'spline') and not e.get('construction') and not e.get('axis')]
            tips = {e['id']: {e['pts'][0], e['pts'][-1]} if e['type'] == 'spline' else {e['p1'], e['p2']} for e in live}
            grown = True
            while grown:
                more = {q for t in tips.values() if t & loose for q in t}
                grown, loose = not more <= loose, loose | more
            hang = [e for e in live if tips[e['id']] & loose]
            if all(e['id'] in self.from3d[key] for e in hang) and len(hang) < len(live)+sum(e['type'] == 'circle' for e in sk['entities']):
                for e in hang:
                    e['construction'] = True
        if where == 'Pocket' and len(self.loose(key)) == 2:
            self.run_on(key)
        demand(not self.loose(key), 'open or branched profile', where)

    def run_on(self, key, far=1e4):
        """An open outline of a Pocket: its two ends run straight on, out of the solid, and are joined there. Left open
        where they run apart, for then nothing here says on which side the material goes."""
        sk = self.sketches[key]
        at = {e['id']: (e['x'], e['y']) for e in sk['entities'] if e['type'] == 'point'}
        tips = []
        for q in self.loose(key):
            e = next(e for e in sk['entities'] if e['type'] in ('line', 'arc') and not e.get('construction') and not e.get('axis') and q in (e['p1'], e['p2']))
            if e['type'] == 'line':
                way = unit(sub(at[q], at[e['p2' if q == e['p1'] else 'p1']]))
            else:
                x, y = unit(sub(at[q], at[e['c']]))
                way = (-y, x) if q == e['p2'] else (y, -x)
            tips.append((q, add(at[q], mul(way, far)), way))
        if len(tips) != 2 or dot(tips[0][2], tips[1][2]) < -.5:
            return
        ids = []
        for i, (q, p, _) in enumerate(tips):
            sk['entities'] += [dict(id=f'far{i}', type='point', x=p[0], y=p[1]), dict(id=f'on{i}', type='line', p1=q, p2=f'far{i}')]
            ids.append(f'far{i}')
        sk['entities'].append(dict(id='on2', type='line', p1=ids[0], p2=ids[1]))

    def closed(self, key, out, where):
        """A profile that ends on the axis twice is closed along it. CATIA takes that, the program wants the line."""
        sk = self.sketches[key]
        at = {e['id']: (e['x'], e['y']) for e in sk['entities'] if e['type'] == 'point'}
        loose = self.loose(key)
        if len(loose) != 2:
            return self.shut(key, where)
        if out['axis'] in ('H', 'V'):
            a, d = (0., 0.), (1., 0.) if out['axis'] == 'H' else (0., 1.)
        else:
            line = next(e for e in sk['entities'] if e['type'] == 'line' and (e['id'] == out['axis'] if out['axis'] else e.get('axis')))
            a = at[line['p1']]
            d = unit(sub(at[line['p2']], a))
        off = [abs((at[q][0]-a[0])*d[1]-(at[q][1]-a[1])*d[0]) for q in loose]
        demand(max(off) < 1e-5, 'open profile that does not end on the axis', where)
        sk['entities'].append(dict(id='close', type='line', p1=loose[0], p2=loose[1]))

    def hole(self, f):
        where = 'Hole'
        demand(self.link(f, 'Direction') is None, 'direction is not the normal of the sketch', where)
        kind = self.p.value(f, 'Type')
        demand(kind in (0, 2, 3, 4), f'hole type {kind}', where)
        sk = self.link(f, 'Sketch')
        demand(self.kind(sk) == 'PRTSketch', 'hole without a sketch', where)
        rev = self.p.value(f, 'Rev')
        demand(rev in (1, MINUS), 'hole without its side', where)
        along = rev == MINUS
        # The section sketch of the hole runs from its mouth along the drilling direction, and says so in every case.
        # Rev says the same unless the hole stands on a round face and brought its own plane (RefPlane).
        section = self.link(self.link(f, 'Profile'), 'AbsoluteAxis')
        b, slant = self.p.value(section, 'DataBloc'), None
        if b and len(b) == 9 and None not in b:
            way = dot(unit(b[:3]), self.native_frame(self.link(sk, 'AbsoluteAxis'), where)[3])
            along = way > 0
            if abs(way) < 1-1e-6:                           # drilled at a slant to its sketch, into a round face. The section says how
                n = unit(b[:3])
                home = self.plane_at(n, dot(n, b[6:9]), f'{f}h')
                x, y = to2(self.frames[home], tuple(b[6:9]))
                slant = f's{f}_h'
                self.features.append(dict(id=slant, type='sketch', name=slant, support=home, constraints=[],
                                          entities=[dict(id='p1', type='point', x=x, y=y, hole=True)]))
                self.sketches[slant] = self.features[-1]
        else:
            demand(self.link(f, 'RefPlane') is None, 'hole on a round face without its section', where)
        along = self.rule(f, f'Hole {"own plane" if self.link(f, "RefPlane") is not None else "plain"}, Rev {1 if rev == 1 else -1}, section side', along)
        out = dict(sketch=slant or self.sketch(sk, where, hole=True), holeType=HOLES[kind], diameter=self.real(f, 'Diameter', where),
                   limit=self.limit(f, 'StartLimit', where), reverse=along if not slant else dot(self.frames[self.sketches[slant]['support']][3], unit(b[:3])) > 0, bottom='flat')
        limit = self.link(f, 'StartLimit')
        if self.p.value(f, 'BottomType') == 1:
            out.update(bottom='v', bottomAngle=self.real(limit, 'BottomAngle', where))
        end = self.held(self.link(f, 'EndLimit'), 'Type')
        if self.p.value(f, 'ThreadType') == 1:
            out['thread'] = dict(diameter=self.held(f, 'DiameterThread'), pitch=self.held(f, 'Pas'), depth=self.held(f, 'ThreadDepth'))
        t = self.link(f, 'TypeObject')
        if kind in (2, 4):
            out.update(headDiameter=self.real(t, 'Diameter', where), headDepth=self.real(t, 'Depth', where))
            if kind == 4:
                out['headAngle'] = self.real(t, 'Angle', where)
        if kind == 3:
            mode, d, a, w = self.p.value(t, 'Mode'), self.held(t, 'Depth'), self.held(t, 'Angle'), self.held(t, 'Diameter')
            r = out['diameter']/2
            if mode == 1:
                a = 2*math.degrees(math.atan((w/2-r)/d))
            elif mode == 2:
                d = (w/2-r)/math.tan(math.radians(a)/2)
            else:
                demand(mode == 0, 'countersink without a mode', where)
            out.update(headDepth=float(d), headAngle=float(a))
        return out

    def objects(self, f, where):
        """What a pattern repeats: ids of features, none for the solid so far."""
        found = list(dict.fromkeys([*self.links(f, 'Item'), *self.links(f, 'ListSpec')]))
        found = [s for s in found if self.kind(s) != 'PRTSketch'] if any(self.kind(s) != 'PRTSketch' for s in found) else found
        for s in found:
            demand(self.kind(s) in (*PRISM, *TURN, 'Hole', *PATTERN, *MULTI, *SWEEP, *DRESS), f'repeats a {self.kind(s)}', where)
            if self.kind(s) in DRESS:                       # the copy of what it took away or added
                self.beyond.append('copy of a dress-up')
        made = {f['id'] for f in self.features}
        return [x for s in found for x in ([q for q in sorted(made) if q.startswith(f'f{s}_')] if self.kind(s) in MULTI else
                                     [*(q for q in sorted(made) if q.startswith(f'f{s}_')), f'f{s}'] if self.kind(s) in DRESS else [f'f{s}'])]

    def axis_ref(self, at, d, where, tag, lateral=True):
        """An axis of the document: a name and whether it runs the other way."""
        d = unit(d)
        for name, a in AXES.items():
            if near(d, a, 1e-9) or near(d, mul(a, -1), 1e-9):
                if not lateral or size(cross(at, a)) < 1e-9:
                    return name, dot(d, a) < 0
        if not lateral:
            return self.plane_at(d, 0., tag), False
        if size(cross(at, d)) < 1e-9:
            return self.plane_at(d, 0., tag), False
        self.beyond.append('free axis')
        return dict(k='axis', o=list(at), d=list(d)), False

    def cap(self, name, where):
        """The frame of the sketch under the end or start face of a Pad or Pocket, or None for another face."""
        fid, _, word = name.partition(':')
        f = int(fid[1:].split('_')[0])
        if word not in ('start', 'end') or self.kind(f) not in (*PRISM, *MULTI):
            return None
        sk = self.profile(f, where) if self.kind(f) in PRISM else self.link(f, 'Profile')
        return self.native_frame(self.link(sk, 'AbsoluteAxis'), where)

    def round_cap(self, name, where):
        """The centre of the circle a Pad or Pocket was drawn with, where that is its outer outline. One design needs it, in all
        others it is the origin of the part."""
        f = int(name.split(':')[0][1:].split('_')[0])
        if self.kind(f) not in PRISM:
            return None
        sk = self.profile(f, where)
        rings = self.rings(sk)
        big = max(rings, key=lambda q: max(x for x, _ in q)-min(x for x, _ in q), default=None)
        for e in self.p.elements(sk).values():
            d = self.p.value(e, 'DataBloc')
            if self.kind(e) == '2DCircle' and d and None not in d and big and len(big) == 49 and \
                    abs(max(x for x, _ in big)-d[0]-d[3]) < .01*d[3] and abs(min(x for x, _ in big)-d[0]+d[3]) < .01*d[3]:
                return to3(self.native_frame(self.link(sk, 'AbsoluteAxis'), where), d[0], d[1])
        return None

    def rings(self, sk):
        """The closed outlines of a native sketch as polygons, in its own coordinates."""
        if sk not in self.outlines:
            pieces, out = [], []
            for e in self.p.elements(sk).values():
                d = self.p.value(e, 'DataBloc')
                if not d or len(d) != 7 or None in d:
                    continue
                if self.kind(e) == '2DLine' or self.p.value(e, 'DataType') == 2:
                    pieces.append([(d[0]+t*d[2], d[1]+t*d[3]) for t in d[4:6]])
                elif self.kind(e) == '2DCircle' or self.p.value(e, 'DataType') == 20:
                    a, b = d[4:6] if d[6] > 0 else (d[5], d[4])
                    turn = (b-a) % (2*math.pi) or 2*math.pi
                    pieces.append([(d[0]+d[3]*math.cos(d[2]+a+turn*i/48), d[1]+d[3]*math.sin(d[2]+a+turn*i/48)) for i in range(49)])
            while pieces:
                ring = pieces.pop()
                while math.dist(ring[0], ring[-1]) > CLOSED:
                    q = next((q for q in pieces if min(math.dist(ring[-1], q[0]), math.dist(ring[-1], q[-1])) < CLOSED), None)
                    if q is None:
                        break
                    pieces.remove(q)
                    ring += (q if math.dist(ring[-1], q[0]) < CLOSED else q[::-1])[1:]
                out.append(ring)
            self.outlines[sk] = out
        return self.outlines[sk]

    def edge_line(self, s, where):
        """The straight edge between two faces of Pads or Pockets, from their sketches: direction, left and right."""
        faces = self.p.faces_of(s)
        demand(len(faces) == 2, 'edge not between two faces', where)
        normal = [self.flat(t, where)[0] for t in faces]
        demand(size(cross(*normal)) > 1e-9, 'edge between two faces that are one', where)
        # Found by fitting Sens1 and Sens2 to the stored solids: an edge runs along right x left, outward normals. In a hollow,
        # as between wall and floor of a Pocket, it is left x right. Two designs say so, and the 68 places where the edge is known to stand out all say
        # the first. Between two features the rows do not tell which it is, so the first is assumed
        d = unit(cross(normal[1], normal[0]))
        if faces[0][1] != faces[1][1]:
            return d, faces, 'edge of two features'
        return (mul(d, -1), faces, 'edge in a hollow') if self.hollow_edge(faces, normal) else (d, faces, 'edge')

    def hollow_edge(self, faces, normal):
        """Do two faces of one Pad or Pocket meet with the material around the edge? Walls meet a cap so in a Pocket only, two walls where the outline says."""
        while any(t[0] == 'S' for t in faces):
            faces = [t[3] if t[0] == 'S' else t for t in faces]
        f = faces[0][1]
        if self.kind(f) not in PRISM:
            return False
        pocket = self.kind(f) == 'Pocket'
        if any(t[2] != '0' for t in faces):
            return pocket
        sk = self.profile(f, self.kind(f))
        frame = self.native_frame(self.link(sk, 'AbsoluteAxis'), self.kind(f))
        ends = [[(d[0]+k*d[2], d[1]+k*d[3]) for k in d[4:6]] for d in (self.p.value(self.p.elements(sk)[int(t[3][2])], 'DataBloc') for t in faces)]
        x, y = min(((a, b) for a in ends[0] for b in ends[1]), key=lambda q: math.dist(*q))[0]
        side = sub(*normal)
        at = x+1e-4*dot(side, frame[1]), y+1e-4*dot(side, frame[2])
        return sum(inside(at, ring) for ring in self.rings(sk)) % 2 == (0 if pocket else 1)

    def flat(self, t, where):
        """(outward normal, a function that gives a point) of a flat face of a Pad or Pocket, from its sketch."""
        while t[0] == 'S':                                  # one face that two became
            t = t[3]
        if self.kind(t[1]) == 'GSMBiDim':
            n, d = self.plane_of(t[1], where)
            return n, lambda: mul(n, d)
        if self.kind(t[1]) == 'AxisSystem' and t[2] in ('1', '2', '3'):
            o, axes = self.axis_system(t[1], where)
            return axes[{'1': 2, '2': 0, '3': 1}[t[2]]], lambda: o      # its planes are 1 XY, 2 YZ, 3 ZX
        demand(self.kind(t[1]) in PRISM and t[2] in ('0', '1', '2'), f'edge at a face of a {self.kind(t[1])}', where)
        f = t[1]
        sk = self.profile(f, where)
        frame = self.native_frame(self.link(sk, 'AbsoluteAxis'), where)
        out = -1 if self.kind(f) == 'Pocket' else 1          # away from the solid, not from the tool
        ahead = -1 if self.p.value(self.link(f, 'Direction'), 'Rev') else 1
        if t[2] in ('1', '2'):
            way = mul(frame[3], ahead*(1 if t[2] == '2' else -1))

            def point():
                row = self.link(f, 'EndLimit' if t[2] == '2' or self.held(self.link(f, 'SymRel'), 'active') == 2 else 'StartLimit')
                demand(self.held(row, 'Type') in (0, 1), 'edge at a limit without a number', where)
                return add(frame[0], mul(way, self.real(row, 'Length', where)))
            return mul(way, out), point
        demand(len(t) == 4 and t[3][2] and t[3][2].isdigit(), 'edge of a projected element', where)
        e = self.p.elements(sk).get(int(t[3][2]))
        demand(self.kind(e) == '2DLine' or self.p.value(e, 'DataType') == 2, 'edge is not straight', where)
        d = self.p.value(e, 'DataBloc')
        mid = [d[i]+(d[4]+d[5])/2*d[2+i] for i in (0, 1)]
        side = (d[3], -d[2])
        within = sum(inside((mid[0]+1e-4*side[0], mid[1]+1e-4*side[1]), ring) for ring in self.rings(sk)) % 2
        return mul(add(mul(frame[1], side[0]), mul(frame[2], side[1])), out*(-1 if within else 1)), lambda: to3(frame, *mid)

    def meeting(self, trees, where):
        """Where three flat faces meet."""
        n, q = zip(*((k, at()) for k, at in (self.flat(t, where) for t in trees)))
        whole = dot(n[0], cross(n[1], n[2]))
        demand(abs(whole) > 1e-9, 'corner of faces that do not meet', where)
        return mul(add(add(mul(cross(n[1], n[2]), dot(n[0], q[0])), mul(cross(n[2], n[0]), dot(n[1], q[1]))),
                       mul(cross(n[0], n[1]), dot(n[2], q[2]))), 1/whole)

    def round_axis(self, t, where):
        """(point, direction) of the axis of a round face, from the feature that made it."""
        while t[0] == 'S' or t[0] == 'E' and t[2] is None and len(t) == 4:
            t = t[3]
        f, kind = t[1], self.kind(t[1])
        if kind == 'GSMBiDim':
            got = self.given(f, where)
            demand(got[0] == 'axis', 'axis of a flat face', where)
            return got[1:]
        if kind in (*PRISM, *MULTI) and t[2] == '0' and len(t) == 4 and (t[3][2] or '').isdigit():
            sk = self.profile(f, where) if kind in PRISM else t[3][1]
            frame = self.native_frame(self.link(sk, 'AbsoluteAxis'), where)
            e = self.p.elements(sk).get(int(t[3][2]))
            demand(self.kind(e) == '2DCircle' or self.p.value(e, 'DataType') == 20, 'axis of a face that is not round', where)
            return to3(frame, *self.p.value(e, 'DataBloc')[:2]), frame[3]
        if kind in TURN:
            line = self.link(self.link(f, 'Axis'), 'Direction') if self.link(f, 'Axis') else None
            sk = self.profile(f, where)
            if line is not None and self.kind(line) not in ('FeatureWIREREDGE', 'FeatureRWIREDGE'):
                return self.line_of(line, where)[:2]
            frame = self.native_frame(self.link(sk, 'AbsoluteAxis'), where)
            if line is None:
                e = self.link(sk, 'CurrentCenterLine')
            else:
                tree = self.p.stored(self.link(self.link(line, 'Label'), '_Support'))
                e = next((q for q in self.p.owned.get(sk, ()) if tree[1] == sk and self.kind(q) == '2DLine' and
                          (self.p.value(q, 'ReportName') or [None])[-1] == int(tree[2] or -1)), None)
            d = self.p.value(e, 'DataBloc') if e else None
            demand(d and len(d) == 7 and None not in d, 'no axis', where)
            return to3(frame, *d[:2]), unit(add(mul(frame[1], d[2]), mul(frame[2], d[3])))
        if kind == 'Hole':
            sk = self.link(f, 'Sketch')
            key = self.sketch(sk, where, hole=True)
            e = next(e for e in self.sketches[key]['entities'] if e.get('hole'))
            home = self.frames[self.sketches[key]['support']]
            return to3(home, e['x'], e['y']), home[3]
        raise Refused(f'axis of a face of a {kind}', where)

    def rect(self, f):
        where = 'RectPattern'
        demand(not self.held(f, 'AngleXY'), 'turned pattern', where)
        out = dict(features=self.objects(f, where))
        for n, (nb, step, at) in enumerate((('Nb1', 'Step1', 'Nu'), ('Nb2', 'Step2', 'Nv')), 1):
            line = self.link(f, f'Line{n}')
            count = self.held(f, nb) or 1
            home = int(self.held(f, at) or 1)               # Nu and Nv. The rows i and j hold a 2 in two designs and change nothing in one
            if line is None or count < 2:
                out[f'count{n}'] = 1
                out[f'dir{n}'] = '' if n == 2 else 'X'
                out[f'step{n}'] = 0
                continue
            sense = self.p.value(f, f'Sens{n}')
            k = self.kind(line)
            if k == 'FeatureFEDGE':
                d, _, word = self.edge_line(line, where)
            elif k in ('FeatureFSUR', 'FeatureRSUR', 'GSMPlane') or line in self.planes:
                word = 'plane'
                d = self.in_plane(line, n, where)
            else:
                _, d, word = self.line_of(line, where)
            turn = self.rule(f, f'rect{n} {word} Sens {sense}', bool(sense == 0))
            ref, flip = self.axis_ref((0., 0., 0.), d, where, f'{f}_{n}', lateral=False)
            out.update({f'dir{n}': ref, f'count{n}': int(count), f'step{n}': self.real(f, step, where), f'flip{n}': flip != turn})
            if home > 1:                                    # the place of the first one, counted from the far end
                out[f'at{n}'] = home
                self.beyond.append('seed inside the pattern')
        self.skipped(f, out, int(out['count1']), int(out['count2']))
        return out

    def in_plane(self, line, n, where):
        """First or second direction of a flat thing."""
        if line in self.planes and self.planes[line] in PLANES:
            # X and Y, Y and Z, Z and X: the order of the names, not the axes of a sketch there. Seen in one design
            return AXES[self.planes[line][n-1]]
        over = self.p.faces_of(line)[0][1] if self.kind(line) in ('FeatureFSUR', 'FeatureRSUR') else line
        if self.kind(over) == 'GSMBiDim':                   # the two directions of the stored plane. Three designs
            self.given(over, where)
            return self.store.axes(over)[n-1]
        if self.kind(over) == 'AxisSystem':
            return frame_for((0., 0., 0.), self.flat(self.p.faces_of(line)[0], where)[0])[n]
        if self.kind(line) in ('FeatureFSUR', 'FeatureRSUR'):
            frame = self.cap(self.faces_named(line, where)[0], where)
            if frame:                                       # H and V of the sketch below it. Two designs
                return frame[n]
            t = self.p.faces_of(line)[0]
            if t[0] == 'E' and self.kind(t[1]) in PRISM and t[2] == '0':
                # along the line it was drawn with, then square to it
                sk = self.profile(t[1], where)
                frame, d = self.native_frame(self.link(sk, 'AbsoluteAxis'), where), self.p.value(self.p.elements(sk)[int(t[3][2])], 'DataBloc')
                u = unit(add(mul(frame[1], d[2]), mul(frame[2], d[3])))
                return u if n == 1 else cross(self.flat(t, where)[0], u)
        if self.kind(line) == 'GSMPlane':
            return frame_for((0., 0., 0.), self.plane_of(line, where)[0])[n]
        raise Refused('direction from a plane that is no reference plane', where)

    def skipped(self, f, out, one, two):
        """A 3 in Posj was read as a place left empty (H-196). The stored solids have a copy there all the same."""
        places = self.p.value(self.link(f, 'Site'), 'Posj') or []
        off = [i for i, x in enumerate(places[2:], 1) if x != MINUS]
        if off and self.rule(f, 'a place with 3 in Posj', 'filled') == 'empty':
            out['skip'] = off
            self.beyond.append('places switched off')

    def circ(self, f):
        where = 'CircPattern'
        demand((self.held(f, 'RadialNumber') or 1) == 1, 'several rings', where)
        demand(not self.held(f, 'AngleXY'), 'turned pattern', where)
        demand(self.held(f, 'AngularPosition') in (1, None), 'seed is not the first place', where)
        demand(self.p.value(f, 'InstanceRotation') in (1, None), 'copies keep their direction', where)
        n = self.held(f, 'AngularNumber')
        out = dict(features=self.objects(f, where), count=int(n), mode='step')
        crown = self.p.value(f, 'CompleteCrown') == 1
        step = 360/n if crown else self.real(f, 'AngularStep', where)
        line = self.link(f, 'Direction')
        k, word = self.kind(line), None
        tree = self.p.faces_of(line)[0] if k in ('FeatureFSUR', 'FeatureRSUR') else None
        if tree and self.kind(tree[1]) in ('GSMBiDim', 'AxisSystem'):
            try:
                out['axis'], flip = self.axis_ref(*self.round_axis(tree, where), where, f)
                word = 'round face'
            except Refused:
                out['axis'], flip = self.axis_ref((0., 0., 0.), self.flat(tree, where)[0], where, f)
                word = 'flat face'
        elif k in ('FeatureFSUR', 'FeatureRSUR'):
            name = self.faces_named(line, where)[0]
            out['axis'] = dict(k='face', f=name)
            flip, word = False, 'face'
            frame = self.cap(name, where)
            try:
                way, _ = self.flat(self.p.faces_of(line)[0], where)
                frame = (frame or ((0., 0., 0.),))[0], None, None, way
            except Refused:
                pass
            if not frame:
                try:                                        # the sense of a part of a turn needs the axis itself
                    out['axis'], flip = self.axis_ref(*self.round_axis(self.p.faces_of(line)[0], where), where, f)
                    word = 'round face'
                except Refused:
                    pass
            else:
                # a flat face has no axis of its own. Where the copies turn about had to be found
                at = self.rule(f, 'circ centre on a flat face', 'part')
                word = 'flat face'
                if at == 'part' and name.split(':')[-1] in ('start', 'end'):
                    frame = (self.round_cap(name, where) or (0., 0., 0.), *frame[1:])
                if at != 'face':
                    out['axis'], flip = self.axis_ref(frame[0], frame[3], where, f)
        elif k == 'GSMPlane':
            nrm, d = self.plane_of(line, where)
            out['axis'], flip = self.axis_ref((0., 0., 0.), nrm, where, f)
            word = 'plane'
        else:
            at, d, word = self.line_of(line, where)
            out['axis'], flip = self.axis_ref(at, d, where, f)
        if abs(n*step-360) > 1e-6:
            demand(word != 'face', f'part of a turn about a {word}', where)
            flip = flip != self.rule(f, f'circ {word} AxialSens {self.p.value(f, "AxialSens")}', self.p.value(f, 'AxialSens') == 0)
        out['angle'] = -step if flip else step
        self.skipped(f, out, 1, n)
        return out

    def mirror(self, f):
        return dict(features=self.objects(f, 'Mirror'), plane=self.plane_ref(self.link(f, 'SymPlane'), 'Mirror'))

    def ribbons(self, f, where, sizes):
        """[(sizes, [refs])]. A ribbon without a size has that of the one before it."""
        out, last = [], None
        for r in self.links(f, 'RibbonList'):
            demand(self.kind(r) in ('CstEdgeRibbon', 'ChamferRibbon') or self.kind(r) == 'VarEdgeRibbon' and out and not self.links(r, 'FilletRadiusList')
                   and not self.links(r, 'KeepEdgeList') and not self.link(r, 'RibbonSpine'), f'ribbon is a {self.kind(r)}', where)
            own = [self.held(r, n) for n in sizes]
            if own[0] is not None:
                last = (*own, self.p.value(r, 'Mode'))
                out.append((last, []))
            demand(last, 'ribbon without a size', where)
            for s in self.links(r, 'ObjectList'):
                names = self.faces_named(s, where)
                ref = dict(k='face', f=names[0]) if len(names) == 1 else dict(k='edge', f=sorted(names))
                out[-1][1].append((ref, names, self.p.value(r, 'ReferenceFace')))
        demand(out and all(r for _, r in out), 'no edge', where)
        return out

    def fillet(self, f):
        found = self.ribbons(f, 'EdgeFillet', ('Radius',))
        for (r, _), refs in found[:-1]:
            self.add(f'f{f}_{r}'.replace('.', 'd'), 'fillet', f, dict(radius=float(r), edges=[q for q, _, _ in refs]))
        (r, _), refs = found[-1]
        return dict(radius=float(r), edges=[q for q, _, _ in refs])

    def chamfer(self, f):
        where = 'Chamfer'
        found = self.ribbons(f, where, ('Length1', 'Length2', 'Angle'))
        demand(len(found) == 1, 'several sizes', where)
        (one, two, angle, mode), refs = found[0]
        out = dict(mode='lengths' if mode == 0 else 'angle', length=float(one), edges=[])
        out.update(dict(length2=float(two)) if mode == 0 else dict(angle=float(angle)))
        even = abs(one-two) < 1e-9 if mode == 0 else abs(angle-45) < 1e-9
        for ref, names, side in refs:
            # Length1 lies on the face ReferenceFace points to, 0 the left and 1 the right one. Even at 45 degrees that
            # counts, where the two faces do not meet at a right angle
            if len(names) == 2:
                left = self.rule(f, f'chamfer ReferenceFace {side}', side == 0)
                ref = dict(ref, first=[names[0 if left else 1]])
            elif not even:                                  # all edges of one face
                own = self.rule(f, f'chamfer of a face, ReferenceFace {side}', side == 0)
                ref = dict(ref, first=[names[0]]) if own else dict(ref, second=[names[0]])
            if not even:
                self.beyond.append('side of a chamfer')
            out['edges'].append(ref)
        return out

    def add(self, fid, kind, s, fields):
        self.features.append(dict(id=fid, type=kind, name=fid, **fields, **({} if self.on(s) else dict(suppressed=True))))

    def made(self, body):
        """What gives a body its solid, in order."""
        order = self.links(body, '_FtrList')
        demand(all(x in self.p.rows for x in order), 'a row of the body does not read', 'body')
        # Surfaces, points, notes and sketches in the body have no result of their own that a next feature takes.
        # A Thread has one and changes nothing. What uses a surface is refused where it is used.
        fed = {self.link(x, 'ResultIN') for x in order}
        made = [x for x in order if self.kind(x) not in ('Thread', 'PRTSketch') and
                (self.link(x, 'ResultOUT') is not None or x in fed or self.kind(x) in LOUD)]
        for x in made:
            demand(self.kind(x) in COVERED, f'holds a {self.kind(x)}', 'body')
        return order, made

    def operand(self, f):
        """The body a boolean takes."""
        b = (self.links(f, 'ToolList') or [self.link(f, 'SecondOperand')])[0]
        demand(self.kind(b) in BODIES, f'takes a {self.kind(b)}', self.kind(f))
        return b

    def join(self, f):
        b, where = self.operand(f), self.kind(f)
        demand(b not in self.taken, 'body taken twice', where)
        self.taken.append(b)
        _, made = self.made(b)
        demand(made, 'takes an empty body', where)
        self.inside += 1
        if self.inside > 1:
            self.beyond.append('body inside a body')
        self.fill(b, f'b{b}')
        self.inside -= 1
        kind = JOINS[where]
        if where == 'Assemble' and self.hollow(b):
            kind = 'boolremove'
        self.add(f'f{f}', kind, f, dict(body=f'b{b}'))

    def hollow(self, b):
        """Does the body take away? The first feature says it."""
        made = [x for x in self.made(b)[1] if self.on(x)]
        if made and self.kind(made[0]) == 'Assemble' and self.link(made[0], 'ResultIN') is None:
            return self.hollow(self.operand(made[0]))
        return bool(made) and self.kind(made[0]) in HOLLOW

    def fill(self, body, name):
        """The features of one body. `name` starts a new one, the main body is there from the start."""
        order, made = self.made(body)
        now = self.link(self.root, 'CurrentFeature')
        later = order[order.index(now)+1:] if now in order else []
        self.last &= not any(self.on(x) for x in made if x in later)
        if name:
            self.features.append(dict(id=name, type='body', name=name))
            if self.hollow(body):
                self.beyond.append('body that starts with a cut')
        do = dict(Pad=self.prism, Pocket=self.prism, Hole=self.hole, Shaft=self.turn, Groove=self.turn, RectPattern=self.rect,
                  CircPattern=self.circ, Mirror=self.mirror, EdgeFillet=self.fillet, Chamfer=self.chamfer, UserPattern=self.user,
                  MultiPad=self.multi, MultiPocket=self.multi, Rib=self.rib, Slot=self.rib, Shell=self.shell, Split=self.split,
                  Draft=self.draft, Thickness=self.thickness, **dict.fromkeys(JOINS, self.join), **dict.fromkeys(MOVES, self.move))
        for x in made:
            if not self.on(x) or x in later:                # behind the work object: not in the solid
                if self.kind(x) in JOINS:
                    self.taken.append(self.operand(x))
                continue
            kind = self.kind(x)
            fields = do[kind](x)
            if fields is not None:
                self.add(f'f{x}', FEATURES_BUILT[kind], x, fields)

    def document(self):
        self.taken, self.last, self.inside = [], True, 0
        _, main = self.made(self.body)
        users = [x for x in self.p.rows if self.kind(x) in JOINS or self.kind(x) == 'Trim']
        taken = {(self.links(x, 'ToolList') or [self.link(x, 'SecondOperand')])[0] for x in users}
        alone = [b for b in self.p.rows if self.kind(b) in BODIES and b != self.body and b not in taken and self.made(b)[1]]
        demand(main or alone, 'no feature in the main body')
        if main:
            self.fill(self.body, '')
        for b in alone:
            self.fill(b, f'b{b}')
        if alone:
            self.beyond.append('several bodies')
        demand(any(f['type'] not in ('plane', 'sketch', 'body') for f in self.features), 'every feature is off')
        return dict(parameters=[], features=self.features, beyond=sorted(set(self.beyond)), last=self.last, given=len(set(self.taken_over)), given_though_defined=len(self.defined),
                    bodies=dict({'main': self.body} if main else {}, **{f'b{b}': b for b in alone}))


CLOSED = 1e-3           # mm. Native outlines have gaps up to half of this. profile.js asks for 1e-5
IGNORED = ('ConstraintDYS', 'MFiconsPlug', 'OutputManager', 'OutputFeature', 'SolveManager', 'SketchSupport', '2DAxis_Origin', '2DAxis_HDirection', '2DAxis_VDirection')


def read(raw, choice=None):
    """The document of a part, or Refused."""
    from tools import names190
    try:
        reader = Reader(raw if hasattr(raw, 'rows') else load(raw), choice)
        return reader.document(), reader
    except names190.Refused as why:
        raise Refused(str(why), 'name of a face') from None


# ---------------------------------------------------------------- the builder: kernel.js once more, on OCP

class Failed(ValueError):
    """The document is understood and the modeller could not build it."""


class Body:
    """A shape and the names of its faces. A face that several became keeps all their names."""
    def __init__(self, shape, names):
        self.shape, self.names = shape, names


class Builder:
    def __init__(self):
        from OCP import BRep, BRepAdaptor, BRepAlgoAPI, BRepBndLib, BRepBuilderAPI, BRepCheck, BRepClass3d, BRepFilletAPI, BRepGProp, BRepMesh
        from OCP import BRepOffset, BRepOffsetAPI, BRepPrimAPI, Bnd, GC, GProp, GeomAbs, IntCurvesFace, TopAbs, TopExp, TopLoc, TopTools, TopoDS, gp
        self.o = type('Occt', (), {k: v for m in (BRep, BRepAdaptor, BRepAlgoAPI, BRepBndLib, BRepBuilderAPI, BRepCheck, BRepClass3d, BRepFilletAPI,
                                                  BRepGProp, BRepMesh, BRepOffset, BRepOffsetAPI, BRepPrimAPI, Bnd, GC, GProp, GeomAbs, IntCurvesFace, TopAbs, TopExp, TopLoc,
                                                  TopTools, TopoDS, gp)
                                   for k, v in vars(m).items() if not k.startswith('__')})
        self.tools, self.planes, self.sketches, self.body, self.steps, self.slack = {}, {}, {}, None, [], []
        self.at, self.hollow, self.bodies, self.before, self.home, self.change, self.step_in, self.anchor, self.round = 'main', False, {}, [], {}, {}, {}, {}, {}
        self.turned = []                                        # (feature, limit, why): cut against the side the document names

    def home_of(self, fid): return self.step_in.get(fid)

    # small tools

    def pnt(self, p): return self.o.gp_Pnt(*map(float, p))
    def dir(self, p): return self.o.gp_Dir(*map(float, p))
    def vec(self, p): return self.o.gp_Vec(*map(float, p))

    def parts(self, shape, kind):
        m = self.o.TopTools_IndexedMapOfShape()
        self.o.TopExp.MapShapes_s(shape, getattr(self.o.TopAbs_ShapeEnum, 'TopAbs_'+kind), m)
        return [self.cast(kind.capitalize(), m.FindKey(i)) for i in range(1, m.Extent()+1)]

    def cast(self, kind, shape):
        t = self.o.TopoDS                                   # the name of a static method changed between releases of OCP
        return (getattr(t, kind, None) or getattr(t, kind+'_s'))(shape)

    def skin(self, shape):
        """The faces alone. To a solid a point inside it has no distance, to its skin it has."""
        out = self.o.TopoDS_Compound()
        make = self.o.BRep_Builder()
        make.MakeCompound(out)
        for f in self.faces(shape):
            make.Add(out, f)
        return out

    def faces(self, shape): return self.parts(shape, 'FACE')
    def edges(self, shape): return [e for e in self.parts(shape, 'EDGE') if not self.o.BRep_Tool.Degenerated_s(e)]

    def index(self, shapes):
        m = self.o.TopTools_IndexedMapOfShape()
        for s in shapes:
            m.Add(s)
        return lambda s: m.FindIndex(s)-1

    def list(self, shapes):
        out = self.o.TopTools_ListOfShape()
        for s in shapes:
            out.Append(s)
        return out

    def volume(self, shape):
        g = self.o.GProp_GProps()
        self.o.BRepGProp.VolumeProperties_s(shape, g)
        return g.Mass()

    def mass(self, shape):
        """(volume, area, centroid), each to one in a thousand million."""
        g, q = self.o.GProp_GProps(), self.o.GProp_GProps()
        self.o.BRepGProp.VolumeProperties_s(shape, g, 1e-9)
        self.o.BRepGProp.SurfaceProperties_s(shape, q, 1e-9)
        c = g.CentreOfMass()
        return g.Mass(), q.Mass(), (c.X(), c.Y(), c.Z())

    def valid(self):
        """What BRepCheck says to every body. A solid that fails is none, whatever its volume."""
        return bool(self.bodies) and all(self.o.BRepCheck_Analyzer(b.shape).IsValid() for b in self.bodies.values())

    def box(self, shape):
        b = self.o.Bnd_Box()
        self.o.BRepBndLib.AddOptimal_s(shape, b, False, False)
        v = b.Get()
        return v[:3], v[3:]

    def figures(self, shape):
        """Box, centroid and side of a cube of the same volume, in mm: enough to tell two solids of one document apart."""
        g = self.o.GProp_GProps()
        self.o.BRepGProp.VolumeProperties_s(shape, g)
        c = g.CentreOfMass()
        return (*(x for p in self.box(shape) for x in p), c.X(), c.Y(), c.Z(), abs(g.Mass())**(1/3)*100)

    def face_info(self, face):
        """('plane', point, outward normal) or ('cylinder', point, direction) or the kind alone."""
        s, T = self.o.BRepAdaptor_Surface(face), self.o.GeomAbs_SurfaceType
        back = -1 if face.Orientation() == self.o.TopAbs_Orientation.TopAbs_REVERSED else 1
        xyz = lambda q: (q.X(), q.Y(), q.Z())
        if s.GetType() == T.GeomAbs_Plane:
            q = s.Plane()
            g = self.o.GProp_GProps()
            self.o.BRepGProp.SurfaceProperties_s(face, g)
            return 'plane', xyz(g.CentreOfMass()), mul(xyz(q.Axis().Direction()), back if q.Direct() else -back)
        if s.GetType() == T.GeomAbs_Cylinder:
            a = s.Cylinder().Axis()
            return 'cylinder', xyz(a.Location()), xyz(a.Direction())
        return (str(s.GetType()).rsplit('_', 1)[-1].lower(),)

    # names

    def named(self, op, shape, bodies, tag, generated=None):
        faces = self.faces(shape)
        at, names = self.index(faces), [set() for _ in faces]
        for b in bodies:
            for f, held in zip(self.faces(b.shape), b.names):
                now = list(op.Modified(f)) or ([] if op.IsDeleted(f) else [f])
                for k in now:
                    i = at(k)
                    if i >= 0:
                        names[i] |= held
        for i, n in enumerate(names):
            if not n:
                n.add(f'{tag}:{i}')
        return Body(shape, names)

    def boolean(self, kind, body, tools, tag, empty=False):
        op = getattr(self.o, 'BRepAlgoAPI_'+kind)()
        op.SetArguments(self.list([body.shape]))
        op.SetTools(self.list([t.shape for t in tools]))
        op.Build()
        if not op.IsDone():
            raise Failed('the solids cannot be combined')
        op.SimplifyResult(True, True, 1e-7)
        shape = op.Shape()
        if kind != 'Common' and not empty and not self.parts(shape, 'SOLID'):
            raise Failed('nothing of the part is left')
        return self.named(op, shape, [body, *tools], tag)

    def moved(self, body, trsf, tag):
        op = self.o.BRepBuilderAPI_Transform(body.shape, trsf, True, False)
        shape = op.Shape()
        faces = self.faces(shape)
        at, names = self.index(faces), [set() for _ in faces]
        for f, held in zip(self.faces(body.shape), body.names):
            i = at(op.ModifiedShape(f))
            if i >= 0:
                names[i] |= {f'{n}@{tag}' for n in held}
        return Body(shape, names)

    # references

    def find_face(self, ref):
        found = [i for i, n in enumerate(self.body.names) if ref['f'] in n] if self.body else []
        if not found:
            raise Failed('a face that was selected is no longer there')
        return [self.faces(self.body.shape)[i] for i in found]

    def sides(self):
        faces = self.faces(self.body.shape)
        edges = self.edges(self.body.shape)
        at, sides = self.index(edges), [[] for _ in edges]
        for i, f in enumerate(faces):
            for e in self.edges(f):
                k = at(e)
                if k >= 0 and i not in sides[k]:
                    sides[k].append(i)
        return faces, edges, sides

    def picked(self, refs):
        """[(edge, the two faces, ref)]. All edges between the two named faces, where the program takes the nearest one."""
        faces, edges, sides = self.sides()
        names, out, seen = self.body.names, [], set()
        for r in refs:
            if r['k'] == 'face':
                home = {i for i, n in enumerate(names) if r['f'] in n}
                found = [k for k, s in enumerate(sides) if len(s) == 2 and home & set(s)]
            else:
                a, b = r['f']
                found = [k for k, s in enumerate(sides) if len(s) == 2 and
                         (a in names[s[0]] and b in names[s[1]] or b in names[s[0]] and a in names[s[1]])]
            if not found:
                raise Failed('an edge that was selected is no longer there')
            out += [(edges[k], [faces[i] for i in sides[k]], [names[i] for i in sides[k]], r) for k in found if k not in seen]
            seen.update(found)
        return out

    def plane(self, ref):
        if isinstance(ref, str):
            if ref in PLANES:
                return PLANES[ref]
            if ref in self.planes:
                return self.planes[ref]
            raise Failed('the plane is not there')
        info = self.face_info(self.find_face(ref)[0])
        if info[0] != 'plane':
            raise Failed('the selected face is not flat')
        return frame_for(info[1], info[2])

    def axis(self, ref):
        if isinstance(ref, str) and ref in AXES:
            return (0., 0., 0.), AXES[ref]
        if isinstance(ref, dict) and ref['k'] == 'axis':
            return tuple(ref['o']), tuple(ref['d'])
        if isinstance(ref, dict) and ref['k'] == 'face':
            info = self.face_info(self.find_face(ref)[0])
            if info[0] not in ('plane', 'cylinder'):
                raise Failed('the selected face has no axis')
            return info[1], info[2]
        f = self.plane(ref)
        return f[0], f[3]

    # sketches

    def outlined(self, f, frame):
        """The sketch with the outline of a face drawn in it where it takes one over: the wire of that face with the length the rows give."""
        asked = [e for e in f['entities'] if e['type'] == 'outline' and not e.get('construction')]
        if not asked:
            return f
        out = [e for e in f['entities'] if e['type'] != 'outline']
        T = self.o.GeomAbs_CurveType

        def point(q):
            x, y = to2(frame, q)
            for e in out:
                if e['type'] == 'point' and math.hypot(e['x']-x, e['y']-y) < 1e-5:
                    return e['id']
            out.append(dict(id=f'o{len(out)}', type='point', x=x, y=y))
            return out[-1]['id']
        for e in asked:
            found = []
            for face in self.find_face(e['face']):
                if self.face_info(face)[0] != 'plane' or abs(abs(dot(self.face_info(face)[2], frame[3]))-1) > 1e-6:
                    raise Failed('the outline of a face that is not parallel to the sketch')
                for w in self.parts(face, 'WIRE'):
                    g = self.o.GProp_GProps()
                    self.o.BRepGProp.LinearProperties_s(w, g)
                    if abs(g.Mass()-e['length']) < 2e-3 or abs(g.Mass()-e['length']) < 1e-5*g.Mass():
                        found.append(w)
            if not found:
                raise Failed('no outline of the face has that length')
            for edge in self.edges(found[0]):
                c = self.o.BRepAdaptor_Curve(edge)
                a, b = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
                a, b = (a.X(), a.Y(), a.Z()), (b.X(), b.Y(), b.Z())
                name = f"{e['id']}_{len(out)}"
                if c.GetType() == T.GeomAbs_Line:
                    out.append(dict(id=name, type='line', p1=point(a), p2=point(b)))
                elif c.GetType() == T.GeomAbs_Circle:
                    k = c.Circle()
                    centre, way = k.Location(), k.Axis().Direction()
                    centre = centre.X(), centre.Y(), centre.Z()
                    if math.dist(a, b) < 1e-6:
                        out.append(dict(id=name, type='circle', c=point(centre), r=k.Radius()))
                    else:
                        if dot((way.X(), way.Y(), way.Z()), frame[3]) < 0:
                            a, b = b, a
                        out.append(dict(id=name, type='arc', c=point(centre), p1=point(a), p2=point(b)))
                else:
                    raise Failed('an outline that is neither straight nor round')
        return dict(f, entities=out)

    def spline(self, pieces, frame):
        """One curve from the Bezier pieces sketch197 gives for a native spline."""
        from OCP.GeomConvert import GeomConvert_CompCurveToBSplineCurve
        from OCP.Geom import Geom_BezierCurve
        from OCP.TColgp import TColgp_Array1OfPnt
        join = None
        for q in pieces:
            poles = TColgp_Array1OfPnt(1, len(q))
            for i, x in enumerate(q, 1):
                poles.SetValue(i, self.pnt(to3(frame, *x)))
            one = Geom_BezierCurve(poles)
            if join is None:
                join = GeomConvert_CompCurveToBSplineCurve(one)
            elif not join.Add(one, 1e-5, True):
                raise Failed('a spline does not join')
        return join.BSplineCurve()

    def wire(self, loop, frame, back=False):
        o, made = self.o, []
        put = lambda q: self.pnt(to3(frame, *q))

        def vertex(p):
            for q, v in made:
                if math.dist(p, q) < 1e-5:
                    return v
            made.append((p, o.BRepBuilderAPI_MakeVertex(put(p)).Vertex()))
            return made[-1][1]
        w, ids = o.BRepBuilderAPI_MakeWire(), []
        for kind, a, b, name, c, r, way in loop:
            if kind == 'circle':
                e = o.BRepBuilderAPI_MakeEdge(o.gp_Circ(o.gp_Ax2(put(c), self.dir(frame[3]), self.dir(frame[1])), r)).Edge()
            elif kind == 'line':
                e = o.BRepBuilderAPI_MakeEdge(vertex(a), vertex(b)).Edge()
            elif kind == 'spline':
                e = o.BRepBuilderAPI_MakeEdge(self.spline(c, frame), vertex(a if way > 0 else b), vertex(b if way > 0 else a)).Edge()
            else:
                s, t = (math.atan2(p[1]-c[1], p[0]-c[0]) for p in ((a, b) if way > 0 else (b, a)))
                m = s+((t-s) % (2*math.pi))/2
                mid = (c[0]+r*math.cos(m), c[1]+r*math.sin(m))
                e = o.BRepBuilderAPI_MakeEdge(o.GC_MakeArcOfCircle(put(a), put(mid), put(b)).Value(), vertex(a), vertex(b)).Edge()
            w.Add(e)
            ids.append((e, name))
        if not w.IsDone():
            raise Failed('the profile does not close')
        return w.Wire(), ids

    def face(self, region, frame):
        o, ids = self.o, []
        wire, held = self.wire(region[0], frame)
        ids += held
        f = o.BRepBuilderAPI_MakeFace(o.gp_Pln(self.pnt(frame[0]), self.dir(frame[3])), wire, True)
        for h in region[1]:
            wire, held = self.wire(h, frame)
            ids += held
            f.Add(self.cast('Wire', wire.Reversed()))
        if not f.IsDone():
            raise Failed('the profile cannot be filled')
        return f.Face(), ids

    def middle(self, edge):
        c = self.o.BRepAdaptor_Curve(edge)
        p = c.Value((c.FirstParameter()+c.LastParameter())/2)
        return p.X(), p.Y(), p.Z()

    def wall(self, region, frame, thin):
        """Faces between each outline of a region moved in and out. Its sides have no name of their own."""
        out = []
        for k, loop in enumerate((region[0], *region[1])):
            wire, _ = self.wire(loop, frame)
            made = []
            for far in (thin[1], -thin[0]) if k == 0 else (thin[0], -thin[1]):
                w = wire
                if far:
                    op = self.o.BRepOffsetAPI_MakeOffset(self.o.BRepBuilderAPI_MakeFace(wire, True).Face(), self.o.GeomAbs_JoinType.GeomAbs_Intersection)
                    op.Perform(far)
                    if not op.IsDone() or not self.parts(op.Shape(), 'WIRE'):
                        raise Failed('the wall is too thick for the profile')
                    w = self.parts(op.Shape(), 'WIRE')[0]
                made.append(self.o.BRepBuilderAPI_MakeFace(self.o.gp_Pln(self.pnt(frame[0]), self.dir(frame[3])), w, True).Face())
            big, small = made
            cut = self.boolean('Cut', Body(big, [set()]), [Body(small, [set()])], 'wall', empty=True)
            out += self.faces(cut.shape)
        return out

    def swept(self, sketch, frame, make, tag, full=False, thin=None):
        out = []
        pairs = [(f, []) for region in regions(sketch) for f in self.wall(region, frame, thin)] if thin else \
            [self.face(region, frame) for region in regions(sketch)]
        for face, ids in pairs:
            marks = [(self.middle(e), name) for e, name in ids]
            op = make(face)
            shape = op.Shape()
            faces = self.faces(shape)
            at, names = self.index(faces), [set() for _ in faces]
            for e in self.edges(face):
                if not marks:
                    break
                m = self.middle(e)
                name = min(marks, key=lambda q: math.dist(q[0], m))[1]
                for g in op.Generated(e):
                    i = at(g)
                    if i >= 0:
                        names[i].add(f'{tag}:side:{name}')
                        if '_' in tag:                      # one outline of a MultiPad
                            names[i].add(f"{tag.split('_')[0]}:side:{name}")
                if full:                                    # a full turn does not report the flat faces
                    for i, f in enumerate(faces):
                        if not names[i] and self.touches(f, m):
                            names[i].add(f'{tag}:side:{name}')
            for i, f in enumerate(faces):
                if not names[i]:
                    info = self.face_info(f)
                    low = info[0] == 'plane' and abs(dot(sub(info[1], frame[0]), frame[3])) < 1e-6
                    names[i].add(f'{tag}:{"low" if low else "high"}')
            if self.volume(shape) < 0:
                shape = shape.Reversed()
            out.append(Body(shape, names))
        return out

    def touches(self, face, p):
        from OCP.BRepExtrema import BRepExtrema_DistShapeShape
        d = BRepExtrema_DistShapeShape(self.o.BRepBuilderAPI_MakeVertex(self.pnt(p)).Vertex(), face)
        return d.Value() < 1e-6

    # features

    def far(self, frame, d=None):
        if not self.body:
            raise Failed('there is no solid yet to reach through')
        lo, hi = self.box(self.body.shape)
        c = [dot(sub((x, y, z), frame[0]), d or frame[3]) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        return min(c), max(c)

    def inner(self, shape, d):
        """Points inside the profile of a tool that runs along d: the middle of each triangle of one end."""
        self.o.BRepMesh_IncrementalMesh(shape, 0.1, False, 0.5)
        out = []
        for f in self.faces(shape):
            info = self.face_info(f)
            if info[0] == 'plane' and dot(info[2], d) < -0.999:
                where = self.o.TopLoc_Location()
                t = self.o.BRep_Tool.Triangulation_s(f, where)
                p = [t.Node(i+1).Transformed(where.Transformation()) for i in range(t.NbNodes())]
                for i in range(t.NbTriangles()):
                    q = [p[k-1] for k in t.Triangle(i+1).Get()]
                    out.append((sum(x.X() for x in q)/3, sum(x.Y() for x in q)/3, sum(x.Z() for x in q)/3))
        return out

    def nearest(self, tool, frame, d, sign, loose=False):
        """The part of a tool that the next wall ends: for a Pocket the first material in the way, for a Pad the free
        space up to it. A wall counts when it closes the whole profile, which is how CATIA's help puts it."""
        part = self.boolean('Common' if sign < 0 else 'Cut', tool, [self.body], 'next')
        along = lambda s: [dot(sub((x, y, z), frame[0]), d) for lo, hi in [self.box(s)]
                           for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        pieces, points = [], self.inner(tool.shape, d)
        at = self.index(self.faces(part.shape))
        for s in self.parts(part.shape, 'SOLID'):
            ray = self.o.IntCurvesFace_ShapeIntersector()
            ray.Load(s, 1e-6)

            def hit(p):
                ray.Perform(self.o.gp_Lin(self.pnt(p), self.dir(d)), -1e6, 1e6)
                return ray.NbPnt() > 0
            if loose or all(map(hit, points)):
                pieces.append((min(along(s)), Body(s, [part.names[at(f)] for f in self.faces(s)])))
        first = min((p for p, _ in pieces), default=0)
        return [b for p, b in pieces if p < first+1e-4]

    def prism(self, f, sign):
        sk, frame = self.sketches[f['sketch']]
        d = -sign if f.get('reverse') else sign
        one, two = f['limit1'], f['limit1'] if f.get('symmetric') else f['limit2']
        mode = lambda q: q.get('mode', 'dim')

        def reach(limit, way):
            if mode(limit) == 'dim':
                return limit['value']
            if mode(limit) != 'plane':
                lo, hi = self.far(frame)
                return max(0., hi if way > 0 else -lo)
            p = self.plane(limit['ref'])
            if abs(abs(dot(p[3], frame[3]))-1) > 1e-9:
                raise Failed('the limiting plane is not parallel to the sketch')
            return way*dot(sub(p[0], frame[0]), frame[3])+limit.get('value', 0)

        def tool(a, b, d):
            """The prism from a to b along the normal. Its ends are the start and the end of a feature that runs along d."""
            base = (add(frame[0], mul(frame[3], a)), *frame[1:])
            out = self.swept(sk, base, lambda face: self.o.BRepPrimAPI_MakePrism(face, self.vec(mul(frame[3], b-a)), False, True), f['id'], thin=f.get('thin'))
            ends = {f"{f['id']}:low": 'start' if d > 0 else 'end', f"{f['id']}:high": 'end' if d > 0 else 'start'}
            for t in out:
                t.names = [{f"{f['id']}:{ends[n]}" if n in ends else n for n in held} for held in t.names]
            return out
        if sign < 0 and mode(one) == 'last' and one.get('turns') and reach(one, d) < 1e-6:
            d = -d                                          # nothing lies ahead: CATIA cut the other way
            self.turned.append((f['id'], 'last', 'nothing ahead'))
        if {mode(one), mode(two)} & {'next', 'thru'}:
            out = []
            for limit, way in ((one, d), (two, -d)):
                best = []
                for w in (way, -way) if limit is one and sign < 0 and one.get('turns') else (way,):
                    size_ = reach(limit, w)
                    made = tool(*((0, size_) if w > 0 else (-size_, 0)), d) if size_ > 1e-6 else []
                    found = made
                    if mode(limit) in ('next', 'thru'):     # a side counts only when it closes every outline of the profile
                        each = [self.nearest(t, frame, mul(frame[3], w), sign) for t in made]
                        made = [q for t in each for q in t]
                        found = all(each) and each
                    best = made if found or w == way else best
                    if found and w != way:
                        self.turned.append((f['id'], mode(one), 'nothing ahead' if reach(limit, way) < 1e-6 else 'no wall ahead closes the profile'))
                    if found or mode(limit) == 'dim':
                        break
                out += best
            if f.get('outer'):                              # the wall is looked for outside the profile. Only the far end is built
                a, b = reach(one, d), reach(two, -d)
                return self.around(tool(*((-b, a) if d > 0 else (-a, b)), d), frame, *((-b, a) if d > 0 else (-a, b)), f['id'])
            if not out:                                     # nothing closes the whole profile. For a Pocket up to next CATIA then goes on to the last
                if sign > 0 or 'thru' not in (mode(one), mode(two)):
                    raise Failed('the next wall is not there')
                a, b = reach(one, d), reach(two, -d)
                if a+b < 1e-6 and one.get('turns'):
                    a = reach(one, -d)
                    d = -d
                    self.turned.append((f['id'], mode(one), 'nothing ahead'))
                if a+b < 1e-6:
                    raise Failed('the next wall is not there')
                return tool(*((-b, a) if d > 0 else (-a, b)), d)
            return out
        a, b = reach(one, d), reach(two, -d)
        a, b = (-b, a) if d > 0 else (-a, b)
        if 'plane' in (mode(one), mode(two)):
            if b <= a:                                      # a plane may lie on the other side. The whole feature turns, offset and second limit as well
                d = -d
                a, b = reach(one, d), reach(two, -d)
                a, b = (-b, a) if d > 0 else (-a, b)
                self.turned.append((f['id'], 'plane', 'the plane lies behind'))
        if b-a < 1e-6:
            raise Failed('the limits leave no thickness')
        return self.around(tool(a, b, d), frame, a, b, f['id']) if f.get('outer') else tool(a, b, d)

    def around(self, tools, frame, a, b, tag):
        """All the solid may hold between two heights, less the tools."""
        lo, hi = self.box(self.body.shape)
        far = 2*math.dist(lo, hi)+size(frame[0])
        corner = to3(frame, -far, -far, a)
        block = self.o.BRepPrimAPI_MakeBox(self.o.gp_Ax2(self.pnt(corner), self.dir(frame[3]), self.dir(frame[1])), 2*far, 2*far, b-a).Shape()
        block = Body(block, [{f'{tag}:out{i}'} for i, _ in enumerate(self.faces(block))])
        return [self.boolean('Cut', block, tools, tag)]

    def revolve(self, f):
        sk, frame = self.sketches[f['sketch']]
        if f['axis'] in ('H', 'V'):
            at, d = frame[0], frame[1 if f['axis'] == 'H' else 2]
        else:
            line = next((e for e in sk['entities'] if e['type'] == 'line' and (e['id'] == f['axis'] if f['axis'] else e.get('axis'))), None)
            if not line:
                raise Failed('the sketch has no axis')
            xy = {e['id']: (e['x'], e['y']) for e in sk['entities'] if e['type'] == 'point'}
            at, b = to3(frame, *xy[line['p1']]), to3(frame, *xy[line['p2']])
            d = unit(sub(b, at))
        ax = self.o.gp_Ax1(self.pnt(at), self.dir(d))
        one, two = f['angle1'], f['angle2']
        total = one+two
        if not 0 < total <= 360+1e-9:
            raise Failed('the angles add up to more than a full turn')
        full = total >= 360-1e-9
        if two and not full:
            k = d
            turn = lambda w: turned(w, k, math.radians(-two))
            frame = (add(at, turn(sub(frame[0], at))), *(turn(w) for w in frame[1:]))
        make = lambda face: self.o.BRepPrimAPI_MakeRevol(face, ax) if full else self.o.BRepPrimAPI_MakeRevol(face, ax, math.radians(total), False)
        out = self.swept(sk, frame, make, f['id'], full)
        word = {f"{f['id']}:low": f"{f['id']}:start", f"{f['id']}:high": f"{f['id']}:end"}
        for t in out:
            t.names = [{word.get(n, n) for n in held} for held in t.names]
        return out

    def drill(self, f):
        sk, frame = self.sketches[f['sketch']]
        d = mul(frame[3], 1 if f.get('reverse') else -1)
        centres = [(e['x'], e['y']) for e in sk['entities'] if e['type'] == 'point' and e.get('hole')]
        mode, r = f['limit'].get('mode', 'dim'), f['diameter']/2
        if mode == 'dim':
            depth = f['limit']['value']
        elif mode == 'plane':
            p = self.plane(f['limit']['ref'])
            if abs(abs(dot(p[3], d))-1) > 1e-9:
                raise Failed('the limiting plane is not parallel to the sketch')
            depth = dot(sub(p[0], frame[0]), d)+f['limit'].get('value', 0)
        else:
            if f['limit'].get('turns') and self.far(frame, d)[1] < 1e-6:     # as for a Pocket: nothing ahead, so the other way
                d = mul(d, -1)
                self.turned.append((f['id'], mode, 'nothing ahead'))
            depth = max(1., self.far(frame, d)[1]+1)
        tip = f.get('bottom') == 'v' and mode == 'dim'
        kind, hd = f.get('holeType', 'simple'), f.get('headDepth', 0)
        half = math.tan(math.radians(f.get('headAngle', 90)/2))
        if not (r > 0 and depth > 0):
            raise Failed('the hole has no size')
        top = [(0, 0), (r, 0)]
        if kind == 'counterbored':
            top = [(0, 0), (f['headDiameter']/2, 0), (f['headDiameter']/2, hd), (r, hd)]
        if kind == 'countersunk':
            top = [(0, 0), (r+hd*half, 0), (r, hd)]
        if kind == 'counterdrilled':
            top = [(0, 0), (f['headDiameter']/2, 0), (f['headDiameter']/2, hd), (r, hd+(f['headDiameter']/2-r)/half)]
        if top[-1][1] >= depth:
            raise Failed('the head has to be shorter than the hole')
        pts = [*top, (r, depth), (0, depth+(r/math.tan(math.radians(f['bottomAngle']/2)) if tip else 0))]
        out = []
        for c in centres:
            at = to3(frame, *c)
            x = unit(cross(d, (1., 0., 0.) if abs(d[0]) < 0.9 else (0., 1., 0.)))
            put = lambda q: self.pnt(add(add(at, mul(x, q[0])), mul(d, q[1])))
            w = self.o.BRepBuilderAPI_MakeWire()
            for p, q in zip(pts, pts[1:]+pts[:1]):
                w.Add(self.o.BRepBuilderAPI_MakeEdge(put(p), put(q)).Edge())
            face = self.o.BRepBuilderAPI_MakeFace(w.Wire(), True).Face()
            shape = self.o.BRepPrimAPI_MakeRevol(face, self.o.gp_Ax1(self.pnt(at), self.dir(d))).Shape()
            if self.volume(shape) < 0:
                shape = shape.Reversed()
            body = Body(shape, [{f"{f['id']}:{i}"} for i, _ in enumerate(self.faces(shape))])
            for i, q in enumerate(self.faces(shape)):
                info = self.face_info(q)
                if info[0] == 'cylinder':
                    body.names[i].add(f"{f['id']}:{'wall' if abs(self.o.BRepAdaptor_Surface(q).Cylinder().Radius()-r) < 1e-7 else 'head'}:1")
                elif info[0] == 'cone':
                    body.names[i].add(f"{f['id']}:sink:1")
                elif abs(dot(sub(info[1], at), d)-hd) < 1e-6 and hd:
                    body.names[i].add(f"{f['id']}:seat:1")
            kept = (self.nearest(body, (at,), d, -1) or self.nearest(body, (at,), d, -1, True)) if mode in ('next', 'thru') else [body]
            if kept and mode in ('next', 'thru'):           # what a pattern copies is round up to the wall, not cut to the shape of it
                lo, hi = self.box(kept[0].shape)
                end = max(dot(sub((x, y, z), at), d) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2]))
                block = self.half((add(at, mul(d, end)), x, cross(d, x), d), 1, 'wall')
                self.round.setdefault(f['id'], []).append(self.boolean('Cut', body, [block], f['id']))
            out += kept
        if not out:
            raise Failed('the next wall is not there')
        self.anchor[f['id']] = to3(frame, *centres[0])
        return out

    def put(self, f, tools, sign):
        self.tools[f['id']], self.home[f['id']] = (tools, sign), self.at
        if not self.body and sign < 0 and self.at != 'main':
            self.hollow = True                              # a body that starts with a cut is the cut. What joins it says what it does
        if self.hollow:
            sign = -sign
        if sign > 0:
            self.body = self.boolean('Fuse', self.body or tools[0], tools if self.body else tools[1:], f['id']) \
                if self.body or len(tools) > 1 else tools[0]
        else:
            if not self.body:
                raise Failed('there is no solid yet')
            self.body = self.boolean('Cut', self.body, tools, f['id'])

    def repeat(self, f, moves):
        """moves: [(place, transformation)]."""
        moves = [(k, t) for k, t in moves if k not in f.get('skip', ())]
        if not self.body:
            raise Failed('there is no solid yet')
        if not f['features']:
            self.body = self.boolean('Fuse', self.body, [self.moved(self.body, t, f"{f['id']}.{k}") for k, t in moves], f['id'])
            return
        made = []
        for fid in f['features']:
            if fid in self.change:                          # a fillet or chamfer: what it took away, and what it added
                for a, b, sign in ((*self.change[fid], -1), (*self.change[fid][::-1], 1)):
                    made_ = self.boolean('Cut', a, [b], f['id'], empty=True)
                    bits = [Body(s, [set() for _ in self.faces(s)]) for s in self.parts(made_.shape, 'SOLID') if self.volume(s) > 1e-9]
                    copies = [self.moved(q, t, f"{f['id']}.{k}") for k, t in moves for q in bits]
                    if copies:
                        self.body = self.boolean('Fuse' if (sign > 0) != self.hollow else 'Cut', self.body, copies, f['id'])
                continue
            if fid not in self.tools:
                raise Failed('only features with a tool of their own can be repeated')
            tools, sign = self.tools[fid]
            tools = self.round.get(fid, tools)
            copies = [self.moved(b, t, f"{f['id']}.{k}") for k, t in moves for b in tools]
            if copies:
                self.body = self.boolean('Fuse' if (sign > 0) != self.hollow else 'Cut', self.body, copies, f['id'])
            made += copies
        if len(f['features']) == 1 and f['features'][0] in self.tools:
            tools, sign = self.tools[f['features'][0]]      # a pattern of a pattern repeats the first one's seed too
            self.tools[f['id']], self.home[f['id']] = ([*tools, *made], sign), self.at

    def half(self, frame, side, tag):
        """All the body may hold on one side of a plane."""
        lo, hi = self.box(self.body.shape)
        far = 2*math.dist(lo, hi)+size(sub(mul(add(lo, hi), .5), frame[0]))
        corner = to3(frame, -far, -far, 0. if side > 0 else -far)
        block = self.o.BRepPrimAPI_MakeBox(self.o.gp_Ax2(self.pnt(corner), self.dir(frame[3]), self.dir(frame[1])), 2*far, 2*far, far).Shape()
        return Body(block, [{f'{tag}:cut'} for _ in self.faces(block)])

    def sweep(self, f):
        """A profile along a path, as kernel.js does it."""
        (sk, frame), (path, home) = self.sketches[f['sketch']], self.sketches[f['path']]
        spine, _ = self.wire(chain(path), home)
        out = []
        for outer, holes in regions(sk):
            made = []
            for loop in (outer, *holes):
                op = self.o.BRepOffsetAPI_MakePipeShell(spine)
                op.SetMode(self.dir(home[3]))
                op.SetTransitionMode(self.o.BRepBuilderAPI_TransitionMode.BRepBuilderAPI_RightCorner)
                op.Add(self.wire(loop, frame)[0], False, False)
                op.Build()
                if not op.IsDone() or not op.MakeSolid():
                    raise Failed('the sweep does not close to a solid')
                shape = op.Shape()
                made.append(shape.Reversed() if self.volume(shape) < 0 else shape)
            body = Body(made[0], [{f"{f['id']}:{i}"} for i, _ in enumerate(self.faces(made[0]))])
            if holes:
                body = self.boolean('Cut', body, [Body(m, [{f"{f['id']}:in{k}:{i}"} for i, _ in enumerate(self.faces(m))]) for k, m in enumerate(made[1:])], f['id'])
            out.append(body)
        return out

    def places(self, f):
        """Moves from the place of the first feature to each point, along the plane of the sketch."""
        sk, frame = self.sketches[f['sketch']]
        if f['features'][0] not in self.tools:
            raise Failed('only features with a tool of their own can be repeated')
        g = self.o.GProp_GProps()
        for t in self.tools[f['features'][0]][0]:
            self.o.BRepGProp.VolumeProperties_s(t.shape, g)
            break
        c = g.CentreOfMass()
        here = self.anchor.get(f['features'][0], (c.X(), c.Y(), c.Z()))
        out = []
        for e in sk['entities']:
            if e['type'] == 'point' and e.get('hole'):
                w = sub(to3(frame, e['x'], e['y']), here)
                w = sub(w, mul(frame[3], dot(w, frame[3])))
                t = self.o.gp_Trsf()
                t.SetTranslation(self.vec(w))
                out.append((len(out)+1, t))
        return out

    def shell(self, f):
        """Walls inside, outside or both, open at the named faces."""
        faces = self.faces(self.body.shape)
        found = [i for i, n in enumerate(self.body.names) if any(r['f'] in n for r in f['faces'])]
        if any(not any(r['f'] in n for n in self.body.names) for r in f['faces']):
            raise Failed('a face that was selected is no longer there')

        size_ = self.volume(self.body.shape)

        def skin(offset):
            for join in ('GeomAbs_Intersection', 'GeomAbs_Arc'):
                op = self.o.BRepOffsetAPI_MakeThickSolid()
                try:
                    op.MakeThickSolidByJoin(self.body.shape, self.list([faces[i] for i in found]), offset, 1e-4, self.o.BRepOffset_Mode.BRepOffset_Skin,
                                            False, False, getattr(self.o.GeomAbs_JoinType, join), False)
                    op.Build()
                    shape = op.Shape() if op.IsDone() else None
                except Exception:                           # OCCT raises many kinds
                    shape = None
                if shape is not None and not shape.IsNull() and self.parts(shape, 'SOLID') and \
                        abs(self.volume(shape)) > 1e-9 and abs(abs(self.volume(shape))-size_) > 1e-9*size_:
                    return self.named(op, shape.Reversed() if self.volume(shape) < 0 else shape, [self.body], f['id'])
            raise Failed('the wall is too thick for this shape')
        made = skin(-f['thickness']) if f['thickness'] else None
        if f.get('outside'):
            out = skin(f['outside'])
            made = self.boolean('Fuse', made, [out], f['id']) if made else out
        self.body = made

    def draft(self, f):
        p = self.plane(f['neutral'])
        pull = self.plane(f['pull'])[3] if f.get('pull') else p[3]
        op = self.o.BRepOffsetAPI_DraftAngle(self.body.shape)
        for r in f['faces']:
            for face in self.find_face(r):
                op.Add(face, self.dir(pull), math.radians(-f['angle'] if f.get('reverse') else f['angle']), self.o.gp_Pln(self.pnt(p[0]), self.dir(p[3])), True)
                if not op.AddDone():
                    raise Failed('this face cannot be drafted from that plane')
        try:
            op.Build()
        except Exception:
            raise Failed('the draft does not fit') from None
        if not op.IsDone():
            raise Failed('the draft does not fit')
        shape = op.Shape()
        faces = self.faces(shape)
        at, names = self.index(faces), [set() for _ in faces]
        for face, held in zip(self.faces(self.body.shape), self.body.names):
            i = at(op.ModifiedShape(face))
            if i >= 0:
                names[i] |= held
        self.body = Body(shape, [n or {f"{f['id']}:{i}"} for i, n in enumerate(names)])

    def dress(self, f):
        """A fillet or chamfer on all its edges at once. Where OCCT cannot, a trace smaller, for two that touch leave no
        face between them, then one edge after the other, then for a chamfer the wedge itself."""
        before, picked = self.body, self.picked(f['edges'])

        def op_for(some, less):
            if f['type'] == 'fillet':
                op = self.o.BRepFilletAPI_MakeFillet(self.body.shape)
                for e, *_ in some:
                    op.Add(f['radius']*(1-less), e)
                return op
            op, one = self.o.BRepFilletAPI_MakeChamfer(self.body.shape), f['length']*(1-less)
            for e, faces, names, ref in some:
                home = faces[self.leading(ref, names)]
                if f['mode'] == 'lengths':
                    op.Add(one, f['length2']*(1-less), e, home)
                else:                                       # kernel.js takes length times tangent: right for square edges only
                    op.AddDA(one, math.radians(f['angle']), e, home)
            return op

        def attempt(some, less):
            try:
                self.dressed(op_for(some, less), f['id'])
                return True
            except Failed:
                return False
            except Exception:                               # OCCT raises many kinds
                return False
        for less in (0, 1e-6):
            if attempt(picked, less):
                if less:
                    self.slack.append(f['id'])
                break
        else:
            self.slack.append(f['id'])
            middle, left = [(self.middle(e), r, names) for e, _, names, r in picked], None
            for turn in (middle, middle[::-1]):
                self.body, left = before, []
                for at, r, names in turn:
                    try:
                        found = self.picked([r])
                    except Failed:
                        continue                            # taken along by a neighbour that runs on into it
                    here = min(found, key=lambda q: math.dist(self.middle(q[0]), at))
                    if not any(attempt([here], less) for less in (0, 1e-6)) and not (f['type'] == 'chamfer' and self.wedge(f, here)):
                        left.append(r)
                if not left:
                    break
            if left:
                self.body = before
                raise Failed('the size does not fit on these edges')
        if f['type'] == 'chamfer':
            self.corners(f, before, picked)
        self.change[f['id']] = before, self.body

    def leading(self, ref, names):
        """Which of the two faces of an edge the first length lies on: one that `first` names, or the one beside that which `second` names."""
        if 'second' in ref:
            return 0 if names[1] & set(ref['second']) else 1
        return 1 if names[1] & set(ref.get('first', ())) else 0

    def corners(self, f, before, picked):
        """Where three even chamfers meet at a square corner CATIA runs them on until they meet in a point, half the length
        from each face. OCCT cuts the corner off flat below that, so the small pyramid is put back."""
        if f['mode'] == 'lengths' and abs(f['length']-f['length2']) > 1e-9 or f['mode'] != 'lengths' and abs(f['angle']-45) > 1e-9:
            return
        at, one, back = [], f['length'], []
        for e, *_ in picked:
            c = self.o.BRepAdaptor_Curve(e)
            if c.GetType() == self.o.GeomAbs_CurveType.GeomAbs_Line:
                a, b = (c.Value(t) for t in (c.FirstParameter(), c.LastParameter()))
                a, b = (a.X(), a.Y(), a.Z()), (b.X(), b.Y(), b.Z())
                at += [(a, unit(sub(b, a))), (b, unit(sub(a, b)))]
        while at:
            p = at[0][0]
            ways = [d for q, d in at if math.dist(p, q) < 1e-6]
            at = [(q, d) for q, d in at if math.dist(p, q) >= 1e-6]
            if len(ways) != 3 or max(abs(dot(ways[i], ways[j])) for i, j in ((0, 1), (1, 2), (0, 2))) > 1e-6:
                continue
            put = lambda *k: self.pnt(add(p, add(add(mul(ways[0], k[0]*one), mul(ways[1], k[1]*one)), mul(ways[2], k[2]*one))))
            where = put(.25, .25, .25)
            if self.o.BRepClass3d_SolidClassifier(before.shape, where, 1e-7).State() != self.o.TopAbs_State.TopAbs_IN:
                continue
            tips = put(1, 1, 0), put(1, 0, 1), put(0, 1, 1), put(.5, .5, .5)
            sew = self.o.BRepBuilderAPI_Sewing(1e-6)
            for t in ((0, 1, 2), (0, 1, 3), (1, 2, 3), (0, 2, 3)):
                w = self.o.BRepBuilderAPI_MakePolygon(*[tips[i] for i in t], True).Wire()
                sew.Add(self.o.BRepBuilderAPI_MakeFace(w, True).Face())
            sew.Perform()
            shape = self.o.BRepBuilderAPI_MakeSolid(self.parts(sew.SewedShape(), 'SHELL')[0]).Solid()
            back.append(Body(shape.Reversed() if self.volume(shape) < 0 else shape, [set() for _ in range(4)]))
        if back:
            try:
                self.body = self.boolean('Fuse', self.body, back, f['id'])
            except Failed:
                pass

    def wedge(self, f, picked):
        """A chamfer cut with a wedge of its own: a straight edge of two flat faces, or the rim of a round one."""
        e, faces, names, ref = picked
        c, info = self.o.BRepAdaptor_Curve(e), [self.face_info(q) for q in faces]
        first = self.leading(ref, names)
        one = f['length']
        T = self.o.GeomAbs_CurveType
        a, b = c.Value(c.FirstParameter()), c.Value(c.LastParameter())
        a, b = (a.X(), a.Y(), a.Z()), (b.X(), b.Y(), b.Z())
        if c.GetType() == T.GeomAbs_Line and info[0][0] == info[1][0] == 'plane':
            along = unit(sub(b, a))
            n = info[first][2], info[1-first][2]
            ways = [unit(cross(n[0], along)), unit(cross(n[1], along))]
            ways = [w if dot(w, sub(self.inside_of(q, a, b), a)) > 0 else mul(w, -1) for w, q in zip(ways, (faces[first], faces[1-first]))]
            sweep = lambda face: self.o.BRepPrimAPI_MakePrism(face, self.vec(sub(b, a)), False, True)
            axis = along
        elif c.GetType() == T.GeomAbs_Circle and {info[0][0], info[1][0]} == {'plane', 'cylinder'}:
            k = c.Circle()
            o, axis = (k.Location().X(), k.Location().Y(), k.Location().Z()), (k.Axis().Direction().X(), k.Axis().Direction().Y(), k.Axis().Direction().Z())
            if math.dist(a, b) > 1e-6:
                return False
            out = unit(sub(a, o))
            ways = []
            for i in (first, 1-first):
                if info[i][0] == 'plane':
                    lo, hi = self.box(faces[i])
                    g = self.o.GProp_GProps()
                    self.o.BRepGProp.SurfaceProperties_s(faces[i], g)
                    ways.append(out if g.Mass() > math.pi*k.Radius()**2+1e-6 or max(y-x for x, y in zip(lo, hi)) > 2*k.Radius()+1e-6 else mul(out, -1))
                else:
                    m = self.inside_of(faces[i], a, a)
                    ways.append(axis if dot(sub(m, o), axis) > 0 else mul(axis, -1))
            ax = self.o.gp_Ax1(self.pnt(o), self.dir(axis))
            sweep = lambda face: self.o.BRepPrimAPI_MakeRevol(face, ax)
        else:
            return False
        if f['mode'] == 'lengths':
            two = f['length2']
        else:
            full = math.acos(max(-1, min(1, dot(*ways))))
            two = one*math.sin(math.radians(f['angle']))/math.sin(math.pi-full-math.radians(f['angle']))
        if two <= 0:
            return False
        p, q = add(a, mul(ways[0], one)), add(a, mul(ways[1], two))
        w = self.o.BRepBuilderAPI_MakeWire()
        for x, y in ((a, p), (p, q), (q, a)):
            w.Add(self.o.BRepBuilderAPI_MakeEdge(self.pnt(x), self.pnt(y)).Edge())
        shape = sweep(self.o.BRepBuilderAPI_MakeFace(w.Wire(), True).Face()).Shape()
        if self.volume(shape) < 0:
            shape = shape.Reversed()
        mid = mul(add(add(a, p), q), 1/3)
        if c.GetType() == T.GeomAbs_Line:
            mid = add(mid, mul(sub(b, a), .5))
        full = self.o.BRepClass3d_SolidClassifier(self.body.shape, self.pnt(mid), 1e-7).State() == self.o.TopAbs_State.TopAbs_IN
        tool = Body(shape, [{f"{f['id'].split('_')[0]}:({'|'.join(sorted((x, y)))})" for x in names[0] for y in names[1]} if self.holds(t, p, q) else set()
                            for t in self.faces(shape)])
        try:
            self.body = self.boolean('Cut' if full else 'Fuse', self.body, [tool], f['id'])
        except Failed:
            return False
        return True

    def holds(self, face, p, q):
        return self.touches(face, mul(add(p, q), .5))

    def inside_of(self, face, a, b):
        """A point of a face away from one of its edges: the corner of its triangles that lies furthest from it."""
        self.o.BRepMesh_IncrementalMesh(face, 0.5, False, 0.5)
        where = self.o.TopLoc_Location()
        t = self.o.BRep_Tool.Triangulation_s(face, where)
        p = [t.Node(i+1).Transformed(where.Transformation()) for i in range(t.NbNodes())]
        mid = [tuple(sum(getattr(p[k-1], c)() for k in t.Triangle(i+1).Get())/3 for c in 'XYZ') for i in range(t.NbTriangles())]
        if a == b:
            return max(mid, key=lambda m: math.dist(m, a))
        d = unit(sub(b, a))
        return max(mid, key=lambda m: size(cross(sub(m, a), d)))

    def dressed(self, op, tag):
        faces, edges, sides = self.sides()
        before = self.body
        try:
            op.Build()
        except Exception:
            raise Failed('the size does not fit on these edges') from None
        if not op.IsDone():
            raise Failed('the size does not fit on these edges')
        shape = op.Shape()
        if not self.parts(shape, 'SOLID') or not self.volume(shape) > 0:
            raise Failed('the result is not a solid')
        new = self.faces(shape)
        at, names = self.index(new), [set() for _ in new]
        for f, held in zip(faces, before.names):
            for k in list(op.Modified(f)) or ([] if op.IsDeleted(f) else [f]):
                if at(k) >= 0:
                    names[at(k)] |= held
        for e, s in zip(edges, sides):
            for g in op.Generated(e):
                i = at(g)
                if i >= 0 and len(s) == 2:
                    names[i] |= {f'{tag.split("_")[0]}:({"|".join(sorted((a, b)))})' for a in before.names[s[0]] for b in before.names[s[1]]}
        self.body = Body(shape, [n or {f'{tag}:{i}'} for i, n in enumerate(names)])

    def apply(self, f):
        o, kind = self.o, f['type']
        if kind == 'plane':
            if f['mode'] == 'angle':
                p, (at, d) = self.plane(f['ref']), self.axis(f['axis'])
                self.planes[f['id']] = frame_for(at, turned(p[3], d, math.radians(f['angle'])))
            else:
                p = self.plane(f['ref'])
                self.planes[f['id']] = (add(p[0], mul(p[3], f['offset'])), *p[1:])
        elif kind == 'sketch':
            frame = self.plane(f['support'])
            self.sketches[f['id']] = self.outlined(f, frame), frame
        elif kind in ('pad', 'pocket'):
            sign = 1 if kind == 'pad' else -1
            self.put(f, self.prism(f, sign), sign)
        elif kind in ('shaft', 'groove'):
            self.put(f, self.revolve(f), 1 if kind == 'shaft' else -1)
        elif kind == 'hole':
            self.put(f, self.drill(f), -1)
        elif kind == 'mirror':
            p, t = self.plane(f['plane']), o.gp_Trsf()
            t.SetMirror(o.gp_Ax2(self.pnt(p[0]), self.dir(p[3])))
            self.repeat(f, [(1, t)])
        elif kind == 'rectpattern':
            way = [(mul(self.axis(f[f'dir{k}'])[1], -1 if f.get(f'flip{k}') else 1), f[f'count{k}'], f[f'step{k}'])
                   if f.get(f'dir{k}') and f[f'count{k}'] > 1 else ((0., 0., 0.), 1, 0) for k in (1, 2)]
            moves, home = [], [f.get(f'at{k}', 1)-1 for k in (1, 2)]
            for j in range(-home[1], way[1][1]-home[1]):
                for i in range(-home[0], way[0][1]-home[0]):
                    if i or j:
                        t = o.gp_Trsf()
                        t.SetTranslation(self.vec(add(mul(way[0][0], i*way[0][2]), mul(way[1][0], j*way[1][2]))))
                        moves.append((i+j*way[0][1], t))
            self.repeat(f, moves)
        elif kind == 'circpattern':
            at, d = self.axis(f['axis'])
            moves = []
            for i in range(1, f['count']):
                t = o.gp_Trsf()
                t.SetRotation(o.gp_Ax1(self.pnt(at), self.dir(d)), math.radians(i*f['angle']))
                moves.append((i, t))
            self.repeat(f, moves)
        elif kind in DRESS_UP:
            self.dress(f)
        elif kind == 'body':
            self.before.append((self.at, self.body, self.hollow))
            self.at, self.body, self.hollow = f['id'], None, False
        elif kind in ('booladd', 'boolremove', 'boolintersect'):
            if f['body'] != self.at or not self.body:
                raise Failed('the body to take is empty')
            tool = self.body
            self.at, self.body, self.hollow = self.before.pop()
            if self.body:
                kind = dict(booladd='Fuse', boolremove='Cut', boolintersect='Common')[kind]
                if self.hollow and kind != 'Common':
                    kind = 'Cut' if kind == 'Fuse' else 'Fuse'
                self.body = self.boolean(kind, self.body, [tool], f['id'])
            elif kind == 'booladd':
                self.body = tool
            elif kind == 'boolremove' and self.at != 'main':
                self.body, self.hollow = tool, True
            else:
                raise Failed('the body to work on is empty')
        elif kind in ('rib', 'slot'):
            self.put(f, self.sweep(f), 1 if kind == 'rib' else -1)
        elif kind == 'userpattern':
            self.repeat(f, self.places(f))
        elif kind == 'shell':
            self.shell(f)
        elif kind == 'split':
            p = self.plane(f['plane'])
            self.body = self.boolean('Cut', self.body, [self.half(p, 1 if f.get('reverse') else -1, f['id'])], f['id'])
        elif kind == 'draft':
            self.draft(f)
        elif kind == 'thickness':
            tools = []
            for r in f['faces']:
                for face in self.find_face(r):
                    info = self.face_info(face)
                    if info[0] != 'plane':
                        raise Failed('only flat faces can be thickened')
                    shape = o.BRepPrimAPI_MakePrism(face, self.vec(mul(info[2], f['thickness'])), True, True).Shape()
                    tools.append(Body(shape.Reversed() if self.volume(shape) < 0 else shape,
                                      [{f"{f['id']}:{len(tools)}:{i}"} for i, _ in enumerate(self.faces(shape))]))
            self.body = self.boolean('Fuse' if f['thickness'] > 0 else 'Cut', self.body, tools, f['id'])
        elif kind in MOVES.values():
            t = o.gp_Trsf()
            if kind == 'translate':
                t.SetTranslation(self.vec((f['dx'], f['dy'], f['dz'])))
            elif kind == 'rotate':
                at, d = self.axis(f['axis'])
                t.SetRotation(o.gp_Ax1(self.pnt(at), self.dir(d)), math.radians(f['angle']))
            elif kind == 'symmetry':
                p = self.plane(f['plane'])
                t.SetMirror(o.gp_Ax2(self.pnt(p[0]), self.dir(p[3])))
            else:
                t.SetScale(self.pnt(f.get('at', (0, 0, 0))), f['ratio'])
            self.body = self.moved(self.body, t, f['id'])
            self.body.names = [{n.removesuffix('@'+f['id']) for n in held} for held in self.body.names]
            if self.volume(self.body.shape) < 0:
                self.body.shape = self.body.shape.Reversed()
            for k, (tools, sign) in list(self.tools.items()):       # what later features repeat moves along
                if self.home[k] == self.at:
                    self.tools[k] = [self.moved(b, t, f['id']) for b in tools], sign
        else:
            raise Failed(f'unknown feature {kind}')

    def build(self, doc, upto=None):
        """The solid of a document. Every feature has to build, unlike in the program, which goes on without it."""
        for f in doc['features'][:upto]:
            if f.get('suppressed'):
                continue
            try:
                self.apply(f)
            except Failed as why:
                raise Failed(f"{f['type']}: {why}") from None
            except Exception as why:                        # OCCT raises many kinds
                raise Failed(f"{f['type']}: {type(why).__name__} {str(why)[:60]}") from None
            if self.body and f['type'] not in ('plane', 'sketch', 'body'):
                self.steps.append((f['id'], f['type'], self.body))
                self.step_in[f['id']] = self.at
        self.bodies = {k: b for k, b, _ in [*self.before, (self.at, self.body, self.hollow)] if b}
        return self.whole()

    def whole(self, only=None):
        """The solid, or the solids of several bodies side by side. They are not joined."""
        found = [b.shape for k, b in self.bodies.items() if only is None or k in only]
        if not found:
            raise Failed('no solid')
        if len(found) == 1:
            return found[0]
        out, make = self.o.TopoDS_Compound(), self.o.BRep_Builder()
        make.MakeCompound(out)
        for shape in found:
            make.Add(out, shape)
        return out


def nested(sketch):
    """Closed outlines, the largest first: (area, [(kind, a, b, id, centre, radius, way)], points, the outlines around it)."""
    at = {e['id']: (e['x'], e['y']) for e in sketch['entities'] if e['type'] == 'point'}
    loops, left = [], []
    for e in sketch['entities']:
        if e['type'] == 'point' or e.get('construction') or e.get('axis'):
            continue
        if e['type'] == 'circle':
            loops.append([('circle', None, None, e['id'], at[e['c']], e['r'], 1)])
        elif e['type'] == 'line':
            left.append(('line', at[e['p1']], at[e['p2']], e['id'], None, None, 1))
        elif e['type'] == 'spline':
            pts = [at[q] for q in e['pts']]
            left.append(('spline', pts[0], pts[-1], e['id'], e.get('bezier') or pts, None, 1))
        elif e['type'] == 'outline':
            raise Failed('the outline of a face is known to the builder only')
        else:
            left.append(('arc', at[e['p1']], at[e['p2']], e['id'], at[e['c']], math.dist(at[e['c']], at[e['p1']]), 1))
    if not loops and not left:
        raise Failed('the sketch holds no profile')
    close = lambda p, q: math.dist(p, q) < 1e-5
    flip = lambda c: (c[0], c[2], c[1], *c[3:6], -c[6])
    tips = [p for c in left for p in c[1:3]]
    if any(sum(close(p, q) for q in tips) > 2 for p in tips):
        raise Failed('more than two curves meet')
    while left:
        chain = [left.pop()]
        grown = True
        while grown and not close(chain[-1][2], chain[0][1]):
            grown = False
            for i, c in enumerate(left):
                if close(c[1], chain[-1][2]) or close(c[2], chain[-1][2]):
                    chain.append(c if close(c[1], chain[-1][2]) else flip(c))
                    left.pop(i)
                    grown = True
                    break
        if not close(chain[-1][2], chain[0][1]):
            raise Failed('the profile is open')
        loops.append(chain)
    rows = []
    for loop in loops:
        poly = [p for c in loop for p in sampled(c)]
        area = sum(a[0]*b[1]-a[1]*b[0] for a, b in zip(poly, poly[1:]+poly[:1]))/2
        if area < 0:
            loop = [flip(c) for c in reversed(loop)]
        if abs(area) > 1e-9:
            rows.append((abs(area), loop, poly))
    rows.sort(key=lambda r: -r[0])
    return [(*r, [k for k in range(i) if inside(r[2][0], rows[k][2])]) for i, r in enumerate(rows)]


def regions(sketch):
    """[(outer, holes)] of curves, as profile.js nests them."""
    rows = nested(sketch)
    return [(r[1], [q[1] for q in rows if len(q[3]) == len(r[3])+1 and i in q[3]]) for i, r in enumerate(rows) if len(r[3]) % 2 == 0]


def chain(sketch):
    """The one connected curve of a path, in order."""
    at = {e['id']: (e['x'], e['y']) for e in sketch['entities'] if e['type'] == 'point'}
    left = []
    for e in sketch['entities']:
        if e['type'] == 'point' or e.get('construction') or e.get('axis'):
            continue
        if e['type'] == 'circle':
            left.append(('circle', None, None, e['id'], at[e['c']], e['r'], 1))
        elif e['type'] == 'line':
            left.append(('line', at[e['p1']], at[e['p2']], e['id'], None, None, 1))
        elif e['type'] == 'spline':
            left.append(('spline', at[e['pts'][0]], at[e['pts'][-1]], e['id'], e['bezier'], None, 1))
        else:
            left.append(('arc', at[e['p1']], at[e['p2']], e['id'], at[e['c']], math.dist(at[e['c']], at[e['p1']]), 1))
    if not left:
        raise Failed('the path is empty')
    out = [left.pop(0)]
    if out[0][0] == 'circle':
        if left:
            raise Failed('the path is not one curve')
        return out
    close = lambda p, q: math.dist(p, q) < 1e-5
    flip = lambda c: (c[0], c[2], c[1], *c[3:6], -c[6])
    while left:
        for i, c in enumerate(left):
            if c[0] == 'circle':
                continue
            if close(c[1], out[-1][2]) or close(c[2], out[-1][2]):
                out.append(c if close(c[1], out[-1][2]) else flip(c))
            elif close(c[1], out[0][1]) or close(c[2], out[0][1]):
                out.insert(0, c if close(c[2], out[0][1]) else flip(c))
            else:
                continue
            left.pop(i)
            break
        else:
            raise Failed('the path is not one curve')
    return out


def sampled(c, n=24):
    kind, a, b, _, m, r, way = c
    if kind == 'line':
        return [a]
    if kind == 'circle':
        return [(m[0]+r*math.cos(math.pi*i/n), m[1]+r*math.sin(math.pi*i/n)) for i in range(2*n)][::way]
    if kind == 'spline':
        from tools.sketch197 import along
        return [along(q, i/8) for q in m for i in range(8)] if way > 0 else [along(q, 1-i/8) for q in reversed(m) for i in range(8)]
    s, t = (math.atan2(p[1]-m[1], p[0]-m[0]) for p in (a, b))
    sweep = (t-s) % (2*math.pi) if way > 0 else -((s-t) % (2*math.pi))
    return [(m[0]+r*math.cos(s+sweep*i/n), m[1]+r*math.sin(s+sweep*i/n)) for i in range(n)]


def inside(p, poly):
    c = False
    for (a, b), (u, v) in zip(poly, poly[-1:]+poly[:-1]):
        if (b > p[1]) != (v > p[1]) and p[0] < (u-a)*(p[1]-b)/(v-b)+a:
            c = not c
    return c


# ---------------------------------------------------------------- the stored geometry and the comparison

def stored(raw):
    """(points, triangles, quality, closed) of the display mesh, read by catpart-parser (requirements.txt). Edges that only
    one triangle has come from corners in the middle of an edge, which do no harm, or from faces the reader lacks."""
    from catpart.geometry.export import ExportError, export_mesh_with_faces
    if not isinstance(raw, (bytes, bytearray)):
        raw = Path(raw).read_bytes()
    try:
        summary, points, triangles, _ = export_mesh_with_faces(raw)
    except ExportError as why:
        raise Refused('no display mesh is read: '+str(why).split(':')[0], 'mesh') from None
    demand(triangles, 'display mesh is empty', 'mesh')
    return points, triangles, summary['quality']['status'], bool(summary['mesh']['closed'] and summary['mesh']['oriented'])


def shown(raw, bodies):
    """Which of several bodies are displayed: {name: serial} -> names, or None where the display does not say."""
    from tools import combine196
    try:
        tree = combine196.display_of(raw if isinstance(raw, (bytes, bytearray)) else Path(raw).read_bytes())
    except (ValueError, StopIteration, IndexError, KeyError, struct.error):
        return None
    node = {}
    for s, up, seen, _ in tree:
        node.setdefault(s, (up, seen))

    def visible(s):
        while s in node:
            up, seen = node[s]
            if not seen:
                return False
            s = up
        return True
    found = [k for k, s in bodies.items() if s in node and visible(s)]
    return found or None


TOUCH = 2e-3            # mm. A stored vertex lies on the exact surface, in single precision


_A, _B = (6+math.sqrt(15))/21, (6-math.sqrt(15))/21
SEVEN = ((.225, ((1/3, 1/3, 1/3),)),                        # weights and places of the seven point rule, exact to degree five
         ((155+math.sqrt(15))/1200, tuple(tuple(1-2*_A if i == j else _A for i in range(3)) for j in range(3))),
         ((155-math.sqrt(15))/1200, tuple(tuple(1-2*_B if i == j else _B for i in range(3)) for j in range(3))))


def measures(points, triangles):
    import numpy as np
    v = np.asarray(points, float)
    a, b, c = (v[np.asarray(triangles)[:, i]] for i in range(3))
    n = np.cross(b-a, c-a)
    six = np.einsum('ij,ij->i', a, n)
    vol = six.sum()/6
    used = v[np.unique(np.asarray(triangles))]
    return dict(volume=vol, area=np.linalg.norm(n, axis=1).sum()/2, centroid=((a+b+c)*six[:, None]).sum(0)/24/vol,
                low=used.min(0), high=used.max(0))


def to_mesh(samples, points, triangles):
    """Distance of each sample to the nearest triangle, and the longest edge of that triangle."""
    import numpy as np
    v = np.asarray(points, float)
    a, b, c = (v[np.asarray(triangles)[:, i]] for i in range(3))
    ab, ac = b-a, c-a
    n = np.cross(ab, ac)
    nn = np.einsum('ij,ij->i', n, n)
    keep = nn > 1e-18
    a, b, c, ab, ac, n, nn = (x[keep] for x in (a, b, c, ab, ac, n, nn))
    edge = np.max([np.linalg.norm(t-s, axis=1) for s, t in ((a, b), (b, c), (c, a))], axis=0)
    out = []
    for p in np.asarray(samples, float):
        w = p-a
        g = np.einsum('ij,ij->i', np.cross(ab, w), n)/nn
        h = np.einsum('ij,ij->i', np.cross(w, ac), n)/nn
        flat = np.abs(np.einsum('ij,ij->i', w, n))/np.sqrt(nn)
        d = np.where((g >= 0) & (h >= 0) & (g+h <= 1), flat, np.inf)
        for s, t in ((a, b), (b, c), (c, a)):
            e = t-s
            k = np.clip(np.einsum('ij,ij->i', p-s, e)/np.einsum('ij,ij->i', e, e), 0, 1)
            d = np.minimum(d, np.linalg.norm(p-s-k[:, None]*e, axis=1))
        k = np.argmin(d)
        out.append((d[k], edge[d <= d[k]+1e-9].max()))
    return np.array(out).reshape(-1, 2)


def chord(radii, length):
    """How far a chord of this length may lie from a surface whose radii are at least and at most these."""
    low, high = radii
    if length < 2*low:
        return low-math.sqrt(low*low-length*length/4)
    return low+(high-math.sqrt(high*high-length*length/4) if length < 2*high else high)


def thin(builder, face):
    """A sliver no wider than the tolerance, as a full round leaves it."""
    g = builder.o.GProp_GProps()
    builder.o.BRepGProp.SurfaceProperties_s(face, g)
    return g.Mass() < 2*TOUCH*math.dist(*builder.box(face))


def bend(builder, face):
    """Smallest and largest radius of a face. For a flat one those of its round edges, or none."""
    s, T = builder.o.BRepAdaptor_Surface(face), builder.o.GeomAbs_SurfaceType
    kind = s.GetType()
    if kind == T.GeomAbs_Cylinder:
        return s.Cylinder().Radius(), s.Cylinder().Radius()
    if kind == T.GeomAbs_Sphere:
        return s.Sphere().Radius(), s.Sphere().Radius()
    if kind == T.GeomAbs_Torus:
        return s.Torus().MinorRadius(), s.Torus().MajorRadius()+s.Torus().MinorRadius()
    found = []
    for e in builder.edges(face):
        c = builder.o.BRepAdaptor_Curve(e)
        if c.GetType() == builder.o.GeomAbs_CurveType.GeomAbs_Circle:
            found.append(c.Circle().Radius())
        elif c.GetType() != builder.o.GeomAbs_CurveType.GeomAbs_Line:
            lo, hi = builder.box(e)
            found += [math.dist(lo, hi)/8, math.dist(lo, hi)]       # no circle: a rough guess, wide on purpose
    return (min(found), max(found)) if found else None


def compare(shape, points, triangles, most=4000):
    """The rebuilt solid beside the stored mesh. Equal needs all of this, a volume alone proves nothing:
    the points of the mesh lie on the solid, the three corners of a triangle on one face of it, every face of the
    solid carries points of the mesh, no point of the solid lies further from the mesh than a chord of the nearest
    triangle may, and box, volume and centroid are the same once the rounding below the chords is added. The volume has
    `room`: one in 100,000, half a thousandth of a millimetre on the surface, and a tenth of what was added for the chords.
    On a coarse mesh that tenth is most of it, so `Masses` decides where it can."""
    import numpy as np
    from OCP.BRep import BRep_Tool
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.BRepGProp import BRepGProp
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.GProp import GProp_GProps
    from OCP.TopLoc import TopLoc_Location
    from OCP.gp import gp_Pnt
    b = Builder()
    m = measures(points, triangles)
    g, q = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, g)
    BRepGProp.SurfaceProperties_s(shape, q)
    low, high = map(np.array, b.box(shape))
    vol, area, c = float(g.Mass()), float(q.Mass()), g.CentreOfMass()
    BRepMesh_IncrementalMesh(shape, 0.1, False, 0.3)
    v, every = np.asarray(points, float), np.asarray(triangles)
    step = max(1, -(-len(every)//most))
    t = every if step == 1 else every[np.random.default_rng(199).permutation(len(every))[::step]]
    lone = lambda p: BRepBuilderAPI_MakeVertex(gp_Pnt(*map(float, p))).Vertex()
    faces, skin = b.faces(shape), b.skin(shape)
    flat = [b.face_info(f) for f in faces]
    boxes = [tuple(map(np.array, b.box(f))) for f in faces]

    def on(p):
        """Faces a stored point lies on."""
        found = [k for k, (lo, hi) in enumerate(boxes) if (p >= lo-TOUCH).all() and (p <= hi+TOUCH).all()]
        if not found:
            return frozenset()
        x = lone(p)
        return frozenset(k for k in found if (abs(dot(sub(p, flat[k][1]), flat[k][2])) <= TOUCH if flat[k][0] == 'plane' else True)
                         and BRepExtrema_DistShapeShape(x, faces[k]).Value() <= TOUCH)
    home = {i: on(v[i]) for i in sorted(set(t.ravel().tolist()))}
    off = [BRepExtrema_DistShapeShape(lone(v[i]), skin).Value() for i, h in home.items() if not h]
    off = [x for x in off if x > TOUCH]
    carried = Counter(k for h in home.values() for k in h)

    # the rounding. The gap below a triangle is zero at its corners, so its mean is three quarters of that at the centroid
    def rounding(many):
        lost, first, apart, seen, deep = 0., np.zeros(3), [], 0, 0.
        for row in t:
            x, y, z = v[row]
            n = np.cross(y-x, z-x)/2
            big = float(np.linalg.norm(n))
            if big < 1e-12 or not all(home[i] for i in row):
                continue
            seen += 1
            both = home[row[0]] & home[row[1]] & home[row[2]]
            if any(flat[k][0] == 'plane' and abs(dot(n, flat[k][2])) > 0.999*big for k in both):
                continue
            mid = (x+y+z)/3
            near_ = [BRepExtrema_DistShapeShape(lone(mid), faces[k]) for k in both if flat[k][0] != 'plane']
            if not near_:                                   # no face has all three: a sliver, or a wall the solid lacks
                apart.append(BRepExtrema_DistShapeShape(lone(mid), skin).Value())
                continue
            d = min(near_, key=lambda d: d.Value())
            deep = max(deep, d.Value()/.88)
            to = lambda d, p: float(np.dot(np.array((d.PointOnShape2(1).X(), d.PointOnShape2(1).Y(), d.PointOnShape2(1).Z()))-p, n))
            if many and d.Value() > 1e-3:
                k = min((k for k in both if flat[k][0] != 'plane'), key=lambda k: BRepExtrema_DistShapeShape(lone(mid), faces[k]).Value())
                gap = sum(w*to(BRepExtrema_DistShapeShape(lone(p), faces[k]), p) for w, p in
                          ((w, a*x+b_*y+c_*z) for w, q in SEVEN for a, b_, c_ in q))*step
            else:
                gap = .75*step*to(d, mid)
            lost += gap
            first += gap*mid
        return lost, first, apart, seen, deep
    slack_of = lambda lost: 1e-5*abs(vol)+TOUCH*area/4+0.1*abs(lost)
    lost, first, apart, seen, deep = rounding(False)
    if abs(vol-m['volume']-lost) > slack_of(lost) and not off and deep > 1e-2:
        lost, first, apart, seen, deep = rounding(True)     # a coarse mesh: the gap at seven points of each triangle
    stray = sum(x > max(10*TOUCH, 1.1*deep) for x in apart)
    volume = m['volume']+lost
    centroid = (m['centroid']*m['volume']+first)/volume

    own, radii = [], []
    for f, info in zip(faces, flat):
        where = TopLoc_Location()
        s = BRep_Tool.Triangulation_s(f, where)
        if s is None:                                       # a face OCCT does not mesh gives the middles of its edges
            p = [b.middle(e) for e in b.edges(f)]
            own += p
            radii += [(1e-3, 1e6)]*len(p)
            continue
        p = [s.Node(i+1).Transformed(where.Transformation()) for i in range(s.NbNodes())]
        p = [(x.X(), x.Y(), x.Z()) for x in p]
        if info[0] == 'plane':
            p += [tuple(np.mean([p[k-1] for k in s.Triangle(i+1).Get()], axis=0)) for i in range(s.NbTriangles())]
        own += p
        radii += [bend(b, f)]*len(p)
    chosen = sorted(set(np.linspace(0, len(own)-1, min(300, len(own))).astype(int)))
    there = to_mesh([own[i] for i in chosen], points, triangles)
    room = np.array([TOUCH+(max(1.05*chord(radii[i], e), 1.1*deep) if radii[i] else 0) for i, e in zip(chosen, there[:, 1])])
    sag, span = max(deep, float(there[:, 0].max())), float(np.linalg.norm(m['high']-m['low']))
    slack = slack_of(lost)
    row = dict(box=float(max(np.abs(low-m['low']).max(), np.abs(high-m['high']).max())), volume=vol, stored_volume=float(m['volume']),
               stored_volume_rounded=float(volume), area=area, stored_area=float(m['area']),
               centroid=float(np.linalg.norm(centroid-(c.X(), c.Y(), c.Z()))), stored_off=float(max(off, default=0.)),
               stored_off_share=len(off)/max(1, len(home)), stray_share=stray/max(1, seen), rebuilt_off=sag,
               rebuilt_off_share=float((there[:, 0] > room).mean()),
               bare=sum(carried[k] < (3 if step == 1 else 1) and not thin(b, f) for k, f in enumerate(faces)), faces=len(faces), span=span,
               solids=len(b.parts(shape, 'SOLID')), room=slack, room_of_chords=.1*abs(lost))
    row['part'] = bool(not off and not stray)               # what is stored lies on the solid. It may be less than the whole
    # every point right, both ways. A coarse mesh may leave the volume open: then it only has to be right within the chords
    row['points'] = bool(row['part'] and not row['rebuilt_off_share'] and not row['bare'] and row['box'] <= TOUCH+sag and abs(vol-volume) <= slack+sag*area)
    row['equal'] = bool(row['part'] and not row['rebuilt_off_share'] and not row['bare'] and row['box'] <= TOUCH+sag
                        and abs(vol-volume) <= slack and row['centroid'] <= TOUCH+slack*span/abs(vol))
    return row


# ---------------------------------------------------------------- the second route: exact surfaces in place of triangles

class Exact:
    """The faces of the solids CATIA stored, from CGMGeom with the reader of H-198: no mesh, no catpart-parser. The history
    says which group belongs to the result of which feature, so every step of the tree can be asked."""
    def __init__(self, raw, part):
        from tools import place198, profile98
        raw = raw if isinstance(raw, (bytes, bytearray)) else Path(raw).read_bytes()
        streams = defaultdict(list)
        for e in profile98.catalog(raw)[0]:
            streams[e['type']].append(e['payload'])
        demand(len(streams['CGMGeom']) == 1 and len(streams['CATMFBRP']) == 1, 'no exact geometry', 'kernel')
        self.part, self.errors = part, (place198.Refused, struct.error, IndexError, KeyError, ValueError)
        try:
            self.kernel, (self.results, _) = place198.Kernel(streams['CGMGeom'][0]), place198.kernel_tags(streams['CATMFBRP'][0])
        except self.errors as why:
            raise Refused(f'exact geometry does not read: {type(why).__name__}', 'kernel') from None

    def datum(self, row):
        """A reference element: ('plane', n, d), ('axis', point, direction) or ('point', point)."""
        found = self.part.results_of.get(row)
        demand(found and self.results.get(found[-1]), 'no result of its own', 'kernel')
        try:
            faces = self.solid(row)
        except Refused:
            try:
                got = self.kernel.shape(self.results[found[-1]][0])
            except self.errors as why:
                raise Refused(f'an element does not read: {why}'[:60], 'kernel') from None
            if isinstance(got, tuple) and len(got) == 3 and all(isinstance(x, float) for x in got):
                return 'point', tuple(got)
            demand(hasattr(got, 'd') and hasattr(got, 'p') and not hasattr(got, 'u'), 'another element', 'kernel')
            return 'axis', tuple(got.p), tuple(got.d)
        demand(len(faces) == 1, 'several faces', 'kernel')
        one = next(iter(faces))
        demand(one[0] != 'other', 'neither flat nor round', 'kernel')
        return ('plane', *one[1:]) if one[0] == 'plane' else ('axis', *one[1:3])

    def axes(self, row):
        """First and second direction of a flat reference element."""
        k, todo = self.kernel, list(self.results[self.part.results_of[row][-1]])
        try:
            while todo:
                t = todo.pop()
                if k.kind(t) == 0x5f:
                    q = k.plane(k.refs(t)[0])
                    return tuple(q.u), tuple(q.v)
                todo += self.members(t)
        except self.errors as why:
            raise Refused(f'a face does not read: {why}'[:60], 'kernel') from None
        raise Refused('no flat face', 'kernel')

    def members(self, tag):
        """What a record refers to, also where there are 128 or more and the count has a byte or two of its own."""
        k = self.kernel
        kind, data = k.book[tag]
        wide = {0x08: 1, 0x18: 2}.get(data[0])
        if not wide or kind != 0x61:
            return k.refs(tag)
        k.book[tag] = kind, data[1+wide:]
        try:
            return k.refs(tag, int.from_bytes(data[1:1+wide], 'little'))
        finally:
            k.book[tag] = kind, data

    def solid(self, row):
        """Surfaces of the newest result of a Solid row: {('plane', normal, distance)}, {('cylinder', foot, axis, radius)}, number of others."""
        k = self.kernel
        found = self.part.results_of.get(row)
        demand(found and self.results.get(found[-1]), 'no result of its own', 'kernel')
        try:
            faces, todo, seen = [], list(self.results[found[-1]]), set()
            while todo:
                t = todo.pop()
                if t in seen:
                    continue
                seen.add(t)
                if k.kind(t) == 0x5f:
                    faces.append(t)
                elif k.kind(t) in (0x5b, 0x05, 0x65, 0x60, 0x101, 0x61):
                    todo += self.members(t)
            demand(faces, 'no faces', 'kernel')
            out = Counter()
            for f in faces:
                top = k.refs(f)[0]
                if k.kind(top) == 0x27:
                    q = k.plane(top)
                    out['plane', q.n, dot(q.n, q.p)] += 1
                elif k.kind(top) == 0x28:
                    line, r = k.cylinder(top)
                    out['cylinder', line.p, line.d, r] += 1
                else:
                    out['other',] += 1
            return out
        except self.errors as why:
            raise Refused(f'a face does not read: {why}'[:60], 'kernel') from None


def surfaces(builder, shape):
    """The same of a rebuilt solid."""
    out = Counter()
    for f in builder.faces(shape):
        info = builder.face_info(f)
        if info[0] == 'plane':
            out['plane', info[2], dot(info[2], info[1]), *(['sliver'] if thin(builder, f) else [])] += 1
        elif info[0] == 'cylinder':
            out['cylinder', info[1], info[2], builder.o.BRepAdaptor_Surface(f).Cylinder().Radius(), *(['sliver'] if thin(builder, f) else [])] += 1
        else:
            out['other',] += 1
    return out


def same_surface(a, b, close=TOUCH):
    if a[0] != b[0]:
        return False
    if a[0] == 'plane':
        way = 1 if dot(a[1], b[1]) > 0 else -1
        return near(a[1], mul(b[1], way), 1e-5) and abs(a[2]-way*b[2]) < close
    return abs(a[3]-b[3]) < close and size(cross(a[2], b[2])) < 1e-5 and size(cross(sub(a[1], b[1]), b[2])) < close


def unmatched(stored_, rebuilt):
    """(stored surfaces the rebuilt solid lacks, rebuilt ones that are not stored). Planes and cylinders only. CATIA keeps
    many a fillet and chamfer as another kind of surface, so that many rebuilt ones may be without a partner."""
    a, b = ([q for q in side if q[0] != 'other'] for side in (stored_, rebuilt))
    extra = [w for w in b if w[-1] != 'sliver' and not any(same_surface(w, q) for q in a)]
    return [q for q in a if not any(same_surface(q, w) for w in b)], extra if len(extra) > stored_['other',] else []


def exact(raw, part, doc, builder):
    """Does the last solid of each body have the planes and cylinders CATIA stored? dict(equal, planes and cylinders, others, lacks, extra)."""
    kernel, out = Exact(raw, part), dict(known=0, others=0, lacks=0, extra=0)
    link = lambda s, n: (lambda x: x[0] if isinstance(x, tuple) else x)(part.link(s, n))
    for name, body in doc['bodies'].items():
        last = [f for f, *_ in builder.steps if builder.home_of(f) == name]
        demand(last, 'nothing was built', 'kernel')
        solid = link(int(last[-1][1:].split('_')[0]), 'ResultOUT')
        a, b = kernel.solid(solid), surfaces(builder, builder.bodies[name].shape)
        lacks, extra = unmatched(a, b)
        out['known'] += sum(q[0] != 'other' for q in a)
        out['others'] += a['other',]
        out['lacks'] += len(lacks)
        out['extra'] += len(extra)
    return dict(out, equal=not out['lacks'] and not out['extra'])


# ---------------------------------------------------------------- the third route: the exact solid itself

ROOM = 1e-5, 1e-5, 3e-3, TOUCH                              # volume and area as a share, centroid and corners in mm


class Masses:
    """Volume, area, centroid and corners of the solids CATIA stored, integrated over their exact faces with the readers of H-206
    and, for the older form, H-233. No modeller, no mesh, no display. Shares no code with the builder."""
    def __init__(self, raw, part):
        from tools import brep206, older233, place198
        raw = raw if isinstance(raw, (bytes, bytearray)) else Path(raw).read_bytes()
        self.b, self.part, self.memo, self.made = brep206, part, {}, {}
        self.errors = (ValueError, struct.error, IndexError, KeyError, TypeError, ArithmeticError, RecursionError)
        try:
            stream, _, history = brep206.extents(raw)
            try:
                self.book = brep206.walk(stream)
            except brep206.Open:
                self.book = older233.book(stream)[0]
            self.results = place198.kernel_tags(history)[0]
        except self.errors as why:
            raise Refused(f'exact solid does not read: {type(why).__name__}', 'solid') from None

    def of(self, row):
        """(volume, area, centroid, corners) of the newest result of a Solid row."""
        found = self.part.results_of.get(row)
        demand(found and self.results.get(found[-1]), 'no result of its own', 'solid')
        try:
            todo, tags, seen = list(self.results[found[-1]]), [], set()
            while todo:
                t = todo.pop()
                if t in seen or t not in self.book.records:
                    continue
                seen.add(t)
                kind = self.book.records[t].kind
                if kind == self.b.SOLID:
                    tags.append(t)
                elif kind == self.b.BODY:
                    todo += self.b.refs(self.book.records[t])[0]
            demand(tags, 'no solid behind the row', 'solid')
            volume, area, first, corners = 0., 0., (0., 0., 0.), []
            for t in tags:
                if t not in self.made:
                    self.made[t] = self.b.shape(self.book, self.b.solid(self.book, t), memo=self.memo)
                got = self.made[t].integrate()
                volume, area, first = volume+got['volume'], area+got['area'], add(first, mul(got['centroid'], got['volume']))
                corners += self.made[t].places.values()
        except self.errors as why:
            raise why if isinstance(why, Refused) else Refused(f'exact solid does not read: {why}'[:60], 'solid') from None
        demand(volume > 0, 'exact solid without a volume', 'solid')
        return volume, area, mul(first, 1/volume), corners


def beside(builder, shape, solid):
    """How far a rebuilt shape is from an exact solid: volume, area, both as a share, centroid and the corner furthest from it, in mm."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    ours, skin = builder.mass(shape), builder.skin(shape)
    off = [abs(abs(ours[0])/solid[0]-1), abs(ours[1]/solid[1]-1), math.dist(ours[2], solid[2])]
    if any(x > y for x, y in zip(off, ROOM)):
        return [*off, None]                                 # enough to say no
    far = [BRepExtrema_DistShapeShape(builder.o.BRepBuilderAPI_MakeVertex(builder.pnt(p)).Vertex(), skin).Value() for p in solid[3]]
    return [*off, max(far, default=0.)]


def agrees(off):
    return all(x is not None and x <= y for x, y in zip(off, ROOM))


def as_stored(raw, part, doc, builder):
    """Each body beside the exact solid behind its last feature: dict(equal=True, False or None where one does not read, off=the largest of each)."""
    try:
        store, rows = Masses(raw, part), []
        link = lambda s, n: (lambda x: x[0] if isinstance(x, tuple) else x)(part.link(s, n))
        for name in doc['bodies']:
            last = [f for f, *_ in builder.steps if builder.home_of(f) == name]
            demand(last, 'nothing was built', 'solid')
            rows.append(beside(builder, builder.bodies[name].shape, store.of(link(int(last[-1][1:].split('_')[0]), 'ResultOUT'))))
    except (Refused, KeyError) as why:
        return dict(equal=None, why=str(why))
    return dict(equal=all(map(agrees, rows)), off=[None if None in q else max(q) for q in zip(*rows)])


EXACT, MESH, FACES = RIGHT = 'equal to the exact solid', 'equal by mesh', 'equal by surfaces'


def judged(valid, own, fine, got=None, closed=False):
    """One word for a design. `own` is what `as_stored` says, None where the exact solid does not read. `valid` is BRepCheck: what fails there
    is not equal, whatever its figures are. The mesh is asked only without an exact solid: `got` from `compare`, and where it lacks faces or is too coarse, `fine`: the same planes and cylinders."""
    if own is not None and not own:
        return 'different'
    if not valid:
        return 'not a valid solid'
    if own:
        return EXACT
    if got is None:
        return FACES if fine else 'no geometry'
    if got['equal']:
        return MESH
    if fine and (got['points'] or not closed and got['part']):
        return FACES
    return 'mesh incomplete' if not closed and got['part'] else 'different'


# ---------------------------------------------------------------- the program itself, as a second modeller

PROGRAM = """
import { readFileSync, writeFileSync } from 'node:fs';
const { oc, Kernel } = await import(process.argv[1]);
const out = {};
for (const [k, d] of Object.entries(JSON.parse(readFileSync(process.argv[2])))) {
  try {
    const K = new Kernel(oc), r = K.build(d);
    out[k] = { errors: r.errors, volume: r.state.body ? K.volume(r.state.body.shape) : null };
  } catch (e) { out[k] = { errors: { all: String(e).slice(0, 100) }, volume: null }; }
}
writeFileSync(process.argv[3], JSON.stringify(out));
"""


def program(docs, folder):
    """The same documents built by docs/cad/js/kernel.js in node: {key: errors, volume}. Files only in `folder`."""
    import subprocess
    here, there = Path(folder)/'documents.json', Path(folder)/'built.json'
    here.write_text(json.dumps(docs), encoding='utf8')
    subprocess.run(['node', '--input-type=module', '-e', PROGRAM, str(ROOT/'tools/cad/load.mjs'), str(here), str(there)], check=True)
    return json.loads(there.read_text(encoding='utf8'))


# ---------------------------------------------------------------- the survey

LIMIT_SECONDS = 240
OTHER = {'last': 'thru', 'thru': 'last', 'next': 'last', 'part': 'face', 'H holds': 'V holds', 'filled': 'empty', 'origin': 'sketch'}


def other(value):
    """The choice not taken."""
    return not value if isinstance(value, bool) else OTHER.get(value)


def decide(raw, part, most=40):
    """Each choice of the reader against the solid CATIA stored behind that one feature: [(rule, value, taken fits, other fits, turned)].
    A choice where both fit, or none, decides nothing. `turned`: the feature cut against its side, because nothing lay ahead. Needs no
    mesh, and nothing behind the feature has to work. Planes and cylinders have to be the same, and the exact solid where it reads."""
    doc, reader = read(part)
    store, out, seen = Exact(raw, part), [], set()
    try:
        solids = Masses(raw, part)
    except Refused:
        solids = None
    link = lambda s, n: (lambda x: x[0] if isinstance(x, tuple) else x)(part.link(s, n))

    def fits(choice, f):
        """[fits the exact solid, or None where it does not read, fits the planes and cylinders], and did it turn round."""
        try:
            made, _ = read(part, choice)
            at = [i for i, q in enumerate(made['features']) if re.match(rf'f{f}(_|$)', q['id'])]
            if not at:
                return [False, False], False
            builder = Builder()
            builder.build(made, at[-1]+1)
            turned = any(re.match(rf'f{f}(_|$)', q[0]) for q in builder.turned)
            try:
                own = agrees(beside(builder, builder.body.shape, solids.of(link(f, 'ResultOUT')))) if solids else None
            except Refused:
                own = None
            try:
                flat = unmatched(store.solid(link(f, 'ResultOUT')), surfaces(builder, builder.body.shape)) == ([], [])
            except Refused:
                flat = False
            return [own, flat], turned
        except (Failed, Refused):
            return [False, False], False
    for f, name, value in dict.fromkeys(reader.used):
        turn = other(value)
        if turn is None or (f, name) in seen or len(seen) >= most or part.kind(f) not in COVERED:
            continue
        seen.add((f, name))
        (ours, turned), (theirs, _) = fits({}, f), fits({(f, name): turn}, f)
        # Both measures together. The exact solid alone forgives one in 100,000, and behind a fillet of another shape it fits
        # neither way, so then the one of them that fits at all is asked
        for a, b in ((all(ours), all(theirs)), *zip(ours, theirs)):
            if a or b:
                break
        out.append((name, value, bool(a), bool(b), turned))
    return out


def _stop(*_):
    raise TimeoutError


STEPS = (.1, .03, .01, .006, .004, .003, .002, .001)         # mm


def spoiled(doc, seed=0):
    """One change each to a document that is right: {what: [changed documents]}, a shift in falling size. The feature is the
    last one the change applies to."""
    import random
    pick, out = random.Random(seed), {}
    copy = lambda: json.loads(json.dumps(doc))
    at = lambda test: [i for i, f in enumerate(doc['features']) if not f.get('suppressed') and test(f)]
    prism = lambda f: f['type'] in ('pad', 'pocket') and f['limit1'].get('mode') == f['limit2'].get('mode') == 'dim'

    def change(i, **fields):
        new = copy()
        new['features'][i].update(fields)
        return new
    for word, kinds in (('a hole shifted', ('hole',)), ('an outline shifted', ('pad', 'pocket', 'shaft', 'groove'))):
        found = at(lambda f: f['type'] in kinds)
        if found and not (word[3] == 'o' and len(found) == 1):
            key, row = doc['features'][pick.choice(found)]['sketch'], []
            for step in STEPS:
                new = copy()
                for f in new['features']:
                    if f['id'] == key:
                        for e in f['entities']:
                            if e['type'] == 'point':
                                e['x'] += step
                row.append(new)
            out[word] = row
    found = at(lambda f: f['type'] in ('pad', 'pocket') and not f.get('symmetric') or f['type'] == 'hole')
    if found:
        i = pick.choice(found)
        out['a side turned'] = [change(i, reverse=not doc['features'][i].get('reverse'))]
    found = at(lambda f: prism(f) and not f.get('symmetric') and f['limit1']['value'] != f['limit2']['value'])
    if found:
        i = pick.choice(found)
        f = doc['features'][i]
        out['limits swapped'] = [change(i, limit1=f['limit2'], limit2=f['limit1'])]
        out['a length changed by 0.01'] = [change(i, limit1=dict(f['limit1'], value=f['limit1']['value']+.01))]
    found = at(lambda f: f['type'] == 'rectpattern' and f['count1'] > 1)
    if found:
        i = pick.choice(found)
        out['a pattern turned'] = [change(i, flip1=not doc['features'][i]['flip1'])]
    found = at(lambda f: f['type'] in ('fillet', 'chamfer'))
    if found:
        i = pick.choice(found)
        word = 'radius' if doc['features'][i]['type'] == 'fillet' else 'length'
        out['a fillet or chamfer larger by 0.01'] = [change(i, **{word: doc['features'][i][word]+.01})]
    return out


def sensitivity(raw):
    """What `compare` says to each change: {what: 'seen', 'same solid', 'missed' or the smallest shift seen}. And the mirror image."""
    part = load(raw)
    doc, _ = read(part)
    points, triangles, *_ = stored(raw)
    right = Builder()
    shape, out = right.build(doc), {}
    ours = right.figures(shape)
    for what, row in spoiled(doc).items():
        least = None
        for step, new in zip(STEPS, row):
            try:
                there = Builder()
                made = there.build(new)
                if compare(made, points, triangles, 1500)['equal']:
                    if len(row) == 1 or least is None:
                        out[what] = 'same solid' if near(ours, there.figures(made), 1e-3) else 'missed'
                    break
            except Failed:
                pass                                        # it does not even build
            least = step
        else:
            out[what] = 'seen' if len(row) == 1 else least
            continue
        out.setdefault(what, least)
    low, high = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
    words = Counter()
    for i in range(3):                                      # mirrored in the middle of its box, so that box and volume stay
        turned_ = [tuple(low[j]+high[j]-x if j == i else x for j, x in enumerate(p)) for p in points]
        if not compare(shape, turned_, [t[::-1] for t in triangles], 1500)['equal']:
            words['seen'] += 1
            continue
        t = right.o.gp_Trsf()                               # a part that is its own mirror image has to pass
        t.SetMirror(right.o.gp_Ax2(right.pnt(mul(add(low, high), .5)), right.dir([float(j == i) for j in range(3)])))
        bare = Body(shape, [set() for _ in right.faces(shape)])
        other_ = right.moved(bare, t, 'm').shape
        words['symmetric' if unmatched(surfaces(right, shape), surfaces(right, other_)) == ([], []) else 'missed'] += 1
    out['mirror image, each of three ways'] = dict(words)
    return out


def _spoil(job):
    import signal
    from tools import corpus187
    signal.signal(signal.SIGALRM, _stop)
    signal.alarm(LIMIT_SECONDS)
    try:
        return job[0], sensitivity((corpus187.WORK/job[1]).read_bytes())
    except (TimeoutError, Refused, Failed):
        return job[0], None
    finally:
        signal.alarm(0)


def sharpness(got, who, most, folder):
    """`sensitivity` on a fair share of the equal designs, small meshes first taken out of each producer in turn."""
    from multiprocessing import Pool
    import pickle
    from tools import corpus187
    held, lines = corpus187.parts(), defaultdict(list)
    for k in sorted(k for k, r in got.items() if r['state'] in RIGHT and (r.get('got') or dict(equal=False))['equal'] and r['got']['faces'] < 60 and not r['doc']['given']):
        lines[who[k][1]].append(k)
    chosen = [q[i] for i in range(max(map(len, lines.values()))) for _, q in sorted(lines.items()) if i < len(q)][:most]
    at = Path(folder)/'sharpness.pickle'
    done = pickle.loads(at.read_bytes()) if at.exists() else {}
    with Pool(2, maxtasksperchild=4) as pool:
        for k, r in pool.imap_unordered(_spoil, [(k, held[k]['file']) for k in chosen if k not in done]):
            done[k] = r
            at.write_bytes(pickle.dumps(done))
    out = defaultdict(Counter)
    for k in chosen:
        for what, word in (done[k] or {}).items():
            if isinstance(word, dict):
                out[what].update(word)
                continue
            out[what][f'{word}' if isinstance(word, str) else f'seen from {word} mm' if word else 'not even 0.1 mm'] += 1
    return dict(designs=sum(bool(done[k]) for k in chosen), producers=len({who[k][1] for k in chosen}), **{k: dict(v.most_common()) for k, v in out.items()})


def inventory(part):
    """Kinds that give a solid, in all bodies of a part. A plain Solid without a feature is among them, a Thread is not."""
    link = lambda s, n: (lambda x: x[0] if isinstance(x, tuple) else x)(part.link(s, n))
    out = set()
    for b in part.rows:
        if part.kind(b) in BODIES:
            order = [x[0] if isinstance(x, tuple) else x for x in many(part.link(b, '_FtrList'))]
            order = [x for x in order if isinstance(x, int) and x in part.rows]
            fed = {link(x, 'ResultIN') for x in order}
            out |= {part.kind(x) for x in order if part.kind(x) not in ('Thread', 'PRTSketch') and
                    (link(x, 'ResultOUT') is not None or x in fed or part.kind(x) in LOUD)}
    return sorted(out)


def walk(raw, part, builder):
    """Every feature against the solid stored behind it: [(kind, True, False or None)]. Of a MultiPad the last outline counts."""
    store, out = Exact(raw, part), []
    link = lambda s, n: (lambda x: x[0] if isinstance(x, tuple) else x)(part.link(s, n))
    owner = [fid[1:].split('_')[0] for fid, *_ in builder.steps]
    for i, (fid, _, body) in enumerate(builder.steps):
        if owner[i] in owner[i+1:] or not owner[i].isdigit():
            continue
        f = int(owner[i])
        try:
            a = store.solid(link(f, 'ResultOUT'))
            lacks, extra = unmatched(a, surfaces(builder, body.shape))
            out.append((part.kind(f), not lacks and not extra if any(q[0] != 'other' for q in a) else None))
        except (Refused, Failed):
            out.append((part.kind(f), None))
    return out


def assess(raw, part, doc, builder):
    """Everything that is asked about a solid that was built, and the one word for it."""
    out = dict(valid=builder.valid(), turned=builder.turned, mass=[sum(x) for x in zip(*(builder.mass(b.shape)[:2] for b in builder.bodies.values()))])
    if builder.turned:
        out['beyond'] = doc['beyond'] = sorted({*doc['beyond'], 'limit turned round'})
    try:
        out['exact'] = exact(raw, part, doc, builder)
    except (Refused, Failed) as why:
        out['exact'] = dict(equal=None, why=str(why))
    out['own'] = as_stored(raw, part, doc, builder)
    fine, got, mesh = bool(out['exact']['equal'] and out['exact']['known']), None, (None,)*5
    try:
        mesh = (*stored(raw), shown(raw, doc['bodies']) if len(doc['bodies']) > 1 else None)
        got = compare(builder.whole(mesh[4]), *mesh[:2])
        out.update(got=got, mesh=mesh[2], closed=mesh[3], bodies=mesh[4], full_round=len(builder.slack))
    except (Refused, Failed) as why:
        out['no_mesh'] = str(why)
    return dict(out, state=judged(out['valid'], out['own']['equal'], fine, got, mesh[3]))


def say(name, ours, other_, turned):
    """One word for a choice. A side that fits both ways because the cut turned round is an observation of its own, not a silence."""
    if turned and ours and other_ and re.search(r'\bRev\b', name):
        return 'turned'
    return 'yes' if ours and not other_ else 'no' if other_ and not ours else 'both' if ours else 'none'


def _one(job):
    """One design: read, build, compare. Then each choice that was found by fitting is turned round alone: first against the
    exact surfaces of that one feature, and where they do not care, against the mesh of the whole."""
    import signal
    from tools import corpus187, unbuilt193
    key, path = job
    out = dict(key=key)
    signal.signal(signal.SIGALRM, _stop)
    signal.alarm(LIMIT_SECONDS)
    try:
        raw = (corpus187.WORK/path).read_bytes()
        try:
            part = load(raw)
            out['tree'] = inventory(part)
            doc, reader = read(part)
        except Refused as why:
            return dict(out, state='refused', why=[why.where, why.why])
        except (ValueError, IndexError, KeyError, TypeError, AttributeError, struct.error) as why:
            return dict(out, state='refused', why=['rows', 'do not read'], trace=type(why).__name__)
        held = [f['type'] for f in doc['features'] if f['type'] not in ('plane', 'sketch')]
        out.update(kinds=held, beyond=doc['beyond'], doc=doc, last=doc['last'], given=doc['given'])
        try:
            state = unbuilt193.describe(raw)
            out['pending'] = len(state['features_pending'])+len(state['features_never_built'])
        except Exception:                                   # a state that tool does not read says nothing
            out['pending'] = None
        builder = Builder()
        try:
            builder.build(doc)
        except Failed as why:
            out.update(state='not built', why=str(why).split(': ', 1))
        try:
            out['steps'] = walk(raw, part, builder)
        except (Refused, Failed) as why:
            out['steps'] = []
        if 'state' in out:
            return out
        out.update(assess(raw, part, doc, builder))
        try:
            out['decided'] = [[name, value, say(name, a, b, turned), 'feature'] for name, value, a, b, turned in decide(raw, part)]
        except (Refused, Failed):
            out['decided'] = []
        if out['state'] in (EXACT, MESH):                   # the other choice is wrong where its solid is not ours, for ours is the stored one
            sure = {(n, v) for n, v, w, _ in out['decided'] if w in ('yes', 'no', 'turned')}
            ours, turned = builder.figures(builder.whole()), {int(f[1:].split('_')[0]) for f, *_ in builder.turned}
            for f, name, value in dict.fromkeys(reader.used):
                turn = other(value)
                if turn is None or (name, value) in sure:
                    continue
                sure.add((name, value))
                try:
                    there = Builder()
                    same = near(ours, there.figures(there.build(read(part, {(f, name): turn})[0])), 1e-3)
                except (Refused, Failed):
                    same = False
                out['decided'].append([name, value, say(name, True, same, f in turned), 'whole'])
        return out
    except TimeoutError:
        return dict(out, state=out.get('state', 'not built'), why=out.get('why', ['time', 'more than the survey gives a part']))
    finally:
        signal.alarm(0)


def _rows(key):
    """What the rows alone say, in the last save of every design."""
    from tools import corpus187, recipes194
    c = Counter()
    try:
        rows, _ = recipes194.rows_of(corpus187.spec(key))
    except recipes194.ERRORS:
        return key, c
    value = lambda s, n: next((f.value for f in rows[s].fields if f.name == n), None) if s in rows else None

    def link(s, n):
        x = rows[s].links.get(n) if s in rows else None
        return x[0] if isinstance(x, tuple) else x
    kids = defaultdict(list)
    for s, r in rows.items():
        kids[r.owner].append(s)
    bits = lambda s: (value(s, 'MngFlgs') or b'\0')[0]
    for s, r in rows.items():
        if r.kind in recipes194.KINDS and value(s, 'NewActivity') is None and link(s, 'Activity') in rows:
            out = r.links.get('ResultOUT')
            c['switch', rows[link(s, 'Activity')].value, 'its own ResultIN' if isinstance(out, tuple) and out[0] == s else 'its own solid'] += 1
        if r.kind == 'Hole' and rows.get(r.owner) and rows[r.owner].kind in ('HybridBody', 'MechanicalTool'):
            sk = link(s, 'Sketch')
            a, b = (value(link(q, 'AbsoluteAxis'), 'DataBloc') for q in (sk, link(s, 'Profile')))
            if a and b and None not in a and None not in b:
                way = dot(unit(cross(a[:3], a[3:6])), unit(b[:3]))
                rev = -1 if value(s, 'Rev') == MINUS else value(s, 'Rev')
                c['drill', 'own plane' if link(s, 'RefPlane') else 'face or plane',
                  'as Rev says' if abs(way+rev) < 1e-3 else 'the other way' if abs(way-rev) < 1e-3 else 'oblique'] += 1
            if sk in rows and rows[sk].kind == 'PRTSketch':
                c['points with bit 0x80', sum(rows[q].kind == '2DPoint' and bool(bits(q) & 0x80) for q in kids[sk])] += 1
        if r.kind.endswith('GeometrySet') and bits(s) & 2:
            c['construction set', 'holds a piece of the profile' if any(
                value(q, 'ReportName') and not bits(q) & 3 and value(q, 'DataBloc') for q in kids[s]) else 'holds construction only'] += 1
    return key, c


def survey(folder, processes=3, step=1):
    """All designs, last save each, every design in a process of its own: OCCT can hang where no alarm reaches it. What is
    done lies in `folder`, outside the repository, so a run that was cut short goes on where it stopped."""
    from multiprocessing import Pool, Process
    import pickle
    import time
    from tools import corpus187, recipes194
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    held = corpus187.parts()
    last = sorted(recipes194.last_saves(held))[::step]
    who = {k: (held[k]['design_number'], held[k]['producer']) for k in last}
    at = lambda k: folder/(k+'.pickle')

    def go(k):
        out = _one((k, held[k]['file']))
        at(k).with_suffix('.part').write_bytes(pickle.dumps(out))
        at(k).with_suffix('.part').rename(at(k))
    Builder()                                               # loads the modeller once, before the processes split
    todo, live = [k for k in last if not at(k).exists()], {}
    while todo or live:
        while todo and len(live) < processes:
            k = todo.pop()
            live[k] = Process(target=go, args=(k,)), time.time()
            live[k][0].start()
        for k, (task, since) in list(live.items()):
            if task.is_alive():
                if time.time()-since < LIMIT_SECONDS+30:
                    continue
                task.kill()
            task.join()
            del live[k]
            if not at(k).exists():
                at(k).write_bytes(pickle.dumps(dict(key=k, state='not built', why=['time', 'more than the survey gives a part'])))
        time.sleep(.02)
    got = {k: pickle.loads(at(k).read_bytes()) for k in last}
    for k, r in got.items():
        if r['state'] == 'not built' and 'tree' not in r:   # ended from outside: what it holds is known all the same
            r['tree'] = inventory(load((corpus187.WORK/held[k]['file']).read_bytes()))
    with Pool(processes) as pool:
        rows = dict(pool.imap_unordered(_rows, last, chunksize=8))
    return got, rows, who


def record(got, rows, who):
    """Counts only. A reason or a kind that fewer than three producers have is not named."""
    spread = lambda keys: dict(designs=len(set(keys)), producers=len({who[k][1] for k in keys}))

    def table(of, least=3):
        found = defaultdict(set)
        for k, r in got.items():
            for name in of(r):
                found[name].add(k)
        out, rest = {}, set()
        for name, keys in sorted(found.items(), key=lambda q: (-len(q[1]), str(q[0]))):
            if len({who[k][1] for k in keys}) >= least:
                out[name] = spread(keys)
            else:
                rest |= keys
        if rest:
            out['other, each in one or two producers'] = spread(rest)
        return out
    features = {k for k, r in got.items() if set(r.get('tree', ())) - {'Solid'}}
    early = {k for k, r in got.items() if r['state'] == 'refused' and r['why'][1] == 'before R19'}
    lost = {k for k, r in got.items() if 'tree' not in r and k not in early}
    states = defaultdict(set)
    for k in features:
        states[got[k]['state']].add(k)
    right = set().union(*(states[s] for s in RIGHT))
    shape = lambda k: tuple(round(x, 2) for x in got[k]['mass'])
    meshed, ruled = {k for k in features if got[k].get('got')}, {k for k in features if (got[k].get('own') or {}).get('equal') is not None}
    both = lambda a, b: sum(got[k]['got']['equal'] == a and got[k]['own']['equal'] == b for k in meshed & ruled)
    free = {k: got[k]['got']['room']/abs(got[k]['got']['volume']) for k in meshed if got[k]['got']['equal']}
    chords = lambda k: got[k]['got']['room_of_chords'] > got[k]['got']['room']/2
    middle = lambda x: sorted(x)[len(x)//2] if x else None
    turned = defaultdict(set)
    for k in features:
        for f, mode, why in got[k].get('turned') or ():
            kind = next(q['type'] for q in got[k]['doc']['features'] if q['id'] == f)
            turned[f'{kind}, limit {mode}: {why}'].add(k)
    parity = lambda keys, n: {k for k in keys if who[k][1] % 2 == n}
    rules = defaultdict(lambda: defaultdict(set))
    for k, r in got.items():
        for name, value, word, _ in r.get('decided', ()):
            rules[f'{name} = {value}'][word].add(k)
    flat = defaultdict(lambda: [0, set()])
    for k, c in rows.items():
        for name, n in c.items():
            flat[' | '.join(map(str, name))][0] += n
            flat[' | '.join(map(str, name))][1].add(k)
    steps, wrong = defaultdict(Counter), {}
    for k, r in got.items():
        for kind, ok in r.get('steps', ()):                 # behind the first wrong one nothing is said
            if ok is None:
                steps[kind]['neither flat nor round'] += 1
                continue
            steps[kind]['right' if ok else 'first wrong one'] += 1
            if not ok:
                wrong[k] = kind
                break
    dress = {'fillet', 'chamfer', 'draft', 'shell'}

    def sort(k):
        r = got[k]
        if r['own'].get('off') and max(r['own']['off'][:2]) <= 1e-4:
            return 'within one in ten thousand of the exact solid'
        if r['pending']:
            return 'saved with an update pending'
        if k in wrong:
            return f'first wrong at a {wrong[k]}'
        if dress & set(r['kinds']):
            return 'flat and round faces right, a fillet, chamfer, draft or shell has another shape'
        return 'flat and round faces right, the rest not explained'
    return dict(
        hypothesis='H-199', status='candidate', catia_tested=False,
        base=dict(designs=len(got), before_R19_not_read=spread(early), rows_not_read=spread(lost), without_a_feature=len(got)-len(features)-len(early)-len(lost),
                  with_solid_features=spread(features), of_them_with_an_imported_solid=spread({k for k in features if 'Solid' in got[k]['tree']})),
        states={s: spread(k) for s, k in sorted(states.items(), key=lambda q: -len(q[1]))},
        tried=spread([k for k in features if got[k]['state'] != 'refused']), equal=spread(right), distinct_solids_equal=len({shape(k) for k in right}),
        distinct_solids_equal_to_the_exact_solid=len({shape(k) for k in states[EXACT]}),
        equal_by_half=dict(odd=spread(parity(right, 1)), even=spread(parity(right, 0))),
        of_the_equal=dict(
            not_to_one_in_a_million=sum(max(got[k]['own']['off'][:2]) > 1e-6 for k in states[EXACT]),
            exact_solid_and_mesh={f'{"equal" if b else "another"} to the exact solid, mesh {"equal" if a else "another"}': both(a, b) for b in (True, False) for a in (True, False)},
            planes_and_cylinders_of_those_equal_to_the_exact_solid=dict(Counter(
                {True: 'the same', False: 'one or more differ', None: 'do not read'}[got[k]['exact']['equal']] for k in states[EXACT])),
            several_bodies=spread([k for k in right if len(got[k]['doc']['bodies']) > 1]),
            several_bodies_chosen_by_the_display=spread([k for k in states[MESH] if len(got[k]['doc']['bodies']) > 1])),
        room_of_the_volume_by_mesh={name: dict(designs=len(keys), middle_share=middle([free[k] for k in keys]), largest_share=max((free[k] for k in keys), default=None),
                                               above_one_in_a_thousand=sum(free[k] > 1e-3 for k in keys), mostly_for_the_chords=sum(map(chords, keys)))
                                    for name, keys in (('equal by the mesh', set(free)), ('equal by the mesh alone', states[MESH]))},
        equal_with_mesh={q: sum(got[k].get('mesh') == q for k in states[MESH]) for q in ('complete', 'inferred', 'partial+inferred')},
        near_the_exact_solid_and_not_counted=sum(max(got[k]['own']['off'][:2]) <= 1e-4 for k in states['different'] if got[k]['own'].get('off')),
        turned_round=dict(equal={n: spread(v & right) for n, v in sorted(turned.items()) if v & right}, tried={n: spread(v) for n, v in sorted(turned.items())}),
        steps={k: dict(v) for k, v in sorted(steps.items())},
        refused=table(lambda r: [': '.join(r['why'])] if r['state'] == 'refused' and set(r.get('tree', ())) - {'Solid'} else []),
        not_built=table(lambda r: [': '.join(r['why'])] if r['state'] == 'not built' else []),
        kinds_in_equal=table(lambda r: set(r['tree']) if r['state'] in RIGHT else []),
        beyond_in_equal=table(lambda r: r['beyond'] if r['state'] in RIGHT else [], 1),
        equal_without_beyond=spread([k for k in right if not got[k]['beyond']]),
        equal_with_a_stored_reference_element=spread([k for k in right if got[k].get('given')]),
        of_them_with_a_definition_in_the_rows=spread([k for k in right if got[k].get('given') and got[k]['doc'].get('given_though_defined')]),
        different=dict(Counter(map(sort, states['different'])).most_common()),
        pending_among_equal=sum(bool(got[k].get('pending')) for k in right),
        rules={n: {**{w: dict(spread(k), odd=len(parity(k, 1)), even=len(parity(k, 0))) for w, k in sorted(v.items()) if w in ('yes', 'no', 'turned')},
                   'no say': len(v['both'] - v['yes'] - v['no'] - v['turned'])} for n, v in sorted(rules.items())},
        rows={n: dict(rows=c, **spread(k)) for n, (c, k) in sorted(flat.items())})


def with_program(got, folder):
    """The documents the program has words for, built by its own modeller. Against the solid CATIA stored, by volume."""
    docs = {k: r['doc'] for k, r in got.items() if r.get('doc') and r['state'] in (*RIGHT, 'different', 'not built', 'mesh incomplete', 'not a valid solid') and not r['beyond']}
    made, sums = program(docs, folder), Counter()
    for k, r in made.items():
        good = got[k]['state'] in RIGHT
        kind = {f['id']: f['type'] for f in docs[k]['features']}
        if r['errors']:
            where, why = next(iter(r['errors'].items()))
            sums['documents of equal solids' if good else 'other documents', f'{kind.get(where, where)}: {why}'] += 1
        elif good:
            v = (got[k].get('got') or dict(volume=got[k]['mass'][0]))['volume']
            word = 'same solid, volume to 1e-6' if abs(r['volume']-v) <= 1e-6*abs(v) else 'another volume'
            sums['documents of equal solids', word] += 1
        else:
            sums['other documents', 'builds'] += 1
    out = defaultdict(dict)
    for (a, b), n in sums.most_common():
        out[a][b] = n
    return dict(documents=len(docs), **out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('read', 'compare', 'steps', 'decide', 'sharp'):
        sub.add_parser(name).add_argument('part')
    q = sub.add_parser('survey')
    q.add_argument('folder', help='scratch folder outside the repository')
    q.add_argument('--step', type=int, default=1, help='every n-th design')
    q.add_argument('--sharp', type=int, default=0, help='also spoil the documents of this many equal designs')
    q.add_argument('--write', action='store_true', help=f'write {RECORD.relative_to(ROOT)}')
    sub.add_parser('rules')
    args = parser.parse_args(argv)
    try:
        if args.command == 'read':
            print(json.dumps(read(args.part)[0], indent=1))
        elif args.command == 'compare':
            raw = Path(args.part).read_bytes()
            part = load(raw)
            doc, _ = read(part)
            points, triangles, quality, closed = stored(raw)
            builder = Builder()
            builder.build(doc)
            whole = builder.whole(shown(raw, doc['bodies']) if len(doc['bodies']) > 1 else None)
            own = as_stored(raw, part, doc, builder)
            print(json.dumps(dict(compare(whole, points, triangles), mesh=quality, closed=closed, beyond=doc['beyond'], turned=builder.turned,
                                  valid=builder.valid(), exact_solid=own), indent=1))
        elif args.command in ('steps', 'decide', 'sharp'):
            raw = Path(args.part).read_bytes()
            part, builder = load(raw), Builder()
            if args.command == 'sharp':
                print(json.dumps(sensitivity(raw), indent=1))
            elif args.command == 'decide':
                for name, value, a, b, _ in decide(raw, part):
                    print(f"{name} = {value}:", 'decided' if a and not b else 'THE OTHER ONE FITS' if b and not a else 'both fit' if a else 'neither fits')
            else:
                try:
                    builder.build(read(part)[0])
                except Failed as why:
                    print('stops at', why)
                for kind, ok in walk(raw, part, builder):
                    print(kind, {True: 'as stored', False: 'another solid is stored', None: 'not read'}[ok])
        elif args.command == 'rules':
            print(json.dumps(json.loads(RECORD.read_text(encoding='utf8'))['rules'], indent=1))
        else:
            got, rows, who = survey(args.folder, step=args.step)
            short = record(got, rows, who)
            short['program'] = with_program(got, args.folder)
            if args.sharp:
                short['sharpness'] = sharpness(got, who, args.sharp, args.folder)
            print(json.dumps(short, indent=1))
            if args.write:
                RECORD.write_text(json.dumps(short, indent=1)+'\n', encoding='utf8')
    except (Refused, Failed) as why:
        raise SystemExit(f'{type(why).__name__.lower()}: {why}') from None


if __name__ == '__main__':
    main()
