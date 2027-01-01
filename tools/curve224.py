"""H-224: outlines with splines and ellipses in the CATPart writer.

The writers of the repository draw lines, arcs and circles. So a sketch is first written with a plain edge in place of
each spline and each arc of an ellipse, and a circle in place of an ellipse (`plain`). At the end those rows
become what they stand for (`settle`). What the rows hold is H-188 and H-197: a spline is its points, an
ellipse its eight numbers. The three records are those of R21 in state/h188.json.

Both ends of a spline meet their neighbours by place. Public parts tie them with a coincidence besides, which is not
written. No CATIA has opened such a part.
"""
from math import atan2, hypot, pi

from tools.native212 import LINK, LIST, demand

RECORDS = {
    '2DEllipse': '110309dc6411000000eb35dc480000000001070000000500090f000000000c00000000000000000000041b883d3c',
    '2DSplineCurve': '110309dc6411000000eb35dc4800000000010700000005000912000000000c00000000000000000000048b722d4d',
    '2DCstPoint': '110309dc6411000000eb35dc4800000000010700000005000913000000000c00000000000000000000041b883d3c'}
# No Slot of R21 is in the table. Its code 44 stands in 18 designs of R19 to R21 (H-194). Rib and Groove of R21 differ in their code alone.
RECORDS['Slot'] = '110309dc6411000000e935dc497800000001070000000500092c000000000c00000000000000000000043651544b'
CURVES = ('spline', 'ellipse')
NEAR = 1e-4


def curved(profile):
    return 'ellipse' in profile or any(e[0] in CURVES for e in profile.get('edges', ()))


def turned(held):
    """(x, y, turn, r1, r2) of an ellipse given by its middle and the ends of its half axes, and is the second axis turned over."""
    (x, y), (a, b), (c, d) = held
    return (x, y, atan2(b-y, a-x), hypot(a-x, b-y), hypot(c-x, d-y)), (a-x)*(d-y)-(b-y)*(c-x) < 0


def plain(op):
    """The operation with lines, arcs and circles alone, as it is written first."""
    from catre import studio
    p = op.get('profile')
    if not p or not curved(p):
        return op
    if 'ellipse' in p:
        (x, y, _, r, _), _ = turned(p['ellipse'])
        return dict(op, profile=dict(circle=[x, y, r]), bare=True)
    points, edges, n = p['points'], [], len(p['points'])
    straight = p.get('open') or any(e[0] == 'line' for e in p['edges'])         # the writers need one line to begin with
    for i, e in enumerate(p['edges']):
        a, b = points[i], points[(i+1) % n]
        if e[0] in CURVES and not straight:
            edges.append(['line'])
            straight = True
        elif e[0] in CURVES:
            # Bent to the side on which the curve leaves the chord, so that two edges still enclose something.
            way = studio.traced(dict(points=[a, b], edges=[e], open=True))
            out = sum((b[0]-a[0])*(q[1]-a[1])-(b[1]-a[1])*(q[0]-a[0]) for q in way) >= 0
            k = .173 if out else -.173
            edges.append(['arc', (a[0]+b[0])/2-k*(b[1]-a[1]), (a[1]+b[1])/2+k*(b[0]-a[0])])
        else:
            edges.append(e)
    return dict(op, profile=dict(p, edges=edges))


def _beside(path):
    """A point off an open path. Two lines from its ends meet there while the sketch is written as an outline."""
    from catre import studio
    a, b, c, d = studio.bounds(path)
    size = max(c-a, d-b, 1.)
    return [c+.731*size, d+1.177*size]


def lent(op):
    """A Pad that lends the sketch of a path."""
    p = {k: v for k, v in op['path'].items() if k not in ('plane', 'frame')}
    if p.pop('open', False):
        from catre import studio
        p = studio._against_the_clock(dict(points=[*p['points'], _beside(op['path'])], edges=[*p['edges'], ['line'], ['line']]))
    return {'kind': 'pad', 'name': op['name']+PATH, 'profile': p, 'from': 0.0, 'to': 1.0, **{k: op['path'][k] for k in ('plane', 'frame') if k in op['path']}}


PATH, WITHIN = '.path', '.in'


def within(op):
    """A Pad for each outline within the one of a Pad or Pocket, without constraints. It lends the outline."""
    return [dict({'kind': 'pad', 'name': f'{op["name"]}{WITHIN}{n}', 'profile': p, 'from': 0.0, 'to': 1.0, 'bare': True}, **{k: op[k] for k in ('plane', 'frame') if k in op})
            for n, p in enumerate(op.get('inner', ()), 1)]


def joined(rows, op):
    """The outlines that other Pads lend go into the sketch of this Pad or Pocket, which fills what lies between them."""
    sketch, = rows.uses(rows.find(op['name']))
    home = rows.link(sketch, 'AbsoluteAxis')
    axis = lambda of: {rows.kind(s): s for s in rows.link(of, '_FtrList') if rows.kind(s).startswith('2DAxis')}
    mine, features = axis(home), rows.features()
    last = rows.field(sketch, 'LastReportName')
    for n in range(1, len(op['inner'])+1):
        pad = rows.find(f'{op["name"]}{WITHIN}{n}')
        other, = rows.uses(pad)
        place = rows.link(other, 'AbsoluteAxis')
        demand(not rows.link(rows.link(other, 'SolveManager'), 'Constraints'), f'{op["name"]}: an outline within it is held by constraints')
        lead = {s: mine[k] for k, s in axis(place).items()}
        moved = [s for s in rows.link(other, '_FtrList') if rows.kind(s) in ('2DPoint', '2DLine', '2DCircle')]
        for s in moved:
            rows.rows[s]['link'].update(owner=sketch, position=home)
            for l in rows.rows[s]['link']['links']:
                if isinstance(l[1], int) and l[1] in lead:
                    l[1] = lead[l[1]]
                    f = rows.field(s, l[0])
                    f['seen'] = f['seen'] and rows.ident(l[1])
            if rows.field(s, 'ReportName'):
                last['value'] += 1
                rows.field(s, 'ReportName')['value'] = [last['value']]
        for field, more in (('_FtrList', moved), ('bloc_children', [s for s in moved if rows.kind(s) != '2DPoint'])):
            f = rows.field(sketch, field)
            rows.put(sketch, field, f['type'], f['marker'], f['tag'], 'link E8', [('to', s) for s in rows.link(sketch, field)+more])
        features.remove(pad)
        rows.drop(pad)
        rows.drop(other)
    _tidied(rows, sketch)
    rows.order(features)


def swept(rows, op, stand_in, beside):
    """A Rib or Slot in place of the Pads or Pockets that carry its outline and its path."""
    kind = dict(rib='Rib', slot='Slot')[op['kind']]
    (outline,), (path,) = rows.uses(stand_in), rows.uses(beside)
    if op['path'].get('open'):
        _opened(rows, path, _beside(op['path']), op['name'])
    from tools import native212
    native212.data()['types'].setdefault('Slot', RECORDS['Slot'])
    # Its first row has the fields of a Rib, name by name and type by type (H-194).
    kinds = native212.data()['kinds']
    kinds['Slot']['rows']['the feature'] = dict(kinds['Rib']['rows']['the feature'], kind='Slot', role='Slot')
    features = rows.features()
    at = rows.make(kind, op['name'], {('.ExtendedProfile', 'ProfileList'): [('to', outline)], ('.ExtendedCenterCurve', 'Item'): ('to', path), ('the feature', 'ResultIN'): None},
                   {'.ThickThin1': 1, '.ThickThin2': 0, '.StartLimit.Type': 0, '.EndLimit.Type': 0}, [])
    made = at['the feature']
    for s, old in ((outline, stand_in), (path, beside)):
        if rows.rows[s]['link']['owner'] == old:
            rows.rows[s]['link']['owner'] = made
    features[features.index(stand_in)] = made
    features.remove(beside)
    rows.drop(stand_in)
    rows.drop(beside)
    rows.order(features)
    return at


def _opened(rows, sketch, spot, name):
    """The two lines that closed a path go, with the point between them."""
    near = lambda s: hypot(*(a-b for a, b in zip(rows.field(s, 'DataBloc')['value'], spot))) < NEAR
    mine = _mine(rows, sketch)
    point, = [s for s in mine(('2DPoint',)) if near(s)]
    lines = [s for s in mine(('2DLine',)) if point in (rows.link(s, 'StartPoint'), rows.link(s, 'EndPoint'))]
    demand(len(lines) == 2 and not _tied(rows) & {point, *lines}, f'{name}: its path does not open')
    for s in lines:
        del rows.rows[s]
    _tidied(rows, sketch)


def settle(rows, ops):
    """The stand-ins of the sketches become the curves of the plan."""
    for op in ops:
        for p in (op.get('profile'), *op.get('inner', ())):
            if p and curved(p):
                _sketch(rows, rows.uses(rows.find(op['name']))[0], p, op['name'])
        if 'path' in op and curved(op['path']):
            # The stand-in ran against the clock. So may the path, which can be walked either way.
            _sketch(rows, rows.uses(rows.find(op['name']))[1], op['path'], op['name'])


def _mine(rows, sketch):
    return lambda kinds: [s for s, o in rows.rows.items() if o['kind'] in kinds and o['link'].get('owner') == sketch]


def _tied(rows):
    return {t for s, o in rows.rows.items() if o['kind'] == 'ConstraintDYS' for _, l in o['link']['links']
            for t in ([e['to'] for e in l.get('entries', ())] if isinstance(l, dict) else [l])}


def _tidied(rows, sketch):
    """Points that no curve uses go, the lists lose what is gone, and the rows of each kind are counted again."""
    mine, tied = _mine(rows, sketch), _tied(rows)
    used = {t for s in mine(('2DLine', '2DCircle', '2DEllipse')) for _, t in rows.rows[s]['link']['links'] if isinstance(t, int)}
    for s in mine(('2DPoint',)):
        if s not in used and s not in tied:
            del rows.rows[s]
    for field in ('_FtrList', 'bloc_children'):
        f, listed = rows.field(sketch, field), rows.link(sketch, field)
        rows.put(sketch, field, f['type'], f['marker'], f['tag'], 'link E8', [('to', s) for s in listed if s in rows.rows])
    for kind in ('2DLine', '2DCircle', '2DPoint'):
        for k, s in enumerate(sorted(mine((kind,))), 1):
            rows.rows[s]['extra'] = k


def _sketch(rows, sketch, p, name):
    from tools import native212, sketch197
    from catre import studio
    native212.data()['types'].update(RECORDS)
    mine, tied = _mine(rows, sketch), _tied(rows)
    numbers = lambda s: rows.field(s, 'DataBloc')['value']
    if 'ellipse' in p:
        (x, y), r = p['ellipse'][0], turned(p['ellipse'])[0][3]
        found = [s for s in mine(('2DCircle',)) for v in [numbers(s)] if hypot(v[0]-x, v[1]-y) < NEAR and abs(v[3]-r) < NEAR]
        demand(len(found) == 1, f'{name}: {len(found)} circles stand for its ellipse')
        s, = found
        demand(s not in tied, f'{name}: the circle in place of its ellipse is held by a constraint')
        (x, y, turn, r1, r2), _ = turned(p['ellipse'])
        _ellipse(rows, s, [x, y, turn, r1, r2, 0, 2*pi, 1])
        return
    near = lambda a, b: hypot(a[0]-b[0], a[1]-b[1]) < NEAR
    points, n, before = p['points'], len(p['points']), plain(dict(name=name, profile=p))['profile']['edges']
    for i, e in enumerate(p['edges']):
        if e[0] not in CURVES:
            continue
        a, b = points[i], points[(i+1) % n]
        found = []
        for s in mine(('2DLine',) if before[i][0] == 'line' else ('2DCircle',)):
            v, kind = numbers(s), before[i][0].replace('arc', 'circle')
            ends = [sketch197.place(kind, v, t) for t in v[4:6]] if len(v) == 7 else []
            if ends and (near(ends[0], a) and near(ends[1], b) or p.get('open') and near(ends[0], b) and near(ends[1], a)):
                found.append(s)
        if len(found) > 1:                          # an edge of the plan with the same two ends
            found = [s for s in found if before[i][0] == 'arc' and abs(numbers(s)[3]-studio.arc(a, before[i][1:], b)[2]) < NEAR]
        demand(len(found) == 1, f'{name}: {len(found)} rows stand for one of its curves')
        s, = found
        demand(s not in tied, f'{name}: the edge in place of one of its curves is held by a constraint')
        if e[0] == 'ellipse':
            held, a0, sweep = studio.oval(a, e, b)
            (x, y, turn, r1, r2), over = turned(held)
            if over:
                a0, sweep = -a0, -sweep
            _ellipse(rows, s, [x, y, turn, r1, r2, a0, a0+sweep, 1 if sweep > 0 else -1])
        else:
            _spline(rows, s, [a, *e[1:], b])
    _tidied(rows, sketch)


def _becomes(rows, s, kind, role, fields, links):
    """A row of another kind in the same place, with its identifier and its report number."""
    o, old = rows.rows[s], {f['name']: f for f in rows.rows[s]['fields']}
    o.update(kind='', role=role)                    # it counts no more among those of its old kind
    tag, place = rows.type(kind), o['link'].get('position')
    o.update(kind=kind, tag=tag, fields=[], extra=rows.count(kind, place) if place else 1)
    o['link'].update(tag=tag, links=[])
    for name, type_, marker, value in fields:
        f = rows.put(s, name, type_, marker, '', 'empty E8' if value is None else 'value E8', value)
        if name in old:
            f['seen'] = old[name]['seen']
    for name, to in links:
        rows.put(s, name, LINK, 0xc0, '', 'link E8', ('to', to))
    order = ['_FtrList', 'StartPoint', 'Center', 'Degree', 'DataBloc', 'EndPoint', 'Sense', 'ReportName']
    o['fields'].sort(key=lambda f: order.index(f['name']))
    o['link']['links'].sort(key=lambda l: order.index(l[0]))


def _ellipse(rows, s, numbers):
    sketch, place = (rows.rows[s]['link'][k] for k in ('owner', 'position'))
    report, held = rows.field(s, 'ReportName')['value'], dict((k, t) for k, t in rows.rows[s]['link']['links'] if k in ('StartPoint', 'EndPoint', 'Center'))
    if 'Center' not in held:
        held['Center'] = _point(rows, '2DPoint', 'Point', sketch, place, numbers[:2])
        f = rows.field(sketch, '_FtrList')
        rows.put(sketch, '_FtrList', f['type'], f['marker'], f['tag'], 'link E8', [('to', t) for t in rows.link(sketch, '_FtrList')+[held['Center']]])
    elif rows.kind(held['Center']) == '2DPoint':
        rows.field(held['Center'], 'DataBloc')['value'] = list(numbers[:2])
    _becomes(rows, s, '2DEllipse', 'Ellipse', [('_FtrList', LIST, 0xe0, None), ('DataBloc', 7, 0xe4, numbers), ('ReportName', 28, 0xe0, report)], held.items())


def _spline(rows, s, points):
    from tools import sketch197
    report, place = rows.field(s, 'ReportName')['value'], rows.rows[s]['link']['position']
    _becomes(rows, s, '2DSplineCurve', 'Spline', [('Degree', 28, 0xc4, 5), ('DataBloc', 7, 0xe4, [0, sketch197.lengths([tuple(q) for q in points])[-1], 1]),
                                                 ('Sense', 28, 0xc0, 1), ('ReportName', 28, 0xe0, report), ('_FtrList', LIST, 0xe4, None)], [])
    held = [_point(rows, '2DCstPoint', 'CstPoint', s, place, q) for q in points]
    rows.put(s, '_FtrList', LIST, 0xe4, '', 'link E8', [('to', t) for t in held])
    rows.rows[s]['fields'].sort(key=lambda f: f['name'] != '_FtrList')


def _point(rows, kind, role, owner, place, q):
    s = rows.add(kind, owner, role, position=place)
    if kind == '2DCstPoint':
        rows.put(s, '_FtrList', LIST, 0xe4, '', 'empty E8', None)
    rows.put(s, 'DataBloc', 7, 0xe4, '', 'value E8', [float(q[0]), float(q[1])])
    return s
