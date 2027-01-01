"""H-185. Read direct R21 line–arc constraints and measure their contacts offline."""
import argparse
from collections import Counter
import json
from math import atan2, cos, dist, hypot, isfinite, sin, tau
from pathlib import Path
import subprocess

from catre.check_document import read_regions
from catre.links import CORNER_TYPE, vector
from catre.scope import need
from tools import audit165, graft172, profile98, reader141, rows172


TYPE36 = CORNER_TYPE[:30]+(36).to_bytes(4, 'little')+CORNER_TYPE[34:]
MM = 1e-6
ANGLE = 1e-8


class _Numbers(rows172.Row):
    """Read compact values even on checkouts predating H-178's field positions."""
    def real(self):
        marker = self.peek()
        value = super().real()
        if value is None:
            return {0xe7: 1., 0xe8: 0., 0xe9: -1.}[marker]
        return value


def _numbers(doc, serial, size):
    field, = [f for f in doc.objects[serial]['fields'] if f['name'] == 'DataBloc']
    end = doc.cut.spans[doc.index[serial]][1]
    data = _Numbers(doc.spec, field['at'], end, doc.words).field()
    values = data['value']
    need(data['type'] == rows172.older162.REAL and isinstance(values, list)
         and len(values) == size and all(isfinite(v) for v in values), 'invalid sketch geometry')
    return tuple(values)


def _ends(line, arc):
    x, y, u, v, lo, hi, ls = line
    a, b, turn, radius, start, end, sense = arc
    need(all(isfinite(z) for z in (*line, *arc)) and abs(hypot(u, v)-1) <= ANGLE
         and hi >= lo and ls == 1 and radius > MM and abs(sense) == 1, 'unsupported curve')
    points = [(x+t*u, y+t*v) for t in (lo, hi)]
    ends = [(a+radius*cos(turn+t), b+radius*sin(turn+t)) for t in (start, end)]
    need(dist(*ends) > MM, 'expected a trimmed arc')
    return points, ends


def contact(line, arc):
    """Classify the foot of the normal, independently of any constraint code."""
    points, ends = _ends(line, arc)
    x, y, u, v, lo, hi, _ = line
    a, b, turn, radius, start, end, sense = arc
    t = ((a-x)*u+(b-y)*v)/(u*u+v*v)
    foot = x+t*u, y+t*v
    error = abs(dist(foot, (a, b))-radius)
    need(isfinite(error), 'non-finite separation')
    if error > MM:
        return 'not_tangent'
    if hi-lo <= MM:
        return 'degenerate_line'
    on_line = lo-MM <= t <= hi+MM
    angle = atan2(foot[1]-b, foot[0]-a)-turn
    on_arc = (sense*(angle-start)) % tau <= (sense*(end-start)) % tau or min(
        dist(foot, p) for p in ends) <= MM
    if not on_line or not on_arc:
        return 'extension'
    i, j = (min(range(2), key=lambda k: dist(foot, pair[k])) for pair in (points, ends))
    if dist(foot, points[i]) > MM or dist(foot, ends[j]) > MM:
        return 'trimmed_interior'
    # Both directed rays away from a smooth junction must point in opposite directions.
    theta = turn+(start, end)[j]
    direction = sense * (-1 if i != j else 1)
    dot = direction*(-u*sin(theta)+v*cos(theta))
    if dist(points[i], ends[j]) > MM or abs(u*cos(theta)+v*sin(theta)) > ANGLE:
        return 'endpoint_mismatch'
    return 'smooth_join' if dot < 0 else 'same_ray'


def _geometry(doc, owner, serial):
    values = _numbers(doc, serial, 7)
    names = doc.links[serial]['links']
    points = (names['StartPoint'], names['EndPoint'])
    need(points[0] != points[1], 'repeated endpoint')
    for p in points:
        need(doc.owner[p] == owner and doc.objects[p]['kind'] == '2DPoint', 'endpoint ownership')
    return values, points


def inspect_pair(doc, line, arc):
    """Verify stored point handles, including distinct coincident endpoints."""
    owner = doc.owner[line]
    need(doc.objects[owner]['kind'] == 'PRTSketch' and doc.owner[arc] == owner
         and doc.objects[line]['kind'] == '2DLine' and doc.objects[arc]['kind'] == '2DCircle',
         'expected local line and arc')
    first, p = _geometry(doc, owner, line)
    second, q = _geometry(doc, owner, arc)
    for predicted, handles in zip(_ends(first, second), (p, q), strict=True):
        for xy, serial in zip(predicted, handles, strict=True):
            need(dist(xy, _numbers(doc, serial, 2)) <= MM, 'linked endpoint differs')
    center = doc.links[arc]['links'].get('Center')
    if center is not None:
        need(doc.objects[center]['kind'] == '2DPoint' and doc.owner[center] == owner
             and dist(second[:2], _numbers(doc, center, 2)) <= MM, 'linked center differs')
    return dict(contact=contact(first, second), shared=bool(set(p) & set(q)),
                clockwise=second[-1] < 0)


def relations(doc):
    """Only direct 52-byte type 36 line–circle pairs. Keep other families separate."""
    for serial, obj in doc.objects.items():
        if obj['kind'] != 'ConstraintDYS':
            continue
        row = doc.links[serial]
        span = row['spans'].get('ftype')
        if span is None or doc.spec[slice(*span)] != TYPE36:
            continue
        fields = row['links']
        ids = fields.get('elts')
        need(isinstance(ids, list) and len(ids) == 2, 'expected two tangent operands')
        kinds = [doc.objects[i]['kind'] for i in ids]
        if sorted(kinds) != ['2DCircle', '2DLine']:
            continue
        need(ids == fields.get('blocs'), 'tangent operand lists disagree')
        owner = doc.owner[serial]
        need(fields.get('father') == owner and all(doc.owner[i] == owner for i in ids),
             'non-local tangent operands')
        line, arc = ids if kinds[0] == '2DLine' else ids[::-1]
        yield serial, tuple(ids), line, arc


def inspect(doc):
    """Measure each declared relation against its stored geometry."""
    out = []
    for serial, ids, line, arc in relations(doc):
        geometry = inspect_pair(doc, line, arc)
        out.append(dict(serial=serial, operands=ids, line_first=ids[0] == line, **geometry))
    return out


def specification(raw):
    spec, = [b['payload'] for b in profile98.catalog(raw)[0] if b['type'] == 'CATPrtCont']
    return graft172.Doc(spec)


def compare_rust(doc, raw, hits, design):
    """Match source object offsets and ordered operands, never a nearest coordinate."""
    need(raw.count(doc.spec) == 1, 'expected one contiguous specification')
    start = raw.index(doc.spec)

    def ref(serial):
        return f"catia:outer:entity-record#{start+doc.objects[serial]['at']:010}"

    items = {e['id']: e for e in design['sketch_entities']}
    by_ref = {}
    for c in design['sketch_constraints']:
        if c['relation']['kind'] == 'tangent':
            by_ref.setdefault(c.get('native_ref'), []).append(c)
    counts = Counter()
    for hit in hits:
        found = by_ref.get(ref(hit['serial']), [])
        if len(found) != 1:
            counts['missing_or_ambiguous'] += 1
            continue
        c, = found
        pair = c['relation']['value']
        entities = [items[pair[k]['value']] for k in ('a', 'b') if pair[k]['kind'] == 'entity']
        if (all(e['sketch'] == c['sketch'] for e in entities) and
                [e['native_ref'] for e in entities] == list(map(ref, hit['operands']))):
            counts['ordered_match'] += 1
        else:
            counts['mismatch'] += 1
    return counts


def survey(manifest, folder, cadmpeg=None):
    """Report every R21 input in the fixed H-156 development selection."""
    cohort = json.loads((profile98.ROOT/'state/h156.json').read_text())['survey']
    selected = set(cohort['sha256_of_the_originals_with_a_verified_edit'])
    rows = [r for r in profile98.manifest_rows(manifest.read_text()) if r['sha256'] in selected]
    need(len(rows) == len(selected) == 372 and {r['sha256'] for r in rows} == selected,
         'incomplete or duplicated H-156 selection')
    counts, trimmed, same, rust = Counter(), Counter(), Counter(), Counter()
    sources = set()
    for row in rows:
        if row['release'] != 'R21':
            continue
        counts['inputs'] += 1
        raw = audit165.original(folder, row['sha256'])
        try:
            doc = specification(raw)
        except audit165.ERRORS:
            counts['unreadable'] += 1
            continue
        counts['documents_read'] += 1
        hits = inspect(doc)
        if not hits:
            continue
        sources.add(row['repo'])
        counts['with_pairs'] += 1
        for h in hits:
            counts['pairs'] += 1
            counts['line_first'] += int(h['line_first'])
            counts['clockwise'] += int(h['clockwise'])
            trimmed[h['contact']] += 1
            if h['shared']:
                same[h['contact']] += 1
        if cadmpeg:
            try:
                (design, _, _), issues = reader141._read(cadmpeg, raw)
                rust.update(compare_rust(doc, raw, hits, design))
                rust['documents_checked'] += 1
                rust['documents_with_findings'] += bool(issues)
                rust['all_findings'] += len(issues)
                rust['constraint_warnings'] += sum(
                    rule == 'design.solved-sketch-geometry-misses-constraint' for _, rule in issues)
            except (subprocess.SubprocessError, *audit165.ERRORS):
                rust['unavailable_pairs'] += len(hits)
    counts['source_repositories_with_pairs'] = len(sources)
    return dict(r21=counts, contact=trimmed, shared_point=same, cadmpeg=rust)

def _substitute(doc, pair, blocs=None, shorten=False):
    """Diagnostic only. Replace one point tie in the synthetic H-184 specification."""
    from struct import pack
    buf = bytearray(doc.spec)
    row = doc.links[45]
    need(row['links']['elts'] == row['links']['blocs'] == [38, 57]
         and doc.spec[slice(*row['spans']['ftype'])] == CORNER_TYPE, 'unexpected first join')
    for key, value in (('ftype', TYPE36), ('elts', vector(*pair)), ('blocs', vector(*(blocs or pair)))):
        start, end = row['spans'][key]
        need(end-start == len(value), 'changed field size')
        buf[start:end] = value
    if shorten:
        # Move just the line end and its point by 1 mm. Its supporting line is unchanged.
        for serial, number in ((21, 12.5), (38, -12.5)):
            start, end = doc.cut.spans[doc.index[serial]]
            original = b'\xe6'+pack('<d', number)
            need(buf.count(original, start, end) == 1, 'expected one full-width parameter')
            pos = buf.index(original, start, end)
            buf[pos:pos+9] = b'\xe6'+pack('<d', number-1 if serial == 21 else number+1)
    return bytes(buf)


def _profile(doc, ring=None):
    """Walk a verified loop or the alternating H-184 roster."""
    kinds = ('2DLine', '2DCircle')
    if ring is None:
        ring = [i for i in doc.links[15]['links']['_FtrList'] if doc.objects[i]['kind'] in kinds]
    need(len(ring) == 8 and len(set(ring)) == 8, 'expected eight different edges')
    counts = Counter()
    for i, current in enumerate(ring):
        pair = current, ring[(i+1) % len(ring)]
        line, arc = sorted(pair, key=lambda k: kinds.index(doc.objects[k]['kind']))
        counts[inspect_pair(doc, line, arc)['contact']] += 1
    return counts


def controls(cadmpeg=None):
    """Keep all fault injections in memory. No CATPart output."""
    from catre import rounded_part
    from catre.product import Identity
    from tools import k24
    from tools.test_section_solid181 import block

    raw, _ = rounded_part.build(block(radius=2.), identity=Identity(1600000000, 7211))
    sections = read_regions(raw)
    original = sections[16].payload
    base = graft172.Doc(original)
    joins = _profile(base)
    need(joins == {'smooth_join': 8} and not inspect(base), 'unexpected base constraints')
    direct = _substitute(base, (21, 22))
    stale = _substitute(base, (21, 22), blocs=(21, 24))
    changed, = [i for i, (a, b) in enumerate(zip(direct, stale, strict=True)) if a != b]
    results = {}
    for name, spec in (('direct', direct), ('reversed', _substitute(base, (22, 21))),
                       ('shortened', _substitute(base, (21, 22), shorten=True)),
                       ('other_arc', _substitute(base, (21, 24))), ('stale_blocs', stale)):
        doc = graft172.Doc(spec)
        if name == 'stale_blocs':
            try:
                inspect(doc)
            except ValueError as exc:
                need(str(exc) == 'tangent operand lists disagree', 'wrong refusal')
            else:
                raise ValueError('accepted contradictory tangent operands')
            result = dict(refused=True, changed_byte=changed)
        else:
            hit, = inspect(doc)
            result = dict(contact=hit['contact'], operands=hit['operands'])
        if cadmpeg:
            probe = k24.assemble(sections, {16: spec})
            (design, _, _), findings = reader141._read(cadmpeg, probe)
            # For the inconsistent copy test which of the two lists Rust follows.
            expected = [dict(serial=45, operands=doc.links[45]['links']['elts'])]
            result['rust'] = compare_rust(doc, probe, expected, design)
            result['findings'] = findings
        results[name] = result
    return dict(original_joins=joins, original_direct_pairs=0, substitutions=results)


def solver_summary(doc, sketch):
    """Keep the marker, member order, seen IDs and stale bits separate."""
    from catre.synchro import STALE, SYNCED
    from tools.solver77 import vector as read_vector
    solver = doc.links[sketch]['links']['SolveManager']
    start, stop = doc.links[solver]['spans']['Constraints']
    pairs, end = read_vector(doc.spec, start)
    roster = [s for s in doc.links[sketch]['links']['_FtrList']
              if doc.objects[s]['kind'] == 'ConstraintDYS']
    serials = [s for s, _ in pairs]
    need(end == stop and serials == doc.links[solver]['links']['Constraints'], 'solver extent')
    field, = [f for f in doc.objects[solver]['fields'] if f['name'] == 'Constraints']
    ids = [doc.objects[s]['ident'] for s in serials]
    operand = field['operand']
    return dict(marker=field['marker'], synced_bit=bool(field['marker'] & SYNCED),
                solver_stale=bool(doc.objects[solver]['flag'] & STALE),
                stale_members=[s for s in serials if doc.objects[s]['flag'] & STALE],
                ordered_pairs=pairs, header_ids=ids, roster_order=serials == roster,
                first_id=ids[0], last_id=ids[-1], maximum_id=max(ids), operand=operand,
                operand_in_list=operand in ids,
                operand_in_part=any(o['ident'] == operand for o in doc.objects.values()))


def _written_profile(host, args, donor, shared, expected):
    """Cross-check #112 on the pending K14 sketch, including the solver summary."""
    from tools import outline182
    raw, report = outline182.outline(host, *args, donor, shared=shared, tangent_too=True)
    need(outline182.check(host, raw, *args)['ok'], 'written outline differs')
    doc = specification(raw)
    sketch = doc.find(args[0])
    order, ties = outline182.loop(outline182.Sketch(doc, sketch))
    need(len(ties) == (0 if shared else 16) and _profile(doc, order) == expected,
         'tangencies changed the profile')
    wanted = set()
    for a, b in zip(order, order[1:] + order[:1]):
        line, arc = (a, b) if doc.objects[a]['kind'] == '2DLine' else (b, a)
        if inspect_pair(doc, line, arc)['contact'] == 'smooth_join':
            wanted.add((line, arc))
    pairs = [(line, arc) for serial, _, line, arc in relations(doc) if doc.owner[serial] == sketch]
    need(len(pairs) == len(wanted) == report['tangencies_added'] and set(pairs) == wanted,
         'declared tangencies differ from smooth neighbours')
    summary = solver_summary(doc, sketch)
    return dict(tangencies=len(pairs), ties=len(ties)//2,
                constraints=len(summary['header_ids']), **summary)


def kink():
    """Optional H-182 host. Check stored curves, then take derivatives on fresh OCCT arcs."""
    from OCP.GC import GC_MakeArcOfCircle
    from OCP.gp import gp_Pnt, gp_Vec
    from catre.section_profile import indexed_ring
    from tools import outline182
    from tools.test_section_solid181 import block

    samples = profile98.ROOT/'examples'
    host = (samples/'features/K14_through.CATPart').read_bytes()
    donor = (samples/'native/K5_13.CATPart').read_bytes()
    result = {}
    for label, delta in (('original', 0.), ('kink', .1)):
        ring = indexed_ring(block(radius=2.).section)
        points, edges = ring['points'], ring['edges']
        edges[1]['via'] = tuple(v+delta for v in edges[1]['via'])
        args = 'Sketch_Block', points, edges
        made, _ = outline182.outline(host, *args, donor)
        need(outline182.check(host, made, *args)['ok'], 'invalid outline control')
        doc = specification(made)
        need(not inspect(doc), 'unexpected direct tangent')
        order, ties = outline182.loop(outline182.Sketch(doc, doc.find('Sketch_Block')))
        need(len(ties) == 16, 'missing point ties')
        errors = []
        for i in range(1, 8, 2):
            edge = edges[i]
            start, end = points[edge['start']], points[edge['end']]
            curve = GC_MakeArcOfCircle(*(gp_Pnt(*p, 0.) for p in (start, edge['via'], end))).Value()
            for line, t in ((edges[i-1], curve.FirstParameter()), (edges[(i+1) % 8], curve.LastParameter())):
                d = gp_Vec(*(gp_Pnt(*points[line[k]], 0.) for k in ('start', 'end'))).Normalized()
                tangent = curve.DN(t, 1).Normalized()
                need(d.Dot(tangent) > 0, 'reversed direction')
                errors.append(d.Crossed(tangent).Magnitude())
        smooth = sum(v <= ANGLE for v in errors)
        measured = _profile(doc, order)
        need(measured['smooth_join'] == smooth, 'OCCT derivative disagrees')
        result[label] = dict(ties=len(ties)//2, measured=measured, occt_smooth=smooth,
                             max_sine=max(errors))
        if hasattr(outline182, 'share'):
            # H-183 can merge adjacent handles without renumbering the surviving rows.
            joined, report = outline182.share(made, 'Sketch_Block')
            shared = specification(joined)
            order, remaining = outline182.loop(outline182.Sketch(shared, shared.find('Sketch_Block')))
            shared_counts = _profile(shared, order)
            need(report['junctions_joined'] == 8 and not remaining and not inspect(shared)
                 and shared_counts == measured, 'sharing points changed tangency')
            result[label]['h183'] = dict(shared=report['junctions_joined'], measured=shared_counts,
                                         rows_removed=report['rows_removed'])
        if hasattr(outline182, 'tangent'):
            result[label]['writer'] = {
                name: _written_profile(host, args, donor, share, measured)
                for name, share in [('tied', False), ('shared', True)]}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--survey', nargs=2, type=Path, metavar=('MANIFEST', 'DIRECTORY'))
    group.add_argument('--part', type=Path, help='one local framed R21 file')
    parser.add_argument('--cadmpeg', help='optional independent executable')
    parser.add_argument('--kink', action='store_true', help='also check H-182 with OCCT')
    args = parser.parse_args()
    result = dict(native_edit_verified=False)
    if args.survey:
        result['survey'] = survey(*args.survey, args.cadmpeg)
    elif args.part:
        need(args.part.is_file() and not args.part.is_symlink(), 'expected regular input')
        with args.part.open('rb') as f:
            raw = f.read(profile98.CAP+1)
        need(len(raw) <= profile98.CAP, 'oversize input')
        doc = specification(raw)
        result['pairs'] = inspect(doc)
        if args.cadmpeg:
            (design, _, _), _ = reader141._read(args.cadmpeg, raw)
            result['cadmpeg'] = compare_rust(doc, raw, result['pairs'], design)
    else:
        result['controls'] = controls(args.cadmpeg)
    if args.kink:
        result['h182'] = kink()
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
