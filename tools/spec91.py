"""Re-emit the complete R21 OSMX specification of the known version edit."""
import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import struct

from catre.archive import LE
from catre.check_document import read_regions
from catre.construct import frame, integer, scalar
from catre.foundation import compact, stamp
from catre.graph import compact_at, tables, uint
from catre.links import vector
from catre.scope import need
from catre.sections import end_of, section
from catre.spec_stream import HEADER, attributes, descriptor, parse, ref, wrap
from tools import revisions85 as rev
from tools.mixed55 import Experiment


@dataclass(frozen=True)
class Save:
    epoch: int
    slot: int

    def __post_init__(self):
        need(0 < self.epoch < 2**32 and 20 < self.slot < 1_000_000, 'save clock')

    @classmethod
    def from_root(cls, name):
        need(name.startswith('.') and len(name)==32, 'unsupported root label')
        return cls(*struct.unpack('<II', bytes.fromhex(name[-16:])))

    def label(self, original):
        return original[:-16]+(LE(self.epoch)+LE(self.slot)).hex()

    def tick(self, back):
        need(0 <= back < self.slot, 'clock underflow')
        return (self.epoch % 3600)*1_000_000+self.slot-back


def checked(folder, digest):
    data = (folder/digest).read_bytes()
    need(sha256(data).hexdigest()==digest, 'development digest')
    return data


def types(kinds):
    # ParameterSet shares the Literals family and has code 177.
    def describe(k):
        if k!='ParameterSet':
            return descriptor(k)
        label = descriptor('String')
        need(label[31:35]==LE(5), 'String descriptor')
        return label[:31]+LE(177)+label[35:]
    return [describe(k) for k in kinds]


def assemble(kinds, words, rows):
    """Emit the type, object, link, visual and dictionary sections from rows."""
    objects, links, attrs = [], [], []
    for kind, body, header, value, tail, prefix, fields in rows:
        objects.append(frame(5,body+frame(6,header)+frame(7,value)+tail))
        links.append(frame(9,prefix+frame(10,fields+b'\xfe')))
        attrs.append(attributes(kind,words))
    labels = frame(12,compact(len(kinds))+b''.join(types(kinds)))+compact(len(rows))
    content = frame(4,b''.join(objects)+b'\xde')+frame(8,b''.join(links))
    return wrap(labels,content,frame(11,b''.join(attrs))+b'\xfe',words)


def split(e):
    data = e.s
    stream = parse(data)
    rows = {}
    for i,r in e.rows.items():
        h = end_of(data,r.offset+7,r.end,6)
        k = end_of(data,h,r.end,7)
        p = r.link_end-len(r.data)-7
        need(end_of(data,p,r.link_end,10)==r.link_end,'link payload boundary')
        rows[i] = (r.kind,data[r.offset+6:r.offset+7],data[r.offset+13:h],
                   data[h+6:k],data[k:r.end],data[r.link+6:p],r.data)
    need(list(rows)==list(range(1,len(rows)+1)) and
         assemble(stream.kinds,e.w,rows.values())==data,'unsupported source framing')
    return stream.kinds,rows


def additions(kinds, words, ids, first, save):
    """One String owned by the new ParameterSet, itself owned by the part."""
    def key(w):
        return ref(words,w)

    def head(i,role,flags,back):
        name = kinds[-2+i-first]
        label = compact(kinds.index(name)+1)
        start = (bytes((0,flags))+key(name)+key(role)+b'\xea'+LE(i)+stamp(save.tick(back)))
        modified = compact(ids[i])+integer(save.epoch)
        return name,label,start,modified

    part, group = 2,first+1
    name,label,start,modified = head(first,rev.PARAMETER,0,20)
    value = b'\x85\x93'+compact(1)+key(name)+key(rev.TEXT)+b'\x81\x49'
    yield (name,b'\x02',start+modified+b'\x81\x03'+label,b'\xfe',value,
           b'\x14\x01'+label+compact(group),b'')
    name,label,start,modified = head(group,'ParameterSet',8,18)
    header = start+compact(1)+modified+integer(save.epoch)+b'\x03'+label
    key_list = key('Components')
    yield (name,b'\0',header,key_list+compact(2)+b'\xe8\xe1\x1a\x37\xfe\xfe\xfe',
           stamp(save.tick(17)),b'\x54\x01'+label+compact(part)*2,key_list+vector(first))


def predict(source, save):
    """Take only the earlier file and two caller-supplied save coordinates."""
    e = Experiment(source)
    before = Save.from_root(read_regions(source)[2].name)
    need(save.epoch>=before.epoch and save.slot>=before.slot+21,'save must follow source')
    kinds, rows = split(e)
    ids, _, _, words, bodies = rev.predict(e,False)
    old = rev.headers(e)
    limit,length,_ = rev.height(e)
    need(e.rows[2].kind=='MechanicalPart' and rows[2][4]==stamp(before.tick(2)),
         'source part clock')
    order = [limit]+[i for op in e.chain for i in (op.operation,op.result)]+[3,5,2]
    need({i for i in old if old[i]!=ids[i]}==set(order+[length]),'renewal order')
    result = []
    for i,(kind,body,h,_,tail,prefix,_) in rows.items():
        r = e.rows[i]
        value, links = bodies[i]
        if i in order or i==length:
            names = ref(e.w,kind)+ref(e.w,r.role)
            start = 2+len(names)
            need(h[2:start]==names and h[start:start+5]==b'\xea'+LE(i)
                 and h[start+5]==128 and h[1] in (0,8),'record identity')
            # Five-byte stamp payload, then an optional ordinal before the ID.
            p = start+11+int(h[1]==8)
            q = p+len(compact(old[i]))
            need(h[p:q]==compact(old[i]) and h[q]==128 and
                 0<uint(h,q+1)<=before.epoch,'record modification field')
            h = (h[:2]+ref(words,kind)+ref(words,r.role)+h[start:p]+compact(ids[i])
                 +integer(save.epoch)+h[q+5:])
            if i==length:
                pos = e.nodes[i].payload-(r.end-len(tail))
                need(pos>0 and tail[pos-1:pos+8]==scalar(25),'length scalar')
                tail = tail[:pos-1]+scalar(31)+tail[pos+8:]
            else:
                need(len(tail)==6 and tail[0]==128,'object modification tick')
                tail = stamp(save.tick(3+len(order)-1-order.index(i)))
        result.append((kind,body,h,value,tail,prefix,links))
    kinds = kinds+['String','ParameterSet']
    result.extend(additions(kinds,words,ids,len(rows)+1,save))
    return assemble(kinds,words,result)


def ranges(raw):
    stream = parse(raw)
    obj_end = end_of(raw,stream.first,stream.last,4)
    attr_end = end_of(raw,stream.last,len(raw),11)
    return dict(header_and_types=[0,stream.first],objects=[stream.first,obj_end],
                links=[obj_end,stream.last],visuals=[stream.last,attr_end+1],
                dictionary=[attr_end+1,len(raw)])


def clock_survey(folder):
    """Test the time component separately from the root-to-object counter gap."""
    roster = Path(__file__).resolve().parents[1]/'state'/'h083.json'
    names = json.loads(roster.read_text())['files']
    by_gap = Counter()
    matches = readable = 0
    excluded = []
    for digest in names:
        raw = checked(folder,digest)
        try:
            regions = read_regions(raw)
            data = regions[16].payload
            (_,stop,words), = tables(data)
            type_end = end_of(data,len(HEADER)+4,stop,12)
            rows,_ = section(data,compact_at(data,type_end)[1],stop,words)
            part = rows[1]
            header = data[part.offset+13:end_of(data,part.offset+7,part.end,6)]
            tail = data[part.end-6:part.end]
            need(part.kind=='MechanicalPart' and header[-12]==tail[0]==128,'part stamp')
        except (ValueError, KeyError, IndexError):
            excluded.append(digest)
            continue
        readable += 1
        sec,slot = divmod(int.from_bytes(tail[1:],'little'),1_000_000)
        matches += sec==uint(header,len(header)-11)%3600
        try:
            clock = Save.from_root(regions[2].name)
        except ValueError:
            continue
        by_gap[str(clock.slot-slot)] += 1
    return dict(total=len(names),readable=readable,excluded=excluded,
                second_matches=matches,root_gap_counts=dict(sorted(by_gap.items())))


def measure(folder):
    one,two = rev.PAIRS['version']
    source = checked(folder,one)
    source_clock = Save.from_root(read_regions(source)[2].name)
    # A local allocation after the previous root, without consulting the second save.
    provisional = predict(source,Save(source_clock.epoch,source_clock.slot+21))
    target = checked(folder,two)
    entries = read_regions(target)
    save = Save.from_root(entries[2].name)
    expected = predict(source,save)
    actual = entries[16].payload
    need(expected==actual,'specification differs')
    after = parse(expected)
    rev.parameter(Experiment(target),len(after.rows)-1)
    first = parse(read_regions(source)[16].payload)
    return dict(pair=[one,two],inputs=['source','declared edit','root epoch','root slot'],
                byte_ranges=ranges(expected),sha256=sha256(expected).hexdigest(),
                bytes=[first.end,after.end],types=[len(first.types),len(after.types)],
                rows=[len(first.rows),len(after.rows)],visuals=len(after.attrs),
                words=len(after.words),elapsed=save.epoch-source_clock.epoch,
                slot_delta=save.slot-source_clock.slot,
                provisional_differences=sum(a!=b for a,b in zip(provisional,actual,strict=True)),
                with_save_clock_exact=actual==expected,clock_survey=clock_survey(folder))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory',type=Path)
    print(json.dumps(measure(cli.parse_args().directory),indent=2))
