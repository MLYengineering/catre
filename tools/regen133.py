"""H-133. Rebuild a known plate from a synchronized and a pending radius save.

Only synthetic documents can be emitted. No bytes from either input are
spliced into the output. The comparison target is read after regeneration.
"""
import argparse
from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import json
from math import dist
from pathlib import Path
from secrets import randbelow
from time import time

from catre.k59_measure import measure
from catre.mounting_io import MAX_BYTES, publish
from catre.radius import observations
from catre.scope import need
from catre.synchro import STALE
from tools import (empty132, k513, key80, mesh133, pad125, pending131, returned,
                   saved122, sketch95, sketch_links94, sketch_math95, topology133, twin96)


@lru_cache(maxsize=1)
def _baseline():
    return k513.build()[0]


def _options(snap):
    """Both operations derive their direction from their own profile in this layout."""
    e = snap.e
    options = []
    for step in e.chain:
        op = step.operation
        axis = e.link(op, 'Direction', 'Axis1')
        profile = e.link(op, 'Profile', 'Profile')
        need(snap.state.links[axis]['Direction'] == profile
             and e.node(axis, 'Axis1').refs['Direction'] == snap.ids[profile], 'profile direction')
        for label in ('StartLimit', 'EndLimit'):
            limit = e.link(op, label, 'Limit')
            row = e.rows[snap.state.links[limit]['Type']]
            need(row.kind == 'PrismLimitType' and e.s[row.end-3:row.end] == b'\x81\x81I',
                 'unsupported limit')
        for i, keys in [(axis, ('OX', 'OY', 'OZ', 'Rev')),
                        (op, ('Activity', 'NewActivity', 'Thin', 'Sym', 'MergeThin', 'NeutralFiber'))]:
            values = saved122.items(e.s, e.rows[i], e.w)
            for key in keys:
                value, = [v for k, v in values if k == key]
                options.append(value)
    return options


def _synchronized(raw, radius):
    """Require one live, bound, origin-attached circle and the measured blind cut."""
    a = pad125.Snapshot(raw)
    empty132._design(a.regions, expected_radius=radius)
    e = a.e
    pad, pocket = e.chain
    need(len(e.rows) == 79 and a.mm == 16 and e.length(
        e.link(pocket.operation, 'EndLimit', 'Limit'), 'Length', 'Depth')['mm'] == 10, 'dimensions')
    need(_options(a) == _options(pad125.Snapshot(_baseline())), 'changed operation options')
    key80.bindings(e.s)
    binding, = observations(e.s)
    state = a.state
    _, flags, _ = state.spread(binding['length'])
    need(not a.product_flag & STALE and not state.stale(binding['length'])
         and not any(state.stale(i) for i in flags)
         and all(state.stale(i) == (state.role(i) == 'open')
                 for i in state.fields if state.role(i) != 'none'), 'pending reference')
    block, cut = returned.sketches(raw)
    circle, = cut['circles']
    dim, = cut['dimensions']
    need((block['ea'], cut['ea']) == (pad.sketch, pocket.sketch)
         and dim['type'] == 44 and dim['targets'] == [circle['ea']]
         and dim['length'] == binding['length'] and dim['constraint'] == binding['constraint']
         and binding['numeric_code'] in (130, 131)
         and circle['center'] == cut['axes'][0] and circle['xy'] == [0, 0]
         and dim['mm'] == circle['radius'] == binding['stored'] == binding['radius'] == radius,
         'radius constraint')
    need(all(s['closed'] and sketch_links94.wire_support(raw, s)['matched'] for s in (block, cut)),
         'wire support')
    return block, cut


def _same_profiles(before, after):
    for a, b in zip(before, after, strict=True):
        delta = sketch95.compare(a, b)
        need(delta['same_ordered_geometry'] and not delta['dependency_delta'], 'profile mismatch')


def _driver(source, pending):
    body = pad125.Snapshot(source).e.rows[3].kind
    need(body in ('HybridBody', 'MechanicalTool'), 'unsupported body')
    plan = pending131._Plan(source, body)
    a = plan.before
    empty132._activity(a.e.s, active=True)
    if plan.native:
        a.hybrid()
    else:
        need(source == _baseline(), 'expected canonical K5.13')
    block, cut = _synchronized(source, 15)
    need(cut['dimensions'][0]['length'] == plan.length, 'unrelated driver')
    target = pad125.Snapshot(pending).e.node(plan.length, 'LENGTH').value
    design = twin96.Design(edit=target)
    paired = plan.compare(pending, expected_radius=target)
    need(paired['display_matches'] is True, 'old display unverified')
    mesh = mesh133.compare(source, pending, design.radius)
    if plan.native:
        need(mesh is not None, 'native pair requires the pinned mesh reader')
    if mesh is not None:
        need(mesh['same_oriented_groups'], 'pending display groups changed')

    # Type 44 supplies only one equation. Hold the two coordinates solely
    # because the verified Center link names the sketch origin.
    solved = sketch_math95.analyze(cut, outline=block, radius=target, fix_center=True)
    edit = solved['edit']
    need(solved['center_link'] == 'origin' and solved['valid'] and edit['valid']
         and edit['center_mm'] == [0, 0] and edit['radius_mm'] == target
         and edit['dof'] == 0 and edit['max_residual_mm'] == 0, 'unresolved edit')
    return design, edit, (block, cut), body, paired


def _fresh_identity():
    return replace(k513.IDENTITY, epoch=int(time()), nonce=4096+randbelow(61440))


def rebuild(source, pending, *, uid=None):
    """Return a new synthetic K5.13 and derived facts. No updated save is accepted here."""
    design, edit, profiles, body, paired = _driver(source, pending)
    old, roots, records = topology133.projection(source)
    need(old['radius_mm'] == design.radius and old['center_mm'] == [0, 0]
         and old['depth_mm'] == design.cut, 'old geometry')
    radius = edit['radius_mm']
    predicted = topology133.resize(records, design.radius, radius)
    uid = uid or _fresh_identity()
    need(uid.uid(59) != k513.IDENTITY.uid(59), 'separate synthetic identity required')
    raw = k513.build(radius, old['depth_mm'], uid)[0]
    new, roles, rebuilt = topology133.projection(raw)
    need(roots == roles and predicted == rebuilt, 'regenerated CGM disagreement')
    need(new == dict(old, radius_mm=radius), 'geometry or topology changed unexpectedly')
    readback = measure(raw)
    need(readback['consistent_radii'] and readback['consistent_depths']
         and readback['radius_mm']['length'] == radius and readback['depth_mm']['limit'] == design.cut,
         'generated display or dimension')
    expected = deepcopy(profiles)
    expected[1]['circles'][0]['radius'] = radius
    expected[1]['dimensions'][0]['mm'] = radius
    _same_profiles(expected, _synchronized(raw, radius))
    volume, z = design.solid(radius)
    return raw, dict(hypothesis='H-133', native_edit_verified=False, source_body=body,
                     markers=paired['markers'], flags=paired['flags'], radius_mm=radius,
                     clearance_mm=edit['clearance_mm'], roof_mm=new['roof_mm'],
                     volume_mm3=round(volume, 6), centroid_z_mm=round(z, 8),
                     topology=new['topology'], allocations=len(records),
                     changed_allocations=sum(a != b for a, b in zip(records, predicted, strict=True)),
                     mesh=mesh133.inspect(raw, radius))


def compare(raw, reference):
    """Compare a completed build with an independent, synchronized measurement."""
    left, roots, records = topology133.projection(raw)
    right, roles, actual = topology133.projection(reference)
    need(left == right, 'different solid or adjacency')
    radius = left['radius_mm']
    _same_profiles(_synchronized(raw, radius), _synchronized(reference, radius))
    need(roots == roles and records == actual, 'different normalized CGM')
    mesh = mesh133.compare(raw, reference, radius, diagnose_reference=True)
    need(mesh is not None, 'comparison requires the pinned mesh reader')
    return dict(matched_allocations=len(records), matched_edges=len(left['adjacency']),
                display_clean='warnings' not in mesh['right'],
                same_oriented_groups=mesh['same_oriented_groups'],
                same_group_order=mesh['same_group_order'], mesh=mesh['right'])


def solid_check(raw, radius):
    """Open CASCADE reconstruction from CGM tools versus analytic primitives."""
    import cadquery as cq
    from tools.audit47 import delta
    from tools.audit48 import recorded

    pad = cq.Solid.makeBox(140, 80, 16, (-70, -40, 0))
    cut = pad.cut(cq.Solid.makeCylinder(radius, 10))
    differences = []
    for stored, expected in zip(recorded(raw), (pad, cut), strict=True):
        error = delta(stored, expected)
        need(error <= 1e-6 and dist(stored.Center().toTuple(), expected.Center().toTuple()) <= 1e-6,
             'solid difference')
        differences.append(round(error, 8))
    return differences


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source', type=Path)
    cli.add_argument('pending', type=Path)
    cli.add_argument('--against', type=Path, help='independent updated save, checked after rebuilding')
    cli.add_argument('--solid', action='store_true', help='also reconstruct both stages in CadQuery')
    cli.add_argument('--output', type=Path, help='exclusive new synthetic file')
    args = cli.parse_args(argv)

    def read(path):
        data = returned.read(path, MAX_BYTES)
        need(isinstance(data, bytes), 'regular bounded input required')
        return data

    try:
        raw, facts = rebuild(read(args.source), read(args.pending))
        if args.solid:
            facts['solid_difference_mm3'] = solid_check(raw, facts['radius_mm'])
        if args.against:
            reference = read(args.against)
            result = facts['comparison'] = compare(raw, reference)
            if args.solid:
                result['solid_difference_mm3'] = solid_check(reference, facts['radius_mm'])
            if not result['display_clean']:
                print(json.dumps(dict(facts, status='reference_display_warning'), indent=2))
                return 1
        if args.output:
            publish(args.output, raw)
    except returned.ERRORS + (OSError, ImportError, RuntimeError):
        print(json.dumps(dict(status='unsupported', native_edit_verified=False)))
        return 2
    print(json.dumps(facts, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
