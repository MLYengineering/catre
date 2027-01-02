"""H-232. A ring as a whole CATPart: one Pad from two circles, with every result stored, or with none of the Pad.

    python3 -m tools.ring232 write OUT [--outer 20 --inner 12 --height 30] [--layout native | --pending | --off]
    python3 -m tools.ring232 check PART        what every reader here says of a ring, and what does not agree. Under `leads`
                                               stand rules that native parts leave too
    python3 -m tools.ring232 natives           the public rings, stream by stream, needs the index of tools.corpus187

    raw = write(outer=20, inner=12, height=30, built=True)

The order of work is that of H-226: rows with their final serials and identifiers, bodies, history, modes, the list of
shown bodies, display, catalogue, then the tables around them. The rows come from the template of tools.empty192 and
from `radius` below. The solid comes from tools.body232, which writes any body of planes and cylinders, and the mesh
from tools.display232. layout='native' writes the same solid in the order and with the sharing of records that all five
public rings of R21 have. It is the control for the general writer: same faces, same history, other records.

built=False is the same tree. Its sketch is solved and its outline is stored, the Pad waits for an update, and no
stream knows a result of the Pad. off=True is its control: the same streams without a result, nothing waits, and the
Pad is switched off. That is the state of A8 of H-132, which CATIA took and built once the features were switched on.

Nothing here was opened in CATIA.
"""
import argparse
from collections import Counter
from dataclasses import replace
import json
from math import atan2, hypot, pi, sin, tau
from pathlib import Path
import re
import struct
from zlib import crc32

from catre.archive import LE, SHORT, Entry, pack
from catre.cgm_pad import Journal, axes, body as group, doubles, scalar, support
from catre.product import Identity, product
from catre.properties import FIN, REGISTRATION, SYMBOLS, X, blob, project_options, storage, string, summary, symbol
from catre.results import layers, see_flags
from catre.spec_stream import dictionary
from tools import body232, brep206, display232, empty192, judge232, place198

CIRCLE, WIRE, MAP, STATION, POINT, VERTEX, EDGE = 0x19, 0x5c, 0x24, 6, 5, 0x5d, 0x5e
LARGEST, SMALLEST = 1e4, .01       # mm, for the radii, the height and the wall, whoever writes the solid
FORMS = dict(general='Ring', native='RingNative', pending='RingPending', off='RingOff')       # with the name each part gets
MARGIN = .001                      # of the box of an outline
HIDDEN = ('VPGlobal', '840900')    # a row that is not shown
UP = (0., 0., 1.)
SKETCH = ('circle', 'radius', 'constraint', 'shown', 'axis')
AFTER = tuple(f'{name} 2' for name in SKETCH)
CHAIN = ('pad', 'solid', 'body', 'properties', 'part')       # these close in this order
# Identifiers in the order in which two public rings got them.
LATE = ('circle', 'shown', 'circle 2', 'shown 2', 'radius', 'radius 2', 'constraint', 'constraint 2', 'support', 'solver', 'origin', 'h', 'v',
        'sketch', 'thin1', 'profile', 'handle1', 'handle2', 'first.length', 'symmetry.active', 'second.length', 'direction', 'first', 'symmetry',
        'second', 'pad', 'solid', 'body', 'properties', 'part')
# How often a field was set, where the template comes from a part with another past. The numbers of the public ring
# of R21 with the fewest edits. The list of the part holds the identifier of its newest entry, as the lists of the other rows do.
COUNTS = {('part', 'ShowNoShowStamp'): 7, ('body', 'ShowNoShowStamp'): 3, ('part', 'CurrentFeature'): 7, ('part', '_FtrList'): '$i:properties',
          ('sketch', '_FtrList'): 6, ('sketch', 'bloc_children'): 2, ('sketch', 'LastReportName'): 621, ('sketch', 'InEdition'): 3941,
          ('support', 'fixed'): 2, ('support', 'ReportNote'): 1087}
# Rows that are written once and never again: they close and open in one go. All others close after all they hold.
ONCE = ('bag', 'circle', 'circle 2', 'handle1', 'handle2')
SECOND = 1_000_000                 # of the count of events, which grows by this from one second to the next, and by one with each event
ORDER = ('catalog', 'part', 'body', 'bag', 'properties', 'volume', 'area', 'mass', 'xy', 'xy.inner', 'yz', 'yz.inner', 'zx', 'zx.inner',
         *empty192.SKETCH, *SKETCH, *AFTER, *empty192.PAD)
TYPES = dict(ConstraintDYS='110309dc64110000011e35dc47a100000001070000000500091e000000000c0000000000000000000004d3a00e39',
             CstAttr_Dimension='110309dc64110000011e35dc47a100000001070000000500093b000000000c000000000000000000000400000000',
             CstAttr_DimensionAxis='110309dc64110000011e35dc47a100000001070000000500093c000000000c000000000000000000000400000000')
CATALOG = dict.fromkeys(TYPES, 'MechMod.feat')
RADIUS = '110309dc64110000011e35dc47a100000001070000000500092c000000000c0000000000000000000004a947dc35'
CONTAINERS = [('AppliCont', 'CATContainer', 0x3d), ('CATCompoundCont', 'CATContainer', 0x40), ('CATProdCont', 'CATFeatCont', 0x42),
              ('CATPrtCont', 'CATProdCont', 0x51), ('CGMGeom', 'CATContainer', 0x53), ('CATMFBRP', 'CATContainer', 0x56),
              ('CATSeeBodyCont', 'CATContainer', 0x58), ('CATBRepModeContainer', 'CATContainer', 0x5a), ('CATStdCont', 'CATContainer', 0x6c),
              ('CATCGRCont', 'CATContainer', 0xc0)]


class Refused(ValueError):
    """No ring, or a stream that does not hold."""


def demand(ok, why):
    if not ok:
        raise Refused(why)


def plain_number(x):
    """CATIA never spends nine bytes on 1, 0 or -1."""
    return int(x) if x in (1, 0, -1) else float(x)


# ---------------------------------------------------------------- the rows

def radius(k, circle, drawn):
    """The four rows that hold the radius of a circle, shown as a diameter, as templates of empty192.

    The fields, their order and their start numbers are those of public rings (see `natives`). `k` is '' or ' 2'."""
    at = lambda name: name+k

    def field(name, seen, marker, kind, tag='', **more):
        return dict(name=name, seen=seen, marker=marker, type=kind, **more, tag=tag)

    def one(name):
        return dict(place=0, entries=[dict(to=name, seen=0)])
    about = lambda name, *more: [[0]*4, ['', name], [0]*len(more), 0]
    of = f'$s:{at("constraint")}'
    plain = dict(lead=2, first=0, flag=0, mark=3, changed=0, made=0, display=[])
    value = dict(plain, kind='LENGTH', role='Radius', serial='$s:'+at('radius'), stamp='$t:'+at('radius'), ident='$i:'+at('radius'),
                 changed='$c', type='LENGTH', link=dict(head=20, owner=of, links=[]),
                 fields=[field('Tolerance', 2, 224, 7, value=[]), field('Range', 2, 224, 7, value=[0]*4)],
                 parameter=dict(flag=3, type=150, number=1, magnitude='LENGTH', value=plain_number(drawn), closing='$g'))
    marks = [dict(plain, kind=kind, role=kind, serial='$s:'+at(name), stamp='$t:'+at(name), ident=ident, changed=changed, type=kind, fields=[],
                  link=dict(head=28, extra=0xffffffff, owner=of, links=[]),
                  parameter=dict(flag=0, type=146, number=n, magnitude=kind, value=n, closing='$g'))
             for name, kind, n, ident, changed in (('shown', 'CstAttr_Dimension', 1, '$i:'+at('shown'), '$c'), ('axis', 'CstAttr_DimensionAxis', 0, 0, 0))]
    turned = [field('pos_rot'+x, n, 212, 7, 'ANGLE', mode=4) for x, n in zip('xyz', (390, 394, 398))]
    moved = [field('pos_'+x, n, 212, 7, 'LENGTH', mode=4) for x, n in zip('xyz', (402, 406, 410))]
    fields = [field('_FtrList', 4, 224, 26), field('ftype', 1, 192, 23), field('elts', 3, 224, 23), field('mode', 1, 212, 23, mode=4),
              field('blocs', 1, 224, 23), field('values', '$i:'+at('radius'), 244, 23),
              field('display_parameter_mode', 1748, 192, 8, mode=1, value=0, about=about('display_parameter_mode', 0)), field('father', 1, 192, 23),
              field('Activity', 928, 212, 23), field('CstAttr_Dimension', '$i:'+at('shown'), 212, 23), field('CstAttr_DimensionAxis', 940, 212, 23),
              field('mode_integer', 1030, 212, 28, 'CstAttr_Mode', mode=1, value=1, about=about('mode')),
              field('activity_boolean', 1032, 212, 8, mode=1, value=1, about=about('Activity')), *turned, *moved]
    owned = [dict(to='$s:'+at(name), seen=0) for name in ('shown', 'axis', 'radius')]
    links = [['_FtrList', dict(place=0, entries=owned)], ['ftype', dict(described=RADIUS, number=4)], ['elts', one('$s:'+circle)],
             ['blocs', one('$s:'+circle)], ['values', dict(place=0, entries=[dict(to='$s:'+at('radius'), seen='$i:'+at('radius'))])],
             ['father', '$s:'+circle], ['CstAttr_Dimension', '$s:'+at('shown')], ['CstAttr_DimensionAxis', '$s:'+at('axis')]]
    # Where the number of the dimension stands on the screen, in mm.
    display = [[name, 6, x] for name, x in (('vertical_callout_offset', 0), ('center_offset', 0), ('vertical_offset', drawn+10.))]
    constraint = dict(lead=0, first=0, flag=8, kind='ConstraintDYS', role='ConstraintDYS', serial=of, stamp='$t:'+at('constraint'), extra=2 if k else 1,
                      ident='$i:'+at('constraint'), changed='$c', made='$c', mark=3, type='ConstraintDYS', fields=fields, closing='$u:'+at('constraint'),
                      link=dict(head=84, owner='$s:sketch', position='$s:part', links=links), display=display)
    return {at('radius'): value, at('constraint'): constraint, at('shown'): marks[0], at('axis'): marks[1]}


def events(identity, offsets, made):
    """({row: when it opened}, {row: when it closed}), as CATIA counts them.

    The empty part is made in the second of its origin, and the numbers of its rows are those of the template. Sketch and
    Pad come in the second of the save. Each row opens when it is made. At the end it closes again, in the order of the
    identifiers: contents first, then Pad, Solid, body, properties and part."""
    first, late = 1_000_000_000, 1_000_000_000+SECOND*identity.elapsed
    opened = {x: first+(offsets[x][1] or 0) for x in empty192.BASE if x in offsets}
    closed = {x: first+offsets[x][2] for x in empty192.BASE if x in offsets and offsets[x][2] is not None}
    n = late+100
    for label in ORDER:
        if label not in empty192.BASE and label not in ('handle1', 'handle2'):
            if made[label].get('closing'):
                closed[label], n = n, n+1
            opened[label], n = n, n+1
    for label in LATE:
        if made[label].get('closing') and label not in ('circle', 'circle 2'):
            closed[label], n = n, n+1
            if label in ONCE:
                opened[label], n = n, n+1
    demand(n-late < SECOND and n < 1 << 32, 'too many events')
    return opened, closed


def rows(outer, inner, height, identity=None, name='Ring', active=True):
    """The whole specification as rows of tools.empty192, up to date, with its planes hidden. `active`: is the Pad switched on."""
    identity = identity or given()
    t = empty192.template()
    _, made = empty192.assemble(t, 'xy', True, True, 'HybridBody', False)
    now, base = identity.epoch+identity.elapsed, 20000
    made['circle 2'] = json.loads(json.dumps(made['circle']).replace('$s:circle', '$s:circle 2').replace('$i:circle', '$i:circle 2')
                                  .replace(':circle"', ':circle 2"'))
    made['circle 2'].update(extra=2)
    for circle, k, r in (('circle', '', outer), ('circle 2', ' 2', inner)):
        made.update(radius(k, circle, r))
        for f in made[circle]['fields']:
            f['value'] = {'DataBloc': [0, 0, 0, plain_number(r), 0, tau, 1], 'ReportName': [2 if k else 1]}.get(f['name'], f.get('value'))
            if f['value'] is None:
                f.pop('value')
    entry = lambda label, seen=0: dict(to='$s:'+label, seen=seen)
    links = empty192.links_of(made['sketch'])
    links['_FtrList']['entries'] = [entry(x) for x in ('solver', 'support', 'circle', 'constraint', 'circle 2', 'constraint 2')]
    links['bloc_children']['entries'] = [entry('circle'), entry('circle 2')]
    solver = made['solver']
    for f in solver['fields']:
        if f['name'] == 'Constraints':
            f.pop('mode')
            f['seen'] = '$i:constraint 2'
    solver['link']['links'].insert(0, ['Constraints', dict(place=0, entries=[entry(x, '$i:'+x) for x in ('constraint', 'constraint 2')])])
    for plane in ('xy', 'yz', 'zx'):
        made[plane]['display'].insert(0, list(HIDDEN))
    # What a part has once its first Pad is made: the last entries of the dialogue, and when something was hidden.
    plain = lambda name, seen, kind, **more: dict(name=name, seen=seen, marker=192, type=kind, tag='', **more)
    made['bag']['fields'] = [plain(name, 1, 7, value=plain_number(x)) for name, x in
                             (('Prism_EndLimit_Length', height), ('Prism_ThickThin1', 1), ('Prism_ThickThin2', 0))]+[plain('CreationRelease', 0, 28)]
    for label in ('part', 'body'):
        made[label]['fields'].append(plain('ShowNoShowStamp', COUNTS[label, 'ShowNoShowStamp'], 28, value=now))
    place = {name: i for i, name in enumerate(('fixed', 'Type', 'NO_MODIFY', 'FromExternalSpecification', 'TypeObject', 'Activity', 'Position'))}
    for label in ('xy', 'yz', 'zx'):        # no rule for the order is known. This one is that of four of five public rings of R21
        made[label]['fields'].sort(key=lambda f: place.get(f['name'], len(place)))
    for label in ('pad', 'solid'):
        fields = made[label]['fields']
        at = [next(i for i, f in enumerate(fields) if f['name'] == x) for x in ('NewActivity', 'FromExternalSpecification')]
        fields.insert(at[0], fields.pop(at[1]))
    for (label, field), n in COUNTS.items():
        next(f for f in made[label]['fields'] if f['name'] == field)['seen'] = n
    if not active:                          # as in A8: the switch is at 0 and was set once more. Nothing waits for an update
        switch = next(f for f in made['pad']['fields'] if f['name'] == 'NewActivity')
        switch.update(value=0, seen=int(switch['seen'].removeprefix('$n:'))+1)
    values = {'$name': name, '$g': [0, 73], '$c': now, '$c:?': now, '$v:LastReportName': 2, '$v:Rev': 0, '$v:first.length': plain_number(height),
              '$v:second.length': 0}
    late = {label: base+21+n for n, label in enumerate(x for x in LATE if made[x]['ident'])}
    opened, closed = events(identity, t['offsets'], made)
    for i, label in enumerate(ORDER):
        ident, early = (t['offsets'].get(label) or [None])[0], label in empty192.BASE
        values.update({'$s:'+label: i+1, '$i:'+label: late.get(label, base+(ident or 0)), '$c:'+label: now, '$m:'+label: identity.epoch if early else now,
                       '$t:'+label: [opened[label], 0], '$u:'+label: [closed.get(label, 0), 0]})
    values.update({'$c:catalog': identity.epoch, '$t:catalog': identity.uid(0x52).hex()})
    slots = dict(t['slots']['pad'])
    values['$v:catalogLinks'] = [[n, 0] for n in slots.pop('links')]
    out = []
    for label in ORDER:
        out.append(empty192.fill(made[label], values))
    table, place = [], {}
    for o in out:                           # the types in the order of first use, each with the place of its catalogue
        kind = o.pop('type')
        if kind and kind not in place:
            table.append([slots[CATALOG.get(kind) or empty192.CATALOG_OF[kind]], {**t['types'], **TYPES}[kind]])
            place[kind] = len(table)
        o['tag'] = place[kind] if kind else empty192.NONE
        if kind:
            o['link']['tag'] = place[kind]
    return dict(form=t['form'], built=t['built'], level=t['level'], more='', types=table, count=len(out), rows=out)


def given(epoch=1600000000, nonce=0x1232):
    """One fixed origin, so that the same call gives the same bytes."""
    return Identity(epoch, nonce)


def form(built=True, layout='general', off=False):
    """Which of the files it is."""
    demand(layout in ('general', 'native'), 'no such layout')
    return 'off' if off else layout if built else 'pending'


def own(outer, inner, height, kind='general'):
    """An origin for each file, from its form and its sizes. CATIA takes two files of one origin for one document."""
    return given(nonce=crc32(f'H232 {kind} {float(outer)} {float(inner)} {float(height)}'.encode()))


# ---------------------------------------------------------------- the solid

def ring(outer, inner, height):
    """The ring as plain data for body232. Both halves of each wall, outer wall first, then bottom and top."""
    points, edges, faces = {}, {}, []
    for wall, r in (('outer', outer), ('inner', inner)):
        for z, end in ((0., 'low'), (float(height), 'high')):
            circle = body232.Arc((0., 0., z), UP, float(r))
            points[wall, end, 0], points[wall, end, 1] = (float(r), 0., z), (-float(r), 0., z)
            for i in (0, 1):
                edges[wall, end, 'half', i] = body232.Edge((wall, end, i), (wall, end, 1-i), circle)
        for i in (0, 1):
            edges[wall, 'up', i] = body232.Edge((wall, 'low', i), (wall, 'high', i), None)
    for wall, r in (('outer', outer), ('inner', inner)):
        for i in (0, 1) if wall == 'outer' else (1, 0):
            loop = [((wall, 'low', 'half', i), True), ((wall, 'up', 1-i), True), ((wall, 'high', 'half', i), False), ((wall, 'up', i), False)]
            if wall == 'inner':
                loop = [(e, not way) for e, way in reversed(loop)]
            faces.append((body232.cylinder((0., 0., 0.), UP, float(r), wall == 'outer'), [loop]))
    for z, end, way in ((0., 'low', -1.), (float(height), 'high', 1.)):
        against = lambda wall, left: [((wall, end, 'half', i), left) for i in ((0, 1) if left else (1, 0))]
        faces.append((body232.plane((0., 0., z), (0., 0., way)), [against('outer', way > 0), against('inner', way < 0)]))
    return body232.Body(points, edges, faces)


def outline(j, radii):
    """One outline of several full circles on the sketch plane: each a wire of two halves, under one group."""
    for k, r in enumerate(radii):
        n = f'{k} '
        j.add(n+'circle', CIRCLE, ['supportplane'], struct.pack('<5dBd', 0., 0., r, 0., tau*r, 1, 0.))
        if not k:
            far = max(radii)+MARGIN
            group(j, 'outline', '0 wire', bbox=struct.pack('<6f', -far, far, -far, far, -MARGIN, MARGIN), terminal=b'\xff\xff')
            # One group of several wires. `group` of cgm_pad counts one.
            last = j.items[-1]
            j.items[-1] = replace(last, refs=tuple(f'{i} wire' for i in range(len(radii))), data=LE(len(radii))+last.data[4:])
        j.add(n+'wire', WIRE, [n+'half 0', n+'half 1'], b'\x82'+struct.pack('<6H', 1, 1, 1, 1, 1, 3), counted=True, step=2 if k else 1)
        j.add(n+'map', MAP, [n+'circle'], b'\x0f'+doubles(0., tau*r), counted=True)
        for i in range(3):
            j.add(f'{n}station {i}', STATION, [n+'map', n+'circle'], struct.pack('<dI', i*pi*r, 1)*2, counted=True)
        j.add(n+'roster 0', POINT, [n+'station 0', n+'station 2'], counted=True)
        j.add(n+'roster 1', POINT, [n+'station 1'], counted=True)
        for i in (0, 1):
            j.add(f'{n}corner {i}', VERTEX, [f'{n}roster {i}'], b'\0')
        for i in (0, 1):
            j.add(f'{n}half {i}', EDGE, [f'{n}corner {i}', f'{n}corner {1-i}', f'{n}station {i}', f'{n}station {i+1}'], b'\1')


def foundation(radii):
    """The three reference planes, the plane of the sketch, its axes and its outline, as in the public rings."""
    j = Journal()
    for name, zero in (('xy', 0xee), ('yz', 0xdd), ('zx', 0xf3)):
        support(j, name, zero)
    support(j, 'support', 0xee, step=67)
    axes(j)
    outline(j, radii)
    return j


def native(j, outer, inner, height, first='outer', apart=False):
    """The solid in the order of the public rings. The bottom lies on the plane and the circles of the sketch.

    `first` is the circle that was drawn first. `apart`: the bottom has a plane and circles of its own, as in a Pad
    that grows both ways. Both are for the comparison with public rings."""
    z, h = height/2, float(height)
    drawn_ = {first: '0 circle', 'inner' if first == 'outer' else 'outer': '1 circle'}
    walls, halves = [('a', outer, drawn_['outer']), ('b', inner, drawn_['inner'])], dict(a=(0, 1), b=(1, 0))
    ground = 'ground' if apart else 'supportplane'
    if apart:
        walls = [(w, r, w+' foot') for w, r, _ in walls]
    box = body232.extent(ring(outer, inner, height), [])
    box = struct.pack('<6f', *(x for lo, hi in box for x in (lo-.1, hi+.1)))
    far = j.items[-1].tag
    group(j, 'tool', 'volume', bbox=box, step=488-far if far < 488 else 1)
    j.add('volume', 0x65, ['region'], struct.pack('<IH', 1, 3), counted=True, step=14)
    j.add('region', 0x60, ['shell'], counted=True)
    j.add('shell', 0x61, ['a 0', 'a 1', 'b 1', 'b 0', 'low', 'high'], b'\xc1\x01\xff\xff', counted=True)
    for w, _, _ in walls:
        # Each half wall: an edge up at either end, the half circles below and above. The first half brings both edges up.
        for n, i in enumerate(halves[w]):
            j.add(f'{w} {i}', 0x5f, [w+' surface', f'{w} loop {i}'], b'\1\0', counted=True)
            for m, c in enumerate((i, 1-i) if not n else ()):
                j.add(f'{w} up {c}', EDGE, [f'{w} low {c}', f'{w} high {c}', f'{w} up {c} low', f'{w} up {c} high'], b'\x21', step=1 if m else 2)
                for end in ('low', 'high'):
                    j.add(f'{w} {end} {c}', VERTEX, [f'{w} {end} {c} roster'], b'\0')
            for end in ('low', 'high'):
                j.add(f'{w} {end} half {i}', EDGE, [f'{w} {end} {i}', f'{w} {end} {1-i}', f'{w} {end} station {i}', f'{w} {end} station {i+1}'],
                      b'\x21', step=2 if n and end == 'low' else 1)
            j.add(f'{w} loop {i}', 0x62, [f'{w} line {i}', f'{w} up {i}', w+' under', f'{w} low half {i}', f'{w} line {i+1}', f'{w} up {1-i}',
                  w+' over', f'{w} high half {i}', w+' surface'], b'\x84\x41\xfa\x05\0\0', counted=True)
    for end, surface in (('low', ground), ('high', 'top')):
        j.add(end, 0x5f, [surface, end+' a', end+' b'], b'\1\0', counted=True)
        for w, _, circle in walls:
            curve = circle if end == 'low' else w+' rim'
            j.add(f'{end} {w}', 0x62, [curve, f'{w} {end} half {halves[w][0]}', curve, f'{w} {end} half {halves[w][1]}', surface],
                  b'\x82\x41\x3f\0\0' if w == 'a' else b'\x82\x50\x12\0\0', counted=True)
    for w, r, _ in walls:
        j.add(w+' surface', 0x28, data=struct.pack('<3dB7dB', 0., 0., z, 0x2e, 1., 1., r, 0., tau*r, -z, z, 7))
    if apart:
        j.add(ground, 0x27, data=struct.pack('<3dB2d', 0., 0., 0., 0xee, 1., 1.))
    j.add('top', 0x27, data=struct.pack('<3dB2d', 0., 0., h, 0xee, 1., 1.))
    for w, r, _ in walls:
        for n in (0, 2, 1):
            j.add(f'{w} line {n}', 0x18, [w+' surface'], struct.pack('<H3d', 1, n*pi*r, -z, z))

    def both(name, refs, a, b, c, d, slack):
        """Two chart curves of one edge with one parameter, and how far apart they are."""
        data = struct.pack('<BH6d', 10, 1, a, b, slack, c, d, slack) if slack else struct.pack('<BH5d', 11, 1, a, b, slack, c, d)
        j.add(name, MAP, refs, data, counted=True)
    for w, r, _ in walls:
        both(w+' seam', [f'{w} line 0', f'{w} line 2'], -1e7, 1e7, -z, z, abs(r*sin(tau)))
        j.add(w+' back', MAP, [f'{w} line 1'], b'\x0f'+doubles(-z, z), counted=True)
    for name, v in ((' under', -z), (' over', z)):
        for w, r, _ in walls:
            j.add(w+name, 0x18, [w+' surface'], struct.pack('<H3d', 2, v, 0., pi*r))
    for w, r, circle in walls*apart:
        j.add(circle, CIRCLE, [ground], struct.pack('<5dBd', 0., 0., r, 0., tau*r, 1, 0.))
    for w, r, _ in walls:
        j.add(w+' rim', CIRCLE, ['top'], struct.pack('<5dBd', 0., 0., r, 0., tau*r, 1, 0.))
    for end, name in (('low', ' under'), ('high', ' over')):
        for w, r, circle in walls:
            both(f'{w} {end} map', [w+name, circle if end == 'low' else w+' rim'], 0., tau*r, 0., tau*r, 0.)
    for end, v in (('low', -z), ('high', z)):
        for w, r, circle in walls:
            curve = circle if end == 'low' else w+' rim'

            def station(n):
                j.add(f'{w} {end} station {n}', STATION, [f'{w} {end} map', curve], struct.pack('<dI', n*pi*r, 1)*2, counted=True)
            station(0)
            station(2)
            j.add(f'{w} up 0 {end}', STATION, [w+' seam', f'{w} line 0'], struct.pack('<dI', v, 1)*2, counted=True)
            station(1)
            j.add(f'{w} up 1 {end}', STATION, [w+' back', f'{w} line 1'], struct.pack('<dI', v, 1)*2, counted=True)
    for end in ('low', 'high'):
        for w, _, _ in walls:
            j.add(f'{w} {end} 0 roster', POINT, [f'{w} {end} station 0', f'{w} {end} station 2', f'{w} up 0 {end}'], counted=True)
            j.add(f'{w} {end} 1 roster', POINT, [f'{w} {end} station 1', f'{w} up 1 {end}'], counted=True)
    group(j, 'solid', 'volume', bbox=box, terminal=b'\xff\xff')


def envelope(records, number, last, shown, epoch, uid):
    """The stream around the records: version, their number, the shown bodies, the last tag, the tolerances."""
    compact = body232.count            # leaves out a zero byte, as the references of the records do
    foot = b'\x80'+compact(last)+LE(epoch)+struct.pack('<6d', .001, 1e6, .001, 1e7, .0087266463, .0001)
    foot += b'\x95\x95'+uid+compact(4074)+SHORT(0)+(b'\1'+LE(1)+b'\x80')*2
    head = blob(b'2011Spring@3ds.com')*2+b'\xb5\x77'+compact(number)+compact(len(shown))+b''.join(map(compact, shown))
    return b'\1'+blob(head+X('1700a8067a')+LE(len(foot)-12)+LE(len(records))+records+foot)


def solid(outer, inner, height, identity, layout='general', built=True):
    """CGMGeom, the tags that history and display need, and the names of the records."""
    j = foundation((outer, inner))
    tags, made, tail = dict(j.ids), None, b''
    number, last = len(j.items), j.items[-1].tag
    if built and layout == 'native':
        native(j, outer, inner, height)
        tags, number, last = dict(j.ids), len(j.items), j.items[-1].tag
        edges = {('outer', 'up', i): tags[f'a up {i}'] for i in (0, 1)} | {('inner', 'up', i): tags[f'b up {i}'] for i in (0, 1)}
        points = {}
        for wall, w in (('outer', 'a'), ('inner', 'b')):
            for end in ('low', 'high'):
                for i in (0, 1):
                    edges[wall, end, 'half', i], points[wall, end, i] = tags[f'{w} {end} half {i}'], tags[f'{w} {end} {i}']
        made = display232.Tags(tags['solid'], tuple(tags[x] for x in ('a 0', 'a 1', 'b 1', 'b 0', 'low', 'high')), edges, points, (1, 1, -1, -1, -1, 1))
    elif built:
        written = body232.write(ring(outer, inner, height)).after(last)
        tags.update(tool=written.group, volume=written.solid)
        # The result of the Pad and that of the solid so far are two groups on one volume.
        box = b''.join(struct.pack('<2f', lo-body232.MARGIN, hi+body232.MARGIN) for lo, hi in body232.extent(ring(outer, inner, height), []))
        last += written.count+1
        again = b'\x81'+scalar(last-written.solid)+struct.pack('<IB', 1, 1)+box+b'\xff\xff'
        tail = written.records+bytes([0xb2, 0x13, brep206.BODY, len(again)])+scalar(1)+again
        number += written.count+1
        tags['solid'] = last
        made = display232.Tags(last, written.faces, written.edges, written.points, written.sides)
    stamp = identity.epoch+identity.elapsed
    shown = [tags['solid']] if built else []
    return envelope(j.encode()+tail, number, last, shown, stamp, replace(identity, epoch=stamp).uid(0x100)), tags, made


# ---------------------------------------------------------------- history and the lists beside it

def history(serial, tags, made, identity):
    """CATMFBRP: five results for planes and sketch plane, three for its axes, the outline, then tool and solid.

    Keys and gaps are those of the public ring of R21 with the fewest edits."""
    out, cells = [], []

    def result(key, of, group_, names, sources=None, inputs=(), shown=False, extra=(), tick=0, kept=None):
        """names: [(tag, name or None)] of its cells, which get the numbers behind the key."""
        own = list(range(key+1, key+1+len(names)))
        for n, (tag, name) in zip(own, names):
            source = (sources or {}).get(tag, ())
            label = b'' if name is None else LE(1)+str(name).encode()
            row = LE(key)+SHORT(len(source))+b''.join(map(LE, source))+b'\0'+SHORT(len(label))+label+SHORT(0)+bytes([made is not None and key == 53])
            row += SHORT(len(extra))+b''.join(map(LE, extra))+SHORT(1)+SHORT(4)+LE(tag)+b'\0'
            cells.append(SHORT(3)+LE(n)+LE(len(row))+row)
        listed = kept or own
        row = b'\0'+struct.pack('<IIHIB', identity.epoch+(key > 20)*identity.elapsed, 10000*len(out)+10000, 4, of, shown)
        row += LE(len(listed))+b''.join(map(LE, listed))+SHORT(0)+SHORT(1)+SHORT(4)+LE(group_)+SHORT(len(inputs))+b''.join(map(LE, inputs))+LE(0)
        out.append(SHORT(2)+LE(key)+LE(len(row))+row)
        return own
    for key, plane, of in ((2, 'xy', 'xy'), (8, 'yz', 'yz'), (14, 'zx', 'zx'), (32, 'support', 'support')):
        result(key, serial[of], tags[plane+'body'], [(tags[plane+'face'], None)]+[(tags[f'{plane}e{i}'], i+2) for i in range(4)])
    result(38, serial['origin'], tags['origin_body'], [(tags['origin_vertex'], None)])
    for key, axis, of in ((40, 'u', 'h'), (44, 'v', 'v')):
        result(key, serial[of], tags[axis+'body'], [(tags[axis+'edge'], None), (tags[axis+'vertexa'], 2), (tags[axis+'vertexb'], 3)])
    halves = result(48, serial['sketch'], tags['outline'], [(tags[f'{k} half {i}'], k+1) for k in (0, 1) for i in (0, 1)])
    last, rest = 48, []
    if made is not None:
        # Side faces come from the half circles they stand on. Top and bottom come from nothing and have numbers of their own.
        a0, a1, b1, b0, low, high = made.faces
        sources = {a0: halves[:1], a1: halves[1:2], b0: halves[2:3], b1: halves[3:]}
        names = sorted([(high, 2), (low, 1)]+[(t, 0) for t in sources], reverse=True)
        own = result(53, serial['pad'], tags['tool'], names, sources, (48,), extra=(61,))
        result(60, serial['solid'], tags['solid'], [], inputs=(53,), shown=True, kept=own)
        last = 60
        text = str(serial['pad']).encode()
        row = SHORT(1)+SHORT(4)+LE(3)+LE(1)+SHORT(len(text))+text
        rest = [SHORT(5)+LE(61)+LE(len(row))+row]
    first = SHORT(1)+SHORT(4)+LE(14)+LE(1)+SHORT(1)+b'0'
    rest = [SHORT(5)+LE(1)+LE(len(first))+first, *rest]
    return SHORT(13)+b'\1'+LE(last if made is not None else 0)+LE(len(out))+b''.join(out)+LE(len(cells))+b''.join(cells) + \
        LE(0)+LE(len(rest))+b''.join(rest)+SHORT(1)+LE(1)+LE(0)


def modes(serial, ident):
    """CATBRepModeContainer: who is current, the bodies with their solid, every row that can be shown, and the sketch."""
    of = lambda row: ident.get(row, -1)
    parts, listed = [serial['part'], serial['body']], [serial[x] for x in ('xy', 'yz', 'zx', 'solid')]
    listed += [-1, serial['pad'], -1, -1, -1, serial['sketch'], -1]
    body, curves = serial['body'], [serial['circle'], serial['circle 2']]
    heads = [[2, 2, 0, serial['pad']], parts, [-1, serial['solid']], [-1, -1], [-1, -1], [of(s) for s in parts+listed], listed,
             [-1]*5+[body, body, -1, -1, body, body]]
    tables = [[serial['sketch']], [of(serial['support'])], [serial['support']], [2], [1, 2], [of(s) for s in curves], curves]
    line = lambda v: struct.pack(f'<I{len(v)}i', len(v), *v)
    return b''.join(map(line, heads))+LE(len(tables))+b''.join(map(line, tables))


def drawn(outer, inner, height):
    """The mesh of display232, with top and bottom as a band from rim to rim. The cut by ears there is long, thin and slow."""
    mesh = display232.mesh(ring(outer, inner, height), flat=False)
    faces = list(mesh.faces)
    for k, (end, z) in enumerate((('low', 0.), ('high', float(height))), 4):
        angle = lambda p: round(atan2(p[1], p[0]) % tau, 6) % round(tau, 6)
        rims = [sorted({tuple(p) for i in (0, 1) for p in mesh.lines[wall, end, 'half', i].points}, key=angle) for wall in ('outer', 'inner')]
        at, found = [0, 0], []
        turns = [[angle(p) for p in rim]+[tau] for rim in rims]
        while at[0] < len(rims[0]) or at[1] < len(rims[1]):
            # Go on along the rim whose next point comes first.
            on = 0 if at[0] < len(rims[0]) and (at[1] == len(rims[1]) or turns[0][at[0]+1] <= turns[1][at[1]+1]) else 1
            here = [rim[i % len(rim)] for rim, i in zip(rims, at)]
            at[on] += 1
            t = [here[0], rims[on][at[on] % len(rims[on])], here[1]]
            found.append(tuple((p, None) for p in (t if end == 'high' else reversed(t))))
        faces[k] = mesh.faces[k]._replace(triangles=found)
    return mesh._replace(faces=faces)


def strips(f):
    """The same face with its triangles in strips. Flat public faces have at most a few single ones, and a second reader
    of this repository, catpart-parser, passes over flat faces that have many."""
    left, runs, row, single = {}, [], [], []
    rest = len(f['ranks'])//3
    for t in (f['ranks'][i:i+3] for i in range(0, len(f['ranks']), 3)):
        for i in range(3):
            left[t[i], t[(i+1) % 3]] = t[(i+2) % 3]

    def walk(a, b):
        out, used = [a, b], set()
        while True:
            edge = (out[-2], out[-1]) if len(out) % 2 == 0 else (out[-1], out[-2])
            c = left.get(edge)
            tri = None if c is None else frozenset((*edge, c))
            if c is None or tri in used:
                return out, used
            out.append(c)
            used.add(tri)
    while left:
        best, used = [], set()
        for a, b in sorted(left):
            found = walk(a, b)
            if len(found[0]) > len(best):
                best, used = found
            if len(used) == rest:           # one strip holds all that is left
                break
        rest -= len(used)
        left = {e: c for e, c in left.items() if frozenset((*e, c)) not in used}
        if len(best) > 3:
            runs.append((2, len(best)))
            row += best
        else:
            single += best
    how = {1: len(single)//3, 2: len(runs)}
    how = {bit: n for bit, n in how.items() if n}
    return dict(f, kind=0x40 | sum(how) | f['kind'] & 8, how=how, runs=runs, ranks=single+row)


def display(made, outer, inner, height, serial, identity):
    """CATCGRCont. The mesh hangs on the feature, and its faces, edges and corners carry the tags of the body."""
    ticks = (identity.epoch+identity.elapsed+11644473600)*10_000_000
    path = (serial['part'], serial['body'], serial['pad'])
    if made is not None:
        streams = display232.write([(drawn(outer, inner, height), made, path)])
        _, a, b = display232.spans(streams['scene'])[0]
        old = streams['scene'][a:b]
        block = display232.decode_block(old)
        new = display232.encode_block(dict(block, faces=[strips(f) for f in block['faces']]))
        demand(streams['scene'][a-4:a] == LE(len(old)+4), 'length of the mesh')
        scene = streams['scene'][:a-4]+LE(len(new)+4)+new+streams['scene'][b:]
        streams['scene'] = scene[:2]+LE(len(scene)-2)+scene[6:]
        return display232.container(streams, replace(identity, epoch=identity.epoch+identity.elapsed), ticks)
    from catre.display import pack_components
    from catre.empty_display import _children, _node
    nothing = struct.pack('<5f', 1., 0., 0., 0., 0.)
    data = b'\0'+_node(path[0], False, nothing)+_children(1)+bytes((0, 0x62, 0))+_node(path[1], False, nothing)+_children(1)
    data += bytes((0, 0x62, 0))+_node(path[2], False, nothing)+_children(0)+struct.pack('<f', 1.)
    zero = ((0., 0., 0.),)*2
    whole = pack_components((zero, b'\xa3\xff'+LE(len(data)+4)+data, b'\0'), identity, ticks)
    from catre.check_document import read_regions
    r = read_regions(whole)
    entries = [Entry(v.name, v.parent, v.payload if v.kind == 2 else None, v.marker) for v in r.values() if v.name != 'SurfacicReps']
    return pack(entries, r[2].name, ticks, nested=True)


# ---------------------------------------------------------------- what stands around the streams

def catalogue(name, doc):
    """CATDocumentProperty: a place for the catalogue of every type, and how often it is used."""
    used = Counter()
    for o in doc['rows']:
        if o['tag'] != empty192.NONE:
            used[doc['types'][o['tag']-1][0]] += 2+(o['kind'] == 'ConstraintDYS')
    places = [(symbol(0, b'CATPart', name.encode('ascii')), 0)]
    places += [(symbol(i, b'feat', (family+'.feat').encode()), used[i] if n is None else n) for i, (family, n) in enumerate(SYMBOLS, 1)]
    demand(set(used) <= set(range(len(places))), 'a type without a place')
    data = REGISTRATION+string(b'CATDocumentProperty')+X('800100000000220200000022')+LE(len(places)-1)
    for i, (raw, n) in enumerate(places):
        data += (b'\0'+string(b'CATSymbolProperty') if not i else b'')+X('e002000000002202000000')
        data += (b'\0'+string(b'CATOctetArray') if not i else b'')+X('e0030000000022')+LE(len(raw))
        data += b''.join(b';\1'+bytes([u]) for u in raw)+X('9f2200000000220000000023')+LE(n)+b'!'+SHORT(int(i == 5))+b'!\0\0\x9f'
    return data+b''.join(b'$'+LE(i) for i in range(1, len(places)))+FIN


def picture(outer, inner, height, built=True):
    """CATPreview: the ring from above at an angle, or the bare ground."""
    from catre import preview
    w, h, n = preview.WIDTH, preview.HEIGHT, 3
    k, tilt = .5**.5, .5                    # a level circle of radius r is an ellipse of half axes r and r/2 here
    scale = .8*min(w/(2*outer), h/(2*outer*tilt+height*k*1.2))
    up = height*k*1.2*scale

    def colour(x, y):
        high, low = (((x/scale)**2+((y+s*up/2)/tilt/scale)**2)**.5 for s in (1, -1))
        edge = 1./scale
        if abs(high-outer) < edge or abs(high-inner) < edge:
            return preview.OUTLINE
        if inner < high < outer:
            return preview.TOP
        if high <= inner:                   # into the bore: its wall, and the ground where one sees through
            return preview.BACKGROUND if low < inner else preview.LEFT
        side = abs(x) < outer*scale and -up/2 < y < up/2 or low < outer
        return (preview.RIGHT if x > 0 else preview.LEFT) if side else preview.BACKGROUND
    pixels = []
    for y in range(h):
        for x in range(w):
            dots = [colour(x+(a+.5)/n-w/2, y+(b+.5)/n-h/2) if built else preview.BACKGROUND for a in range(n) for b in range(n)]
            pixels.append(tuple(round(sum(c)/len(dots)) for c in zip(*dots)))
    return bytes(4)+preview.jpeg(pixels, w, h)


def document(streams, identity):
    """The file: every stream with its directory, its identifier and its properties."""
    from catre.document import Container, records, tolerances
    a, stamp = identity, identity.epoch+identity.elapsed
    later = replace(a, epoch=stamp)         # CATIA makes the display anew at each save
    uid = lambda kind, slot: (later if kind == 'CATCGRCont' else a).uid(slot)
    index, data = records([Container(kind, parent, uid(kind, slot)) for kind, parent, slot in CONTAINERS])
    options, sizes = project_options()
    root = '.'+''.join(LE(v).hex() for v in (0x56c00008, a.nonce, a.epoch, 0x3b))
    out = [Entry(root, 1), Entry('CATIA1', 2), Entry('Format', 3, struct.pack('<6I', 0x01acf45e, 1, 240, 2, 2, 22)),
           Entry('GesToler', 3, tolerances(index, data)), Entry('Indexe', 3, index), Entry('Data', 3, data), Entry('Project', 3, options),
           Entry('ProjectHeader', 3, sizes), Entry('TimeStamp', 3, X('cd020204040301'))]
    from catre.properties import flag_set
    for kind, _, slot in CONTAINERS[2:]:
        label, up = (later if kind == 'CATCGRCont' else a).label(slot), len(out)+2
        meta = storage(kind, kind, [uid(kind, slot)])
        if len(kind) == 8:                  # a word of eight letters has a short form of its own
            meta = meta.replace(b'4\x08'+kind.encode(), b' '+kind.encode())
        out += [Entry(label, 3), Entry('Cont_'+label, up, streams[kind]), Entry('CATStorageProperty', up, meta, 3)]
        if kind in ('CATProdCont', 'CATPrtCont', 'CATSeeBodyCont'):
            out.append(Entry('CATPropertySets', up, see_flags() if kind == 'CATSeeBodyCont' else flag_set(kind == 'CATPrtCont'), 3))
    out += [Entry('CATStorageProperty', 3, storage('CATPart', 'CATPart', [bytes(16), a.uid(0x3d)]), 3),
            Entry('CATDocumentProperty', 3, streams['CATDocumentProperty'], 3), Entry('CATPropertySets', 3, summary(stamp), 3),
            Entry('CATPreview', 3, streams['CATPreview'], 5), Entry('CATStorageProperty', 2, storage('CATIA', '', [bytes(16)]), 3)]
    return pack(out, root, (stamp+11644473600)*10_000_000)


def named(stream, name):
    """The product node with the number of this part in place of `Part1`. Its words stand at the end of the stream."""
    from catre.product import WORDS
    old = dictionary(list(WORDS))
    demand(stream.endswith(old) and WORDS.count('Part1') == 1, 'words of the product')
    return stream[:-len(old)]+dictionary([name if w == 'Part1' else w for w in WORDS])


def sized(outer, inner, height):
    """One rule for every form, so that the files of one size exist together or not at all."""
    for x in (outer, inner, height):
        demand(type(x) in (int, float) and SMALLEST <= x <= LARGEST, f'a size from {SMALLEST:g} to {LARGEST:g} mm')
    demand(outer-inner >= SMALLEST*(1-1e-9), f'the inner radius has to be smaller by {SMALLEST:g} mm')


def parts(outer, inner, height, built=True, layout='general', identity=None, name=None, off=False):
    """Every stream of the part by its name."""
    sized(outer, inner, height)
    kind = form(built, layout, off)
    built, name = built and not off, name or FORMS[kind]
    identity = identity or own(outer, inner, height, kind)
    doc = rows(outer, inner, height, identity, name, not off)
    serial = {label: n for n, label in enumerate(ORDER, 1)}
    part = next(o['ident'] for o in doc['rows'] if o['kind'] == 'MechanicalPart')
    out = dict(CATPrtCont=empty192.write(doc), CATProdCont=named(product(identity, product_id=part+1), name), CATStdCont=layers(alternate=True))

    def fill(now):
        ident = {o['serial']: o['ident'] for o in doc['rows']}
        cgm, tags, made = solid(outer, inner, height, identity, layout, now)
        out.update(CGMGeom=cgm, CATMFBRP=history(serial, tags, made, identity), CATBRepModeContainer=modes(serial, ident),
                   CATSeeBodyCont=(LE(1)+LE(tags['solid']) if now else LE(0))+bytes(16), CATCGRCont=display(made, outer, inner, height, serial, identity),
                   CATDocumentProperty=catalogue(name+'.CATPart', doc), CATPreview=picture(outer, inner, height, now))
        return out
    if built or off:
        return fill(built)
    fill(True)
    out.update(pending(outer, inner, height, identity, out, serial['first.length'], name))
    doc = empty192.read(out['CATPrtCont'])
    return fill(False)


def write(outer=20, inner=12, height=30, built=True, *, layout='general', identity=None, name=None, off=False):
    """A whole CATPart. Two calls with the same arguments give the same bytes, two forms or sizes give two documents.

    built=False: the Pad waits for an update. off=True: the Pad is switched off, and nothing waits. Neither has a solid."""
    demand(name is None or name.isascii() and name.replace('_', '').isalnum(), 'a plain name')
    sized(outer, inner, height)
    identity = identity or own(outer, inner, height, form(built, layout, off))
    return document(parts(outer, inner, height, built, layout, identity, name, off), identity)


def pending(outer, inner, height, identity, streams, length, name):
    """Specification and product of the same tree, marked as CATIA marks them once the length of the Pad has changed (H-149).

    So every mark has a reason: the limit has not seen the length, the Pad not the limit, the body not the Pad."""
    from tools import pending149
    before = dict(streams, CATPrtCont=empty192.write(rows(outer, inner, height+1, identity, name)))
    part = pending149.Part(pending149.apply(document(before, identity), {length: float(height)}))
    doc = empty192.read(part.spec)
    for o in doc['rows']:
        if 'parameter' in o and o['parameter'].get('value') == 1:
            o['parameter']['value'] = 1     # one is never written in nine bytes
        for f in o['fields']:
            if f['name'] == 'Prism_EndLimit_Length':
                f['value'] = plain_number(height)
    return dict(CATPrtCont=empty192.write(doc), CATProdCont=part.product)


# ---------------------------------------------------------------- reading a ring

def names(doc):
    """serial -> what the row is in a ring. The words of empty192, and those of `radius`."""
    found, out = doc['rows'], empty192.base_labels(doc['rows'])
    by = {o['serial']: o for o in found}
    for o in found:
        out.update(empty192.sketch_labels(found, o['serial']) if o['kind'] == 'PRTSketch' else
                   empty192.pad_labels(found, o['serial']) if o['kind'] == 'Pad' else {})
    for k, circle in zip(('', ' 2'), (o['serial'] for o in found if o['kind'] == '2DCircle')):
        out[circle] = 'circle'+k
        for o in found:
            links = empty192.links_of(o)
            if o['kind'] == 'ConstraintDYS' and links.get('father') == circle and 'CstAttr_Dimension' in links:
                out.update({o['serial']: 'constraint'+k, links['CstAttr_Dimension']: 'shown'+k, links['CstAttr_DimensionAxis']: 'axis'+k,
                            links['values']['entries'][0]['to']: 'radius'+k})
    return {s: n for s, n in out.items() if s in by}


def sizes(doc):
    """(radii in the order drawn, by the circles; by their dimensions; height) as the rows say it."""
    label = names(doc)
    of = {label[o['serial']]: o for o in doc['rows'] if o['serial'] in label}
    demand({'circle', 'circle 2', 'first.length', 'second.length'} <= set(of), 'this part is no Pad from two circles')
    circles = [next(f['value'][3] for f in of[x]['fields'] if f['name'] == 'DataBloc') for x in ('circle', 'circle 2')]
    return circles, [of[x]['parameter']['value'] if x in of else None for x in ('radius', 'radius 2')], sum(of[x]['parameter']['value'] for x in ('first.length', 'second.length'))


def outlines(cgm, body):
    """The circles that the solid stream holds under the group of a sketch: [(radius, tags of the half circles)]."""
    book = brep206.walk(cgm).records
    out = []
    for w in brep206.refs(book[body])[0]:
        demand(book[w].kind == WIRE, 'an outline that is no wire')
        halves = brep206.refs(book[w])[0]
        found = set()
        for e in halves:
            # Two corners and two stations, in some parts a curve in space before them. One byte stands behind.
            stations = next(r for r, at in (brep206.refs(book[e], n) for n in (4, 5)) if at == len(book[e].data)-1)[-2:]
            found |= {brep206.refs(book[t])[0][1] for t in stations}
        demand(len(found) == 1 and book[min(found)].kind == CIRCLE, 'an outline that is not one circle')
        circle = book[min(found)]           # its plane, then x, y and the radius
        out.append((struct.unpack_from('<3d', circle.data, brep206.refs(circle, 1)[1]), tuple(halves)))
    return out


# ---------------------------------------------------------------- what any part has to say of itself

def containers(raw):
    """[(type, identifier by the name of its directory, identifiers in its CATStorageProperty, stream)] of the file."""
    from collections import defaultdict
    from tools import profile98
    inside, out = defaultdict(list), []
    for name, _, data, _, parent in profile98.entries(raw):
        inside[parent].append((name, data))
    for held in inside.values():
        body, about = [x for x in held if x[0].startswith('Cont_')], [d for n, d in held if n == 'CATStorageProperty']
        if body and about:
            uid = b''.join(int(x, 16).to_bytes(4, 'big') for x in body[0][0][5:].split('_'))
            out.append((profile98.storage_type(about[0]), uid, re.findall(rb';\x10(.{16})', about[0], re.S), body[0][1]))
    return out


def directory(data):
    """{identifier: type} of every container in the stream Data."""
    out, p = {}, 0
    while p < len(data):
        size, text = struct.unpack_from('<I', data, p+4)[0], struct.unpack_from('<I', data, p+36)[0]
        at = p+40+8*(text-1)
        demand(size > 0 and p+8*size <= len(data) and at+24 <= p+8*size, 'Data does not read')
        out[data[at+8:at+24]] = data[p+40:at].split(b'\0')[0].decode('latin1')
        p += 8*size
    return out


def attributes(blob):
    """({cell: numbers of its attributes}, {number: text}) of CATMFBRP. A text is None in rows of the other kind.

    The second is None where a table of imported names stands before those rows, which is not read."""
    from tools import built226
    of, cells, _, _, made_from, spots = built226.results(blob)
    u = lambda p, n: int.from_bytes(blob[p:p+n], 'little')
    on, text, wide, p = {}, {}, 1+(u(0, 2) >= 15), 11 if u(0, 2) >= 16 else 7
    for n in cells:
        q = spots['sources', n]+4*len(made_from[n][1])+1
        for _ in (0, 1):
            q += 2+u(q, 2)
        on[n] = struct.unpack_from(f'<{u(q+wide, 2)}I', blob, q+wide+2)
    for _ in (2, 3):
        count, p = u(p, 4), p+4
        for _ in range(count):
            p += 10+u(p+6, 4)
    if not u(p, 4):
        count, p = u(p+4, 4), p+8
        for _ in range(count):
            row = blob[p+10:p+10+u(p+6, 4)]
            said = row[14:] if row[:12] == SHORT(1)+SHORT(4)+LE(3)+LE(1) and len(row) == 14+int.from_bytes(row[12:14], 'little') else None
            text[u(p+2, 4)] = said.decode('latin1') if said is not None else None
            p += 10+u(p+6, 4)
        return on, text
    return on, None


def links(raw):
    """What the streams around specification and solid say of each other, for any part. Empty where nothing is found.

    The identifiers in Data, the container that the product names and the serial in an attribute hold in every public part of
    R21 that was read. How many parts of CATIA leave the others stands in formats/h232.md."""
    from tools import built226, pending149
    held, bad = containers(raw), []
    streams = {k: v[0] for k, v in built226.streams(raw).items()}
    kinds = {uid: kind for kind, uid, _, _ in held}
    known = directory(streams['Data'])
    bad += [f'Data has no {kind} with the identifier of its directory' for kind, uid, _, _ in held if known.get(uid) != kind]
    spec = [uid for uid, kind in kinds.items() if kind == 'CATPrtCont']
    if not any(uid in streams['CATProdCont'] for uid in spec):
        bad.append('the product names another container than the specification')
    bad += [f'the properties of {kind} hold another identifier' for kind, uid, said, _ in held if uid not in said]
    found = empty192.read(streams['CATPrtCont'], loose=True)['rows']
    part = next(o['ident'] for o in found if o['kind'] == 'MechanicalPart')
    _, node = pending149.product_node(streams['CATProdCont'])
    if node is not None and node != (part+1) % (1 << 32):
        bad.append('the product node has not the identifier behind that of the part')
    of, _, _, head, made_from, _ = built226.results(streams['CATMFBRP'])
    kind, owner = {o['serial']: o['kind'] for o in found}, {v['key']: s for s, all_ in of.items() for v in all_}
    shown = [v['key'] for all_ in of.values() for v in all_ if v['shown'] and kind.get(owner[v['key']]) == 'Solid']
    if head in owner and head not in shown:     # one that names nothing at all stands in K5.13, and CATIA took it
        bad.append('the head of the history is no shown solid')
    on, text = attributes(streams['CATMFBRP'])
    for n, said in (text or {}).items():
        rows_ = {owner.get(made_from[c][0]) for c, all_ in on.items() if n in all_}
        # Cells of a Solid keep the attribute of the feature that made them. So where a Solid is the only one, nothing follows.
        if said is not None and {kind.get(x) for x in rows_}-{'Solid'} and said not in map(str, rows_):
            bad.append('an attribute of faces holds the serial of another row')
    if text is not None and any(n not in text for all_ in on.values() for n in all_):
        bad.append('a face leads to an attribute that is not there')
    return bad


def marks(state):
    """The marks of waiting, for any part. `state` is that of unbuilt193. Empty where each has a reason.

    An open input makes its row stale, and has a reason: another identifier, or something stale behind it. In a part that
    waits no input is closed over something stale."""
    from tools.unbuilt193 import INPUT, MANY, ONE, SYNCED
    bad = []
    for s, o in state.objects.items():
        for f in o['fields']:
            if f['type'] not in (ONE, MANY) or f['mode'] is not None or not f['marker'] & INPUT or state.target(s, f['name'])[0] is None:
                continue
            why, what = state.reason(s, f['name']), f"{o['kind']} {s} {f['name']}"
            if f['marker'] & SYNCED:
                if state.pending and why == 'the target is stale':
                    bad.append(what+' has seen something that waits')
            elif not state.stale(s):
                bad.append(what+' is open in a row that does not wait')
            elif why is None:
                bad.append(what+' is open without a reason')
    return bad


def paired(blob, doc):
    """CATBRepModeContainer names bodies, and behind them the solid that each one has. That is never the Pad or another
    feature with a tool of its own, in 512 of 512 native parts of R21."""
    from tools.built226 import TOOL, vectors
    heads, kind = vectors(blob)[0], {o['serial']: o['kind'] for o in doc['rows']}
    bad = ['a body without a place for its solid']*(len(heads[1]) != len(heads[2]))
    return bad+[f'{kind.get(a)} {a} is paired with {kind[b]} {b} and not with its solid' for a, b in zip(heads[1], heads[2]) if kind.get(b) in TOOL]


def ages(blob, doc):
    """When the results of the history were made: a second, and behind it its millionths. The last one is the youngest, and
    some row is as young. Both hold in 512 of 512 native parts of R21."""
    from tools.built226 import results
    count, p = struct.unpack_from('<I', blob, 11 if blob[0] >= 16 else 7)[0], 15 if blob[0] >= 16 else 11
    results(blob)                               # raises where the rows do not read
    when = []
    for _ in range(count):
        when.append((struct.unpack_from('<I', blob, p+2)[0], struct.unpack_from('<II', blob, p+11)))
        p += 10+struct.unpack_from('<I', blob, p+6)[0]
    if not when:
        return []
    bad = ['the last result is older than one before it']*(max(when)[1] < max(x for _, x in when))
    return bad+['a result is younger than every row']*(max(x[0] for _, x in when) > max(o['changed'] for o in doc['rows']))


# Files of catalogues by the identifier of their family, one name for each in 524 native parts of R21, and the use counts that
# they show for the entries that no row of a ring uses: (least, most).
FAMILY_FILES = {'09dc64110000011e35dc47a100000001': 'MechMod', '09dc64110000011835dc4aa700000001': 'ProductModel',
                '8086f01c00006ef135daebc0000b71b7': 'Literals', '809be8250000584b36fa40d80008119e': 'CATHybridShape',
                '808998c700004e46364c066900098f57': 'BrepAccess', '09dc6411000000e935dc497800000001': 'PartDesign',
                'ac9606a2000001f53769f5c900000001': 'ObjectSpecsModeler', '09dc64110000010335dc485300000001': 'PRTSKETCH',
                '09dc6411000000eb35dc480000000001': 'WF2D'}
COUNTS_SEEN = {('Literals', 'generic'): (2, 9), ('ProductModel', 'generic'): (1, 2), ('MechMod', 'generic'): (1, 3), ('CATHybridShape', 'generic'): (1, 1),
               ('PartDesign', 'generic'): (1, 1), ('PRTSKETCH', 'generic'): (1, 1), ('WF2D', 'generic'): (1, 3),
               ('ObjectSpecsModeler', 'family'): (1, 37)}


def catalogued(blob, node):
    """(what does not hold in CATDocumentProperty, leads). built226 asks for the places that rows use, this for all. `node` is CATProdCont."""
    from catre.product import FAMILY
    from tools.built226 import places
    found, called, bad, leads, there = places(blob), empty192.catalogues(blob), [], [], set()
    for i, (name, form_) in called.items():
        family, n = found[i]
        want, plain = FAMILY_FILES.get(family.hex() if family else None), (name or '').removesuffix('.feat')
        if not i:
            bad += ['the document has a use count']*(n != 0)
            continue
        if want and plain != want:
            bad.append(f'the catalogue of the family {want} is called {name}')
        types = node.count(FAMILY)
        if want == 'ProductModel' and (n != 2*types if types < 4 else n < 2*types):         # 522 of 524 native parts
            leads.append(f'use count {n} of {name}, and the product has {types} types')
        low, high = COUNTS_SEEN.get((plain, form_), (n, n))
        if not low <= n <= high:
            leads.append(f'use count {n} of {name}, {form_}, {low} to {high} in native parts')
        there.add((want if form_ == 'family' else plain, form_))
    for name in ('Literals', 'ProductModel', 'MechMod', 'CATHybridShape', 'PartDesign', 'PRTSKETCH', 'WF2D'):
        both = [(name, x) in there for x in ('generic', 'family')]
        if both[0] != both[1]:
            # A part without a sketch or a feature can hold one of the two entries of the last three.
            sure = both[1] and name == 'PartDesign' or name in ('Literals', 'ProductModel', 'MechMod', 'CATHybridShape') or both[0] and name in ('PRTSKETCH', 'WF2D')
            (bad if sure else leads).append(f'the catalogue {name} has one entry and not two')
    return bad, leads


def pictured(blob):
    """CATPreview is a JPEG whose segments run through and whose code tables hold each value once. 526 of 526 native parts."""
    d, p = blob[4:], 2
    if d[:2] != b'\xff\xd8' or d.rstrip(b'\0')[-2:] != b'\xff\xd9':
        return ['the preview is no picture']
    while p+4 <= len(d):
        mark, size = d[p:p+2], int.from_bytes(d[p+2:p+4], 'big')
        held, p = d[p+4:p+2+size], p+2+size
        if mark[0] != 0xff:
            break
        while mark[1] == 0xc4 and held:
            counts = held[1:17]
            row, held = held[17:17+sum(counts)], held[17+sum(counts):]
            if len(row) != sum(counts) or len(set(row)) != len(row) or sum(n << 15-i for i, n in enumerate(counts)) > 1 << 16:
                return ['the preview has a wrong code table']
        if mark[1] == 0xda:
            return []
    return ['the preview does not read']


def at_once(number):
    """A count of events as one number, or None for a unique name."""
    return number[0]+(number[1] << 32) if isinstance(number, list) else None


def closing(doc, label):
    """Rows that closed in one second and in another order than contents, Pad, Solid, body, properties, part.

    The count starts again with each session of CATIA, so rows of two seconds are not compared."""
    when = {label[o['serial']]: (o['changed'], at_once(o.get('closing'))) for o in doc['rows'] if o['serial'] in label}
    order = [(x, 'pad') for x in ('profile', 'direction', 'first', 'second')]
    order += [(a, b) for n, a in enumerate(CHAIN) for b in CHAIN[n+1:]]
    pairs = [(a, b, when[a], when[b]) for a, b in order if a in when and b in when and when[a][1] is not None and when[b][1] is not None]
    return [f'{b} closes before {a}' for a, b, (s, m), (t, n) in pairs if s == t and n < m]


def volume(outer, inner, height):
    return pi*(outer*outer-inner*inner)*height


def check(raw):
    """`_check`, and a stream no reader gets through is a finding and not an error."""
    try:
        return _check(raw)
    except (ValueError, LookupError, struct.error, StopIteration, TypeError, ZeroDivisionError) as why:
        return {'frame': [f'a stream is not read: {type(why).__name__} {why}']}


def _check(raw):
    """What the streams of a ring say about its size, and what each reader here finds. Empty lists: nothing found.

    {reader: [findings]}. The sizes are asked for in the circles, their dimensions, the stored outline, the solid and
    the mesh. built226 compares names and never asks that. Under `leads` stand rules that native parts leave as well."""
    from tools import built226, combine196, recipes194, seen187, table188, unbuilt229
    held, out = {k: v[0] for k, v in built226.streams(raw).items()}, {}
    try:
        brep206.walk(held['CGMGeom'])
    except brep206.Open as why:                 # a stream that does not count its records. Nothing else can be asked
        return {'frame': [f'the solid stream is not read: {why}']}
    doc = empty192.read(held['CATPrtCont'])
    circles, asked, height = sizes(doc)
    label = names(doc)
    row = {n: s for s, n in label.items()}
    part = built226.Part(built226.streams(raw))
    report = part.report()
    waits = part.state.stale(row['pad'])
    found = [f'{stream}: {why}' for f in report['features'] for stream, why in (*f['missing'].items(), *f['open'].items())]
    out['built226'] = [] if waits else found+list(report['between_the_streams'])
    if waits and report['between_the_streams']:
        out['built226'] = list(report['between_the_streams'])
    size, leads = out.setdefault('sizes', []), []
    if any(r is not None and r != c for c, r in zip(circles, asked)):
        size.append(f'circles of {circles} under radii of {asked}')
    centres = []
    for o in doc['rows']:
        if label.get(o['serial']) in ('circle', 'circle 2'):
            centres.append(tuple(next(f['value'][:2] for f in o['fields'] if f['name'] == 'DataBloc')))
        elif label.get(o['serial']) in ('constraint', 'constraint 2'):
            to = empty192.links_of(o)
            if {e['to'] for x in ('elts', 'blocs') for e in to[x]['entries']} != {to['father']}:
                size.append(f"{label[o['serial']]} acts on another circle than its own")
    sketch = part.history[row['sketch']][-1]
    try:
        stored = outlines(held['CGMGeom'], sketch['body'])
    except (brep206.Open, Refused, KeyError, ValueError) as why:
        stored = []
        size.append(f'the stored outline is not read: {why}')
    if stored and [(*c, r) for c, r in zip(centres, circles)] != [c for c, _ in stored]:
        size.append(f'the stored outline holds {[c for c, _ in stored]}, the rows {[(*c, r) for c, r in zip(centres, circles)]}')
    if part.history.get(row['pad']) and len(stored) == 2:
        try:
            out['walls'] = walls(raw, part, row, stored)
        except (brep206.Open, KeyError) as why:
            out['walls'] = [f'not read: {why}']
    bare = waits or part.state.active(row['pad']) == 0 and not part.head
    out['brep206'], out['display232'] = solid_and_mesh(raw, held, None if bare else volume(max(circles), min(circles), height))
    out['frame'] = framed(held['CGMGeom'], sketch['body'], stored, place198.frame(place198.Part.read(raw), row['sketch']), raw if not bare else None)
    out['links'], out['marks'], out['closing'] = links(raw), marks(part.state), closing(doc, label)
    if part.head and part.head not in part.results:
        out['links'].append('the head of the history names no result')
    solid_ = part.history.get(row['solid'])
    if solid_ and solid_[-1]['second'] != next(o['changed'] for o in doc['rows'] if o['serial'] == row['solid']):
        out['closing'].append('the Solid and its result are of two seconds')
    for name, work in (('modes', lambda: (paired(held['CATBRepModeContainer'], doc), [])), ('history', lambda: (ages(held['CATMFBRP'], doc), [])),
                       ('catalogue', lambda: catalogued(held['CATDocumentProperty'], held['CATProdCont'])), ('preview', lambda: (pictured(held['CATPreview']), [])),
                       ('file', lambda: (judge232.frame(raw), []))):
        try:
            out[name], more = work()
            leads += more
        except built226.ERRORS as why:
            out[name] = [f'not read: {why}']
    try:
        own_ = judge232.judge(held['CGMGeom'])
        out['judge232'], leads = own_.bad, leads+own_.leads
    except judge232.Unread as why:
        out['judge232'] = [f'not read: {why}']
    out['leads'] = [f'built226: {k}' for k in report['leads']]+leads
    out['recipes194'] = [str(x) for _, _, found in recipes194.check(raw) for x in found]
    out['table188'] = [str(x) for x in table188.judge(held['CATPrtCont'], table188.recorded()['table'])[0]]
    out['seen187'] = [f"{o['kind']} {o['serial']} {name}" for o, name, number, idents, _ in seen187.inputs(seen187.read(held['CATPrtCont']))
                      if seen187.verdict(number, idents) in ('later', 'earlier')]
    out['combine196'] = [str(x) for x in combine196.check_part(raw)]
    out['place198'] = [f'{s} {what}' for s, what, r, _ in place198.judge(place198.Part.read(raw)) if r is not None and r > place198.CLOSE]
    out['unbuilt229'] = list(unbuilt229.check(raw)[0])
    return out


def framed(cgm, sketch, stored, plane, raw=None):
    """Head and foot of the solid stream, the box of the outline, and with `raw` that of the shown body."""
    book = brep206.walk(cgm)
    try:
        bad = body232.frame(cgm, book)
    except brep206.Open as why:
        bad = [f'not read: {why}']
    r = book.records[sketch]
    data = r.data[brep206.refs(r)[1]:]
    box = struct.unpack_from('<6f', data, 5) if len(data) == 31 else None
    o, h, v, _ = plane
    far = []
    for k in range(3) if stored else ():    # a circle reaches as far along an axis as its plane leans that way
        at = [(o[k]+x*h[k]+y*v[k], r*hypot(h[k], v[k])) for (x, y, r), _ in stored]
        far += [min(m-r for m, r in at)-MARGIN, max(m+r for m, r in at)+MARGIN]
    if box and stored and any(abs(x-y) > .0005+1e-6*abs(y) for x, y in zip(box, far)):
        bad.append('the box of the outline is not that of its circles')
    if raw:
        try:
            _, h = brep206.shown(raw)
        except brep206.Open:
            return bad                          # the reader of the solid says so
        try:
            bad += body232.boxes(book, h, close=True)
        except brep206.Open as why:             # a loop or a side that does not fit. The box holds no answer then
            bad.append(f'the box of the body is not compared: {why}')
    return bad


def walls(raw, part, row, stored):
    """Each side face of the Pad comes from a half circle of its own radius, and stands over that half."""
    _, shape = brep206.shown(raw)
    o, h, up, n_ = place198.frame(place198.Part.read(raw), row['sketch'])
    of, bad = {t: (k, i) for k, (_, halves) in enumerate(stored) for i, t in enumerate(halves)}, []
    faces = {f.tag: f for fs in shape.solid.shells.values() for f in fs}
    for n in part.history[row['pad']][-1]['nodes']:
        source = [of.get(t) for c in part.made_from[n][1] for t in part.cells[c]]
        face = faces.get(part.cells[n][0])
        surface = face and shape.surfaces[face.tag]
        if not face or surface.kind != brep206.CYLINDER:
            bad += ['a flat face comes from the outline']*bool(source)
            continue
        if len(source) != 1 or source[0] is None:
            bad.append('a wall comes from no half circle')
            continue
        # The first half circle runs over the side of +v of the sketch. So does the middle of its wall.
        high = []
        for q in face.loops:
            for k, u in enumerate(q.uses):
                a, b = shape.limits[q.tag, k][:2]
                p = surface.at(*shape.curves[u.curve].at((a+b)/2))
                high.append(sum((x-y)*z for x, y, z in zip(p, o, up)))
        circle, half = source[0]
        x, y, _ = stored[circle][0]
        away = brep206.add(surface.origin, tuple(a+x*b+y*c for a, b, c in zip(o, h, up)), -1)
        away = brep206.add(away, n_, -brep206.dot(away, n_))
        if hypot(*away) > 1e-6:
            bad.append('a wall stands around another point than its circle')
        if abs(stored[circle][0][2]-surface.radius) > 1e-6:
            bad.append('a wall comes from the other circle')
        elif (max(high, key=abs) < 0) != bool(half):
            bad.append('a wall comes from the other half')
    return bad


def solid_and_mesh(raw, held, wanted):
    """(findings on the solid, on the mesh). The volume by formula for both, so neither can hide behind the other."""
    try:
        streams = display232.unpacked(held['CATCGRCont'])
        views, shut = display232.read(streams)
    except (brep206.Open, StopIteration) as why:
        return [], [f'not read: {why}']
    try:
        book, shape = brep206.shown(raw)
    except brep206.Open as why:
        return ([] if wanted is None else [f'not read: {why}']), ['a mesh without a solid'] if views else []
    if wanted is None:
        return ['a solid under a Pad that waits'], []
    solid_ = [str(x) for x in brep206.check(shape, book)]
    got = shape.integrate()['volume']
    if abs(got/wanted-1) > 1e-9:
        solid_.append(f'{got:.4f} mm3 in place of {wanted:.4f}')
    mesh = [f'not read: {why}' for _, why in shut]+['no mesh']*(not views)+(display232.balls(streams['scene']) if views else [])
    groups = [r.tag for r in book.records.values() if r.kind == brep206.BODY and brep206.refs(r)[0] == [shape.solid.tag]]
    for v in views:
        mesh += [str(x) for x in display232.check(v, shape, v.tags.group)]
        if v.tags.group not in groups:
            mesh.append('the mesh names another body')
    return solid_, mesh


# ---------------------------------------------------------------- against the public rings

def tree(doc):
    """{name of the row: what it holds}. Serials and identifiers become names of rows, stamps and times go."""
    label, out = names(doc), {}
    ident = {o['ident']: label.get(o['serial'], '?') for o in doc['rows'] if o['ident']}
    to = lambda x: label.get(x, '?') if isinstance(x, int) else [to(x[0]), x[1]] if isinstance(x, list) else 'described' if 'described' in x else x
    seen = lambda n: '@'+ident[n] if n in ident else 'an identifier that is gone' if n >= empty192.FIRST_ID else n
    turn = sorted((o['ident'], at_once(o['closing']), label.get(o['serial'], '?')) for o in doc['rows'] if o['ident'] and isinstance(o.get('closing'), list))

    def closes(o):
        """In the turn of its identifier, or before or behind which row. Most public rows close in turn."""
        now = at_once(o.get('closing'))
        if now is None:
            return 'a unique name' if o.get('closing') else None
        early = [x for n, t, x in turn if n < o['ident'] and t > now]
        late_ = [x for n, t, x in turn if n > o['ident'] and t < now]
        return 'before '+early[0] if early else 'behind '+late_[-1] if late_ else 'in turn'

    def opens(o):
        """Once, in one go with its closing, or earlier."""
        a, b = at_once(o['stamp']), at_once(o.get('closing'))
        return 'a unique name' if a is None else None if b is None else 'once' if a == b+1 else 'before it closes' if a < b else 'behind'
    for o in doc['rows']:
        links = {n: dict(t, entries=[e and dict(e, to=to(e['to']), seen=seen(e['seen'])) for e in t['entries']]) if isinstance(t, dict) and 'entries' in t
                 else to(t) for n, t in o['link']['links']}
        fields = {f['name']: dict(f, seen=seen(f['seen']), **({'value': 'a time'} if f['name'] == 'ShowNoShowStamp' else {})) for f in o['fields']}
        row = {k: o[k] for k in ('lead', 'first', 'flag', 'kind', 'extra', 'mark', 'key') if k in o}
        value = {k: v for k, v in o.get('parameter', {}).items() if k != 'closing'}
        place = {k: to(v) for k, v in o['link'].items() if k in ('owner', 'position', 'model')}
        kind = doc['types'][o['tag']-1][1] if doc['types'] and 0 < o['tag'] <= len(doc['types']) else None
        out[label.get(o['serial'], '? '+o['kind'])] = dict(row, type=kind, fields=fields, links=links, place=place, value=value, head=o['link']['head'],
                                                           display={d[0]: d[1:] for d in o['display']}, closes=closes(o), opens=opens(o), order=[f['name'] for f in o['fields']])
    return out


def unlike(a, b, path=''):
    """Where two trees differ: (place, what the first says, what the second says)."""
    if isinstance(a, dict) and isinstance(b, dict):
        for k in [*a, *(k for k in b if k not in a)]:
            yield from unlike(a[k], b[k], f'{path}.{k}') if k in a and k in b else [(f'{path}.{k}', *(x[k] if k in x else None for x in (a, b)))]
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from unlike(x, y, f'{path}[{i}]')
    elif a != b:
        yield path, a, b


def graph(blob, spec):
    """The history with names of rows, and the cells by their place in it. Names, marks and sources stay."""
    from tools.built226 import results
    label, two = names(spec), lambda p: int.from_bytes(blob[p:p+2], 'little')
    of, cells, marks, head, made_from, spots = results(blob)
    found = sorted((v for all_ in of.values() for v in all_), key=lambda v: v['key'])
    owner = {v['key']: label.get(s, '?') for s, all_ in of.items() for v in all_}
    changed = {o['serial']: o['changed'] for o in spec['rows']}
    age = lambda s, v: 'of its row' if v['second'] == changed.get(s) else 'older than its row' if v['second'] < changed.get(s, 0) else 'younger'
    ages = {v['key']: age(s, v) for s, all_ in of.items() for v in all_}
    place = {n: (owner[made_from[n][0]], i) for v in found for i, n in enumerate(v['nodes']) if made_from[n][0] == v['key']}

    def called(n):
        """Number of the cell within its result, and how many attributes it has: 1 where the Pad has left its serial."""
        p = spots['sources', n]+4*len(made_from[n][1])+1
        q = p+2+two(p)
        q += 2+two(q)+(2 if two(0) >= 15 else 1)
        return blob[p+2:p+2+two(p)].hex(), two(q)
    return dict(head=owner.get(head), **{owner[v['key']]: dict(
        second=ages[v['key']], shown=v['shown'], cells=[place[n] for n in v['nodes']], made_from=[owner[k] for k in v['inputs']], marks=[marks[n] for n in v['nodes']],
        sources=[[place[c] for c in made_from[n][1]] for n in v['nodes']], names=[called(n)[0] for n in v['nodes']],
        attributes=[called(n)[1] for n in v['nodes']]) for v in found})


def records(cgm):
    """[(class, flags, references by place, number of bytes behind them, those bytes)] of the solid stream."""
    book = brep206.walk(cgm)
    at, out = {t: i for i, t in enumerate(book.records)}, []
    bare = {2: 0, 14: 0, 0x18: 1, CIRCLE: 1, 0x27: 0, 0x28: 0, VERTEX: 1, EDGE: 4, 0x64: 1}
    for r in book.records.values():
        named, end = brep206.refs(r, bare.get(r.kind))
        out.append((r.kind, r.flags, [at.get(t, 'outside') for t in named], len(r.data)-end, r.data[end:]))
    return out


def near(kind, a, b, close=1e-9):
    """The numbers of two records, apart from how the last digits were rounded."""
    at = {0x18: 2, CIRCLE: 0, 0x27: 0, 0x28: 0, MAP: 1 if a[:1] == b'\x0f' else 3, STATION: 0}.get(kind)
    if a == b or at is None or len(a) != len(b):
        return a == b
    spots = [at+8*i for i in range((len(a)-at)//8)]
    if kind == STATION:
        spots = [0, 12]
    elif kind in (CIRCLE, 0x27, 0x28):
        mark = 40 if kind == CIRCLE else 24
        spots = [8*i for i in range(mark//8)]+[mark+1+8*i for i in range((len(a)-mark-1)//8)]
    bare = bytearray(a), bytearray(b)
    for p in spots:
        if abs(struct.unpack_from('<d', a, p)[0]-struct.unpack_from('<d', b, p)[0]) > close:
            return False
        for x in bare:
            x[p:p+8] = bytes(8)
    return bare[0] == bare[1]


def beside(raw):
    """What a public ring holds that ours do not, stream by stream. Ours is written with its sizes, in its order.

    {stream: [(place, in the public one, in ours)]}. Stamps, serials, identifiers, tags and sizes are replaced before."""
    from tools import built226
    held = {k: v[0] for k, v in built226.streams(raw).items()}
    doc = empty192.read(held['CATPrtCont'])
    (one, two), _, height = sizes(doc)
    ours = {k: v[0] for k, v in built226.streams(write(max(one, two), min(one, two), height, layout='native')).items()}
    mine, out = empty192.read(ours['CATPrtCont']), {}
    # The circle that was drawn first is the outer one in ours.
    label = {'circle', 'radius', 'constraint', 'shown', 'axis'}
    out['CATPrtCont'] = [x for x in unlike(tree(doc), tree(mine)) if '.DataBloc.value' not in x[0] or x[0].split('.')[1] not in label | {f'{n} 2' for n in label}]
    for k, work in (('CATMFBRP', lambda s, d: graph(s['CATMFBRP'], d)),
                    ('CATBRepModeContainer', lambda s, d: _modes(s['CATBRepModeContainer'], d)),
                    ('CATDocumentProperty', lambda s, d: {f'{i} {n[0]}': v[1] for (i, v), n in zip(built226.places(s['CATDocumentProperty']).items(),
                                                                                                   empty192.catalogues(s['CATDocumentProperty']).values())}),
                    ('CATCGRCont', lambda s, d: _drawn(s['CATCGRCont'], d))):
        try:
            out[k] = list(unlike(work(held, doc), work(ours, mine)))
        except (brep206.Open, ValueError, KeyError, StopIteration) as why:
            out[k] = [('not read', str(why), None)]
    for k in ('CATStdCont', 'CATProdCont', 'CATSeeBodyCont'):
        same = held[k] == ours[k] if k == 'CATStdCont' else len(held[k]) == len(ours[k])
        out[k] = [] if same else [('bytes', len(held[k]), len(ours[k]))]
    out['streams'] = [(k, 'there' if k in held else None, 'there' if k in ours else None) for k in sorted({*held, *ours}) if (k in held) != (k in ours)]
    try:
        theirs = records(held['CGMGeom'])
    except brep206.Open as why:
        out['CGMGeom'] = [('not read', str(why), None)]
        return out
    j = foundation((one, two))
    for apart in (False, True):
        j = foundation((one, two))
        native(j, max(one, two), min(one, two), height, 'outer' if one > two else 'inner', apart)
        made = records(envelope(j.encode(), len(j.items), j.items[-1].tag, [j.ids['solid']], 0, bytes(16)))
        if len(made) == len(theirs):
            break
    found = Counter()
    for i, (a, b) in enumerate(zip(theirs, made)):
        where = f'class {a[0]:02X}'
        if a[:3] != b[:3]:
            found[where, 'another record or other references'] += 1
        elif a[3] != b[3]:
            found[where, 'another form'] += 1
        elif not near(a[0], a[4], b[4]):
            found[where, 'other numbers'] += 1
    out['CGMGeom'] = [(w, what, n) for (w, what), n in found.items()]+[('records', len(theirs), len(made))]*(len(theirs) != len(made))
    return out


def _modes(blob, doc):
    from tools.built226 import vectors
    label = names(doc)
    ident = {o['ident']: label.get(o['serial'], '?') for o in doc['rows'] if o['ident']}
    heads, tables = vectors(blob)
    say = lambda v, by: [by.get(x, x) for x in v]
    return dict(zip('abcdefgh', [[*heads[0][:3], *say(heads[0][3:], label)], *(say(h, label) for h in heads[1:5]), say(heads[5], ident), *(say(h, label) for h in heads[6:])]),
                tables=[say(t, by) for t, by in zip(tables, (label, ident, label, {}, {}, ident, label))])


def _drawn(payload, doc):
    label = names(doc)
    views, shut = display232.read(display232.unpacked(payload))
    demand(not shut, 'a mesh that is not read')
    return dict(meshes=len(views), spheres=display232.balls(display232.unpacked(payload)['scene']), **{' '.join(label.get(s, '?') for s in v.path): dict(
        codes=[f.code for f in v.mesh.faces], sides=v.tags.sides, edges=sorted((line.faces, line.smooth) for line in v.mesh.lines.values()),
        corners=len(v.mesh.corners), sag=round(v.mesh.sag, 3)) for v in views})


def natives(every=True):
    """[(row of the index, beside)] of the public parts that are one Pad from two full circles and up to date.

    The last save of each design. `every`: also those that hold a name of a face besides."""
    from tools import corpus187
    index, out = corpus187._index(), []
    key = {r['file']: k for k, r in index['parts'].items()}
    for r in body232.last():
        if r['bytes'] > 15_000:
            continue
        try:
            doc = empty192.read(corpus187.spec(key[r['file']]))
        except empty192.ERRORS:
            continue
        kinds = Counter(o['kind'] for o in doc['rows'])
        pad = next((o for o in doc['rows'] if o['kind'] == 'Pad'), None)
        if kinds['Pad'] != 1 or kinds['Solid'] != 1 or kinds['2DCircle'] != 2 or kinds['PRTSketch'] != 1 or kinds['2DLine'] or pad['flag'] & 4:
            continue
        if not every and any(k.startswith('Feature') for k in kinds):
            continue
        circles, _, _ = sizes(doc)
        centres = {tuple(next(f['value'][:2] for f in o['fields'] if f['name'] == 'DataBloc')) for o in doc['rows'] if o['kind'] == '2DCircle'}
        if len(centres) == 1 and circles[0] != circles[1]:
            out.append((r, beside((corpus187.WORK/r['file']).read_bytes())))
    return out


def told(found):
    """The differences of many rings in one table: {stream: {place: designs}}, sizes and orders taken together."""
    table, rings = {}, Counter(r['release'] for r, _ in found)
    for r, streams_ in found:
        for k, rows_ in streams_.items():
            places = {re.sub(r'\[\d+\]|(?<=\.order).*', '', str(x[0]))+(f': {x[1]}' if k == 'CGMGeom' and len(x) > 2 else '') for x in rows_}
            for place in places or {'the same'}:
                table.setdefault(k, {}).setdefault(place, Counter())[r['release']] += 1
    return dict(rings=dict(rings), producers=len({r['producer'] for r, _ in found}),
                streams={k: {p: dict(n) for p, n in sorted(v.items(), key=lambda x: (-sum(x[1].values()), x[0]))} for k, v in table.items()})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    w = sub.add_parser('write', help='a ring as a CATPart')
    w.add_argument('out', type=Path)
    for name, size in (('outer', 20.), ('inner', 12.), ('height', 30.)):
        w.add_argument('--'+name, type=float, default=size)
    w.add_argument('--pending', action='store_true', help='the same tree, and no result of the Pad, which waits for an update')
    w.add_argument('--off', action='store_true', help='the same tree, and the Pad is switched off. The control for --pending')
    w.add_argument('--layout', choices=('general', 'native'), default='general', help='who writes the solid')
    sub.add_parser('check', help='what each reader finds').add_argument('part', type=Path)
    sub.add_parser('beside', help='what a public ring holds and ours does not').add_argument('part', type=Path)
    sub.add_parser('natives', help='the same for all public rings')
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except Refused as why:
        print(f'refused: {why}')
        return 2
    except (*empty192.ERRORS, TypeError) as why:
        if args.command != 'check':
            raise
        print(f'not read, {type(why).__name__}: {why}')         # a stream without which there is nothing to compare
        return 2


def _run(args):
    if args.command == 'write':
        demand(not (args.pending and args.off), 'either waiting or switched off')
        raw = write(args.outer, args.inner, args.height, not args.pending, layout=args.layout, name=args.out.stem, off=args.off)
        with args.out.open('xb') as f:
            f.write(raw)
        once = 'after_switching_on_mm3' if args.off else 'after_an_update_mm3'
        print(json.dumps({'bytes': len(raw), 'volume_mm3': None if args.pending or args.off else volume(args.outer, args.inner, args.height),
                          once: volume(args.outer, args.inner, args.height), 'catia_tested': False}))
    elif args.command == 'check':
        found = check(args.part.read_bytes())
        print(json.dumps(dict(found, catia_tested=False), indent=1))
        return int(any(found.values()))
    elif args.command == 'beside':
        for stream, rows_ in beside(args.part.read_bytes()).items():
            print(stream, 'the same' if not rows_ else '')
            for x in rows_:
                print('   ', *x, sep='  ')
    else:
        print(json.dumps(told(natives()), indent=1))


if __name__ == '__main__':
    raise SystemExit(main())
