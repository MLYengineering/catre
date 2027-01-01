"""H-196: how features work together in native parts, read from the rows and judged by rules.

    python3 -m tools.combine196 show PART       the bodies, booleans, patterns, mirrors and dress-ups of a part
    python3 -m tools.combine196 check PART      what in them is not as CATIA wrote it in public parts
    python3 -m tools.combine196 rows [NAME]     the rows that link the parts of a combination, as data
    python3 -m tools.combine196 compare A B     what was rewired between two saves of one part
    python3 -m tools.combine196 measure         all of it again from the local index (tools.corpus187)

It reads only. A finding is a lead for a writer. Only CATIA decides.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
from multiprocessing import Pool
from pathlib import Path
import struct

from catre.synchro import STALE
from tools import corpus187, names190, profile98, recipes194, rows187, unbuilt193
from tools.older162 import Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h196.json'
# What may stand between two solids of a body, as seen in public parts. A sketch or a plane may not.
SURFACES = ('GSMLoft', 'GSMExtrude', 'GSMTranslate', 'GSMRotate', 'GSMSymmetry', 'GSMScaling')
ERRORS = (Stop, struct.error, IndexError, KeyError, ValueError)
ENOUGH = 3                      # producers behind a name or a number before it is given
BODIES = ('HybridBody', 'MechanicalTool')
BOOLEANS = ('Add', 'Remove', 'Assemble', 'Intersect', 'Trim')
PATTERNS = ('RectPattern', 'CircPattern', 'UserPattern')
REPEATS = PATTERNS+('Mirror',)
DRESS = ('EdgeFillet', 'TritangentFillet', 'Chamfer', 'Shell', 'Draft', 'Thickness')
NAMES = ('FeatureREDGE', 'FeatureRSUR', 'FeatureBORDERREDGE', 'FeatureWIREREDGE')
OFF = 3                         # in Site.Posj. Read as an empty place at first. By the solids a copy stands there (H-199)
MINUS = 0xffffffff
# Horizontal and vertical direction of a reference plane (H-192).
FRAMES = {'xy-plane': ((1, 0, 0), (0, 1, 0)), 'yz-plane': ((0, 1, 0), (0, 0, 1)), 'zx-plane': ((-1, 0, 0), (0, 0, 1))}
ACROSS = {'xy-plane': 2, 'yz-plane': 0, 'zx-plane': 1}
many = recipes194.many


def serial(x):
    """The object a link leads to, also through a field of it."""
    return serial(x[0]) if isinstance(x, tuple) else x if isinstance(x, int) else None


def cross(a, b):
    return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]


def near(a, b, close=1e-3):
    return all(abs(x-y) <= close*max(1, abs(x), abs(y)) for x, y in zip(a, b, strict=True))


# ---------------------------------------------------------------- a part

class Tree(names190.Part):
    """The rows of a part, asked for its bodies and for what stands in front of what."""
    def __init__(self, rows, past=None, release=None):
        super().__init__([r for r in rows if not r[0].get('opaque')], past)
        self.release = release
        self.part = next((s for s in self.rows if self.kind(s) == 'MechanicalPart'), None)
        self.main, self.current = (serial(self.link(self.part, n)) for n in ('MainTool', 'CurrentFeature'))
        self.bodies = {s: self.listed(s) for s in self.rows if self.kind(s) in BODIES}
        self.box = {x: s for s, found in self.bodies.items() for x in found}
        self.heads = {s: self.repeats(s) for s in self.rows if self.kind(s) in REPEATS and s in self.box and self.solid(s)}
        self.booleans = [s for s in self.rows if self.kind(s) in BOOLEANS and s in self.box and self.solid(s)]
        self.user = {}
        for s in self.booleans:
            self.user.setdefault(self.operand(s), []).append(s)

    @classmethod
    def of(cls, spec, past=None):
        doc = rows187.Spec(spec)
        rows = []
        for i in range(len(doc.spans)):
            try:
                o, link = doc.row(i)[:2]
            except ERRORS:
                continue
            names190.exact(o, doc.data)
            rows.append((o, link))
        release = corpus187.release(spec)[1:]
        return cls(rows, past, int(release) if release.isdigit() else None)

    @classmethod
    def read(cls, raw):
        if not isinstance(raw, (bytes, bytearray)):
            raw = Path(raw).read_bytes()
        return cls.of(recipes194.spec_of(raw))

    def listed(self, s):
        return [x for x in many(self.link(s, '_FtrList')) if isinstance(x, int) and x in self.rows]

    def own(self, s, name):
        """A field of this row and of no other."""
        return next((f['value'] for f in self.rows[s][0]['fields'] if f['name'] == name), None) if s in self.rows else None

    def number(self, s, name):
        """The value of the parameter a field leads to."""
        x = serial(self.link(s, name))
        return self.rows[x][0].get('value') if x in self.rows else None

    def model(self, s):
        """The object this row is a copy of."""
        return serial(self.rows[s][1].get('model'))

    def owner(self, s):
        return self.rows[s][1]['owner'] if s in self.rows else None

    def under(self, s):
        out, todo = [], [s]
        while todo:
            x = todo.pop()
            out.append(x)
            todo += self.owned.get(x, ())
        return sorted(out)

    def solid(self, s):
        out = self.link(s, 'ResultOUT')
        return self.kind(s) == 'Solid' or out is not None and out != s and self.kind(s) not in BODIES      # a repeated sketch leads to itself

    def solids(self, body):
        """What gives the body a new solid, in order."""
        return [s for s in self.listed(body) if self.solid(s)]

    def result(self, s):
        """How the solid of s is named by what comes after it. A solid without a feature is named itself."""
        return s if self.kind(s) == 'Solid' else (s, 'ResultOUT')

    def solid_row(self, s):
        return s if self.kind(s) == 'Solid' else serial(self.link(s, 'ResultOUT'))

    def active(self, s):
        """NewActivity 0 is off. Where it is unset the own Boolean under Activity decides: 1 is off, 0 and 2 are on (H-193)."""
        new = self.own(s, 'NewActivity')
        return new != 0 if new is not None else self.number(s, 'Activity') != 1

    # booleans

    def operand(self, s):
        """The body a boolean takes. Newer ones list it, older ones name its result."""
        found = many(self.link(s, 'ToolList')) or many(self.link(s, 'SecondOperand'))
        return serial(found[0]) if found else None

    def depth(self, s):
        """1 for a boolean in a body that no other boolean takes."""
        n, seen = 1, set()
        while (body := self.box.get(s)) in self.user and body not in seen:
            seen.add(body)
            s, n = self.user[body][0], n+1
        return n

    # patterns and mirrors

    def repeats(self, s):
        """What a pattern or mirror repeats."""
        item, tool = serial(self.link(s, 'Item')), serial(self.link(s, 'GenerTool'))
        spec = [serial(x) for x in many(self.link(s, 'ListSpec'))]
        kind = self.kind(s)
        seeds = [x for x in spec if self.link(x, 'ResultOUT') is not None] if kind != 'UserPattern' else []
        of = 'listed features' if seeds else 'one feature' if item is not None else 'the solid so far'
        posj = [x-(1 << 32) if x == MINUS else x for x in many(self.own(serial(self.link(s, 'Site')), 'Posj'))]
        places = len(self.own(s, 'InstanceNumberList') or []) if kind == 'UserPattern' else 1 if kind == 'Mirror' else max(len(posj)-2, 0)
        return dict(of=of, seeds=seeds or ([item] if item is not None else []), listed=spec, tool=tool, places=places,
                    off=posj[2:].count(OFF), posj=posj, copies=self.listed(tool) if tool in self.rows else [])

    def place(self, copies):
        """[(copy, which place it stands at)]: the n-th copy of one original stands at the n-th place."""
        seen, out = Counter(), []
        for c in copies:
            out.append((c, seen[self.model(c)]))
            seen[self.model(c)] += 1
        return out

    # dress-ups

    def named(self, s):
        """The selections of a dress-up: for each the trees of its faces, None where they do not read."""
        out = []
        for x in self.under(s):
            if self.kind(x) in NAMES:
                try:
                    out.append((x, self.faces_of(x)))
                except (ValueError, KeyError, TypeError, IndexError):
                    out.append((x, None))
        return out

    def maker(self, s):
        """The feature behind a maker: a blend face is made by the Solid of its feature."""
        return self.owner(s) if self.kind(s) == 'Solid' and self.kind(self.owner(s)) not in BODIES else s

    def makers(self, tree):
        """Features that made a face. A merged face has those of all its parts."""
        return {self.maker(x) for x in names190.heads(tree)}

    def before(self, s):
        """Every feature that had a hand in the solid s starts from: also those of bodies and copies taken in."""
        body = self.box.get(s)
        todo, out = self.listed(body)[:self.listed(body).index(s)] if body is not None else [], set()
        while todo:
            x = todo.pop()
            if x in out:
                continue
            out.add(x)
            if self.kind(x) in BOOLEANS and self.operand(x) in self.bodies:
                todo += self.listed(self.operand(x))
            tool = serial(self.link(x, 'GenerTool'))
            if tool in self.rows:
                todo += self.listed(tool)
        return out


# ---------------------------------------------------------------- the rules

RULES = {
    'chain': 'ResultIN is the result of the solid before in the list of the body, unset for the first',
    'copy chain': 'the first copy takes (pattern, ResultIN), each later one the ResultOUT of the copy before',
    'body result': 'ResultOUT of a MechanicalTool is that of its last solid, also behind the work object. A HybridBody has none',
    'current': 'CurrentFeature is a body, a set, or something that one of them or a feature lists. Ship structure parts differ',
    'one list': 'nothing stands in the lists of two bodies or sets',
    'one operand': 'a boolean names one body',
    'used once': 'a body is taken by one boolean only, never by one inside itself, and the main body by none',
    'operand owner': 'a boolean in a HybridBody owns and lists its body, in a MechanicalTool the part keeps both',
    'operand solid': 'the body a boolean takes holds a solid',
    'what is repeated': 'Item alone, ListSpec with a tool of copies, or neither. UserPattern: Item and its points',
    'seed before': 'what is repeated stands before the pattern, in the same body',
    'seeds in a row': 'listed features follow each other directly and the pattern follows the last',
    'copies': 'a copy of each listed feature for each place but the first, places switched off included',
    'tool result': 'ResultOUT of the tool of copies is that of its last copy',
    'copied row': 'a row of a copy hangs under the copy of its owner and keeps kind and role of its original',
    'copied links': 'a link inside the seed leads to the same row inside the copy',
    'reference': 'a mirror has a plane, a rectangular pattern a first direction, a circular one an axis',
    'moved by the step': 'the sketch of a copy is the sketch of the seed, moved by step and place',
    'mirrored': 'the sketch of a mirrored copy is mirrored, and its side is turned round',
    'made before': 'every face a dress-up names was made by a feature in front of it',
}


MESH = 'in the display tree the mesh hangs on the feature itself, never on its Solid'


def judge(t):
    """(rule, serial, holds) for everything the rules speak about."""
    for body, found in t.bodies.items():
        last, at = None, 0
        for i, s in enumerate(found):
            if not t.solid(s):
                continue
            if t.kind(s) != 'Solid':
                came = t.link(s, 'ResultIN')
                surface = serial(came) in found[at:i] and t.kind(serial(came)) in SURFACES
                yield 'chain', s, came == (None if last is None else t.result(last)) or surface
            last, at = s, i+1
        if last is not None:
            out = t.link(body, 'ResultOUT')
            yield 'body result', body, out == (t.result(last) if t.kind(body) == 'MechanicalTool' else None) or serial(out) in found[at:] and t.kind(serial(out)) in SURFACES
    boxes = [s for s in t.rows if t.kind(s) in BODIES+('GSMTool',)]
    seen = Counter(x for s in boxes for x in t.listed(s))
    if t.part is not None and t.current is not None:
        yield 'current', t.current, t.current in boxes or t.current in seen or t.current in t.listed(t.owner(t.current))
    for s, n in seen.items():
        yield 'one list', s, n == 1
    for s in t.booleans:
        yield from _boolean(t, s)
    for s in t.heads:
        yield from _repeat(t, s)
    for s in t.box:
        if t.kind(s) in DRESS:
            there = t.before(s)
            for x, faces in t.named(s):
                if faces is not None:
                    yield 'made before', x, all(t.makers(f) <= there for f in faces)


def _boolean(t, s):
    found = many(t.link(s, 'ToolList'))+many(t.link(s, 'SecondOperand'))
    body, host = t.operand(s), t.box[s]
    yield 'one operand', s, len(found) == 1 and body in t.bodies
    if body not in t.bodies:
        return
    inside = {t.box.get(x) for x in t.before(s)}
    yield 'used once', s, len(t.user[body]) == 1 and body not in (host, t.main) and host not in {
        t.operand(x) for x in _below(t, body)} and body not in inside-{body}
    own = t.owner(body) == s and body in t.listed(s)
    kept = t.owner(body) == t.part and body in t.listed(t.part)
    yield 'operand owner', s, own if t.kind(host) == 'HybridBody' else kept
    yield 'operand solid', s, bool(t.solids(body))


def _below(t, body):
    """The booleans inside a body and inside the bodies they take."""
    out, todo = set(), [body]
    while todo:
        for s in t.bodies.get(todo.pop(), ()):
            if t.kind(s) in BOOLEANS and s not in out:
                out.add(s)
                todo.append(t.operand(s))
    return out


def _repeat(t, s):
    kind, r, body = t.kind(s), t.heads[s], t.box[s]
    item = t.link(s, 'Item') is not None
    if kind == 'UserPattern':
        yield 'what is repeated', s, item and bool(r['listed']) and r['tool'] is None
    else:
        bare = kind == 'Mirror' and (t.release or 0) >= 27          # a mirror of these releases lists and copies nothing
        yield 'what is repeated', s, (r['tool'] is not None) == (r['of'] == 'listed features' and not bare) and not (kind == 'Mirror' and item)
    found = t.solids(body)
    yield 'reference', s, t.link(s, {'Mirror': 'SymPlane', 'RectPattern': 'Line1', 'CircPattern': 'Direction', 'UserPattern': 'VertexList'}[kind]) is not None
    me = found.index(s) if s in found else 0
    at = [found.index(x) if x in found else None for x in r['seeds']]
    if r['seeds'] and t.kind(r['seeds'][0]) != 'PRTSketch':
        yield 'seed before', s, all(x is not None and x < me for x in at)
    if r['of'] == 'listed features':
        yield 'seeds in a row', s, None not in at and at == list(range(me-len(at), me))
    if r['tool'] not in t.rows or kind == 'UserPattern' or not r['copies']:
        return
    copies = t.place(r['copies'])
    yield 'copies', s, Counter(t.model(c) for c, _ in copies) == {x: r['places'] for x in r['listed']}
    made = [c for c, _ in copies if t.link(c, 'ResultOUT') is not None]
    yield 'tool result', s, bool(made) and t.link(r['tool'], 'ResultOUT') == (made[-1], 'ResultOUT')
    for i, c in enumerate(made):
        yield 'copy chain', c, t.link(c, 'ResultIN') == ((made[i-1], 'ResultOUT') if i else (s, 'ResultIN'))
    for place in range(r['places']):
        group = [c for c, p in copies if p == place]
        back = {t.model(x): x for c in group for x in t.under(c)}
        for c in group:
            yield from _copy(t, s, c, place, back, made)


def same(a, b):
    """Two links, an entry of a list may be a pair."""
    plain = lambda v: [tuple(x) if isinstance(x, (list, tuple)) else x for x in v] if isinstance(v, list) else v
    return plain(a) == plain(b)


def _copy(t, s, c, place, back, made):
    """One copy, row by row against its original."""
    moved = lambda v: [moved(x) for x in v] if isinstance(v, list) else (back.get(v[0], v[0]), v[1]) if isinstance(v, tuple) \
        else back.get(v, v) if isinstance(v, int) else v
    for x in t.under(c):
        y = t.model(x)
        if y not in t.rows:
            continue
        a, b = t.rows[x], t.rows[y]
        yield 'copied row', x, (a[0]['kind'], a[0]['role']) == (b[0]['kind'], b[0]['role']) and (x == c or t.model(a[1]['owner']) == b[1]['owner'])
        for n, v in a[1]['links'].items():
            w = b[1]['links'].get(n)
            if x in made and n == 'ResultIN' or w is None:
                continue
            full = moved(w)
            # What has no copy is left out, and CATIA drew some elements anew, without an original.
            left = isinstance(v, list) and isinstance(full, list) and {str(z) for z in v if t.kind(serial(z)) is None or t.model(serial(z)) is not None} <= set(map(str, full))
            inside = [z for z in many(w) if serial(z) in back]
            if inside:
                yield 'copied links', x, same(v, full) or left
        if a[0]['kind'] == 'SketchSupport':
            now, was = t.own(x, 'DataBloc'), t.value(y, 'DataBloc')
            if now and was and len(now) == len(was) == 9 and None not in now+was:
                yield from _placed(t, s, x, place, now, was)
    if t.kind(s) == 'Mirror' and t.kind(c) in ('Pad', 'Pocket', 'Hole'):
        which = lambda z: t.value(z if t.kind(z) == 'Hole' else serial(t.link(z, 'Direction')), 'Rev')
        rev = [{MINUS: 0}.get(which(z), which(z)) for z in (c, t.model(c))]
        if None not in rev:
            yield 'mirrored', c, rev[0] == 1-rev[1]


def _placed(t, s, x, place, now, was):
    kind = t.kind(s)
    if kind == 'Mirror':
        across = ACROSS.get(t.rows[serial(t.link(s, 'SymPlane'))][0]['role']) if serial(t.link(s, 'SymPlane')) in t.rows else None
        if across is not None:
            yield 'mirrored', x, near(now, [-v if i % 3 == across else v for i, v in enumerate(was)])
    elif kind == 'CircPattern' and t.number(s, 'RadialNumber') == 1:
        turned = sum(sum(a*b for a, b in zip(now[i:i+3], was[i:i+3])) for i in (0, 3))
        turned += sum(a*b for a, b in zip(cross(now[:3], now[3:6]), cross(was[:3], was[3:6])))
        angle = math.degrees(math.acos(max(-1, min(1, (turned-1)/2))))
        first = t.number(s, 'AngularPosition') or 1
        at = place+1 if place+1 < first else place+2
        want = abs(((at-first)*t.number(s, 'AngularStep')+180) % 360-180)
        yield 'moved by the step', x, abs(angle-want) < 0.01
    elif kind == 'RectPattern' and t.number(s, 'Nb2') == 1:
        first = t.number(s, 'Nu') or 1
        at = place+1 if place+1 < first else place+2        # the seed keeps its own place and has no copy
        shift, far = [a-b for a, b in zip(now[6:], was[6:])], (at-first)*t.number(s, 'Step1')
        plane = FRAMES.get(t.rows[serial(t.link(s, 'Line1'))][0]['role']) if serial(t.link(s, 'Line1')) in t.rows else None
        if plane:
            far *= 1 if t.own(s, 'Sens1') == 1 else -1
            yield 'moved by the step', x, near(now[:6], was[:6]) and near(shift, [far*h for h in plane[0]])
        else:
            yield 'moved by the step', x, near(now[:6], was[:6]) and near([math.hypot(*shift)], [abs(far)])


def check(t):
    """[(rule, serial, kind, what the rule says)] where the part leaves one."""
    return [(rule, s, t.kind(s), RULES[rule]) for rule, s, ok in judge(t) if not ok]


# ---------------------------------------------------------------- the combinations of a part

def dressed(t, s):
    """What the picked faces and edges of a dress-up have in common, in words."""
    out, me, found = set(), t.box[s], t.listed(t.box[s])
    for _, faces in t.named(s):
        if faces is None:
            out.add('a name not read')
            continue
        makers = [t.makers(f) for f in faces]
        everyone = set().union(*makers)
        if len(faces) == 2:
            out.add('an edge between faces of one feature' if len(everyone) == 1 else 'an edge between faces of two features')
        else:
            out.add('a whole face')
        if any(f[0] != 'E' for f in faces):
            out.add('a merged face')
        kinds = {t.kind(x) for x in everyone}
        for words, sort in (('a face of a pattern or mirror', REPEATS), ('a face of a boolean', BOOLEANS), ('a face of another dress-up', DRESS)):
            if kinds & set(sort):
                out.add(words)
        if any(x not in found for x in everyone):
            out.add('a face from a body taken in')
        newest = max((found.index(x) for x in everyone if x in found), default=None)
        if newest is not None and me is not None:
            between = {t.kind(x) for x in found[newest+1:found.index(s)] if t.solid(x)}
            for words, sort in (('picked after a cut', ('Pocket', 'Hole', 'Groove', 'Slot', 'Remove')), ('picked after a pattern or mirror', REPEATS),
                                ('picked after another dress-up', DRESS)):
                if between & set(sort):
                    out.add(words)
    return out


def describe(t):
    """The combinations of a part as data. Serials, kinds and numbers, no names."""
    out = []
    for body, found in t.bodies.items():
        solids = t.solids(body)
        out.append(dict(what='body', serial=body, form=t.kind(body), main=body == t.main, taken_by=(t.user.get(body) or [None])[0],
                        features=[[s, t.kind(s), 'on' if t.active(s) else 'off'] for s in solids]))
        if t.current in found and any(t.solid(s) for s in found[found.index(t.current)+1:]):
            out.append(dict(what='work object before later features', serial=t.current,
                            behind=[s for s in found[found.index(t.current)+1:] if t.solid(s)]))
    for s in t.booleans:
        body = t.operand(s)
        out.append(dict(what='boolean', serial=s, kind=t.kind(s), host=t.box[s], form=t.kind(t.box[s]), operand=body, depth=t.depth(s),
                        first=t.link(s, 'ResultIN') is None, older=not many(t.link(s, 'ToolList')),
                        operand_starts_with=t.kind(t.solids(body)[0]) if body in t.bodies and t.solids(body) else None))
    for s, r in t.heads.items():
        out.append(dict(what='mirror' if t.kind(s) == 'Mirror' else 'pattern', serial=s, kind=t.kind(s), of=r['of'], seeds=[[x, t.kind(x)] for x in r['seeds']],
                        places=r['places'], off=r['off'], copies=len(r['copies'])))
    for s in t.box:
        if t.kind(s) in DRESS:
            out.append(dict(what='dress-up', serial=s, kind=t.kind(s), picks=sorted(dressed(t, s))))
    return out


def traits(t):
    """What a program has to be able to do for this part, as a set of words."""
    out, several = set(), 0
    for body in t.bodies:
        found = t.solids(body)
        several += bool(found) and body not in t.user
        for i, s in enumerate(found):
            kind = t.kind(s)
            if kind == 'Solid':
                out.add('a solid without a feature')
                continue
            out.add(kind)
            if not t.active(s):
                out.add('a feature switched off')
    for d in describe(t):
        if d['what'] == 'work object before later features':
            out.add(d['what'])
        elif d['what'] == 'boolean':
            out |= {'boolean'} | ({'boolean inside a taken body'} if d['depth'] > 1 else set()) | ({'boolean first in its body'} if d['first'] else set())
        elif d['what'] in ('mirror', 'pattern'):
            out.add(f'{d["what"]} of {d["of"]}')
            kinds = {k for _, k in d['seeds']}
            if kinds & set(REPEATS):
                out.add('pattern of a pattern')
            if kinds & set(DRESS):
                out.add('dress-up among the repeated features')
            if d['off']:
                out.add('place of a pattern switched off')
            if d['of'] == 'one feature' and len(t.solids(t.box[d['serial']])) and d['seeds'][0][0] in (f := t.solids(t.box[d['serial']])) \
                    and f.index(d['serial'])-f.index(d['seeds'][0][0]) > 1:
                out.add('pattern of a feature further back')
        elif d['what'] == 'dress-up':
            out |= {'dress-up: '+p for p in d['picks']}
    if several > 1:
        out.add('several solids side by side')
    return out


# ---------------------------------------------------------------- the rows that link a combination

FIELDS = {'boolean': ('ResultIN', 'ToolList', 'SecondOperand', 'FirstOperand', 'Activity', 'ResultOUT', '_FtrList'),
          'mirror': ('ResultIN', 'ListSpec', 'GenerTool', 'SymPlane', 'ResultOUT', '_FtrList'),
          'pattern': ('ResultIN', 'Item', 'ListSpec', 'GenerTool', 'Line1', 'Line2', 'Direction', 'VertexList', 'AnchorPoint', 'Site', 'ResultOUT', '_FtrList')}


def link_rows(t, s):
    """[(row, field, what it leads to)] of the combination s, each object by its part in it."""
    what = 'boolean' if t.kind(s) in BOOLEANS else 'mirror' if t.kind(s) == 'Mirror' else 'pattern'
    body, found = t.box[s], t.solids(t.box[s])
    at = found.index(s)
    who = {s: 'the feature', body: 'its body', t.part: 'the part'}
    if what == 'boolean':
        who[t.operand(s)] = 'the other body'
        if t.operand(s) in t.bodies and t.solids(t.operand(s)):
            who[t.solids(t.operand(s))[-1]] = 'last solid of the other body'
    else:
        r = t.heads[s]
        for i, (c, _) in enumerate(t.place(r['copies'])):
            who[c] = 'first copy' if i == 0 else 'last copy' if i == len(r['copies'])-1 else 'copy'
        for x in r['seeds']:
            who[x] = 'seed'
        if r['tool'] is not None:
            who[r['tool']] = 'tool of copies'
    if at:
        who.setdefault(found[at-1], 'solid before')

    def word(x):
        if isinstance(x, tuple):
            return word(x[0])+'.'+x[1]
        if x is None:
            return 'unset'
        if x in who:
            return who[x]
        kind = t.kind(x)
        return ('own ' if t.owner(x) == s else '')+('name of a face or edge' if kind and kind.startswith('Feature') else kind or 'not in this part')

    def words(v):
        return ', '.join(dict.fromkeys(word(x) for x in many(v))) or 'unset'
    rows = [('the feature', 'owner', word(t.owner(s)))]
    rows += [('the feature', n, words(t.link(s, n))) for n in FIELDS[what] if any(f['name'] == n for f in t.rows[s][0]['fields'])]
    if what == 'boolean' and t.operand(s) in t.bodies:
        o = t.operand(s)
        rows += [('the other body', 'owner', word(t.owner(o))), ('the other body', 'ResultOUT', words(t.link(o, 'ResultOUT'))),
                 ('the part', '_FtrList', 'lists the other body' if o in t.listed(t.part) else 'does not list the other body')]
    if what != 'boolean' and t.heads[s]['tool'] in t.rows:
        tool, copies = t.heads[s]['tool'], [c for c in t.heads[s]['copies'] if t.link(c, 'ResultOUT') is not None]
        rows += [('tool of copies', 'owner', word(t.owner(tool))), ('tool of copies', 'ResultOUT', words(t.link(tool, 'ResultOUT')))]
        rows += [('first copy', 'ResultIN', words(t.link(copies[0], 'ResultIN')))] if copies else []
        rows += [('a copy', 'owner', word(t.owner(copies[0]))), ('a copy', 'made after', word(t.model(copies[0])))] if copies else []
    return rows


def combination(t, s):
    """The name its link rows are kept under."""
    if t.kind(s) in BOOLEANS:
        return f'boolean in a {t.kind(t.box[s])}'+('' if many(t.link(s, 'ToolList')) else ', older form')
    r = t.heads[s]
    what = 'mirror' if t.kind(s) == 'Mirror' else t.kind(s)
    return f'{what} of {r["of"]}'+(' without copies' if r['of'] == 'listed features' and r['tool'] is None else '')


# ---------------------------------------------------------------- the other streams

def came_from(t, past):
    """(serial, kind, as the rows say, as the history says) of every solid whose sources CATIA recorded.

    `past` is CATMFBRP as tools.unbuilt193 reads it: for each result the results it was made from. It is another
    stream, and the reader knows nothing of ResultIN or ToolList.
    """
    at = {scope['key']: s for s, scopes in past.items() for scope in scopes}
    for body in t.bodies:
        last = None
        for s in t.solids(body):
            rows = t.solid_row(s)
            scopes = past.get(rows, ())
            if t.kind(s) != 'Solid' and scopes and scopes[-1]['inputs']:
                want = [t.solid_row(last)] if last is not None else []
                copies = [c for c in t.heads[s]['copies'] if t.solid(c)] if s in t.heads else []
                if copies:
                    want = [t.solid_row(copies[-1])]        # the copies were applied one after the other
                if t.kind(s) in BOOLEANS and t.operand(s) in t.bodies and t.solids(t.operand(s)):
                    want.append(t.solid_row(t.solids(t.operand(s))[-1]))
                got = [x for x in (at.get(i) for i in scopes[-1]['inputs']) if t.kind(x) == 'Solid']
                yield s, t.kind(s), want, got
            last = s


LEADS, CHILDREN = (0, 1, 2, 3, 4, 7), (0x62, 0x95, 0x73, 0x64, 0x78)


def scene(b):
    """The tree of what is shown: [(serial, parent, shown, how many meshes hang on it)].

    Layout after section 3.6 of cadmpeg's format document. Raises where it does not read.
    """
    out = []

    def need(ok):
        if not ok:
            raise ValueError('display tree')

    def lead(p):
        return p+2 < len(b) and b[p] in LEADS and (b[p+1] in CHILDREN or b[p] == 1 and b[p+2] in CHILDREN)

    def node(p, parent):
        at = next((q for q in range(p, p+6) if b[q:q+3] in (b'\x04\xfd\xff', b'\x04\xff\xff')), None)
        need(at is not None)
        mine, count, p = len(out), struct.unpack_from('<I', b, at+38)[0], at+42
        if b[at+35] == 1:
            q = at+38
            while True:
                q = b.find(b'\0\xff', q+2)
                need(q > 0)
                if b[q-1] in (1, 2):
                    count, p = struct.unpack_from('<I', b, q+2)[0], q+6
                    if count <= 5000 and (count == 0 or lead(p)):
                        break
        need(count <= 5000)
        out.append([struct.unpack_from('<I', b, at+28)[0], parent, b[at+34] == 1, 0])
        for _ in range(count):
            need(lead(p))
            p += b[p] == 1 and b[p+1] in LEADS and b[p+2] in CHILDREN
            if b[p+1] == 0x62:
                p = node(p+2, mine)
                continue
            if b[p+1] in (0x95, 0x73):
                out[mine][3] += 1
                if b[p+2] == 0xff:
                    p += 3+struct.unpack_from('<I', b, p+3)[0]
                    p += 4*(b[p-1] == 0xff)
                else:
                    p += 3+b[p+2]
            else:
                p += 1+abs(struct.unpack_from('<i', b, p+3)[0])
        return p
    need(b[:2] == b'\xa3\xff')
    node(6, None)
    return [(s, out[up][0] if up is not None else None, shown, meshes) for s, up, shown, meshes in out]


def drawn(t, tree):
    """(body, its part in the whole, hangs under, which of its solids has a mesh)."""
    node = {}
    for s, up, shown, meshes in tree:
        node.setdefault(s, (up, meshes))
    for body in t.bodies:
        found = t.solids(body)
        if not found:
            continue
        what = 'taken by a boolean' if body in t.user else 'main' if body == t.main else 'on its own'
        if body not in node:
            yield body, what, 'no node', 'nothing'
            continue
        up = node[body][0]
        host = t.box.get(t.user[body][0]) if body in t.user else None
        meshed = lambda s: s in node and node[s][0] == body and node[s][1]
        seen = [s for s in found if meshed(s) or meshed(t.solid_row(s))]
        tip = t.listed(body).index(t.current) if t.current in t.listed(body) else None
        reached = [s for s in t.listed(body)[:tip+1] if t.solid(s)] if tip is not None else []
        where = 'the last solid' if seen == found[-1:] and (not reached or reached[-1] == found[-1]) else \
            'nothing' if not seen else 'the solid at the work object, not the last' if seen == reached[-1:] else \
            'the last solid, not that of the work object' if seen == found[-1:] else 'another'
        yield body, what, 'the host body' if up == host and host is not None else 'the part' if up == t.part else 'another', where


def meshes(t, tree):
    """(serial, what it is) of everything a solid mesh hangs on."""
    for s, _, _, n in tree:
        if n and t.kind(s) == 'Solid':
            yield s, 'a solid without a feature' if t.kind(t.owner(s)) in BODIES else 'the Solid of a feature'
        elif n and s in t.box and t.solid(s):
            yield s, 'a feature'


def check_part(raw):
    """The rules of the rows, and the one of the display."""
    t = Tree.read(raw)
    found = check(t)
    try:
        found += [('mesh', s, t.kind(s), MESH) for s, what in meshes(t, display_of(raw)) if what == 'the Solid of a feature']
    except (StopIteration, RecursionError, *ERRORS):
        found.append(('display', t.part, 'MechanicalPart', 'the display tree does not read'))
    return found


# ---------------------------------------------------------------- two saves

def rewired(a, b):
    """What happened to the combinations between two saves, in words that can be counted."""
    out = []
    if any(s in b.rows and a.kind(s) != b.kind(s) for s in a.rows):
        return ['the later file is no later save of the earlier one']
    for body in a.bodies.keys() & b.bodies.keys():
        x, y = a.solids(body), b.solids(body)
        out.append('features keep their order' if [s for s in x if s in y] == [s for s in y if s in x] else 'features change their order')
        for i, s in enumerate(y):
            if s in a.rows or i+1 == len(y) or y[i+1] not in a.rows:
                continue
            behind = [z for z in y[i+1:] if z in a.rows]
            out.append('inserted: the one behind takes the new result: '+('yes' if b.link(behind[0], 'ResultIN') == b.result(s) else 'no'))
            if b.kind(body) == 'MechanicalTool':
                out.append('inserted: ResultOUT of the body stays: '+('yes' if a.link(body, 'ResultOUT') == b.link(body, 'ResultOUT') else 'no'))
            out.append('inserted: work object is '+('the new feature' if b.current == s else 'another new one' if b.current not in a.rows else 'an old one'))
            for z in behind[1:]:
                changed = sorted(n for n in {*a.rows[z][1]['links'], *b.rows[z][1]['links']} if a.link(z, n) != b.link(z, n) and n != '_FtrList')
                out.append('inserted: one further behind '+('keeps its links' if not changed else 'changes '+', '.join(changed)))
        for i, s in enumerate(x):
            if s in b.rows:
                continue
            behind = next((z for z in x[i+1:] if z in y), None)
            before = next((z for z in reversed(x[:i]) if z in y), None)
            if behind is not None and y.index(behind) == (y.index(before)+1 if before is not None else 0):
                ok = b.link(behind, 'ResultIN') == (b.result(before) if before is not None else None)
                out.append('removed: the one behind takes the result before: '+('yes' if ok else 'no'))
    for s, r in a.heads.items():
        if r['of'] != 'the solid so far':
            lost = [x for x in r['seeds'] if x not in b.rows]
            if lost:
                out.append('a seed removed: the pattern '+('goes too' if s not in b.rows else 'stays'))
        if s not in b.heads:
            continue
        q = b.heads[s]
        if r['of'] != q['of'] or r['seeds'] != q['seeds']:
            out.append('a pattern repeats something else')
        if r['places'] != q['places']:
            kept = not r['copies'] or set(r['copies']) <= set(q['copies']) or set(q['copies']) <= set(r['copies'])
            out.append(f'number of places changed, pattern of {r["of"]}'+('' if kept else ', all copies new'))
        if r['copies'] and q['copies']:
            out.extend(_followed(a, b, r, q))
    for s in b.booleans:
        if s not in a.rows:
            o = b.operand(s)
            out.append('boolean added: its body '+('was there' if o in a.rows else 'is new')+', '+b.kind(b.box[s]))
    for s in a.booleans:
        if s not in b.rows:
            out.append('boolean removed: its body '+('stays' if a.operand(s) in b.rows else 'goes too'))
        elif s in b.booleans and a.operand(s) != b.operand(s):
            out.append('boolean takes another body')
    return out


def _followed(a, b, r, q):
    """Did the copies follow a change of a number in their seed? By rows that both saves hold."""
    changed = followed = 0
    for c in set(r['copies']) & set(q['copies']):
        for x in b.under(c):
            y = b.model(x)
            if y in a.rows and y in b.rows and x in a.rows:
                u, v = a.rows[y][0].get('value'), b.rows[y][0].get('value')
                if isinstance(v, (int, float)) and isinstance(u, (int, float)) and u != v:
                    changed += 1
                    followed += b.rows[x][0].get('value') == v
    if changed:
        yield 'a number of a seed changed: its copies '+('follow' if followed == changed else 'do not all follow')


# ---------------------------------------------------------------- the corpus

class Count:
    """Things with the designs and producers behind them."""
    def __init__(self):
        self.n, self.designs, self.producers = Counter(), defaultdict(set), defaultdict(set)

    def add(self, key, who, n=1):
        self.n[key] += n
        self.designs[key].add(who[0])
        self.producers[key].add(who[1])

    def of(self, key):
        return [self.n[key], len(self.designs[key]), len(self.producers[key])]

    def table(self, most=None, enough=ENOUGH):
        return {k: self.of(k) for k, _ in self.n.most_common(most) if len(self.producers[k]) >= enough}


def display_of(raw):
    """The display tree inside the container CATCGRCont."""
    blob = next(e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATCGRCont')
    return scene(next(e[2] for e in profile98.entries(blob) if e[0] == 'MainDataStream' and e[2][:2] == b'\xa3\xff'))


def _single(job):
    key, file = job
    try:
        t = Tree.of(corpus187.spec(key))
    except ERRORS:
        return key, None
    out = dict(rules=[(rule, t.kind(s), ok) for rule, s, ok in judge(t)], links=[], traits=sorted(traits(t)), pairs=[], history=[], drawn=[], facts=[], copied=[])
    for s in list(t.heads)+t.booleans:
        out['links'].append((combination(t, s), tuple(link_rows(t, s))))
    for body in t.bodies:
        found = [t.kind(s) for s in t.solids(body)]
        out['pairs'] += list(zip(found, found[1:]))
    facts = out['facts']
    for d in describe(t):
        if d['what'] == 'boolean':
            facts.append(f'boolean {d["kind"]} in a {d["form"]}'+(', older form' if d['older'] else ''))
            facts.append(f'boolean at depth {d["depth"]}')
            facts.append(f'{d["kind"]} takes a body that starts with {d["operand_starts_with"]}')
            facts.append('the other body is older than the boolean: '+('yes' if d['operand'] < d['serial'] else 'no'))
            if t.operand(d['serial']) in t.listed(t.part) and d['host'] in t.listed(t.part):
                order = t.listed(t.part)
                facts.append('the other body stands behind the host in the list of the part: '+('yes' if order.index(d['operand']) > order.index(d['host']) else 'no'))
        elif d['what'] == 'body' and d['features'] and not d['main']:
            facts.append('further body with a solid: '+('taken by a boolean' if d['taken_by'] else 'never combined'))
        elif d['what'] in ('pattern', 'mirror'):
            facts.append(f'{d["kind"]} of {d["of"]}')
            facts += [f'{d["kind"]} repeats {k}' for k in {k for _, k in d['seeds']}]
            if d['kind'] == 'RectPattern':
                facts.append('RectPattern, seed at place 1: '+('yes' if t.number(d['serial'], 'Nu') == 1 else 'no'))
            ref = {'RectPattern': 'Line1', 'CircPattern': 'Direction', 'Mirror': 'SymPlane'}.get(d['kind'])
            if ref:
                facts.append(f'{d["kind"]}.{ref} leads to {t.kind(serial(t.link(d["serial"], ref)))}')
        elif d['what'] == 'dress-up':
            facts += [f'{d["kind"]}: {p}' for p in d['picks']]
        elif d['what'] == 'work object before later features':
            facts.append(d['what'])
            facts.append('features behind the work object are marked stale: '+('yes' if any(t.rows[s][0]['flag'] & STALE for s in d['behind']) else 'no'))
    for s, r in t.heads.items():
        if r['copies'] and r['tool'] in t.rows:
            ids = [t.rows[x][0]['ident'] for c in r['copies'] for x in t.under(c)]
            facts.append('identifiers: copies, then their tool, then the pattern: '+('yes' if max(ids) < t.rows[r['tool']][0]['ident'] < t.rows[s][0]['ident'] else 'no'))
            out['copied'] += list(copied_fields(t, r))
    try:
        raw = (corpus187.WORK/file).read_bytes()
        streams = [e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATMFBRP']
        past = unbuilt193.history(streams[0]) if len(streams) == 1 else None
    except (OSError, *ERRORS):
        raw = past = None
    for s, r in t.heads.items():
        if len(r['listed']) > 1 and r['places'] > 1 and r['copies']:
            n = len(r['listed'])
            by_place = [t.model(c) for c in r['copies'][:n]] == [t.model(c) for c in r['copies'][n:2*n]]
            facts.append('copies in the list: '+('all features of one place, then the next place' if by_place else 'another order'))
    if past:
        built = {s: max(x['key'] for x in scopes) for s, scopes in past.items()}
        for s in t.booleans:
            keys = [built.get(t.solid_row(x)) for x in (t.solids(t.operand(s))[-1], s)]
            if None not in keys:
                facts.append('the other body was built before the boolean: '+('yes' if keys[0] < keys[1] else 'no'))
        for d in describe(t):
            if d['what'] == 'work object before later features':
                facts.append('features behind the work object have a result: '+('all' if all(t.solid_row(s) in built for s in d['behind']) else 'not all'))
        for s, kind, want, got in came_from(t, past):
            sort = 'boolean' if kind in BOOLEANS else 'another feature' if kind not in REPEATS else 'pattern or mirror with copies' if t.heads[s]['copies'] else 'pattern or mirror without'
            out['history'].append((sort+(', off' if not t.active(s) else ''), 'the same' if want == got else 'the same, the other way round' if want == got[::-1] else 'not the same'))
    if raw:
        try:
            tree = display_of(raw)
            facts += ['a mesh hangs on '+what for _, what in meshes(t, tree)]
            out['drawn'] = [f'{what}: under {under}, drawn: {which}' for _, what, under, which in drawn(t, tree)]
        except (StopIteration, RecursionError, *ERRORS):
            pass
    return key, out


def copied_fields(t, r):
    """(what, how) for the rows and fields of copies: what is copied, left out, kept or taken over from the original."""
    place = [c for c, p in t.place(r['copies']) if p == 0]
    back = {t.model(x): x for c in place for x in t.under(c)}
    for c in place:
        for y in t.under(t.model(c)) if t.model(c) in t.rows else ():
            if t.kind(y) == 'ConstraintDYS':
                named = [serial(x) for x in many(t.link(y, 'elts'))]
                yield 'constraint of a sketch, '+('copied' if y in back else 'left out'), 'all it names is copied' if all(x in back for x in named) else 'it names something left out'
            elif not t.kind(y).startswith(('Brp', 'ShortBrp')) and t.owner(y) in back:
                yield 'row '+t.kind(y), 'copied' if y in back else 'left out'
        for x in t.under(c):
            y, links = t.model(x), t.rows[x][1]['links']
            if y not in t.rows:
                continue
            held = {f['name']: f for f in t.rows[x][0]['fields']}
            for f in t.rows[y][0]['fields']:
                n = f['name']
                how = 'left out' if n not in held else 'a link' if n in links else 'without a value' if held[n]['value'] is None else \
                    'the value of the original' if held[n]['value'] == f['value'] else 'a value of its own'
                yield f'{t.kind(x)}.{n}', how


@lru_cache(4)
def _tree(key):
    return Tree.of(corpus187.spec(key))


def _double(job):
    try:
        a, b = (_tree(k) for k in job)
    except ERRORS:
        return job[1], None
    return job[1], rewired(a, b)


def half(who):
    return 'odd' if who[1] % 2 else 'even'


def measure():
    held = corpus187.parts()
    who = {k: (r['design_number'], r['producer']) for k, r in held.items()}
    keys = sorted(recipes194.last_saves(held))
    rules, by_half, kinds, links, trait, after, past, shown, facts, copied = (Count() for _ in range(10))
    sets, read = {}, 0
    with Pool(2) as pool:
        for key, got in pool.imap_unordered(_single, [(k, held[k]['file']) for k in keys], chunksize=8):
            if got is None:
                continue
            read, w = read+1, who[key]
            for rule, kind, ok in got['rules']:
                rules.add((rule, ok), w)
                by_half.add((rule, half(w), ok), w)
                if not ok:
                    kinds.add((rule, kind), w)
            for name, rows in got['links']:
                links.add((name, None), w)
                for row in rows:
                    links.add((name, row), w)
            for table, found in ((trait, got['traits']), (after, got['pairs']), (past, got['history']), (shown, got['drawn']), (facts, got['facts']), (copied, got['copied'])):
                for x in found:
                    table.add(x, w)
            sets[w] = set(got['traits'])
        changes, pairs = Count(), 0
        for key, got in pool.imap_unordered(_double, sorted(corpus187.pairs(), key=lambda p: who[p[0]]), chunksize=12):
            if got is not None:
                pairs += 1
                for x in got:
                    changes.add(x, who[key])
    return dict(
        note='Each count is [rows, designs, producers]. One save per design, except for the pairs. Kinds and words with fewer than three producers are left out.',
        base=dict(parts=read, designs=len(sets), producers=len({p for _, p in sets}), pairs=pairs),
        rules={r: dict(says=text, keeps=rules.of((r, True)), breaks=rules.of((r, False)),
                       odd=[by_half.n[r, 'odd', True], by_half.n[r, 'odd', True]+by_half.n[r, 'odd', False]],
                       even=[by_half.n[r, 'even', True], by_half.n[r, 'even', True]+by_half.n[r, 'even', False]],
                       breaks_by_kind={k: kinds.of((r, k)) for q, k in kinds.n if q == r and len(kinds.producers[q, k]) >= ENOUGH})
               for r, text in RULES.items()},
        links=link_table(links), facts=facts.table(), history={' | '.join(k): v for k, v in past.table(enough=1).items()},
        display=shown.table(enough=1), follows={' > '.join(k): v for k, v in after.table(60).items()},
        copies=copy_table(copied), pairs=changes.table(enough=1), coverage=coverage(sets), traits=trait.table())


def link_table(links):
    out = {}
    for name, row in links.n:
        if row is None and len(links.producers[name, None]) >= ENOUGH:
            rows = defaultdict(dict)
            for (n, r), _ in links.n.most_common():
                if n == name and r is not None and len(links.producers[n, r]) >= min(ENOUGH, len(links.producers[name, None])):
                    rows[f'{r[0]} · {r[1]}'][r[2]] = links.of((n, r))
            out[name] = dict(seen=links.of((name, None)), rows=rows)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]['seen'][1]))


def copy_table(copied):
    """For rows: copied or left out. For fields: how a copy holds them."""
    out = defaultdict(dict)
    for (what, how), _ in copied.n.most_common():
        if len(copied.producers[what, how]) >= ENOUGH:
            out[what][how] = copied.of((what, how))
    return {k: v for k, v in out.items() if k.startswith(('row ', 'constraint')) or set(v) != {'left out'}}


def coverage(sets):
    """Designs a program covers when it learns one thing after the other, the most needed first."""
    plain = {'a solid without a feature', 'several solids side by side'}
    # An edge keeps its name when it is picked later (H-190), so that asks nothing more of a program.
    sets = {w: {x for x in s if not x.startswith('dress-up: picked after')} for w, s in sets.items()}
    solid = {w: s for w, s in sets.items() if s-plain}
    need, makers = Counter(x for s in solid.values() for x in s), defaultdict(set)
    for (_, p), s in solid.items():
        for x in s:
            makers[x].add(p)
    known, steps, left = set(), [], dict(solid)
    while left:
        # What completes the most designs for each thing it takes. Ties: the smaller step, then the more used one.
        sizes = Counter(frozenset(s-known) for s in left.values())
        best = max(sizes, key=lambda need_: (sum(n for s, n in sizes.items() if s <= need_)/len(need_), -len(need_), sum(need[x] for x in need_), sorted(need_)))
        known |= best
        done = {w for w, s in left.items() if s <= known}
        left = {w: s for w, s in left.items() if w not in done}
        steps.append([sorted(best), len(solid)-len(left)])
        if len(steps) >= 40:
            break
    clean = lambda x: x if len(makers[x]) >= ENOUGH else 'a kind of one or two producers'
    return dict(designs=len(solid), steps=[[[clean(x) for x in found], n] for found, n in steps])


# ---------------------------------------------------------------- the command line

def tight(data, room=''):
    """JSON with short things on one line."""
    flat = json.dumps(data, ensure_ascii=False)
    if len(flat)+len(room) < 150 or not isinstance(data, (dict, list)):
        return flat
    inner = room+' '
    body = [f'{json.dumps(k, ensure_ascii=False)}: {tight(v, inner)}' for k, v in data.items()] if isinstance(data, dict) else [tight(v, inner) for v in data]
    return ('{' if isinstance(data, dict) else '[')+'\n'+inner+(',\n'+inner).join(body)+'\n'+room+('}' if isinstance(data, dict) else ']')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('show', 'check'):
        sub.add_parser(name).add_argument('part')
    sub.add_parser('rows').add_argument('name', nargs='?')
    compare = sub.add_parser('compare')
    compare.add_argument('before')
    compare.add_argument('after')
    sub.add_parser('measure')
    args = parser.parse_args(argv)
    if args.command == 'show':
        for d in describe(Tree.read(args.part)):
            print(json.dumps(d))
    elif args.command == 'check':
        found = check_part(Path(args.part).read_bytes())
        counts = {**json.loads(RECORD.read_text(encoding='utf8'))['rules'], 'mesh': {}}
        for rule, s, kind, text in found:
            keeps, breaks = (counts.get(rule, {}).get(n, [0, 0, 0]) for n in ('keeps', 'breaks'))
            print(f'{rule}: {kind} {s}. Native: {text}'+(f' ({keeps[0]} of {keeps[0]+breaks[0]})' if keeps[0] else ''))
        print(f'{len(found)} findings')
        return bool(found)
    elif args.command == 'rows':
        table = json.loads(RECORD.read_text(encoding='utf8'))['links']
        print(tight(table[args.name] if args.name else {k: v['seen'] for k, v in table.items()}))
    elif args.command == 'compare':
        for text, n in Counter(rewired(Tree.read(args.before), Tree.read(args.after))).items():
            print(n, text)
    else:
        RECORD.write_text(tight(measure())+'\n', encoding='utf8')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
