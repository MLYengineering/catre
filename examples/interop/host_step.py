"""Synthetic FreeCADCmd input and two independent references for the STEP bridge."""
import os
from pathlib import Path
import math

import FreeCAD as App
import Part


def plate(x, radius):
    block = Part.makeBox(100, 60, 12, App.Vector(-50, -30, 0))
    return block.cut(Part.makeCylinder(radius, 12, App.Vector(x, 10, 0)))


def run():
    path = Path(os.environ['CATRE_HOST']).resolve()
    mode = os.environ['CATRE_STAGE']
    if mode == 'source':
        out = path / 'stock.step'
        if out.exists():
            raise FileExistsError(out)
        plate(-20, 4).exportStep(str(out))
    elif mode == 'compare':
        solid = Part.read(str(path / 'edit.step'))
        if not solid.isValid() or len(solid.Solids) != 1:
            raise ValueError('invalid STEP result')
        for x, expected in [(-20, 0), (20, 300 * math.pi)]:
            control = plate(x, 5)
            if abs(control.Volume - solid.Volume) > 1e-5:
                raise ValueError('volume')
            for residual in (solid.cut(control), control.cut(solid)):
                if not math.isclose(residual.Volume, expected, abs_tol=1e-5):
                    raise ValueError('unexpected material difference')
                print('Residual mm3', x, residual.Volume, flush=True)
    else:
        raise ValueError('unknown stage')
    print('PASS', mode, flush=True)


run()
