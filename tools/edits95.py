"""Reproduce the closed-profile measurements, historical control and edit predictions."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.design import Design, Identity
from catre.display import with_display
from catre.k5 import create_k5, verify_k5
from catre.scope import need
from tools import audit83, k57, k59, k511, sketch_links94 as links
from tools.sketch95 import inspect, compare
from tools.sketch_math95 import analyze

ROOT = Path(__file__).resolve().parents[1]


def historical():
    archive = json.loads((ROOT/'state/release_k51.json').read_text())['K5']
    uid = Identity(**json.loads((ROOT/'state/k5.json').read_text())['generation.json']['identity'])
    design = Design.from_dict(json.loads((ROOT/'examples/graph/K5.json').read_text()))
    old = with_display(design.compile(uid)[0])
    digest = sha256(old).hexdigest()
    need(digest == archive['sha256'], 'archived K5.1 digest')
    fixed = with_display(create_k5(design.native_model()[1], uid, local_plane=True))
    verify_k5(old)
    verify_k5(fixed, require_local_plane=True)
    a, b = read_regions(old), read_regions(fixed)
    need(a.keys() == b.keys(), 'different region sets')
    delta = [i for i in a if a[i].payload != b[i].payload]
    left, right = links.scan(old), links.scan(fixed)
    need(not left['unsupported'] and left == right, 'historical sketch delta')
    base, cut = left['sketches']

    return dict(sha256=digest, externally_tested_digest=None, changed_payloads=delta,
                original=links.wire_support(old, cut), local_plane_control=links.wire_support(fixed, cut),
                identical_sketches=left == right,
                base=analyze(base), pocket=analyze(cut, outline=base))


def examples():
    def read(name):
        return (ROOT/'examples/native'/(name+'.CATPart')).read_bytes()

    def circle(raw, build):
        trial = dict(sketch=53, outline=15, radius=18)
        free = inspect(raw, **trial)['analysis']
        with_center = inspect(raw, **trial, hold_center=True)['analysis']['edit']
        contact = inspect(raw, **dict(trial, radius=40), hold_center=True)['analysis']['edit']
        expected = links.extract_one(raw, 53)
        expected['circles'][0].update(xy=with_center['center_mm'], radius=with_center['radius_mm'])
        expected['dimensions'][0]['mm'] = with_center['radius_mm']
        fresh = build()
        return dict(stored_and_unheld=free, held=with_center, tangent_errors=contact['errors'],
                    wire_matches=[links.wire_support(raw, links.extract_one(raw, k))['matched']
                                  for k in (15, 53)],
                    prediction_vs_build=compare(expected, links.extract_one(fresh, 53)))

    raw = read('K5_7')

    def rectangle_edit(sketch, length, target, plate, pocket):
        result = inspect(raw, sketch=sketch, length=length, mm=target,
                         outline=15 if sketch == 55 else None)
        predicted = result['analysis']['edit']
        expected = result['sketch']
        expected.update(points=predicted['points'], lines=predicted['lines'])
        for item in expected['dimensions']:
            if item['length'] == length:
                item['mm'] = target
        if sketch == 15:
            base, cut = expected, links.extract_one(raw, 55)
        else:
            base, cut = links.extract_one(raw, 15), expected
        profile = analyze(cut, outline=base)
        need(profile['valid'], 'edited pocket outside stock')
        a, b = analyze(base)['bounds_mm'], profile['bounds_mm']
        margins = [abs(u-v) for u, v in zip(a,b,strict=True)]
        fresh = k57.build((plate,80,16), (pocket,30,10), Identity(1797668400,38511))[0]
        return dict(edit={k:v for k,v in predicted.items() if k != 'lines'},
                    margins_xyxy_mm=margins, clearance_mm=profile['clearance_mm'],
                    comparisons=[compare(s, links.extract_one(fresh, s['ea'])) for s in (base, cut)])

    contact = inspect(raw, sketch=55, outline=15, length=87, mm=140)['analysis']['edit']
    rectangle = dict(wire_matches=[links.wire_support(raw, links.extract_one(raw, k))['matched']
                                   for k in (15, 55)],
                     base_160=rectangle_edit(15, 47, 160, 160, 60),
                     pocket_70=rectangle_edit(55, 87, 70, 140, 70),
                     contact_errors=contact['errors'])
    return dict(K5_1=historical(), K5_7=rectangle,
                K5_9=circle(read('K5_9'), lambda: k59.build(18, 10, Identity(1797670000,39700))[0]),
                K5_11=circle(read('K5_11'), lambda: k511.build(radius=18)[0]))


def cohort(folder):
    counts, failures = Counter(), []
    for digest, _, raw in audit83.inputs(folder):
        report = links.scan(raw)
        for rejected in report['unsupported']:
            counts['unreadable_files' if rejected['ea'] is None else 'unsupported_sketches'] += 1
        for s in report['sketches']:
            if not s['closed']:
                counts['other_sketches'] += 1
                continue
            result = analyze(s)
            counts[result['kind']] += 1
            support = links.wire_support(raw, s)
            if support['matched']:
                counts['support_matched'] += 1
                counts['edges'] += len(support['curves'])
            else:
                failures.append([digest, s['ea'], 'different support plane'])
            if result['valid']:
                counts['valid'] += 1
            else:
                failures.append([digest, s['ea'], result['errors']])
    return dict(counts=dict(counts), failures=failures)


def audit(folder):
    return dict(catia_tested=False, cohort=cohort(folder), examples=examples())


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    print(json.dumps(audit(cli.parse_args().directory), indent=1, allow_nan=False))
