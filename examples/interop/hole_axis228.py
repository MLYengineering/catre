"""Reproduce the seventh Hole ownership control in memory with a local cadmpeg."""
import argparse
import json

from catre import feature_groups, rounded_part
from catre.check_document import read_regions
from catre.product import Identity
from catre.scope import need
from tools import constraints191, graft172, reader141
from tools.test_long_spec228 import _plan, redirect_y


def compare(exe):
    raw, _ = rounded_part.build(_plan(7, False), identity=Identity(1600000000, 2048),
                                constrain_outline=True)
    spec = read_regions(raw)[16].payload
    bad, serial = redirect_y(spec)
    need(raw.count(spec) == 1 and len(bad) == len(spec), 'unexpected specification extent')
    offset = raw.index(spec)+graft172.Doc(spec).objects[serial]['at']
    ref = f'catia:outer:entity-record#{offset:010}'
    result = dict(serial=serial, native_edit_verified=False,
                  changed_spec_offsets=[i for i, (x, y) in enumerate(zip(spec, bad, strict=True)) if x != y])
    for key, data in (('clean', spec), ('redirected', bad)):
        checks, _ = constraints191.check(constraints191.Part(data))
        try:
            feature_groups.read_groups(data)
            reason = None
        except ValueError as exc:
            reason = str(exc)
        (design, _, model), findings = reader141._read(exe, raw.replace(spec, data))
        rows = design['sketch_constraints']
        result[key] = dict(fits=checks['the geometry fits the constraint'][:2],
                           binding_error=reason, cadmpeg_constraints=len(rows),
                           y_present=any(r['native_ref'] == ref for r in rows),
                           tessellations=len(model['tessellations']), check_findings=findings)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cadmpeg', required=True, help='local path to the executable')
    print(json.dumps(compare(parser.parse_args().cadmpeg), indent=2))
