"""H-225: the parts of the third native session, each with the volume and centroid it has to have.

    python3 -m tools.session225 list                 the cases and what each decides
    python3 -m tools.session225 build FOLDER         write the parts and check them offline
    python3 -m tools.session225 expect               the targets, from formulas alone

Nothing here has run in CATIA. The targets do not come from the writer: they are sums of simple bodies, written
out below. `build` refuses a part that does not read back as its design or leaves what public parts hold.
"""
import argparse
from dataclasses import dataclass, field
import hashlib
import json
from math import pi
from pathlib import Path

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
    more: dict = field(default_factory=dict)


PLATE = prism('pad', 'Plate', rect(-50, -30, 100, 60), 0, 20)
BLOCK = prism('pad', 'Block', rect(-30, -30, 60, 60), 0, 20)
WELL = prism('pocket', 'Well', dict(circle=[20, 10, 12]), 12, 20)
plate, block = box(-50, -30, 0, 100, 60, 20), box(-30, -30, 0, 60, 60, 20)


def well(depth):
    return total((1, plate), (-1, rod(20, 10, 20-depth, 12, depth)))


def ring(r):
    return total((1, block), *((-1, rod(x, y, 0, r, 20)) for x, y in ((18, 0), (0, 18), (-18, 0), (0, -18))))


def cases():
    b = dict(operations=(PLATE, WELL), before=well(8), block='B')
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
    key = json.dumps(case.operations, sort_keys=True)
    if key not in _MADE:
        _MADE[key] = studio.write(dict(schema=studio.SCHEMA, name=case.block, operations=[dict(o) for o in case.operations]),
                                  'specification')[0]
    raw = _MADE[key]
    return opened(raw) if case.form == 'open' else switched_off(raw, case.switched) if case.form == 'off' else raw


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


def switched_off(raw, name):
    """NewActivity 0 in one feature, at fixed width. CATIA changes nothing else there (H-189)."""
    from tools import rows172
    spec = rows172.specification(raw)
    doc = rows172.Spec(spec)
    for i in range(len(doc.spans)):
        o = doc.row(i)[0]
        if any(f['name'] == 'MMAlias' and f['value'] == name for f in o['fields']):
            f = next(f for f in o['fields'] if f['name'] == 'NewActivity')
            at = f['places'][0]
            demand(spec[at:at+1] == b'\x82' and raw.count(spec) == 1, 'the switch is not where it is expected')
            at += raw.index(spec)
            return raw[:at]+b'\x81'+raw[at+1:]
    raise Refused(f'no feature {name}')


def checks(case, raw):
    """What can be said offline: the design reads back, recipes, table, numbers in front of inputs."""
    from catre import studio
    from tools import recipes194, rows172, seen187
    back, notes = studio.read(raw)
    # A feature that is off stays in the plan, off. All else has to agree, for this form too.
    apart = studio.agrees(studio.checked(dict(schema=studio.SCHEMA, name=case.block, operations=[dict(o) for o in case.operations])), back)
    found = dict(reads_back=not notes and apart == ([f'{case.switched}: switched off in one of them'] if case.form == 'off' else []))
    found['recipes'] = sorted({str(f) for _, _, fs in recipes194.check(raw) for f in fs})
    rows = seen187.read(rows172.specification(raw))
    found['inputs_off_the_rule'] = sum(seen187.verdict(n, i) in ('later', 'earlier') for _, _, n, i, _ in seen187.inputs(rows))
    return found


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
    for case in cases() if args.command != 'build' else ():
        line = dict(case=case.key, form=case.form, decides=case.decides) if args.command == 'list' else \
            dict(case=case.key, volume=round(case.before[0], 3), centroid=[round(x, 4) for x in case.before[1]],
                 **(dict(edit=case.edit, volume_after=round(case.after[0], 3), centroid_after=[round(x, 4) for x in case.after[1]]) if case.edit else {}))
        print(json.dumps(line))


if __name__ == '__main__':
    main()
