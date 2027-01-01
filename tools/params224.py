"""H-224: the parameters of a user and the formulas that drive dimensions, written after H-246.

    plan['parameters']   [{name, kind, value, formula?}], kind LENGTH, ANGLE, Real or Integer
    op['formulas']       {dimension: formula}, see WHERE for the names of dimensions, and `tie3` for the fourth of its `ties`
    formula              {body, on}: the text with #1_, #2_ ... for the parameters named in `on`

What a part holds for one formula is three rows: the text, the relation, and a switch that is 2 for on. The value it drives names
the relation in `Valby`. All is written as 12,005 public formulas have it that are up to date (H-246), and with the number the
formula gives. A formula that gives another number than the dimension has is left out and counted.

CATIA computes in metres and radians, so a length in a text carries its unit. No CATIA has read a formula made this way.
"""
import re

from tools.native212 import LINK, LIST, demand

FAMILY = '11038086f01c00006ef135daebc0000b71b70700000005000{}000000000c000000000000000000000400000000'
RECORDS = {k: FAMILY.format(n) for k, n in dict(Formula='923', RelationExpFct='926', RelationSet='92b', ParameterSet='9b1', Real='903', Integer='904').items()}
CODES = dict(LENGTH=150, ANGLE=150, Integer=157, Real=136)
# dimension -> path of fields, or the role of the one value row below the feature that has it
LIMITED = dict(to=('EndLimit', 'Length'), **{'from': ('StartLimit', 'Length')}, thin0=('ThickThin1',), thin1=('ThickThin2',))
WHERE = dict(pad=LIMITED, pocket=LIMITED, hole=dict(diameter=('Diameter',), depth=('StartLimit', 'Length'), head0='Diameter', head1='Depth'), fillet=dict(radius='Radius'),
             chamfer=dict(length='Length1'), rectpattern=dict(step=('Step1',), step2=('Step2',), count=('Nb1',), count2=('Nb2',)), plane=dict(offset='Offset'),
             circpattern=dict(step=('AngularStep',), count=('AngularNumber',)), shaft=dict(angle0=('FirstAngle',), angle1=('SecondAngle',)), groove=dict(angle0=('FirstAngle',), angle1=('SecondAngle',)))


def formula(held, names, what):
    from catre import studio
    say = studio.demand
    say(type(held) is dict and type(held.get('body')) is str and type(held.get('on')) is list, f'{what}: a formula is a text and the parameters it names')
    text, on = held['body'], held['on']
    say(re.fullmatch(r'[-+*/(),.#_0-9A-Za-z ]{1,400}', text), f'{what}: a formula holds a sign that is not written')
    say(on and all(n in names for n in on), f'{what}: a formula names a parameter that is not there')
    say(sorted({int(n) for n in re.findall(r'#(\d+)_ ', text)}) == list(range(1, len(on)+1)), f'{what}: the places of a formula are not those of its parameters')
    return dict(body=text, on=[names[n] for n in on])


def checked(found):
    """(the parameters in their plain form, given name -> name in the part)."""
    from catre import studio
    say, out, names, used = studio.demand, [], {}, set()
    say(type(found) is list and len(found) <= 200, 'up to 200 parameters')
    for p in found:
        name = re.sub(r'[^A-Za-z0-9._ -]', '_', str(p.get('name')))[:60]
        say(name and name not in used and p.get('name') not in names and p.get('kind') in CODES, f'{name}: a parameter needs a name of its own and a kind')
        value = p.get('value')
        say(type(value) in (int, float) and abs(value) < 1e9 and (p['kind'] != 'Integer' or value == int(value)), f'{name}: a parameter needs a number')
        names[p['name']] = name
        used.add(name)
        out.append(dict(name=name, kind=p['kind'], value=int(value) if p['kind'] == 'Integer' else float(value)))
    for p, new in zip(found, out):
        if p.get('formula'):
            new['formula'] = formula(p['formula'], names, new['name'])
            say(new['name'] not in new['formula']['on'], f'{new["name"]}: it names itself')
    return out, names


def dimensions(op, names, name):
    """`formulas` of an operation in their plain form."""
    from catre import studio
    known = WHERE.get(op['kind'], {})
    for k in op['formulas']:
        studio.demand(k in known or re.fullmatch(r'tie\d+', k) and int(k[3:]) < len(op.get('ties') or ()), f'{name}: {k!r} is no dimension that a formula drives')
    return {k: formula(f, names, f'{name}, {k}') for k, f in op['formulas'].items()}


def add(rows, plan):
    """The parameters and formulas of a plan. Returns (how many formulas are in, [what was left out])."""
    from tools import native212
    from tools.formulas246 import Refused, signature, value
    found = plan.get('parameters')
    if not found:
        return 0, []
    native212.data()['types'].update(RECORDS)
    part, held, done, left = 2, {}, 0, []
    home = rows.add('ParameterSet', part, position=None)
    for p in found:
        s = rows.size(p['kind'], home, p['kind'], p['value'])
        o = rows.rows[s]
        o.update(flag=8, extra=1+sum(r['kind'] == p['kind'] and r['link'].get('owner') == home and r is not o for r in rows.rows.values()))
        o['parameter']['type'] = CODES[p['kind']]
        rows.put(s, 'name', 18, 0xc0, '', 'value E8', p['name'])
        held[p['name']] = s
    rows.put(home, 'Components', LIST, 0xe1, '', 'link E8', [('to', s) for s in held.values()])
    wanted = [(p['name'], held[p['name']], p['formula']) for p in found if 'formula' in p]
    for op in plan['operations']:
        for k, f in op.get('formulas', {}).items():
            s = _row(rows, op, k)
            (left.append(f'{op["name"]}, {k}: it has no such dimension') if s is None else wanted.append((f'{op["name"]}, {k}', s, f)))
    sets, made = None, []
    for what, s, f in wanted:
        kinds, goal = [rows.kind(held[n]) for n in f['on']], rows.kind(s)
        try:
            number = value(f['body'], [(rows.kind(held[n]), rows.rows[held[n]]['parameter']['value']) for n in f['on']], goal)
        except Refused as exc:
            left.append(f'{what}: {exc}')
            continue
        now = rows.rows[s]['parameter']['value']
        if abs(number-now) > 1e-6*max(1, abs(now)) or rows.link(s, 'Valby') is not None:
            left.append(f'{what}: its formula gives {number:g}, and it is {now:g}')
            continue
        sets = sets or rows.add('RelationSet', part, position=None)
        made.append(_relation(rows, sets, s, [held[n] for n in f['on']], f['body'], signature(kinds, goal)))
        done += 1
    if sets:
        rows.put(sets, 'Components', LIST, 0xe1, '', 'link E8', [('to', s) for s in made])
    f = rows.field(part, '_FtrList')
    rows.put(part, '_FtrList', f['type'], f['marker'] & ~native212.SYNCED, f['tag'], 'link E8', [('to', s) for s in rows.link(part, '_FtrList')+[home]+[sets]*bool(sets)])
    return done, left


def _relation(rows, home, target, inputs, body, sign):
    from tools.native212 import CONTAINER
    text = rows.add('Formula', None, position=None)
    s = rows.add('RelationExpFct', home, position=CONTAINER)
    switch = rows.size('Boolean', s, 'Activity', 2)
    rows.rows[text]['link']['owner'] = s
    for name, kind, value in (('comment', 18, ''), ('body', 18, body), ('ParserVersion', 28, 4), ('param', 18, sign), ('opened', 28, 0)):
        rows.put(text, name, kind, 0xc0, '', 'value E8', value)
    rows.put(s, 'intermede', LIST, 0xe0, '', 'empty E8', None)
    _vector(rows, s, 'paramin', 0xe4, inputs)
    rows.put(s, '_AlgorithmConfiguration', 10, 0xe0, '', 'empty E8', None)
    rows.put(s, 'active', LINK, 0xc0, '', 'link E8', ('to', switch))
    rows.put(s, 'expression', LIST, 0xc0, '', 'link E8', ('to', text))
    rows.put(s, 'Components', LIST, 0xe0, '', 'link E8', [('to', switch)])
    rows.put(s, 'synchrone', 28, 0xc0, '', 'value E8', 1)
    _vector(rows, s, 'paramout', 0xe8, [target])
    rows.put(s, 'comment', 18, 0xc0, '', 'value E8', '')
    o = rows.rows[target]
    if not rows.ident(target):                      # a value that was never in force, such as the number of instances
        o.update(ident=rows.number(), changed=rows.now)
        o['parameter']['number'] = 1
    rows.put(target, 'Valby', LINK, 0xc4, '', 'link E8', ('to', s))
    return s


def _vector(rows, s, name, marker, to):
    """A list of values. Each entry is marked 05. The outputs are not synchronized, in 51,769 of 51,769."""
    f = rows.put(s, name, 11, marker, '', 'link E8', [('to', t) for t in to])
    _, held = next(l for l in rows.rows[s]['link']['links'] if l[0] == name)
    held['entries'] = [dict(mark=5, to=t, seen=0) for t in to]
    f['seen'] = max(map(rows.ident, to)) if marker == 0xe4 else len(to)
    f['marker'] = marker | 0x10 if marker == 0xe4 else marker


def _row(rows, op, dimension):
    """The value row of a dimension, or None."""
    if dimension.startswith('tie'):
        return getattr(rows, 'tied', {}).get((op['name'], int(dimension[3:])))
    s, where = rows.find(op['name']), WHERE[op['kind']][dimension]
    if isinstance(where, tuple):
        for name in where:
            s = rows.link(s, name) if isinstance(s, int) else None
        return s if isinstance(s, int) and 'parameter' in rows.rows[s] else None
    if dimension in ('head0', 'head1'):
        s = rows.link(s, 'TypeObject')
    found = [q for q in rows.group(s) if 'parameter' in rows.rows[q] and rows.rows[q]['role'] == where] if isinstance(s, int) else []
    return found[0] if len(found) == 1 else None
