"""H-261: a loft in a body, `GSMLoft`. Read only.

    gives(doc, s), takes(doc, s)   the solid it makes and the one it works on: ShapeFeatureOut and ShapeFeatureIn
    read(doc, s, name)             the operation of the plan

`Sections` lists rows `GSMLoftSection`, and each names one outline in `SectionCurve` and the point where it is closed in
`SectionPoint`. `BooleanOperation` says what the loft does to the solid: 2 adds, 3 takes away.

Between two outlines CATIA joins the curves of one to those of the other by straight lines. What is longer than that, or has
guide curves or a spine, is not built here. CATMFBRP gives the row of the loft the volume of the loft alone, before it goes
into the body, so that is taken as it is stored (H-260).
"""
from catre.studio import demand

ADDS, CUTS = 2, 3


def _link(doc, s, name):
    return next(iter(doc.serials(doc.links[s]['links'].get(name) or [])), None)


def is_one(doc, s):
    """A GSMLoft that makes a solid. Another one is a surface."""
    return doc.objects[s]['kind'] == 'GSMLoft' and 'ShapeFeatureOut' in doc.links[s]['links']


def gives(doc, s):
    return _link(doc, s, 'ShapeFeatureOut')


def takes(doc, s):
    return _link(doc, s, 'ShapeFeatureIn')


def _value(doc, s, name):
    return next((f['value'] for f in doc.objects[s]['fields'] if f['name'] == name and f.get('value') is not None), None)


def off(doc, s):
    """`Activity2`: 1 on, 0 off. 93 and 1 of the lofts here."""
    return _value(doc, s, 'Activity2') == 0


def read(doc, s, name):
    from tools import skin260
    how = _value(doc, s, 'BooleanOperation') or ADDS
    demand(how in (ADDS, CUTS), 'a loft in a way that is not read')
    cut = dict(remove=True) if how == CUTS else {}
    return skin260.instead(doc, s, lambda held: [dict(kind='close', name=name, skin=held, **cut)] if held else _between(doc, s, name, how), 'solid')


def _between(doc, s, name, how):
    from tools import wire224
    own = doc.links[s]['links']
    demand(not own.get('Guides') and not own.get('Spine'), 'a loft with guide curves or a spine')
    rows = doc.serials(own.get('Sections') or [])
    demand(len(rows) == 2, 'a loft of more than two sections')
    sections = []
    for row in rows:
        place, rings, _ = wire224.framed(doc, _link(doc, row, 'SectionCurve'))
        demand(len(rings) == 1 and not rings[0].get('open'), 'a section of a loft that is no single outline')
        sections.append(dict(place, profile=rings[0]))
    return [dict(kind='loft' if how == ADDS else 'removedloft', name=name, sections=sections)]
