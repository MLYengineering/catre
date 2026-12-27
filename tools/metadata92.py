"""Non-geometric resave fields on the three H-087 development pairs."""
import re

from catre.archive import LE
from catre.construct import frame, integer
from catre.foundation import compact, stamp
from catre.graph import compact_at, tables, uint
from catre.product import representation
from catre.properties import short
from catre.scope import need
from catre.sections import end_of, section
from catre.spec_stream import HEADER, parse, ref, wrap


def rotate(index, data):
    """Move AppliCont behind all other records and re-index in eight-byte units."""
    data_rows = []
    pos = i = 0
    while i < len(index):
        need(i+32<=len(index) and pos+40<=len(data),'truncated index or record')
        end = i+8*int.from_bytes(index[i:i+2],'little')
        stop = pos+8*uint(data,pos+4)
        number = i//8+1
        need(i+32<=end<=len(index) and pos+40<=stop<=len(data) and
             uint(index,i+20)==pos//8+1 and uint(data,pos)==number and
             uint(index,i+24)==uint(index,i+28)==number,'container index')
        data_rows.append((i,data[pos:stop]))
        i,pos = end,stop
    need(pos==len(data) and len(data_rows)>=2 and data_rows[0][1][40:].startswith(b'AppliCont\0') and
         data_rows[1][1][40:].startswith(b'CATCompoundCont\0'),'application record')
    revised = bytearray(index)
    ordered = bytearray()
    for i,record in data_rows[1:]+data_rows[:1]:
        revised[i+20:i+24] = LE(len(ordered)//8+1)
        ordered.extend(record)
    return bytes(revised),bytes(ordered)


def layers(data):
    """Reorder whole layer types and named values, including their nested data."""
    root = b'CATStdLayersAndFilters'
    def token(name):
        label = root+(b'.'+name if name else b'')
        return LE(len(label))+label

    def reorder(raw, old, new):
        labels = [token(k) for k in old]
        need(all(raw.count(k)==1 for k in labels),'layer keys')
        starts = [raw.index(k) for k in labels]
        need(starts==sorted(starts) and starts[0]==0,'layer order')
        parts = {k:raw[i:j] for k,i,j in zip(old,starts,starts[1:]+[len(raw)],strict=True)}
        return b''.join(parts[k] for k in new)

    types,values = b'_TYP'+LE(2),b'_VAL'+LE(6)
    p = data.index(types)+len(types)
    q = data.index(values,p)
    need(data.startswith(b'_STD') and data.endswith(b'_END'),'layer envelope')
    keys = [b'CATLayer',b'CATLayersFilter']
    order = [b'Current.Filter',b'Layers',b'Current.Layer',b'',b'Current',b'LayersFilters']
    return (data[:p]+reorder(data[p:q],keys,keys[::-1])+values+
            reorder(data[q+len(values):-4],order,[order[i] for i in (0,3,2,1,5,4)])+data[-4:])


def summary(data, before, save):
    """Move the first version record to the end of its seven-key property set."""
    p = data.index(short(b'CATSummaryInformation'))+len(short(b'CATSummaryInformation'))
    need(uint(data,p)==7,'summary count')
    p += 4
    first = short(b'FirstStreamed')+LE(14)
    need(data.startswith(first,p),'initial summary order')
    q = p+len(first)
    q += 4+uint(data,q)
    last = short(b'OMBDocument_0001')+LE(3)
    r = data.index(last,q)+len(last)
    need(data.startswith(short(b'LastSaveVersion'),q) and uint(data,r)==before,
         'summary save time')
    return data[:p]+data[q:r]+LE(save)+data[p:q]+data[r+4:]


def osm(data, edit):
    """Decode and rebuild both OSMX layouts without scanning across frame boundaries."""
    (_,stop,words), = tables(data)
    start = len(HEADER)+4
    need(data.startswith(HEADER) and uint(data,start-4)==stop,'OSMX header')
    count,first = compact_at(data,end_of(data,start,stop,12))
    rows,last = section(data,first,stop,words)
    need(count==len(rows),'OSMX rows')
    def emit(change):
        items = []
        for r in rows:
            h = end_of(data,r.offset+7,r.end,6)
            k = end_of(data,h,r.end,7)
            pieces = data[r.offset+13:h],data[h+6:k],data[k:r.end]
            header,value,tail = edit(r.kind,words,*pieces) if change else pieces
            items.append(frame(5,data[r.offset+6:r.offset+7]+frame(6,header)+frame(7,value)+tail))
        links = data[rows[0].link-6:last]
        return wrap(data[start:first],frame(4,b''.join(items)+b'\xde')+links,data[last:stop],words)
    need(emit(False)==data,'OSMX no-op')
    return emit(True)


def camera(data, before, save):
    def edit(kind, words, header, value, tail):
        if kind=='CATCatalogManager':
            return header,value,tail
        need(kind=='CATCameraFeat' and header[15:21]==compact(0)+integer(before),
             'camera header')
        header = header[:16]+integer(save)+header[21:]
        # The extension follows the matrix in the H-092 pairs and the
        # type field in the H-124 twin. Preserve its exact position.
        matrix = ref(words,'matrix')+compact(60)+b'\xe8\xe0\x07\x37'+compact(12)+compact(0)
        need(value.startswith(matrix),'initial camera matrix')
        k = len(matrix)+12*9+1
        need(all(value[j]==230 for j in range(len(matrix),k-1,9)) and
             value[k-1]==254, 'camera matrix extent')
        out = ref(words,'matrix')+compact(60+4*12)+value[2:k]
        extension = ref(words,'$OSM_Xts')+b'\x81\xe8\xe0\x1a\x37\xfe\xfe'
        after_type = not value.startswith(extension,k)
        for name,size in [('type',8),('viewAngle',16),('focus',16),('zoom',16),('Name',9)]:
            if name == ('viewAngle' if after_type else 'type'):
                need(value.startswith(extension,k), 'camera extension')
                out += extension
                k += len(extension)
            field = value[k:k+size]
            old,delta = (3,2) if name=='Name' else (2,1)
            need(field.startswith(ref(words,name)+compact(old)+b'\xe8') and
                 field.endswith(b'\xfe'),'camera field')
            out += field[:1]+compact(old+delta)+field[2:]
            k += size
        need(k==len(value),'camera end')
        return header,out,tail
    return osm(data,edit)


def product(regions, before, save, old_id, new_id):
    uid = b''.join(int(n,16).to_bytes(4,'big') for n in regions[16].name.split('_')[1:])
    need(len(uid)==16,'part UID')
    def edit(kind, words, header, value, tail):
        if kind=='ASMPRODUCT':
            key = compact(old_id+1)+integer(before.epoch)
            need(header[15:-7]==key and tail==stamp(before.tick(1)),'old product state')
            header = header[:15]+compact(new_id+1)+integer(save.epoch)+header[-7:]
            tail = stamp(save.tick(2))
        elif kind=='PRDREP':
            label = representation(uid,2,int.from_bytes(uid[8:12],'big'))
            need(value.endswith(label+b'\x81\xfe\xfe'),'old part reference')
            value = value[:-len(label)-3]+representation(uid,2,before.epoch)+value[-3:]
        return header,value,tail
    return osm(regions[12].payload,edit)


def properties(data, old, new):
    """The sixth catalog is Literals. Count two uses for each instance."""
    def count(stream):
        spec = parse(stream)
        kinds = {k for k,t in zip(spec.kinds,spec.types,strict=True) if t[:1]==compact(6)}
        return 2*sum(row.kind in kinds for row in spec.rows)

    def label(name):
        return b''.join(b';\x01'+bytes([b]) for b in name)

    old_name = label(b'version_part_v1.CATPart')
    new_name = label(b'version_part_v2.CATPart')
    refs = list(re.finditer(rb'\x9f\x22....\x22....\x23',data,re.S))
    need(len(refs)==16 and data[:refs[0].start()].endswith(old_name),'document symbols')
    p = refs[6].end()
    need(label(b'Literals.feat') in data[refs[5].end():p] and uint(data,p)==count(old),
         'Literals count')
    q = refs[0].start()
    return data[:q-len(old_name)]+new_name+data[q:p]+LE(count(new))+data[p+4:]


def resave(regions, before, save):
    index,data = rotate(regions[6].payload,regions[7].payload)
    return {6:index,7:data,33:layers(regions[33].payload),
            39:camera(regions[39].payload,before,save),
            44:summary(regions[44].payload,before,save)}
