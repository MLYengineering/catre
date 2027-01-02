"""H-253. Two named ends of one piece of a divided edge. Synthetic specifications only."""
import json
import sys
from copy import deepcopy

from catre import studio
from tools import combine196, names190, native212 as native, rows187, unbuilt229

FIELDS = ('_BeginLimits', '_EndLimits')
KINDS = ('fillet', 'chamfer', 'arc')


def box(a, b, c, d):
    return dict(points=[[a, b], [c, b], [c, d], [a, d]], edges=[['line'] for _ in range(4)])


def design(kind, opposite):
    """The two sides of the pick stay fixed. Only the end names distinguish pieces."""
    if kind not in KINDS:
        raise ValueError('unknown control')
    circular = kind == 'arc'
    a, b = (26, 34) if circular else (25, 35)
    stock = dict(kind='pad', name='A', plane='XY', to=10, profile=box(0, 0, 60, 40))
    slot = dict(kind='pocket', name='K', plane='XY', to=10, profile=box(a, -1, b, 41))
    stock['from'], slot['from'] = 0, 4
    ops = [stock, slot]

    def side(op, i):
        p = op['profile']['points']
        return dict(feature=op['name'], face='side', at=[p[i], p[(i+1) % len(p)]])

    if circular:
        ops.append({'kind': 'pocket', 'name': 'B', 'plane': 'XY', 'from': 0, 'to': 10,
                    'profile': dict(circle=[30, 20, 5])})
        pair = [dict(feature='B', face='side'), dict(feature='K', face='start')]
        ends = [side(slot, 3), side(slot, 1)]
        if opposite:
            ends.reverse()
    else:
        pair = [dict(feature='A', face='end'), side(stock, 0)]
        ends = [side(slot, 1), side(stock, 1)] if opposite else [side(stock, 3), side(slot, 3)]
    cut = dict(kind='chamfer', length=2) if kind == 'chamfer' else dict(kind='fillet', radius=1 if circular else 2)
    ops.append(dict(cut, name='F', edges=[pair]))
    return dict(schema=studio.SCHEMA, name='Piece', operations=ops), ends


def label_of(rows):
    ribbon, = rows.link(rows.find('F'), 'RibbonList')
    pick, = rows.link(ribbon, 'ObjectList')
    edge = rows.link(pick, 'AreteInit') if rows.kind(pick) == 'FeatureIntersectionEdge' else pick
    label = rows.link(edge, 'Label')
    if rows.kind(label) != 'BrpIRedge':
        raise ValueError('expected an edge with two supports')
    return label


def insert(rows, ends):
    """Only for the final single ribbon in these generated plans, before H-229."""
    label = label_of(rows)
    part = names190.Part.read(rows.raw())
    sides = [rows.link(label, name) for name in ('_LeftSupport', '_RightSupport')]
    supports = [q for s in sides for q in (s, rows.link(s, '_Support'))]
    if len(ends) != 2 or any(rows.link(label, k) for k in FIELDS) or supports[-1] != max(rows.rows):
        raise ValueError('expected two ends and a terminal unused pair of limit fields')
    trees = [native._tree(part, rows, ref) for ref in ends]
    if trees[0] == trees[1]:
        raise ValueError('expected two distinct walls')
    # Serial order is parent first. Identifiers run through both supports and their
    # locations, both end locations, the edge label, the pick and any wrapper.
    for q in supports:
        rows.rows[q]['ident'] = rows.number()
    exemplar = rows.rows[supports[1]]
    for index, (field, tree) in enumerate(zip(FIELDS, trees), 1):
        text, makers = names190.text(tree)
        q = rows.add('ShortBrpLocation', label, flag=12, position=None)
        rows.rows[q]['extra'] = index
        rows.rows[q]['fields'] = deepcopy(exemplar['fields'])
        rows.field(q, '_Label')['value'] = dict(hex=text.hex())
        rows.put(q, '_SpecList', native.LINK, 0xe0, '', 'E9 08', [('to', t) for t in makers])['mode'] = 8
        rows.put(label, field, native.LIST, 0xe0, '', 'E8', [('to', q)])
    child = label
    while True:
        parent = rows.rows[child]['link']['owner']
        rows.rows[child]['ident'] = rows.number()
        if rows.kind(parent) in ('CstEdgeRibbon', 'ChamferRibbon'):
            rows.put(parent, 'ObjectList', native.LINK, 0xe4, '', 'link E8', [('to', child)])
            break
        name = {'FeatureREDGE': 'Label', 'FeatureIntersectionEdge': 'AreteInit'}[rows.kind(parent)]
        if rows.link(parent, name) != child:
            raise ValueError('unexpected selection owner')
        rows.field(parent, name)['seen'] = rows.ident(child)
        child = parent


def build(kind, opposite=False):
    plan, ends = design(kind, opposite)
    rows = native.Rows(studio._specification(studio.checked(plan)))
    insert(rows, ends)
    native.shut(rows)
    raw, problems = studio._agreed(rows.raw())
    if problems:
        raise ValueError(problems)
    return raw


def inspect(raw):
    """Reopen the file, check both rows and return the plan and their byte ranges."""
    plan, notes = studio.read(raw)
    problems = combine196.check_part(raw)
    wrong, warnings = unbuilt229.check(raw)
    if notes or problems or wrong or warnings:
        raise ValueError((notes, problems, wrong, warnings))
    rows = native.Rows(raw)
    label = label_of(rows)
    spec = rows187.Spec(rows.regions[rows.spec].payload)
    index = {spec.row(i)[0]['serial']: i for i in range(len(spec.spans))}
    links = spec.row(index[label])[1]['spans']
    names, ranges = [], []
    for j, field in enumerate(FIELDS):
        t, = rows.link(label, field)
        obj = rows.rows[t]
        if (rows.kind(t), obj['link']['owner'], obj['extra'], rows.ident(t) - rows.ident(label)) != (
                'ShortBrpLocation', label, 1+j, j-2):
            raise ValueError('unexpected limit row')
        names.append((t, rows.ident(t), rows.field(t, '_Label')['value']['hex'], rows.link(t, '_SpecList')))
        ranges.append(dict(reference=links[field], location=spec.spans[index[t]], links=spec.link_spans[index[t]]))
    return plan, names, ranges


def series(kind, opposite):
    raw = build(kind, opposite)
    before, saved, ranges = inspect(raw)
    profile = box(27, -1, 33, 41) if kind == 'arc' else box(20, -1, 30, 41)
    moved = studio._outlined(raw, 'Sketch.K', profile)
    after, kept, _ = inspect(moved)
    if saved != kept:
        raise ValueError('moving the slot changed the limit references')
    return dict(kind=kind, opposite=opposite, states=[before, after], ranges=ranges)


def rewrite(plan):
    """Independent check of a writer supporting pieces. Report its actual identifier order."""
    raw, _ = studio.write(plan, 'specification')
    back, notes = studio.read(raw)
    if notes or combine196.check_part(raw) or any(unbuilt229.check(raw)):
        raise ValueError('inconsistent specification')
    rows = native.Rows(raw)
    label = label_of(rows)
    locations = []
    for field in FIELDS:
        t, = rows.link(label, field)
        locations.append(dict(relative=rows.ident(t)-rows.ident(label), extra=rows.rows[t]['extra']))
    return dict(plan=back, locations=locations)


if __name__ == '__main__':
    if sys.argv[1:] == ['rewrite']:
        output = [rewrite(p) for p in json.loads(sys.stdin.readline())]
    else:
        output = [series(k, side) for k in KINDS for side in (False, True)]
    print(json.dumps(output, allow_nan=False))
