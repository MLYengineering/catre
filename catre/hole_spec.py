"""Experimental fixed R21 Pad + blind, tapped, counterbored or through Hole."""
from dataclasses import replace
from struct import pack

from .construct import byte, frame, integer as I, scalar, specification, u32, vocabulary
from .foundation import compact as C, prefix, stamp, PREFIX
from .graph import decode
from .hole_fields import ROWS, WORDS, programs
from .links import references
from .scope import need
from .spec_stream import assemble, dictionary, parse, ref

X = bytes.fromhex


def literal(i, kind, oid, group, W, bore):
    catalog = X('803651544b')
    if kind == 'HoleLimitType':
        return b'\x81'+catalog*2, X('819281')+W(kind)+X('818149')
    if kind == 'String':
        return X('818181'), X('829381')+W(kind)+X('378149')
    if kind == 'SweepLimitType':
        return I(oid(i))+I(group)+catalog, X('819282')+W(kind)+X('838149')
    # The detached default and the active depth live in different records.
    values = {62: bore.depth, 63: 120, 68: bore.depth, 69: 120,
              72: bore.diameter, 73: 10, 74: 11}
    number = b'\xe7' if i == 75 else scalar(values[i])
    tail = C(1 if i in (74, 75) else 3)+X('9682')+W(kind)+number+X('8149')
    return I(oid(i))+I(group)+b'\x81', tail


def make_spec(part, *, identity, through=False):
    from .counterbore import Counterbore, counter_programs
    from .thread65 import Tapped, TABLE_WORDS, defaults, thread_programs, thread_literal
    block, bore = part
    tapped = isinstance(bore, Tapped)
    stepped = isinstance(bore, Counterbore)
    need(not (through and (stepped or tapped)), 'blind counterbore only')
    words = tuple(dict.fromkeys(PREFIX+vocabulary(False)+('Sketch_Block','Pad_Block')+WORDS))
    if stepped:
        words += ('HoleCounterBoredType', 'NewDepth')
    alias = 'Bore_Counterbored' if stepped else 'Bore_Through' if through else 'Bore_Blind'
    if tapped:
        words = tuple(dict.fromkeys(words+TABLE_WORDS))
        alias = 'Bore_Metric'
    if through or stepped or tapped:
        words = tuple(alias if w=="Bore_Blind" else w for w in words)
    base, root = identity({w: 52+i for i,w in enumerate(words)})
    base = replace(base, stamp=base.stamp-100)

    def W(name):
        return ref(words, alias if name=="Bore_Blind" else name)

    def oid(i):
        if i == 9:
            return root.plane_base
        return base.ident+{26: 49, 64: 100, 65: 101}.get(i, i)

    root = replace(root, feature_count=2, result=oid(65))
    objects = list(prefix(base,root).values())
    objects.extend(specification(block, base, 'Sketch_Block', 'Pad_Block',
                                 base.stamp-13, base.group).values())
    links = references(base,root,[(15,base.ident+39),(25,base.ident+48),(64,oid(64))])
    packets = {k:v[:-1] for k,v in bore.packets().items()}
    if through:
        from .through63 import through_programs,active_literal
        rows,fields,edges = through_programs(W,oid,packets)
    elif tapped:
        objects[3],links[3] = defaults(base,root,W)
        rows,fields,edges = thread_programs(W,oid,packets)
    elif stepped:
        rows,fields,edges = counter_programs(W,oid,packets)
    else:
        rows = ROWS
        fields,edges = programs(W,oid,packets)
    classes = ['HoleLimit','HoleLimitType','ANGLE','Hole','SimpleLimit','SweepLimitType','String','HoleCounterBoredType']
    if tapped:
        classes[-1:] = ['DesignTable','Integer','DTTextSheet']
    known = {'Boolean':25,'PRTSketch':10,'SolveManager':11,'SketchSupport':12,'2DAxis_Origin':13,
             '2DAxis_HDirection':14,'2DAxis_VDirection':15,'2DLine':16,'Solid':18,
             'LENGTH':21,'2DPoint':26,'MFparameter':28}
    known.update({name:29+n for n,name in enumerate(classes)})
    for i,(kind,role,flags,ordinal,owner,storage) in rows.items():
        cls = C(known[kind])
        tick = base.stamp+80+2*(i-53)
        h = bytes((0, flags))+W(kind)+W(role)+b'\xea'+u32(i)+stamp(tick)
        if flags:
            ids = (C(ordinal) if ordinal is not None else b'')+I(oid(i))+I(base.group)*2
            tail = stamp(tick+1)
        elif tapped and i in (73,74,75,76,93,94):
            ids,tail = thread_literal(i,oid,base.group,W,bore)
        elif stepped and i==67:
            ids,tail = I(oid(i))+I(base.group)+X('803651544b'),X('819282')+W(kind)+X('828149')
        elif stepped and i in (78,79):
            value = bore.head_diameter if i==78 else bore.head_depth
            ids,tail = I(oid(i))+I(base.group)+b'\x81',X('849682')+W(kind)+scalar(value)+X('8149')
        elif through and i in (67,68):
            ids,tail = active_literal(i,oid,base.group,W,block.height)
        else:
            dims = replace(bore,depth=block.height) if through and i==62 else bore
            ids,tail = literal(i,kind,oid,base.group,W,dims)
        h += ids+b'\x03'+cls
        data = b'\xfe'.join(fields.get(i,()))+b'\xfe'*(2 if flags or (tapped and i in (76,93)) else 1)
        objects.append(frame(5,byte(0 if flags else 2)+frame(6,h)+frame(7,data)+tail))
        parents = [n for n in (owner,storage) if n is not None]
        head = bytes(((4,20,84)[len(parents)],1))+cls+b''.join(map(C,parents))
        links.append(frame(9,head+frame(10,b''.join(edges.get(i,()))+b'\xfe')))
    need(len(objects)==len(links)==(95 if tapped else 98 if stepped else 87 if through else 89),'Hole layout')
    payload = assemble(frame(4,b''.join(objects)+b'\xde')+frame(8,b''.join(links))+dictionary(words))
    # Internal sketches are hidden like the native control.
    stream = parse(payload)
    start = stream.last+6
    attrs = list(stream.attrs)
    for i in (53,80 if stepped else 77):
        attrs[i-1] = C(1)+ref(stream.words,'VPGlobal')+X('8eea84c4ff00')
    return payload[:start]+b''.join(attrs)+payload[start+sum(map(len,stream.attrs)):]


def modes(data):
    s = parse(data)

    def ident(i):
        if i < 0:
            return -1
        e = s.rows[i-1]
        return decode(data,e.offset,e.end,s.words).ident

    def vec(a):
        return pack('<I%di'%len(a),len(a),*a)

    serials = [9,11,13,-1,-1,15,-1,26,-1,25,-1,65,-1,64,-1]
    groups = [[2,2,0,64],[2,3],[-1,65],[-1,-1],[-1,-1],list(map(ident,[2,3]+serials)),
              serials,[-1]*5+[3,3,-1,-1]*2+[3,3]]
    lines = [21,22,23,24]
    sketches = [[15],[ident(17)],[17],[4],[1,2,3,4],list(map(ident,lines)),lines]
    return b''.join(map(vec,groups))+u32(len(sketches))+b''.join(map(vec,sketches))
