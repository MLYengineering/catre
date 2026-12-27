"""H-132. Derive inactive R21 history from the two-sketch Pad/Pocket control."""
from struct import pack

from .scope import count, need, read_graph
from .spec_stream import parse


def _drop(order, serial):
    """Fill the removed slot with the last record. Keep all record IDs."""
    order[order.index(serial)] = order[-1]
    order.pop()


def build(history: bytes, spec: bytes) -> bytes:
    """Return CATMFBRP only. The CGM builder must preserve the surviving tags.

    Accept either the full history or a Pocket already switched off, whose
    result then refers directly to the Pad result. Keep both sketches.
    """
    scopes, cells, end = read_graph(history)
    rows = parse(spec).rows
    kinds = {r.serial: r.kind for r in rows}
    by_feature = {s.feature: s for s in scopes.values()}
    need(len(scopes) == len(by_feature) and len(history)-end == 43, 'history layout')
    operations = [r for r in rows if r.kind in ('Pad', 'Pocket', 'Solid')]
    need([r.kind for r in operations] == ['Pad', 'Solid', 'Pocket', 'Solid'], 'operation sequence')
    pad, block, pocket, result = (by_feature.get(r.serial) for r in operations)
    sketches = [by_feature.get(r.serial) for r in rows if r.kind == 'PRTSketch']
    need(pad and block and result and len(sketches) == 2 and all(sketches)
         and [len(s.nodes) for s in sketches] == [4, 2], 'missing operation or sketch')
    # K5.13 writes the last allocated cell here. The twin writes its result scope.
    root = count(history, 3)
    if kinds.get(3) == 'MechanicalTool':
        need(root in cells and root == max(cells) and cells[root].owner == result.serial,
             'generated result cell')
    else:
        need(kinds.get(3) == 'HybridBody' and root == result.serial, 'native result scope')
    need(result.flag == 1 and pad.inputs == (sketches[0].serial,)
         and block.inputs == (pad.serial,) and block.nodes == pad.nodes, 'Pad ancestry')
    if pocket:
        need(pocket.inputs == (block.serial, sketches[1].serial)
             and result.inputs == (pocket.serial, block.serial), 'Pocket ancestry')
    else:
        need(result.inputs == (block.serial,) and result.nodes == block.nodes, 'inactive Pocket')

    scope_order, cell_order = list(scopes), list(cells)
    for s in (result, pocket, block, pad):
        if s is not None:
            need(len(set(s.nodes)) == len(s.nodes), 'duplicate history node')
            _drop(scope_order, s.serial)
            for key in s.nodes:
                if cells[key].owner == s.serial:
                    _drop(cell_order, key)

    expected = ['GSMPlane']*3 + ['SketchSupport', '2DAxis_Origin', '2DAxis_HDirection',
                                '2DAxis_VDirection', 'PRTSketch']*2
    kept = [scopes[k] for k in scope_order]
    need(all(s.feature in kinds and not s.inputs and s.flag == (kinds[s.feature] == 'GSMPlane')
             for s in kept) and sorted(kinds[s.feature] for s in kept) == sorted(expected),
         'unexpected retained scope')
    need(sorted(k for s in kept for k in s.nodes) == sorted(cell_order)
         and all(not cells[k].parents for k in cell_order), 'unexpected retained cell')

    def table(order, records):
        out = bytearray(pack('<I', len(order)))
        for key in order:
            pos = records[key].offset
            out += history[pos:pos+10+count(history, pos+6)]
        return bytes(out)

    # The all-off root is zero. Keep the final groups unchanged.
    return (history[:3] + pack('<I', 0) + table(scope_order, scopes)
            + table(cell_order, cells) + history[end:])
