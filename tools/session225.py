"""H-225: the parts of the third native session, each with the volume and centroid it has to have.

    python3 -m tools.session225 list                 the cases and what each decides
    python3 -m tools.session225 build FOLDER         write the parts and check them offline
    python3 -m tools.session225 expect               the targets, from formulas alone

Nothing here has run in CATIA. The targets do not come from the writer: they are sums of simple bodies, written
out below. `build` tells where a part does not read back as its design or leaves what public parts hold.
"""
import argparse
from dataclasses import dataclass, field
import hashlib
import json
from math import cos, pi, radians, sin, sqrt, tan
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT/'state/h225.json'


def rect(x, y, w, h):
    return dict(points=[[x, y], [x+w, y], [x+w, y+h], [x, y+h]], edges=[['line']]*4)


def prism(kind, name, profile, a, b, **more):
    return {'kind': kind, 'name': name, 'plane': 'XY', 'from': a, 'to': b, 'profile': profile, **more}


def side(feature, a, b):
    return dict(feature=feature, face='side', at=[a, b])


# ---------------------------------------------------------------- targets, from sums of simple bodies

def box(x, y, z, w, h, d):
    return w*h*d, (x+w/2, y+h/2, z+d/2)


def rod(x, y, z, r, d):
    return pi*r*r*d, (x, y, z+d/2)


def cone(z, low, high, d):
    """Round about the axis Z, from the radius `low` at z to `high` at z+d."""
    s = low*low+low*high+high*high
    return pi*d/3*s, (0., 0., z+d*(low*low+2*low*high+3*high*high)/(4*s))


def total(*signed):
    """[(sign, (volume, centroid))] -> volume and centroid."""
    volume = sum(s*v for s, (v, _) in signed)
    return volume, tuple(sum(s*v*c[i] for s, (v, c) in signed)/volume for i in range(3))


def fillet_along_x(x, w, y, z, r):
    """What a fillet of radius r takes from the edge along X at y (the low side) and z (the top)."""
    area = (1-pi/4)*r*r
    far = (r**3/2-pi*r*r/4*(r-4*r/(3*pi)))/area          # of its centroid from either face, measured from the edge
    return area*w, (x+w/2, y+far, z-far)


def chamfer_along_x(x, w, y, z, c):
    return c*c/2*w, (x+w/2, y+c/3, z-c/3)


# ---------------------------------------------------------------- cases

@dataclass(frozen=True)
class Case:
    key: str
    block: str
    operations: tuple
    before: tuple                       # volume and centroid after Update
    edit: tuple = ()                    # feature, member, from, to
    after: tuple = ()                   # volume and centroid after the edit and a second Update
    form: str = 'settled'               # settled: as catre CAD writes it. open, off: made from the same file
    decides: str = ''
    switched: str = ''                  # the feature CATIA has to switch on, for the form `off`
    opens: tuple = ()                   # volume and centroid before any Update, where the file holds a solid
    source: str = 'design'              # design: catre CAD writes it. file, body, ring, import: see `make`
    parameters: tuple = ()
    wrong: dict = field(default_factory=dict)       # {volume: what it would say}, where a failure has a number of its own
    note: str = ''


PLATE = prism('pad', 'Plate', rect(-50, -30, 100, 60), 0, 20)
BLOCK = prism('pad', 'Block', rect(-30, -30, 60, 60), 0, 20)
WELL = prism('pocket', 'Well', dict(circle=[20, 10, 12]), 12, 20)
plate, block = box(-50, -30, 0, 100, 60, 20), box(-30, -30, 0, 60, 60, 20)


# The shipped plate of the ladder, and the ring. L2 has a bore through the middle.
def ladder(height, bore=0):
    return total((1, box(-70, -40, 0, 140, 80, height)), *([(-1, rod(0, 0, 0, bore, height))] if bore else []))


def tube(outer, inner, height):
    return total((1, rod(0, 0, 0, outer, height)), (-1, rod(0, 0, 0, inner, height)))


def rounded(w, d, h, corner, r):
    """A block about the origin, its upright edges rounded with `corner` and its top edge with r. Summed in slices."""
    def slice_(z):
        e = 0 if z <= h-r else r-sqrt(max(0, r*r-(z-h+r)**2))               # how far the outline has moved in
        return (w-2*e)*(d-2*e)-(4-pi)*(corner-e)**2
    # z = h-r+r sin t takes the steep end out of the integrand. Simpson, 400 steps.
    n, step, top, lean = 400, pi/800, 0., 0.
    for i in range(n+1):
        t = i*step
        z, by = h-r+r*sin(t), slice_(h-r+r*sin(t))*r*cos(t)*(1 if i in (0, n) else 4 if i % 2 else 2)*step/3
        top, lean = top+by, lean+by*z
    low = slice_(0)*(h-r)
    return low+top, (0., 0., (low*(h-r)/2+lean)/(low+top))


def tall(height):
    return box(-30, -30, 0, 60, 60, height)


def driven(body, height):
    """The block under a parameter Width of 60. `body` gives its height."""
    return dict(operations=(dict(BLOCK, to=height, formulas=dict(to=dict(body=body, on=['Width']))),), parameters=(dict(name='Width', kind='LENGTH', value=60),), block='F')


def well(depth):
    return total((1, plate), (-1, rod(20, 10, 20-depth, 12, depth)))


def ring(r):
    return total((1, block), *((-1, rod(x, y, 0, r, 20)) for x, y in ((18, 0), (0, 18), (-18, 0), (0, -18))))


def cases():
    b = dict(operations=(PLATE, WELL), before=well(8), block='B', wrong={plate[0]: 'the Pocket was not built'})
    bottom = [dict(feature='Block', face='end'), side('Block', [-30, -30], [30, -30])]
    bore = dict(kind='hole', name='Bore', x=18, y=0, diameter=6, depth=None)
    out = [
        Case('B1', decides='a tree in the form of a pending edit is built by a plain Update', **b),
        Case('B2', form='open', decides='a tree with every input open, as the transplant writes it, is built by a plain Update', **b),
        Case('B3', form='off', switched='Well', decides='a feature inserted switched off is built when it is switched on', **b),
        Case('C1', 'C', ({'kind': 'shaft', 'name': 'Turned', 'plane': 'YZ', 'profile': rect(5, 0, 20, 40), 'axis': 'V', 'angles': [360, 0]},),
             total((1, rod(0, 0, 0, 25, 40)), (-1, rod(0, 0, 0, 5, 40))), decides='a Shaft written from its recipe is built'),
        Case('C2', 'C', (BLOCK, dict(kind='fillet', name='Round', radius=3, edges=[bottom])),
             total((1, block), (-1, fillet_along_x(-30, 60, -30, 20, 3))), edit=('Round', 'radius', 3, 5),
             after=total((1, block), (-1, fillet_along_x(-30, 60, -30, 20, 5))), decides='an edge named by feature and sketch element is found'),
        Case('C3', 'C', (BLOCK, dict(kind='chamfer', name='Bevel', length=2, edges=[bottom])),
             total((1, block), (-1, chamfer_along_x(-30, 60, -30, 20, 2))), decides='the same name for a Chamfer'),
        Case('C4', 'C', (BLOCK, bore, dict(kind='circpattern', name='Ring', axis='Z', count=4)), ring(3),
             edit=('Bore', 'diameter', 6, 8), after=ring(4), decides='a pattern with its seed is built and follows it'),
        Case('C5', 'C', (prism('pad', 'Half', rect(-5, -20, 40, 40), 0, 20), dict(kind='mirror', name='Twin', plane='YZ')),
             box(-35, -20, 0, 70, 40, 20), decides='a Mirror of the solid so far is built'),
        Case('C6', 'C', (BLOCK, dict(kind='body', name='Tool'), prism('pad', 'Rod', dict(circle=[8, 5, 9]), 5, 30),
                         dict(kind='remove', name='Cut', body='Tool')),
             total((1, block), (-1, rod(8, 5, 5, 9, 15))), decides='a second body is built and taken away'),
    ]
    higher = dict(edit=('Pad_Block', 'height', 16, 22))
    taller = dict(edit=('Ring', 'height', 30, 35), after=tube(20, 12, 35), block='R', operations=(),
                  wrong={rod(0, 0, 0, 20, h)[0]: 'a full disc, the inner outline is lost' for h in (30, 35)})
    grown = dict(edit=('Width', 'value', 60, 66))
    out += [
        Case('A0', 'L1_block', (), ladder(16), opens=ladder(16), source='file', after=ladder(22), decides='the control: a file CATIA took before, in the same session', **higher),
        Case('A1', 'L1_block', (), ladder(16), opens=ladder(16), source='body', after=ladder(22), decides='CATIA takes a stored body we wrote, planes alone', **higher),
        Case('A2', 'L2_through', (), ladder(16, 15), opens=ladder(16, 15), source='body', after=ladder(22, 15), decides='the same with a bore, whose wall is two cylinders', **higher),
        Case('R1', before=tube(20, 12, 30), opens=tube(20, 12, 30), source='ring', form='native', decides='a whole file of ours opens, its solid in the order native parts have', **taller),
        Case('R2', before=tube(20, 12, 30), opens=tube(20, 12, 30), source='ring', form='general', decides='the same file with the solid in the order of our general writer', **taller),
        Case('R3', before=tube(20, 12, 30), source='ring', form='pending', decides='the tree of R2 without a result is built by an Update', **taller),
        Case('R4', before=tube(20, 12, 30), source='ring', form='off', switched='Ring', decides='the same tree, switched off and then on', **taller),
        Case('F1', before=tall(20), after=tall(22), decides='CATIA takes a formula we wrote, settled, and follows its parameter', wrong={tall(20)[0]: 'the edit did not reach the Pad'},
             **driven('#1_ /3', 20), **grown),
        Case('F2', before=tall(22), form='late', decides='a formula left open, its parameter changed in the file, is computed by an Update', wrong={tall(20)[0]: 'the formula was not run'},
             **driven('#1_ /3', 20)),
        Case('F3', before=tall(22), after=tall(24), decides='a number without a unit beside a length is in metres', wrong={tall(20.002)[0]: 'it was read in mm', tall(22.002)[0]: 'it was read in mm'},
             **driven('#1_ /3 +0.002', 22), **grown),
    ]
    out += [
        Case('I1', 'box', (), box(0, 0, 0, 40, 30, 20), opens=box(0, 0, 0, 40, 30, 20), source='import', decides='a whole file with one solid and no feature opens'),
        Case('I2', 'torus-edge', (), rounded(60, 40, 20, 10, 3), opens=rounded(60, 40, 20, 10, 3), source='import', decides='the same with cylinders and tori'),
    ]
    bored = lambda **head: (prism('pad', 'Block', rect(-30, -20, 60, 40), 0, 20), dict(kind='hole', name='Bore', x=0, y=0, diameter=8, depth=12, **head))
    slab = box(-30, -20, 0, 60, 40, 20)
    out += [
        Case('H1', 'H', bored(counterdrill=[14, 4, 90]), total((1, slab), (-1, rod(0, 0, 16, 7, 4)), (-1, cone(13, 4, 7, 3)), (-1, rod(0, 0, 8, 4, 5))),
             decides='a counterdrilled Hole is built, known from one public part'),
        Case('H2', 'H', bored(taper=30), total((1, slab), (-1, cone(8, 4, 4+12*tan(radians(15)), 12))), decides='a tapered Hole is built, its diameter at the bottom and its angle the whole one',
             wrong={total((1, slab), (-1, cone(8, 4, 4+12*tan(radians(30)), 12)))[0]: 'the angle was read as that between wall and axis'}),
    ]
    # 10 thick on the left and 20 on the right, flat on top. The Hole is 15 deep and leaves the material on the left.
    step = (prism('pad', 'Left', rect(-30, -20, 60, 40), 10, 20), prism('pad', 'Right', rect(0, -20, 30, 40), 0, 10),
            dict(kind='hole', name='Bore', plane='frame', frame=[[0, 0, 20], [1, 0, 0], [0, -1, 0]], x=-15, y=0, diameter=6, depth=15))
    row = dict(kind='rectpattern', name='Row', axis='X', sense=1, count=2, step=30)
    stepped = lambda deep: total((1, box(-30, -20, 10, 60, 40, 10)), (1, box(0, -20, 0, 30, 40, 10)), (-1, rod(-15, 0, 10, 3, 10)), (-1, rod(15, 0, 20-deep, 3, deep)))
    many = (prism('pad', 'Base', rect(0, 0, 410, 40), 0, 10), *(
        dict(kind='hole', name=f'H{i}', x=5+10*i, y=5, diameter=3, depth=6) if i % 2 else prism('pad', f'P{i}', rect(3+10*i, 13, 4, 4), 10, 14) for i in range(40)))
    out += [
        Case('P1', 'P', (*step, row), stepped(10), decides='DesignIntent 0: a pattern repeats the piece that was cut', wrong={stepped(15)[0]: 'the whole tool was repeated'}),
        Case('P2', 'P', (*step, dict(row, anew=True)), stepped(15), decides='DesignIntent 1: a pattern repeats the whole tool', wrong={stepped(10)[0]: 'only the piece was repeated'}),
        Case('M1', 'M', many, (410*40*10+20*64-20*pi*2.25*6, None), decides='a tree of 41 features, whose identifiers pass 5119 and take five bytes'),
    ]
    from tools import designs225                # by catre CAD, with their volumes. Their centroids are not worked out
    out += [Case(name[:2], name, tuple(ops), (volume, None), edit=(edit[0], edit[1], None, edit[2]), after=(after, None), decides=f'{what} is built', note=tells)
            for name, (what, ops, volume, edit, after, tells) in designs225.DESIGNS.items()]
    assert len({c.key for c in out}) == len(out)
    return out


# ---------------------------------------------------------------- parts

class Refused(ValueError):
    pass


def demand(ok, why):
    if not ok:
        raise Refused(why)


def first_serial():
    """Rows from here on come with the design. Those before are the empty part."""
    return 15


_MADE = {}


def make(case):
    """The part of a case. Cases with the same operations come from one file and differ in their form alone."""
    from catre import studio
    if case.source in ('file', 'body'):
        from tools import swap232
        raw = (ROOT/f'examples/ladder/{case.block}.CATPart').read_bytes()
        return swap232.write(raw) if case.source == 'body' else raw
    if case.source == 'import':
        from tools import import247
        return import247.write(import247.DEMOS[case.block](), case.key)
    if case.source == 'ring':
        from tools import ring232
        return ring232.write(20, 12, 30, built=case.form in ('native', 'general'), layout='native' if case.form == 'native' else 'general', off=case.form == 'off', name=case.key)
    key = json.dumps([case.operations, case.parameters], sort_keys=True)
    if key not in _MADE:
        _MADE[key] = studio.write(plan(case), 'specification')[0]
    raw = _MADE[key]
    return opened(raw) if case.form == 'open' else switched_off(raw, case.switched) if case.form == 'off' else late(raw, 'Width', 66.) if case.form == 'late' else raw


def plan(case):
    from catre import studio
    return dict(schema=studio.SCHEMA, name=case.block, operations=[dict(o) for o in case.operations], **(dict(parameters=[dict(p) for p in case.parameters]) if case.parameters else {}))


def opened(raw):
    """Every filled input of a stale row of the design loses its synchronized bit, at fixed width (H-177)."""
    from catre.synchro import INPUT, STALE, SYNCED
    from tools import rows172
    spec = rows172.specification(raw)
    demand(raw.count(spec) == 1, 'the specification is split')
    base, out, doc, count = raw.index(spec), bytearray(raw), rows172.Spec(spec), 0
    for i in range(len(doc.spans)):
        o = doc.row(i)[0]
        if o['serial'] < first_serial() or not o.get('flag', 0) & STALE:
            continue
        for f in o['fields']:
            if f['marker'] & INPUT and f['marker'] & SYNCED and f['operand'] and f['mode'] is None:
                out[base+f['marker_at']] &= ~SYNCED & 0xff
                count += 1
    demand(count, 'nothing was synchronized')
    return bytes(out)


def late(raw, name, number):
    """A parameter of another number, and what depends on it waits: the marks of H-246, at fixed width.

    Both inputs lose the synchronized bit, the relation and its result become stale, and the number of the result stays."""
    from catre.synchro import STALE, SYNCED
    from tools import rows172
    spec, out = rows172.specification(raw), bytearray(raw)
    demand(raw.count(spec) == 1, 'the specification is split')
    base, doc = raw.index(spec), rows172.Spec(spec)
    rows = [doc.row(i) for i in range(len(doc.spans))]
    mine = [o for o, *_ in rows if any(f['name'] == 'name' and f['value'] == name for f in o['fields'])]
    demand(len(mine) == 1 and isinstance(mine[0].get('value'), float), f'no one parameter {name} with a number of its own')
    at = mine[0]['value_at']+1                  # E6, then eight octets. Small whole numbers can have a shorter form
    demand(spec[at-1] == 0xe6 and struct.unpack_from('<d', spec, at)[0] == mine[0]['value'], 'the number is not where it is expected')
    out[base+at:base+at+8] = struct.pack('<d', number)
    count = 0
    for o, *_ in rows:
        for f in o['fields']:
            if (o['kind'], f['name']) == ('RelationExpFct', 'paramin') or f['name'] == 'Valby' and f['marker'] == 0xd4:
                demand(f['marker'] & SYNCED and not o['flag'] & STALE, 'it waits already')
                out[base+f['marker_at']] &= ~SYNCED & 0xff
                demand(out[base+o['flag_at']] == o['flag'], 'the flag is not where it is expected')
                out[base+o['flag_at']] |= STALE
                count += 1
    demand(count == 2, 'one relation with one result is asked for')
    return bytes(out)


def switched_off(raw, name):
    """NewActivity 0 in one feature and its count of switches one higher, 1020 to 1021, at fixed width (H-189)."""
    from tools import rows172
    spec = rows172.specification(raw)
    doc = rows172.Spec(spec)
    for i in range(len(doc.spans)):
        o = doc.row(i)[0]
        if any(f['name'] == 'MMAlias' and f['value'] == name for f in o['fields']):
            f = next(f for f in o['fields'] if f['name'] == 'NewActivity')
            at = f['places'][0]
            demand(spec[at:at+1] == b'\x82' and raw.count(spec) == 1, 'the switch is not where it is expected')
            count, base = f['marker_at']-3, raw.index(spec)                 # D4 FC, then the E8 in front of the marker
            demand(f['operand'] == 1020 and spec[count:count+3] == b'\xd4\xfc\xe8', 'its count of switches is not that of a new feature')
            out = bytearray(raw)
            out[base+at], out[base+count+1] = 0x81, 0xfd
            return bytes(out)
    raise Refused(f'no feature {name}')


def checks(case, raw):
    """What can be said offline: the design reads back, recipes, table, numbers in front of inputs."""
    from catre import studio
    from tools import recipes194, rows172, seen187
    if case.source != 'design':
        from tools import brep206, import247, ring232, swap232
        if case.source in ('ring', 'import'):
            said = (ring232 if case.source == 'ring' else import247).check(raw)
            found = dict(findings=sorted(k for k, v in said.items() if v and k not in ('leads', 'catia_tested')))
        else:
            found = dict(findings=swap232.check(raw)['bad'])
        if case.opens:
            size = brep206.shown(raw)[1].integrate()
            found['opens_as_asked'] = abs(size['volume']-case.opens[0]) < 1e-6*case.opens[0] and max(abs(a-b) for a, b in zip(size['centroid'], case.opens[1])) < 1e-6
        return found
    back, notes = studio.read(raw)
    # A feature that is off stays in the plan, off. All else has to agree, for this form too.
    apart = studio.agrees(studio.checked(plan(case)), back)
    found = dict(reads_back=not notes and apart == ([f'{case.switched}: switched off in one of them'] if case.form == 'off' else []))
    found['recipes'] = sorted({str(f) for _, _, fs in recipes194.check(raw) for f in fs})
    rows = seen187.read(rows172.specification(raw))
    found['inputs_off_the_rule'] = sum(seen187.verdict(n, i) in ('later', 'earlier') for _, _, n, i, _ in seen187.inputs(rows))
    return found


# What was accepted before comes first, then one new thing at a time. docs/SESSION-3.md says when to stop.
ORDER = 'A0 A1 A2 R1 R2 I1 I2 B1 B2 B3 R4 R3 C4 C2 C3 C1 C5 C6 H1 H2 D4 D1 D3 D7 D5 D2 D6 P1 P2 M1 F1 F3 F2'.split()


def build(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    out = {}
    for case in cases():
        raw = make(case)
        (folder/f'{case.key}.CATPart').write_bytes(raw)
        out[case.key] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), **checks(case, raw))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    sub.add_parser('expect')
    sub.add_parser('build').add_argument('folder', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'build':
        print(json.dumps(build(args.folder), indent=1))
    for case in sorted(cases(), key=lambda c: ORDER.index(c.key)) if args.command != 'build' else ():
        line = dict(case=case.key, form=case.form, decides=case.decides) if args.command == 'list' else \
            dict(case=case.key, **(dict(opens_with=round(case.opens[0], 3)) if case.opens else {}), volume=round(case.before[0], 3), **(dict(centroid=[round(x, 4) for x in case.before[1]]) if case.before[1] else {}),
                 **(dict(edit=case.edit, volume_after=round(case.after[0], 3), **(dict(centroid_after=[round(x, 4) for x in case.after[1]]) if case.after[1] else {})) if case.edit else {}), **(dict(otherwise=case.note) if case.note else {}),
                 **(dict(wrong={str(round(v, 3)): why for v, why in case.wrong.items()}) if case.wrong else {}))
        print(json.dumps(line))


if __name__ == '__main__':
    main()
