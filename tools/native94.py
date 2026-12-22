"""Cross-check local R21 sketch geometry, topology and solver membership offline."""
import argparse
from collections import Counter
import json
from math import isclose
from pathlib import Path
import re

from catre.check_document import read_regions
from catre.construct import Block
from catre.k1 import Plate, create_k1
from catre.scope import need
from tools import audit83, k511, sketch_links94, solver77

ROOT = Path(__file__).resolve().parents[1]
PRESSURE = 'pressure_pad_pocket_fillet_chamfer.CATPart'


def geometry(sketch):
    """Project to literal calls in local coordinates. Preserve direction and order."""
    rows = [('Line',*q['a'],*q['b']) for q in sketch['lines']]
    rows += [('ClosedCircle',*q['xy'],q['radius']) for q in sketch['circles']]
    if not rows:
        rows = [('Point',*q['xy']) for q in sketch['points']]
    return rows


def matches(expected, actual):
    return len(expected)==len(actual) and all(
        a[0]==b[0] and len(a)==len(b) and all(isclose(u,v,abs_tol=1e-8,rel_tol=0)
                                              for u,v in zip(a[1:],b[1:]))
        for a,b in zip(expected,actual))


def select(plans, name, aliases):
    """No coordinate-based selection. Keep repeated recipes and backup status explicit."""
    base = re.sub(r'(_scaffold)_\d{8}_\d{6}(?=\.CATPart$)',r'\1',name)
    scripts = plans.get(base,{}).get('recipes',{})
    found = {key:rows for key,rows in scripts.items() if [s['alias'] for s in rows]==aliases}
    if not found:
        return [],None,base!=name
    first = next(iter(found.values()))
    need(all([s['geometry'] for s in rows]==[s['geometry'] for s in first] for rows in found.values()),
         'conflicting recipes for the same aliases')
    return list(found),first,base!=name


def inventory(folder, plans):
    counts, reasons = Counter(), Counter()
    files = {}
    for digest,name,raw in audit83.inputs(folder):
        counts['files'] += 1
        report = sketch_links94.scan(raw)
        rejected = report['unsupported']
        reasons.update(q['reason'] for q in rejected)
        if any(q['ea'] is None for q in rejected):
            files[digest] = dict(unsupported=rejected)
            continue
        counts['readable'] += 1
        region = read_regions(raw)[16]
        book = solver77.Sketches(region.payload,region.offset)
        named = {i:book.nodes[i].alias for i,r in book.rows.items() if r.kind=='PRTSketch'}
        rows = report['sketches']
        counts['identified'] += len(named)
        counts['decoded'] += len(rows)
        counts['unnamed'] += sum(not a for a in named.values())
        counts['no_sketch'] += int(not named)
        counts['dimensions'] += sum(len(s['dimensions']) for s in rows)
        counts['solver_constraints'] += sum(len(s['constraints']) for s in rows)
        counts['coincidences'] += sum(len(s['coincidences']) for s in rows)
        counts['circles'] += sum(len(s['circles']) for s in rows)
        counts['center_links'] += sum(c['center'] is not None for s in rows for c in s['circles'])
        aliases = [a for a in named.values() if a]
        keys,recipe,backup = select(plans,name,aliases)
        counts['alias_matched_documents'] += int(bool(keys))
        counts['ambiguous_recipes'] += int(len(keys)>1)
        counts['backups'] += int(backup)
        expected = {s['alias']:s['geometry'] for s in recipe or []}
        counts['named_expected'] += len(expected)
        matches_ea, different = [], []
        for s in rows:
            if s['alias'] not in expected:
                continue
            ok = matches(expected[s['alias']],geometry(s))
            (matches_ea if ok else different).append(s['ea'])
            counts['matched'] += int(ok)
            counts['mismatched'] += int(not ok)
            if ok:
                counts['line_profiles'] += int(bool(s['lines']))
                counts['circle_profiles'] += int(bool(s['circles']))
                counts['point_sketches'] += int(not s['lines'] and not s['circles'])
                if s['lines']:
                    pairs = {frozenset(pair) for pair in s['coincidences']}
                    starts = [line['start'] for line in s['lines']]
                    ends = [line['end'] for line in s['lines']]
                    joins = {frozenset(pair) for pair in zip(ends,starts[1:]+starts[:1])}
                    corners = (len(set(starts+ends))==2*len(starts) and
                               pairs==joins and len(pairs)==len(starts))
                    counts['separate_paired_corners'] += int(corners)
        counts['all_named_matched'] += int(bool(expected) and len(matches_ea)==len(expected))
        files[digest] = dict(producers=keys,backup=backup,matches=matches_ea,
                             mismatches=different,unsupported=rejected)
    return dict(counts=dict(counts),excluded=dict(reasons),files=files)


def signature(raw):
    """Compare local dependency graph and independently checked membership order."""
    report = sketch_links94.scan(raw)
    need(not report['unsupported'],'incomplete control sketches')
    return [{k:v for k,v in s.items() if k!='alias'} for s in report['sketches']]


def controls(source, plans):
    """Use the first two pressure profiles. Later dress-up features are out of scope."""
    rectangle,circle = plans[PRESSURE]['recipes']['repair']
    edges = rectangle['geometry']
    x,y,x2,y2 = edges[0][1],edges[0][2],edges[1][3],edges[1][4]
    (kind,cx,cy,radius), = circle['geometry']
    need(x==-x2 and y==-y2 and kind=='ClosedCircle','pressure call layout')
    # The operation limits come from the same producer at lines 873 and 876.
    generated = create_k1(Plate(Block(x2-x,y2-y,25),radius,10,cx,cy),k511.IDENTITY)
    native = signature(source)
    plain = signature(generated)
    need(len(native)==len(plain)==2,'two comparison profiles')
    need(matches(edges,geometry(native[0])) and matches(circle['geometry'],geometry(native[1])),
         'native pressure sketch discrepancy')
    def deltas(left,right):
        return [sorted(k for k in a.keys()|b.keys() if a.get(k)!=b.get(k))
                for a,b in zip(left,right,strict=True)]
    examples = {}
    for label in ('K5_9','K5_11'):
        data = (ROOT/'examples/native'/(label+'.CATPart')).read_bytes()
        model = signature(data)
        examples[label] = dict(changed_keys=deltas(native,model),
                               center=model[1]['circles'][0]['center'],dimensions=model[1]['dimensions'])
    # Equal radius and centre coordinates cannot predict either binding.
    return dict(native_vs_same_dimensions=deltas(native,plain),
                native_pad_endpoints=[[l['start'],l['end']] for l in native[0]['lines']],
                native_pad_joins=native[0]['coincidences'],native_axes=[s['axes'] for s in native],
                native_solvers=[s['solver'] for s in native],native_circle=native[1]['circles'][0],
                native_constraints=native[1]['constraints'],examples=examples)


def audit(folder):
    plans = json.loads((ROOT/'state/h093.json').read_text())['plans']
    cohort = inventory(folder,plans)
    (key,source), = [(k,data) for k,name,data in audit83.inputs(folder) if name==PRESSURE]
    return dict(cohort=cohort,control_source=key,comparison=controls(source,plans))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(audit(cli.parse_args().directory),indent=1))
