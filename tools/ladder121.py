"""H-121: a ladder of generated parts, from a plain block to K5.13, in one macro run.

Four rungs climb: each adds one layer to the rung before it. Three controls
follow: K5.13 without its last corrections. The macro opens every part that lies
in the folder, in order, reads the tree, measures, updates, edits the radius
where one exists, and saves a copy. A part that fails does not end the run. After
a crash a second run skips the part that crashed and goes on with the next.

This module builds the three simpler rungs, writes the macro and judges a
returned report. It never starts CATIA.
"""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sys
import zipfile

from tools import accept106
from tools.accept106 import FLAGS, pocket, read_design, state
from tools.twin96 import DRIVING, RADIUS, Design, Refused, flag, lit, near, need, number, write_new

SCHEMA = 'catre.ladder/1'
REPORT = 'ladder_report.txt'
HOSTS = {'catia': 'K5_ladder.CATScript', 'wsh': 'K5_ladder.vbs'}
ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT/'examples/ladder'
NATIVE = ROOT/'examples/native'
BUNDLE = 'catre_ladder.zip'
# Files of the archive that may stay in the folder beside the parts.
KIT = ('K5_ladder.CATScript', 'K5_ladder.vbs', 'README.txt')
LIMIT = 16*1024*1024
REUSED = ('Has', 'Size', 'RadiusConstraint', 'SolidVolume', 'SpaVolume', 'AnalyzeVolume', 'Snapshot', 'Measure',
          'CircleOf', 'CircleRadius', 'Note', 'Num', 'Flag', 'Clean', 'Halt')


@dataclass(frozen=True)
class Rung:
    key: str
    file: str
    bytes: int
    adds: str
    pocket: str | None = None
    radius: bool = False
    built_here: bool = False
    control: bool = False

    @property
    def folder(self):
        return SHIPPED if self.built_here else NATIVE


# The climb: each rung adds one layer to the rung before it, all in the form of K5.13.
# The controls: K5.13 without its last corrections, one at a time. They run last.
RUNGS = (
    Rung('l1', 'L1_block.CATPart', 53027, 'the document itself: container, properties, part and product records, '
         'preview, one sketch of four lines, one Pad, the box solid, its history, modes and display',
         built_here=True),
    Rung('l2', 'L2_through.CATPart', 62551, 'a second sketch with a free circle, a Pocket through the plate, '
         'two cylindrical half walls, a curved display and the Pad and Pocket defaults', 'through', built_here=True),
    Rung('l3', 'L3_blind.CATPart', 62600, 'a Pocket of 10 mm with a floor face', 'blind', built_here=True),
    Rung('k513', 'K5_13.CATPart', 63418, 'a driving radius on the circle and its centre on the origin',
         'blind', True),
    Rung('k512', 'K5_12.CATPart', 63281, 'control: K5.13 without the line and point attributes of the sketch '
         'elements', 'blind', True, control=True),
    Rung('k511', 'K5_11.CATPart', 60818, 'control: also without the preview and the Pad and Pocket defaults',
         'blind', True, control=True),
    Rung('k59', 'K5_9.CATPart', 60818, 'control: also with the older mode order and identifier base',
         'blind', True, control=True),
)
BY_KEY = {rung.key: rung for rung in RUNGS}
NONCES = {'l1': 39721, 'l2': 39722, 'l3': 39723}


def build(key):
    """Bytes of one of the three rungs that this module generates, in the form of K5.13.

    Needs SciPy for the display. The plates are built twice. The build with the
    older mode order passes the full K1 verification. The build with the native
    mode order may differ from it in the mode stream and in nothing else.
    """
    from functools import partial
    from catre import k1
    from catre.body_modes import modes
    from catre.check_document import read_regions
    from catre.check_k1 import verify_k1
    from catre.cgm_pad import pad_journal
    from catre.construct import Block
    from catre.display import with_display
    from catre.document import project
    from catre.foundation import prism_defaults
    from catre.preview import attach, stream
    from catre.product import Identity
    from catre.q2 import pack_result, verify_q2
    from catre.spec_stream import assemble, build as fragment
    from tools.k511 import LINE_ID
    need(key in NONCES, 'not_built_here')
    size = (140, 80, 16)
    block, uid = Block(*size), Identity(1797670000, NONCES[key], line_id=LINE_ID)
    if key == 'l1':
        entries = project(uid, 'Q2.CATPart', block,
                          make=lambda b, *, identity: assemble(fragment(b, identity=identity), visual=True))
        raw = pack_result(uid, entries, pad_journal(block))
        verify_q2(raw)
        return attach(with_display(raw, variant='original'), stream(*size))
    part = k1.Plate(block, 15) if key == 'l2' else k1.Plate(block, 15, 10)
    blind = not part.through

    def plate(mode_builder):
        entries = k1.project(uid, 'K2.CATPart' if blind else 'K1.CATPart', part,
                             check=partial(k1.read_plate, blind=blind),
                             make=partial(k1.make_spec, bag=prism_defaults(size[2]), visual=True),
                             product_id=uid.line_id+87)
        journal = k1.journal(part)
        return with_display(k1.pack_result(uid, entries, journal,
                                           graph_builder=lambda c, s, a: k1.graph(c, s, a, journal),
                                           mode_builder=mode_builder), variant='curved')

    control, raw = plate(k1.modes), plate(modes)
    verify_k1(control, blind=blind)
    old, new = read_regions(control), read_regions(raw)
    changed = [i for i in new if new[i].payload != old[i].payload]
    need(list(old) == list(new) and changed == [30] and new[30].payload == modes(new[16].payload),
         'mode_stream_only')
    return attach(raw, stream(*size))


def procedures(lines):
    """Split macro lines into procedures by name, with the comment lines directly above each."""
    found, name, start = {}, None, 0
    for i, line in enumerate(lines):
        hit = re.match(r'(?:Sub|Function) (\w+)', line)
        if hit and name is None:
            name, start = hit.group(1), i
            while start and lines[start-1].startswith("'"):
                start -= 1
        elif name and line in ('End Sub', 'End Function'):
            found[name] = lines[start:i+1]
            name = None
    return found


def host_lines(host):
    if host == 'catia':
        return ['Function Ask()',
                '    Ask = InputBox("Folder that holds the ladder parts and nothing else, "'
                ' & "for example C:\\catre-ladder", "catre ladder")',
                'End Function',
                '',
                'Sub Tell(text)',
                '    MsgBox text, 0, "catre ladder"',
                'End Sub']
    return ['Dim CATIA',
            'Set CATIA = GetObject(, "CATIA.Application")',
            '',
            'Function Ask()',
            '    Ask = ""',
            '    If WScript.Arguments.Count >= 1 Then Ask = WScript.Arguments(0)',
            'End Function',
            '',
            'Sub Tell(text)',
            '    WScript.Echo text',
            'End Sub']


def script_lines(design, host):
    need(host in HOSTS, 'unknown_host')
    numbers = ' '.join(lit(v) for v in (design.width, design.depth, design.height,
                                        design.radius, design.cut, design.edit))
    r, d, e = lit(design.radius), lit(2*design.radius), lit(design.edit)
    shared = procedures(accept106.script_lines(design, 'catia'))
    head = ['Language="VBSCRIPT"',
            f"' catre ladder of generated parts, schema {SCHEMA}, host {host}.",
            "' Written by tools/ladder121.py. Read docs/LADDER.md before you run it.",
            "'",
            "' In an empty CATIA V5 session this macro opens, one after another, every",
            "' ladder part that lies in the folder you name. For each part it",
            "'   1. reads the tree and measures the solid as the file stored it,",
            "'   2. updates and measures again,",
            f"'   3. where the pocket has a driving radius, changes it from {design.radius:g} to {design.edit:g} mm,",
            "'      updates and measures,",
            "'   4. saves a copy and closes it.",
            "' A part that fails does not end the run. The next part is tried.",
            f"' Every step is written to {REPORT} before it starts. If CATIA crashes, start",
            "' CATIA again and run the macro again: it skips the part that crashed.",
            "' It writes only into that folder. It changes no setting, deletes nothing and",
            "' overwrites nothing. It opens only files with the names and byte sizes of the",
            "' ladder parts. The folder may hold the unpacked archive and nothing else.",
            '',
            'Dim Fso, ReportPath, Folder, Stage, Reason, Finished, VolumeSource, Current, Blocked, Session',
            '']
    main = ['Sub CATMain()',
            '    Stage = "start"',
            '    Reason = ""',
            '    Finished = False',
            '    Blocked = False',
            '    VolumeSource = ""',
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
            '    If Fso.GetFolder(Folder).SubFolders.Count <> 0 Then',
            '        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If CATIA.Documents.Count <> 0 Then',
            '        Tell "Close all CATIA documents first. Nothing was done."',
            '        Exit Sub',
            '    End If',
            f'    ReportPath = Fso.BuildPath(Folder, "{REPORT}")',
            '    If Parts() = 0 Or Fso.GetFolder(Folder).Files.Count <> Parts() + Written() Then',
            '        Tell "The folder must hold the unpacked archive and nothing else. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Done("result=complete") Then',
            '        Tell "This folder holds a complete run. Nothing was done."',
            '        Exit Sub',
            '    End If',
            '    If Not Fso.FileExists(ReportPath) Then',
            f'        Note "schema", "{SCHEMA}"',
            f'        Note "host", "{host}"',
            f'        Note "design", "{numbers}"',
            '    End If',
            '    Session = Sessions() + 1',
            '    Note "s" & Session & ".session", "begin"',
            '    Note "s" & Session & ".catia.version", Num(CATIA.SystemConfiguration.Version)',
            '    Note "s" & Session & ".catia.release", Num(CATIA.SystemConfiguration.Release)',
            '    Note "s" & Session & ".catia.service_pack", Num(CATIA.SystemConfiguration.ServicePack)']
    for rung in RUNGS:
        main.append(f'    Rung "{rung.key}", "{rung.file}", {bool(rung.pocket)}, {rung.radius}')
    main += ['    Note "s" & Session & ".volume_source", VolumeSource',
             '    If Blocked Then',
             '        Note "s" & Session & ".result", "blocked"',
             '        Tell "A part could not be closed. Close it without saving, then run the macro again."',
             '    Else',
             '        Note "result", "complete"',
             f'        Tell "Done. Send {REPORT}."',
             '    End If',
             'End Sub',
             '',
             "' One part. An error inside ends this part and not the run.",
             'Sub Rung(id, file, pocket, radius)',
             '    Dim path, failure, detail',
             '    path = Fso.BuildPath(Folder, file)',
             '    If Not Fso.FileExists(path) Then Exit Sub',
             '    If Blocked Then Exit Sub',
             '    If Done(id & ".begin=") Then',
             '        If Not Done(id & ".end=") Then Note id & ".end", "crashed"',
             '        Exit Sub',
             '    End If',
             '    Reason = ""',
             '    Stage = "start"',
             '    Set Current = Nothing',
             '    Note id & ".begin", Num(Fso.GetFile(path).Size)',
             '    On Error Resume Next',
             '    RungBody id, path, pocket, radius',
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
             'Sub RungBody(id, path, pocket, radius)',
             '    Dim doc, part, constraint, value, scale',
             '    Stage = "open"',
             '    Note id & ".mark.open", "begin"',
             '    Set doc = CATIA.Documents.Open(path)',
             '    Set Current = doc',
             '    Note id & ".open", "done"',
             '    Stage = "tree"',
             '    Set part = doc.Part',
             '    Note id & ".tree.shapes", Size(part, True)',
             '    Note id & ".tree.sketches", Size(part, False)',
             '    Note id & ".tree.pad", Flag(Has(part, "Pad_Block"))',
             '    Note id & ".tree.pocket", Flag(Has(part, "Pocket_Circle"))',
             '    Snapshot id & ".opened", doc',
             '    If Not Has(part, "Pad_Block") Then Halt "feature_missing"',
             '    If pocket Then',
             '        If Not Has(part, "Pocket_Circle") Then Halt "feature_missing"',
             '    End If',
             '    Stage = "first_update"',
             '    Note id & ".mark.first_update", "begin"',
             '    part.Update',
             '    Note id & ".first_update", "done"',
             '    Snapshot id & ".updated", doc',
             '    If radius Then',
             '        Stage = "radius"',
             '        Set constraint = RadiusConstraint(doc)',
             f'        If constraint.Mode <> {DRIVING} Then Halt "radius_not_driving"',
             '        value = constraint.Dimension.Value',
             '        scale = 0',
             f'        If Abs(value - {r}) < 0.001 Then scale = 1',
             f'        If Abs(value - {d}) < 0.001 Then scale = 2',
             '        If scale = 0 Then Halt "dimension_mismatch"',
             '        Note id & ".dimension_scale", Num(scale)',
             '        Stage = "edit"',
             '        Note id & ".mark.edit", "begin"',
             f'        constraint.Dimension.Value = {e} * scale',
             '        Note id & ".edit", "done"',
             '        Snapshot id & ".pending", doc',
             '        Stage = "edit_update"',
             '        Note id & ".mark.edit_update", "begin"',
             '        part.Update',
             '        Note id & ".edit_update", "done"',
             '        Snapshot id & ".edited", doc',
             '    End If',
             '    Stage = "save"',
             '    Note id & ".mark.save", "begin"',
             '    doc.SaveAs Fso.BuildPath(Folder, "ladder_" & id & ".CATPart")',
             '    Note id & ".save", "done"',
             '    Stage = "close"',
             '    doc.Close',
             '    Set Current = Nothing',
             'End Sub',
             '',
             "' After a failure the open part is saved under its own name and closed,",
             "' so that the next part starts in an empty session.",
             'Sub Park(id)',
             '    On Error Resume Next',
             '    If Not Current Is Nothing Then',
             '        Current.SaveAs Fso.BuildPath(Folder, "ladder_" & id & "_stopped.CATPart")',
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
             "' Ladder parts in the folder. A part with another byte size counts as a stranger.",
             'Function Parts()',
             '    Parts = 0']
    for rung in RUNGS:
        main.append(f'    Parts = Parts + Known("{rung.file}", {rung.bytes})')
    main += ['End Function',
             '',
             'Function Known(file, bytes)',
             '    Dim path',
             '    Known = 0',
             '    path = Fso.BuildPath(Folder, file)',
             '    If Not Fso.FileExists(path) Then Exit Function',
             '    If Fso.GetFile(path).Size = bytes Then Known = 1',
             'End Function',
             '',
             "' Files that an earlier run of this macro wrote, and the files of the archive.",
             'Function Written()',
             '    Written = Exists(ReportPath)']
    for rung in RUNGS:
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_{rung.key}.CATPart"))')
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "ladder_{rung.key}_stopped.CATPart"))')
    for name in KIT:
        main.append(f'    Written = Written + Exists(Fso.BuildPath(Folder, "{name}"))')
    main += ['End Function',
             '',
             'Function Exists(path)',
             '    Exists = 0',
             '    If Fso.FileExists(path) Then Exists = 1',
             'End Function',
             '',
             'Function Text()',
             '    Dim stream',
             '    Text = ""',
             '    If Not Fso.FileExists(ReportPath) Then Exit Function',
             '    Set stream = Fso.OpenTextFile(ReportPath, 1)',
             '    If Not stream.AtEndOfStream Then Text = stream.ReadAll',
             '    stream.Close',
             'End Function',
             '',
             'Function Done(mark)',
             '    Done = (InStr(Chr(10) & Text(), Chr(10) & mark) > 0)',
             'End Function',
             '',
             'Function Sessions()',
             '    Sessions = UBound(Split(Text(), ".session=begin"))',
             '    If Sessions < 0 Then Sessions = 0',
             'End Function',
             '']
    for name in REUSED:
        main += shared[name]+['']
    tail = ['CATMain'] if host == 'wsh' else []
    return head+host_lines(host)+['']+main[:-1]+([''] if tail else [])+tail


def emit(design=Design(), host='catia'):
    """The macro as bytes. ASCII with CRLF, as CATIA and cscript read it."""
    return ('\r\n'.join(script_lines(design, host))+'\r\n').encode('ascii')


def parse_report(text):
    need(len(text) <= 262144, 'report_too_large')
    out = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        key, sep, value = line.partition('=')
        need(sep and re.fullmatch(r'[a-z0-9_.]+', key) and key not in out, 'bad_report_line')
        out[key] = value.strip()
    need(out.get('schema') == SCHEMA, 'unknown_schema')
    return out


def expected(rung, radius, design):
    """Volume and centroid height of a rung whose pocket, if any, has this radius."""
    if rung.pocket is None:
        return design.block, design.height/2
    depth = design.height if rung.pocket == 'through' else design.cut
    removed = math.pi*radius**2*depth
    volume = design.block-removed
    return volume, (design.block*design.height/2-removed*depth/2)/volume


def solid_findings(seen, rung, radius, design, prefix, *, flags=True):
    if seen is None:
        return [f'{prefix}: not reached']
    want_volume, want_z = expected(rung, radius, design)
    out = []
    if seen['volume_mm3'] is None or not near(seen['volume_mm3'], want_volume, .1):
        out.append(f'{prefix}.volume_mm3: predicted {want_volume:.2f}, observed {seen["volume_mm3"]}')
    if seen['cog_z_mm'] is not None and not near(seen['cog_z_mm'], want_z, .01):
        out.append(f'{prefix}.cog_z_mm: predicted {want_z:.4f}, observed {seen["cog_z_mm"]}')
    if seen['cog_xy_mm'] is not None and max(map(abs, seen['cog_xy_mm'])) > .001:
        out.append(f'{prefix}.centre: predicted on the origin, observed centroid offset '
                   f'{seen["cog_xy_mm"][0]:.4f} {seen["cog_xy_mm"][1]:.4f} mm')
    if seen['pad_height'] is None or not near(seen['pad_height'], design.height, .001):
        out.append(f'{prefix}.pad_height: predicted {design.height:g}, observed {seen["pad_height"]}')
    if rung.pocket:
        if seen['circle_radius'] is None or not near(seen['circle_radius'], radius, .001):
            out.append(f'{prefix}.circle_radius: predicted {radius:g}, observed {seen["circle_radius"]}')
    if rung.pocket == 'blind':
        if seen['pocket_depth'] is None or not near(seen['pocket_depth'], design.cut, .001):
            out.append(f'{prefix}.pocket_depth: predicted {design.cut:g}, observed {seen["pocket_depth"]}')
    if flags:
        names = FLAGS if rung.pocket else ('pad_up_to_date', 'pad_inactive')
        for key in names:
            want = not key.endswith('inactive')
            if seen[key] is not want:
                out.append(f'{prefix}.{key}: predicted {want}, observed {seen[key]}')
    return out


def rung_steps(obs, rung, design):
    k = rung.key
    names = ('opened', 'updated')+(('pending', 'edited') if rung.radius else ())
    states = {name: state(obs, f'{k}.{name}', design) for name in names}

    def done(step):
        return [] if obs.get(f'{k}.{step}') == 'done' else [f'{k}.{step}: not done']

    tree = [f'{k}.tree.pad: predicted true, observed {obs.get(k+".tree.pad")}'] if obs.get(k+'.tree.pad') != 'true' else []
    if rung.pocket and obs.get(k+'.tree.pocket') != 'true':
        tree.append(f'{k}.tree.pocket: predicted true, observed {obs.get(k+".tree.pocket")}')
    steps = [('open', done('open')), ('tree', tree),
             ('stored_solid', solid_findings(states['opened'], rung, design.radius, design, f'{k}.opened', flags=False)),
             ('first_update', done('first_update')
              + solid_findings(states['updated'], rung, design.radius, design, f'{k}.updated'))]
    if rung.radius:
        scale = number(obs.get(k+'.dimension_scale'))
        updated, pending, edited = states['updated'], states['pending'], states['edited']
        driving = []
        if updated is None:
            driving.append(f'{k}.updated: not reached')
        else:
            for key, want in (('constraints', 1), ('constraint_type', RADIUS), ('constraint_mode', DRIVING),
                              ('constraint_status', 0)):
                if updated[key] != want:
                    driving.append(f'{k}.updated.{key}: predicted {want}, observed {updated[key]}')
            if scale not in (1, 2):
                driving.append(f'{k}.dimension_scale: predicted 1 or 2, observed {scale}')
        edit = done('edit')
        if pending is None:
            edit.append(f'{k}.pending: not reached')
        elif scale in (1, 2) and not near(pending['dimension'], design.edit*scale, .001):
            edit.append(f'{k}.pending.dimension: predicted {design.edit*scale:g}, observed {pending["dimension"]}')
        steps += [('driving_radius', driving), ('edit', edit),
                  ('edit_update', done('edit_update')
                   + solid_findings(edited, rung, design.edit, design, f'{k}.edited'))]
    steps.append(('save', done('save')+([] if obs.get(k+'.end') == 'complete'
                                        else [f'{k}.end: {obs.get(k+".end", "missing")}'])))
    return steps, states


def judge(obs):
    """One verdict per rung, in ladder order. The first step with a finding names the break."""
    design = read_design(obs)
    rungs = []
    for rung in RUNGS:
        k = rung.key
        if k+'.begin' not in obs:
            rungs.append(dict(rung=k, file=rung.file, adds=rung.adds, run=False))
            continue
        steps, states = rung_steps(obs, rung, design)
        failed = next((name for name, findings in steps if findings), None)
        marks = [key.split('.mark.')[1] for key in obs if key.startswith(k+'.mark.')]
        last = states.get('edited') or states.get('updated') or states.get('opened')
        rungs.append(dict(
            rung=k, file=rung.file, adds=rung.adds, run=True, end=obs.get(k+'.end', 'no_end_line'),
            stage=obs.get(k+'.stage'), reason=obs.get(k+'.reason'),
            error_number=obs.get(k+'.error_number'), error_text=obs.get(k+'.error_text'),
            last_mark=marks[-1] if marks else None, reported_bytes=number(obs.get(k+'.begin')),
            dimension_scale=number(obs.get(k+'.dimension_scale')),
            tree={name: obs.get(f'{k}.tree.{name}') for name in ('shapes', 'sketches', 'pad', 'pocket')},
            steps=[dict(step=name, passed=not findings, findings=findings) for name, findings in steps],
            first_failed_step=failed, passed=failed is None,
            measured=pocket(last, design) if rung.pocket else None,
            flags_on_open={key: states['opened'][key] for key in FLAGS} if states['opened'] else None))
    for entry in rungs:
        entry['control'] = BY_KEY[entry['rung']].control
    ran = [r for r in rungs if r['run']]
    climb = [r for r in ran if not r['control']]
    passed = [r['rung'] for r in climb if r['passed']]
    broken = next((r for r in climb if not r['passed']), None)
    controls = {r['rung']: (r['first_failed_step'] or 'passed') for r in ran if r['control']}
    sessions = sorted({key.split('.')[0] for key in obs if re.fullmatch(r's\d+\.session', key)},
                      key=lambda s: int(s[1:]))
    return dict(
        schema=SCHEMA, result=obs.get('result', 'no_result_line'), host=obs.get('host'), sessions=len(sessions),
        catia={k: obs.get(f'{sessions[0]}.catia.{k}') if sessions else None
               for k in ('version', 'release', 'service_pack')},
        volume_source=next((obs[f'{s}.volume_source'] for s in sessions if obs.get(f'{s}.volume_source')), None),
        rungs=rungs, rungs_run=len(ran), climb_passed=passed,
        highest_rung_passed=passed[-1] if passed and not broken else
        next((r['rung'] for r in reversed(climb) if r['passed']), None),
        first_break=dict(rung=broken['rung'], step=broken['first_failed_step'], adds=broken['adds'])
        if broken else None, controls=controls)


def known():
    """Digest of every ladder part, from the recorded sums."""
    out = {}
    for path in [SHIPPED/'SHA256SUMS', NATIVE/'SHA256SUMS']+sorted(NATIVE.glob('*.sha256')):
        for line in path.read_text(encoding='ascii').splitlines():
            digest, _, name = line.partition('  ')
            if re.fullmatch(r'[0-9a-f]{64}', digest) and name.endswith('.CATPart'):
                out[name] = digest
    return out


def check(folder):
    """Read a folder that the macro filled. Report no path of the tester."""
    folder = Path(folder)
    need(folder.is_dir() and (folder/REPORT).is_file(), 'not_a_ladder_folder')
    need(all(p.stat().st_size <= LIMIT for p in folder.iterdir() if p.is_file()), 'file_too_large')
    found = judge(parse_report((folder/REPORT).read_text(encoding='ascii', errors='replace')))
    sums = known()
    native = True
    for entry in found['rungs']:
        rung = BY_KEY[entry['rung']]
        source = folder/rung.file
        entry['original_matches_digest'] = (sha256(source.read_bytes()).hexdigest() == sums.get(rung.file)
                                            if source.is_file() else None)
        for label, name in (('saved', f'ladder_{rung.key}.CATPart'), ('stopped', f'ladder_{rung.key}_stopped.CATPart')):
            path = folder/name
            if path.is_file():
                data = path.read_bytes()
                entry[label] = dict(bytes=len(data), sha256=sha256(data).hexdigest(),
                                    catia_container=data[:7] == b'V5_CFV2')
                native = native and entry[label]['catia_container']
    saved = any('saved' in e or 'stopped' in e for e in found['rungs'])
    # A stand-in saves small text files. Only CATIA containers count as a CATIA run.
    found['saved_by_catia'] = bool(saved and native)
    return found


def readme():
    lines = ['catre ladder of generated CATIA V5 parts',
             '',
             'Read docs/LADDER.md in https://github.com/MLYengineering/catre before you run anything.',
             '',
             '1. Unpack this archive into a new empty folder with a neutral name.',
             '2. Start CATIA V5 with no document open, outside PLM.',
             '3. Run K5_ladder.CATScript (Tools, Macro, Macros) and enter the folder.',
             f'4. Send back {REPORT}.',
             '',
             'If CATIA crashes: start it again and run the macro again with the same folder.',
             'It skips the part that crashed.',
             '',
             'No generated part has been opened in CATIA before. The macros have run only',
             'against a stand-in.',
             '',
             'SHA-256 of the parts:']
    sums = known()
    lines += [f'{sums[rung.file]}  {rung.file}' for rung in RUNGS]
    return ('\r\n'.join(lines)+'\r\n').encode('ascii')


def bundle():
    """One archive with the seven parts, both macros and a short text. Stored, with fixed dates."""
    files = [(rung.file, (rung.folder/rung.file).read_bytes()) for rung in RUNGS]
    files += [(name, emit(Design(), host)) for host, name in HOSTS.items()]
    files.append((KIT[2], readme()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as archive:
        for name, data in files:
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.create_system = 3
            archive.writestr(info, data)
    return out.getvalue()


def summary():
    """Reproducible facts about the shipped ladder."""
    design = Design()
    hosts = {}
    for host, name in HOSTS.items():
        raw = emit(design, host)
        hosts[host] = dict(file=name, bytes=len(raw), lines=raw.count(b'\r\n'), sha256=sha256(raw).hexdigest())
    sums = known()
    rungs = []
    for rung in RUNGS:
        volume, z = expected(rung, design.radius, design)
        row = dict(rung=rung.key, file=rung.file, bytes=rung.bytes, sha256=sums.get(rung.file), adds=rung.adds,
                   control=rung.control, pocket=rung.pocket, radius_edit=rung.radius,
                   predicted=dict(volume_mm3=round(volume, 2), cog_z_mm=round(z, 4)))
        if rung.radius:
            volume, z = expected(rung, design.edit, design)
            row['predicted_after_edit'] = dict(volume_mm3=round(volume, 2), cog_z_mm=round(z, 4))
        rungs.append(row)
    packed = bundle()
    return dict(schema=SCHEMA, hypothesis='H-121', status='open', catia_tested=False, hosts=hosts, rungs=rungs,
                bundle=dict(file=BUNDLE, bytes=len(packed), sha256=sha256(packed).hexdigest()))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest='command', required=True)
    e = sub.add_parser('emit', help='write the macro to a new file')
    e.add_argument('output', type=Path)
    e.add_argument('--host', choices=sorted(HOSTS), default='catia')
    b = sub.add_parser('build', help='write one of the three rungs that are generated here')
    b.add_argument('rung', choices=[r.key for r in RUNGS if r.built_here])
    b.add_argument('output', type=Path)
    z = sub.add_parser('bundle', help='write the archive with parts, macros and a short text')
    z.add_argument('output', type=Path)
    c = sub.add_parser('check', help='read a folder that the macro filled')
    c.add_argument('folder', type=Path)
    sub.add_parser('summary', help='print the measurements kept in state/h121.json')
    args = cli.parse_args(argv)
    try:
        if args.command == 'emit':
            write_new(args.output, emit(Design(), args.host))
        elif args.command == 'build':
            write_new(args.output, build(args.rung))
        elif args.command == 'bundle':
            write_new(args.output, bundle())
        elif args.command == 'summary':
            print(json.dumps(summary(), indent=2, allow_nan=False))
        else:
            print(json.dumps(check(args.folder), indent=2, allow_nan=False))
    except (Refused, OSError) as exc:
        cli.error(str(exc) if isinstance(exc, Refused) else 'cannot read or create the file')
    return 0


if __name__ == '__main__':
    sys.exit(main())
