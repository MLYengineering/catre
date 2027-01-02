"""Run only with FreeCADCmd, in a configured environment and a new folder."""
import os
from pathlib import Path
import sys
import math

import FreeCAD as App
import Part

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catre_freecad as bridge

def main():
    folder = Path(os.environ["CATRE_TEST_FOLDER"])
    folder.mkdir()
    path = folder / "base.CATPart"
    doc = App.newDocument("SyntheticPlate")
    block = Part.makeBox(100, 60, 12, App.Vector(-50, -30, 0))
    shape = block.cut(Part.makeCylinder(4, 12, App.Vector(-20, 10, 0)))
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = shape
    doc.recompute()
    bridge.export([obj], str(path))
    original = path.read_bytes()
    try:
        bridge.export([obj], str(path))
    except FileExistsError:
        pass
    else:
        raise AssertionError("overwrite accepted")
    assert path.read_bytes() == original
    loaded = bridge.open(str(path))
    recovered = loaded.getObject("CATPartSolid").Shape
    assert abs(recovered.Volume - shape.Volume) < 1e-5
    for a, b in ((shape, recovered), (recovered, shape)):
        assert a.cut(b).Volume < 1e-5
    mirror = block.cut(Part.makeCylinder(4, 12, App.Vector(20, 10, 0)))
    assert abs(mirror.Volume - recovered.Volume) < 1e-5
    assert math.isclose(mirror.cut(recovered).Volume, 192 * math.pi, abs_tol=1e-5)
    before = len(App.listDocuments())
    bad = folder / "bad.CATPart"
    bad.write_bytes(b"synthetic invalid input")
    try:
        bridge.open(str(bad))
    except RuntimeError:
        pass
    else:
        raise AssertionError("malformed file accepted")
    assert len(App.listDocuments()) == before
    for d in (loaded, doc):
        App.closeDocument(d.Name)
    print("PASS FreeCAD adapter", App.Version()[:3], flush=True)

import traceback
try:
    main()
except Exception:
    traceback.print_exc()
