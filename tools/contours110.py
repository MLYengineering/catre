"""Offline R21 circle coverage per pocket. No contour IDs inferred."""
import argparse
from hashlib import sha256
import json
from math import pi
from pathlib import Path
from struct import pack

from catre.assembly import indexed
from catre.scope import need
from tools.floors109 import NATIVE, PAIRS, inspect
from tools.mixed55 import Experiment
from tools.sketch_links94 import extract_one


def compare(raw):
    e = Experiment(raw)
    observed = inspect(raw)
    cuts = {c['operation']: c for c in observed}
    need(len(cuts) == len(observed) and cuts.keys() == e.group('Pocket'), 'pocket coverage')
    rows = []
    for step in e.chain:
        op = step.operation
        if op not in cuts:
            continue
        cut = cuts.pop(op)
        p = e.fields(op)['Profile']
        members, rest = indexed(e.rows[p].data, e.w, 'ProfileList')
        need(e.owners[p] == op and not rest and len(members) == 1, 'profile scope')
        (sk, ident), = members
        need(sk == step.sketch and e.node(sk, 'PRTSketch').ident == ident, 'member')
        sketch = extract_one(raw, sk)
        need(not sketch['lines'] and sketch['circles'], 'circle scope')
        spec = sorted((*c['xy'], c['radius']) for c in sketch['circles'])
        value, start = e.value(p)
        rows.append(dict(operation=op, profile=p, sketch=sk, member_id=ident,
                         profile_value_range=[start, start+len(value)],
                         circle_eas=[c['ea'] for c in sketch['circles']],
                         spec=spec, result=sorted(cut['circles']), kind=cut['kind']))
    need(rows and not cuts, 'operation coverage')
    return rows


def mismatch(rows):
    return [r['operation'] for r in rows if r['spec'] != r['result']]


def control(raw, left, right):
    """Exchange inline XY coordinates in two known H-092 records only."""
    e = Experiment(raw)
    circles = {c['ea']: c for sk in (98, 122) for c in extract_one(raw, sk)['circles']}
    spans = []
    for ea in (left, right):
        c = circles[ea]
        need(c['radius'] == 8 and c['center'] is None, 'inline R8')
        data, start = e.value(ea)
        xy = pack('<dBd', c['xy'][0], 0xe6, c['xy'][1])
        need(data.count(xy) == 1 and data[17:35] == b'\xe6'+xy, 'XY layout')
        spans.append(slice(start+18, start+35))
    a, b = spans
    need(raw[a] != raw[b], 'identical centers')
    buf = bytearray(raw)
    buf[a], buf[b] = raw[b], raw[a]
    rows = compare(bytes(buf))
    def pool(key):
        return sorted(circle for row in rows for circle in row[key])
    need(pool('spec') == pool('result'), 'global control')
    return dict(exchange=[left, right], ranges=[[s.start, s.stop] for s in spans],
                global_equal=True, mismatched_operations=mismatch(rows))


def prediction(xs):
    """Remaining volume and X centroid for the proposed uniform plate."""
    removed = pi*8**2*6
    v = 150*100*25 - len(xs)*removed
    return v, -sum(xs)*removed/v


def report(dev=None):
    files = {name: (NATIVE/name).read_bytes() for name in ('K5_9.CATPart', 'K5_11.CATPart')}
    if dev:
        for i, digest in enumerate(PAIRS['version'], 1):
            raw = (dev/digest).read_bytes()
            need(sha256(raw).hexdigest() == digest, 'input digest')
            files[f'v{i}'] = raw
    out = {}
    for name, raw in files.items():
        rows = compare(raw)
        need(not mismatch(rows), 'unexpected baseline mismatch')
        item = dict(sha256=sha256(raw).hexdigest(), cuts=rows)
        if name in ('v1', 'v2'):
            item['controls'] = [control(raw, 105, 128), control(raw, 128, 129)]
            need([c['mismatched_operations'] for c in item['controls']] ==
                 [[106, 130], []], 'control outcome')
        out[name] = item
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dev', nargs='?', type=Path)
    print(json.dumps(report(parser.parse_args().dev), indent=2))
