"""H-251. Write and reread the two collar files used by tools/cad/collars251.mjs."""
import json
import sys

from catre import studio
from tools import names190, native212


def supports(raw):
    """Follow the ribbons actually used by F, independently of studio.read's plan order."""
    rows, p = native212.Rows(raw), names190.Part.read(raw)
    shaft = rows.find('S')
    sketch, = rows.uses(shaft)
    elements = p.elements(sketch)

    def line(face):
        if face[:3] != ('E', shaft, '0') or len(face) != 4 or face[3][:2] != ('E', sketch):
            raise ValueError('expected one side of the Shaft sketch')
        element = elements[int(face[3][2])]
        if p.kind(element) != '2DLine':
            raise ValueError('expected a straight generator')
        return p._points(element)

    pairs = []
    for ribbon in rows.link(rows.find('F'), 'RibbonList'):
        for wrapper in rows.link(ribbon, 'ObjectList'):
            if (p.kind(wrapper) != 'FeatureIntersectionEdge' or p.link(wrapper, 'FirstOperand') != [shaft]
                    or p.value(wrapper, 'Resolution') != 120001 or p.value(wrapper, 'InfoInit') != 0):
                raise ValueError('unexpected intersection wrapper')
            left, right = p.faces_of(p.link(wrapper, 'AreteInit'))
            pairs.append([line(left), line(right)])
    return pairs


def reopen(data):
    if 'operations' in data:
        raw, report = studio.write(data)
        plan, notes = studio.read(raw)
        if notes:
            raise ValueError(notes)
        return dict(route=report['route'], plan=plan, pairs=supports(raw))
    raw, report = studio.one_solid(data, 'Collars')
    return dict(route=report['route'], stored=studio.solid(raw))


if __name__ == '__main__':
    print(json.dumps(reopen(json.loads(sys.stdin.readline())), allow_nan=False))
