"""Independent solid check for the stored CAAclean plate in H-135 and H-140."""
from math import acos, degrees, dist, pi, sqrt

from catre.cgm_check import counted, decode_targets, face_cycles, lift, objects, payload
from catre.check_document import read_regions
from catre.scope import need, read_graph, unpack
from tools.bore56 import trims


def _stages(raw):
    """Sew result faces from CGM and history only, independently of the point edit."""
    import cadquery as cq

    regions = read_regions(raw)
    scopes, cells, _ = read_graph(regions[23].payload)
    last, = [s for s in scopes.values() if s.flag and len(s.inputs) == 2]
    chain = [last]
    for _ in range(6):
        _, prior = chain[-1].inputs
        chain.append(scopes[prior])
    need(len(chain[-1].inputs) == 1, 'result chain')
    book = objects(regions[20].payload)
    walls = {w['tag']: w for w in trims(raw)}

    def wire(surface, loop):
        if len(loop) == 4:
            sides = []
            for _, _, _, curve, sense in loop:
                line = lift(book, surface, curve)
                sides.append(line if sense == 7 else line[::-1])
            need(all(a[1] == b[0] for a, b in zip(sides, sides[1:]+sides[:1])), 'open rectangle')
            return cq.Wire.makePolygon([a for a, _ in sides], close=True)
        need(len(loop) == 2, 'ring cardinality')
        x, y, z, mode, su, sv = unpack(payload(book, surface, 39), 0, '3dB2d')
        need(mode in (110, 238) and su == sv == 1, 'horizontal support')
        # Two halves may share a full circle or occupy separate semicircles.
        shared = loop[0][3] == loop[1][3]
        arcs = []
        for _, _, _, curve, _ in loop:
            (support,), data = decode_targets(curve, payload(book, curve, 25), 1)
            u, v, r, lo, hi, sign, _ = unpack(data, 0, '5dBd')
            need(surface == support and sign == 1 and r > 0 and
                 abs(hi-lo-(2 if shared else 1)*pi*r) < 1e-8, 'ring domain')
            arcs.append((x+u, y+v, r, lo, hi))
        a, b = sorted(arcs, key=lambda q: q[3])
        need(dist(a[:3], b[:3]) < 1e-8 and (shared or abs(a[4]-b[3]) < 1e-8), 'split ring')
        u, v, r, lo, _ = a
        return cq.Wire.makeCircle(r, (u, v, z), (0, 0, 1)).rotate(
            (u, v, z), (u, v, z+1), degrees(lo/r))

    def face(tag):
        paths = face_cycles(book, tag)
        surface = paths[0][0]
        if surface not in walls:
            outer, *inner = [wire(s, loop) for s, loop in paths]
            return cq.Face.makeFromWires(outer, inner)
        wall = walls[surface]
        x, y = wall['xy']
        r = wall['radius']
        lo, hi = wall['trim_z']
        # Each half is bounded by two longitudinal seams. Native Hole charts
        # start at a nonzero angle. The Pocket uses the unshifted chart.
        seams = []
        for _, _, _, curve, _ in paths[0][1]:
            (support,), data = decode_targets(curve, payload(book, curve, 24), 1)
            mode, u = unpack(data, 0, 'Hd')
            need(support == surface, 'wall support')
            if mode != 2:
                seams.append(u)
        first, second = sorted(seams)
        need(abs(second-first-pi*r) < 1e-8, 'wall interval')
        half = cq.Solid.makeCylinder(r, hi-lo, (x, y, lo), angleDegrees=180)
        side, = [f for f in half.Faces() if f.geomType() == 'CYLINDER']
        return side.rotate((x, y, lo), (x, y, hi), degrees(first/r))

    for scope in reversed(chain):
        root = scope.body
        for kind in (91, 101, 96):
            (root,), _ = counted(root, payload(book, root, kind))
        faces, _ = counted(root, payload(book, root, 97))
        targets = {int.from_bytes(cells[i].details[-5:-1], 'little') for i in scope.nodes}
        need(len(scope.nodes) == len(faces) == len(targets) and targets == set(faces), 'face roster')
        shell = cq.Shell.makeShell([face(tag) for tag in faces])
        need(shell.Closed() and shell.isValid(), 'open shell')
        solid = cq.Solid.makeSolid(shell)
        need(solid.isValid() and solid.Volume() > 0 and len(solid.Faces()) == len(faces),
             'invalid result')
        yield solid


def _targets(xy, height=25):
    """Fixture dimensions from the CAAclean R21 script and H-055."""
    import cadquery as cq

    solid = cq.Solid.makeBox(180, 100, height, (-90, -50, 0))
    yield solid
    for center, cuts in [
        ((-65, -25), [(5, 12)]), (xy, [(5, height)]), ((5, -25), [(5, 15), (9, 5)]),
        ((40, -25), [(4.188, 15)]), ((70, 20), [(4.5, 12)]), ((0, 25), [(10, 7)])
    ]:
        for radius, depth in cuts:
            solid = solid.cut(cq.Solid.makeCylinder(radius, depth, (*center, 0)))
        yield solid


def compare(before, after, xy):
    """Compare stored solids only. The caller must check specification freshness."""
    from tools.audit47 import delta

    old = (-30, -25)
    radius, height = 5, 25
    d = dist(xy, old)
    diameter = 2*radius
    overlap = (2*radius**2*acos(d/diameter)-d*sqrt(diameter**2-d*d)/2
               if d < diameter else 0)
    removed = height*pi*radius**2
    expected = 2*(removed-height*overlap)
    result = []
    for i, (a, b, left, right) in enumerate(zip(
            _stages(before), _stages(after), _targets(old), _targets(xy), strict=True)):
        error = max(delta(a, left), delta(b, right))
        change = delta(a, b)
        va, vb = a.Volume(), b.Volume()
        need(error < 1e-6 and abs(change-(expected if i >= 2 else 0)) < 1e-6
             and abs(va-vb) < 1e-6 and abs(va-left.Volume()) < 1e-6
             and abs(vb-right.Volume()) < 1e-6, 'stored stage difference')
        if i >= 2:
            # Removing equal volumes gives a signed shift in the remaining first moment.
            shift = (b.Center()-a.Center()).toTuple()[:2]
            inferred = [c-va*dx/removed for c, dx in zip(old, shift, strict=True)]
            need(dist(inferred, xy) < 1e-7, 'signed displacement')
        result.append(dict(faces=len(b.Faces()), volume_mm3=round(vb, 6),
                           reference_error_mm3=round(error, 8),
                           symmetric_difference_mm3=round(change, 8)))
    return dict(stages=result, inferred_xy_mm=[round(c, 8) for c in inferred])
