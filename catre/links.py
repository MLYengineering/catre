"""Experimental R21 reference section, one centered XY rectangle and one Pad."""
from .construct import frame, byte, integer
from .foundation import compact as ref

# Common opaque descriptor for the corner constraints in the development examples.
CORNER_TYPE = bytes.fromhex(
    'e52e000000110309dc64110000011e35dc47a100000001070000000500092200000000'
    '0c0000000000000000000004a947dc3585')


def vector(*serials):
    return ref(len(serials))+b'\x81'+b''.join(ref(i)+b'\x81' for i in serials)


def indexed(items):
    return ref(len(items))+b'\x81'+b''.join(ref(i)+integer(uid) for i,uid in items)


def references(ctx, root, members=None):
    """Emit 52 framed rows. Optional full body membership for comparison only."""
    if members is None:
        members = [(15, ctx.ident+39), (25, ctx.ident+48)]
    last = members[root.feature_count][0]
    planes = [(9+2*i,root.plane_base+2*i) for i in range(3)]
    result = []
    W = ctx.ref
    def add(kind, parents=(), attrs=()):
        code = (4,20,84)[len(parents)]
        header = bytes((code,1))+ref(kind)+b''.join(map(ref,parents))
        if not result:
            header = b'\x01'+W('CATCatalogManager')
        data = b''.join(W(k)+(ref(v) if isinstance(v,int) else v) for k,v in attrs)
        result.append(frame(9, header+frame(10,data+b'\xfe')))
    add(0)
    add(1,(),[('_PartProperties',5),
              ('_FtrList',indexed(planes+[(3,root.result+1),(5,root.result+2)])),
              ('_DefaultValuesObject',4),('_ReferencePlanes',vector(9,11,13)),
              ('CurrentFeature',last),('MainTool',3)])
    add(2,(2,2),[('_FtrList',indexed(members)),('ResultOUT',b'\xfd'+ref(last)+W('ResultOUT'))])
    add(3)
    add(4,(2,),[('_FtrList',vector(6,8,7)),('WetArea',7),
                ('ResultIN',b'\xfd'+ref(3)+W('ResultOUT')),('Volume',6),('Mass',8)])
    for kind in (5,6,7):
        add(kind,(5,))
    for i in range(3):
        add(8,(2,),[('TypeObject',10+2*i)])
        add(9,(9+2*i,))
    add(10,(3,2),[('_FtrList',vector(16,17,*range(21,25),*range(37,49))),
                   ('SolveManager',16),('bloc_children',vector(37,44,*range(38,44))),
                   ('AbsoluteAxis',17),('Geometries',b'\xfd'+ref(16)+W('OutputGeoms'))])
    add(11,(15,15),[('Constraints',indexed([(45+i,ctx.ident+30+i) for i in range(4)])),
                     ('OutputGeoms',indexed([(18+i,ctx.ident+36+i) for i in range(3)])),
                     ('AbsoluteAxis',17)])
    add(12,(15,15),[('_FtrList',vector(18,19,20)),('GenerElts',9)])
    for kind in (13,14,15):
        add(kind,(17,17),[('PlanarSupport',17)])
    for i in range(4):
        add(16,(15,15),[('StartPoint',37+2*i),('EndPoint',38+2*i)])
    add(17,(3,2),[('Direction',34),('_FtrList',vector(26,34,27,30,35,33,49,50,51,52)),
                  ('EndLimit',27),('ResultOUT',26),('Profile',33),('StartLimit',30),
                  ('SymRel',35),('ThickThin1',49),('ThickThin2',50)])
    add(18,(25,))
    for n in (27,30):
        add(19,(25,2),[('_FtrList',vector(n+1,n+2)),('Length',n+2),('Type',n+1)])
        add(20,(n,))
        add(21,(n,))
    add(22,(25,2),[('ProfileList',indexed([(15,ctx.ident+39)]))])
    add(23,(25,2),[('Direction',33)])
    def parameter(i):
        return b'\x82\x81\x05'+ref(i)+b'\x81'
    add(24,(25,),[('paramin',parameter(29)),('active',36),('Components',vector(36)),
                  ('paramout',parameter(32))])
    add(25,(35,))
    for _ in range(8):
        add(26,(15,15))
    for a,b in ((37,44),(38,39),(40,41),(42,43)):
        add(27,(15,2),[('ftype',CORNER_TYPE),('elts',vector(a,b)),('blocs',vector(a,b)),('father',15)])
    for _ in range(2):
        add(21,(25,))
    for n in (29,32):
        add(28,(25,2),[('MAvalue',n)])
    return result
