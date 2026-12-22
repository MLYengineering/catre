"""Short object identifiers. Re-encode one synthetic part instead of storing a native file."""
from pathlib import Path
import re
from unittest import TestCase, main

from catre.assembly import build, indexed, inspect
from catre.block_check import read_block
from catre.body_modes import modes
from catre.check_document import read_regions
from catre.construct import Block, frame, integer
from catre.foundation import compact
from catre.graph import REFERENCE, decode, features, header_id, resolve, tables, uint, word
from catre.lab import change
from catre.lineage import attribute, confirmed, serial_fields, solid_id
from catre.links import indexed as pairs
from catre.sections import compact_at, section
from catre.spec_stream import parse, ref, wrap, HEADER

NATIVE = Path(__file__).resolve().parents[1]/'examples/native'


def shorten(spec,*,headers=True,operands=True):
    """Write every object identifier in the compact form, as native files with small values do."""
    s = parse(spec)
    nodes = [decode(spec,r.offset,r.end,s.words) for r in s.rows]
    known = {n.ident for n in nodes if n}
    lists = [ref(s.words,n) for n in ('_FtrList','ProfileList','Constraints','OutputGeoms','values') if n in s.words]
    objects,links = [],[]
    for r in s.rows:
        body = spec[r.offset:r.end]
        j = 7+uint(body,9)
        k = j+uint(body,j+2)
        head,value,tail = body[13:j],body[j+6:k],body[k:]
        if headers and (head[1]!=4 or r.kind!='CATCatalogManager'):
            _,p = word(head,2,s.words)
            _,p = word(head,p,s.words)
            p += 11
            if head[1]&8:
                _,p = compact_at(head,p)
            ident,q = compact_at(head,p)
            head = head[:p]+compact(ident)+head[q:]
        if operands:
            value = REFERENCE.sub(lambda m:m[0].replace(m['id'],compact(compact_at(m['id'],0)[0]),1),value)
        objects.append(frame(5,body[6:7]+frame(6,head)+frame(7,value)+tail))
        row = spec[r.link:r.link_end]
        data = r.data
        for key in lists:
            for at in [m.start() for m in re.finditer(re.escape(key),data)]:
                try:
                    items,rest = indexed(data[at:],s.words,word(key,0,s.words)[0])
                except (ValueError,IndexError):
                    continue
                if items and all(v in known for _,v in items):
                    packed = compact(len(items))+b'\x81'+b''.join(compact(i)+compact(v) for i,v in items)
                    data = data[:at]+key+packed+rest
        links.append(frame(9,row[6:len(row)-len(r.data)-7]+frame(10,data+b'\xfe')))
    start = s.start+len(HEADER)+4
    stop = s.end-uint(spec,spec.rindex(b'|\x02')+2)
    return wrap(spec[start:s.first],frame(4,b''.join(objects)+b'\xde')+frame(8,b''.join(links)),
                spec[s.last:stop],s.words)


class ShortIdentifierTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.regions = read_regions((NATIVE/'K5_9.CATPart').read_bytes())
        cls.spec = cls.regions[16].payload
        cls.packed = shorten(cls.spec)
        cls.a,cls.b = parse(cls.spec),parse(cls.packed)

    def nodes(self,data,stream):
        return {r.serial:decode(data,r.offset,r.end,stream.words) for r in stream.rows}

    def test_same_graph_in_both_forms(self):
        self.assertLess(len(self.packed),len(self.spec)-300)
        self.assertNotIn(integer(4144),self.packed)
        a,b = self.nodes(self.spec,self.a),self.nodes(self.packed,self.b)
        self.assertEqual(sum(n is not None for n in a.values()),64)
        for i,n in a.items():
            if n is None:
                self.assertIsNone(b[i])
                continue
            m = b[i]
            self.assertEqual((n.kind,n.role,n.ident,n.alias,n.refs,n.value,n.xy),
                             (m.kind,m.role,m.ident,m.alias,m.refs,m.value,m.xy))
            self.assertLessEqual(n.short,m.short)
            self.assertEqual(m.short,set(m.refs))
        rows = list(resolve([n for n in b.values() if n],0))
        self.assertEqual([list(r['dimensions'].values())[0]['value'] for r in rows],[16,10])

    def test_history_and_modes(self):
        graph = self.regions[23].payload
        def steps(data):
            return [(s.operation,s.prior,s.result,s.sketch,s.markers) for s in confirmed(data,graph)]
        self.assertEqual(steps(self.spec),steps(self.packed))
        self.assertEqual([s[0] for s in steps(self.packed)],[25,60])
        self.assertEqual(modes(self.spec),modes(self.packed))

    def test_short_paths_remain_read_only(self):
        # A graph scan needs only its signature and the bounded spec fragment.
        original = b'V5_CFV2'+self.spec
        edited = change(original,'Pad_Block','length',16,19)
        self.assertEqual(features(edited)[0]['dimensions']['length']['value'],19)
        for headers,operands in ((True,False),(False,True),(True,True)):
            with self.subTest(headers=headers,operands=operands):
                data = b'V5_CFV2'+shorten(self.spec,headers=headers,operands=operands)
                self.assertEqual(features(data)[0]['dimensions']['length']['value'],16)
                with self.assertRaises(ValueError):
                    change(data,'Pad_Block','length',16,19)

    def test_crossed_short_result(self):
        pad = self.b.rows[24]
        self.assertEqual(attribute(self.packed,pad,self.b.words,'ResultOUT')[0],
                         solid_id(self.packed,self.b.rows[25],self.b.words))
        token = ref(self.b.words,'ResultOUT')
        old = token+compact(4145)
        at = self.packed.index(old,pad.offset,pad.end)
        damaged = self.packed[:at]+token+compact(4179)+self.packed[at+len(old):]
        with self.assertRaises(ValueError):
            confirmed(damaged,self.regions[23].payload)

    def test_operand_without_object(self):
        # The limit type has no identifier. Its operand holds 1 and stays marked as short.
        nodes = self.nodes(self.spec,self.a)
        self.assertEqual((nodes[27].refs['Type'],nodes[28]),(1,None))
        self.assertIn('Type',nodes[27].short)
        self.assertNotIn('Length',nodes[27].short)

    def test_header_must_close(self):
        words = self.a.words
        def head(flag,count,ident,group=integer(1797670001),stamp=b'\x80\x01\x02\x03\x04\x05'):
            return (bytes((0,flag))+ref(words,'Pad')*2+b'\xea'+(25).to_bytes(4,'little')+stamp+count+
                    ident+group*2+b'\x03\x81')
        for flag,count in ((0,b''),(4,b''),(8,b'\x85'),(12,b'\xd0'),(12,integer(0xffffffff))):
            for value in (7,79,80,1364,5119,5120,27029):
                h = head(flag,count,compact(value))
                self.assertEqual(header_id(h,words),value)
                for bad in (h+b'\0',h[:-1],head(flag,count+b'\x81',compact(value))):
                    with self.assertRaises((ValueError,IndexError)):
                        header_id(bad,words)

    def test_timestamp_is_no_identifier(self):
        # A stamp byte 80 at this distance once read as the tag of a long identifier.
        row = self.b.rows[14]
        end = row.offset+7+uint(self.packed,row.offset+9)
        self.assertEqual(self.packed[end-12],0x80)
        data = bytearray(self.packed)
        data[end-17] = 0x80
        self.assertEqual(solid_id(bytes(data),row,self.b.words),4135)

    def test_bad_header_has_no_long_id_fallback(self):
        for data,stream in ((self.spec,self.a),(self.packed,self.b)):
            row = stream.rows[24]
            end = row.offset+7+uint(data,row.offset+9)
            for at in (row.offset,row.offset+6,row.offset+7,row.offset+13,row.offset+14,end-2,end-1):
                with self.subTest(size=len(data),offset=at):
                    bad = data[:at]+b'\x7f'+data[at+1:]
                    self.assertIsNone(decode(bad,row.offset,row.end,stream.words))
                    with self.assertRaises(ValueError):
                        solid_id(bad,row,stream.words)

    def test_anonymous_operand_must_match_serial_and_marker(self):
        data = build(Block(140,80,16))
        (_,stop,words), = tables(data)
        rows,_ = section(data,0,stop,words)
        pad = rows[24]
        # 16 names the XY plane. 79 is absent. Neither can replace marker 1.
        token = ref(words,'ThickThin2')
        at = data.index(token+b'\x82\xe8\xd4',pad.offset,pad.end)+len(token)
        for value in (16,79):
            bad = data[:at]+compact(value)+data[at+1:]
            with self.assertRaises(ValueError):
                read_block(bad[rows[14].offset:rows[-1].end]+bad[stop:])
            with self.assertRaises(ValueError):
                inspect(bad)
        # Keep the marker, redirect its serial link to a named length.
        at = data.index(token+compact(50),pad.link,pad.link_end)+len(token)
        with self.assertRaisesRegex(ValueError,'anonymous target'):
            inspect(data[:at]+compact(49)+data[at+1:])
        # A registered ID of the wrong kind is also invalid for the named length.
        token = ref(words,'ThickThin1')
        at = data.index(token+integer(72),pad.offset,pad.end)+len(token)
        with self.assertRaisesRegex(ValueError,'ThickThin1'):
            inspect(data[:at]+integer(16)+data[at+5:])

    def test_truncated_and_reserved_list_entries(self):
        words = self.a.words
        prefix = ref(words,'ProfileList')+b'\x82\x81'
        pair = compact(15)+compact(1364)
        for bad in (prefix[:-1],prefix+pair[:-1],prefix+compact(0)+compact(1364),
                    prefix+compact(15)+integer(0xffffffff)):
            with self.assertRaises(ValueError):
                indexed(bad,words,'ProfileList')
        for bad in (b'',b'\xd6',b'\x80\x01\x02\x03'):
            with self.assertRaises(ValueError):
                compact_at(bad,0)

    def test_lists_do_not_imitate_fields(self):
        words = self.b.words
        profile = self.b.rows[32]
        items,tail = indexed(profile.data,words,'ProfileList')
        self.assertEqual((items,tail),([(15,4135)],b''))
        # A native profile row with these values once passed as three scalar fields.
        class Row:
            data = ref(words,'ProfileList')+pairs([(90,0)])[:2]+compact(90)+compact(185)
        with self.assertRaises(ValueError):
            serial_fields(Row,words)
        with self.assertRaises(ValueError):
            indexed(ref(words,'ProfileList')+b'\x82\x81'+compact(15)+compact(0),words,'ProfileList')


if __name__=='__main__':
    main()
