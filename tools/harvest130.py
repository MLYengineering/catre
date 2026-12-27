"""H-130: harvest. One macro builds features natively and saves each in four states.

The first native run gave nine native parts of one design. They answered more
than any study of foreign files, because we chose what they contain. This
module writes a macro that builds 28 small parts in the tester's session, one
feature each, and saves every part as built, with one dimension changed and
not yet updated, updated, and with the feature switched off. It opens no file
from us.

The saved parts are plaintext of our choosing: the difference between two
states of one part shows which attribute carries the dimension, how CATIA
marks a pending edit and what a switched-off feature leaves behind.

It writes the macro and reads a returned report. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

from tools import ladder121, twin96
from tools.twin96 import Design, Refused, near, need, number, write_new

SCHEMA = 'catre.harvest/1'
REPORT = 'harvest_report.txt'
HOSTS = {'catia': 'K_harvest.CATScript', 'wsh': 'K_harvest.vbs'}
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT/'examples/harvest'
STATES = ('built', 'pending', 'updated', 'off')
LIMIT = 16*1024*1024
FROM_LADDER = ('Exists', 'Text', 'Done', 'Sessions', 'Size', 'SolidVolume', 'SpaVolume', 'AnalyzeVolume',
               'Measure', 'Note', 'Num', 'Flag', 'Clean', 'Halt')
FROM_TWIN = ('BuildPlate', 'RadiusConstraint')
BLOCK = 100*60*20
PLATE = 140*80*16


def disc(diameter, length):
    return math.pi*diameter**2/4*length


@dataclass(frozen=True)
class Specimen:
    key: str
    family: str
    what: str
    make: tuple
    edit: tuple
    change: str
    built: float | None = None
    updated: float | None = None
    off: str = 'Feature'
    states: tuple = field(default=STATES)


def hole(*settings):
    """A blind Hole of 10 x 10 mm at the origin of the block, then the settings of the variant."""
    return ('Set Pad = Base(doc)', 'Set Hole = NewHole(doc, 0.0, 0.0, 10.0)', *settings, 'Set Feature = Hole')


TWIN = ('BuildPlate doc, Direction, id, True',
        'Set Pad = doc.Part.MainBody.Shapes.Item("Pad_Block")',
        'Set Pocket = doc.Part.MainBody.Shapes.Item("Pocket_Circle")')
TOP = ('"RSur:(Face:(Brp:(Pad_Block;2);None:();Cf11:());WithTemporaryBody;WithoutBuildError;'
       'WithSelectingFeatureSupport;MFBRepVersion_CXR15)"')

SPECIMENS = (
    Specimen('pad_len', 'pad', 'a block of 100 x 60 x 20 mm', ('Set Pad = Base(doc)', 'Set Feature = Pad'),
             ('Pad.FirstLimit.Dimension.Value = 25.0',), 'Pad length 20 to 25', BLOCK, 100*60*25),
    Specimen('pad_second', 'pad', 'the block with a second limit of 5 mm',
             ('Set Pad = Base(doc)', 'Pad.SecondLimit.Dimension.Value = 5.0', 'Set Feature = Pad'),
             ('Pad.SecondLimit.Dimension.Value = 8.0',), 'second limit 5 to 8', 100*60*25, 100*60*28),
    Specimen('pad_sym', 'pad', 'the block with a mirrored extent',
             ('Set Pad = Base(doc)', 'Pad.IsSymmetric = True', 'Set Feature = Pad'),
             ('Pad.FirstLimit.Dimension.Value = 25.0',), 'Pad length 20 to 25', 100*60*40, 100*60*50),
    Specimen('twin_pad', 'pad', 'the plate of the first run, 140 x 80 x 16 mm with a pocket of R15 x 10',
             (*TWIN, 'Set Feature = Pocket'), ('Pad.FirstLimit.Dimension.Value = 20.0',),
             'Pad length 16 to 20, the sequence of H-125', PLATE-disc(30, 10), 140*80*20-disc(30, 10)),
    Specimen('pocket_depth', 'pocket', 'the plate of the first run', (*TWIN, 'Set Feature = Pocket'),
             ('Pocket.FirstLimit.Dimension.Value = 12.0',), 'Pocket depth 10 to 12',
             PLATE-disc(30, 10), PLATE-disc(30, 12)),
    Specimen('pocket_through', 'pocket', 'the plate of the first run', (*TWIN, 'Set Feature = Pocket'),
             ('Pocket.FirstLimit.LimitMode = 2',), 'Pocket limit from a dimension to up to last',
             PLATE-disc(30, 10), PLATE-disc(30, 16)),
    Specimen('circle_radius', 'sketch', 'the plate of the first run', (*TWIN, 'Set Feature = Pocket'),
             ('RadiusConstraint(doc).Dimension.Value = RadiusConstraint(doc).Dimension.Value * 1.2',),
             'radius 15 to 18, as in the first run', PLATE-disc(30, 10), PLATE-disc(36, 10)),
    Specimen('plate_big', 'sketch', 'the same design with other numbers: 200 x 120 x 30 mm, R25 x 12',
             ('Set Pocket = Plate(doc, 100.0, 60.0, 30.0, 25.0, 12.0)', 'Set Feature = Pocket'),
             ('Pocket.Sketch.Constraints.Item(1).Dimension.Value = Pocket.Sketch.Constraints.Item(1).Dimension.Value * 1.2',),
             'radius 25 to 30', 200*120*30-disc(50, 12), 200*120*30-disc(60, 12)),
    Specimen('hole_blind', 'hole', 'a blind Hole of 10 x 10 mm with a flat bottom', hole(),
             ('Hole.Diameter.Value = 12.0',), 'diameter 10 to 12', BLOCK-disc(10, 10), BLOCK-disc(12, 10)),
    Specimen('hole_depth', 'hole', 'the same Hole', hole(), ('Hole.BottomLimit.Dimension.Value = 14.0',),
             'depth 10 to 14', BLOCK-disc(10, 10), BLOCK-disc(10, 14)),
    Specimen('hole_v', 'hole', 'a Hole with a V bottom of 120 degrees',
             hole('Hole.BottomType = 1', 'Hole.BottomAngle.Value = 120.0'), ('Hole.Diameter.Value = 12.0',),
             'diameter 10 to 12'),
    Specimen('hole_through', 'hole', 'a Hole up to the last face', hole('Hole.BottomLimit.LimitMode = 2'),
             ('Hole.Diameter.Value = 12.0',), 'diameter 10 to 12', BLOCK-disc(10, 20), BLOCK-disc(12, 20)),
    Specimen('hole_cbore', 'hole', 'a counterbored Hole, head 18 x 5 mm',
             hole('Hole.Type = 2', 'Hole.HeadDiameter.Value = 18.0', 'Hole.HeadDepth.Value = 5.0'),
             ('Hole.HeadDepth.Value = 7.0',), 'head depth 5 to 7',
             BLOCK-disc(10, 10)-(disc(18, 5)-disc(10, 5)), BLOCK-disc(10, 10)-(disc(18, 7)-disc(10, 7))),
    Specimen('hole_csink', 'hole', 'a countersunk Hole of 90 degrees',
             hole('Hole.Type = 3', 'Hole.HeadAngle.Value = 90.0', 'Hole.HeadDepth.Value = 3.0'),
             ('Hole.HeadDepth.Value = 4.0',), 'head depth 3 to 4'),
    Specimen('hole_cdrill', 'hole', 'a counterdrilled Hole',
             hole('Hole.Type = 4', 'Hole.HeadDiameter.Value = 18.0', 'Hole.HeadDepth.Value = 5.0',
                  'Hole.HeadAngle.Value = 120.0'), ('Hole.HeadDepth.Value = 7.0',), 'head depth 5 to 7'),
    Specimen('hole_taper', 'hole', 'a tapered Hole', hole('Hole.Type = 1'), ('Hole.Diameter.Value = 12.0',),
             'diameter 10 to 12'),
    Specimen('hole_thread', 'hole', 'a threaded Hole M10 with a pilot of 8.376 mm',
             hole('Hole.Diameter.Value = 8.376', 'Hole.ThreadingMode = 0', 'Hole.ThreadDiameter.Value = 10.0',
                  'Hole.ThreadPitch.Value = 1.5', 'Hole.ThreadDepth.Value = 8.0'),
             ('Hole.ThreadDepth.Value = 9.0',), 'thread depth 8 to 9',
             BLOCK-disc(8.376, 10), BLOCK-disc(8.376, 10)),
    Specimen('hole_moved', 'hole', 'the blind Hole', hole(), ('Hole.SetOrigin 20.0, 10.0, 0.0',),
             'origin from 0, 0 to 20, 10', BLOCK-disc(10, 10), BLOCK-disc(10, 10)),
    Specimen('shaft', 'revolve', 'a ring of 60 mm outer and 20 mm inner diameter, 20 mm high',
             ('Set Extra = Ring(doc)', 'Set Feature = Extra'), ('Extra.FirstAngle.Value = 270.0',),
             'angle 360 to 270', math.pi*(30**2-10**2)*20, math.pi*(30**2-10**2)*20*.75),
    Specimen('pattern_rect', 'pattern', 'the blind Hole in a rectangular pattern of 3 x 2',
             ('Set Pad = Base(doc)', 'Set Hole = NewHole(doc, 0.0, 0.0, 10.0)',
              'Set Extra = doc.Part.ShapeFactory.AddNewRectPattern(Hole, 3, 2, 15.0, 10.0, 1, 1, '
              'doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ), '
              'doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneZX), True, True, 0.0)',
              'Extra.Name = "Pattern_Test"', 'Set Feature = Extra'),
             ('Extra.FirstDirectionRepartition.InstancesCount.Value = 4',), 'instances in the first direction 3 to 4',
             BLOCK-6*disc(10, 10), BLOCK-8*disc(10, 10)),
    Specimen('mirror', 'pattern', 'a block of 50 x 60 x 20 mm beside the plane YZ, mirrored about it',
             ('Set Pad = Slab(doc, 10.0, -30.0, 60.0, 30.0, 20.0, "Block")',
              'Set Extra = doc.Part.ShapeFactory.AddNewMirror('
              'doc.Part.CreateReferenceFromObject(doc.Part.OriginElements.PlaneYZ))',
              'Extra.Name = "Mirror_Test"', 'Set Feature = Extra'),
             ('Pad.FirstLimit.Dimension.Value = 25.0',), 'Pad length 20 to 25', 2*50*60*20, 2*50*60*25),
    Specimen('boolean_add', 'body', 'the block and a second body of 40 x 40 x 30 mm, added',
             ('Set Pad = Base(doc)', 'Set Tool = SecondBody(doc, 30.0)',
              'Set Extra = doc.Part.ShapeFactory.AddNewAdd(Tool)', 'Set Feature = Extra'),
             ('ToolPad.FirstLimit.Dimension.Value = 35.0',), 'length in the second body 30 to 35',
             BLOCK+40*40*10, BLOCK+40*40*15),
    Specimen('boolean_remove', 'body', 'the block and a second body of 40 x 40 x 10 mm, removed',
             ('Set Pad = Base(doc)', 'Set Tool = SecondBody(doc, 10.0)',
              'Set Extra = doc.Part.ShapeFactory.AddNewRemove(Tool)', 'Set Feature = Extra'),
             ('ToolPad.FirstLimit.Dimension.Value = 15.0',), 'length in the second body 10 to 15',
             BLOCK-40*40*10, BLOCK-40*40*15),
    Specimen('fillet', 'dress-up', 'the block with a fillet of 3 mm on the edges of its top face',
             ('Set Pad = Base(doc)',
              'Set Extra = doc.Part.ShapeFactory.AddNewSolidEdgeFilletWithConstantRadius('
              'doc.Part.CreateReferenceFromName(""), 1, 3.0)',
              f'Extra.AddObjectToFillet doc.Part.CreateReferenceFromBRepName({TOP}, Pad)',
              'Extra.Name = "Fillet_Test"', 'Set Feature = Extra'),
             ('Extra.Radius.Value = 4.0',), 'radius 3 to 4'),
    Specimen('chamfer', 'dress-up', 'the block with a chamfer of 2 mm x 45 degrees on the edges of its top face',
             ('Set Pad = Base(doc)',
              'Set Extra = doc.Part.ShapeFactory.AddNewChamfer('
              'doc.Part.CreateReferenceFromName(""), 0, 1, 0, 2.0, 45.0)',
              f'Extra.AddElementToChamfer doc.Part.CreateReferenceFromBRepName({TOP}, Pad)',
              'Extra.Name = "Chamfer_Test"', 'Set Feature = Extra'),
             ('Extra.Length1.Value = 3.0',), 'length 2 to 3'),
    Specimen('shell', 'dress-up', 'the block as a shell of 2 mm, open at its top face',
             ('Set Pad = Base(doc)',
              f'Set Extra = doc.Part.ShapeFactory.AddNewShell('
              f'doc.Part.CreateReferenceFromBRepName({TOP}, Pad), 2.0, 0.0)',
              'Extra.Name = "Shell_Test"', 'Set Feature = Extra'),
             ('Extra.InternalThickness.Value = 3.0',), 'thickness 2 to 3',
             BLOCK-96*56*18, BLOCK-94*54*17),
    Specimen('sketch_cst', 'sketch', 'the block with a sketch that holds five kinds of constraint',
             ('Set Pad = Constrained(doc)', 'Set Feature = Pad'),
             ('Param.Dimension.Value = 110.0',), 'the length of one side 100 to 110'),
    Specimen('formula', 'knowledge', 'the block with a length parameter that drives the Pad through a formula',
             ('Set Pad = Base(doc)', 'Set Param = doc.Part.Parameters.CreateDimension("Height", "LENGTH", 20.0)',
              'Set Extra = doc.Part.Relations.CreateFormula("Formula_Height", "", '
              'Pad.FirstLimit.Dimension, "Height")', 'Set Feature = Pad'),
             ('Param.Value = 25.0',), 'the parameter 20 to 25', BLOCK, 100*60*25),
)
BY_KEY = {s.key: s for s in SPECIMENS}


def helpers():
    """Builders that several specimens share."""
    return [
        "' A rectangle on the plane XY from x1, y1 to x2, y2, padded by height.",
        'Function Slab(doc, x1, y1, x2, y2, height, tag)',
        '    Dim part, sketch, factory, made',
        '    Set part = doc.Part',
        '    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)',
        '    sketch.Name = "Sketch_" & tag',
        '    part.InWorkObject = sketch',
        '    Set factory = sketch.OpenEdition()',
        '    factory.CreateLine x1, y1, x2, y1',
        '    factory.CreateLine x2, y1, x2, y2',
        '    factory.CreateLine x2, y2, x1, y2',
        '    factory.CreateLine x1, y2, x1, y1',
        '    sketch.CloseEdition',
        '    part.InWorkObject = part.MainBody',
        '    part.Update',
        '    Set made = part.ShapeFactory.AddNewPad(sketch, height)',
        '    made.Name = "Pad_" & tag',
        '    part.Update',
        '    Set Slab = made',
        'End Function',
        '',
        "' The block of most specimens: 100 x 60 x 20 mm, centred on the origin.",
        'Function Base(doc)',
        '    Set Base = Slab(doc, -50.0, -30.0, 50.0, 30.0, 20.0, "Block")',
        'End Function',
        '',
        "' The design of the first run with other numbers. hx and hy are half the sides.",
        'Function Plate(doc, hx, hy, height, radius, depth)',
        '    Dim part, sketch, factory, circle, constraint, made',
        '    Set part = doc.Part',
        '    Set Pad = Slab(doc, -hx, -hy, hx, hy, height, "Block")',
        '    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)',
        '    sketch.Name = "Sketch_Circle"',
        '    part.InWorkObject = sketch',
        '    Set factory = sketch.OpenEdition()',
        '    Set circle = factory.CreateClosedCircle(0.0, 0.0, radius)',
        '    circle.CenterPoint = sketch.AbsoluteAxis.Origin',
        '    Set constraint = sketch.Constraints.AddMonoEltCst(14, part.CreateReferenceFromObject(circle))',
        '    constraint.Mode = 0',
        '    sketch.CloseEdition',
        '    part.InWorkObject = part.MainBody',
        '    part.Update',
        '    Set made = part.ShapeFactory.AddNewPocket(sketch, depth)',
        '    made.Name = "Pocket_Circle"',
        '    If Direction >= 0 Then made.DirectionOrientation = Direction',
        '    part.Update',
        '    Set Plate = made',
        'End Function',
        '',
        "' A blind Hole from the plane XY at x, y. If it removes nothing it is reversed.",
        'Function NewHole(doc, x, y, depth)',
        '    Dim part, before, made',
        '    Set part = doc.Part',
        '    before = SolidVolume(doc)',
        '    Set made = part.ShapeFactory.AddNewHoleFromPoint(x, y, 0.0, _',
        '        part.CreateReferenceFromObject(part.OriginElements.PlaneXY), depth)',
        '    made.Name = "Hole_Test"',
        '    made.Type = 0',
        '    made.BottomType = 0',
        '    made.Diameter.Value = 10.0',
        '    part.Update',
        '    If before - SolidVolume(doc) < before * 0.000001 Then',
        '        made.Reverse',
        '        part.Update',
        '        Note CurrentId & ".hole_reversed", "true"',
        '    End If',
        '    Set NewHole = made',
        'End Function',
        '',
        "' A profile from x 10 to 30 and y 0 to 20, turned about the vertical axis of the sketch.",
        'Function Ring(doc)',
        '    Dim part, sketch, factory, made',
        '    Set part = doc.Part',
        '    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)',
        '    sketch.Name = "Sketch_Ring"',
        '    part.InWorkObject = sketch',
        '    Set factory = sketch.OpenEdition()',
        '    factory.CreateLine 10.0, 0.0, 30.0, 0.0',
        '    factory.CreateLine 30.0, 0.0, 30.0, 20.0',
        '    factory.CreateLine 30.0, 20.0, 10.0, 20.0',
        '    factory.CreateLine 10.0, 20.0, 10.0, 0.0',
        '    sketch.CenterLine = factory.CreateLine(0.0, 0.0, 0.0, 40.0)',
        '    sketch.CloseEdition',
        '    part.InWorkObject = part.MainBody',
        '    part.Update',
        '    Set made = part.ShapeFactory.AddNewShaft(sketch)',
        '    made.Name = "Shaft_Test"',
        '    part.Update',
        '    Set Ring = made',
        'End Function',
        '',
        "' A second body with a block of 40 x 40 mm of the given height. The main body stays current.",
        'Function SecondBody(doc, height)',
        '    Dim part, sketch, factory, made',
        '    Set part = doc.Part',
        '    Set made = part.Bodies.Add()',
        '    made.Name = "Body_Tool"',
        '    Set sketch = made.Sketches.Add(part.OriginElements.PlaneXY)',
        '    sketch.Name = "Sketch_Tool"',
        '    part.InWorkObject = sketch',
        '    Set factory = sketch.OpenEdition()',
        '    factory.CreateLine -20.0, -20.0, 20.0, -20.0',
        '    factory.CreateLine 20.0, -20.0, 20.0, 20.0',
        '    factory.CreateLine 20.0, 20.0, -20.0, 20.0',
        '    factory.CreateLine -20.0, 20.0, -20.0, -20.0',
        '    sketch.CloseEdition',
        '    part.InWorkObject = made',
        '    part.Update',
        '    Set ToolPad = part.ShapeFactory.AddNewPad(sketch, height)',
        '    ToolPad.Name = "Pad_Tool"',
        '    part.InWorkObject = part.MainBody',
        '    part.Update',
        '    Set SecondBody = made',
        'End Function',
        '',
        "' The block from a sketch with a length, a distance, two directions and a right angle.",
        "' Param becomes the length constraint of the lower side.",
        'Function Constrained(doc)',
        '    Dim part, sketch, factory, a, b, c, d, cs, made',
        '    Set part = doc.Part',
        '    Set sketch = part.MainBody.Sketches.Add(part.OriginElements.PlaneXY)',
        '    sketch.Name = "Sketch_Block"',
        '    part.InWorkObject = sketch',
        '    Set factory = sketch.OpenEdition()',
        '    Set a = factory.CreateLine(-50.0, -30.0, 50.0, -30.0)',
        '    Set b = factory.CreateLine(50.0, -30.0, 50.0, 30.0)',
        '    Set c = factory.CreateLine(50.0, 30.0, -50.0, 30.0)',
        '    Set d = factory.CreateLine(-50.0, 30.0, -50.0, -30.0)',
        '    Set cs = sketch.Constraints',
        '    cs.AddMonoEltCst 10, part.CreateReferenceFromObject(a)',
        '    cs.AddMonoEltCst 13, part.CreateReferenceFromObject(b)',
        '    cs.AddBiEltCst 11, part.CreateReferenceFromObject(b), part.CreateReferenceFromObject(c)',
        '    cs.AddBiEltCst 1, part.CreateReferenceFromObject(a), part.CreateReferenceFromObject(c)',
        '    Set Param = cs.AddMonoEltCst(5, part.CreateReferenceFromObject(a))',
        '    sketch.CloseEdition',
        '    part.InWorkObject = part.MainBody',
        '    part.Update',
        '    Set made = part.ShapeFactory.AddNewPad(sketch, 20.0)',
        '    made.Name = "Pad_Block"',
        '    part.Update',
        '    Set Constrained = made',
        'End Function',
    ]


def script_lines(host):
    need(host in HOSTS, 'unknown_host')
    ladder = ladder121.procedures(ladder121.script_lines(Design(), 'catia'))
    twin = ladder121.procedures(twin96.script_lines(Design(), 'catia'))
    head = ['Language="VBSCRIPT"',
            f"' catre harvest of native features, schema {SCHEMA}, host {host}.",
            "' Written by tools/harvest130.py. Read docs/HARVEST.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro builds, one after another,",
            f"' {len(SPECIMENS)} small parts with one feature each. It saves every part four times:",
            "'   built, with one dimension changed and not yet updated, updated, and",
            "'   with the feature switched off.",
            "' It opens no file. A part that fails does not end the run.",
            f"' Every step is written to {REPORT} before it starts. If CATIA crashes, start",
            "' CATIA again and run the macro again: it skips the part that crashed.",
            "' It writes only into the folder that you name. It changes no setting, deletes",
            "' nothing and overwrites nothing. The saved parts contain the folder path. Use",
            "' a neutral folder.",
            '',
            'Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session',
            'Dim Direction, CurrentId, Pad, Pocket, Hole, Extra, Tool, ToolPad, Param, Feature',
            '']
    host_part = [line.replace('Folder that holds the ladder parts and nothing else', 'Empty folder for the harvest')
                 .replace('catre-ladder', 'catre-harvest').replace('catre ladder', 'catre harvest')
                 for line in ladder121.host_lines(host)]
    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    Blocked = False',
            '    VolumeSource = ""',
            '    Direction = -1',
            '    Set Current = Nothing',
            '    Set Fso = CreateObject("Scripting.FileSystemObject")',
            '    Folder = Ask()',
            '    If Folder = "" Then',
            '        Tell "No folder given. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FolderExists(Folder) Then',
            '        Tell "The folder does not exist. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Or Strangers() <> 0 Then',
            '        Tell "The folder must be empty or hold an earlier run of this macro. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first. Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    If Done("result=complete") Then',
            '        Tell "This folder holds a complete run. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FileExists(ReportPath) Then',
            f'        Note "schema", "{SCHEMA}"',
            f'        Note "host", "{host}"',
            '    End If',
            '    Session = Sessions() + 1',
            '    Note "s" & Session & ".session", "begin"',
            '    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)',
            '    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)',
            '    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)',
            '    Probe']
    main += [f'    Specimen "{s.key}"' for s in SPECIMENS]
    main += ['    Note "s" & Session & ".volume_source", VolumeSource',
             '    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "result", "complete"',
             f'        Tell "Done. Send {REPORT} and, if you can, the saved parts."',
             '    End If',
             'End Sub',
             '',
             "' Files in the folder that this macro did not write. The two macro files may lie there.",
             'Function Strangers()',
             '    Dim file, name',
             '    Strangers = 0',
             '    For Each file In Fso.GetFolder(Folder).Files',
             '        name = LCase(file.Name)',
             f'        If name <> "{REPORT}" And name <> "{HOSTS["catia"].lower()}" And name <> "{HOSTS["wsh"].lower()}" Then',
             '            If Left(name, 2) <> "h_" Or Right(name, 8) <> ".catpart" Then Strangers = Strangers + 1',
             '        End If',
             '    Next',
             'End Function',
             '',
             "' Which orientation of a pocket cuts into the plate of the first run. Once per session.",
             "' Without an answer the default of CATIA is kept and the volumes show the result.",
             'Sub Probe()',
             '    Dim candidate, doc, removed, found',
             '    On Error Resume Next',
             '    found = False',
             '    For candidate = -1 To 1',
             '        If Not found Then',
             '            Err.Clear',
             '            removed = -1',
             '            Set doc = CATIA.Documents.Add("Part")',
             '            removed = BuildPlate(doc, candidate, "probe", True)',
             '            If Err.Number <> 0 Then removed = -1',
             '            Err.Clear',
             '            doc.Close',
             '            Note "s" & Session & ".probe" & (candidate + 1), Num(removed)',
             '            If Abs(removed - 0.03944522025991649) < 0.0001 Then',
             '                Direction = candidate',
             '                found = True',
             '            End If',
             '        End If',
             '    Next',
             '    Err.Clear',
             '    Note "s" & Session & ".direction", Num(Direction)',
             'End Sub',
             '',
             "' One part. An error inside ends this part and not the run.",
             'Sub Specimen(id)',
             '    Dim failure, detail',
             '    If Blocked Then Exit Sub',
             '    If Done(id & ".begin=") Then',
             '        If Not Done(id & ".end=") Then Note id & ".end", "crashed"',
             '        Exit Sub',
             '    End If',
             '    Reason = ""',
             '    Stage = "start"',
             '    CurrentId = id',
             '    Set Current = Nothing',
             '    Set Feature = Nothing',
             '    Note id & ".begin", "1"',
             '    On Error Resume Next',
             '    SpecimenBody id',
             '    failure = Err.Number',
             '    detail = Err.Description',
             '    On Error GoTo 0',
             '    If failure = 0 Then',
             '        Note id & ".end", "complete"',
             '    Else',
             '        If Reason = "" Then Reason = "operation_failed"',
             '        Note id & ".stage", Stage',
             '        Note id & ".reason", Reason',
             '        Note id & ".error_number", Num(failure)',
             '        Note id & ".error_text", Clean(detail)',
             '        Park id',
             '        Note id & ".end", "stopped"',
             '    End If',
             'End Sub',
             '',
             'Sub SpecimenBody(id)',
             '    Dim doc',
             '    Stage = "new"',
             '    Set doc = CATIA.Documents.Add("Part")',
             '    Set Current = doc',
             '    Stage = "make"',
             '    Note id & ".mark.make", "begin"',
             '    Make id, doc',
             '    doc.Part.Update',
             '    Note id & ".make", "done"',
             '    Keep id, "built", doc',
             '    Stage = "edit"',
             '    Note id & ".mark.edit", "begin"',
             '    Edit id, doc',
             '    Note id & ".edit", "done"',
             "    ' Saved before any Update: the pending state.",
             '    Keep id, "pending", doc',
             '    Stage = "update"',
             '    Note id & ".mark.update", "begin"',
             '    doc.Part.Update',
             '    Note id & ".update", "done"',
             '    Keep id, "updated", doc',
             '    Stage = "off"',
             '    Note id & ".mark.off", "begin"',
             '    If Feature Is Nothing Then Halt "no_feature"',
             '    doc.Part.Inactivate Feature',
             '    doc.Part.Update',
             '    Note id & ".off", "done"',
             '    Keep id, "off", doc',
             '    Stage = "close"',
             '    doc.Close',
             '    Set Current = Nothing',
             'End Sub',
             '',
             "' Measure the part and save it under the name of its state.",
             'Sub Keep(id, label, doc)',
             '    Note id & "." & label & ".shapes", Size(doc.Part, True)',
             '    Measure id & "." & label, doc',
             '    doc.SaveAs Fso.BuildPath(Folder, "h_" & id & "_" & label & ".CATPart")',
             '    Note id & "." & label & ".saved", "done"',
             'End Sub',
             '',
             "' After a failure the open part is saved under its own name and closed,",
             "' so that the next part starts in an empty session.",
             'Sub Park(id)',
             '    On Error Resume Next',
             '    If Not Current Is Nothing Then',
             '        Current.SaveAs Fso.BuildPath(Folder, "h_" & id & "_stopped.CATPart")',
             '        Current.Close',
             '    End If',
             '    Err.Clear',
             '    Set Current = Nothing',
             '    If CATIA.Documents.Count <> 0 Then',
             '        Blocked = True',
             '        Note id & ".left_open", "true"',
             '    End If',
             'End Sub',
             '',
             "' Build the part of one specimen. Feature becomes what is switched off at the end.",
             'Sub Make(id, doc)',
             '    Select Case id']
    for s in SPECIMENS:
        main.append(f'        Case "{s.key}"')
        main += ['            '+line for line in s.make]
    main += ['        Case Else',
             '            Halt "unknown_specimen"',
             '    End Select',
             'End Sub',
             '',
             "' Change one dimension of the part. No Update follows here.",
             'Sub Edit(id, doc)',
             '    Select Case id']
    for s in SPECIMENS:
        main.append(f'        Case "{s.key}"')
        main += ['            '+line for line in s.edit]
    main += ['        Case Else',
             '            Halt "unknown_specimen"',
             '    End Select',
             'End Sub',
             '']
    main += helpers()+['']
    for name in FROM_TWIN:
        main += twin[name]+['']
    for name in ('CircleOf', 'CircleRadius'):
        main += ladder[name]+['']
    for name in FROM_LADDER:
        main += ladder[name]+['']
    tail = ['CATMain'] if host == 'wsh' else []
    return head+host_part+['']+main[:-1]+([''] if tail else [])+tail


def emit(host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(host))+'\r\n').encode('ascii')


def parse_report(text):
    need(len(text) <= 524288, 'report_too_large')
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        need(sep and re.fullmatch(r'[a-z0-9_.]+', key) and key not in out, 'bad_report_line')
        out[key] = value.strip()
    need(out.get('schema') == SCHEMA, 'unknown_schema')
    return out


def volume(obs, prefix):
    """Volume in mm3, or None. The report holds m3 from Space Analysis."""
    value = number(obs.get(prefix+'.volume'))
    if value is None:
        return None
    return value*1e9 if value < 1 else value


def read_specimen(obs, spec):
    k = spec.key
    states = {}
    for name in STATES:
        if f'{k}.{name}.shapes' not in obs and f'{k}.{name}.volume' not in obs:
            states[name] = None
            continue
        states[name] = dict(shapes=number(obs.get(f'{k}.{name}.shapes')), volume_mm3=volume(obs, f'{k}.{name}'),
                            measurable=obs.get(f'{k}.{name}.volume') != 'unmeasurable',
                            saved=obs.get(f'{k}.{name}.saved') == 'done')
    findings = []

    def compare(name, predicted, meaning):
        seen = states[name]
        if predicted is None or seen is None:
            return
        if seen['volume_mm3'] is None or not near(seen['volume_mm3'], predicted, .1):
            findings.append(f'{k}.{name}.volume_mm3: predicted {predicted:.2f} ({meaning}), '
                            f'observed {seen["volume_mm3"]}')

    compare('built', spec.built, 'as designed')
    compare('pending', spec.built, 'the solid before the edit')
    compare('updated', spec.updated, 'after the edit')
    marks = [key.split('.mark.')[1] for key in obs if key.startswith(k+'.mark.')]
    return dict(specimen=k, family=spec.family, what=spec.what, change=spec.change, run=True,
                end=obs.get(k+'.end', 'no_end_line'), stage=obs.get(k+'.stage'), reason=obs.get(k+'.reason'),
                error_number=obs.get(k+'.error_number'), error_text=obs.get(k+'.error_text'),
                last_mark=marks[-1] if marks else None, hole_reversed=obs.get(k+'.hole_reversed') == 'true',
                predicted_mm3=dict(built=spec.built and round(spec.built, 2),
                                   updated=spec.updated and round(spec.updated, 2)),
                states=states, states_saved=[n for n in STATES if states[n] and states[n]['saved']],
                findings=findings)


def judge(obs):
    """What the harvest brought in. A specimen that stopped is a result: its error text is CATIA's answer."""
    found = []
    for spec in SPECIMENS:
        if spec.key+'.begin' not in obs:
            found.append(dict(specimen=spec.key, family=spec.family, what=spec.what, run=False))
        else:
            found.append(read_specimen(obs, spec))
    ran = [f for f in found if f['run']]
    sessions = sorted({key.split('.')[0] for key in obs if re.fullmatch(r's\d+\.session', key)},
                      key=lambda s: int(s[1:]))
    return dict(
        schema=SCHEMA, result=obs.get('result', 'no_result_line'), host=obs.get('host'), sessions=len(sessions),
        catia={k: obs.get(f'{sessions[0]}.catia.{k}') if sessions else None
               for k in ('version', 'release', 'service_pack')},
        direction=obs.get(f'{sessions[0]}.direction') if sessions else None,
        specimens=found, specimens_run=len(ran),
        complete=[f['specimen'] for f in ran if f['end'] == 'complete'],
        stopped={f['specimen']: dict(stage=f['stage'], error=f['error_text']) for f in ran if f['end'] != 'complete'},
        states_saved=sum(len(f['states_saved']) for f in ran),
        volume_findings=[x for f in ran for x in f['findings']])


def check(folder):
    """Read a folder that the macro filled. Report no path of the tester."""
    folder = Path(folder)
    need(folder.is_dir() and (folder/REPORT).is_file(), 'not_a_harvest_folder')
    need(all(p.stat().st_size <= LIMIT for p in folder.iterdir() if p.is_file()), 'file_too_large')
    found = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    native, saved = True, 0
    for entry in found['specimens']:
        files = {}
        for label in (*STATES, 'stopped'):
            path = folder/f'h_{entry["specimen"]}_{label}.CATPart'
            if path.is_file():
                data = path.read_bytes()
                files[label] = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                                    catia_container=data[:7] == b'V5_CFV2')
                saved += 1
                native = native and files[label]['catia_container']
        entry['files'] = files
    found['files'] = saved
    # A stand-in saves small text files. Only CATIA containers count as a CATIA run.
    found['saved_by_catia'] = bool(saved and native)
    return found


def summary():
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    families = {}
    for s in SPECIMENS:
        families.setdefault(s.family, []).append(s.key)
    rows = [dict(specimen=s.key, family=s.family, part=s.what, change=s.change,
                 predicted_mm3=dict(built=s.built and round(s.built, 2), updated=s.updated and round(s.updated, 2)))
            for s in SPECIMENS]
    return dict(schema=SCHEMA, hypothesis='H-130', status='open', catia_tested=False, hosts=hosts,
                specimens=rows, families=families, states=list(STATES),
                parts_if_all_complete=len(SPECIMENS)*len(STATES))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia')
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h130.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            write_new(args.output, emit(args.host))
        elif args.command == 'summary':
            print(json.dumps(summary(), indent=2, allow_nan=False))
        else:
            print(json.dumps(check(args.folder), indent=2, allow_nan=False))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
