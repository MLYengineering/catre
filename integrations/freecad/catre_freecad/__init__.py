"""Local FreeCAD adapter for catre's existing STEP exchange CLI.

No CATIA, network, automatic installation or arbitrary Python execution.
The interpreter and checkout are explicitly configured by the operator.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import FreeCAD as App
import Part


def _convert(command, source, output):
    root_value = os.environ.get("CATRE_ROOT")
    python_value = os.environ.get("CATRE_PYTHON")
    if not root_value or not python_value:
        raise RuntimeError("Set CATRE_ROOT and CATRE_PYTHON before starting FreeCAD.")
    root = Path(root_value).resolve(strict=True)
    python = Path(python_value).absolute()
    if not (root / "catre" / "__main__.py").is_file() or not python.is_file():
        raise RuntimeError("Configure a catre checkout and its Python interpreter.")
    # FreeCAD's embedded Python and an external scientific Python can differ.
    env = os.environ.copy()
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP"):
        env.pop(key, None)
    proc = subprocess.run(
        [str(python), "-m", "catre", command, str(source), str(output)],
        cwd=root, env=env, capture_output=True, text=True, timeout=180, check=False,
    )
    if proc.returncode != 0 or not output.is_file() or output.stat().st_size == 0:
        msg = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError("catre refused the conversion: " + msg[-1200:])
    return proc.stdout


def _single(shape):
    if shape.isNull() or not shape.isValid() or len(shape.Solids) != 1:
        raise ValueError("Select exactly one valid solid.")
    # Accept a one-child wrapper, but no additional non-solid shapes.
    while shape.ShapeType == "Compound" and len(shape.childShapes()) == 1:
        shape = shape.childShapes()[0]
    if shape.ShapeType != "Solid":
        raise ValueError("Select a single solid, not a compound or assembly.")
    return shape


def _read(filename):
    source = Path(filename).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="catre-freecad-") as work:
        step = Path(work) / "shape.step"
        _convert("export-step", source, step)
        return _single(Part.read(str(step)))


def _add(doc, shape):
    obj = doc.addObject("Part::Feature", "CATPartSolid")
    obj.Label = "CATPart solid (STEP transfer)"
    obj.Shape = shape
    doc.recompute()
    return obj


def open(filename):
    shape = _read(filename)
    doc = App.newDocument("CATPart")
    try:
        _add(doc, shape)
    except Exception:
        App.closeDocument(doc.Name)
        raise
    return doc


def insert(filename, docname):
    shape = _read(filename)
    doc = App.getDocument(docname)
    doc.openTransaction("Import CATPart solid")
    try:
        _add(doc, shape)
        doc.commitTransaction()
    except Exception:
        doc.abortTransaction()
        raise
    return doc


def export(objects, filename):
    # Explicit selection avoids exporting intermediate feature solids.
    if len(objects) != 1 or not hasattr(objects[0], "Shape"):
        raise ValueError("Select one solid or PartDesign Body.")
    shape = _single(objects[0].Shape)
    destination = Path(filename).absolute()
    if destination.exists():
        raise FileExistsError("Choose an unused CATPart filename.")
    with tempfile.TemporaryDirectory(prefix="catre-freecad-") as work:
        step = Path(work) / "shape.step"
        output = Path(work) / "shape.CATPart"
        shape.exportStep(str(step))
        report = _convert("import-step", step, output)
        # Keep the no-overwrite guarantee even if another process creates the file.
        with destination.open("xb") as target:
            try:
                with output.open("rb") as source:
                    shutil.copyfileobj(source, target)
            except Exception:
                target.close()
                destination.unlink()
                raise
    App.Console.PrintMessage("catre: inferred R21 history from STEP; native CATIA acceptance untested.\n")
    App.Console.PrintMessage(report + "\n")
