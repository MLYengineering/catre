"""Compare synthetic R21 graphs with decoded CGM and a separate Open Cascade model."""
import argparse
from hashlib import sha256
import json
from math import isclose
from pathlib import Path

from catre.centered import compile_design, inspect, parse_design
from catre.check_document import read_regions
from catre.cgm_check import check_solid
from catre.circle_check import read_cylinder
from catre.lineage import confirmed
from catre.product import Identity
from catre.scope import need, read_graph
from catre.spec_stream import parse
from tools.solve_centering import system, eliminate

ROOT = Path(__file__).resolve().parents[1]
CIRCLE = ROOT/'examples/centered/K5_10.json'
RECT = ROOT/'examples/graph/K5.json'
SAMPLES = ROOT/'examples/native'
# Stock, circular radius, rectangle size, dimension key and value.
TRIALS = [
    ((140, 80, 16), 15, (60, 30), 'roof_mm', 6),
    ((140, 80, 16), 18, (70, 30), 'length', 10),
    ((180, 100, 24), 23, (80, 42), 'roof_mm', 6),
    ((180, 100, 24), 23, (80, 42), 'length', 10),
    ((128.5, 72.25, 15.5), 12.25, (42.5, 20.25), 'length', 7.25),
    ((100, 100, 20), 10, (30, 30), 'length', 10),
]


def describe(i, circular):
    stock, radius, sides, key, value = TRIALS[i]
    doc = json.loads((CIRCLE if circular else RECT).read_text())
    doc['sketches'][0]['dimensions'] = list(stock[:2])
    doc['sketches'][1]['dimensions'] = [radius] if circular else list(sides)
    base, pocket = doc['operations']
    base['length'] = stock[2]
    pocket.pop('length', None)
    pocket.pop('roof_mm', None)
    pocket[key] = value
    return doc


def equations(spec, sk):
    eq, _, coords = system(spec, sk)
    rank, solution = eliminate(eq.values())
    reduced = [eliminate([v for j,v in eq.items() if j != k])[0] for k in eq]
    need(len(eq) == rank == 8 and solution == coords and set(reduced) == {7},
         'rectangle constraints do not determine the observed coordinates')
    return dict(rank=rank, removed_one=reduced)


def from_cgm(raw):
    """Sew the stored Pad and reconstruct the cutter. No source JSON dimensions."""
    import cadquery as cq
    regions = read_regions(raw)
    spec, cgm, graph = (regions[i].payload for i in (16,20,23))
    scopes, cells, _ = read_graph(graph)
    by_feature = {s.feature:s for s in scopes.values()}
    def tags(scope):
        return [int.from_bytes(cells[n].details[-5:-1], 'little') for n in scope.nodes]
    def prism(scope):
        faces = [cq.Face.makeFromWires(cq.Wire.makePolygon(p, close=True))
                 for p in check_solid(cgm, scope.body)]
        obj = cq.Solid.makeSolid(cq.Shell.makeShell(faces))
        need(obj.isValid() and len(obj.Solids()) == 1, 'invalid stored prism')
        return obj
    pad, pocket = confirmed(spec, graph)
    base = prism(by_feature[pad.operation])
    sk, tool = by_feature[pocket.sketch], by_feature[pocket.operation]
    if len(sk.nodes) == 4:
        cutter = prism(tool)
    else:
        faces = tags(tool)
        c = read_cylinder(cgm, sk.body, tool.body, None, tags(sk),
                          [faces[i] for i in (3,0,1,2)])
        cutter = cq.Solid.makeCylinder(c['radius'], c['height'], (*c['center'], 0))
    solid = base.cut(cutter)
    need(solid.isValid() and len(solid.Solids()) == 1, 'invalid computed difference')
    return solid


def reference(i, circular):
    """Extrude directly from the test table, independently of JSON and CATPart decoding."""
    import cadquery as cq
    (x,y,z), radius, sides, key, value = TRIALS[i]
    d = z-value if key == 'roof_mm' else value
    base = cq.Workplane('XY').rect(x,y).extrude(z)
    plane = cq.Workplane('XY')
    cut = (plane.circle(radius) if circular else plane.rect(*sides)).extrude(d)
    return base.cut(cut).val()


def delta(a, b):
    return abs(a.cut(b).Volume()) + abs(b.cut(a).Volume())


def compare_reference(original, current):
    a,b = map(read_regions, (original,current))
    changed = [i for i in a if a[i].payload != b[i].payload]
    need(a[20].payload == b[20].payload, 'analytical geometry changed')
    left,right = [read_regions(r[36].payload) for r in (a,b)]
    need([i for i in left if left[i].payload != right[i].payload] == [12],
         'unexpected nested stream difference')
    old,new = left[12].payload,right[12].payload
    need(len(old) == len(new) and old[:131] == new[:131] and old[132:] == new[132:] and
         (old[131],new[131]) == (61,63), 'unexpected display delta')
    def coords(r):
        region = r[16]
        start = r[36].offset + read_regions(r[36].payload)[12].offset + 131
        return dict(spec=[region.offset, region.offset+len(region.payload)],
                    cgm=[r[20].offset, r[20].offset+len(r[20].payload)],
                    display_result=[start, start+4])
    return dict(changed_payloads=changed, original_ranges=coords(a), new_ranges=coords(b),
                cgm_sha256=sha256(a[20].payload).hexdigest(),
                old_bytes=len(original), new_bytes=len(current), scene_change=[61,63])


def pad_fragments(raw):
    spec = read_regions(raw)[16].payload
    rows = parse(spec).rows[14:54]
    need([r.serial for r in rows] == list(range(15,55)), 'Pad serials')
    return [(spec[r.offset:r.end], spec[r.link:r.link_end]) for r in rows], dict(
        objects=[rows[0].offset, rows[-1].end], links=[rows[0].link, rows[-1].link_end])


def low_bit_controls(raw):
    """One low bit flip at each byte of five decoded link payloads, in memory only."""
    region = read_regions(raw)[16]
    spec = region.payload
    rows = parse(spec).rows
    cases = []
    for serial in (2,55,62,70,79):
        r = rows[serial-1]
        start = spec.index(r.data, r.link, r.link_end)
        end = start+len(r.data)
        rejected = 0
        for offset in range(start, end):
            i = region.offset+offset
            try:
                inspect(raw[:i]+bytes([raw[i]^1])+raw[i+1:])
            except ValueError:
                rejected += 1
        need(rejected == len(r.data), f'unchecked low bit in {serial}')
        cases.append(dict(serial=serial, kind=r.kind, spec_span=[start,end], rejected=rejected))
    return cases


def run(output=None):
    import cadquery as cq
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
    report = dict(cadquery=cq.__version__, catia_tested=False, cases=[], controls={})
    old_circle = (SAMPLES/'K5_9.CATPart').read_bytes()
    uid = Identity(1797670000,39700)
    legacy = compile_design(parse_design(CIRCLE.read_text()), uid, legacy_base=True)[0]
    need(legacy == old_circle, 'K5.9 drift')
    new = compile_design(parse_design(CIRCLE.read_text()), uid)[0]
    report['controls']['same_identity'] = compare_reference(legacy, new)
    report['controls']['low_bit'] = low_bit_controls(new)
    rect = compile_design(parse_design(RECT.read_text()), Identity(1797668400,38511))[0]
    need(rect == (SAMPLES/'K5_7.CATPart').read_bytes(), 'K5.7 drift')
    report['controls']['byte_identical'] = ['K5.7','K5.9']
    report['shared_pad'] = []
    for i in range(len(TRIALS)):
        for circular in (True,False):
            doc = describe(i,circular)
            text = json.dumps(doc,indent=2)+'\n'
            uid = Identity(1797671000+2*i+int(circular), 41000+2*i+int(circular))
            raw, row = compile_design(parse_design(text),uid)
            if circular:
                pad, circle_ranges = pad_fragments(raw)
                circle_uid = uid
            else:
                comparison = compile_design(parse_design(text), circle_uid)[0]
                other, rect_ranges = pad_fragments(comparison)
                need(pad == other, 'Pad differs between pocket profiles')
                report['shared_pad'].append(dict(pair=i, matching_rows=len(pad),
                    circle=circle_ranges, rectangle=rect_ranges))
            graph, _ = inspect(raw)
            need(compile_design(graph,uid)[0] == raw, 'canonical recompile drift')
            spec = read_regions(raw)[16].payload
            row['rectangles'] = [equations(spec,k) for k in ([15] if circular else [15,55])]
            row['recompile_identical'] = True
            row['case'] = ('circle' if circular else 'rectangle')+'_'+str(i)
            row['source'] = doc
            obj, expected = from_cgm(raw), reference(i,circular)
            diff = delta(obj, expected)
            need(diff < 1e-6 and isclose(obj.Volume(), row['expected_volume_mm3'], abs_tol=1e-6,
                                          rel_tol=0), 'OCCT disagreement')
            row['occt'] = dict(volume_mm3=round(obj.Volume(),8), difference_mm3=round(diff,10))
            if i==0 and circular:
                moved = expected.translate((.25,0,0))
                miss = delta(obj, moved)
                need(isclose(obj.Volume(), moved.Volume()) and miss > 1, 'insensitive shape test')
                report['controls']['shift_025_mm_difference_mm3'] = round(miss,8)
            if output is not None and (i,circular) in ((0,True),(2,True),(2,False),(3,True)):
                name = {(0,True):'K5_10', (2,True):'Circle_Roof6',
                        (2,False):'Rectangle_Roof6',(3,True):'Circle_Depth10'}[i,circular]
                (output/(name+'.json')).write_text(text)
                (output/(name+'.CATPart')).write_bytes(raw)
                path = output/(name+'.step')
                cq.exporters.export(obj, str(path))
                back = cq.importers.importStep(str(path)).val()
                need(back.isValid() and len(back.Solids())==1 and delta(back,expected)<1e-6,
                     'STEP round trip')
            report['cases'].append(row)
    return report


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--examples', type=Path, help='new local directory for four examples')
    args = cli.parse_args()
    print(json.dumps(run(args.examples), indent=2, allow_nan=False))
