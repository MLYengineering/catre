"""Experimental single-site edit, deliberately separate from catre.set_param."""
import math
import struct
from .graph import features

def change(data, name, key, expected, target):
    """Use one unambiguous feature alias and dimension. Cached geometry stays unchanged."""
    if not name or not all(type(v) in (float,int) and math.isfinite(v) and 0<v<1e7
                          for v in (expected,target)) or expected==target:
        raise ValueError('invalid name or value')
    rows=features(data)
    hits=[r for r in rows if r['name']==name]
    if len(hits)!=1 or key not in hits[0]['dimensions']:
        raise ValueError('missing or ambiguous feature dimension')
    slot=hits[0]['dimensions'][key]
    i=slot['offset']
    if sum(s['offset']==i for r in rows for s in r['dimensions'].values())!=1:
        raise ValueError('shared dimension')
    if slot['value']!=expected or data[i:i+8]!=struct.pack('<d',expected):
        raise ValueError('unexpected original value')
    out=data[:i]+struct.pack('<d',target)+data[i+8:]
    slot['value']=target
    if features(out)!=rows:
        raise ValueError('unexpected graph delta')
    return out
