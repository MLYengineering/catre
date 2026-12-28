"""Fixed-width height fields of a validated K19. No public patch API."""
from struct import pack, unpack_from

from .cgm_check import objects, counted, decode_targets, face_cycles, payload
from .scope import allocations, need, read_graph


def geometry_slots(cgm,history):
    """Return payload-relative offsets and typed rules, independent of dimension values."""
    scopes,cells,_ = read_graph(history)
    book = objects(cgm)
    ends = {r.tag:r.end for r in allocations(cgm)}
    slots = {}

    def add(tag,kind,position,rule):
        data = payload(book,tag,kind)
        width = 4 if rule=='bounds' else 8
        pos = len(data)+position if position<0 else position
        need(0<=pos<=len(data)-width,'field outside allocation')
        address = ends[tag]-len(data)+pos
        need(address not in slots,'duplicate height field')
        slots[address] = (tag,kind,rule)

    def loops(i):
        tag = int.from_bytes(cells[i].details[-5:-1],'little')
        return face_cycles(book,tag)

    def face(i):
        only, = loops(i)
        return only

    def vertical(edge,curves,bore):
        # Shared vertical edges carry two type-6 endpoint records. Their
        # type-36 map can reference one or two distinct trim lines.
        (_,_,low,high),_ = decode_targets(edge,payload(book,edge,94),4)
        mapping = None
        for point,rule in [(low,'negative_half' if bore else None),(high,'half' if bore else 'height')]:
            (target,line),tail = counted(point,payload(book,point,6))
            need(line in curves and len(tail)==24 and (mapping is None or mapping==target),
                 'vertical incidence')
            mapping = target
            if rule:
                for pos in (-24,-12):
                    add(point,6,pos,rule)
        refs,tail = counted(mapping,payload(book,mapping,36))
        need(set(refs)==curves,'vertical map')
        if bore:
            need(len(tail)==(17 if len(refs)==1 else 51),'seam map size')
            pos = -16 if len(refs)==1 else -24
            add(mapping,36,pos,'negative_half')
            add(mapping,36,pos+8,'half')
        else:
            add(mapping,36,-8,'height')

    # Stock side charts. The top loop distinguishes upper trim lines
    # from lower ones even when dimensions coincide.
    top,border = face(48)
    add(top,39,16,'height')
    rim = {edge for edge,*_ in border}
    seams = {}
    for i in (50,51,52,53):
        plane,cycle = face(i)
        add(plane,39,-8,'height')
        for edge,_,_,curve,_ in cycle:
            (target,),line = decode_targets(curve,payload(book,curve,24),1)
            need(target==plane and len(line)==26,'side chart')
            mode = unpack_from('<H',line)[0]
            if mode==1:
                seams.setdefault(edge,set()).add(curve)
                add(curve,24,-8,'height')
            elif edge in rim:
                need(mode==2,'upper trim')
                add(curve,24,-24,'height')
    need(len(seams)==4,'side edge count')
    for edge,curves in seams.items():
        vertical(edge,curves,False)
    for i in (54,85,141):
        add(scopes[i].body,91,-6,'bounds')

    # The through cylinder uses a centered axial chart. Its top and
    # bottom offsets move in opposite directions. The Pocket stays fixed.
    mantle,first = face(139)
    other,second = face(140)
    need(mantle==other,'through support')
    for pos,rule in [(16,'half'),(65,'negative_half'),(73,'half')]:
        add(mantle,40,pos,rule)
    seams = {}
    # H-141. A swapped entry and exit preserves the set of heights and the
    # reconstructed volume. Bind each trim to the cap sharing its edge.
    bottom,_ = face(49)
    caps = {}
    for cell,plane,rule in ((142,top,'half'),(143,bottom,'negative_half')):
        for surface,cycle in loops(cell):
            need(surface==plane,'through cap support')
            for edge,_,_,chart,_ in cycle:
                need(edge not in caps,'reused cap edge')
                caps[edge] = (plane,chart,rule)
    rim = {}
    for edge,_,_,curve,_ in first+second:
        (target,),line = decode_targets(curve,payload(book,curve,24),1)
        need(target==mantle and len(line)==26,'cylinder trim')
        mode = unpack_from('<H',line)[0]
        if mode==1:
            seams.setdefault(edge,set()).add(curve)
        elif mode==2:
            need(edge in caps,'missing cap edge')
            plane,chart,rule = caps.pop(edge)
            (support,),_ = decode_targets(chart,payload(book,chart,25),1)
            need(support==plane and rim.setdefault(curve,rule)==rule,'crossed cap edge')
        else:
            raise ValueError('unsupported through trim')
    need(len(seams)==len(rim)==2,'through edge count')
    for edge,curves in seams.items():
        for curve in curves:
            add(curve,24,-16,'negative_half')
            add(curve,24,-8,'half')
        vertical(edge,curves,True)
    need(set(rim.values())=={'half','negative_half'},'through cap coverage')
    for curve,rule in rim.items():
        z = unpack_from('<d',book[curve][1],len(book[curve][1])-24)[0]
        need(z>0 if rule=='half' else z<0,'crossed through heights')
        add(curve,24,-24,rule)
    need(len(slots)==55,'height coverage')
    return slots


def encode(rule,h):
    if rule=='bounds':
        return pack('<f',h+.1)
    return pack('<d',{'height':h,'half':h/2,'negative_half':-h/2}[rule])
