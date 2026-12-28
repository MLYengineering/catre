"""H-135. In-memory motion of one split-rim Hole on the R21 development plate.

The display remains stale. No native document is returned by the command.
"""
import argparse
from hashlib import sha256
import json
from math import dist, isfinite, pi
from pathlib import Path
from struct import pack, unpack, unpack_from

from catre.cgm_check import counted, decode_targets, face_cycles, payload
from catre.check_document import read_regions
from catre.scope import need
from catre.synchro import State
from tools import audit55, lineage70, motion115, pocket73, returned
from tools.mixed55 import Experiment, UNSUPPORTED
from tools.revisions85 import PAIRS

EPS = 1e-8


def _maps(raw, geo, stage, info, height):
    """Both the planar and cylinder parameters must support the same half-arc."""
    wall, = stage['faces']
    edges = {edge for r in stage['replacements'] for edge in r['edges']}
    arcs = {tag for sites in info['rims'].values() for tag, _ in sites}
    need(len(edges) == len(arcs) == 4, 'split rims')
    for face in wall['faces']:
        (surface, loop), = face_cycles(geo.book, face)
        origin, = unpack_from('<d', payload(geo.book, surface, 40), 16)
        sides, intervals = [], []
        for edge, _, _, trim, _ in loop:
            (support,), data = decode_targets(trim, payload(geo.book, trim, 24), 1)
            need(support == surface, 'trim support')
            if edge not in edges:
                mode, u, v, du, dv, lo, hi = unpack('<H6d', data)
                first, last = geo.incidence(edge)[2]
                heights = sorted(origin+v+dv*t for t in (first, last))
                need(mode == 0 and du == 0 and abs(dv) == 1 and lo <= first < last <= hi
                     and dist(heights, (0, height)) < EPS, 'side trim')
                sides.append(u)
                continue
            mode, axial, u, v = unpack('<H3d', data)
            intervals.append((u, v))
            mapping, arc, span = geo.incidence(edge)
            refs, tail = counted(mapping, payload(geo.book, mapping, 35))
            need(arc in arcs and refs == [arc, trim] and tail[:3] == b'\x0a\x03\x00'
                 and len(tail) == 83, 'split map')
            (plane,), data = decode_targets(arc, payload(geo.book, arc, 25), 1)
            _, _, r, lo, hi, _, phase = unpack('<5dBd', data)
            # Min/max Z on a half wall cannot distinguish a crossed entry and exit.
            z, = unpack_from('<d', payload(geo.book, plane, 39), 16)
            need(abs(z-(origin+axial)) < EPS, 'crossed opening')
            need(mode == 2 and span == [lo, hi]
                 and dist((u, v), (lo, hi)) < EPS
                 and abs(phase-(lo-pi*r/2)) < EPS, 'arc phase')
            want = (lo, hi, 0, u, v, 1, 0, lo, hi, 0)
            need(dist(unpack_from('<10d', tail, 3), want) < EPS, 'split intervals')
            edges.remove(edge)
            arcs.remove(arc)
        need(len(sides) == len(intervals) == 2 and
             all(dist(sorted(sides), interval) < EPS for interval in intervals), 'wall span')
    need(not edges and not arcs, 'incomplete split rims')
    # Preserve the observed near-zero seam residuals. K20 recomputes them.
    for field in geo.seam(wall):
        need(0 <= unpack_from('<d', raw, field.start)[0] < EPS, 'seam residual')


def _inspect(raw, *, height=25):
    e = Experiment(raw)
    need(e.s[83:94] == b'V5R21SP0HF0' and [s.kind for s in e.chain] == ['Pad']+['Hole']*5+['Pocket'],
         'expected R21 plate with five Holes')
    state = State(e.s, e.rows, e.w)
    need(not any(state.stale(i) for step in e.chain for i in (step.operation, step.result)),
         'pending operation')
    plate = audit55.plate(e, e.run()['records'])
    need(plate['height_binding']['agreement'] and plate['documented_through_length_matches_stock']
         and height in (25, 27) and plate['plate_candidate_mm'] == [180, 100, height], 'plate height')
    info, plans = motion115.locate(raw)
    need(not plans and not info['constraints'] and info['tool_bounds'] is not None
         and info['radius'] == 5 and all(len(v) == 2 for v in info['rims'].values()),
         'expected free point and split rims')
    chain = lineage70.trace(raw)
    stage = chain['stages'][1]
    need(stage['hole'] == info['hole'] and len(stage['replacements']) == 2,
         'through Hole order')
    _maps(raw, motion115.Geometry(read_regions(raw)), stage, info, height)
    return info, chain, pocket73.trace(raw), plate


def _values(info, xy):
    """Absolute scalar starts for the point, translated charts, wall, rims and boxes."""
    need(len(xy) == 2 and all(type(v) in (float, int) and -100 < v < 100 and isfinite(v)
                             for v in xy), 'finite signed XY required')
    r = info['radius']
    for axis, coord in enumerate(xy):
        for name, (_, at) in info['sites'].items():
            stride = 9 if name in ('point', 'section') else 8
            yield at+axis*stride, pack('<d', coord)
        for sites in info['rims'].values():
            for _, at in sites:
                yield at+axis*8, pack('<d', coord)
        # The section wire follows the wall at X+r. The tool spans the full bore.
        for side, sign in enumerate((-1, 1)):
            offset = axis*8+side*4
            wire = coord+r if axis == 0 else coord
            yield info['bounds'][1]+offset, pack('<f', wire+sign*.001)
            yield info['tool_bounds'][1]+offset, pack('<f', coord+sign*r+sign*.1)


def _changes(raw, info, xy):
    end = 0
    for (at, old), (target, new) in zip(sorted(_values(info, info['xy'])),
                                         sorted(_values(info, xy)), strict=True):
        need(end <= at == target and len(new) == len(old)
             and raw[at:at+len(old)] == old, 'overlap or inconsistent field')
        end = at+len(old)
        if old != new:
            yield at, new


def _verify(before, after, xy, original):
    """Re-read ownership and shape, then reject every unexplained byte."""
    info, *fixed = original
    moved, *observed = _inspect(after)
    need(moved['xy'] == tuple(xy) and moved == dict(info, xy=tuple(xy)), 'wrong signed position')
    need(observed == fixed, 'changed siblings or lineage')
    end = 0
    for at, data in _changes(before, info, xy):
        need(before[end:at] == after[end:at] and after[at:at+len(data)] == data,
             'unexplained byte change')
        end = at+len(data)
    need(before[end:] == after[end:], 'unexplained byte change')


def _move(raw, xy):
    """Intermediate bytes only. Never write, display or submit them to CATIA."""
    original = _inspect(raw)
    work = bytearray(raw)
    for at, data in _changes(raw, original[0], xy):
        work[at:at+len(data)] = data
    result = bytes(work)
    _verify(raw, result, xy, original)
    return result


def inputs(folder):
    for digest in PAIRS['plate']:
        path = folder/digest
        need(path.resolve().is_relative_to(folder.resolve()), 'development path')
        raw = returned.read(path, 1024*1024)
        need(isinstance(raw, bytes) and sha256(raw).hexdigest() == digest, 'development hash')
        yield raw


def _display(raw, moved, original, xy):
    """Follow the history-selected face and edge tags into the old display."""
    from catpart.geometry.export import export_mesh_with_faces
    from tools.precision67 import FACE, ARC

    info, chain, _, _ = original
    old = info['xy']
    stage = chain['stages'][1]
    faces = stage['faces'][0]['faces']
    edges = [e for r in stage['replacements'] for e in r['edges']]
    display = read_regions(moved)[36]
    need(display == read_regions(raw)[36], 'display changed during model trial')
    # Negative control. Move only the analytic centers within a copy of the
    # cached display. These do not move its compressed mesh vertices.
    control = bytearray(moved)
    for tags, marker in [(faces, FACE), (edges, ARC)]:
        for tag in tags:
            key = pack('<I', tag)+marker
            need(display.payload.count(key) == 1, 'display record')
            p = display.offset+display.payload.index(key)+len(key)
            fields = [(p, '>2f')]
            if marker == FACE:
                fields.append((p+48, '<2f'))
            for at, fmt in fields:
                need(unpack_from(fmt, moved, at) == old, 'display center')
                control[at:at+8] = pack(fmt, *xy)
    report, vertices, triangles, groups = export_mesh_with_faces(moved)
    need(all(export_mesh_with_faces(x)[1:3] == (vertices, triangles) for x in (raw, bytes(control))),
         'changed mesh')

    def rings(center):
        return [sum(abs(dist((x, y), center)-info['radius']) < .0001 and abs(z-level) < .00001
                    for x, y, z in vertices) for level in (0, 25)]

    return dict(vertices=len(vertices), triangles=len(triangles), groups=len(groups),
                old_rims=rings(old), target_rims=rings(xy), warnings=len(report['warnings']),
                duplicate_pin=any(w.get('class') == 'curve-entry-loops-exported-dup-pin'
                                  for w in report['warnings']),
                mesh_unchanged_after_center_control=True)


def report(folder, *, solid=False, display=False):
    raw, pending = inputs(folder)
    original = _inspect(raw)
    info = original[0]
    try:
        _inspect(pending)
    except ValueError as exc:
        need(str(exc) == 'pending operation', 'unexpected refusal')
    else:
        raise ValueError('pending plate passed')
    trials = []
    for xy in ((-25, -25), (-30, -20)):
        moved = _move(raw, xy)
        need(_move(moved, info['xy']) == raw, 'inverse')
        fields = list(_changes(raw, info, xy))
        trial = dict(target_mm=list(xy), changed_bytes=sum(a != b for a, b in zip(raw, moved, strict=True)),
                     binary64=sum(len(v) == 8 for _, v in fields), binary32=sum(len(v) == 4 for _, v in fields),
                     exact_inverse=True)
        if solid:
            from tools.stage135 import compare
            trial['solid'] = compare(raw, moved, xy)
        if display:
            trial['display'] = _display(raw, moved, original, xy)
        trials.append(trial)
    return dict(hypothesis='H-135', status='model_only', native_edit_verified=False, display_rebuilt=False,
                point_constraints=len(info['constraints']), source_mm=list(info['xy']),
                pending_pad_refused=True, trials=trials)


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local SHA-named H-048 inputs')
    cli.add_argument('--solid', action='store_true', help='sew all stages with CadQuery')
    cli.add_argument('--display', action='store_true', help='check for stale mesh with the pinned reader')
    a = cli.parse_args(argv)
    try:
        result = report(a.directory, solid=a.solid, display=a.display)
    except UNSUPPORTED + (OSError, ImportError, RuntimeError, ArithmeticError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
