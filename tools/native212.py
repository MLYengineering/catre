"""H-212: features CATIA has and the older writers did not, added to a specification row by row.

The rows come from the recipes of H-194, the state of each field from the table of H-188, the names of
edges from H-190. A feature is written as one that was never built. CATIA has to choose Update.

    python3 -m tools.native212 learn        cut what the writer needs out of the three records

Nothing here ran in CATIA.
"""
import json
from pathlib import Path
import re
from struct import error as struct_error
import sys

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h212.json'
KINDS = ('Pad', 'Pocket', 'Shaft', 'Groove', 'EdgeFillet', 'Chamfer', 'CircPattern', 'RectPattern', 'Mirror', 'Hole', 'Thread', 'Shell', 'Draft', 'Rib', 'Slot')
SYNCED, INPUT, OUTPUT, MANY = 0x10, 4, 8, 0x20
LINK, LIST = 0x17, 0x1a
BREP = '808998c700004e46364c066900098f57'
CONTAINER = 2                                       # the part, in which features, limits and sketches are counted
SIZES = {'LENGTH': (3, 150), 'ANGLE': (3, 150), 'Real': (3, 136), 'Integer': (3, 157), 'String': (3, 147)}


class Refused(ValueError):
    """A feature or a request outside what is understood."""


def demand(ok, why):
    if not ok:
        raise Refused(why)


# ---------------------------------------------------------------- what the writer needs

def learn():
    """The R21 rows of each kind: {kind: {row: {kind, role, flag, position, fields}}}, and the type records."""
    h194 = json.loads((ROOT/'state/h194.json').read_text())
    states = json.loads((ROOT/'state/h188.json').read_text())['table']['R21']
    most = lambda d: max(d, key=lambda k: d[k][0]) if isinstance(d, dict) else d
    yes = lambda f: most(f.get('present', 'yes')) == 'yes'
    out, types = {}, {}
    for kind in KINDS:
        r = h194['recipes'][kind]
        rows = {}
        for path, row in r['rows'].items():
            if not row['always'] and row['seen'][0] < 0.4*r['seen'][0] and not path.startswith(('drives', '.TypeObject', '.Axis', '.EndLimit.Off', '.StartLimit.Off')):
                continue
            k, role = row['kind'][0], row['role'][0]
            known = states.get(f'{k}|{role}') or states.get(k) or states.get(f'{k}|*') or {}
            fields = []
            for name, f in row['fields'].items():
                s = known.get('fields', {}).get(name)
                if s is None or not yes(s):
                    continue
                holds = max(f['holds'], key=lambda h: f['holds'][h][1], default='unset')
                fields.append([name, int(f['type'][0], 16), int(most(s['marker']), 16), f['tag'], most(s['state']) if most(s['state']) != 'rare' else 'empty E9 04', holds])
            position = known.get('position', 'no')
            rows[path] = dict(kind=k, role=role, flag=row['flag'], position=most(position) == 'yes', fields=fields)
            record = h194['type_records'].get(k, {}).get('R21')
            if record:
                types[k] = record['record']
        out[kind] = dict(rows=rows, order=r['order_of_rows']['rows'], listed=r['order_of_list']['rows'], octets=r['algorithm'].get('R21', {}).get('octets'))
    names = json.loads((ROOT/'state/h190.json').read_text())['table']
    for row in names['rows'].values():
        known = states.get(row['kind']) or states.get(row['kind']+'|*')
        if known:
            types[row['kind']] = most(known['record'])
    return dict(schema='catre.h212/1', hypothesis='H-212', status='candidate', catia_tested=False, source=['H-188', 'H-190', 'H-194'], release='R21', kinds=out, types=types, names=names)


_data = None
def data():
    global _data
    if _data is None:
        _data = json.loads(RECORD.read_text())
    return _data


def catalogued(old, types, rows):
    """The list of catalogues with the number of uses of each (H-018), and the one names of faces need (H-151)."""
    from catre import properties as P
    from tools.catalog151 import locators
    packets = [s.packet for s in locators(old)]
    uses = {}
    for o in rows[1:]:
        n = types[o['tag']-1][0]
        uses[n] = uses.get(n, 0)+2+(o['kind'] == 'ConstraintDYS')
    if 16 in uses and len(packets) == 16:
        raw = P.symbol(16, b'feat', b'BrepAccess.feat')
        packets.append(P.X('e002000000002202000000')+P.X('e0030000000022')+P.LE(len(raw))+b''.join(b';\x01'+P.byte(u) for u in raw)
                       + P.X('9f2200000000220000000023')+P.LE(uses[16])+b'!'+P.SHORT(0)+b'!\0\0\x9f')
    demand(max(uses) < len(packets), 'a catalogue is missing')
    for n, k in uses.items():
        packets[n] = packets[n][:-11]+P.LE(k)+packets[n][-7:]
    at = old.index(packets[0][:11])
    head = old[:at]
    k = head.rindex(P.LE(len(locators(old))-1))
    return head[:k]+P.LE(len(packets)-1)+head[k+4:]+b''.join(packets)+b''.join(b'$'+P.LE(i) for i in range(1, len(packets)))+P.FIN


# ---------------------------------------------------------------- rows

class Rows:
    """A specification as plain rows, to which features can be added."""
    def __init__(self, raw, spec=None):
        """spec: the bytes of the specification alone, for a part that is only read."""
        from catre.check_document import read_regions
        from tools import empty192, graft172
        self.regions = None if spec else read_regions(raw)
        self.spec = graft172.SPEC
        self.doc = empty192.read(spec or self.regions[self.spec].payload, bool(spec))
        self.past = []                              # rows that only lent their form (tools.solid256)
        self.rows = {o['serial']: o for o in self.doc['rows']}
        if spec:
            self._early(spec)
        self.now = max(o['changed'] for o in self.doc['rows'] if o['changed'] != 0xffffffff)
        self.top = max(o['ident'] for o in self.doc['rows'] if o['ident'] != 0xffffffff)
        self.event = max((s[0] for o in self.doc['rows'] for s in (o['stamp'], o.get('closing')) if isinstance(s, list)), default=0)
        self.body = next(s for s, o in self.rows.items() if s == self.link(2, 'MainTool'))

    def _early(self, spec):
        """Names of faces in the short rows of parts first written long ago, in the form of the others. For reading alone."""
        if not any('opaque' in o for o in self.rows.values()):
            return
        from tools import early_names, rows187
        doc = rows187.Spec(bytes(spec))
        found = []
        for i in range(len(doc.spans)):
            try:
                found.append(doc.row(i)[:2])
            except (ValueError, KeyError, IndexError, struct_error):
                pass
        for o, link in early_names.rows([r for r in found if r[0].get('opaque')], doc.data):
            row = self.rows[o['serial']]
            row.pop('opaque', None)
            row.update(kind=o['kind'], role=o['role'], fields=[dict(name='_Label', seen=0, marker=0xe0, type=10, tag='', value=dict(hex=o['fields'][0]['value'].hex()))])
            row['link'].update(owner=link['owner'], links=[['_SpecList', dict(place=0, entries=[dict(to=s, seen=0) for s in link['links']['_SpecList']])]])

    def raw(self):
        from tools import empty192, k24
        # The dictionary is written in the order of first use, as CATIA does. Words nobody uses any more are dropped.
        self.doc['rows'] = [self.rows[s] for s in self.rows]
        self.doc.pop('spare', None)
        used = {o['tag'] for o in self.doc['rows'] if o['tag'] not in (0, 0xffffffff)}
        new = {t: i+1 for i, t in enumerate(sorted(used))}
        types = [self.doc['types'][t-1] for t in sorted(used)]
        rows = []
        for o in self.doc['rows']:
            o = json.loads(json.dumps(o))
            if o['tag'] in new:
                o['tag'] = new[o['tag']]
            if o['link'].get('tag') in new:
                o['link']['tag'] = new[o['link']['tag']]
            rows.append(o)
        spec = empty192.write(dict(self.doc, types=types, rows=rows))
        place = next(k for k, r in self.regions.items() if r.name == 'CATDocumentProperty')
        return k24.assemble(self.regions, {self.spec: spec, place: catalogued(self.regions[place].payload, types, rows)})

    def field(self, s, name):
        return next((f for f in self.rows[s]['fields'] if f['name'] == name), None)

    def link(self, s, name):
        """The serial a field leads to, a list of them, or nothing."""
        to = next((t for n, t in self.rows[s]['link']['links'] if n == name), None)
        if isinstance(to, dict):
            return [e['to'] if not isinstance(e['to'], list) else e['to'][0] for e in to['entries']]
        return to[0] if isinstance(to, list) else to

    def kind(self, s):
        return self.rows[s]['kind']

    def find(self, name):
        """A feature, a sketch or a body by its name in the tree."""
        found = [s for s, o in self.rows.items() if any(f['name'] == 'MMAlias' and f.get('value') == name for f in o['fields']) and s != 2]
        # The name of a solid without a feature stands in its row (H-256).
        found = found or [s for s, o in self.rows.items() if o['kind'] == 'Solid' and o['role'] == name != 'Solid']
        demand(len(found) == 1, f'{name}: {len(found)} such features')
        return found[0]

    def ident(self, s):
        return self.rows[s]['ident']

    def number(self):
        self.top += 1
        return self.top

    def stamp(self):
        self.event += 1
        return [self.event, 0]

    def type(self, kind):
        same = next((o['tag'] for o in self.rows.values() if o['kind'] == kind and o['tag'] not in (0, 0xffffffff)), None)
        if same:
            return same
        record = data()['types'].get(kind) or HEADS.get(kind)
        demand(record, f'no type of {kind} in the record')
        for i, t in enumerate(self.doc['types']):
            if t[1] == record:
                return i+1
        # A type belongs to a catalogue. Its number is that of the other types of the same family.
        family = next((t[0] for t in self.doc['types'] if t[1][4:36] == record[4:36]), None)
        if family is None and record[4:36] == BREP:
            family = 16                             # the catalogue H-151 found missing in E29. properties() brings it
        demand(family is not None, f'the catalogue of {kind} is not in the part')
        self.doc['types'].append([family, record])
        return len(self.doc['types'])

    def count(self, kind, inside):
        """Rows of a kind are counted in what holds them: features, limits and sketches in the part, lines in their sketch."""
        return 1+max((o.get('extra', 0) for o in self.rows.values() if o['kind'] == kind and o['link'].get('position') == inside and o.get('extra', 0) < 1 << 31), default=0)

    def add(self, kind, owner, role=None, flag=8, position=CONTAINER):
        s = self.doc['count'] = self.doc['count']+1
        head = (0x54 if position else 0x14)
        o = dict(lead=0, first=0, flag=flag, kind=kind, role=role or kind, serial=s, stamp=self.stamp())
        if flag & 8:
            o['extra'] = self.count(kind, position) if position else 1
        tag = self.type(kind)
        o.update(ident=self.number(), changed=self.now, made=self.now, mark=3, tag=tag, fields=[], closing=self.stamp(),
                 link=dict(head=head, tag=tag, owner=owner, **(dict(position=position) if position else {}), links=[]), display=[])
        self.rows[s] = o
        return s

    def size(self, magnitude, owner, role, value, live=True):
        """A dimension or a choice. One that was never changed has no identifier."""
        s = self.doc['count'] = self.doc['count']+1
        tag = self.type(magnitude)
        flag, kind = SIZES.get(magnitude, (0, 146))
        like = next((o['parameter'] for o in (*self.rows.values(), *self.past) if o['kind'] == magnitude and 'parameter' in o), None)
        if like:
            flag, kind = like['flag'], like['type']
        self.rows[s] = dict(lead=2, first=0, flag=0, kind=magnitude, role=role, serial=s, stamp=self.stamp(), ident=self.number() if live else 0,
                            changed=self.now if live else 0, made=0, mark=3, tag=tag, fields=[],
                            parameter=dict(flag=flag, type=kind, number=int(live), magnitude=magnitude, value=value, closing=[0, 73]),
                            link=dict(head=20, tag=tag, owner=owner, links=[]), display=[])
        return s

    def put(self, s, name, kind, marker, tag, state, value):
        """One field. `value` is None, a plain value, a serial as ('to', s), a field of it as ('to', s, name), or a list of these."""
        o = self.rows[s]
        f = dict(name=name, seen=0, marker=marker, type=kind, tag=tag)
        old = next((i for i, g in enumerate(o['fields']) if g['name'] == name), None)
        links = [l for l in o['link']['links'] if l[0] != name]
        seen = lambda t: self.result(t[1])[0] if len(t) == 3 else self.ident(t[1])
        mode = re.search(r'E9 (\d\d)', state)
        if value is None:
            if mode or state != 'empty E8':
                f['mode'] = int(mode[1], 16) if mode else 4
            f['marker'] |= SYNCED if marker & (INPUT | OUTPUT) else 0
        elif isinstance(value, tuple) and value and value[0] == 'to':
            f['seen'] = (seen(value) or 1) if marker & (INPUT | OUTPUT) else 1
            f['marker'] |= SYNCED if marker & (INPUT | OUTPUT) else 0
            links.append([name, value[1] if len(value) == 2 else [value[1], value[2]]])
        elif isinstance(value, list) and value and isinstance(value[0], tuple):
            live = marker & (INPUT | OUTPUT)
            f['seen'] = max(map(seen, value)) if live else len(value)
            f['marker'] |= SYNCED if live else 0
            links.append([name, dict(place=0, entries=[dict(to=t[1] if len(t) == 2 else [t[1], t[2]], seen=seen(t) if live else 0) for t in value])])
        else:
            f['marker'] |= SYNCED if marker & (INPUT | OUTPUT) else 0
            if mode:
                f['mode'] = int(mode[1], 16)
            f['value'] = value
            if f.get('mode') == 1:
                f['about'] = next(g['about'] for r in (*self.rows.values(), *self.past) for g in r['fields'] if g['name'] == name and 'about' in g)
            f['seen'] = next((g['seen'] for r in (*self.rows.values(), *self.past) for g in r['fields'] if g['name'] == name and g['seen'] and 'value' in g), 0)
        if old is None:
            o['fields'].append(f)
        else:
            o['fields'][old] = f
        o['link']['links'] = links
        return f

    def result(self, s):
        """(identifier, serial) of the solid a feature leads to."""
        solid = self.link(s, 'ResultOUT')
        return self.ident(solid), solid

    # ------------------------------------------------------------ features
    def make(self, kind, name, values, sizes, drives, skip=()):
        """The rows of a recipe. values: {(row, field): value}, sizes: {row: value}, drives: the dimensions in force.

        Returns {row: serial}. A field that is not given holds what most public parts hold there.
        """
        recipe = data()['kinds'][kind]
        rows, at = recipe['rows'], {}
        alive = set(drives)
        paths = [p for p in recipe['order'] if p in rows and p not in skip]
        paths += [p for p in rows if p not in paths and p in sizes]
        paths = [p for p in paths if not p.startswith('drives')]+[f'drives {d}' for d in drives]
        for path in paths:
            r = rows.get(path) or data()['kinds']['Pad']['rows']['drives .EndLimit.Length']
            if path == 'the feature':
                at[path] = self.add(kind, self.body)
            elif path.startswith('drives '):
                at[path] = self.add('MFparameter', at['the feature'])
            else:
                parent = at.get(path.rpartition('.')[0]) if path.count('.') > 1 else at['the feature']
                demand(parent, f'{kind}: {path} has no owner')
                role = path.rpartition('.')[2].removesuffix('[]')
                if r['kind'] in SIZES or not r['fields'] and r['kind'] != 'Solid':
                    demand(path in sizes, f'{kind}: no value for {path}')
                    at[path] = self.size(r['kind'], parent, r['role'] if r['role'] not in ('', 'Limit') else role, sizes[path], path in alive)
                else:
                    at[path] = self.add(r['kind'], parent, r['role'], r['flag'], CONTAINER if r['position'] else None)
        for path, s in at.items():
            r = rows.get(path) or (data()['kinds']['Pad']['rows']['drives .EndLimit.Length'] if path.startswith('drives') else None)
            for name_, type_, marker, tag, state, holds in r['fields']:
                if (path, name_) in values:
                    value = values[path, name_]
                elif name_ == '_FtrList':
                    continue
                elif path.startswith('drives') and name_ == 'MAvalue':
                    value = ('to', at[path[7:]])
                elif holds.startswith('@.'):
                    value = ('to', at[holds[1:]]) if holds[1:] in at else None
                    if value and marker & MANY:
                        value = [value]
                elif holds == 'octets':
                    value = dict(hex=recipe['octets'])
                elif holds in ('unset', 'the rows it owns') or holds.startswith('<'):
                    value = None
                elif holds == 'numbers' or holds == 'reals':
                    demand(False, f'{kind}: {path} {name_} needs a value')
                elif holds == 'a real':
                    value = 0
                else:
                    value = int(holds) if re.fullmatch(r'-?\d+', holds) else holds
                self.put(s, name_, type_, marker, tag, state, value)
        head = at['the feature']
        self.put(head, 'MMAlias', 18, 0xc0, '', 'value E8', name)
        self.own(at, recipe, head)
        return at

    def own(self, at, recipe, head):
        """The list of what each row owns, in the order CATIA mostly has."""
        rank = {p: i for i, p in enumerate(recipe['listed'])}
        path_of = {s: p for p, s in at.items()}
        for s in at.values():
            if 'parameter' in self.rows[s]:
                continue
            kids = [k for k, o in self.rows.items() if o['link'].get('owner') == s]
            kids.sort(key=lambda k: rank.get(path_of.get(k, '<own PRTSketch>' if self.kind(k) == 'PRTSketch' else ''), 99))
            kids = [k for k in kids if path_of.get(k) not in ('.Shape', '.GenerTool', '.link')]
            r = next((r for p, r in recipe['rows'].items() if p == path_of[s]), None)
            listed = r is None or any(f[0] == '_FtrList' for f in r['fields'])
            if kids or listed and s != head:
                self.put(s, '_FtrList', LIST, 0xe0, '', 'link E8' if kids else 'empty E8', [('to', k) for k in kids] or None)

    def group(self, s):
        """A feature and every row it owns, sketches and what they hold left out."""
        out, todo = [], [s]
        while todo:
            q = todo.pop()
            out.append(q)
            todo += [k for k, o in self.rows.items() if o['link'].get('owner') == q and o['kind'] != 'PRTSketch']
        return out

    def features(self):
        """The features of the body, in their order."""
        return [s for s in self.link(self.body, '_FtrList') or [] if self.kind(s) != 'PRTSketch']

    def order(self, features):
        """The body holds these features. Each takes in the result of the one before, the last gives that of the body."""
        keep = {e['to']: e for n, t in self.rows[self.body]['link']['links'] if n == '_FtrList' for e in t['entries']}
        sketches = [s for s in keep if s in self.rows and self.kind(s) == 'PRTSketch']
        listed = []
        for s in features:
            listed += [k for k in sketches if k in self.uses(s) and k not in listed]
            listed.append(s)
        listed += [k for k in sketches if k not in listed]
        if not listed or not keep:                 # a body that gets or gives up all it holds
            from tools import body224
            body224._list(self, self.body, listed)
        if not features:
            self.put(self.body, 'ResultOUT', LINK, 0xc8, '', 'empty E9 04', None)
            return
        entries = [dict(to=s, seen=self.ident(s)) for s in listed]
        for l in self.rows[self.body]['link']['links']:
            if l[0] == '_FtrList':
                l[1] = dict(place=0, entries=entries)
        f = self.field(self.body, '_FtrList')
        f['seen'] = max(e['seen'] for e in entries)
        # A solid without a feature is its own result (H-256).
        gives = lambda s: ('to', s) if self.kind(s) == 'Solid' else ('to', s, 'ResultOUT')
        for before, s in zip([None]+features, features):
            if self.kind(s) != 'Solid':
                self.put(s, 'ResultIN', LINK, 0xc4, '', 'link E8' if before else 'empty E9 04', gives(before) if before else None)
        end = self.put(self.body, 'ResultOUT', LINK, self.field(self.body, 'ResultOUT')['marker'] & ~SYNCED, '', 'link E8', gives(features[-1]))
        if self.kind(features[-1]) != 'Solid':
            end['marker'] &= ~SYNCED
        for l in self.rows[2]['link']['links']:
            if l[0] == 'CurrentFeature':
                l[1] = features[-1]

    def uses(self, s):
        if self.kind(s) in ('Rib', 'Slot'):
            return [*self.link(self.link(s, 'ExtendedProfile'), 'ProfileList'), self.link(self.link(s, 'ExtendedCenterCurve'), 'Item')]
        profile = self.link(s, 'Profile')
        found = self.link(profile, 'ProfileList') if isinstance(profile, int) and self.kind(profile) == 'Profile' else profile
        return found if isinstance(found, list) else [found]

    def drop(self, s):
        for q in self.group(s):
            del self.rows[q]


# ---------------------------------------------------------------- the features

def _axis(rows, sketch, which):
    support = next(s for s, o in rows.rows.items() if o['kind'] == 'SketchSupport' and o['link']['owner'] == sketch)
    return next(s for s, o in rows.rows.items() if o['kind'] == f'2DAxis_{which}Direction' and o['link']['owner'] == support)


def revolved(rows, op, stand_in):
    """A Shaft or Groove in place of the Pad or Pocket that carries its sketch."""
    kind = {'shaft': 'Shaft', 'groove': 'Groove'}[op['kind']]
    sketch, = rows.uses(stand_in)
    features = rows.features()
    first, second = op.get('angles', (360, 0))
    at = rows.make(kind, op['name'], {
        ('.Profile', 'ProfileList'): [('to', sketch)], ('.Axis', 'Direction'): ('to', _axis(rows, sketch, op.get('axis', 'V'))), ('.Axis', 'Rev'): 0,
        ('the feature', 'ResultIN'): None,
    }, {'.EndAngle': first, '.StartAngle': second, '.ThickThin1': 1, '.ThickThin2': 0}, ['.StartAngle', '.EndAngle'])
    made = at['the feature']
    if rows.rows[sketch]['link']['owner'] == stand_in:
        rows.rows[sketch]['link']['owner'] = made
    features[features.index(stand_in)] = made
    rows.drop(stand_in)
    rows.order(features)
    return at


FACES = {'end': '2', 'start': '1'}


def _names(ref):
    """Every name of a face, each as a face of one feature."""
    return [{k: v for k, v in ref.items() if k != 'also'}, *ref.get('also', ())]


def _tree(part, rows, ref):
    """The name of a face: who made it, and as what. A side is given by the outline point it starts at."""
    if ref.get('also'):
        return ('S', None, None, *(_tree(part, rows, q) for q in _names(ref)))
    s = rows.find(ref['feature'])
    if 'between' in ref:
        # A pick in a wrapped row repeats the order of the pick that made the face, one in a plain row turns that of a Chamfer round: 67 of 67 and 86 of 86
        # in R21. After a round both occur, 17 and 19 times the same and 6 and 4 times reversed, so it stays (Codex, 2 January 2027).
        two = _pick(part, rows, ref)[1]
        solid = rows.link(s, 'ResultOUT')
        demand(solid in rows.rows, f'{ref["feature"]}: it has no result to name its faces by')
        return ('E', solid, None, *(two[::-1] if rows.plain and rows.kind(s) == 'Chamfer' else two))
    if ref['face'] == 'stored':
        return 'E', s, str(ref['tag'])
    if ref['face'] in FACES:
        return part.end(s) if ref['face'] == 'end' else part.start(s)
    kind = rows.kind(s)
    if kind == 'Hole':
        # Its section is a sketch of its own. The line that makes the face names it, as in the public parts that are read.
        section, = rows.uses(s)
        found = [number for number, e in part.elements(section).items() if _bore(rows, s, '2DLine', rows.field(e, 'DataBloc')['value']) == ref['face']]
        demand(len(found) == 1, f'{ref["feature"]}: its section has {len(found)} lines for this face')
        return 'E', s, '0', ('E', section, str(found[0]))
    demand(kind in ('Pad', 'Pocket', 'Shaft', 'Groove'), f'{ref["feature"]}: faces of a {rows.kind(s)} have no known names')
    sketch, = rows.uses(s)
    near = lambda p, q: abs(p[0]-q[0])+abs(p[1]-q[1]) < 1e-4
    found = []
    round_ = ref.get('circle') or ref.get('ellipse')
    for number, e in part.elements(sketch).items():
        points = part._points(e)
        if round_:                                  # an ellipse is still the circle that stands in for it
            v = rows.field(e, 'DataBloc')['value'] if rows.kind(e) == '2DCircle' else None
            if v and near(v, round_) and ('circle' not in ref or abs(v[3]-round_[2]) < 1e-4):
                found.append(number)
        elif 'at' not in ref:
            found.append(number)
        elif near(points[0], ref['at'][0]) and near(points[-1], ref['at'][1]) or near(points[0], ref['at'][1]) and near(points[-1], ref['at'][0]):
            found.append(number)
    demand(len(found) == 1, f'{ref["feature"]}: {len(found)} sides at that place')
    return part.side(s, found[0]) if kind in ('Pad', 'Pocket') else ('E', s, '0', ('E', sketch, str(found[0])))


def _pick(part, rows, ref):
    """The edge a round or a chamfer was put on, by the face that came of it: its two faces as they were given and by their trees, left and right."""
    from catre.studio import _faces
    two = ref['between']
    made = rows.plan[ref['feature']]
    picked, piece = next(((e, p) for e, p in zip(made['edges'], made.get('pieces') or [None]*len(made['edges'])) if len(e) == 2 and _faces(e) == _faces(two)), (two, None))
    plain, rows.plain = rows.plain, rows.plan[ref['feature']]['kind'] == 'chamfer'
    try:
        alone = [_tree(part, rows, q) for q in picked]
        order = _sided(part, rows, picked, piece)
    finally:
        rows.plain = plain
    here = [_tree(part, rows, q) for q in picked]
    return (picked, here) if order == alone else (picked[::-1], here[::-1])


def _turned(part, rows, feature, a, b):
    """The two sides of a Shaft beside an edge, left and right. Of 225 such edges in 16 files of R21 206 turn about V with the outline to its right, and there
    the earlier side is left, with the outline run so that the material lies on the left (Codex, 2 January 2027). That is the rule of H-190 for a Pad, with
    the way the edge is turned in place of the normal. An outline on the other side of its axis turns it round. No part at hand shows that one."""
    from catre import studio
    from tools import names190
    op, (sketch,) = rows.plan[feature], rows.uses(rows.find(feature))
    x0, y0, x1, y1 = studio.bounds(op['profile'])
    beyond = x1+x0 if op.get('axis', 'V') == 'V' else -(y1+y0)      # > 0: axis x radius looks against the normal of the sketch
    numbers = part.elements(sketch)
    rings = names190.walk({s: part._points(s) for s in numbers.values()})[1]
    e, f = (numbers[int(t[3][2])] for t in (a, b))
    for ring in rings:
        if e in ring and f in ring:
            i, j, n = ring.index(e), ring.index(f), len(ring)
            demand(n > 2 and (i-j) % n in (1, n-1), 'elements that do not meet once')
            later = (i-j) % n == 1                  # a comes after b
            return [a, b] if later != (beyond > 0) else [b, a]
    demand(False, 'elements of two loops')


def _sided(part, rows, refs, piece=None):
    """The two faces of an edge, left and right as H-190 orders them.

    That rule reads one sketch. An edge between the wall of one feature and a flat face of another stands where the
    first has its own cap, so the flat face takes the place of that cap. This goes beyond what H-190 measured.
    """
    faces = [_tree(part, rows, t) for t in refs]
    if len(faces) == 1:
        return faces
    a, b = refs
    if 'between' in a or 'between' in b:
        # Beside one of the two faces it lies between, the other face keeps the side it had: 128 of 128 in R21 (Codex, 2 January 2027).
        from catre.studio import _faces
        for i, t in enumerate(refs):
            if 'between' in t:
                left, right = ([_faces([n]) for n in _names(q)] for q in _pick(part, rows, t)[0])
                other = [_faces([n]) for n in _names(refs[1-i])]
                if any(n in left for n in other):
                    return [faces[1-i], faces[i]]
                if any(n in right for n in other):
                    return [faces[i], faces[1-i]]
        return _either(rows, refs, faces)
    if a.get('face') == b.get('face') == 'stored' and a['feature'] == b['feature'] and not a.get('also') and not b.get('also'):
        from tools import solid256
        return faces if solid256.left(rows.plan[a['feature']], a['tag'], b['tag'], piece) else faces[::-1]
    turned = lambda t: rows.kind(rows.find(t['feature'])) in ('Shaft', 'Groove', 'Hole')
    if not a.get('also') and not b.get('also') and a['feature'] == b['feature'] and turned(a):
        kind = rows.kind(rows.find(a['feature']))
        if kind != 'Shaft':                         # no edge of one was counted
            rows.unsure.add(str(refs))
        if kind == 'Hole':
            return faces
        found = _turned(part, rows, a['feature'], *faces)
        return found if kind == 'Shaft' else found[::-1]    # as a Pocket turns the rule of a Pad round
    if a.get('also') or b.get('also'):
        # Under two names of one feature the edge is one of that feature, and the order of the two faces that of H-190. Else any two names tell it.
        pairs = sorted(((p, q) for p in _names(a) for q in _names(b)), key=lambda x: x[0]['feature'] != x[1]['feature'])
        for p, q in pairs:
            kept = set(rows.unsure)
            try:
                alone = [_tree(part, rows, p), _tree(part, rows, q)]
                other = _sided(part, rows, [p, q]) != alone
            except ValueError:
                continue
            if rows.unsure == kept:
                return faces[::-1] if other else faces
            rows.unsure = kept
        return _either(rows, refs, faces)
    if a['feature'] == b['feature']:
        return list(part.sides(*faces))
    walls = [i for i, t in enumerate(refs) if t['face'] not in FACES]
    if len(walls) != 1 or turned(a) or turned(b) or 'stored' in (a['face'], b['face']):
        return _either(rows, refs, faces)
    wall, flat = refs[walls[0]], refs[1-walls[0]]
    own = rows.find(wall['feature'])
    word = _cap(rows.plan[wall['feature']], rows.plan[flat['feature']], flat['face'])
    if not word:                                    # the flat face lies across the walls
        return _either(rows, refs, faces)
    own_cap = part.end(own) if word == 'end' else part.start(own)
    return [faces[1-walls[0]] if t == own_cap else t for t in part.sides(own_cap, faces[walls[0]])]


def _room(op, ref):
    """The box around a face: lowest and highest x, y and z."""
    from catre import studio
    if op['kind'] == 'solid':
        from tools import solid256
        return solid256.room(op, ref['tag'])
    o, h, v = op['frame'] if 'frame' in op else ((0, 0, 0), *studio.FRAMES[op.get('plane', 'XY')])
    n = studio._cross(h, v)
    place = lambda x, y, z=0.: [o[i]+x*h[i]+y*v[i]+z*n[i] for i in range(3)]
    if op['kind'] == 'hole':                        # along its axis it is not looked at
        r = max(op['diameter'], *(op.get(k, (0,))[0] for k in ('counterbore', 'counterdrill')), op['diameter']+2*op['countersink'][0]*studio.tan(studio.radians(op['countersink'][1]/2)) if 'countersink' in op else 0)/2
        spots = [place(op['x']+i*r, op['y']+j*r, z) for i in (-1, 1) for j in (-1, 1) for z in (-1e5, 1e5)]
        return [(min(c), max(c)) for c in zip(*spots)]
    if ref['face'] == 'side' and 'at' in ref:
        flat = [p for p in studio.traced(op['profile'], 24)] if op['kind'] in ('shaft', 'groove') else list(ref['at'])
        for p in (op['profile'], *op.get('inner', ())):         # an arc bulges out beyond its ends
            for i, e in enumerate(p.get('edges', ())):
                a, b = p['points'][i], p['points'][(i+1) % len(p['points'])]
                if e[0] != 'line' and sorted(map(list, (a, b))) == sorted(map(list, ref['at'])):
                    flat += studio.traced(dict(points=[a, b], edges=[e, ['line']]), 24)
    else:
        flat = studio.traced(op['profile'], 24)
    if op['kind'] in ('shaft', 'groove'):
        far = max(abs(p[0] if op.get('axis', 'V') == 'V' else p[1]) for p in ref.get('at', flat))
        along = [p[1] if op.get('axis', 'V') == 'V' else p[0] for p in ref.get('at', flat)]
        spots = [place(*((x, t) if op.get('axis', 'V') == 'V' else (t, x)), z) for t in along for x in (-far, far) for z in (-far, far)]
    else:
        spots = [place(*p, z) for p in flat for z in ((op['from'], op['to']) if ref['face'] == 'side' else (op['to' if ref['face'] == 'end' else 'from'],))]
    return [(min(c), max(c)) for c in zip(*spots)]


def _either(rows, refs, faces):
    """Left and right where no rule is known: between two features. 132 picks of R19 to R21 show neither the older nor the newer one on the left, by no direction
    that was tried (H-250). The older one is taken, and the report of the writer counts such edges."""
    parts = lambda t: [q for n in t['between'] for m in _names(n) for q in parts(m)] if 'between' in t else [t]
    rooms = [[_room(rows.plan[t['feature']], t) for n in _names(ref) for t in parts(n)] for ref in refs]
    demand(any(all(p[0] < q[1]+.01 and q[0] < p[1]+.01 for p, q in zip(a, b)) for a in rooms[0] for b in rooms[1]), 'the two faces do not meet')
    ages = [list(rows.plan).index(t['feature']) for t in refs]
    rows.unsure.add(str(refs))
    return faces if ages[0] <= ages[1] else faces[::-1]


def _cap(wall, flat, word):
    """Which cap of the feature with the wall lies where the flat face of another feature is.

    The flat face looks out of the material. A pocket opens there with the cap on that side, a pad stands on
    it with the cap on the other. The floor of a pocket is its start and looks the way the end of a pad does.
    """
    from catre.studio import FRAMES, _cross
    def frame(op):
        o, h, v = op['frame'] if 'frame' in op else ((0, 0, 0), *FRAMES[op['plane']])
        return o, _cross(h, v)
    (o, n), (p, m) = frame(wall), frame(flat)
    along = sum(a*b for a, b in zip(n, m))
    if abs(abs(along)-1) > 1e-9:
        return None
    height = sum((p[i]+m[i]*flat['to' if word == 'end' else 'from']-o[i])*n[i] for i in range(3))
    demand(wall['from']-1e-6 <= height <= wall['to']+1e-6, 'the two faces do not meet')
    out = along*(1 if word == 'end' else -1)*(1 if flat['kind'] == 'pad' else -1)
    return 'end' if (out > 0) == (wall['kind'] == 'pocket') else 'start'


def _named(rows, use, owner, trees, support, piece=None):
    """The rows that name a face or an edge for a dress-up. Returns the first of them.

    piece: the faces at the begin and at the end of the edge, as it runs with the first of both faces on its left. CATIA keeps them as names below the
    row of the edge, those of the begin first, behind its two faces (35 edges of 13 files of R21, Codex, 2 January 2027)."""
    from tools import names190
    part = names190.Part.read(rows.raw())
    from tools import body224
    part.form = bytes.fromhex(body224.HEAD)+names190.TAIL      # of R21, where no feature is there to take it from: 28 of 28 names of faces of such solids (H-256)
    table = data()['names']
    faces, keep = _sided(part, rows, trees, piece), len(trees) == 2
    made = part.name(use, *faces, inside=owner, takes=support, table=table, keep=keep)
    top, serials, limits = rows.top, [], []
    for m in made:
        up = owner if m['owner'] == 'owner' else serials[int(m['owner'][1:])]
        s = rows.add(m['kind'], up, flag=m['flag'], position=owner if m['position'] == 'owner' else m['position'])
        rows.rows[s]['extra'] = rows.rows[s]['extra'] if m['position'] else m['extra']
        rows.rows[s]['ident'] = top+m['identifier']
        serials.append(s)
    rows.top = top+max(m['identifier'] for m in made)
    if piece:
        label = next(s for m, s in zip(made, serials) if m['kind'] == 'BrpIRedge')
        like = next(m for m in made if m['kind'] == 'ShortBrpLocation')
        for end, refs in zip(('_BeginLimits', '_EndLimits'), piece if faces[0] == _tree(part, rows, trees[0]) else piece[::-1]):
            for ref in refs:
                text, makers = names190.text(_tree(part, rows, ref))
                for m in made:
                    if m['kind'] == 'BrpIRedge':
                        f = next(f for f in m['fields'] if f['name'] == end)
                        f['target'] = [*(f.get('target') or []), f'+{len(serials)}']
                        f['operand'] = len(f['target'])
                s = rows.add('ShortBrpLocation', label, flag=like['flag'], position=like['position'])
                # The first of them has 1 behind its flag and the second 2. Their identifiers stand between those of the faces and that of the edge (32 and 3 edges).
                rows.rows[s]['extra'] = len(limits)+1
                rows.rows[s]['ident'] = rows.rows[label]['ident']
                for q in serials[:len(made)]:
                    if rows.rows[q]['ident'] >= rows.rows[s]['ident']:
                        rows.rows[q]['ident'] += 1
                limits.append(dict(like, fields=[dict(f, **({'value': text} if f['name'] == '_Label' else {'target': makers, 'operand': len(makers)})) for f in like['fields']]))
                serials.append(s)
    for m, s in zip(made+limits, serials):
        for f in m['fields']:
            one = lambda t: ('to', serials[int(t[1:])]) if isinstance(t, str) else ('to', *t) if isinstance(t, tuple) else ('to', t)
            if 'target' in f:
                value = [one(t) for t in f['target']] if isinstance(f['target'], list) else one(f['target'])
            else:
                # The place in the history of a solid that was never built. What CATIA writes there is not known.
                value = 0 if f['name'] == 'CurrentResolveScopeInfo' and f['value'] is None else f['value']
                if isinstance(value, (bytes, bytearray, str)) and f['type'] == 10:
                    value = dict(hex=(value.encode('ascii') if isinstance(value, str) else bytes(value)).hex())
            put = rows.put(s, f['name'], f['type'], f['marker'] & ~SYNCED, f['tag'], '' if value is None else 'E8', value)
            if isinstance(f['operand'], int):
                put['seen'] = f['operand']
            if f['mode'] is not None:
                put['mode'] = f['mode']
            else:
                put.pop('mode', None)
    return serials


def dressed(rows, op, after):
    """An EdgeFillet or a Chamfer behind the feature `after`."""
    fillet = op['kind'] == 'fillet'
    features = rows.features()
    if fillet:
        kind, sizes, drives, use = 'EdgeFillet', {'.RibbonList[].Radius': op['radius'], '.ConicRatio': 0.5}, ['.RibbonList[].Radius'], 'fillet edge'
        values = {}
    else:
        kind, use, drives = 'Chamfer', 'chamfer', ['.RibbonList[].Length1']
        two = op.get('length2')                     # with two lengths the angle is not asked
        sizes = {'.RibbonList[].Length1': op['length'], '.RibbonList[].Angle': 45 if two else op.get('angle', 45), '.RibbonList[].Length2': two or 1}
        values = {('.RibbonList[]', 'Mode'): 0 if two else 1}
    at = rows.make(kind, op['name'], values, sizes, drives)
    head = at['the feature']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    rows.plain = not fillet                         # a Chamfer names its edges in plain rows, an EdgeFillet in wrapped ones
    ribbon = at['.RibbonList[]']
    ribbons = []
    if op.get('first'):
        from tools import names190
        part = names190.Part.read(rows.raw())
    for i, edge in enumerate(op['edges']):
        if i:
            # Each further edge has a ribbon of its own, without a size.
            r = data()['kinds'][kind]['rows']['.RibbonList[]']
            ribbon = rows.add(r['kind'], head, r['role'], r['flag'])
            for name, type_, marker, tag, state, holds in r['fields']:
                rows.put(ribbon, name, type_, marker, tag, state if re.fullmatch(r'-?\d+', holds) else 'empty E9 04', int(holds) if re.fullmatch(r'-?\d+', holds) else None)
        ribbons.append(ribbon)
        named = _named(rows, 'fillet' if fillet and len(edge) == 1 else use, head, edge, after, (op.get('pieces') or [None]*len(op['edges']))[i])
        rows.rows[named[0]]['link']['owner'] = ribbon
        rows.put(ribbon, 'ObjectList', LINK, 0xe4, '', 'link E8', [('to', named[0])])
        if op.get('first'):
            # 0: Length1 lies on the left face of the edge, 1: on the right one (H-199).
            wanted = _tree(part, rows, edge[op['first'][i]])
            rows.field(ribbon, 'ReferenceFace')['value'] = _sided(part, rows, edge, (op.get('pieces') or [None]*len(op['edges']))[i]).index(wanted)
    rows.put(head, 'RibbonList', LINK, 0xe4, '', 'link E8', [('to', r) for r in ribbons])
    at['ribbons'] = ribbons
    for r in ribbons:
        rows.put(r, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k, o in rows.rows.items() if o['link'].get('owner') == r])
    listed = [s for s in rows.link(head, '_FtrList') if s not in ribbons]
    rows.put(head, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in listed[:1]+ribbons+listed[1:]])
    return at


def _plane(rows, name):
    role = name.lower()+'-plane'
    return next(s for s, o in rows.rows.items() if o['kind'] == 'GSMPlane' and o['role'] == role)


def mirrored(rows, op, after):
    """The solid so far and its image in a plane of the origin. One of the plan is led there by tools.plane224.add."""
    features = rows.features()
    at = rows.make('Mirror', op['name'], {('the feature', 'SymPlane'): ('to', _plane(rows, op['plane'] if op['plane'] in ('XY', 'YZ', 'ZX') else 'XY')), ('the feature', 'GenerTool'): None, ('the feature', 'ListSpec'): None},
                   {}, [], skip=('.GenerTool',))
    head = at['the feature']
    rows.rows[head]['fields'] = [f for f in rows.rows[head]['fields'] if f['name'] != 'GenerTool']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    return at


def turned(rows, op, after, seed=None):
    """A CircPattern of the feature in front of it, or of `seed`, evenly over a full turn about an axis of the origin."""
    n = op['count']
    features = rows.features()
    plane = {'Z': 'XY', 'X': 'YZ', 'Y': 'ZX'}[op['axis']]
    numbers = {'.RadialNumber': 1, '.AngularNumber': n, '.RadialStep': 20, '.AngularStep': 360/n, '.RadialPosition': 1, '.AngularPosition': 1, '.i': 1, '.j': 1, '.AngleXY': 0}
    at = rows.make('CircPattern', op['name'], {('the feature', 'Direction'): ('to', _plane(rows, plane)), ('the feature', 'Item'): None if seed == -1 else ('to', seed or after), ('the feature', 'link'): None,
                                               ('.Site', 'Posj'): [1, n]+[0xffffffff]*(n-1)}, numbers, ['.AngularStep'])
    head = at['the feature']
    # The step stands as a number. The relation CATIA adds for a complete crown is left out together with its field.
    rows.rows[head]['fields'] = [f for f in rows.rows[head]['fields'] if f['name'] != 'link']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    return at


def patterned(rows, op, after):
    from tools import pattern224                    # a module of its own, which stands on this one
    return pattern224.write(rows, op, after)


def threaded(rows, op, after):
    """A Thread on the wall of a round Pad or Pocket. It changes no geometry."""
    features = rows.features()
    inside = rows.kind(rows.find(op['face']['feature'])) == 'Pocket'
    at = rows.make('Thread', op['name'], {('the feature', 'TypeThread'): int(inside), ('the feature', 'StandardTable'): None}, {
        '.Diameter': op['diameter'], '.Depth': op['depth'], '.Pitch': op['pitch'], '.SupportDiameter': op['support'], '.SupportDepth': op['length'],
        '.ThreadDescription': op.get('description', ''), '.InternalDiameter': 0, '.RotationSide': 1, '.StandardType': ''}, ['.Diameter', '.Depth'])
    head = at['the feature']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    faces = []
    for use, field, ref in (('thread', 'FaceSupport', op['face']), ('thread limit', 'FaceLimit', op['limit'])):
        s = _named(rows, use, head, [ref], after)[0]
        rows.put(head, field, LINK, 0xc4, '', 'link E8', ('to', s))
        faces.append(s)
    listed = rows.link(head, '_FtrList')
    k = next((i for i, s in enumerate(listed) if rows.kind(s) == 'MFparameter'), len(listed))
    rows.put(head, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', s) for s in listed[:k]+faces+listed[k:]])
    return at


def hollowed(rows, op, after):
    """A Shell that opens faces of earlier pads and pockets."""
    features = rows.features()
    at = rows.make('Shell', op['name'], {('the feature', 'FaceList'): None}, {'.IntOffset': op['inside'], '.ExtOffset': op['outside'], '.MaxDeviation': 0.1}, ['.ExtOffset', '.IntOffset'])
    head = at['the feature']
    features.insert(features.index(after)+1, head)
    rows.order(features)
    faces = [_named(rows, 'shell', head, [ref], after)[0] for ref in op['faces']]
    rows.put(head, 'FaceList', LINK, 0xe4, '', 'link E8', [('to', s) for s in faces])
    listed = [s for s in rows.link(head, '_FtrList') if s not in faces]
    k = next((i for i, s in enumerate(listed) if rows.kind(s) == 'MFparameter'), len(listed))
    rows.put(head, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', s) for s in listed[:k]+faces+listed[k:]])
    return at


def driven(rows, feature, size):
    """The row that puts a dimension of a feature in force."""
    q = rows.add('MFparameter', feature)
    for name, type_, marker, tag, state, holds in data()['kinds']['Pad']['rows']['drives .EndLimit.Length']['fields']:
        rows.put(q, name, type_, marker, tag, state, ('to', size) if name == 'MAvalue' else 0 if name == 'display_parameter_mode' else None)
    return q


def thinned(rows, s, sizes):
    """A Pad or Pocket becomes a wall along its outline. Both thicknesses are in force then, in 11,808 of 11,808 features (H-194).

    The first lies inside the outline, in 7 public designs. One has a second, outside (H-199)."""
    rows.put(s, 'Thin', 0x1c, 0xc4, '', 'value E8', 1)
    made = []
    for name, value in zip(('ThickThin1', 'ThickThin2'), sizes):
        size = rows.link(s, name)
        demand(isinstance(size, int), 'the feature has no row for its wall')
        rows.rows[size]['parameter'].update(value=value, number=1)
        if not rows.ident(size):
            rows.rows[size].update(ident=rows.number(), changed=rows.now)
        rows.put(s, name, LINK, 0xc4, '', 'link E8', ('to', size))
        made.append(driven(rows, s, size))
    rows.put(s, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in rows.link(s, '_FtrList')+made])


def native(rows):
    """Points in which the generated Holes and radius dimensions differ from every public one (H-188, H-191, H-194)."""
    for s, o in rows.rows.items():
        # An outline with more edges raised the last number. The count behind it starts at 619 in R21 (H-192).
        f = next((f for f in o['fields'] if f['name'] == 'LastReportName'), None) if o['kind'] == 'PRTSketch' else None
        if f and isinstance(f.get('value'), int):
            f['seen'] = REPORTED+f['value']
        # An arc that runs with the clock in an outline against it says so: Sense times its own way is 1 (H-197).
        if o['kind'] == '2DCircle' and rows.field(s, 'Sense') and (rows.field(s, 'DataBloc') or {}).get('value'):
            rows.field(s, 'Sense')['value'] = 1 if rows.field(s, 'DataBloc')['value'][-1] > 0 else 0xffffffff
    for s in [s for s, o in rows.rows.items() if o['kind'] == 'Hole']:
        limit = rows.link(s, 'StartLimit')
        mode = rows.rows[rows.link(limit, 'Type')]['parameter']['value']
        if not isinstance(rows.link(limit, 'OffsetFromSurface'), int):
            size = rows.size('LENGTH', limit, 'OffsetFromSurface', 0, False)
            rows.put(limit, 'OffsetFromSurface', LINK, 0xc4, '', 'link E8', ('to', size))
            rows.put(limit, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in rows.link(limit, '_FtrList')+[size]])
        rows.put(limit, 'Length', LINK, 0xc4 if mode in (0, 1) else 0xc0, '', 'link E8', ('to', rows.link(limit, 'Length')))
        angle = rows.link(limit, 'BottomAngle')
        if mode in (0, 1) and rows.field(s, 'BottomType').get('value') == 1 and not any(o['kind'] == 'MFparameter' and rows.link(q, 'MAvalue') == angle for q, o in rows.rows.items()):
            if not rows.ident(angle):
                rows.rows[angle].update(ident=rows.number(), changed=rows.now)
                rows.rows[angle]['parameter']['number'] = 1
                rows.put(limit, 'BottomAngle', LINK, 0xc4, '', 'link E8', ('to', angle))
            rows.put(s, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in rows.link(s, '_FtrList')+[driven(rows, s, angle)]])
        if mode in (2, 3, 6):
            # Cut off by what the hole ends at. The depth is left over and no input.
            f = rows.field(s, 'BottomType')
            f.pop('mode', None)
            f['value'] = 2
    for s, o in rows.rows.items():
        if o['kind'] == 'String' and o['role'] == 'ThreadDescription' and not o['fields']:
            rows.put(s, 'ListOfValues', 0x12, 0xe0, '', 'empty E8', None)
    # A driving radius that is shown as a diameter has a tolerance and a range, both unset.
    for s, o in list(rows.rows.items()):
        shown = rows.link(s, 'CstAttr_Dimension') if o['kind'] == 'ConstraintDYS' else None
        if shown and rows.rows[shown]['parameter']['value'] == 1:
            for size in rows.link(s, 'values'):
                if rows.rows[size]['role'] == 'Radius' and not rows.field(size, 'Range'):
                    rows.put(size, 'Tolerance', 0x07, 0xe0, '', 'empty E8', None)
                    rows.put(size, 'Range', 0x07, 0xe0, '', 'value E8', [0, 0, 0, 0])
    # A second HoleLimit that nothing owns, with its rows.
    for s in [s for s, o in rows.rows.items() if o['kind'] == 'HoleLimit' and o['link'].get('owner') is None]:
        demand(not any(s in (rows.link(q, n) if isinstance(rows.link(q, n), list) else [rows.link(q, n)]) for q in rows.rows for n, _ in rows.rows[q]['link']['links'] if q != s), 'the spare limit is in use')
        rows.drop(s)


def mirrored_extent(rows, s):
    """The second limit follows the first (H-194): the switch of the relation is 2, the length names the relation and is not driven."""
    first, second = (rows.link(rows.link(s, limit), 'Length') for limit in ('EndLimit', 'StartLimit'))
    relation = rows.link(s, 'SymRel')
    rows.rows[rows.link(relation, 'active')]['parameter']['value'] = 2
    rows.rows[second]['parameter']['value'] = rows.rows[first]['parameter']['value']
    if not rows.ident(second):
        rows.rows[second].update(ident=rows.number(), changed=rows.now)
        rows.rows[second]['parameter']['number'] = 1
    rows.put(second, 'Valby', LINK, 0xc4, '', 'link E8', ('to', relation))
    drives = [k for k, o in rows.rows.items() if o['kind'] == 'MFparameter' and rows.link(k, 'MAvalue') == second]
    kept = [k for k in rows.link(s, '_FtrList') if k not in drives]
    rows.put(s, '_FtrList', LIST, rows.field(s, '_FtrList')['marker'] & ~SYNCED, '', 'link E8', [('to', k) for k in kept])
    for k in drives:
        rows.drop(k)
    rows.doc['count'] = max(rows.rows)


# The record of a countersink with another number. 18 stands behind its name in a design from before R18, 1b in a Hole of R19 (Corpus,
# 1 January 2027). In R21 nobody here has seen the two records, only the fields behind them (state/h173.json, second session).
HEADS = {kind: '110309dc6411000000e935dc49780000000107000000050009'+number+'000000000c00000000000000000000043651544b' for kind, number in
         (('HoleTaperedType', '18'), ('HoleCounterDrilledType', '1b'))}


def sunk(rows, op):
    """A simple Hole gets a countersunk head, given by depth and angle, a counterdrilled one, or it is tapered as a whole."""
    from math import radians, tan
    s = rows.find(op['name'])
    recipe = data()['kinds']['Hole']['rows']
    if 'countersink' in op:
        depth, angle = op['countersink']
        number, kind = 3, 'HoleCounterSunkType'
        sizes, drives = [('Angle', angle), ('Depth', depth), ('Diameter', op['diameter']+2*depth*tan(radians(angle/2)))], ('Depth', 'Angle')
    elif 'counterdrill' in op:
        number, kind, drives = 4, 'HoleCounterDrilledType', ('Angle', 'Depth', 'Diameter')
        sizes = list(zip(('Diameter', 'Depth', 'Angle'), op['counterdrill']))
    else:
        number, kind, sizes, drives = 1, 'HoleTaperedType', [('Angle', op['taper'])], ('Angle',)
    head = rows.add(kind, s, flag=recipe['.TypeObject']['flag'])
    size = {k: rows.size('ANGLE' if k == 'Angle' else 'LENGTH', head, k, v, k in drives) for k, v in sizes}
    for name, type_, marker, tag, state, holds in recipe['.TypeObject']['fields']:
        if name == 'Mode' and number != 3 or name.removeprefix('New') not in ('_FtrList', 'Mode', *size):
            continue
        value = [('to', k) for k in size.values()] if name == '_FtrList' else ('to', size[name]) if name in size else 0 if name == 'Mode' else None
        rows.put(head, name, type_, marker, tag, state, value)
    driving = [driven(rows, s, size[k]) for k in drives]
    f = rows.field(s, 'Type')
    f.pop('mode', None)
    f['value'] = number
    rows.put(s, 'TypeObject', LINK, 0xc4, '', 'link E8', ('to', head))
    rows.put(s, '_FtrList', LIST, 0xe0, '', 'link E8', [('to', k) for k in rows.link(s, '_FtrList')+[head]+driving])


REPORTED = 619
NATIVE = dict(fillet=dressed, chamfer=dressed, mirror=mirrored, rectpattern=patterned, circpattern=patterned, thread=threaded, shell=hollowed)


def freed(rows, sketch):
    """The sketch without its constraints. What it draws stays where it is."""
    solver = rows.link(sketch, 'SolveManager')
    gone = [s for s, o in rows.rows.items() if o['kind'] == 'ConstraintDYS' and o['link']['owner'] == sketch]
    if not gone:
        return
    for s in gone:
        rows.drop(s)
    f = rows.field(solver, 'Constraints')
    rows.put(solver, 'Constraints', f['type'], f['marker'] & ~SYNCED, f['tag'], 'empty E8', None)
    f = rows.field(sketch, '_FtrList')
    rows.put(sketch, '_FtrList', f['type'], f['marker'], f['tag'], 'link E8', [('to', s) for s in rows.link(sketch, '_FtrList') if s in rows.rows])


def shut(rows):
    """A body closes after the last feature in it, the properties and the part after that, as in K5.13 and public parts (H-232)."""
    order, main = [], rows.link(2, 'MainTool')

    def visit(body):
        for s in rows.link(body, '_FtrList') or []:
            for b in [s] if rows.kind(s) == 'MechanicalTool' else rows.link(s, 'ToolList') or [x for x in [rows.link(s, 'SecondOperand')] if x] if rows.kind(s) in ('Add', 'Remove', 'Intersect', 'Assemble') else []:
                if b not in order and b != body:
                    visit(b)
        order.append(body)
    for body in [s for s, o in rows.rows.items() if o['kind'] == 'MechanicalTool' and s != main]+[main]:
        if body not in order:
            visit(body)
    order.remove(main)
    for s in [*order, main, *(s for s, o in rows.rows.items() if o['kind'] == 'MechanicalPartProperties'), 2]:
        rows.rows[s]['closing'] = rows.stamp()


def extend(raw, ops, more=None):
    """The features the older writers leave out, each at its place, then the marks of a part that waits for an Update.

    `raw` holds every Pad, Pocket and Hole of `ops`, and a Pad or Pocket in place of each Shaft and Groove.
    more: called with the rows before they are marked.
    """
    from tools import body224, unbuilt193
    rows = Rows(raw)
    rows.plan, rows.unsure, rows.plain = {op['name']: op for op in ops}, set(), False
    body224.divide(rows, ops)
    before = None
    for op in ops:
        kind = op['kind']
        if op.get('inner') and kind in ('shaft', 'groove', 'rib', 'slot'):
            from tools import curve224
            curve224.joined(rows, op)               # while a Pad still stands in for it
        if kind in body224.KINDS:
            before = body224.turn(rows, op, before)
        elif kind == 'solid':
            from tools import solid256
            before = solid256.row(rows, op)
        elif kind in ('shaft', 'groove'):
            before = revolved(rows, op, rows.find(op['name']))['the feature']
        elif kind in ('rib', 'slot'):
            from tools import curve224
            before = curve224.swept(rows, op, rows.find(op['name']), rows.find(op['name']+curve224.PATH))['the feature']
        elif kind in NATIVE:
            before = NATIVE[kind](rows, op, before)['the feature']
        else:
            before = rows.find(op['name'])
            if op.get('inner'):
                from tools import curve224
                curve224.joined(rows, op)
            if op.get('outside'):
                s = before
                rows.put(s, 'Outer', 28, 0xc4, '', 'value E8', 1)
            if op.get('thin'):
                thinned(rows, before, op['thin'])
            if any(k in op for k in ('countersink', 'counterdrill', 'taper')):
                sunk(rows, op)
            if op.get('free') and kind == 'hole':
                freed(rows, rows.link(before, 'Sketch'))
            if op.get('mirrored'):
                mirrored_extent(rows, rows.find(op['name']))
        if op.get('off'):
            # Nothing else says it (H-193). The number in front counts the switches: even where a feature is on, odd where it is off.
            f = rows.field(before, 'NewActivity')
            count = f['seen'] if f else 1020
            rows.put(before, 'NewActivity', 8, 0xc4, '', 'value E8', 0)['seen'] = count+1
    native(rows)
    first = body224.close(rows, before)
    if more:
        more(rows)
    shut(rows)
    if all(op['kind'] in ('solid', 'body', 'plane') for op in ops):
        from tools import solid256
        solid256.seen(rows)
        return solid256.calm(rows.raw())
    made = rows.raw()
    return unbuilt193.settle(made, first)


def read(raw, bodies=(), spec=None, called=None, doc=None):
    """{serial: operation} of the features only this module writes, and the heads of holes."""
    rows = Rows(raw, spec)
    out, notes = {}, {}
    name = called or (lambda s: next((f.get('value') for f in rows.rows[s]['fields'] if f['name'] == 'MMAlias'), None) or f'{rows.rows[s]["role"]}.{rows.rows[s].get("extra", 1)}')
    size = lambda s, *path: _size(rows, s, path)
    place = rows.places = doc.places if doc else Places(raw, spec)
    from tools import forms224
    for rows.body, s in [(b, s) for rows.body in bodies or [rows.body] for b in [rows.body] for s in rows.features()]:
        kind = rows.kind(s)
        try:
            demand(not _short(rows, s), 'it holds a short row, which is not read')
            if kind in ('Shaft', 'Groove'):
                axis = rows.link(s, 'Axis')
                way = rows.kind(rows.link(axis, 'Direction')) if axis and rows.link(axis, 'Direction') in rows.rows else None
                angles = [size(s, 'EndAngle'), size(s, 'StartAngle')]
                # About an axis of its sketch, its centre line or another line. To which side an angle turns no record shows
                # (H-212), and its two ends change places with it. The reading of the writer comes first.
                how = dict(axis=way[7]) if way in ('2DAxis_VDirection', '2DAxis_HDirection') else dict(line=place().axis_of(s))
                out[s] = dict(kind=kind.lower(), name=name(s), **how, angles=angles)
                if abs(sum(angles)-360) > 1e-6 and angles[0] != angles[1]:
                    out[s]['either'] = [{}, dict(angles=angles[::-1], swapped=True)]
            elif kind in ('EdgeFillet', 'Chamfer'):
                ribbons = rows.link(s, 'RibbonList')
                out[s] = _dressed(rows, kind, ribbons, name(s), name, size, place, s)
            elif kind == 'Mirror':
                listed = [q for q in rows.link(s, 'ListSpec') or [] if rows.kind(q) not in ('PRTSketch', 'Sketch')]
                at = rows.link(s, 'SymPlane')
                try:
                    out[s] = dict(kind='mirror', name=name(s), plane=_named_plane(rows, at))
                except Refused:
                    out[s] = dict(kind='mirror', name=name(s), plane='frame', frame=place().frame_of(at), at=at)
                out[s]['items'] = listed or None
            elif kind in ('RectPattern', 'CircPattern'):
                from tools import pattern224
                out[s] = pattern224.read(rows, s, name(s), place)
            elif kind == 'Shell':
                out[s] = dict(kind='shell', name=name(s), inside=size(s, 'IntOffset'), outside=size(s, 'ExtOffset'), **_faces(rows, rows.link(s, 'FaceList'), name, place, s))
            elif kind == 'Thread':
                # They are 0 and 1 in every public thread (H-194). What 1 and 1 means is open. forms224.told says so.
                side, turn = (rows.field(s, 'SensThread') or {}).get('value') or 0, rows.link(s, 'RotationSide')
                turn = (rows.rows[turn].get('parameter') or {}).get('value') if turn in rows.rows else None
                demand(side in (0, 1) and (turn is None or side == 1 or turn == 1), 'its sense is stated in two ways')
                found = _faces(rows, [rows.link(s, 'FaceSupport'), rows.link(s, 'FaceLimit')], name, place, s)
                out[s] = dict(kind='thread', name=name(s), diameter=size(s, 'Diameter'), pitch=size(s, 'Pitch'), depth=size(s, 'Depth'), support=size(s, 'SupportDiameter'), length=size(s, 'SupportDepth'),
                              face=found['faces'][0], limit=found['faces'][1], places=found['places'], **({'left': True} if side else {}))
            elif kind == 'Hole' and rows.field(s, 'Type').get('value') in (1, 3, 4):
                out[s] = _sunk(rows, s, size)
            elif kind in forms224.KINDS and doc:
                out[s] = forms224.read(doc, rows, s, name(s), place)
        except (ValueError, StopIteration, KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
            # A refusal can come from the reader of sketches too. It concerns this one feature.
            notes[s] = str(exc) if type(exc).__name__ == 'Refused' else 'its rows are not read'
    return out, notes


def _short(rows, s):
    """A feature, or a row it owns, leads to a row of which only the start is read (tools.empty192). What is said there would be missing."""
    todo, seen = [s], {s}
    while todo:
        for _, to in rows.rows[todo.pop()]['link']['links']:
            found = [e['to'] for e in to['entries'] if e] if isinstance(to, dict) and 'entries' in to else [to]
            for q in (f[0] if isinstance(f, list) else f for f in found):
                if not isinstance(q, int) or q in seen or q not in rows.rows:
                    continue
                if 'opaque' in rows.rows[q]:
                    return True
                if rows.rows[q]['link'].get('owner') in seen:
                    seen.add(q)
                    todo.append(q)
    return False


def _size(rows, s, path):
    for name in path:
        s = rows.link(s, name)
    return rows.rows[s]['parameter']['value']


def _sunk(rows, s, size):
    """The head of a countersunk or counterdrilled hole, or the angle of a tapered one. A countersink comes as depth and angle, whichever two are given (H-194)."""
    from math import atan, degrees, radians, tan
    head, wide = rows.link(s, 'TypeObject'), size(s, 'Diameter')
    demand(head in rows.rows, 'its head holds no sizes')
    if rows.field(s, 'Type').get('value') == 1:
        return dict(taper=size(head, 'Angle'))          # the whole angle. Diameter is that at the bottom, by two section sketches of one design
    if rows.field(s, 'Type').get('value') == 4:
        return dict(counterdrill=[size(head, 'Diameter'), size(head, 'Depth'), size(head, 'Angle')])
    mode = (rows.field(head, 'Mode') or {}).get('value') or 0
    if mode == 0:
        return dict(countersink=[size(head, 'Depth'), size(head, 'Angle')])
    step = (size(head, 'Diameter')-wide)/2
    demand(mode in (1, 2) and step > 0, 'its head is not in a known form')
    if mode == 1:
        deep = size(head, 'Depth')
        return dict(countersink=[deep, 2*degrees(atan(step/deep))])
    return dict(countersink=[step/tan(radians(size(head, 'Angle')/2)), size(head, 'Angle')])


def _dressed(rows, kind, ribbons, called, name, size, place=None, user=None):
    """An EdgeFillet or Chamfer. Each ribbon with a size starts an operation, those without belong to the one before."""
    field, out = 'Radius' if kind == 'EdgeFillet' else 'Length1', []
    for r in ribbons:
        edges, places = _edges(rows, r, name, place, user)
        # Length1 lies on the left face of the edge with ReferenceFace 0, on the right one with 1 (H-199, 16 and 19 designs).
        # For all edges of one face that is a lead only.
        side = (rows.field(r, 'ReferenceFace') or {}).get('value')
        for at in places:
            left = (at or {}).pop('left', None)
            if at is not None and left is not None and kind == 'Chamfer' and side in (0, 1):
                at['first'] = left if side == 0 else 1-left
        places = [at or None for at in places]
        if out and rows.link(r, field) and not out[-1]['edges']:
            out.pop()                               # from R27 on the first ribbon can hold a size alone (H-194)
        if not out or rows.link(r, field):
            if kind == 'EdgeFillet':
                new = dict(kind='fillet', radius=size(r, 'Radius'))
            else:
                mode, one = rows.field(r, 'Mode').get('value'), size(r, 'Length1')
                demand(mode in (0, 1), 'its sizes are not in a known form')
                angle = size(r, 'Angle') if mode else None
                two = size(r, 'Length2') if not mode else one
                new = dict(kind='chamfer', length=one)
                if mode and abs(angle-45) > 1e-9 or abs(two-one) > 1e-9:
                    new.update(dict(angle=angle) if mode else dict(length2=two), either=[{}, dict(flip=True)])
                elif not mode:
                    new['length2'] = two            # two equal lengths are 45 degrees only between faces that stand square
            out.append(dict(new, name=called if not out else f'{called}_{len(out)+1}', edges=[], places=[]))
        out[-1]['edges'] += edges
        out[-1]['places'] += places
    for op in out:
        if 'either' in op and all(at and 'first' in at for at in op['places']):
            op['check'] = op.pop('either')          # the rule says it, and the stored solid is asked all the same
        elif 'either' not in op and not (op['kind'] == 'chamfer' and op['places'] and all(at and 'first' in at for at in op['places'])):
            # An even one keeps its side as well: 45 degrees are not the same on both faces where these do not meet at a right angle.
            op['places'] = [{k: v for k, v in (at or {}).items() if k != 'first'} or None for at in op['places']]
    out = [dict(op, name=called if n == 0 else f'{called}_{n+1}') for n, op in enumerate(op for op in out if op['edges'])]
    demand(out, 'it names no edge')
    return out[0] if len(out) == 1 else out


ROUND = ('cylinder', 'cone', 'torus')


class Places:
    """Where planes, faces and lines of a part lie, after H-198. The part is read for it only where something asks."""
    def __init__(self, raw, spec=None):
        self.raw, self.spec, self.part, self._rows, self._traces = raw, spec, None, None, None

    @property
    def rows(self):
        if self._rows is None:
            self._rows = Rows(self.raw, self.spec)
            self._rows.places = self
        return self._rows

    def __call__(self):
        from tools import place198
        if self.part is None:
            self.part = place198.Part.read(self.raw)
            self.part.held = False
        return self

    def _ask(self, how, *args):
        from tools import place198
        try:
            return how(place198)
        except place198.ERRORS as exc:
            raise Refused(f'the place of what it refers to is not known: {exc}') from exc

    @property
    def traces(self):
        from tools import trace224
        if self._traces is None:
            self._traces = trace224.Traces(self.raw, self.part)
        return self._traces

    def spot(self, s, user=None):
        """Where the named face or the pieces of the named edge lay in the solid they were picked on, and whose solid that was, or None."""
        from tools import trace224
        try:
            self()
            return self.traces.spot(s, user)
        except trace224.ERRORS:
            return None

    def carrier_of(self, s, user=None):
        """What surface a named face lies on in the stored solid: kind, point, direction, centres of its round borders. Or None."""
        from tools import trace224
        try:
            return self.traces.carrier(s, user)
        except trace224.ERRORS:
            return None

    def frame_of(self, s):
        """The natural frame of a plane or flat face: origin, horizontal, vertical. A face of any feature by the stored solid, where
        its two sides are not told apart."""
        from tools import place198, plane224
        try:
            p = self._ask(lambda m: m.support_plane(self.part, s))
        except Refused:
            if self.part.kind(s) not in place198.FACE:
                raise
            on = self.carrier_of(s)
            demand(not on or on[0] == 'plane', 'it refers to a face that is not flat')
            p = place198.Plane(on[1], on[2]) if on else self._ask(lambda m: self.part.stored_face(s))
        return [list(map(float, w)) for w in plane224.natural(p.p, p.n)]

    def line_of(self, s):
        """A point and the direction of an edge, a line or an axis."""
        from tools import place198
        try:
            line = self._ask(lambda m: m.axis(self.part, s))
        except Refused:
            # An edge between faces of other features, by the stored solid. The pieces of a divided one lie in one line.
            found = self.spot(s) if self.part.kind(s) in place198.EDGE else None
            if not found:
                raise
            found = found['on']
            (a, _, b), to = found[0], lambda p, q: [y-x for x, y in zip(p, q)]
            line = place198.Line(a, place198.unit(to(a, b)))
            demand(all(max(map(abs, place198.cross(to(a, p), line.d))) < 1e-4 for q in found for p in q), 'an edge that is no line')
        return [list(map(float, line.p)), list(map(float, line.d))]

    def imported(self, s, tree, several=False):
        """The face of a solid without a feature that this name means: its record in the stored solid. Or a list of all with it."""
        from tools import brep206, solid224
        try:
            held = solid224.stored(self.raw)
            return (held.named if several else held.face)(self().part, tree, s)
        except brep206.Open as exc:
            raise Refused(str(exc)) from exc

    def within(self, s, tree=None):
        """The faces with this name in the stored result of a surface feature. A plane has one face, and no name for it."""
        from tools import brep206, skin260
        try:
            return skin260.named(self.raw, self().part, tree, s)
        except brep206.Open as exc:
            raise Refused(str(exc)) from exc

    def point_of(self, s):
        return list(map(float, self._ask(lambda m: m.point(self.part, s))))

    def axis_of(self, s):
        """A point and the direction of the line a Shaft or Groove turns about."""
        from tools import place198
        try:
            line = self._ask(lambda m: m.turns(self.part, s))
        except Refused:
            to = self.part.link(self.part.link(s, 'Axis'), 'Direction')
            if self.part.kind(to) in place198.EDGE:
                return self.line_of(to)
            on = self.carrier_of(to) if self.part.kind(to) in place198.FACE else None
            if not on or on[0] not in ROUND:
                raise
            return [list(map(float, w)) for w in on[1:3]]
        return [list(map(float, line.p)), list(map(float, line.d))]


def _named_plane(rows, s):
    demand(s in rows.rows and rows.kind(s) == 'GSMPlane' and rows.rows[s]['role'][:2] in ('xy', 'yz', 'zx'), 'it stands on no plane of the origin')
    return rows.rows[s]['role'][:2].upper()


def _below(rows, s, kind):
    return [q for q in rows.group(s) if rows.kind(q) == kind]


def _stated(rows, s):
    """The names a selection states: of one face, or of the two beside an edge (H-190). Once CATIA has found an edge
    again it also keeps the places it found, below the same rows. Those are no part of the name."""
    one = lambda s, name: _first(rows, s, name)
    if rows.kind(s) == 'FeatureIntersectionEdge':
        s = one(s, 'AreteInit')
    label = one(s, 'Label') if s in rows.rows else None
    demand(label in rows.rows and rows.kind(label) in ('BrpRsur', 'BrpIRedge'), 'a name of neither an edge nor a face')
    sides = [label] if rows.kind(label) == 'BrpRsur' else rows.link(label, '_Supports') or [rows.link(label, n) for n in ('_LeftSupport', '_RightSupport')]
    found = [one(q, '_Support') for q in sides if q in rows.rows]
    demand(len(found) == len(sides) and len(found) in (1, 2) and all(q in rows.rows and rows.kind(q) == 'ShortBrpLocation' for q in found), 'a name of neither an edge nor a face')
    return found


def _face(rows, s, name):
    found = _stated(rows, s)
    demand(len(found) == 1, 'a face with no single name')
    return _located(rows, found[0], name)


def _picked(rows, s, name, place=None, user=None):
    """What one selection names, as one face or the two beside an edge, and its place in the solid it was picked on.

    The place is None where the part does not keep it. Without a name that is known here the first is empty, and the place
    has to do. `one` says that CATIA meant one piece of what has this name: the row then holds what limits it (H-190).
    """
    from tools import solid224
    spot, found, why = {}, [], None
    try:
        named = [_located(rows, q, name) for q in _stated(rows, s)]
        found = sorted(named, key=lambda t: (t['feature'], str(t.get('face')), str(t.get('at') or t.get('tag'))))
        if len(named) == 2:
            spot['left'] = found.index(named[0])    # which of the two stands on the left of the edge (H-190)
    except Refused as exc:
        why = exc
    if _limited(rows, s):
        spot['one'] = True
        bounds = _bounds(rows, s, name)
        if not why and any(any(q) for q in bounds.values()):
            spot['bounds'] = {k: v[::-1] if k == 'beside' and len(named) == 2 and spot['left'] == 1 else v for k, v in bounds.items() if any(v)}
            if 'ends' in spot['bounds'] and 'left' in spot:
                spot['bounds']['left'] = spot['left']       # which way the edge runs, so which end is the first
    on = place.spot(s, user) if place else None
    if on:
        spot.update(on)
    demand(found or on, why)
    if len(found) == 2 and all(t.get('face') == 'stored' and not t.get('also') and 'of' not in t for t in found) and found[0]['feature'] == found[1]['feature'] \
            and solid224.stored(rows.places.raw).between(found[0]['row'], *(t['tag'] for t in found)) != 1:
        # Two faces of an imported solid that share more than one edge. Only a place with one piece tells which, or the faces at its ends.
        demand(on and len(on['on']) == 1 or any(spot.get('bounds', {}).get('ends', ())), 'an edge that its two faces do not tell apart')
        spot['one'] = True
    return found, spot or None


def _limited(rows, s):
    label = _first(rows, _first(rows, s, 'AreteInit') if rows.kind(s) == 'FeatureIntersectionEdge' else s, 'Label')
    sides = [label, *(rows.link(label, '_Supports') or []), *(rows.link(label, k) for k in ('_LeftSupport', '_RightSupport'))] if label in rows.rows else []
    return any(rows.link(q, k) for q in sides if q in rows.rows for k in ('_Limits', '_BeginLimits', '_EndLimits'))


def _bounds(rows, s, name):
    """What the one piece that is meant ends at, by the names CATIA keeps with it (H-190): `ends`, the faces at the two ends of an
    edge, and `beside`, for each face of the selection those next to its piece. A name that is not known here is left out."""
    label = _first(rows, _first(rows, s, 'AreteInit') if rows.kind(s) == 'FeatureIntersectionEdge' else s, 'Label')

    def named(q, k):
        out = []
        held = rows.link(q, k) if q in rows.rows else None
        for t in held if isinstance(held, list) else [] if held is None else [held]:
            try:
                out.append(_located(rows, t, name))
            except (Refused, KeyError, TypeError, AttributeError):
                continue
        return out
    sides = [label] if rows.kind(label) == 'BrpRsur' else rows.link(label, '_Supports') or [rows.link(label, n) for n in ('_LeftSupport', '_RightSupport')]
    return dict(ends=[named(label, '_BeginLimits'), named(label, '_EndLimits')] if rows.kind(label) != 'BrpRsur' else [], beside=[named(q, '_Limits') for q in sides])


def _first(rows, s, name):
    found = rows.link(s, name) if s in rows.rows else None
    return next(iter(found), None) if isinstance(found, list) else found


def _edges(rows, ribbon, name, place=None, user=None):
    """What a ribbon works on: edges as their two faces, and whole faces, which stand for every edge around them. And their places."""
    found = [_picked(rows, s, name, place, user) for s in rows.link(ribbon, 'ObjectList') or []]
    return [e for e, _ in found], [p for _, p in found]


def _edge(rows, ribbon, name):
    found, _ = _edges(rows, ribbon, name)
    demand(len(found) == 1, 'a ribbon with several edges')
    return found[0]


def _faces(rows, listed, name, place=None, user=None):
    """Whole faces as the keys of an operation. A face without a name that is known here is empty and has its place."""
    found = [_picked(rows, s, name, place, user) for s in listed or []]
    for _, at in found:
        (at or {}).pop('left', None)
    demand(all(len(e) < 2 for e, _ in found), 'an edge in place of a face')
    return dict(faces=[e[0] if e else {} for e, _ in found], places=[p for _, p in found])


def _located(rows, s, name):
    """A face by its name: the feature, and its start, its end or the ends of a side in the sketch (H-190).

    A face that several became holds all their names. The others stand in `also`.
    """
    from tools import names190
    label = bytes.fromhex(rows.field(s, '_Label')['value']['hex'])
    try:
        tree = names190.parse(label, rows.link(s, '_SpecList'))
    except names190.Refused as exc:
        raise Refused(f'the face {label.decode("latin1")} is not understood') from exc
    found, why, lost = [], 'no name', False
    todo = [tree]
    while todo:
        t = todo.pop(0)
        if t[0] == 'S':
            todo = list(t[3:])+todo
            continue
        try:
            made = _made(rows, t, name)
            found += [{k: v for k, v in made.items() if k != 'also'}, *made.get('also', ())]
        except Refused as exc:
            why, lost = exc, True
    demand(found, why)
    # `more`: it has names besides, of a copy say, that are not known here. So a face with more names is meant.
    return dict(found[0], **({'also': found[1:]} if len(found) > 1 else {}), **({'more': True} if lost else {}))


def _of(rows, tree, name):
    """One face by its tree, or the first of several it became that has a name here."""
    if tree[0] != 'S':
        return _made(rows, tree, name)
    why = 'no name'
    for t in tree[3:]:
        try:
            return _of(rows, t, name)
        except Refused as exc:
            why = exc
    raise Refused(why)


def _bore(rows, hole, kind, v):
    """The part of a hole that a line of its section makes. The section runs along the axis, at right angles stands the radius."""
    demand(kind == '2DLine', 'a face of a hole that is not read')
    (x, r), (z, q) = ([v[0]+t*v[2], v[1]+t*v[3]] for t in v[4:6])
    x, z, r, q = map(abs, (x, z, r, q))
    if abs(r-q) < 1e-6:
        return 'wall' if abs(r-_size(rows, hole, ('Diameter',))/2) < 1e-6 else 'head'
    if min(r, q) < 1e-6:
        return 'bottom'
    return 'seat' if abs(x-z) < 1e-6 else 'sink'


def _copied(rows, s):
    """(pattern or mirror, place) where this feature is a copy in its list. The n-th copy of one original stands at place n (H-196)."""
    link = rows.rows[s]['link'] if s in rows.rows else {}
    tool, of = link.get('owner'), link.get('model')
    if of is None or tool not in rows.rows or rows.kind(tool) != 'GenerativeTool':
        return None
    same = [q for q in rows.link(tool, '_FtrList') or [] if q in rows.rows and rows.rows[q]['link'].get('model') == of]
    return (rows.rows[tool]['link'].get('owner'), same.index(s)+1) if s in same else None


def _made(rows, tree, name):
    """One face that one feature made. A CloseSurface takes its faces over from the surface with their names, the same records
    in CGMGeom (H-260), so a name that leads to no feature of a body can be one of them."""
    try:
        return _own(rows, tree, name)
    except Refused:
        for s in rows.rows if hasattr(rows, 'places') else ():
            if rows.kind(s) == 'CloseSurface':
                try:
                    one, *more = [dict(feature=name(s), face='stored', tag=t, row=s) for t in rows.places.imported(s, tree, True)]
                    return dict(one, **({'also': more} if more else {}))
                except Refused:
                    pass
            elif rows.kind(s) == 'Split' and tree[:3] == ('E', rows.link(s, 'ResultOUT'), None) and len(tree) < 5:
                # What a Split leaves of the surface it works with: the result of the Split and the name of the face in the surface.
                home = rows.link(s, 'SplitPlane')
                try:
                    one, *more = [dict(feature=name(s), face='stored', tag=t, of=home) for t in rows.places.within(home, *tree[3:])]
                    return dict(one, **({'also': more} if more else {}))
                except Refused:
                    pass
        raise


def _own(rows, tree, name):
    _, maker, key, *inside = tree
    what = rows.kind(maker) if maker in rows.rows else 'row that is gone'
    if what == 'Solid' and rows.kind(rows.rows[maker]['link']['owner']) in ('MechanicalTool', 'HybridBody'):
        # A solid without a feature numbers its faces. Only the stored solid says which face has which number.
        demand(hasattr(rows, 'places'), 'a face of an imported solid')
        return dict(feature=name(maker), face='stored', tag=rows.places.imported(maker, tree), row=maker)
    copy = _copied(rows, maker)
    if copy:
        made = lambda q: rows.rows[q]['link'].get('model', q) if q in rows.rows else q
        return dict(_made(rows, ('E', made(maker), key, *(('E', made(t[1]), *t[2:]) if t[0] == 'E' else t for t in inside)), name), copy=[name(copy[0]), copy[1]])
    if key in ('1', '2') and not inside:
        return dict(feature=name(maker), face={'2': 'end', '1': 'start'}[key])
    if what in ('MultiPad', 'MultiPocket') and key in ('1', '2') and inside:
        # The end of one outline of several, or of those whose ends became one. The name holds the `Result` of the domain.
        demand(all(t[0] == 'E' and t[2:] == ('0',) and rows.kind(rows.rows[t[1]]['link'].get('owner')) == 'ExtrusionDomain' for t in inside), f'a face of a {what} that no outline or limit made')
        ends = [dict(feature=name(maker), face={'2': 'end', '1': 'start'}[key], domain=rows.rows[t[1]]['link']['owner']) for t in inside]
        return dict(ends[0], **({'also': ends[1:]} if ends[1:] else {}))
    if what == 'Mirror' and not key and len(inside) == 1:
        # The image of a face, where a whole body is mirrored.
        # `copy` begins with the last mirror or pattern: [it, place, the one before, place, ...].
        face = _of(rows, inside[0], name)
        return dict(face, copy=[name(maker), 1, *face.get('copy', ())])
    if not key and len(inside) == 2 and what == 'Solid':
        # The new face of a fillet or chamfer between two others (H-190).
        home = next((f for f in rows.rows if rows.kind(f) in ('EdgeFillet', 'Chamfer') and rows.link(f, 'ResultOUT') == maker), None)
        demand(home, 'a new face of a feature that is not read')
        return dict(feature=name(home), between=[_of(rows, t, name) for t in inside])
    demand(key == '0' and len(inside) == 1 and inside[0][0] == 'E' and inside[0][2] and not inside[0][3:], f'a face of a {what} that no outline or limit made')
    _, sketch, number = inside[0]
    held = list(rows.link(sketch, '_FtrList') or [])
    # What was taken from the solid stands in sets of its own (H-197).
    held += [k for e in held if e in rows.rows and rows.kind(e).endswith(('GeometrySet', 'GeomSet')) for k in rows.link(e, '_FtrList') or []]
    for e in held:
        report = rows.field(e, 'ReportName') if e in rows.rows else None
        if not (report and report.get('value') and report['value'][-1] == int(number)):
            continue
        kind, v = rows.kind(e), (rows.field(e, 'DataBloc') or {}).get('value')
        if 'mported' in kind:
            kind = {2: '2DLine', 20: '2DCircle', 21: '2DEllipse'}.get((rows.field(e, 'DataType') or {}).get('value'))
        if kind == '2DSplineCurve':
            points = [(rows.field(k, 'DataBloc') or {}).get('value') for k in rows.link(e, '_FtrList') or [] if rows.kind(k) == '2DCstPoint']
            demand(len(points) > 1 and points[0] and points[-1], 'the side of a spline without points')
            return dict(feature=name(maker), face='side', at=[list(points[0]), list(points[-1])])
        demand(kind in ('2DLine', '2DCircle', '2DEllipse'), 'the side of a curve that is not read')
        demand(v, 'the side of a sketch element without numbers of its own')
        if what == 'Hole':
            return dict(feature=name(maker), face=_bore(rows, maker, kind, v))
        middle = (v[4]+v[5])/2                      # `via`, which tells an arc from the line between its ends
        if kind == '2DLine':
            return dict(feature=name(maker), face='side', at=[[v[0]+t*v[2], v[1]+t*v[3]] for t in v[4:6]], via=[v[0]+middle*v[2], v[1]+middle*v[3]])
        from math import cos, pi, sin
        if kind == '2DEllipse':
            from tools import sketch197
            there = lambda t: list(sketch197.place('ellipse', v, t))
            return dict(feature=name(maker), face='side', **({'ellipse': list(v[:2])} if sketch197.whole(v) else {'at': [*map(there, v[5:7])], 'via': there((v[5]+v[6])/2+pi*(v[6] < v[5]))}))
        if abs(abs(v[5]-v[4])-2*pi) < 1e-9:
            return dict(feature=name(maker), face='side', circle=[v[0], v[1], v[3]])
        middle += pi*(v[5] < v[4])                  # the second angle can stand below the first (H-197)
        return dict(feature=name(maker), face='side', at=[[v[0]+v[3]*cos(v[2]+t), v[1]+v[3]*sin(v[2]+t)] for t in v[4:6]], via=[v[0]+v[3]*cos(v[2]+middle), v[1]+v[3]*sin(v[2]+middle)])
    raise Refused('the side of a sketch element that is gone')


if __name__ == '__main__':
    if sys.argv[1:] == ['learn']:
        RECORD.write_text(json.dumps(learn(), separators=(',', ':'))+'\n')
        print(RECORD.relative_to(ROOT), RECORD.stat().st_size, 'bytes')
    else:
        print(__doc__)
