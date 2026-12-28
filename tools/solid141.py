"""H-141. Compare K20's sewn CGM results with independent Boolean solids."""
from math import dist, pi

from catre.scope import need
from tools.audit74 import reconstruction


def _targets(height, xy):
    import cadquery as cq

    pad = cq.Solid.makeBox(180, 100, height, (-90, -50, 0))
    pocket = pad.cut(cq.Solid.makeCylinder(15, 10, (0, 0, 0)))
    through = pocket.cut(cq.Solid.makeCylinder(5, height, (*xy, 0)))
    return pad, pocket, through


def _mass(shape):
    need(shape.isValid(), 'invalid Boolean result')
    return sum(abs(piece.Volume()) for piece in shape.Solids())


def _difference(a, b):
    return _mass(a.cut(b)) + _mass(b.cut(a))


def _position(shape, height, xy):
    # Both the stock and the Pocket have zero first moment in X and Y.
    # Only the missing cylinder contributes, with the opposite sign.
    scale = -shape.Volume() / (25*pi*height)
    center = [v*scale for v in shape.Center().toTuple()[:2]]
    need(dist(center, xy) < 1e-7, 'signed Hole center')
    return [round(v, 8) for v in center]


def compare(before, after, xy):
    """Check both saves, their signed moments and the added 2 mm top layer."""
    import cadquery as cq

    old, new = reconstruction(before), reconstruction(after)
    _position(old[-1], 25, xy)
    inferred = _position(new[-1], 27, xy)
    slab = cq.Solid.makeBox(180, 100, 2, (-90, -50, 25))
    pierced = slab.cut(cq.Solid.makeCylinder(5, 2, (*xy, 25)))
    rows = []
    stages = zip(old, new, _targets(25, xy), _targets(27, xy), (slab, slab, pierced), strict=True)
    for stage, (a, b, left, right, layer) in enumerate(stages, 1):
        expected = 36000 - (50*pi if stage == 3 else 0)
        gain = b.Volume() - a.Volume()
        need(abs(gain-expected) < 1e-6, 'stage volume gain')
        error = max(_difference(a, left), _difference(b, right))
        need(error < 1e-6, 'stored stage difference')
        addition = b.cut(a)
        change = _mass(addition) + _mass(a.cut(b))
        mismatch = _difference(addition, layer)
        need(abs(change-expected) < 1e-6 and mismatch < 1e-6, 'added material')
        if stage == 3:
            _position(addition, 2, xy)
        rows.append(dict(faces=len(b.Faces()), volume_mm3=round(b.Volume(), 6),
                         gain_mm3=round(gain, 8), reference_error_mm3=round(error, 8),
                         symmetric_difference_mm3=round(change, 8),
                         layer_error_mm3=round(mismatch, 8)))
    return dict(stages=rows, inferred_xy_mm=inferred)


def step(executable, raised, xy, *, height=27):
    """Use a STEP-enabled cadmpeg build. Only an intermediate STEP is on disk."""
    from pathlib import Path
    import subprocess
    from tempfile import TemporaryDirectory
    from tools.reader_check import inspect_step

    need(height in (25, 27), 'unsupported STEP height')
    proc = subprocess.run([executable, 'convert', '--from', 'catia', '--to', 'step',
                           '--limits', 'service', '-'], input=raised, capture_output=True,
                          timeout=60, check=True)
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/'solid.step'
        path.write_bytes(proc.stdout)
        info, solid = inspect_step(path)
    need(info['valid'] and info['faces'] == 11, 'invalid STEP solid')
    error = _difference(solid, _targets(height, xy)[-1])
    analytic = (180*100-25*pi)*height-2250*pi
    need(error < 1e-6 and abs(solid.Volume()-analytic) < 1e-6,
         'STEP target mismatch')
    return dict(faces=info['faces'], inferred_xy_mm=_position(solid, height, xy),
                reference_error_mm3=round(error, 8))
