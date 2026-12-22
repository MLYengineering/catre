"""Experimental single-site edit, deliberately separate from catre.set_param."""
import math
import struct
from .graph import features, groups, resolve


def _selection(rows,name,key):
    hits=[r for r in rows if r['name']==name]
    if len(hits)!=1 or key not in hits[0]['dimensions']:
        raise ValueError('missing or ambiguous feature dimension')
    slot=hits[0]['dimensions'][key]
    if sum(s['offset']==slot['offset'] for r in rows for s in r['dimensions'].values())!=1:
        raise ValueError('shared dimension')
    return hits[0]['record'],slot

def change(data, name, key, expected, target):
    """Use one unambiguous feature alias and dimension. Cached geometry stays unchanged."""
    if not name or not all(type(v) in (float,int) and math.isfinite(v) and 0<v<1e7
                          for v in (expected,target)) or expected==target:
        raise ValueError('invalid name or value')
    rows=features(data)
    record,slot=_selection(rows,name,key)
    # Short IDs and reference operands are read-only. Keep the full graph's
    # ambiguity checks and require the same path using long IDs alone.
    long_rows=[r for t,nodes in groups(data,long_only=True) for r in resolve(nodes,t)]
    if _selection(long_rows,name,key)!=(record,slot):
        raise ValueError('inconsistent edit path')
    i=slot['offset']
    if slot['value']!=expected or data[i:i+8]!=struct.pack('<d',expected):
        raise ValueError('unexpected original value')
    out=data[:i]+struct.pack('<d',target)+data[i+8:]
    slot['value']=target
    if features(out)!=rows:
        raise ValueError('unexpected graph delta')
    return out
