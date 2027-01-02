"""Run twice in separate FreeCADCmd processes on host.mjs output only."""
import json
import os
from pathlib import Path

import FreeCAD as App


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(doc, case, edited):
    for obj in doc.Objects:
        obj.touch()
    doc.recompute()
    name = case['object']
    driver = getattr(doc.getObject(name), case['prop']).Value
    shape = doc.Body.Shape
    check(all(o.isValid() for o in doc.Objects), 'invalid feature')
    check(shape.isValid() and len(shape.Solids) == 1, 'invalid solid')
    check(abs(driver - case['end' if edited else 'start']) < 1e-7, 'driver')
    if name == 'Hole016':
        check(abs(doc.Hole014.Diameter.Value - driver) < 1e-7, 'other hole group')
    if name == 'Pocket016' and edited:
        check(abs(doc.Sketch015.Placement.Base.y - 35) < 1e-7, 'support plane')
        check(not material(shape, 32.5) and material(shape, 37.5), 'cut side')
    check(abs(shape.Volume - case['after' if edited else 'before']) < 1e-5, 'volume')
    print('MATCH', case['object'], driver, shape.Volume, flush=True)


def material(shape, y):
    return shape.isInside(App.Vector(0, y, 45), 1e-7, False)


def change(doc, case):
    name = case['object']
    setattr(doc.getObject(name), case['prop'], case['end'])
    doc.recompute()
    if name == 'Pocket016':
        # The exported sketch starts at Y40. The source grows from Y0 toward +Y.
        check(abs(doc.Body.Shape.Volume - case['before']) < 1e-5, 'length alone')
        doc.Pocket016.Length = 5
        doc.recompute()
        shape = doc.Body.Shape
        check(abs(shape.Volume - case['after']) < 1e-5, 'equal volume control')
        check(material(shape, 32.5) and not material(shape, 37.5), 'opposite side')
        doc.Pocket016.Length = 35
        placement = doc.Sketch015.Placement
        placement.Base = App.Vector(0, 35, 0)
        doc.Sketch015.Placement = placement
    if name == 'Hole016':
        check(abs(doc.Body.Shape.Volume - case['after']) > 1, 'single group control')
        doc.Hole014.Diameter = case['end']


def run():
    folder = Path(os.environ['CATRE_HOST']).resolve()
    mode = os.environ['CATRE_STAGE']
    check(mode in ('edit', 'restart'), 'unknown stage')
    cases = json.loads((folder / 'targets.json').read_text())
    check(len(cases) == 4, 'expected four designs')
    for case in cases:
        name = case['object']
        saved = folder / (name + '_edited.FCStd')
        source = folder / (name + '.FCStd') if mode == 'edit' else saved
        doc = App.openDocument(str(source))
        try:
            if mode == 'edit':
                check(not saved.exists(), 'use a new folder')
                verify(doc, case, False)
                change(doc, case)
            verify(doc, case, True)
            if mode == 'edit':
                doc.saveAs(str(saved))
        finally:
            App.closeDocument(doc.Name)
    print('PASS', mode, App.Version()[:3], flush=True)


run()
