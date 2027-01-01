"""H-225: one small design for each form that catre CAD writes since 1 January 2027, for a native session.

    python3 -m tools.designs225 build FOLDER     each design as a CATPart, and a list of what to change and what to expect

Every volume can be summed by hand, and the sum stands beside it. `edit` names one dimension by its feature and its role, and `after` the
volume once CATIA has updated. `tells` says what another volume would mean. Nothing here was opened in CATIA.
"""
import argparse
import json
from math import pi
from pathlib import Path


def rect(x, y, w, h):
    return dict(points=[[x, y], [x+w, y], [x+w, y+h], [x, y+h]], edges=[['line']]*4)


def pad(name, profile, to, start=0, **more):
    return {'kind': 'pad', 'name': name, 'plane': 'XY', 'from': start, 'to': to, 'profile': profile, **more}


HALF = .5**.5
# 60 by 40, and the corner at the top right has a radius of 10.
ROUNDED = dict(points=[[0, 0], [60, 0], [60, 30], [50, 40], [0, 40]], edges=[['line'], ['line'], ['arc', 50+10*HALF, 30+10*HALF], ['line'], ['line']])
CORNER = 100-25*pi
HELD = [['horizontal', 'e0'], ['vertical', 'e1'], ['tangent', 'e1', 'e2'], ['tangent', 'e2', 'e3'], ['parallel', 'e0', 'e3'], ['perpendicular', 'e0', 'e4'], ['radius', 'e2', 10],
        ['length', 'e4', 40], ['coincident', 'p0', 'O'], ['distance', 'p0', 'a0', 30], ['distance', 'p1', 'a0', 30], ['vertical', 'a0'], ['coincident', 'a0p', 'H'], ['distance', 'a0q', 'H', 40]]
ROW = dict(kind='rectpattern', axis='X', sense=1, count=3, step=30)
BOSS, BORE = pad('Boss', dict(circle=[-45, 0, 6]), 18, 10), dict(kind='hole', name='Bore', x=-45, y=0, diameter=4, depth=None)
#      what is new, the operations, the volume, the dimension that is changed and its value, the volume after it, what others would mean
DESIGNS = dict(
    D1_thin=('a thin wall', [pad('Plate', rect(-40, -40, 80, 80), 5), pad('Wall', rect(-20, -15, 40, 30), 30, 5, thin=[2, 0])], 32000+25*(1200-36*26),
             ('Wall', 'ThickThin1', 3), 32000+25*(1200-34*24), '39,400 before the edit: the first thickness lies outside the outline'),
    D2_held=('constraints with a help line', [pad('Plate', ROUNDED, 10, ties=HELD, aids=[['line', 30, 0, 30, 40]])], 10*(2400-CORNER),
             ('Plate', 'the distance of its right lower corner to the help line', 40), 10*(2800-CORNER), 'the volume stays: the sketch is not solved. An error at the sketch: a constraint is refused, or one too many'),
    D3_rows=('a pattern for each of two features', [pad('Plate', rect(-60, -20, 120, 40), 10), BOSS, BORE, dict(ROW, name='Row_1', features=['Boss']), dict(ROW, name='Row_2', features=['Bore'])],
             48000+3*pi*(36*8-4*18), ('Row_1', 'Nb1', 4), 48000+4*pi*36*8-3*pi*4*18, 'the first pattern alone has four places then, so the fourth boss has no bore'),
    D4_last=('a pocket up to last', [pad('Plate', rect(-30, -30, 60, 60), 20), dict(pad('Cut', rect(-5, -5, 10, 10), 1e4), kind='pocket', through=True)], 20*(3600-100),
             ('Plate', 'Length', 30), 30*(3600-100), '106,000 after the edit: the pocket kept a length of 20'),
    D5_plane=('a pad up to a plane', [dict(kind='plane', name='Top', of='XY', offset=34), pad('Plate', rect(-30, -30, 60, 60), 20), pad('Post', dict(circle=[0, 0, 10]), 34, upto=dict(to=dict(plane='Top')))], 72000+1400*pi,
              ('Top', 'Offset', 40), 72000+2000*pi, '76,398.230 after the edit: the pad kept its length'),
    D6_off=('a feature that is off', [pad('Plate', rect(-30, -30, 60, 60), 20), dict(pad('Cut', rect(-5, -5, 10, 10), 20, 10), kind='pocket', off=True)], 72000,
            ('Cut', 'switched on', None), 72000-1000, '71,000 before the edit: the switch is not read'),
    D7_whole=('a pattern of the solid so far', [pad('Plate', rect(-10, -10, 20, 20), 10), dict(pad('Cut', dict(circle=[0, 0, 4]), 10), kind='pocket'), dict(ROW, name='All', features=[])],
              3*10*(400-16*pi), ('All', 'Step1', 15), 10*(50*20-3*16*pi), '3,497.345: the pattern did nothing'),
)


def plan(name):
    from catre import studio
    return dict(schema=studio.SCHEMA, name=name, operations=DESIGNS[name][1])


def build(folder):
    from catre import studio
    folder, out = Path(folder), []
    folder.mkdir(parents=True, exist_ok=True)
    for name, (what, _, volume, edit, after, tells) in DESIGNS.items():
        raw, report = studio.write(plan(name), 'specification')
        (folder/f'{name}.CATPart').write_bytes(raw)
        out.append(dict(part=name, new=what, volume=round(volume, 3), feature=edit[0], dimension=edit[1], value=edit[2], after=round(after, 3), otherwise=tells, sha256=report['sha256']))
    (folder/'designs225.json').write_text(json.dumps(out, indent=1)+'\n', encoding='ascii')
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=['build'])
    parser.add_argument('folder')
    for one in build(parser.parse_args(argv).folder):
        print(f'{one["part"]:10} {one["volume"]:12,.3f}  {one["feature"]} {one["dimension"]} {one["value"]}  {one["after"]:12,.3f}')


if __name__ == '__main__':
    main()
