"""H-092 geometry check by STEP translation and independent solid construction."""
import argparse
from hashlib import sha256
import json
from math import acos, isfinite, pi, sqrt
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from catre.scope import need
from tools import interop92, reader_check
from tools.transfer86 import FIXED, THROUGH


def reference(shift=0):
    """Build the nominal v2 solid in mm, independently of any CATPart reader."""
    from cadquery import Solid

    def tool(key):
        x, y, radius = key
        return Solid.makeCylinder(radius, FIXED[key], (x, y, 0))

    x, y, radius = THROUGH
    stock = Solid.makeBox(150, 100, 31, (-75, -50, 0))
    solid = stock.cut(Solid.makeCylinder(radius, 31, (x+shift, y, 0)))
    # The concentric pair leaves an island in a 14 mm deep annular cut.
    solid = solid.cut(tool((38, 15, 22)).cut(tool((38, 15, 8))))
    for pocket in ((-45, -20, 12), (-35, 25, 8), (-5, 25, 8)):
        solid = solid.cut(tool(pocket))
    expected = 150*100*31 - pi*(10**2*31 + 12**2*9 + (22**2-8**2)*14 + 2*8**2*6)
    need(solid.isValid() and len(solid.Solids()) == 1 and
         abs(solid.Volume()-expected) < 1e-6, 'nominal volume')
    return solid


def difference(actual, nominal):
    """Account for both missing and excess material."""
    def volume(piece):
        need(piece.isValid(), 'invalid Boolean result')
        return sum(abs(s.Volume()) for s in piece.Solids())

    extra = volume(actual.cut(nominal))
    missing = volume(nominal.cut(actual))
    delta = extra + missing
    need(isfinite(delta) and abs(actual.Volume()-nominal.Volume()-extra+missing) < 1e-6,
         'Boolean volume balance')
    return dict(extra_mm3=round(extra, 8), missing_mm3=round(missing, 8),
                symmetric_difference_mm3=round(delta, 8), match=delta < 1e-6)


def displaced_difference():
    """Equal through bores with axes one mm apart, over 31 mm height."""
    radius = THROUGH[2]
    common = 2*radius**2*acos(1/(2*radius)) - sqrt(4*radius**2 - 1)/2
    return 2*31*(pi*radius**2-common)


def audit(folder, *, scratch=None):
    exe = shutil.which('cadmpeg')
    need(exe, 'cadmpeg required')
    nominal = reference()
    rows = {}
    with TemporaryDirectory(dir=scratch) as root:
        for label, path in interop92.inputs(folder, Path(root)).items():
            step = path.with_suffix('.step')
            check = reader_check.checked(path, exe)
            conv = reader_check.run([exe, 'convert', '--limits', 'service', str(path), '-o', str(step)])
            need(conv.returncode == 0 and step.is_file(), 'STEP transfer failed')
            info, solid = reader_check.inspect_step(step)
            need(solid is not None, 'expected one valid closed STEP solid')
            rows[label] = dict(sha256=sha256(path.read_bytes()).hexdigest(), cadmpeg=check,
                               eligible=reader_check.eligible(check), step=info,
                               delta=difference(solid, nominal))
            if label == 'candidate':
                shifted = difference(solid, reference(shift=1))
                need(abs(shifted['symmetric_difference_mm3']-displaced_difference()) < 1e-6,
                     'misplaced through bore')
    return dict(cases=rows, shifted_bore_1mm=shifted, native_edit_tested=False)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    print(json.dumps(audit(cli.parse_args().directory), indent=2))
