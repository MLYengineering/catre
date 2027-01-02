"""The constraints of the sketches of a part, for the program.

    of(curves, sketch)    entities and constraints as tools.sketch197 reads them, in the form of the CAD program, or None

tools.sketch197 was written before the solver of the program knew symmetry of lines, equal distances and distances to the edge
of a circle (H-197). What it lists as unsayable for that reason is added here. `left` counts the constraints that stay out.
"""
from math import dist

KEEP = {'id', 'type', 'x', 'y', 'r', 'c', 'p1', 'p2', 'construction', 'axis', 'hole', 'refs', 'value', 'reference', 'minted', 'rim'}


def of(curves, sketch):
    from tools import sketch197
    read = sketch197.sketch(curves, sketch)
    if not read['plane']:
        return None
    rows, left = [{k: v for k, v in c.items() if k in KEEP} for c in read['constraints']], 0
    for x in read['cannot']:
        if curves.kind(x['serial']) != 'ConstraintDYS' or x['why'] == 'a constraint that is switched off':
            continue
        more = _more(curves, x)
        if more:
            mode = curves.field(x['serial'], 'mode_integer')
            rows.append(dict(more, id=f'k{x["serial"]}', refs=x['refs'], **({'reference': True} if mode == 2 else {})))
        else:
            left += 1
    if not any(not c.get('minted') for c in rows) and not left:
        return None
    # A spline has no constraints of its own that the program could keep, and its points are those of its curve.
    shapes = [{k: v for k, v in e.items() if k in KEEP} for e in read['entities'] if e['type'] in ('point', 'line', 'circle', 'arc')]
    return dict(plane={k: list(v) for k, v in read['plane'].items()}, entities=shapes, constraints=rows, **({'left': left} if left else {}))


def _more(curves, x):
    """A constraint the solver has learned since."""
    name, sorts, value = x.get('constraint'), x.get('operands'), x.get('value')
    if name == 'symmetry' and sorts == 'LLL':
        return dict(type='symmetric')
    if name == 'equidistance' and sorts in ('LLP', 'PPP'):
        return dict(type='equidistant')
    if name == 'distance' and sorts in ('CC', 'CL', 'LC', 'CP', 'PC') and value:
        rim = _rim(curves, x, sorts, abs(value))
        return rim and dict(type='distance', value=abs(value), rim=rim)
    return None


def _rim(curves, x, sorts, value):
    """Which edges of the circles the distance is measured between: -1 takes the radius off, 1 adds it, 0 is no edge."""
    from tools.constraints191 import CLOSE
    from tools.sketch197 import many
    held = [curves.numbers(t) for t in many(curves.link(x['serial'], 'elts'))]
    held = [v or ([0., 0., 1., 0.] if r == 'H' else [0., 0., 0., 1.] if r == 'V' else [0., 0.]) for v, r in zip(held, x['refs'])]
    if 'L' in sorts:
        line, round_ = held if sorts == 'LC' else held[::-1]
        away = abs((round_[0]-line[0])*line[3]-(round_[1]-line[1])*line[2])
    else:
        away = dist(held[0][:2], held[1][:2])
    radii = [v[3] if k == 'C' else 0. for v, k in zip(held, sorts)]
    for a in (-1, 1, 0) if radii[0] else (0,):
        for b in (-1, 1, 0) if radii[1] else (0,):
            if (a or b) and abs(abs(away+a*radii[0]+b*radii[1])-value) < CLOSE:
                return [a, b]
    return None
