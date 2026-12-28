"""H-143. Measure clean generated K20 states and isolate each older payload in memory."""
import argparse
from collections import Counter
import json
from math import copysign, dist

from catre.check_document import read_regions
from catre.scope import need
from tools import audit141, audit142, consistency143, k20, reader142

REGIONS = dict(specification=16, cgm=20, display=36)


def replace(raw, key, donor=None):
    """Fixed-width model swap, or blank one stream. Never emit the copy."""
    region = read_regions(raw)[key]
    data = read_regions(donor)[key].payload if donor else bytes(len(region.payload))
    need(len(data) == len(region.payload), 'control size')
    lo = region.offset
    return raw[:lo]+data+raw[lo+len(data):]


def variants(before, after):
    """Keep the original container associated with each display length."""
    old_display, old_cgm = reader142.mixed(before, after)
    reference = read_regions(after)
    yield None, after
    for name, trial in (('specification', replace(after, 16, before)),
                        ('cgm', old_cgm), ('display', old_display)):
        diff = [i for i, v in read_regions(trial).items() if v.payload != reference[i].payload]
        need(diff == [REGIONS[name]], 'unrelated control change')
        yield name, trial


def compare(raw, row, height, index, cadmpeg):
    """Measure the sketch in Rust, the sewn CGM by moments and the display in Python."""
    from tools import audit74, mesh142, reader141, solid141

    (design, geometry, model), findings = reader141._read(cadmpeg, raw)
    reader142._design(design, row['specification']['xy_mm'], height, index)
    cgm = row['cgm']['xy_mm']
    solid141._position(audit74.reconstruction(raw)[-1], height, cgm)
    mesh = row['display']
    measured, _ = mesh142._inspect(raw, mesh['entry_mm'], height)
    need(all(dist(measured[k], mesh[k]) <= consistency143.MESH_MM
             for k in ('entry_mm', 'exit_mm')), 'mesh reader disagreement')
    stored, surface = reader142._geometry(raw, geometry, model, height)
    need(list(stored) == cgm and dist(surface, mesh['exit_mm']) < consistency143.MESH_MM,
         'unexpected frame or surface')
    return len(findings)


def report(cadmpeg=None):
    counts, missing = Counter(), Counter()
    extra = dict(compared=0, findings=0) if cadmpeg else None
    samples = {}
    for name in audit142.STARTS:
        start = audit141.CASES[name]
        for height in (25, 27):
            before = audit141.build(name, height)
            for i, axis in enumerate('xy'):
                end = list(start)
                end[i] = copysign(abs(start[i])-5, start[i])
                after = audit142._fresh(name, end, height)
                for source, trial in variants(before, after):
                    row = consistency143.inspect(trial)
                    need(row['status'] == ('disagree' if source else 'agree') and
                         row['outlier'] == source, 'wrong disagreement')
                    need(all(diff == ['entry_'+axis, 'exit_'+axis]
                             for diff in row['differences'].values()), 'wrong coordinate')
                    for key in REGIONS:
                        for field in (('entry_mm', 'exit_mm') if key == 'display' else ('xy_mm',)):
                            expected = start if key == source else end
                            need(dist(row[key][field], expected) < consistency143.MESH_MM,
                                 'wrong position')
                    if cadmpeg:
                        extra['findings'] += compare(trial, row, height, i, cadmpeg)
                        extra['compared'] += 1
                    counts[source or 'clean'] += 1
                    if name == 'base' and height == 27 and not i:
                        samples[source or 'clean'] = dict(
                            x_mm=[row[k]['xy_mm'][0] for k in ('specification', 'cgm')]
                                 + [row['display'][k][0] for k in ('entry_mm', 'exit_mm')],
                            status=row['status'], outlier=row['outlier'])
                for source, key in REGIONS.items():
                    row = consistency143.inspect(replace(after, key))
                    need(row['status'] == 'unknown' and row['missing'] == [source]
                         and row['outlier'] is None, 'incomplete evidence')
                    missing[source] += 1
    base = audit141.build('base', 25)
    wider = k20.create(k20.Plate(k20.Block(180, 100, 25), 15, 10), k20.Through(-55, -25, 14),
                       k20.Identity(1797811200, 19001), positioned=True)
    scalar = Counter()
    for field, fresh in [('exit_z', audit141.build('base', 27)), ('radius', wider)]:
        for source, trial in variants(base, fresh):
            result = consistency143.inspect(trial)
            need(result['outlier'] == source and result['status'] == ('disagree' if source else 'agree')
                 and all(v == [field] for v in result['differences'].values()), 'scalar control')
            if source:
                scalar[field] += 1
    return dict(hypothesis='H-143', native_edit_verified=False, position_trials=counts,
                unavailable=missing, scalar_swaps=scalar, independent_position_checks=extra,
                x_order=['specification', 'cgm', 'display_entry', 'display_exit'], base_27=samples)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--cadmpeg', help='also cross-check with trusted 1fed334, CadQuery, pinned reader and VTK')
    print(json.dumps(report(**vars(cli.parse_args())), indent=2, allow_nan=False))
