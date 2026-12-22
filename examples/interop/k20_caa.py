"""Read local R21 Hole sketch links. Run python -m examples.interop.k20_caa PATH."""
import json
from pathlib import Path
import sys

from catre.check_document import read_regions
from catre.mounting_io import load
from catre.scope import need
from catre.spec_stream import parse
from tools.solver77 import constraint, trace


def observe(raw):
    """Emit only file-local serials, axis roles and measurements for supported Holes."""
    spec = read_regions(raw)[16].payload
    need(spec[83:88]==b'V5R21','R21 required')
    sketches = trace(raw)
    stream = parse(spec)
    rows = {r.serial:r for r in stream.rows}
    holes = {}
    for item in sketches:
        role = item['role']
        if role not in ('position','section'):
            continue
        op = item['operation']
        hole = holes.setdefault(op,dict(hole=op))
        need(role not in hole,'duplicate sketch role')
        _,h,v = item['axes']
        axes = {h:('H','Y'),v:('V','X')}
        out = {k:item[k] for k in ('sketch','solver','support')}
        out.update(axes=dict(H=h,V=v),constraints=[])
        if role=='position':
            out.update(point=item['point'],xy_mm=item['xy'])
        dimensions = {d['constraint']:d for d in item['dimensions']}
        for key,code in zip(item['constraints'],item['types'],strict=True):
            record = dict(constraint=key,type=code)
            if role=='position':
                need(code in (33,34),'unsupported point constraint')
                targets = constraint(rows[key].data,stream.words)['elts']
                a,b = [ea for ea,_ in targets]
                axis,point = (a,b) if code==33 else (b,a)
                need(point==item['point'] and axis in axes,'unsupported axis target')
                record['axis'],record['coordinate'] = axes[axis]
                if code==33:
                    d = dimensions[key]
                    record.update(length=d['length'],offset_mm=d['mm'])
                else:
                    record['coincident'] = True
            out['constraints'].append(record)
        hole[role] = out
    need(holes and all('position' in h and 'section' in h for h in holes.values()),
         'expected paired Hole sketches')
    return dict(driving_mode='unverified',holes=list(holes.values()))


def main():
    if len(sys.argv)!=2 or sys.argv[1] in ('-h','--help'):
        print(__doc__,file=sys.stderr)
        return 0 if len(sys.argv)==2 else 2
    try:
        report = json.dumps(observe(load(Path(sys.argv[1]))),allow_nan=False)
    except Exception:
        # Filesystem and parser errors can contain private paths or document text.
        print('Unreadable file or unsupported R21 Hole layout.',file=sys.stderr)
        return 1
    print(report)
    return 0


if __name__=='__main__':
    sys.exit(main())
