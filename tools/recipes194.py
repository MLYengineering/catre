"""H-194: the group of rows each feature kind is made of, as CATIA wrote it in public parts.

A feature is one row that owns others: its limits, its dimensions, its
result. This module cuts such a group out of a specification, names every
row by the fields that lead to it (`.EndLimit.Length`) in place of its
serial, and compares the groups of many designs. What comes out is a recipe:
the rows in order, their fields with type and marker, what each one holds,
and how many designs and producers stand behind it.

    python3 -m tools.recipes194 show [KIND]     a recipe from the record, or the list of them
    python3 -m tools.recipes194 check PART      the groups of a part against the recipes and the rules
    python3 -m tools.recipes194 derive          all of it again from the local index (tools.corpus187)

It reads only. A deviation is a lead for a writer. Only CATIA decides.
"""
import argparse
from collections import Counter, defaultdict, namedtuple
import json
from multiprocessing import Pool
from pathlib import Path
import re
import struct

from tools import corpus187, profile98, rows187
from tools.older162 import LIST, Stop

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h194.json'
ERRORS = (Stop, struct.error, IndexError, KeyError, ValueError)
ENOUGH = 3                                  # producers behind a name or a rule before it is given
FIELD = 0x04 | 0x08 | LIST                  # the bits of a marker that do not follow the state: input, output, list
SHORT = {0xe7: 1.0, 0xe8: 0.0, 0xe9: -1.0}  # H-178
MINUS = 0xffffffff
REAL, COUNT, FLAG, TEXT, OCTETS = 0x07, 0x1c, 0x08, 0x12, 0x0a

# In the order of how many public designs use them.
KINDS = ('Pad', 'Pocket', 'EdgeFillet', 'Hole', 'Chamfer', 'Shaft', 'CircPattern', 'Mirror', 'RectPattern', 'Thread',
         'Remove', 'MultiPad', 'Rib', 'Add', 'Split', 'CloseSurface', 'Intersect', 'UserPattern', 'Groove', 'Shell',
         'Slot', 'Assemble', 'ThickSurface', 'Draft', 'Thickness')
BODIES = ('HybridBody', 'MechanicalTool', 'GenerativeTool')
# Rows that belong to something else: a sketch, a body, a name of a face, an edge or a corner (H-190).
NAMED = ('Feature', 'Brp', 'ShortBrp', 'EdgeWireP')
OUTSIDE = ('PRTSketch', 'HybridBody', 'MechanicalTool', 'Formula', 'dimension3d', 'iconicDimension3d', 'MFiconsPlug')
# What a user or the display adds to any row. Left out of every comparison.
LEFT_OUT = {'KWEExternalLink', 'Tolerance', 'Range', 'ListOfValues', 'name', 'CkeName', 'VisuGraph', 'FilletVisuGraph',
            'ShowNoShowStamp', 'VisuOnOff', '__UpdateError', 'TemporaryList', 'CkeAliasName'}
WORDS = {'FirstLimit', 'SecondLimit', 'Direction', 'comment', ''}

Row = namedtuple('Row', 'serial kind role flag value_type magnitude value fields owner links record')
Field = namedtuple('Field', 'name marker type tag value')


def rows_of(spec):
    """{serial: Row} of a specification of R19 or later. Rows that do not read are left out, and counted."""
    doc = rows187.Spec(spec)
    if doc.early:
        raise Stop('before R19', 0)
    out, unread = {}, 0
    for i in range(len(doc.spans)):
        try:
            o, link, _, _ = doc.row(i)
        except ERRORS:
            unread += 1
            continue
        if o.get('opaque'):
            continue
        value = o.get('value')
        if value is None and 'value_at' in o:
            value = SHORT.get(doc.data[o['value_at']])
        fields = []
        for f in o['fields']:
            v = f['value']
            if f['type'] == REAL and f['places']:
                v = [x if x is not None else SHORT.get(doc.data[p])
                     for x, p in zip(v if isinstance(v, list) else [v], f['places'])]
                v = v if isinstance(f['value'], list) else v[0]
            fields.append(Field(f['name'], f['marker'], f['type'], f['tag'], v))
        tag = o.get('tag')
        number, body = doc.types[tag-1] if tag and tag <= len(doc.types) else (None, b'')
        out[o['serial']] = Row(o['serial'], o['kind'], o['role'], o['flag'] & ~4, o.get('value_type'), o.get('magnitude'),
                               value, fields, link['owner'], link['links'], (number, bytes(body).hex()))
    return out, unread


def many(found):
    return found if isinstance(found, list) else [] if found is None else [found]


def listed(rows):
    """What the bodies of a part list, in order: {body serial: [serials]}."""
    return {s: [x for x in many(r.links.get('_FtrList')) if isinstance(x, int) and x in rows]
            for s, r in rows.items() if r.kind in BODIES}


class Group:
    """One feature with the rows that belong to it."""
    def __init__(self, head, rows, children, inside):
        self.head, self.rows, self.about = head, {}, {}
        self.of_part = rows
        todo = [head.serial]
        while todo:
            s = todo.pop()
            self.rows[s] = rows[s]
            for c in children.get(s, ()):
                kind = rows[c].kind
                if c not in inside and kind not in OUTSIDE and not kind.startswith(NAMED):
                    todo.append(c)
        self._name()

    def _name(self):
        self.path = {self.head.serial: ''}
        drives = {s: r for s, r in self.rows.items() if r.kind == 'MFparameter'}
        todo = [self.head.serial]
        while todo:
            s = todo.pop(0)
            row = self.rows[s]
            for name in sorted(row.links):
                if name == '_FtrList':
                    continue
                found = row.links[name]
                for i, x in enumerate(many(found)):
                    if isinstance(x, int) and x in self.rows and x not in self.path and self.rows[x].owner == s:
                        self.path[x] = f'{self.path[s]}.{name}' + (f'[{i}]' if isinstance(found, list) else '')
                        todo.append(x)
        for s in sorted(self.rows):                     # owned, and no field of its owner leads to it
            if s not in self.path and s not in drives:
                self.path[s] = f'{self.path.get(self.rows[s].owner, "?")}/{self.rows[s].kind}'
        for s, r in drives.items():
            self.path[s] = f'drives {self.path.get(r.links.get("MAvalue"), "?")}'
        self.at = {p: self.rows[s] for s, p in self.path.items()}

    def row(self, path=''):
        return self.at.get(path)

    def value(self, path):
        row = self.at.get(path)
        return row.value if row else None

    def field(self, name, path=''):
        row = self.at.get(path)
        return next((f.value for f in row.fields if f.name == name), None) if row else None

    def has(self, name, path=''):
        row = self.at.get(path)
        return bool(row and any(f.name == name for f in row.fields))

    def marker(self, name, path=''):
        return next(f.marker for f in self.at[path].fields if f.name == name)

    def link(self, name, path=''):
        row = self.at.get(path)
        return row.links.get(name) if row else None

    def kind_at(self, name, path=''):
        """Kind of the first thing a field leads to."""
        found = many(self.link(name, path))
        x = found[0] if found else None
        x = x[0] if isinstance(x, tuple) else x
        return self.of_part[x].kind if isinstance(x, int) and x in self.of_part else None

    def label(self, x):
        """A target as what it is: a row of the group by its path, anything else by its kind."""
        if x is None:
            return 'unset'
        if isinstance(x, dict):
            return 'described' if 'described' in x else 'document'
        s, via = x if isinstance(x, tuple) else (x, None)
        if s in self.path:
            text = '@'+re.sub(r'\[\d+\]', '[]', self.path[s])
        elif s in self.of_part:
            row = self.of_part[s]
            kind = 'solid feature' if via in ('ResultOUT', 'ShapeFeatureOut') or row.kind in KINDS else row.kind
            text = f'<{"own " if row.owner in self.path else ""}{kind}>'
        else:
            text = '<not in this part>'
        return text+(f'!{via}' if via else '')

    def holds(self, row, f):
        """What a field holds, as a list of labels: no serials, and no numbers of one design."""
        if f.name == '_FtrList':
            return ['the rows it owns' if row.links.get(f.name) else 'unset']
        if f.name in row.links:
            return sorted({self.label(x) for x in many(row.links[f.name])}) or ['unset']
        v = f.value
        if v is None:
            return ['unset']
        if f.type == REAL:
            return ['reals' if isinstance(v, list) else 'a real']
        if isinstance(v, (list, bytes)):
            return ['octets' if isinstance(v, bytes) else 'numbers']
        if isinstance(v, str):
            return [v if v in WORDS else 'text']
        return [str(v-(1 << 32) if v == MINUS else v)]

    def fields(self, row):
        """The fields that are compared."""
        return [f for f in row.fields if f.name not in LEFT_OUT and not (f.name == 'MMAlias' and row is self.head)
                and not (f.name == 'Valby' and self.holds(row, f) != ['@.SymRel'])]

    def form(self, full=True):
        """The normal form: rows by path, fields by name. Entries of a list that are alike count once.

        In full it says what each field holds. Anything outside the group is then only said to be there.
        """
        out = set()
        for s, row in self.rows.items():
            fields = []
            for f in self.fields(row):
                held = {'<outside>' if x.startswith('<') else x for x in self.holds(row, f)}
                fields.append((f.name, f.type)+((f.marker & FIELD, ' + '.join(sorted(held))) if full else ()))
            value = str(row.value) if full and row.value_type == 0x92 else ''
            out.add((re.sub(r'\[\d+\]', '[]', self.path[s]), row.kind, row.magnitude or '', value, tuple(sorted(fields))))
        return tuple(sorted(out))


def groups(rows, kinds=KINDS):
    """Every feature of those kinds that stands in a body, in the order of the serials."""
    children = defaultdict(list)
    for s, r in rows.items():
        children[r.owner].append(s)
    inside = {x for found in listed(rows).values() for x in found}
    return [Group(r, rows, children, inside) for s, r in sorted(rows.items()) if r.kind in kinds and s in inside]


def bodies(rows):
    """[(label, Group)] of the rows of the bodies alone: what a main body holds and what a further one does."""
    main = next((r.links.get('MainTool') for r in rows.values() if r.kind == 'MechanicalPart'), None)
    return [(f'{r.kind}, {"main" if s == main else "further"} body', Group(r, rows, {}, set()))
            for s, r in sorted(rows.items()) if r.kind in ('HybridBody', 'MechanicalTool')]


# The rules. Each gives True, False, or None where it has nothing to say about a group.

def _near(a, b):
    return a is not None and b is not None and abs(a-b) <= 1e-6*max(1, abs(a), abs(b))


def _limits(g):
    return [(side, g.value(f'.{side}.Type')) for side in ('EndLimit', 'StartLimit') if g.value(f'.{side}.Type') is not None]


def _mirrored(g):
    """The second limit follows the first."""
    row = next((r for p, r in g.at.items() if p.startswith('.SymRel.Components')), None)
    return None if row is None else row.value == 2


def _all(found):
    found = [x for x in found if x is not None]
    return all(found) if found else None


def _driven(*pairs):
    """Each (path of a dimension, whether it is in force): a driving row exists exactly then."""
    return all((f'drives {path}' in g.at) == bool(want) for g, path, want in pairs)


def rule_reference(g):
    return _all([(g.link('Init', '.'+s) is not None) == (t in (4, 5)) for s, t in _limits(g)])


PLANAR = {'FeatureFSUR', 'GSMPlane', 'Plane2DL'}


def rule_plane_or_surface(g):
    return _all([(g.kind_at('Init', '.'+s) in PLANAR) == (t == 4) for s, t in _limits(g) if t in (4, 5)])


def rule_offset_row(g):
    return _all([None if t == 1 else (f'.{s}.OffsetFromSurface' in g.at) == (t != 0) for s, t in _limits(g)])


def rule_driven_limits(g):
    return _all([_driven((g, f'.{s}.Length', t in (0, 1) and not (s == 'StartLimit' and _mirrored(g)))) for s, t in _limits(g)])


def rule_mirrored(g):
    m = _mirrored(g)
    if m is None:
        return None
    follows = g.label(g.link('Valby', '.StartLimit.Length')) == '@.SymRel'
    return follows == m and (not m or _near(g.value('.StartLimit.Length'), g.value('.EndLimit.Length')))


def rule_thin(g):
    thin = g.field('Thin') == 1
    return _driven((g, '.ThickThin1', thin), (g, '.ThickThin2', thin))


def rule_axis(g):
    """No Axis: the profile is a sketch with a centre line."""
    if g.link('Axis') is not None:
        return None
    found = many(g.link('ProfileList', '.Profile'))
    sketch = g.of_part.get(found[0]) if found and isinstance(found[0], int) else None
    return bool(sketch and sketch.links.get('CurrentCenterLine'))


def rule_turn(g):
    """Two angles, or two limits with an angle each."""
    angles = g.link('EndAngle') is not None and g.link('StartAngle') is not None
    limits = g.link('EndLimit') is not None and g.link('StartLimit') is not None
    return angles != limits


def rule_hole_kind(g):
    want = {0: None, 1: 'HoleTaperedType', 2: 'HoleCounterBoredType', 3: 'HoleCounterSunkType', 4: 'HoleCounterDrilledType'}
    return g.field('Type') in want and g.kind_at('TypeObject') == want[g.field('Type')]


def rule_hole_reference(g):
    t = g.value('.StartLimit.Type')
    return (g.link('Init', '.StartLimit') is not None) == (t in (4, 5))


def rule_hole_bottom(g):
    return (g.field('BottomType') == 2) == (g.value('.StartLimit.Type') >= 2)


def rule_hole_tip(g):
    """A tip has an angle that counts, a flat bottom has none. Where the hole ends at something either was seen."""
    kind = g.field('BottomType')
    return None if kind == 2 else ('drives .StartLimit.BottomAngle' in g.at) == (kind == 1)


def rule_hole_driven(g):
    thread = g.field('ThreadType') == 1
    return _driven((g, '.Diameter', True), (g, '.StartLimit.Length', True), (g, '.DiameterThread', thread), (g, '.ThreadDepth', thread))


def rule_hole_depth(g):
    """The marker of the depth has the input bit only while the depth counts."""
    return bool(g.marker('Length', '.StartLimit') & 4) == (g.value('.StartLimit.Type') in (0, 1))


def rule_list(g):
    """_FtrList names every row the feature owns, but for three that only their own field names."""
    quiet = {g.link(name) for name in ('Shape', 'GenerTool', 'link')}
    return sorted(x for x in many(g.link('_FtrList')) if isinstance(x, int)) == sorted(
        s for s, r in g.of_part.items() if r.owner == g.head.serial and s not in quiet)


def rule_countersink(g):
    """Mode names the two sizes that count."""
    if g.field('Type') != 3:
        return None
    unused = {0: 'Diameter', 1: 'Angle', 2: 'Depth'}[g.field('Mode', '.TypeObject')]
    return _driven(*((g, f'.TypeObject.{x}', x != unused) for x in ('Diameter', 'Angle', 'Depth')))


def _ribbons(g):
    return [f'.RibbonList[{i}]' for i in range(len(many(g.link('RibbonList'))))]


def rule_first_ribbon(g):
    """The size stands at the first ribbon only."""
    field = 'Radius' if g.head.kind == 'EdgeFillet' else 'Length1'
    return [g.link(field, p) is not None for p in _ribbons(g)] == [True]+[False]*(len(_ribbons(g))-1)


def rule_one_edge(g):
    """Two ways: every ribbon names one, or the first holds the radius alone and VarEdgeRibbon rows name the edges."""
    named = [len(many(g.link('ObjectList', p))) for p in _ribbons(g)]
    later = [g.row(p).kind for p in _ribbons(g)[1:]]
    return named == [1]*len(named) or named == [0]+[1]*(len(named)-1) and 'VarEdgeRibbon' in later


def rule_chamfer_mode(g):
    """Mode 1 leaves the second length at 1 mm, mode 0 the angle at 45 degrees."""
    mode = g.field('Mode', '.RibbonList[0]')
    if mode == 1:
        return _near(g.value('.RibbonList[0].Length2'), 1)
    return _near(g.value('.RibbonList[0].Angle'), 45) if mode == 0 else None


def rule_crown(g):
    """Full turn: a relation gives the step, 360 over the number."""
    full = g.field('CompleteCrown') == 1
    relation = g.row('.link')
    active = relation is not None and any(p.startswith('.link.Components') and r.value == 2 for p, r in g.at.items())
    step = g.value('.AngularStep') or 0
    return full == active and (not full or _near(abs(step)*(g.value('.AngularNumber') or 0), 360))


def rule_sites(g):
    """Two counts and an entry for each instance but the first."""
    posj = g.field('Posj', '.Site') or []
    return len(posj) >= 2 and len(posj) == posj[0]*posj[1]+1


def rule_site_counts(g):
    posj = (g.field('Posj', '.Site') or [])[:2]
    a, b = {'RectPattern': ('.Nb1', '.Nb2'), 'CircPattern': ('.RadialNumber', '.AngularNumber')}[g.head.kind]
    return posj == [g.value(a), g.value(b)]


def rule_seed(g):
    """One patterned feature: it is the one whose result comes in."""
    item = g.link('Item')
    if item is None or g.row('.GenerTool'):
        return None
    came = g.link('ResultIN')
    return isinstance(came, tuple) and came[0] == item


def rule_user_count(g):
    """The number that InstanceNumberList leaves out is the point of the feature itself."""
    n, numbers = g.value('.NbCopy'), g.field('InstanceNumberList') or []
    return n-1 == len(many(g.link('VertexList'))) == len(numbers) and numbers == sorted(set(numbers))


def rule_pattern_list(g):
    """Listed features: a copy of each stands in a tool of the pattern."""
    several = any('ResultOUT' in g.of_part[x].links for x in many(g.link('ListSpec')) if isinstance(x, int) and x in g.of_part)
    return (g.row('.GenerTool') is not None) == several


def rule_thread_side(g):
    return (g.field('TypeThread') == 1) == (g.value('.Diameter') > g.value('.SupportDiameter')+1e-9)


def rule_tool(g):
    """One body: in ToolList, or as the result of a body in SecondOperand."""
    found = many(g.link('ToolList'))+many(g.link('SecondOperand'))
    kinds = [g.of_part[x[0] if isinstance(x, tuple) else x].kind for x in found]
    own = g.of_part[found[0][0] if isinstance(found[0], tuple) else found[0]].owner == g.head.serial
    return len(found) == 1 and kinds[0] in BODIES and own == (g.of_part[g.head.owner].kind == 'HybridBody')


def rule_result(g):
    """The result is a Solid of its own, or what comes in if the feature is off."""
    return g.label(g.link('ResultOUT')) == '@.ResultOUT' and g.row('.ResultOUT').kind == 'Solid'


def rule_activity(g):
    """NewActivity says on or off. Where it is unset an own Activity row stands."""
    return (g.field('NewActivity') in (0, 1)) != (g.link('Activity') is not None)


PRISM, TURN = ('Pad', 'Pocket'), ('Shaft', 'Groove')
RULES = [
    ('reference', PRISM, 'Init of a limit is filled exactly for the types 4 and 5', rule_reference),
    ('plane or surface', PRISM, 'type 4 leads to a plane or a flat face, type 5 to anything else', rule_plane_or_surface),
    ('offset row', PRISM, 'a limit has the row OffsetFromSurface exactly if its type is not 0. Type 1 has it or not', rule_offset_row),
    ('driven limits', PRISM, 'the length of a limit has a driving row exactly for the types 0 and 1, and not if it mirrors the first', rule_driven_limits),
    ('mirrored extent', PRISM, 'SymRel active is 2 exactly if the second length names SymRel as its source, and then both are equal', rule_mirrored),
    ('thin', PRISM+TURN, 'ThickThin1 and ThickThin2 have driving rows exactly if Thin is 1', rule_thin),
    ('axis', TURN, 'without an Axis the profile is a sketch with a centre line', rule_axis),
    ('turn', TURN, 'either StartAngle and EndAngle, or StartLimit and EndLimit', rule_turn),
    ('hole kind', ('Hole',), 'Type 0, 1, 2, 3, 4 and TypeObject unset, tapered, counterbored, countersunk, counterdrilled', rule_hole_kind),
    ('hole reference', ('Hole',), 'Init of StartLimit is filled exactly for the types 4 and 5', rule_hole_reference),
    ('hole bottom', ('Hole',), 'BottomType is 2 exactly if the hole ends at something', rule_hole_bottom),
    ('hole tip', ('Hole',), 'BottomType 1: BottomAngle has a driving row, 0: it has none', rule_hole_tip),
    ('hole driven', ('Hole',), 'driving rows: Diameter and depth always, both thread sizes exactly for ThreadType 1', rule_hole_driven),
    ('hole depth', ('Hole',), 'the marker of Length is an input exactly for the types 0 and 1', rule_hole_depth),
    ('countersink', ('Hole',), 'Mode 0: Depth and Angle have driving rows, 1: Depth and Diameter, 2: Diameter and Angle', rule_countersink),
    ('first ribbon', ('EdgeFillet', 'Chamfer'), 'the size stands at the first ribbon and at no other', rule_first_ribbon),
    ('one edge', ('EdgeFillet', 'Chamfer'), 'each ribbon lists one edge or face, or the first lists none and VarEdgeRibbon rows list them', rule_one_edge),
    ('chamfer mode', ('Chamfer',), 'Mode 1 leaves Length2 at its default of 1 mm, Mode 0 leaves Angle at 45 degrees', rule_chamfer_mode),
    ('full turn', ('CircPattern',), 'CompleteCrown 1 goes with an active relation, and then step times number is 360', rule_crown),
    ('sites', ('RectPattern', 'CircPattern', 'UserPattern'), 'Posj is two counts and an entry for each instance but the first', rule_sites),
    ('site counts', ('RectPattern', 'CircPattern'), 'the two counts are those of the pattern', rule_site_counts),
    ('seed', ('RectPattern', 'CircPattern', 'UserPattern'), 'Item is the feature whose result comes in', rule_seed),
    ('user count', ('UserPattern',), 'NbCopy is one more than the points of VertexList, InstanceNumberList holds a rising number for each of them', rule_user_count),
    ('copied tool', ('Mirror', 'RectPattern', 'CircPattern'), 'GenerTool exists exactly if ListSpec names features. From R27 on it does not', rule_pattern_list),
    ('thread side', ('Thread',), 'TypeThread is 1 exactly if the thread is wider than its cylinder', rule_thread_side),
    ('one body', ('Add', 'Remove', 'Assemble', 'Intersect'), 'the operand is one body. In a HybridBody the feature owns it, in a MechanicalTool the part does', rule_tool),
    ('owned list', KINDS, '_FtrList names exactly the rows the feature owns, but for those of Shape, GenerTool and link', rule_list),
    ('own result', KINDS, 'ResultOUT is a Solid of the feature', rule_result),
    ('activity', KINDS, 'either NewActivity is 0 or 1, or an own Activity row stands', rule_activity),
]


def broken(g):
    """Names of the rules a group breaks."""
    out = []
    for name, kinds, _, rule in RULES:
        if g.head.kind in kinds:
            try:
                if rule(g) is False:
                    out.append(name)
            except (TypeError, KeyError, IndexError, AttributeError):       # a row the rule needs is not there
                out.append(name)
    return out


# Recipes: what many groups have in common.

def algorithm(octets):
    """_AlgorithmConfiguration: [(identifier, version)], 20 bytes each behind a head of 21."""
    if len(octets) < 21 or (len(octets)-21) % 20:
        raise ValueError('not an algorithm configuration')
    return [(octets[i:i+16].hex(), struct.unpack_from('<I', octets, i+16)[0]) for i in range(21, len(octets), 20)]


class Tally:
    """How often, in how many designs, of how many producers."""
    def __init__(self):
        self.n, self.designs, self.producers = 0, set(), set()

    def add(self, who):
        self.n += 1
        self.designs.add(who[0])
        self.producers.add(who[1])
        return self

    def __call__(self):
        return [self.n, len(self.designs), len(self.producers)]


def _table():
    return defaultdict(Tally)


class Recipe:
    def __init__(self, kind, enough=ENOUGH):
        self.enough = enough
        self.kind, self.all, self.releases = kind, Tally(), _table()
        self.rows, self.forms, self.shapes, self.orders, self.lists = {}, _table(), _table(), _table(), _table()
        self.owners, self.octets = _table(), _table()

    def add(self, g, who, release=''):
        self.all.add(who)
        self.releases[release].add(who)
        self.owners[g.of_part[g.head.owner].kind if g.head.owner in g.of_part else 'none'].add(who)
        octets = g.field('_AlgorithmConfiguration')
        if octets:
            self.octets[release, octets.hex()].add(who)
        self.forms[g.form()].add(who)
        self.shapes[g.form(False)].add(who)
        plain = lambda s: re.sub(r'\[\d+\]', '[]', g.path[s])
        self.orders[tuple(dict.fromkeys(plain(s) or 'the feature' for s in sorted(g.rows)))].add(who)
        self.lists[tuple(dict.fromkeys(plain(x) if x in g.path else g.label(x) for x in many(g.link('_FtrList'))
                                       if isinstance(x, int)))].add(who)
        for s, row in g.rows.items():
            e = self.rows.setdefault(plain(s), dict(all=Tally(), groups=set(), kinds=_table(), roles=_table(), values=_table(),
                                                    sizes=_table(), fields={}, records=_table(), flags=_table()))
            e['all'].add(who)
            e['groups'].add(self.all.n)
            e['kinds'][row.kind].add(who)
            e['roles'][row.role].add(who)
            e['flags'][row.flag].add(who)
            e['records'][(release, row.kind)+row.record].add(who)
            if row.value_type is not None:
                e['values'][f'{row.value_type:02x} {row.magnitude}'].add(who)
                if row.value is not None and not isinstance(row.value, str):
                    e['sizes'][round(row.value, 6)].add(who)
            for place, f in enumerate(g.fields(row)):
                x = e['fields'].setdefault(f.name, dict(all=Tally(), types=_table(), markers=_table(), tags=_table(),
                                                        holds=_table(), places=Counter(), reals=_table()))
                x['all'].add(who)
                x['types'][f.type].add(who)
                x['markers'][f.marker].add(who)
                x['tags'][f.tag].add(who)
                for held in g.holds(row, f):
                    x['holds'][held].add(who)
                x['places'][place] += 1
                if isinstance(f.value, float):
                    x['reals'][f.value].add(who)

    def plain(self):
        """As data. A name that fewer than `enough` producers use is not given."""
        def top(table, most=8, text=str):
            ranked = sorted(table.items(), key=lambda kv: (-len(kv[1].designs), -kv[1].n, str(kv[0])))
            return {text(k): t() for k, t in ranked if len(t.producers) >= self.enough}, ranked[:most]
        rows = {}
        for path, e in self.rows.items():
            if len(e['all'].producers) < self.enough:
                continue
            fields = {}
            order = sorted(e['fields'].items(), key=lambda kv: (sum(p*n for p, n in kv[1]['places'].items())/kv[1]['all'].n, kv[0]))
            for name, x in order:
                if len(x['all'].producers) < self.enough:
                    continue
                marker = max(x['markers'].items(), key=lambda kv: (len(kv[1].designs), kv[0]))[0]
                kept = top(x['holds'])[0]
                holds = dict(list(kept.items())[:16])
                fields[name] = dict(type=[f'{t:02x}' for t in sorted(x['types'], key=lambda t: -x['types'][t].n)],
                                    marker=f'{marker:02x}', kinds_of_marker=sorted({f'{m & FIELD:02x}' for m in x['markers']}), tag=top(x['tags'])[1][0][0], seen=x['all'](),
                                    always=x['all'].n == e['all'].n, holds=holds)
                if x['reals']:
                    fields[name]['reals'] = dict(list(top(x['reals'], text=lambda v: f'{v:g}')[0].items())[:4])
            kinds = top(e['kinds'])[0]
            rows[path or 'the feature'] = dict(
                kind=list(kinds), role=list(top(e['roles'])[0])[:3], flag=max(e['flags'].items(), key=lambda kv: kv[1].n)[0],
                seen=e['all'](), groups=len(e['groups']), always=len(e['groups']) == self.all.n, value=list(top(e['values'])[0])[:3],
                sizes=dict(list(top(e['sizes'], text=lambda v: f'{v:g}')[0].items())[:8]), fields=fields)
        octets = {}
        for (release, held), t in sorted(self.octets.items(), key=lambda kv: -len(kv[1].designs)):
            octets.setdefault(release, dict(octets=held, seen=t()))
        form, held = max(self.forms.items(), key=lambda kv: (len(kv[1].designs), kv[1].n))
        shape, shaped = max(self.shapes.items(), key=lambda kv: (len(kv[1].designs), kv[1].n))
        order, ordered = max(self.orders.items(), key=lambda kv: (len(kv[1].designs), kv[1].n))
        lists, in_list = max(self.lists.items(), key=lambda kv: (len(kv[1].designs), kv[1].n))
        return dict(seen=self.all(), releases={k: v() for k, v in sorted(self.releases.items())}, algorithm=octets, owned_by=top(self.owners)[0],
                    most_common=dict(exactly=held(), forms=len(self.forms), rows_and_fields_alike=shaped(), shapes=len(self.shapes),
                                     rows=[dict(row=p or 'the feature', value=v, holds={
                                         f[0]: f[3] for f in fs if f[3] != 'unset' and f[0] in rows[p or 'the feature']['fields']})
                                           for p, _, _, v, fs in form if (p or 'the feature') in rows]),
                    order_of_rows=dict(rows=[p for p in order if p in rows], seen=ordered(), orders=len(self.orders)),
                    order_of_list=dict(rows=[p for p in lists if p in rows or p[0] == '<'], seen=in_list(), orders=len(self.lists)), rows=rows)


def compare(g, recipe):
    """What a group holds that the recipe does not, and the other way round: (class, row, field, text)."""
    out, seen = [], defaultdict(int)
    for s, row in g.rows.items():
        path = re.sub(r'\[\d+\]', '[]', g.path[s]) or 'the feature'
        seen[path] += 1
        e = recipe['rows'].get(path)
        if e is None or row.kind not in e['kind']:
            out.append(('new', path, '', f'a row {row.kind} that the recipe does not have'))
            continue
        names = {f.name for f in row.fields}
        for name, x in e['fields'].items():
            if x['always'] and name not in names:
                out.append(('missing', path, name, 'a field that is always there'))
        for f in g.fields(row):
            x = e['fields'].get(f.name)
            if x is None:
                out.append(('new', path, f.name, 'a field that was never seen'))
            elif f'{f.type:02x}' not in x['type'] or f'{f.marker & FIELD:02x}' not in x['kinds_of_marker']:
                out.append(('differs', path, f.name, f'type {f.type:02x} marker {f.marker:02x}, seen {x["type"][0]} {x["marker"]}'))
            else:
                out += [('new', path, f.name, f'holds {held}') for held in g.holds(row, f) if held not in x['holds']]
        if row.value_type == 0x92 and e['sizes'] and f'{row.value:g}' not in e['sizes']:
            out.append(('new', path, '', f'value {row.value}'))
    for path, e in recipe['rows'].items():
        if e['always'] and not seen[path]:
            out.append(('missing', path, '', f'a row {e["kind"][0]} that is always there'))
    return out+[('rule', '', name, text) for name, _, text, _ in RULES if name in broken(g)]


def spec_of(raw):
    """The specification inside a part, or the bytes themselves if they are one."""
    if raw[:4] == b'OSMX':
        return raw
    return next(e['payload'] for e in profile98.catalog(raw)[0] if e['type'] == 'CATPrtCont')


def check(raw, recipes=None):
    """[(number, kind, findings)] for every feature of a part. Names of the part are not repeated."""
    recipes = recipes or json.loads(RECORD.read_text())['recipes']
    rows, _ = rows_of(spec_of(raw))
    return [(i, g.head.kind, compare(g, recipes[g.head.kind])) for i, g in enumerate(groups(rows)) if g.head.kind in recipes]


# The whole part: which bodies, which kinds, how results follow each other.

ALONE = {'PRTSketch', 'String', 'GSMPlane', 'GSMPoint', 'GSMLine'}


def survey(rows):
    """What a feature tree holds, without names."""
    lists = listed(rows)
    main = next((r.links.get('MainTool') for r in rows.values() if r.kind == 'MechanicalPart'), None)
    bodies = {s: x for s, x in lists.items() if rows[s].kind != 'GenerativeTool'}
    out = dict(main=rows[main].kind if main in rows else None, bodies=len(bodies), solid=Counter(), other=Counter(),
               chain=Counter(), sketch=Counter(), names=False, sets=Counter(), body=Counter())
    for body, members in bodies.items():
        before = None
        for s in members:
            r = rows[s]
            if 'ResultOUT' not in r.links and r.kind != 'Solid':
                out['other'][r.kind] += 1
                continue
            out['solid'][r.kind] += 1
            came = r.links.get('ResultIN')
            if r.kind != 'Solid':
                came = came[0] if isinstance(came, tuple) else came
                out['chain']['the one before in the list' if came == before and before else 'nothing, and it is the first' if came is None and before is None
                             else 'nothing, and others stand before it' if came is None else 'another'] += 1
            before = s
        part = rows.get(rows[body].owner)
        on_list = part is not None and body in many(part.links.get('_FtrList'))
        where = 'the part, and in its list' if on_list and part.kind == 'MechanicalPart' else 'a boolean feature, and in its list' if on_list else 'elsewhere'
        out['body'][f'{rows[body].kind}, {"main" if body == main else "further"}: owned by {where}'] += 1
        if rows[body].kind == 'MechanicalTool':
            shown = rows[body].links.get('ResultOUT')
            shown = shown[0] if isinstance(shown, tuple) else shown
            out['body']['MechanicalTool: ResultOUT is '+('that of its last feature' if shown == before else 'another')] += 1
    for r in rows.values():
        if r.kind in ('FeatureFSUR', 'FeatureRSUR', 'FeatureREDGE', 'FeatureFEDGE', 'FeatureIntersectionEdge', 'FeatureBORDERREDGE',
                      'FeatureFVERTEX', 'FeatureBORDERFVERTEX', 'FeatureAXIS'):
            out['names'] = True
        if r.kind == 'GSMTool':
            for x in many(r.links.get('_FtrList')):
                if isinstance(x, int) and x in rows:
                    out['sets'][rows[x].kind] += 1
        if r.kind == 'Profile':
            for x in many(r.links.get('ProfileList')):
                if isinstance(x, int) and x in rows and rows[x].kind == 'PRTSketch' and r.owner in rows:
                    body, own = rows.get(rows[r.owner].owner), rows[x].owner
                    if body and body.kind in BODIES and own in rows:
                        where = 'the feature' if own == r.owner else 'the body' if own == body.serial else 'a set' if rows[own].kind == 'GSMTool' else 'elsewhere'
                        out['sketch'][f'{body.kind}: {where}'] += 1
    numbers = defaultdict(set)
    for r in rows.values():
        if r.record[1]:
            numbers[r.record[1][:36]].add(r.record[0])
    out['numbers'] = Counter('one number' if len(n) == 1 else 'several' for n in numbers.values())
    out['sets']['relations'] = sum(r.kind == 'RelationExpFct' and r.owner in rows and rows[r.owner].kind == 'RelationSet' for r in rows.values())
    return out


def _read(key):
    try:
        rows, unread = rows_of(corpus187.spec(key))
    except ERRORS:
        return key, None, None, 0
    found = groups(rows)
    children = defaultdict(set)
    for s, r in rows.items():
        children[r.owner].add(s)
    for g in found:                     # only what the group leads to is kept
        near = set(g.rows) | {g.head.owner} | children[g.head.serial]
        for r in list(g.rows.values()):
            for x in r.links.values():
                near |= {y[0] if isinstance(y, tuple) else y for y in many(x) if not isinstance(y, dict)}
        near |= {r.owner for s in list(near) if (r := rows.get(s))}
        g.of_part = {s: rows[s] for s in near if s in rows}
    alone = bodies(rows)
    for _, g in alone:
        near = {s for s, r in rows.items() if r.owner == g.head.serial} | {g.head.owner} | {x[0] if isinstance(x, tuple) else x for v in g.head.links.values() for x in many(v) if not isinstance(x, dict)}
        g.of_part = {s: rows[s] for s in near if s in rows}
    return key, found+alone, survey(rows), unread


def read_all(keys, held):
    with Pool(2) as pool:
        for key, found, tree, unread in pool.imap_unordered(_read, keys, chunksize=8):
            yield held[key], key, found, tree, unread


def measure(pairs_of_groups):
    """Each rule over (group, who): [groups that keep it, groups it speaks about, designs, producers, broken in designs]."""
    table = {}
    for name, kinds, text, rule in RULES:
        ok, spoken, bad = Tally(), Tally(), Tally()
        for g, who in pairs_of_groups:
            if g.head.kind not in kinds:
                continue
            try:
                said = rule(g)
            except (TypeError, KeyError, IndexError, AttributeError):
                said = False
            if said is None:
                continue
            spoken.add(who)
            (ok if said else bad).add(who)
        table[name] = dict(kinds=list(kinds) if len(kinds) < len(KINDS) else 'all', rule=text, keeps=ok(), of=spoken(), breaks=bad())
    return table


def learn(pairs_of_groups, enough=ENOUGH):
    out = {}
    for g, who, release in pairs_of_groups:
        out.setdefault(g.head.kind, Recipe(g.head.kind, enough)).add(g, who, release)
    return out


def transfer(taught, asked):
    """Recipes learned from one set of producers, asked about the groups of the others."""
    recipes = {k: r.plain() for k, r in learn(taught, 1).items()}
    table = {}
    for g, who, _ in asked:
        e = table.setdefault(g.head.kind, dict(all=Tally(), clean=Tally(), why=_table()))
        e['all'].add(who)
        if g.head.kind not in recipes:
            e['why']['no recipe'].add(who)
            continue
        found = compare(g, recipes[g.head.kind])
        if not found:
            e['clean'].add(who)
        for c in {(c, p, f) for c, p, f, _ in found}:
            e['why'][c].add(who)
    return {k: dict(asked=e['all'](), no_deviation=e['clean'](),
                    deviations={' | '.join(c) if isinstance(c, tuple) else c: t() for c, t in
                                sorted(e['why'].items(), key=lambda kv: -len(kv[1].designs)) if len(t.producers) >= ENOUGH},
                    deviations_of_one_or_two_producers=sum(len(t.producers) < ENOUGH for t in e['why'].values()))
            for k, e in table.items()}


def limit_table(pairs_of_groups):
    """Each limit type of Pad and Pocket: how often, what Init leads to, and what stands beside it."""
    table = {}
    for g, who in pairs_of_groups:
        if g.head.kind not in PRISM:
            continue
        for side, t in _limits(g):
            e = table.setdefault(f'{g.head.kind} {side} {t}', dict(all=Tally(), init=_table(), offset=Tally(), driven=Tally(), mirrored=Tally(), offsets=_table()))
            e['all'].add(who)
            e['init'][g.kind_at('Init', '.'+side) or 'unset'].add(who)
            if f'.{side}.OffsetFromSurface' in g.at:
                e['offset'].add(who)
                e['offsets']['0 mm' if g.value(f'.{side}.OffsetFromSurface') == 0 else 'another'].add(who)
            if f'drives .{side}.Length' in g.at:
                e['driven'].add(who)
            if side == 'StartLimit' and _mirrored(g):
                e['mirrored'].add(who)
    return {k: dict(seen=e['all'](), init={a: t() for a, t in e['init'].items() if len(t.producers) >= ENOUGH}, offset_row=e['offset'](),
                    offset={a: t() for a, t in e['offsets'].items()}, length_has_a_driving_row=e['driven'](), mirrors_the_first=e['mirrored']())
            for k, e in sorted(table.items())}


def sides(raw):
    """Which side of its plane a Pad or Pocket grows to, by the numbers the stored solid holds.

    Only for a sketch on a reference plane of the part, a length of its own above 1 mm that stands in no
    sketch and in no other limit. Gives (kind, limit, Rev, length found with a plus, with a minus).
    """
    entries = profile98.catalog(raw)[0]
    rows, _ = rows_of(next(e['payload'] for e in entries if e['type'] == 'CATPrtCont'))
    stored = b''.join(e['payload'] for e in entries if e['type'] != 'CATPrtCont')
    drawn = {abs(x) for r in rows.values() if r.kind in ('2DPoint', '2DLine', '2DCircle') for f in r.fields if f.name == 'DataBloc'
             for x in (f.value or []) if isinstance(x, float)}
    todo = []
    for g in groups(rows, PRISM):
        sketch = rows.get((many(g.link('ProfileList', '.Profile')) or [None])[0])
        frame = rows.get(sketch.links.get('AbsoluteAxis')) if sketch and sketch.kind == 'PRTSketch' else None
        plane = rows.get((many(frame.links.get('GenerElts')) or [None])[0]) if frame else None
        if plane is None or plane.kind != 'GSMPlane' or rows[plane.owner].kind != 'MechanicalPart' or g.field('NewActivity') != 1:
            continue
        if g.label(g.link('Direction', '.Direction')) != '@.Profile':
            continue
        todo += [(g, side, g.value(f'.{side}.Length')) for side, t in _limits(g) if t in (0, 1)]
    often = Counter(abs(v) for _, _, v in todo if v)
    return [(g.head.kind, side, g.field('Rev', '.Direction'), struct.pack('<d', v) in stored, struct.pack('<d', -v) in stored)
            for g, side, v in todo if v and v > 1 and v not in drawn and often[v] == 1]


def _sides(row):
    try:
        return sides((corpus187.WORK/row['file']).read_bytes())
    except ERRORS+(StopIteration, OSError):
        return []


def side_table(held, keys):
    """The side with Rev 0 is the one the axis points to for EndLimit, and the other one for StartLimit."""
    table = _table()
    keys = sorted(keys)
    with Pool(2) as pool:
        for k, found in zip(keys, pool.map(_sides, [held[k] for k in keys], chunksize=8)):
            for kind, side, rev, plus, minus in found:
                expected, other = (plus, minus) if (side == 'EndLimit') == (rev == 0) else (minus, plus)
                what = 'on both sides' if expected and other else 'on neither' if not expected and not other else 'on the expected side only' if expected else 'on the other side only'
                table[f'{kind} {side} Rev {rev}: {what}'].add((held[k]['design_number'], held[k]['producer']))
    return {k: t() for k, t in sorted(table.items())}


def last_saves(held):
    """One save per design: one that no other save follows, and of those the largest."""
    followed = {a for a, _ in corpus187.pairs()}
    best = {}
    for k, r in held.items():
        rank = (k not in followed, r['bytes'], k)
        if r['design_number'] not in best or rank > best[r['design_number']][0]:
            best[r['design_number']] = rank, k
    return {k for _, k in best.values()}


WRITTEN = {'Pad', 'Pocket', 'Hole'}


def reach(trees):
    """Share of designs whose bodies hold only kinds with a recipe. trees: [(who, survey)], one save per design."""
    solid = [(w, t) for w, t in trees if set(t['solid'])-{'Solid'}]
    within = lambda t, kinds: set(t['solid']) <= kinds
    plain = lambda t: set(t['other']) <= ALONE and not t['sets'].keys()-{'relations', 'PRTSketch', 'GSMPlane', 'GSMPoint', 'GSMLine'}
    def count(test):
        t = Tally()
        for w, x in solid:
            if test(x):
                t.add(w)
        return t()
    kinds, curve, known = Counter(), [], set()
    makers = defaultdict(set)
    for w, t in solid:
        kinds.update(t['solid'].keys())
        for k in t['solid']:
            makers[k].add(w[1])
    order = [k for k, _ in kinds.most_common() if k in KINDS]
    for k in order:
        known.add(k)
        curve.append([k, kinds[k], count(lambda t: within(t, known))[1]])
    recipes = set(KINDS)
    imported = [w for w, t in trees if 'Solid' in t['solid']]
    return dict(designs=len(trees), designs_with_a_solid_feature=count(lambda t: True),
                designs_with_a_solid_that_has_no_feature=[len(imported), len({w[1] for w in imported})], kinds_by_designs=curve,
                bodies_hold_only=dict(pad_pocket_hole=count(lambda t: within(t, WRITTEN)), kinds_with_a_recipe=count(lambda t: within(t, recipes))),
                and_wireframe_no_more_than_planes_points_lines_sketches=dict(
                    pad_pocket_hole=count(lambda t: within(t, WRITTEN) and plain(t)), kinds_with_a_recipe=count(lambda t: within(t, recipes) and plain(t))),
                and_no_face_or_edge_is_named=dict(
                    pad_pocket_hole=count(lambda t: within(t, WRITTEN) and plain(t) and not t['names']),
                    kinds_with_a_recipe=count(lambda t: within(t, recipes) and plain(t) and not t['names'])),
                one_body_only=count(lambda t: within(t, recipes) and t['bodies'] == 1),
                what_else_bodies_hold={k: [kinds[k], len(makers[k])] for k, _ in kinds.most_common() if k not in KINDS and len(makers[k]) >= ENOUGH},
                kinds_of_one_or_two_producers=sum(len(m) < ENOUGH for k, m in makers.items() if k not in KINDS))


def records(recipes):
    """The type record of each kind of row, per release: the one most designs have. Its last four bytes are a time."""
    table = defaultdict(lambda: defaultdict(_table))
    for r in recipes.values():
        for e in r.rows.values():
            for (release, kind, number, body), t in e['records'].items():
                if body:
                    got = table[kind][release][body]
                    got.n += t.n
                    got.designs |= t.designs
                    got.producers |= t.producers
    out = {}
    for kind, by_release in sorted(table.items()):
        for release, found in sorted(by_release.items()):
            body, t = max(found.items(), key=lambda kv: (len(kv[1].designs), kv[0]))
            if len(t.producers) >= ENOUGH:
                out.setdefault(kind, {})[release] = dict(record=body, seen=t(), others=len(found)-1)
    return out


SHORT_TYPE = re.compile(r'1103(.{32})07000000050009(.{8})000c0{20}04.{8}$')


def type_codes(recipes):
    """In R19 to R21 the type record of a row is fixed but for a family, a code of the kind and a time."""
    table = defaultdict(_table)
    for r in recipes.values():
        for e in r.rows.values():
            for (release, kind, number, body), t in e['records'].items():
                found = SHORT_TYPE.match(body)
                if found:
                    got = table[kind][found[1], int.from_bytes(bytes.fromhex(found[2]), 'little')]
                    got.n += t.n
                    got.designs |= t.designs
                    got.producers |= t.producers
    out = {}
    for kind, found in sorted(table.items()):
        (family, code), t = max(found.items(), key=lambda kv: kv[1].n)
        if len(t.producers) >= ENOUGH:
            out[kind] = dict(family=family, code=code, seen=t(), other_codes=len(found)-1)
    return out


def tight(data, room=''):
    """JSON with everything that fits on one line on one line."""
    line = json.dumps(data, ensure_ascii=False)
    if len(line)+len(room) < 160 or not isinstance(data, (dict, list)):
        return line
    inner = room+' '
    if isinstance(data, list):
        return '[\n'+',\n'.join(inner+tight(x, inner) for x in data)+f'\n{room}]'
    return '{\n'+',\n'.join(f'{inner}{json.dumps(k, ensure_ascii=False)}: {tight(v, inner)}' for k, v in data.items())+f'\n{room}}}'


def derive():
    held = {k: r for k, r in corpus187.parts().items() if int(r['release'][1:] or 0) >= 19}
    last = last_saves(held)
    found, trees, totals, unread = [], [], Counter(), 0
    counts, body_rows = {name: _table() for name in ('chain', 'sketch', 'body', 'numbers')}, {}
    for r, key, got, tree, bad in read_all(sorted(held), held):
        who = r['design_number'], r['producer']
        if got is None:
            totals['parts that do not read'] += 1
            continue
        totals['parts'] += 1
        unread += bad
        for g in got:
            if isinstance(g, tuple):
                body_rows.setdefault(g[0], Recipe(g[0])).add(g[1], who, r['release'])
            else:
                found.append((g, who, r['release']))
        if key in last:
            trees.append((who, tree))
        for name, table in counts.items():
            for k, n in tree[name].items():
                table[k].add(who).n += n-1
    learned = learn(found)
    odd = [x for x in found if x[1][1] % 2]
    even = [x for x in found if not x[1][1] % 2]
    both = [(g, w) for g, w, _ in found]
    return dict(schema='catre.recipes/1', hypothesis='H-194', status='candidate', catia_tested=False,
                note='Learned from public parts that CATIA saved. Nothing here was shown to CATIA. Counts are [rows or features, designs, producers].',
                releases='R19 to R34', parts=dict(totals), rows_that_do_not_read=unread, groups=len(found),
                recipes={k: learned[k].plain() for k in KINDS if k in learned},
                rules=measure(both), rules_on_even_producers=measure([(g, w) for g, w, _ in even]),
                transfer=dict(learned_from_odd_asked_even=transfer(odd, even), learned_from_even_asked_odd=transfer(even, odd)),
                reach=reach(trees), limits=limit_table(both), side_by_the_stored_solid=side_table(held, last),
                bodies={k: r.plain() for k, r in sorted(body_rows.items())},
                **{title: {k: t() for k, t in sorted(counts[name].items()) if len(t.producers) >= ENOUGH} for title, name in
                   (('result_comes_from', 'chain'), ('sketch_is_owned_by', 'sketch'), ('bodies_stand', 'body'),
                    ('type_record_numbers_per_family', 'numbers'))},
                type_codes=type_codes(learned), type_records=records(learned))


# What the integers and the lengths mean, and how that is known: (rows) by what is filled beside them,
# (solid) by the stored solid, (session) by a part CATIA changed in the second native session,
# (cadmpeg) as the neighbour's format document reads them, section 7.3.3. Without a mark it is open.
MEANING = {
    (PRISM, 'Type of a limit'): '0 the length, never changed. 1 the length, chosen again. 2 up to next. 3 up to last. 4 up to the plane '
        'or flat face of Init. 5 up to the surface of Init. 6 up through next. (0, 1, 4, 5 rows. 2, 3, 6 cadmpeg: the rows alone do not tell them apart)',
    (PRISM, 'EndLimit, StartLimit'): 'the first limit is measured along the direction, the second against it (solid)',
    (PRISM, 'Rev of Direction'): '0 the side the normal of the sketch points to, 1 the other (solid). A pad mostly has 0, a pocket 1',
    (PRISM, 'OffsetFromSurface'): 'distance to the plane, face or solid the limit ends at. 0 mm unless a user set it (rows)',
    (PRISM, 'Length of a limit of type 2 to 6'): 'left over or computed, no driving row (rows)',
    (PRISM, 'active of SymRel'): '2 mirrored extent, 1 not. Sym is always 0 (rows)',
    (PRISM+TURN, 'Thin'): '1 a wall of ThickThin1 and ThickThin2, otherwise 0 or unset with the defaults 1 mm and 0 mm (rows)',
    (TURN, 'EndAngle, StartAngle'): 'first and second angle, 360 and 0 degrees for a full turn. In R28 and R33 two limits of kind RevolLimitType stood in their place (rows)',
    (TURN, 'Axis'): 'a line, an axis of the sketch or the axis of a face. Unset: the centre line of the sketch (rows)',
    (('Rib', 'Slot'), 'SweepLimitType'): '0 in nearly all, no reference beside it. SweepTolerance is -1',
    (('EdgeFillet',), 'RibbonList'): 'the first ribbon holds the radius. Each ribbon names one edge. In most parts of R27 and later the first is empty and VarEdgeRibbon rows name the edges, '
        'with FilletType 1 and VarFilletValidation 1, for a constant radius too (rows)',
    (('EdgeFillet',), 'ConicRatio'): '0.5 and not in force while ConicMode is 0 (rows)',
    (('Chamfer',), 'Mode'): '1 Length1 and Angle, 0 Length1 and Length2, 2 ChordalLength (rows). Only the first length has a driving row',
    (('Chamfer',), 'ReferenceFace'): '0 or 1, which of the two faces Length1 is measured on',
    (('CircPattern',), 'CompleteCrown'): '1 a full turn: Combo1 is 3 and the relation in link computes the step (rows)',
    (('CircPattern', 'RectPattern'), 'Sens1, Sens2, AxialSens'): '0 or 1, the sense along the reference',
    (('CircPattern', 'RectPattern', 'UserPattern'), 'Posj of Site'): 'number of places in both directions, then -1 for each place but the first. A 3 is a place switched off (rows)',
    (('CircPattern', 'RectPattern', 'UserPattern'), 'Item, ListSpec'): 'Item one feature, and ResultIN is its result. Both unset: the solid so far. Several: ListSpec, and a copy of each in GenerTool (rows)',
    (('UserPattern',), 'InstanceNumberList'): 'the numbers of the points, without the one the feature itself stands on (rows)',
    (('Mirror',), 'ListSpec'): 'unset: the solid so far is mirrored. Features: to R26 a copy of each stands in GenerTool (rows)',
    (('Thread',), 'TypeThread'): '1 in a bore: Diameter is above SupportDiameter. 0 on a shaft: they are equal (rows)',
    (('Hole',), 'Type'): '0 simple, 1 tapered, 2 counterbored, 3 countersunk, 4 counterdrilled, each with its own row in TypeObject (rows)',
    (('Hole',), 'Type of StartLimit'): 'as for a limit of a Pad. The depth keeps its driving row in every type (rows)',
    (('Hole',), 'BottomType'): '0 flat, 1 a tip of BottomAngle, 2 cut off by what the hole ends at (rows)',
    (('Hole',), 'Mode of a countersink'): '0 Depth and Angle, 1 Depth and Diameter, 2 Diameter and Angle (rows, cadmpeg)',
    (('Hole',), 'ThreadType'): '1 threaded (rows, cadmpeg)',
    (('Hole',), 'Rev'): '1 against the normal of the sketch, -1 along it (cadmpeg)',
    (('Split',), 'SplitType'): '0 keeps the side the normal points to, 1 the other (cadmpeg)',
    (('ThickSurface',), 'IsensOffset'): '0 or 1, the side',
    (('Shell',), 'IntOffset, ExtOffset'): 'wall inside and outside the old boundary (cadmpeg)',
    (('Draft',), 'Angle2, PullDir2'): 'stand there with 5 degrees even for a draft of one side (rows)',
    (('Add', 'Remove', 'Assemble', 'Intersect'), 'ToolList'): 'the one body. Older features name it as SecondOperand and leave ToolList unset (rows)',
    (KINDS, 'NewActivity'): '1 on, 0 off (session, H-129). Older features have a row Activity in its place',
    (KINDS, 'drives'): 'a row MFparameter of the feature with MAvalue at a dimension: that dimension is in force (rows)',
}


def show(kind=None, record=None):
    record = record or json.loads(RECORD.read_text())
    recipes = record['recipes']
    if kind is None:
        lines = ['designs producers groups  exactly alike  kind']
        for k, r in sorted(recipes.items(), key=lambda kv: -kv[1]['seen'][1]):
            lines.append(f'{r["seen"][1]:7} {r["seen"][2]:9} {r["seen"][0]:6} {r["most_common"]["exactly"][1]:14}  {k}')
        return '\n'.join(lines)
    r = recipes[kind]
    first = r['most_common']
    lines = [f'{kind}: {r["seen"][0]} features, {r["seen"][1]} designs, {r["seen"][2]} producers',
             f'most common form: {first["exactly"][1]} designs of {first["exactly"][2]} producers, one of {first["forms"]}',
             'serials rise in this order: '+', '.join(r['order_of_rows']['rows']),
             'the feature lists: '+', '.join(r['order_of_list']['rows']), '']
    common = {}
    for x in first['rows']:
        common.setdefault(x['row'], x)
    for path, e in sorted(r['rows'].items(), key=lambda kv: (kv[0] != 'the feature', not kv[1]['always'], kv[0])):
        lines.append(f'{path}  {" or ".join(e["kind"])}  {" ".join(e["value"])}  '+('always' if e['always'] else f'{e["groups"]} features, {e["seen"][1]} designs'))
        if e['sizes'] and e['value']:
            lines.append('    values: '+', '.join(f'{v} ({t[1]})' for v, t in e['sizes'].items()))
        for name, f in e['fields'].items():
            held = common.get(path, {}).get('holds', {}).get(name, 'unset')
            if '<outside>' in held:
                held = next((v for v in f['holds'] if v.startswith('<')), '<something else>')
            others = [f'{v} ({t[1]})' for v, t in f['holds'].items() if v != held]
            if f.get('reals'):
                others = [f'{v} ({t[1]})' for v, t in f['reals'].items()]
            lines.append(f'    {name:28} {f["type"][0]} {f["marker"]} {f["tag"] or "-":8} {held}'+('' if f['always'] else f'  [in {f["seen"][1]} designs]')
                         + ('  also: '+', '.join(others) if others else ''))
    for made in sorted({k for e in r['rows'].values() for k in e['kind']}):
        known = record['type_records'].get(made, {}).get('R21')
        code = record['type_codes'].get(made)
        if known or code:
            lines.append(f'type of {made}: '+(f'family {code["family"]} code {code["code"]}' if code else '')+(f', in R21 {known["record"]}' if known else ''))
    for (k, name), text in MEANING.items():
        if kind in k:
            lines.append(f'meaning of {name}: {text}')
    for name, kinds, text, _ in RULES:
        if kind in kinds:
            m = record['rules'][name]
            lines.append(f'rule {name}: {text} ({m["keeps"][0]} of {m["of"][0]}, {m["of"][1]} designs)')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('show').add_argument('kind', nargs='?')
    sub.add_parser('check').add_argument('part', type=Path)
    sub.add_parser('derive')
    args = parser.parse_args(argv)
    if args.command == 'show':
        print(show(args.kind))
    elif args.command == 'check':
        for number, kind, found in check(args.part.read_bytes()):
            print(f'{number} {kind}: '+('as in public parts' if not found else f'{len(found)} deviations'))
            for what, row, name, text in found:
                print(f'    {what}: {row} {name} {text}'.rstrip())
    else:
        print(tight(derive()))


if __name__ == '__main__':
    main()
