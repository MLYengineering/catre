"""H-224, bodies: further bodies in a part, and the Add and Remove that take one into the PartBody.

The layout is that of H-196 for a part whose bodies are of the kind MechanicalTool, as in every part written here:
the part owns and lists each body, each body has a chain of its own, ResultOUT of a body leads to its last solid, a
boolean names its body in ToolList alone. An Intersect has an older form in every public part: SecondOperand leads to the
result of the body, ToolList stays empty, and it owns a row Activity. It is written that way.

In a plan {kind: body} starts a further body and the operations after it belong to it. {kind: add, body: NAME} takes
that body and leads back to the PartBody, or to the body it names in `into`. In public parts of R20 and later such a
boolean has the rows of any other, and only its owner is the further body (25 of 25 designs).

Read only, too: features that are switched off (`off`), and what moves the solid of a body as a whole: translate,
rotate, symmetry and scaling. Nothing here ran in CATIA.
"""
from catre.studio import demand
from tools import loft261

KINDS = {'body': 'MechanicalTool', 'add': 'Add', 'remove': 'Remove', 'intersect': 'Intersect'}
BOXES = ('MechanicalTool', 'HybridBody')
BOOLEANS = ('Add', 'Remove', 'Intersect', 'Assemble', 'Trim')
# Surface operations that change the solid of a body. They have no ResultOUT: the next feature names them themselves.
MOVES = ('GSMTranslate', 'GSMRotate', 'GSMSymmetry', 'GSMScaling', 'GSMAffinity', 'GSMAxisToAxis')
MOVED = ('translate', 'rotate', 'symmetry', 'scaling')
DRAWN = ('PRTSketch', 'Sketch')
LOOKS = ('GSMIntersect', 'GSMProject', 'GSMExtract', 'GSMMultiExtract', 'GSMBoundary', 'GSMExtremum')      # they take a curve or a point from a solid
APART = ('Pad', 'Pocket', 'Shaft', 'Rib', 'Loft', 'ThickSurface', 'CloseSurface', 'MultiPad')       # what makes a solid without one before it
PLACES = ('GSMPlane', 'GSMPoint', 'GSMLine', 'GSMAxis', 'GSMCircle', 'GSMCurve', 'GSMSpline', 'GSMTool', 'AxisSystem')      # how kinds begin that give a place or a curve, or hold such
CUTS = ('pocket', 'hole', 'groove', 'slot', 'split', 'remove', 'intersect')
# R21 rows of a boolean in its newer form (H-194, H-188): field, type, marker, tag, state, what it holds.
FIELDS = [
    ['_FtrList', 0x1a, 0xe0, '', 'link E8', 'the rows it owns'], ['FromExternalSpecification', 0x1a, 0xc4, '', 'empty E9 04', 'unset'],
    ['_AlgorithmConfiguration', 0x0a, 0xe0, '', 'value E8', 'octets'], ['NewActivity', 0x08, 0xc4, '', 'value E8', '1'],
    ['Activity', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['Context', 0x1c, 0xc0, '', 'value E8', '0'],
    ['SecondOperand', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['ResultOUT', 0x17, 0xc8, '', 'link E8', '@.ResultOUT'],
    ['FirstOperand', 0x17, 0xc4, '', 'empty E9 04', 'unset'], ['ResultIN', 0x17, 0xc4, '', 'link E8', '<solid feature>!ResultOUT'],
    ['ToolList', 0x17, 0xe4, 'ToolList', 'link E8', '<MechanicalTool>'], ['FeatureKeep', 0x1c, 0xc0, '', 'value E8', '4']]
# An Intersect of R21, the same in 11 of 11 public designs of 4 producers. ResultIN and SecondOperand hold a body or feature and its result.
OLDER = [
    ['_FtrList', 0x1a, 0xe0, '', 'link E8', 'the rows it owns'], ['ResultOUT', 0x17, 0xc8, '', 'link E8', '@.ResultOUT'],
    ['FromExternalSpecification', 0x1a, 0xc4, '', 'empty E9 04', 'unset'], ['NewActivity', 0x08, 0xc4, '', 'empty E9 04', 'unset'],
    ['Activity', 0x17, 0xc4, '', 'link E8', '@.Activity'], ['FirstOperand', 0x17, 0xc4, '', 'empty E9 04', 'unset'],
    ['ResultIN', 0x17, 0xc4, '', 'link E8', '<solid feature>!ResultOUT'], ['SecondOperand', 0x17, 0xc4, '', 'link E8', '<MechanicalTool>!ResultOUT'],
    ['ToolList', 0x17, 0xe4, 'ToolList', 'empty E9 04', 'unset']]
HEAD = '4e29422759f4cb1b4fbe76af2c10df908404000000e6d657ee0666d5119f1900d0b75123110a0000000b26e6dd5de5d311a7870004ac5bfa4cea0f0000'
OCTETS = {'Add': HEAD+'dfb9a87fc390544387c992d28e1a4e5802000000', 'Remove': HEAD+'a33a6f0b504fe642bd9ace655c2088ad02000000',
          'Assemble': HEAD+'a4e6e44837b87f42bac96156e032eb4902000000'}
TYPES = {'Add': '110309dc6411000000e935dc497800000001070000000500092f000000000c00000000000000000000043651544b',
         'Remove': '110309dc6411000000e935dc4978000000010700000005000930000000000c00000000000000000000043651544b',
         'Assemble': '110309dc6411000000e935dc4978000000010700000005000932000000000c00000000000000000000043651544b',
         'Intersect': '110309dc6411000000e935dc4978000000010700000005000931000000000c00000000000000000000043651544b'}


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
        at = op.get('into', '') if op['kind'] in KINDS else at
        held[at].append(op)
    return at, held


def canonical(ops):
    """One order for one design, without its planes: each body stands right before what takes it, those nobody takes stand at the end."""
    held = split(ops)[1]
    heads = {op['name']: op for op in ops if op['kind'] == 'body'}
    if not heads:
        return held['']
    taken = set()

    def whole(name):
        out = []
        for op in held[name]:
            if op['kind'] in KINDS and op['body'] in heads and op['body'] not in taken:
                taken.add(op['body'])
                out += [heads[op['body']], *whole(op['body'])]
            out.append(op)
        return out
    out, inner = whole(''), {op['body'] for mine in held.values() for op in mine if op['kind'] in KINDS}
    for name in sorted(heads, key=lambda b: b in inner):    # a body that another one takes comes with that one
        if name not in taken:
            taken.add(name)
            out += [heads[name], *whole(name)]
    return out


def step(op, name, out, called):
    """A body or a boolean of a plan in its plain form."""
    at, held = split(out)
    demand(not at or held[at], f'{at}: the body is empty')
    demand(op['kind'] in ('body', 'add') or op.get('into') or held[''], f'{name}: there is nothing in the PartBody yet to work on')
    more = set(op)-{'kind', 'name', 'body', 'into'} if op['kind'] != 'body' else set(op)-{'kind', 'name'}
    demand(not more, f'{name}: {", ".join(sorted(map(str, more)))} cannot be written for a {op["kind"]}')
    if op['kind'] == 'body':
        return dict(kind='body', name=name)
    given = str(op.get('body'))
    demand(given not in called or called[given], f'{name}: more than one feature is called {given}')
    body = called.get(given)
    demand(body and body['kind'] == 'body', f'{name}: {given} is no further body')
    demand(not any(o.get('body') == body['name'] for mine in held.values() for o in mine), f'{name}: {given} was taken before')
    if not op.get('into'):
        return dict(kind=op['kind'], name=name, body=body['name'])
    host = called.get(str(op['into']))
    demand(host and host['kind'] == 'body' and host is not body, f'{name}: {op["into"]} is no further body')
    demand(held[host['name']], f'{name}: {op["into"]} holds nothing yet')
    demand(not any(o.get('body') == host['name'] for mine in held.values() for o in mine), f'{name}: {op["into"]} was taken before')
    return dict(kind=op['kind'], name=name, body=body['name'], into=host['name'])


def reach(op, name, out, called):
    """The operations a feature can work on: those of its body, and of the bodies that were added to it before."""
    at, held = split(out)
    if len(held) == 1 or op['kind'] in (*KINDS, 'plane'):
        return out
    demand(held[at] or op['kind'] in ('pad', 'shaft', 'rib', 'solid'), f'{name}: the first operation of a body has to be a pad, a shaft, a rib or an imported solid')
    near, gone = set(), set()

    def look(b, into):
        for o in held[b]:
            into.add(id(o))
            if o['kind'] in KINDS:
                look(o['body'], into if o['kind'] == 'add' else gone)
    look(at, near)
    for ref in _refs(op):
        made = called.get(str(ref.get('feature')))
        demand(made is None or id(made) not in gone, f'{name}: {ref.get("feature")} is in a body that was taken away, and how its faces are named there is not known')
        demand(made is None or made['kind'] not in ('pad', 'pocket', 'solid') or id(made) in near, f'{name}: {ref.get("feature")} stands in another body')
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
    if not serials:                                         # an empty body, as 20 public parts have for their PartBody
        from tools import native212
        rows.put(s, '_FtrList', native212.LIST, 0xe4, '', 'empty E8', None)
        return
    f = rows.field(s, '_FtrList')
    f.pop('mode', None)
    f['seen'] = max(map(rows.ident, serials))
    links = [l for l in rows.rows[s]['link']['links'] if l[0] != '_FtrList']
    at = next((i for i, l in enumerate(rows.rows[s]['link']['links']) if l[0] == '_FtrList'), 0)
    links.insert(at, ['_FtrList', dict(place=0, entries=[dict(to=k, seen=rows.ident(k)) for k in serials])])
    rows.rows[s]['link']['links'] = links


def divide(rows, ops):
    """Every feature goes to its body, with the sketches the body holds for it. Each body gets its own chain."""
    from tools import curve224
    main, held = rows.body, split(ops)[1]
    rows.main = main
    if len(held) == 1:
        return
    there = {next((f.get('value') for f in rows.rows[s]['fields'] if f['name'] == 'MMAlias'), None): s for s in rows.features()}
    sketches = [s for s in rows.link(main, '_FtrList') if rows.kind(s) == 'PRTSketch']
    for name, mine in held.items():
        # A Pad that only lends an outline or a path stands beside the operation it lends it to, until that takes it.
        lent = lambda o: [n for n in there if n and (n.startswith(o['name']+curve224.WITHIN) and n[len(o['name']+curve224.WITHIN):].isdigit() or n == o['name']+curve224.PATH)]
        features = [there[n] for o in mine for n in [o['name'], *lent(o)] if n in there]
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
    rows.after = {**getattr(rows, 'after', {}), rows.body: before}      # of each body its last feature
    if op['kind'] == 'body':
        rows.body = rows.find(op['name'])
        return None
    rows.body = rows.find(op['into']) if op.get('into') else rows.main
    # What a body starts with has nothing in front of it. That is an Assemble in all public parts where the body is of this kind
    # (5 designs of R21 and R28, `ResultIN` unset).
    begins = rows.after.get(rows.body) is None
    kind, known = 'Assemble' if begins else KINDS[op['kind']], native212.data()
    known['types'].setdefault(kind, TYPES[kind])
    older, tool = kind == 'Intersect', rows.find(op['body'])
    row = dict(kind=kind, role=kind, flag=8, position=True, fields=OLDER if older else FIELDS)
    made = {'the feature': row, '.ResultOUT': known['kinds']['Mirror']['rows']['.ResultOUT'], **({'.Activity': dict(kind='Boolean', role='Activity', flag=0, position=False, fields=[])} if older else {})}
    known['kinds'].setdefault(kind, dict(rows=made, order=list(made), listed=[p for p in made if p != 'the feature'], octets=OCTETS.get(kind)))
    features = rows.features()
    takes = {('the feature', 'SecondOperand'): ('to', tool, 'ResultOUT')} if older else {('the feature', 'ToolList'): [('to', tool)]}
    at = rows.make(kind, op['name'], {**takes, ('the feature', 'ResultIN'): None}, {'.Activity': 0} if older else {}, [])
    if older:
        switch = rows.rows[at['.Activity']]
        switch.update(ident=rows.number(), changed=rows.now)
        switch['parameter'].update(flag=3, number=1)
    features.insert(0 if begins else features.index(rows.after[rows.body])+1, at['the feature'])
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

def off(doc, s):
    """True where a feature is switched off and passes the solid before it through (H-193), else False. 'off?' and 'on?' where
    its rows do not say for sure."""
    if doc.objects[s]['kind'] == 'Solid':
        return False                                # no feature, nothing to switch
    if loft261.is_one(doc, s):
        return loft261.off(doc, s)
    given = [f['value'] for f in doc.objects[s]['fields'] if f['name'] == 'NewActivity']
    flag = given[0] if given else None
    out = _first(doc, s, 'ResultOUT')
    if flag == 0:
        return True
    if out in doc.objects and doc.owner[out] != s:  # the result of its input: nothing is done. Any other is not known
        of, came, seen = lambda q: doc.owner[q] if q in doc.objects and doc.objects[q]['kind'] == 'Solid' else q, _first(doc, s, 'ResultIN'), set()
        while came in doc.objects and came not in seen:
            seen.add(came)
            if of(came) == of(out):
                return True
            came = _first(doc, of(came), 'ResultOUT') if of(came) in doc.objects else None
        return 'off?'
    # Where NewActivity is there but unset, a row of its own decides: 1 is off, 0 and 2 are on (24 features). 120 of 120
    # features with a 1 hold _MechModInactiveResultOUT, and none of 56 such pads is in the mesh CATIA stored. The values 1
    # and 2 are known from one producer.
    if flag is not None:
        return False
    row = doc.links[s]['links'].get('Activity')
    if not isinstance(row, int) or row not in doc.objects:
        return 'on?' if given else False
    from catre import studio
    value = doc.objects[row].get('value')
    return {0: False, 1: True, 2: False}.get(studio._length(doc, row) if value is None else value, 'on?')


def idle(op, sure):
    """The operation of a feature that is off, or that may be: then the stored solid decides."""
    if sure is True:
        return dict({k: v for k, v in op.items() if k != 'either'}, off=True)
    on, no = op.get('either', [{}]), [dict(off=True)]
    return dict(op, either=no+on if sure == 'off?' else on+no)


def sure(op):
    """The operation is there and is done: nothing leaves open whether it is on."""
    return not any('off' in way for way in (op, *op.get('either', ())))


def shifts(op):
    """The operation moves the solid of its body, or may."""
    return op['kind'] in MOVED and not op.get('off')


def behind(op, bound=False):
    """An operation behind one that moved the solid. Where it depends on a face, an edge or an earlier feature, those
    were moved too, and no record shows how CATIA takes them then. The stored solid has to confirm it. `bound`: a hole that ends at a face."""
    safe = op['kind'] in (*MOVED, 'pad', 'pocket', 'hole', 'fillet', 'chamfer', 'shell', 'thread', 'rib', 'slot') and not op.get('upto') and not bound
    return op if safe or 'either' in op else dict(op, either=[{}])


def _first(doc, s, name):
    return next(iter(doc.serials(doc.links[s]['links'].get(name) or [])), None)


def _makes(doc, s):
    """A row that gives the body a solid of its own."""
    kind = doc.objects[s]['kind']
    if kind in (*BOXES, *DRAWN):
        return False
    return loft261.is_one(doc, s) or doc.links[s]['links'].get('ResultOUT') is not None or not kind.startswith('GSM') and any(doc.objects[k]['kind'] == 'Solid' for k in doc.kids.get(s, ()))


def layout(doc, main):
    """What stands in the bodies of a part, in the order of a plan: (serials, {serial: body or boolean}, bodies, notes, last).

    Reads all three forms of H-196: a boolean in a MechanicalTool or a HybridBody names its body in ToolList, an older
    one names the result of the body in SecondOperand. Each feature has to take the solid of the one before it, and each
    row counts once. `last` is the feature the work object stands at, where more of the PartBody follows.
    """
    kind = lambda s: doc.objects[s]['kind']
    link = lambda s, name: doc.links[s]['links'].get(name)
    notes, marks, names = [], {}, {}
    listed = lambda s: list(dict.fromkeys(x for x in doc.serials(link(s, '_FtrList') or []) if x in doc.objects))
    bodies = [s for s in doc.objects if kind(s) in BOXES]
    used = {doc.alias(s) for s in doc.objects}
    for s in bodies:
        if s != main:
            name = doc.alias(s)
            if not name or name in names.values():
                name = next(f'Body.{k}' for k in range(2, len(used)+4) if f'Body.{k}' not in used)
            used.add(name)
            names[s] = name
    held, heads, seen, last = {}, set(), set(), None
    def chain(b):
        """The features of a body, each on the solid of the one before. What breaks the chain or is not known gets a note."""
        rows, out, before, solid = listed(b), [], None, None
        fed = {_first(doc, s, 'ResultIN') for s in rows} | {loft261.takes(doc, s) for s in rows if loft261.is_one(doc, s)} | {_first(doc, b, 'ResultOUT')}
        for s in reversed(rows):
            if s in fed and kind(s) in MOVES:
                fed.add(_first(doc, s, 'ToTransfor'))
        ends = max((i for i, s in enumerate(rows) if _makes(doc, s)), default=-1)
        for i, s in enumerate(rows):
            name, k, loft = doc.called(s), kind(s), loft261.is_one(doc, s)
            takes = _first(doc, s, 'ToTransfor') if k in MOVES else None
            # Moving a solid counts where something takes the result up. A body of the kind HybridBody does not say what
            # its solid is, so there what stands at its end can be it.
            free = i > ends and kind(b) == 'HybridBody'
            moves = takes in doc.objects and (s in fed or free) and (kind(takes) in (*BOXES, 'Solid') or _makes(doc, takes) or takes == before)
            tail = free and before is not None and k not in (*LOOKS, *MOVES, *BOXES, *DRAWN) and not k.startswith(PLACES) and (
                doc.objects[s].get('opaque') or {before, solid} & {q for v in doc.links[s]['links'].values() for q in doc.serials(v)})
            if k in (*BOXES, *DRAWN) or not (k == 'Solid' or _makes(doc, s) or moves or s in fed or tail):
                continue
            if s in seen:
                notes.append(f'{name}: it stands in the part twice. The second one is left out')
                continue
            seen.add(s)
            if k == 'Solid':
                # It names no solid before it, so what stood there before would be lost or stand beside it: nothing says which.
                if before is None:
                    heads.add(s)
                    out.append(s)
                else:
                    notes.append(f'{name}: a solid without features that stands behind others, which is not read')
            elif moves and takes not in (before, solid):
                notes.append(f'{name}: it moves another solid than that of the feature before it')
            elif not moves and not loft and link(s, 'ResultOUT') is None:
                notes.append(f'{name}: {k} is not read yet')
            else:
                if loft and loft261.takes(doc, s) not in (before, solid) or not moves and any(f['name'] == 'ResultIN' for f in doc.objects[s]['fields']) and _first(doc, s, 'ResultIN') not in (before, solid):
                    notes.append(f'{name}: it does not take the solid of the feature before it')
                if before is None:
                    heads.add(s)
                out.append(s)
            before, solid = s, s if k == 'Solid' else loft261.gives(doc, s) if loft else _first(doc, s, 'ResultOUT')
        end = _first(doc, b, 'ResultOUT')
        # A solid without features is the one that is shown, whatever the body names. What is stored beside it says whether it is.
        if before is not None and kind(before) != 'Solid' and end is not None and end not in (before, solid):
            notes.append(f'{names.get(b, "PartBody")}: its solid is not that of its last feature')
        return out
    for b in bodies:
        held[b] = chain(b)
        # A set in the body can hold solids of its own, which the part shows beside that of the body (a ThickSurface, H-199).
        for t in listed(b):
            notes += [f'{doc.called(s)}: a {kind(s)} in a set of the body is not read' for s in (doc.below(t) if kind(t) == 'GSMTool' else ())
                      if kind(s) in APART and off(doc, s) is not True and isinstance(_first(doc, s, 'ResultOUT'), int)]
    if main in held:
        # The work object: what stands behind it is in the part, and the part shows the solid up to there (H-196).
        now, rows = _first(doc, doc.part(), 'CurrentFeature'), listed(main)
        if now in rows:
            upto = [s for s in held[main] if s in rows[:rows.index(now)+1]]
            last = upto[-1] if upto and upto[-1] != held[main][-1] else None
    taken, out = set(), []
    def boolean(s, host):
        """The body a boolean takes, or why it is not read."""
        name = doc.called(s)
        found = doc.serials(link(s, 'ToolList') or [])+doc.serials(link(s, 'SecondOperand') or [])
        if kind(s) not in ('Add', 'Remove', 'Intersect', 'Assemble'):
            return f'{name}: {kind(s)} is not read yet'
        if len(found) != 1 or found[0] not in held or found[0] in (main, host) or found[0] in taken:
            return f'{name}: it does not name one further body that is still free'
        if not held[found[0]]:
            return f'{name}: its body holds nothing that is read'
        if s in heads and kind(s) in ('Remove', 'Intersect'):
            return f'{name}: it stands first in its body, where it has nothing to work on'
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
            way = off(doc, s)
            marks[s] = dict(kind='add' if kind(s) == 'Assemble' else kind(s).lower(), name=doc.called(s), body=names[body],
                            **({'into': names[b]} if b != main else {}), **({'assembled': True} if kind(s) == 'Assemble' else {}))
            if way is not False:
                marks[s] = idle(marks[s], way)
            out.append(s)
    def start(b):
        taken.add(b)                                # no body holds itself
        marks[b] = dict(kind='body', name=names[b])
        out.append(b)
        walk(b)
    if main in held:
        walk(main)
    inner = {q for b in bodies for s in held[b] if kind(s) in BOOLEANS for q in doc.serials(link(s, 'ToolList') or [])+doc.serials(link(s, 'SecondOperand') or [])}
    for b in sorted(bodies, key=lambda b: b in inner):       # a body that another one takes comes with that one
        if b != main and b not in taken and held[b]:
            start(b)
    return out, marks, [b for b in bodies if held[b]], notes, last


def _taken(doc, s, seen=()):
    """A body or a feature takes up what this surface operation gives, itself or through a further one."""
    return any(s in (_first(doc, q, n) for n in ('ResultIN', 'ResultOUT', 'SecondOperand')) or doc.objects[q]['kind'] in MOVES and q not in seen
               and _first(doc, q, 'ToTransfor') == s and _taken(doc, q, (*seen, s)) for q in doc.objects)


def moved(doc, s, name):
    """What a surface operation does to the whole solid, which the stored solid confirms: no record shows more than the
    names of its fields. At the end of a HybridBody it can also be a copy that is no part of the body."""
    op = _moved(doc, s, name)
    return [op] if _taken(doc, s) else [dict(op, either=op['either']+[dict(off=True)])]


def _moved(doc, s, name):
    from tools.native212 import Refused
    place, kind = doc.places(), doc.objects[s]['kind']
    there, field = doc.links[s]['links'], lambda n: next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == n), None)
    given = {n for n, v in there.items() if v not in (None, [])}-{'ToTransfor', 'Component', '_FtrList', 'FromExternalSpecification', 'Activity'}
    ask = lambda how, *fields: place._ask(lambda m: getattr(m, how)(place.part, place.part.one(s, *fields)))
    size = lambda n: place._ask(lambda m: place.part.size(s, n))
    def only(*names):
        if given != set(names):
            raise Refused(f'{kind[3:]} in a form that is not read')
    if field('Activity2') == 0:
        raise Refused('whether it is switched on is not known')
    if kind == 'GSMTranslate':
        if 'FirstPoint' in given:
            only('FirstPoint', 'SecondPoint')
            a, b = (ask('point', n) for n in ('FirstPoint', 'SecondPoint'))
            by = [q-p for p, q in zip(a, b)]
        elif 'CoordX' in given:
            only('CoordX', 'CoordY', 'CoordZ')
            by = [size(f'Coord{c}') for c in 'XYZ']
        else:
            only('Direction', 'Distance')
            by = [size('Distance')*x for x in ask('direction', 'Direction')]
        return dict(kind='translate', name=name, by=by, either=[{}, dict(by=[0.0-x for x in by])])
    if kind == 'GSMRotate':
        only('Axis', 'Angle')
        line, angle = ask('axis', 'Axis'), size('Angle')
        return dict(kind='rotate', name=name, line=[list(line.p), list(line.d)], angle=angle, either=[{}, dict(angle=-angle)])
    if kind == 'GSMSymmetry':
        only('Reference')
        at = ask('support_plane', 'Reference')
        return dict(kind='symmetry', name=name, at=[list(at.p), list(at.n)], either=[{}])
    if kind == 'GSMScaling':
        only('Ratio', 'Reference')
        return dict(kind='scaling', name=name, about=list(ask('point', 'Reference')), ratio=size('Ratio'), either=[{}])
    raise Refused(f'{kind[3:]} is not read yet')


def tidy(ops):
    """Bodies of which no feature was read are left out, with what takes them: (operations, notes). Settles each Assemble."""
    notes, found = [], True
    while found:
        found = {b for b, mine in split(ops)[1].items() if b and not mine}
        ops = [o for o in ops if not (o['kind'] == 'body' and o['name'] in found or o.get('body') in found)]
        notes += [f'{b}: none of its features is read' for b in found]
    held, out = split(ops)[1], []
    for op in ops:
        new = {k: v for k, v in op.items() if k != 'assembled'}
        on = [o for o in held.get(op.get('body'), ()) if not o.get('off')]
        if op['kind'] in KINDS and op['kind'] != 'body' and not op.get('off'):
            # What is not done stays as one that is switched off: it leads back to the body it stands in.
            if not on:
                new['off'] = True
                if op['kind'] == 'intersect':       # an Add or Remove of nothing changes nothing
                    notes.append(f'{op["name"]}: everything in its body is switched off')
            elif 'assembled' in op and on[0]['kind'] in CUTS and len(on) == 1:
                new['kind'] = 'remove'              # a body that starts with a cut is its volume, and Assemble takes it away (H-199)
            elif 'assembled' in op and on[0]['kind'] in CUTS:
                notes.append(f'{op["name"]}: its body starts with a cut, and how that is assembled is not known')
                new['off'] = True
            elif 'assembled' in op and any(o['kind'] in CUTS for o in on):
                new.setdefault('either', [{}])      # one reading, which the stored solid has to confirm
        out.append(new)
    return out, notes
