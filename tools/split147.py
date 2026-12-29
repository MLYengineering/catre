"""H-147. Which H-144 pairs can reveal a stale result? In-memory controls only."""
import argparse
from hashlib import sha256
import json
from struct import pack, unpack

from catre.check_document import read_regions
from catre.product import Identity
from catre.scope import need
from tools import consistency143, display142, package127, pairs144, session2

SPEC, BODY, DISPLAY = 16, 20, 36
BASE = json.loads((pairs144.ROOT/'state/h128.json').read_text(encoding='utf8'))['baseline_mm']


def _build(row, role, uid):
    family = row['family']
    if family in pairs144.EXTRA:
        design = package127.source(family, edited=role == 'edited')
        return package127.compile_source(family, design, uid)
    values = dict(BASE[family])
    if role == 'edited':
        values[row['dimension']] = row['to_mm']
    return pairs144._fresh(family, values, uid)


def _inputs(row):
    """Check both shipped designs first. Never splice their distinct identities."""
    docs = []
    for role in ('original', 'edited'):
        ref = row[role]
        uid = Identity(ref['epoch'], ref['nonce'], line_id=ref['line_id'])
        raw = _build(row, role, uid)
        need(sha256(raw).hexdigest() == ref['sha256'], 'H-144 digest changed')
        docs.append((raw, uid))
    (old, uid), (shipped, _) = docs
    goal = _build(row, 'edited', uid)
    a, b = read_regions(shipped), read_regions(goal)
    for k in (SPEC, BODY, DISPLAY):
        need(sum(x != y for x, y in zip(a[k].payload, b[k].payload, strict=True)) == 1,
             'unexpected identity delta')
    return old, goal


def _splice(raw, src, donor, keys):
    out = bytearray(raw)
    for i in keys:
        at, n = src[i].offset, len(src[i].payload)
        need(len(donor[i].payload) == n, 'not a fixed-width splice')
        out[at:at+n] = donor[i].payload
    return bytes(out)


def _check_identity(regions):
    """In these generated layouts the body and embedded display use the next epoch."""
    host, nonce, epoch, _ = unpack('<4I', bytes.fromhex(regions[2].name[1:]))
    for k, stamp in ((SPEC, epoch), (BODY, epoch+1)):
        need(regions[k].payload.count(pack('>3I', host, nonce, stamp)) == 1, 'stream identity')
    nested = read_regions(regions[DISPLAY].payload)
    need(nested[2].name.startswith('.'+pack('<3I', host, nonce, epoch+1).hex()), 'display identity')


def _verify(old, goal, mixed):
    """Compare with the reciprocal route, rebuilding the target directory if needed."""
    a, b = read_regions(old), read_regions(goal)
    need(a.keys() == b.keys() and a[2].name == b[2].name, 'identity or layout')
    _check_identity(a)
    _check_identity(b)
    changed = {i for i in a if a[i].payload != b[i].payload}
    need(changed in ({SPEC}, {SPEC, BODY, DISPLAY}), 'unexpected stream changes')
    need(len(a[BODY].payload) == len(b[BODY].payload), 'body width')
    delta = len(b[DISPLAY].payload)-len(a[DISPLAY].payload)
    need(display142._replace(b, {}, False) == goal, 'target repack differs')
    rebuilt = display142._replace(b, {i: a[i].payload for i in (BODY, DISPLAY)}, False)
    need(mixed == rebuilt, 'reciprocal reconstruction differs')
    if not delta:
        need(mixed == _splice(goal, b, a, (BODY, DISPLAY)), 'direct swap differs')
    m = read_regions(mixed)
    need(m[SPEC].payload == b[SPEC].payload and _splice(mixed, m, a, (SPEC,)) == old,
         'not reversible by specification alone')
    return delta


def _signal(row):
    a, b = row['original'], row['edited']
    dv = abs(a['volume_mm3']-b['volume_mm3'])
    axes = ''.join(k for k, x, y in zip('xyz', a['centroid_mm'], b['centroid_mm'], strict=True)
                   if abs(x-y) > 2*session2.CENTRE_TOL)
    if dv > 2*session2.VOLUME_TOL:
        return 'volume'
    return 'centroid_'+axes if axes else 'none'


def _measure(raw, row, role):
    """Read the solid and display independently of the edited specification."""
    from tools import verify144

    family, ref = row['family'], row[role]
    if family in verify144.FACES:
        verify144.check(raw, family, ref)
    else:
        design = package127.source(family, edited=role == 'edited')
        got = package127.measure(raw, design, solid=True, mesh=True)
        need(all(got[k] == ref[k] for k in ('shapes', 'volume_mm3', 'centroid_mm')),
             'H-127 observation differs')


def _mesh_shift(row, mixed, goal):
    """Check the signed displacement even for the equal-volume H-127 Pocket."""
    from catpart.geometry.export import export_mesh_with_faces
    from examples.interop.mesh_centroid import measure

    centres = []
    for raw in (mixed, goal):
        _, vertices, triangles, _ = export_mesh_with_faces(raw)
        centres.append(measure(vertices, triangles)['centroid_mm'])
    for x, y, a, b in zip(*centres, row['original']['centroid_mm'], row['edited']['centroid_mm'],
                          strict=True):
        need(abs((y-x)-(b-a)) < session2.CENTRE_TOL, 'mesh centroid shift')


def probe(row, measure=False):
    old, goal = _inputs(row)
    a, b = read_regions(old), read_regions(goal)
    mixed = _splice(old, a, b, (SPEC,))
    delta = _verify(old, goal, mixed)
    need(pairs144._lengths(old, mixed, row['access']) == row['length_records'], 'driver drift')
    signal = _signal(row)
    need((mixed == goal) == (signal == 'none'), 'geometry and predicted separation differ')
    if measure:
        _measure(mixed, row, 'original')
        _measure(goal, row, 'edited')
        if signal.startswith('centroid_'):
            _mesh_shift(row, mixed, goal)
    hole = None
    if row['family'] in ('K14', 'K18', 'K19', 'K20'):
        report = consistency143.inspect(mixed)
        hole = report['outlier'] or report['status']
    spec = a[SPEC]
    return dict(spec_span=[spec.offset, spec.offset+len(spec.payload)],
                changed_spec_bytes=sum(x != y for x, y in zip(spec.payload, b[SPEC].payload, strict=True)),
                display_delta_bytes=delta, signal=signal, through_hole=hole)


def audit(measure=False):
    cases = {key: probe(row, measure) for key, row in session2.PAIRS.items()}
    return dict(hypothesis='H-147', catia_tested=False, measured=measure, cases=cases)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--measure', action='store_true', help='also check the sewn solids and the display')
    print(json.dumps(audit(cli.parse_args().measure), indent=2, allow_nan=False))
