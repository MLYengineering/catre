"""Count all R21 type 37 descriptors, including unresolved hits."""
from collections import Counter
import json
from struct import error
from audit_q2 import public_refs,read_streams
from catre.lineage import records
from catre.spec_stream import ref
from catre.sketch_dimension import TYPE37,inspect_dimension


def survey():
    files={}
    counts=Counter()
    for digest,buf in sorted(public_refs().items()):
        counts['documents']+=1
        try:
            p=read_streams(buf)['CATPrtCont'][0]
            rs,w=records(p)
        except (ValueError,KeyError,IndexError,error):
            continue
        counts['readable']+=1
        if 'ftype' not in w:continue
        marker=ref(w,'ftype')+TYPE37[:34]
        for serial,r in rs.items():
            if r.kind!='ConstraintDYS' or marker not in r.data:continue
            counts['hits']+=1
            try:
                if marker+TYPE37[34:] not in r.data:raise ValueError('descriptor suffix')
                item=inspect_dimension(p,rs,w,serial)
                counts['resolved']+=1
                counts['match' if item['match'] else 'different']+=1
            except (ValueError,KeyError,IndexError,error) as exc:
                item=dict(constraint=serial,link=[r.link,r.link_end],reason=str(exc))
                counts['open '+str(exc)]+=1
            files.setdefault(digest,[]).append(item)
    return dict(counts=counts,files=files)


if __name__=='__main__':print(json.dumps(survey(),indent=2,allow_nan=False))
