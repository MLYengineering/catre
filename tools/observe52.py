"""Read-only search for R21 point-to-line and point-to-axis dimensions. No file uploads."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import error

from catre.graph import decode
from catre.lineage import records
from catre.position import distance, relationship
from catre.scope import named_stream, need
from catre.sections import direct
from catre.sketch_dimension import TYPE37
from catre.spec_stream import ref

UNSUPPORTED = (ValueError,TypeError,KeyError,IndexError,error,OverflowError,AttributeError)


def probe(raw):
    from catpart.containers import parse_container_table
    from catpart.version import detect_version
    result = dict(sha256=sha256(raw).hexdigest(),release=detect_version(raw),
                  scope='logical CATPrtCont [start,end)',measurements=[],unresolved=[])
    try:
        need(result['release'].startswith('V5R21'),'R21 only')
        entry, = [c for c in parse_container_table(raw) if c.name=='CATPrtCont']
        spec = named_stream(raw,bytes.fromhex(entry.guid))[0]
        rs,w = records(spec)
    except UNSUPPORTED:
        result['abstain'] = 'unsupported release or specification'
        return result
    if 'ftype' not in w:
        return result
    marker = ref(w,'ftype')+TYPE37[:30]
    centers = {}
    # A serial here only shows a direct Center reference. No feature ownership is inferred.
    for r in rs.values():
        if r.kind=='2DCircle':
            try:
                center = direct(r.data,w).get('Center')
            except UNSUPPORTED:
                continue
            if center is not None:
                centers.setdefault(center,[]).append(r.serial)
    for k,r in rs.items():
        if r.kind!='ConstraintDYS' or marker not in r.data:
            continue
        i = r.data.index(marker)+len(marker)
        kind = int.from_bytes(r.data[i:i+4],'little')
        if kind not in (33,34):
            continue
        try:
            need(r.data.count(marker)==1,'ambiguous descriptor')
            fields = relationship(r.data,w)
            ids = [k,*fields.get('values',[])]
            nodes = {a:decode(spec,rs[a].offset,rs[a].end,w) for a in ids}
            d = distance(spec,rs,w,nodes,k)
            d['direct_circle_candidates'] = centers.get(d['point'],[])
            result['measurements'].append(d)
        except UNSUPPORTED:
            result['unresolved'].append(dict(serial=k,kind=kind,link=[r.link,r.link_end]))
    return result


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('part',type=Path)
    print(json.dumps(probe(cli.parse_args().part.read_bytes()),indent=2,allow_nan=False))
