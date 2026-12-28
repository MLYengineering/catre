"""H-134. Read-only dimension limits on the R21 plate used by H-133."""
from collections import Counter
from struct import pack

from catre.foundation import compact
from catre.scope import need
from catre.spec_stream import ref
from catre.synchro import parts
from tools.saved122 import items

KINDS = {'PrismLimitType', 'LENGTH', 'Boolean', 'AREA', 'MASS',
         'CstAttr_Dimension', 'CstAttr_DimensionAxis'}


def _suffix(spec, row):
    _, low, high = parts(spec, row)
    return spec[low:high], spec[high:row.end]


def predict(spec, rows, words):
    """Predict the marker without examining any of the nineteen parameter ends."""
    root, = (r for r in rows.values() if r.kind == 'MechanicalPart')
    volume, = (r for r in rows.values() if r.kind == 'VOLUME')
    _, stamp = _suffix(spec, root)
    _, control = _suffix(spec, volume)
    need(control == b'\x82\x96\x81'+ref(words, 'VOLUME')+b'\xe8\xfe\xf6'+bytes(16),
         'volume control')
    if len(stamp) == 6 and stamp[0] == 0x80:
        return 0x49
    need(len(stamp) == 18 and stamp[:2] == b'\xfe\xf6' and any(stamp[2:]), 'root suffix')
    return 0x92


def packet(spec, row, words):
    """Split an ordinary parameter at the end of its bounded 7C07 frame.

    Keep the three tags, embedded class, stored value and trailer distinct.
    The second trailer byte is opaque. Never resolve it as a dictionary word.
    """
    attrs, tail = _suffix(spec, row)
    need(spec[row.offset+6] == 2 and not row.data and attrs == b'\xfe'
         and row.kind in KINDS, 'parameter frame')
    key = ref(words, row.kind)
    value = 3+len(key)
    need(len(tail) >= value+3 and tail[3:value] == key and tail[-2] == 0x81,
         'parameter class or trailer')
    return tail[:3], tail[value:-2], tail[-1]


def dimension(tags, value):
    """Only the implicit dimension form is supported for this plate."""
    return tags == b'\x81\x92\x81' and value == b'\x81'


def _owned(snap, limit, types, role, start, mm):
    e = snap.e
    fields = e.fields(limit)
    kind, length = fields['Type'], fields['Length']
    node = e.node(limit, 'Limit')
    need(fields == snap.state.links[limit] and fields['_FtrList'] == [kind, length]
         and kind in types and e.owners[kind] == e.owners[length] == limit
         and snap.ids[kind] == 0 and 'Type' in node.short and node.refs['Type'] == 1
         and e.rows[length].kind == 'LENGTH' and e.rows[length].role == role, 'limit ownership')
    types.remove(kind)

    # Both serial readers discard the member IDs. Require both zero slots
    # explicitly, preserving the field order of this particular save.
    t, size = compact(kind), compact(length)
    packets = {'Type': t, 'Length': size, '_FtrList': b'\x83\x81'+t+b'\x81'+size+b'\x81'}
    need(fields.keys() == packets.keys() and e.rows[limit].data ==
         b''.join(ref(e.w, name)+packets[name] for name in fields), 'limit roster')
    # The 7C07 attribute frame repeats the count and names the active inputs.
    expected = {'_FtrList': bytes.fromhex('83e8e01a37'), 'Type': bytes.fromhex('82e8d41737'),
                'Init': bytes.fromhex('81e9d4170437'), 'NewType': bytes.fromhex('81e9d41c0437'),
                'NewLength': bytes.fromhex('81e9d40704')+ref(e.w, 'LENGTH')}
    values = items(e.s, e.rows[limit], e.w)
    need(Counter((k, v) for k, v in values if k in expected) == Counter(expected.items()),
         'limit attributes')
    if start:
        need(snap.ids[length] == 0 and 'Length' in node.short and node.refs['Length'] == 1
             and packet(e.s, e.rows[length], e.w)[1] == b'\xe8', 'nonzero start')
    else:
        need(e.length(limit, 'Length', role)['mm'] == mm, 'end amount')


def plate(snap, radius, *, reference=False):
    """Require the four owned limits and independent witnesses in the same document."""
    e = snap.e
    body = e.rows[3].kind
    need(body in ('MechanicalTool', 'HybridBody'), 'plate body')
    expected_marker = predict(e.s, e.rows, e.w)
    need(expected_marker == 0x49 or (reference and radius == 18 and body == 'MechanicalTool'),
         'long root outside saved reference')
    anchors = Counter()
    types = set()
    for i, row in e.rows.items():
        if row.kind not in KINDS:
            continue
        tags, value, marker = packet(e.s, row, e.w)
        need(marker == expected_marker, 'parameter trailer disagrees with root')
        if row.kind == 'PrismLimitType':
            need(row.role == row.kind and dimension(tags, value), 'unsupported limit')
            types.add(i)
        else:
            anchors[row.kind, row.role, tags, value] += 1

    # These are the other fifteen typed parameters on the measured plate.
    # Check their contents as well as the shared trailer. A changed set of
    # four limit trailers alone must not qualify as a saved reference.
    def scalar(mm):
        return b'\xe6'+pack('<d', mm)

    expected = Counter({
        ('LENGTH', 'Length', b'\x84\x96\x82', scalar(16)): 1,
        ('LENGTH', 'Depth', b'\x84\x96\x82', scalar(10)): 1,
        ('LENGTH', 'Radius', b'\x84\x96\x82', scalar(radius)): 1,
        ('LENGTH', 'Length', b'\x84\x96\x81', b'\xe8'): 1,
        ('LENGTH', 'Depth', b'\x84\x96\x81', b'\xe8'): 1,
        ('LENGTH', 'ThickThin1', b'\x84\x96\x82', b'\xe7'): 2,
        ('LENGTH', 'ThickThin2', b'\x84\x96\x81', b'\xe8'): 2,
        ('Boolean', 'Activity', b'\x81\x92\x82', b'\x82'): 2,
        ('AREA', 'WetArea', b'\x82\x96\x81', b'\xe8'): 1,
        ('MASS', 'Mass', b'\x82\x96\x81', b'\xe8'): 1,
        ('CstAttr_Dimension', 'CstAttr_Dimension', b'\x81\x92\x82',
         b'\x83' if body == 'HybridBody' else b'\x82'): 1,
        ('CstAttr_DimensionAxis', 'CstAttr_DimensionAxis', b'\x81\x92\x81', b'\x81'): 1,
    })
    need(anchors == expected and len(types) == 4, 'plate parameter layout')

    for step, role, mm in zip(e.chain, ('Length', 'Depth'), (16, 10), strict=True):
        for label in ('StartLimit', 'EndLimit'):
            limit = e.link(step.operation, label, 'Limit')
            _owned(snap, limit, types, role, label == 'StartLimit', mm)
    return expected_marker
