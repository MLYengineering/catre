"""H-158. Widen the second Hole and keep the first intact, offline."""
import argparse
import json
from math import dist, isclose
from struct import pack

from catre import editor, generator
from catre.check_document import read_regions
from catre.foundation import compact
from catre.product import Identity
from catre.scope import allocations, need, read_graph
from catre.spec_stream import parse, ref
from tools import plate_reference, reader141, update57
from tools.mixed55 import Experiment

UID = Identity(1797811200, 19001)
NEXT = Identity(1797811201, 19101)
# Independent inputs. Stock XYZ, blind radius and depth, centers, old and new diameters.
CASES = (
    ((140, 80, 16), (15, 10), (-44, 21), (38, -16), 10, 14),
    ((180, 100, 25), (15, 10), (-55, -25), (43, 21), 10, 12),
    ((160, 92, 22), (12, 8), (41, -21), (-51, 26), 8, 16),
    ((150, 88, 18), (13, 7), (40, 20), (-40, -20), 8, 10),
    ((170, 96, 20), (12, 9), (-47, 22), (-47, -22), 12, 16),
    ((132.5, 85, 17.5), (10.5, 5), (36.25, 16.5), (36.25, -13.5), 9, 11),
)


def design(case=CASES[0]):
    stock, pocket, first, second, diameter, _ = case
    return (generator.pad(*stock).pocket(*pocket)
            .hole(*first, diameter).hole(*second, diameter))


def preserved(before, after, *, expected=(140, 151, 152, 153), first_result=94):
    """Compare at the same identity to isolate the effect of the dimension."""
    left, right = read_regions(before), read_regions(after)
    old, new = left[16].payload, right[16].payload
    a, b = parse(old), parse(new)
    changed = []
    for x, y in zip(a.rows, b.rows, strict=True):
        need(old[x.link:x.link_end] == new[y.link:y.link_end], 'relationship moved')
        if old[x.offset:x.end] != new[y.offset:y.end]:
            changed.append(x.serial)
    need(tuple(changed) == expected, 'change outside second diameter and section')
    need(left[23].payload == right[23].payload, 'history changed')
    first = next(s for s in read_graph(left[23].payload)[0].values() if s.feature == first_result)
    cgm = left[20].payload
    end = next(row.end for row in allocations(cgm) if row.tag == first.body)
    need(cgm[:end] == right[20].payload[:end], 'prior solid changed')
    return dict(changed=changed, first_result_end=end)


def crossed(raw, field):
    """Change one low byte in the second Diameter reference and retain both private rosters."""
    e = Experiment(raw)
    first, second = [step.operation for step in e.chain if step.kind == 'Hole']
    other, own = [e.link(i, 'Diameter', 'LENGTH') for i in (first, second)]
    if field == 'serial':
        row = e.rows[second]
        part = ref(e.w, 'Diameter') + compact(own)
        need(row.data.count(part) == 1, 'ambiguous Diameter')
        offset = e.base+row.link_end-1-len(row.data)+row.data.index(part)+len(part)-1
        old, new = compact(own)[-1], compact(other)[-1]
        need(compact(own)[:-1] == compact(other)[:-1], 'serial width')
    else:
        need(field == 'id', 'unknown fault')
        offset = update57.tagged(e, second, 'Diameter')['offset']-5
        a, b = (pack('<I', e.nodes[i].ident) for i in (own, other))
        need(a[1:] == b[1:], 'identifier width')
        old, new = a[0], b[0]
    need(raw[offset] == old and old != new, 'control source')
    return raw[:offset]+bytes([new])+raw[offset+1:], offset


def reader(exe, raw):
    """Return each Rust Hole's signed XY, resolved diameter and ownership verdict in mm."""
    (d, _, model), findings = reader141._read(exe, raw)
    surface, = model['tessellations']
    return hole_picks(d), findings, surface['mesh']


def hole_picks(d):
    """Resolve both the position sketch and the diameter in a neutral design."""
    params = {p['id']: p for p in d['parameters']}
    picks = []
    for feature in d['features']:
        op = feature['definition']['operation']
        if op['kind'] != 'hole':
            continue
        shape = op['value']
        pick, = shape['positions']['value']['points']['picks']['value']
        sk = pick['target']['value']
        pt, = [v for v in d['sketch_entities'] if v['sketch'] == sk]
        xy = pt['definition']['value']['value']
        driver = params[shape['shape']['diameter']['value']]
        own = driver['owner'] == {'kind': 'feature', 'value': feature['id']}
        picks.append([xy['u'], xy['v'], driver['value']['value'], own])
    return picks


def compare_reader(exe, raw, expected):
    good, findings, mesh = reader(exe, raw)
    need(good == [list(cut)+[True] for cut in expected] and not findings, 'baseline reader')
    results = {}
    for field in ('serial', 'id'):
        bad, offset = crossed(raw, field)
        try:
            generator.inspect(bad)
        except ValueError:
            pass
        else:
            raise ValueError('accepted crossed driver')
        selected, issues, altered = reader(exe, bad)
        results[field] = dict(offset=offset, second=selected[1], findings=issues,
                              same_mesh=mesh == altered)
    return results


def survey(*, kernel=False, cadmpeg=None):
    rows = []
    version = None
    for case in CASES:
        stock, pocket, a, b, d, wider = case
        raw, _ = design(case).build(identity=UID)
        edited = editor._change(raw, 'hole2.diameter', wider, uid=NEXT)[0]
        control = editor._change(raw, 'hole1.diameter', wider, uid=NEXT)[0]
        need(editor._change(edited, 'hole2.diameter', d, uid=UID)[0] == raw, 'reverse edit')
        evidence = preserved(design(case)._render(NEXT), edited)
        results = []
        for state, diameters in ((raw, (d, d)), (edited, (d, wider)), (control, (wider, d))):
            _, report = generator.inspect(state)
            dims = dict(width=stock[0], length=stock[1], height=stock[2], pocket=pocket,
                        hole=(*a, diameters[0]), second=(*b, diameters[1]))
            need(report['design_mm'] == dims and not report['native_edit_verified'], 'design mismatch')
            if kernel:
                version = plate_reference.check(report, **dims)['version']
            solid = report['solid']
            results.append(dict(volume_mm3=round(solid['volume_mm3'], 6),
                                centroid_mm=[round(x, 9) for x in solid['centroid_mm']]))
        need(isclose(results[1]['volume_mm3'], results[2]['volume_mm3'])
             and dist(results[1]['centroid_mm'], results[2]['centroid_mm']) > 1e-4, 'swap control')
        if cadmpeg and not rows:
            evidence['cadmpeg'] = compare_reader(cadmpeg, edited, [(*a, d), (*b, wider)])
        rows.append(dict(inputs=case, states=results, **evidence))
    return dict(cases=rows, solid_reference=version, native_edit_verified=False)


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('--kernel', action='store_true', help='compare each solid to Open CASCADE')
    args.add_argument('--cadmpeg', help='cadmpeg executable for the first driver control')
    print(json.dumps(survey(**vars(args.parse_args())), indent=2))
