"""Independent H-180 predictions from measured Gmsh section dimensions in mm.

These formulas use virtual sharp corners and elementary areas, with no STEP
reader or modelling kernel. By default an edit moves the tangencies of one
fillet, or one concentric pair at constant wall thickness. Pass all_corners=True
to change every equivalent bend. Volumes are in mm³.
"""
from math import pi


# A unit square minus the tangent quarter disk. The first moment is measured
# inward from the sharp edge, so it is 1/2 - (pi/4 - 1/3).
_LOSS = 1 - pi/4
_MOMENT = 5/6 - pi/4


def _radii(new, original, count, limit, all_corners):
    if not 0 < new < limit:
        raise ValueError('radius would remove a straight segment or a fillet')
    return (new,)*count if all_corners else (new,) + (original,)*(count-1)


def _bend_loss(radii, wall):
    return _LOSS * sum((r+wall)**2 - r**2 for r in radii)


def channel_volume(inner=5, top_d=14.5, *, all_corners=False):
    """U section extruded along Y. Only the +452.5 bore changes diameter."""
    radii = _radii(inner, 5, 2, 30, all_corners)
    if not 0 < top_d or max(top_d, 14.5)/2 >= 35 - max(radii):
        raise ValueError('both holes must fit entirely in the flat web')
    area = 80*40 - 70*35 - _bend_loss(radii, 5)
    return 1125*area - pi*(14.5**2 + top_d**2)*5/4


def channel_centroid_y(inner=5, top_d=14.5, *, all_corners=False):
    """Editing the opposite bore gives the same volume and negates this Y."""
    volume = channel_volume(inner, top_d, all_corners=all_corners)
    return -452.5*pi*(top_d**2 - 14.5**2)*5/4 / volume


def i_beam_volume(radius=15, *, all_corners=False):
    """The four concave fillets add material at the web/flange joins."""
    radii = _radii(radius, 15, 4, (150-7.1)/2, all_corners)
    area = 2*150*10.7 + 7.1*(300 - 2*10.7) + _LOSS*sum(r**2 for r in radii)
    return 1125*area


def lipped_volume(inner=2.3, *, all_corners=False):
    """28 by 15 section with a 12 mm opening between the lips."""
    radii = _radii(inner, 2.3, 4, (7.5 if all_corners else 8) - 2.3, all_corners)
    area = 28*15 - 23.4*10.4 - 12*2.3 - _bend_loss(radii, 2.3)
    return 200*area


def square_hollow_volume(inner=4, *, all_corners=False):
    """80 mm square tube, wall 4 mm."""
    radii = _radii(inner, 4, 4, 36 if all_corners else 68, all_corners)
    return 3800*(80**2 - 72**2 - _bend_loss(radii, 4))


def rectangular_hollow_volume(inner=0.5, *, right=False, all_corners=False):
    """Ideal 70 by 40 tube, wall 2 mm, mitred at z = 1740 - x.

    The single edited corner is at x=0, or at x=70 for right=True.
    Keep the ideal plane even if a source's trimmed surfaces deviate.
    """
    radii = _radii(inner, 0.5, 4, 18 if all_corners else 35.5, all_corners)
    # Integrate the cap height over the sharp ring and each corner loss.
    # An asymmetric edit changes the first moment as well as the area.
    volume = (70*40 - 66*36)*1705
    # Direction points inward from the chosen edge toward the tube centre.
    sides = (-1, -1, 1, 1) if right else (1, 1, -1, -1)
    for r, direction in zip(radii, sides):
        height = 1705 + direction*35
        volume -= _LOSS*(height*(r+2)**2 - (height - direction*2)*r**2)
        volume += direction*_MOMENT*((r+2)**3 - r**3)
    return volume
