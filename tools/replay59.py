"""Which K13 value programs and link bodies replay in the two R21 controls?"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from catre.bore56 import Blind
from catre.foundation import compact
from catre.graph import word
from catre.hole_fields import programs, ROWS
from catre.scope import need
from catre.sections import compact_at
from catre.spec_stream import ref
from tools.hole58 import closure
from tools.mixed55 import Experiment
from tools.roster48 import DEV


def remap(data,words,serial):
    """Translate EA operands in the emitted 7C0A body, preserving OIDs and keys."""
    out = bytearray()
    pos = 0

    def key():
        nonlocal pos
        label,pos = word(data,pos,words)
        out.extend(ref(words,label))
        return label

    def number(link=False):
        nonlocal pos
        v,pos = compact_at(data,pos)
        out.extend(compact(serial(v) if link else v))
        return v

    while pos<len(data):
        name = key()
        if name in ('_FtrList','OutputGeoms'):
            count = number()
            need(number()==0,'vector marker')
            for _ in range(count):
                number(True)
                if name=='OutputGeoms':
                    need(data[pos]==128,'indexed axis')
                    out.extend(data[pos:pos+5])
                    pos += 5
                else:
                    need(number()==0,'list marker')
        elif data[pos]==253:
            out.append(253)
            pos += 1
            number(True)
            key()
        else:
            number(True)
    return bytes(out)


def replay(e,record):
    op = record['operation']['ea']
    refs = e.fields(op)
    pos = refs['Sketch']
    prior = refs['ResultIN'][0]
    table = {9:e.fields(e.fields(pos)['AbsoluteAxis'])['GenerElts'],
             25:prior,26:e.fields(prior)['ResultOUT']}
    # A relative EA mapping is a hypothesis specific to these two windows.
    table.update({i:i+op-64 for i in ROWS})
    need(set(closure(e,op))=={table[i] for i in ROWS if i not in (60,61,62,63)},
         'unsupported closure')
    names = {'Position_Bore':e.nodes[pos].alias,'Bore_Blind':e.nodes[op].alias}
    shape = Blind(*record['point']['xy'],record['diameter']['mm'],record['length']['mm'])
    f,l = programs(lambda k:ref(e.w,names.get(k,k)),lambda i:e.nodes[table[i]].ident,
                   {k:v[:-1] for k,v in shape.packets().items()})
    result = []
    for i,(kind,role,flags,*_) in ROWS.items():
        n = table[i]
        row = e.rows[n]
        need((row.kind,row.role)==(kind,role),'role mismatch')
        value = b'\xfe'.join(f.get(i,()))+b'\xfe'*(2 if flags else 1)
        links = remap(b''.join(l.get(i,())),e.w,table.__getitem__)
        src,start = e.value(n)
        end = e.base+row.link_end-1
        need(e.s[row.link_end-1-len(row.data):row.link_end-1]==row.data,'field span')
        result.append([n,start,start+len(src),src==value,end-len(row.data),end,row.data==links])
    return dict(operation=op,program_matches=sum(r[3] for r in result),
                link_matches=sum(r[6] for r in result),rows=result)


def audit(directory):
    out = {}
    for digest,_,_ in DEV[3:5]:
        raw = (directory/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'input hash')
        e = Experiment(raw)
        out[digest] = [replay(e,r) for r in e.run()['records'] if r['operation']['ea'] in (64,228)]
    return out


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2,allow_nan=False))
