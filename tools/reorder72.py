"""Read-only reconstruction of the earlier R21 Hole bodies from a later stale save."""
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys

from catre.construct import integer
from catre.foundation import compact
from catre.links import vector
from catre.scope import need
from catre.spec_stream import ref
from tools.hole58 import closure
from tools.mixed55 import Experiment
from tools.roster48 import DEV
from tools.update57 import tagged

X = bytes.fromhex


def once(data,old,new):
    need(data.count(old)==1,'missing or ambiguous field')
    pos = data.index(old)
    need(pos==0 or data[pos-1]==254,'wrong field boundary')
    return data[:pos]+new+data[pos+len(old):]


def vocabulary(older):
    """Historical argument older denotes the later stale input. Reconstruct the earlier dictionary."""
    words = list(older)
    words.remove('ShowNoShowStamp')
    words.insert(words.index('_FtrList'),'ShowNoShowStamp')
    a,b = words.index('father'),words.index('values')
    need(b==a+1,'unexpected vocabulary order')
    words[a],words[b] = words[b],words[a]
    return words


def predict(e,op):
    """Use only the stale graph. Compare the original updated save after emission."""
    words = vocabulary(e.w)
    fields = e.fields(op)
    prior,label = fields['ResultIN']
    need(label=='ResultOUT','unexpected predecessor')
    previous = e.fields(prior)['ResultOUT']
    end = fields['EndLimit']
    need(e.fields(end)['Init']==(op,'ResultIN') and e.owners[end]==op,'end limit path')
    old,new = ref(e.w,'_FtrList'),ref(words,'_FtrList')
    def key(name):
        token = ref(e.w,name)
        need(token==ref(words,name),'other key moved')
        return token

    def relationship(name,target,kind,tag):
        return key(name)+integer(e.node(target,kind).ident)+b'\xe8'+bytes([tag])+X('1737fefe')

    def leading(body):
        return new+body[len(old):] if body.startswith(old) else body

    rows = {}
    for i in closure(e,op):
        value = e.value(i)[0]
        link = e.rows[i].data
        if i==op:
            # The roster count byte is copied verbatim. It does not always
            # equal the length of the serial list.
            outputs = relationship('ResultOUT',fields['ResultOUT'],'Solid',0xc8)
            inputs = relationship('ResultIN',previous,'Solid',0xc4)
            roster = value[-len(outputs+inputs)-9:-len(outputs+inputs)-1]
            need(roster.startswith(old) and roster[2:]==X('e8e01a37fefe') and
                 value.endswith(roster+outputs+inputs+b'\xfe'),'unexpected result suffix')
            value = value[:-len(roster+outputs+inputs)-1]
            for label,code,insert in (
                ('AnchorType','82e8d41c3781fe',leading(roster)),
                ('BottomType','82e8d41c3781fe',relationship('ResultOUT',fields['ResultOUT'],'Solid',0xd8)),
                ('Context','82e8c01c3781fe',relationship('ResultIN',previous,'Solid',0xd4))):
                anchor = key(label)+X(code)
                value = once(value,anchor,anchor+insert)
            value = once(value,relationship('EndLimit',end,'SimpleLimit',0xc4),
                         relationship('EndLimit',end,'SimpleLimit',0xd4))+b'\xfe'
            tail = (old+vector(*fields['_FtrList'])+key('ResultOUT')+compact(fields['ResultOUT'])
                    +key('ResultIN')+b'\xfd'+compact(prior)+key('ResultOUT'))
            need(link.endswith(tail),'unexpected link suffix')
            link = leading(tail)+link[:-len(tail)]
        else:
            value,link = leading(value),leading(link)
            if i==end:
                value = once(value,relationship('Init',previous,'Solid',0xc4),
                             relationship('Init',previous,'Solid',0xd4))
        rows[i] = value,link
    return rows


def audit(folder):
    def source(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest()==digest,'wrong dev input')
        return raw,Experiment(raw)
    # Keep historical variable and JSON names for reproducibility. old is the later save.
    raw,old = source(DEV[3][0])
    predictions = {op:predict(old,op) for op in sorted(old.group('Hole'))}
    _,new = source(DEV[4][0])
    need(vocabulary(old.w)==list(new.w),'dictionary prediction')
    output = []
    for op,predicted in predictions.items():
        need(set(predicted)==set(closure(new,op)),'ownership changed')
        before,after = [],[]
        for e,counts in ((old,before),(new,after)):
            for idx in (0,1):
                counts.append(sum((e.value(i)[0],e.rows[i].data)[idx]==row[idx]
                                  for i,row in predicted.items()))
        need(after==[len(predicted)]*2,'record prediction failed')
        end = old.fields(op)['EndLimit']
        init = tagged(old,end,'Init')
        controls = {}
        for label,pos,patch in [('mixed_marker',init['offset'],b'\xd4'),
                                ('wrong_init',init['offset']-5,pack('<I',old.nodes[op].ident))]:
            bad = raw[:pos]+patch+raw[pos+len(patch):]
            alt = Experiment(bad)
            alt.run()
            try:
                predict(alt,op)
            except ValueError:
                controls[label] = [pos,pos+len(patch)]
            else:
                raise ValueError('accepted '+label)
        def spans(e):
            v,start = e.value(op)
            row = e.rows[op]
            end = e.base+row.link_end-1
            return dict(value=[start,start+len(v)],links=[end-len(row.data),end])
        output.append(dict(hole=op,owned=len(predicted),unchanged=before,matched=after,
                           older=spans(old),updated=spans(new),controls=controls))
    total = sum(r['owned'] for r in output)
    changed = [total-sum(r['unchanged'][i] for r in output) for i in range(2)]
    return dict(older=DEV[3][0],updated=DEV[4][0],dictionary_size=len(new.w),
                counts=['values','links'],owned=total,changed=changed,holes=output)


if __name__=='__main__':
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
