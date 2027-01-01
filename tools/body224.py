"""H-224, bodies: further bodies in a part, and the Add and Remove that take one into the PartBody.

The layout is that of H-196 for a part whose bodies are of the kind MechanicalTool, as in every part written here:
the part owns and lists each body, each body has a chain of its own, ResultOUT of a body leads to its last solid, a
boolean names its body in ToolList alone. An Intersect is known from public parts in an older form only, with
SecondOperand, and is read but not written.

In a plan {kind: body} starts a further body and the operations after it belong to it. {kind: add, body: NAME} takes
that body and leads back to the PartBody. Nothing here ran in CATIA.
"""
from catre.studio import demand

KINDS = {'body': 'MechanicalTool', 'add': 'Add', 'remove': 'Remove', 'intersect': 'Intersect'}
BOXES = ('MechanicalTool', 'HybridBody')
BOOLEANS = ('Add', 'Remove', 'Intersect', 'Assemble', 'Trim')
# R21 rows of a boolean in its newer form (H-194, H-188): field, type, marker, tag, state, what it holds.
FIELDS = [
    ['_FtrList', 0x1a, 0xe0, '', 'link E8', 'the rows it owns'], ['FromExternalSpecification', 0x1a, 0xc4, '', 'empty E9 04', 'unset'],
    ['_AlgorithmConfiguration', 0x0a, 0xe0, '', 'value E8', 'octets'], ['NewActivity', 0x08, 0xc4, '', 'value E8', '1'],
    ['Activity', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['Context', 0x1c, 0xc0, '', 'value E8', '0'],
    ['SecondOperand', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['ResultOUT', 0x17, 0xc8, '', 'link E8', '@.ResultOUT'],
    ['FirstOperand', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['ResultIN', 0x17, 0xc4, '', 'link E8', '<solid feature>!ResultOUT'],
    ['ToolList', 0x17, 0xe4, 'ToolList', 'link E8', '<MechanicalTool>'], ['FeatureKeep', 0x1c, 0xc0, '', 'value E8', '4']]
HEAD = '4e29422759f4cb1b4fbe76af2c10df908404000000e6d657ee0666d5119f1900d0b75123110a0000000b26e6dd5de5d311a7870004ac5bfa4cea0f0000'
OCTETS = {'Add': HEAD+'dfb9a87fc390544387c992d28e1a4e5802000000', 'Remove': HEAD+'a33a6f0b504fe642bd9ace655c2088ad02000000'}
TYPES = {'Add': '110309dc6411000000e935dc497800000001070000000500092f000000000c00000000000000000000043651544b',
         'Remove': '110309dc6411000000e935dc4978000000010700000005000930000000000c00000000000000000000043651544b'}


# ---------------------------------------------------------------- the plan

def split(ops):
    """(name of the body the next operation belongs to, {name of a body: its operations}). The PartBody is ''."""
    at, held = '', {'': []}
    for op in ops:
        if op['kind'] == 'plane':                       # it belongs to the part
            continue
        if op['kind'] == 'body':
            at = op['name']
            held[at] = []
            continue
        at = '' if op['kind'] in KINDS else at
        held[at].append(op)
    return at, held


def canonical(ops):
    """One order for one design, without its planes: each body stands right before what takes it, those nobody takes stand at the end."""
    held = split(ops)[1]
    heads = {op['name']: op for op in ops if op['kind'] == 'body'}
    if not heads:
        return held['']
    taken, out = set(), []
    for op in held['']:
        if op['kind'] in KINDS and op['body'] in heads and op['body'] not in taken:
            taken.add(op['body'])
            out += [heads[op['body']], *held[op['body']]]
        out.append(op)
    return out+[q for name in heads if name not in taken for q in (heads[name], *held[name])]


def step(op, name, out, called):
    """A body or a boolean of a plan in its plain form."""
    at, held = split(out)
    demand(not at or held[at], f'{at}: the body is empty')
    more = set(op)-{'kind', 'name', 'body'} if op['kind'] != 'body' else set(op)-{'kind', 'name'}
    demand(not more, f'{name}: {", ".join(sorted(map(str, more)))} cannot be written for a {op["kind"]}')
    if op['kind'] == 'body':
        return dict(kind='body', name=name)
    demand(op['kind'] != 'intersect', f'{name}: public parts show an Intersect only in an older form of boolean than the one written here')
    given = str(op.get('body'))
    demand(given not in called or called[given], f'{name}: more than one feature is called {given}')
    body = called.get(given)
    demand(body and body['kind'] == 'body', f'{name}: {given} is no further body')
    demand(not any(o.get('body') == body['name'] for o in held['']), f'{name}: {given} was taken before')
    return dict(kind=op['kind'], name=name, body=body['name'])


def reach(op, name, out, called):
    """The operations a feature can work on: those of its body, and of the bodies that were added to it before."""
    at, held = split(out)
    if len(held) == 1 or op['kind'] in (*KINDS, 'plane'):
        return out
    demand(held[at] or op['kind'] in ('pad', 'shaft'), f'{name}: the first operation of a body has to be a pad or a shaft')
    how = {o['body']: o['kind'] for o in held[at] if o['kind'] in KINDS}
    near = {id(o) for b in (at, *(b for b, k in how.items() if k == 'add')) for o in held[b]}
    gone = {id(o) for b, k in how.items() if k != 'add' for o in held[b]}
    for ref in _refs(op):
        made = called.get(str(ref.get('feature')))
        demand(made is None or id(made) not in gone, f'{name}: {ref.get("feature")} is in a body that was taken away, and how its faces are named there is not known')
        demand(made is None or made['kind'] not in ('pad', 'pocket') or id(made) in near, f'{name}: {ref.get("feature")} stands in another body')
    return [o for o in out if id(o) in near] if held[at] else []


def _refs(op):
    todo = [op.get(k) for k in ('edges', 'faces', 'face', 'limit', 'on')]
    while todo:
        x = todo.pop()
        if isinstance(x, (list, tuple)):
            todo += x
        elif isinstance(x, dict):
            yield x


def finished(out):
    at, held = split(out)
    demand(not at or held[at], f'{at}: the body is empty')


# ---------------------------------------------------------------- writing, with the rows of tools.native212

def begin(raw, name):
    """An empty further body: owned and listed by the part, behind what stands there. What it will hold gets later numbers."""
    from tools import native212
    rows = native212.Rows(raw)
    demand(rows.kind(rows.body) == 'MechanicalTool', 'the bodies of this part are of another kind')
    s = rows.add('MechanicalTool', 2)
    rows.put(s, '_FtrList', native212.LIST, 0xe4, '', 'empty E8', None)
    rows.put(s, 'ResultOUT', native212.LINK, 0xc8, '', 'empty E9 04', None)
    rows.put(s, 'MMAlias', 18, 0xc0, '', 'value E8', name)
    _list(rows, 2, rows.link(2, '_FtrList')+[s])
    return rows.raw()


def _list(rows, s, serials):
    f = rows.field(s, '_FtrList')
    f.pop('mode', None)
    f['seen'] = max(map(rows.ident, serials))
    links = [l for l in rows.rows[s]['link']['links'] if l[0] != '_FtrList']
    at = next((i for i, l in enumerate(rows.rows[s]['link']['links']) if l[0] == '_FtrList'), 0)
    links.insert(at, ['_FtrList', dict(place=0, entries=[dict(to=k, seen=rows.ident(k)) for k in serials])])
    rows.rows[s]['link']['links'] = links


def divide(rows, ops):
    """Every feature goes to its body, with the sketches the body holds for it. Each body gets its own chain."""
    main, held = rows.body, split(ops)[1]
    rows.main = main
    if len(held) == 1:
        return
    there = {next((f.get('value') for f in rows.rows[s]['fields'] if f['name'] == 'MMAlias'), None): s for s in rows.features()}
    sketches = [s for s in rows.link(main, '_FtrList') if rows.kind(s) == 'PRTSketch']
    for name, mine in held.items():
        features = [there[o['name']] for o in mine if o['name'] in there]
        rows.body = rows.find(name) if name else main
        own = [k for s in features for k in _sketches(rows, s) if k in sketches]
        for s in features+[k for k in own if rows.rows[k]['link']['owner'] == main]:
            rows.rows[s]['link']['owner'] = rows.body
        _list(rows, rows.body, list(dict.fromkeys(own+features)))
        rows.order(features)
    rows.body = main


def _sketches(rows, s):
    place = rows.link(s, 'Sketch') if rows.field(s, 'Sketch') else None
    return [k for k in [*rows.uses(s), place] if isinstance(k, int)]


def turn(rows, op, before):
    """The plan goes on in another body. before: the last feature so far. Returns the one the next stands behind."""
    from tools import native212
    if rows.body == rows.main:
        rows.after = before
    if op['kind'] == 'body':
        rows.body = rows.find(op['name'])
        return None
    rows.body = rows.main
    kind, known = KINDS[op['kind']], native212.data()
    known['types'].setdefault(kind, TYPES[kind])
    row = dict(kind=kind, role=kind, flag=8, position=True, fields=FIELDS)
    known['kinds'].setdefault(kind, dict(rows={'the feature': row, '.ResultOUT': known['kinds']['Mirror']['rows']['.ResultOUT']}, order=['the feature', '.ResultOUT'], listed=['.ResultOUT'], octets=OCTETS[kind]))
    features = rows.features()
    at = rows.make(kind, op['name'], {('the feature', 'ToolList'): [('to', rows.find(op['body']))], ('the feature', 'ResultIN'): None}, {}, [])
    features.insert(features.index(rows.after)+1, at['the feature'])
    rows.order(features)
    return at['the feature']


def close(rows, last):
    """The part works on the feature written last. Returns the lowest serial of what was written."""
    rows.body = rows.main
    for l in rows.rows[2]['link']['links']:
        if l[0] == 'CurrentFeature':
            l[1] = last
    boxes = [s for s in rows.rows if rows.kind(s) == 'MechanicalTool']
    return min([s for b in boxes for s in rows.link(b, '_FtrList') or []]+[s for s in rows.rows if rows.kind(s) == 'PRTSketch'])


# ---------------------------------------------------------------- reading

def layout(doc, main):
    """What stands in the bodies of a part, in the order of a plan: (serials, {serial: body or boolean}, bodies, notes).

    Reads all three forms of H-196: a boolean in a MechanicalTool or a HybridBody names its body in ToolList, an older
    one names the result of the body in SecondOperand.
    """
    kind = lambda s: doc.objects[s]['kind']
    link = lambda s, name: doc.links[s]['links'].get(name)
    notes, marks, names = [], {}, {}
    listed = lambda s: [x for x in doc.serials(link(s, '_FtrList') or []) if x in doc.objects]
    bodies = [s for s in doc.objects if kind(s) in BOXES]
    used = {doc.alias(s) for s in doc.objects}
    for s in bodies:
        if s != main:
            name = doc.alias(s)
            if not name or name in names.values():
                name = next(f'Body.{k}' for k in range(2, len(used)+4) if f'Body.{k}' not in used)
            used.add(name)
            names[s] = name
    held = {}
    for b in bodies:
        held[b] = []
        for s in listed(b):
            if kind(s) == 'Solid':
                # It names no solid before it, so what stood there before would be lost or stand beside it: nothing says which.
                if held[b]:
                    notes.append(f'{doc.called(s)}: a solid without features that stands behind others, which is not read')
                else:
                    held[b].append(s)
            elif kind(s) not in BOXES and link(s, 'ResultOUT') is not None:
                held[b].append(s)
    taken, out = set(), []
    flag = lambda s, name: next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == name), None)
    def boolean(s, host):
        """The body a boolean takes, or why it is not read."""
        name = doc.called(s)
        found = doc.serials(link(s, 'ToolList') or [])+doc.serials(link(s, 'SecondOperand') or [])
        off = link(s, 'Activity')
        if flag(s, 'NewActivity') == 0 or isinstance(off, int) and doc.objects[off].get('value'):
            return f'{name}: switched off in the part, left out'
        if host != main:
            return f'{name}: it works inside a further body, which a plan does not hold'
        if kind(s) not in ('Add', 'Remove', 'Intersect'):
            return f'{name}: {kind(s)} is not read yet'
        if len(found) != 1 or found[0] not in held or found[0] == main or found[0] in taken:
            return f'{name}: it does not name one further body that is still free'
        if not held[found[0]]:
            return f'{name}: its body holds nothing that is read'
        return found[0]
    def walk(b):
        for s in held[b]:
            if kind(s) not in BOOLEANS:
                out.append(s)
                continue
            body = boolean(s, b)
            if isinstance(body, str):
                notes.append(body)
                continue
            taken.add(body)
            start(body)
            marks[s] = dict(kind=kind(s).lower(), name=doc.called(s), body=names[body])
            out.append(s)
    def start(b):
        marks[b] = dict(kind='body', name=names[b])
        out.append(b)
        walk(b)
    if main in held:
        walk(main)
    for b in bodies:
        if b != main and b not in taken and held[b]:
            start(b)
    return out, marks, [b for b in bodies if held[b]], notes


def tidy(ops):
    """Bodies of which no feature was read are left out, with what takes them: (operations, notes)."""
    held = split(ops)[1]
    empty = {b for b, mine in held.items() if b and not mine}
    return [o for o in ops if not (o['kind'] == 'body' and o['name'] in empty or o.get('body') in empty)], [f'{b}: none of its features is read' for b in empty]
