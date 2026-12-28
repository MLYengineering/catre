"""Analytic targets for the nine shipped H-144 plates, independent of edited bytes."""
from math import hypot, prod

from catre.scope import need
from tools import feature_review, features123


def predict(family: str, values: dict) -> dict:
    """Use the full editable_mm map and the fixed stock and locations of the originals."""
    dims = dict(values)

    def mm(name):
        x = dims.pop(name, None)
        need(type(x) in (float, int) and .01 <= x <= 100000, 'invalid or missing ' + name)
        return x

    small = family in ('K5.7', 'K5.13', 'K13', 'K14')
    width, length, height = features123.SMALL if small else features123.LARGE
    if family in ('K5.7', 'K14', 'K18', 'K19', 'K20'):
        height = mm('pad.height')
    stock = width, length, height
    cuts = []

    def blind(name):
        depth = mm(name + '.depth')
        need(depth < height, 'blind cut would break through')
        return depth

    def cylinder(x, y, diameter, end, start=0):
        r = diameter/2
        need(0 <= start < end <= height and abs(x)+r < width/2 and abs(y)+r < length/2,
             'cut outside stock')
        for u, v, s, lo, hi in cuts:
            need(hi <= start or end <= lo or hypot(x-u, y-v) > r+s, 'overlapping cuts')
        cuts.append((x, y, r, start, end))

    if family == 'K5.7':
        depth = blind('pocket')
        removed = 60*30*depth
        volume = prod(stock)-removed
        center = [0., 0., (prod(stock)*height-removed*depth)/(2*volume)]
    elif family == 'K5.13':
        cylinder(0, 0, 2*mm('pocket.radius'), blind('pocket'))
    elif family in ('K13', 'K14'):
        cylinder(-22, 13, mm('hole.diameter'), blind('hole') if family == 'K13' else height)
    elif family == 'K15':
        head, pilot = mm('hole.head_diameter'), mm('hole.diameter')
        need(head > pilot, 'missing shoulder')
        step = mm('hole.head_depth')
        cylinder(5, -25, head, step)
        cylinder(5, -25, pilot, blind('hole'), step)
    elif family == 'K16':
        depth = blind('hole')
        need(mm('hole.thread_depth') < depth, 'thread outside pilot')
        # M10 thread length changes the specification only. The pilot has a flat floor.
        cylinder(40, -25, 8.376, depth)
    elif family == 'K18':
        cylinder(-65, -25, mm('hole1.diameter'), blind('hole1'))
        cylinder(-30, -25, mm('hole2.diameter'), height)
    else:
        need(family in ('K19', 'K20'), 'unsupported plate')
        cylinder(0, 0, mm('pocket.diameter'), blind('pocket'))
        # The K20 baseline is on the negative side of both axes.
        x, y = (-mm('hole.offset_x'), -mm('hole.offset_y')) if family == 'K20' else (-55, -25)
        cylinder(x, y, mm('hole.diameter'), height)

    need(not dims, 'unexpected dimension')
    if cuts:
        volume, center = feature_review.moments(stock, cuts)
    shapes = 3 if family in ('K18', 'K19', 'K20') else 2
    return dict(volume_mm3=volume, centroid_mm=center, shapes=shapes)
