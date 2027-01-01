"""Framed OSMX object records. No lookup by last-seen identifier."""
from collections import Counter
import math
import re
from struct import error as StructError, unpack_from

from . import synchro
from ._graph_model import Graph, Node, Reference, Scalar
from ._link_graph import recover
from ._older_records import SHORT_REAL
from .graph import compact_at, tables, word
from .scope import need
from .sections import section

_ERRORS = (ValueError, IndexError, StructError)
_OBJECTS = re.compile(rb'\x7c\x04....\x7c\x05', re.S)
_REFERENCE_TYPES = (0x17, 0x1a, 0x0b)


def scalar(spec, row, words):
    """Walk forward from the end of 7C07. A double can contain any tag byte."""
    _, _, end = synchro.parts(spec, row)
    body = spec[end:row.end]
    _, pos = compact_at(body, 0)
    need(body[pos:pos+1] == b'\x96', 'real type')
    _, pos = compact_at(body, pos+1)
    magnitude, pos = word(body, pos, words)
    need(magnitude == row.kind and pos < len(body), 'scalar magnitude')
    tag = body[pos]
    need(tag == 0xe6 or tag in SHORT_REAL, 'scalar encoding')
    length = 8 if tag == 0xe6 else 0
    need(pos+1+length <= len(body), 'truncated scalar')
    tail = body[pos+1+length:]
    need(not tail or (len(tail) == 2 and tail[0] == 0x81), 'scalar extent')
    if not length:
        return Scalar(magnitude, SHORT_REAL[tag], None)
    value, = unpack_from('<d', body, pos+1)
    need(math.isfinite(value), 'nonfinite scalar')
    return Scalar(magnitude, value, end+pos+1)


def _identifier(spec, row, words):
    head, body, _ = synchro.parts(spec, row)
    header = spec[head:body-6]
    _, p = word(header, 2, words)
    _, p = word(header, p, words)
    need(header[p] == 0xea, 'serial')
    p += 5
    if header[p] == 0x80:
        p += 6
    elif header[p:p+2] == b'\xfe\xf6':
        p += 18
    else:
        raise ValueError('stamp')
    if header[1] & 8:
        _, p = compact_at(header, p)
    return compact_at(header, p)[0]


def _owner(spec, row, rows):
    head = spec[row.link+6:row.link_end-len(row.data)-7]
    if not head or head[0] not in (0x12, 0x52, 0x14, 0x54, 0x1a, 0x5a, 0x1c, 0x16, 0x56):
        return None
    # 12/52 have no selector before the kind. Starting at byte 2
    # there would read the optional position as the owner.
    try:
        mode = head[0] & 7
        _, pos = compact_at(head, 2 if mode == 4 else 1)
        if mode == 6:
            _, pos = compact_at(head, pos)
        if head[0] & 8:
            sentinel, pos = compact_at(head, pos)
            if sentinel != 0xffffffff:
                return None
        owner, pos = compact_at(head, pos)
        if head[0] & 0x40:
            _, pos = compact_at(head, pos)
        if pos == len(head) and owner in rows and owner != row.serial:
            return owner
    except ValueError:
        pass
    return None


def _resolve(target, rows, active):
    indirect = False
    for _ in range(32):
        if not isinstance(target, tuple):
            if isinstance(target, list):
                members, mode = tuple(target), 'list'
            else:
                members, mode = (target,), 'direct'
            if members and all(i in rows for i in members):
                return members, 'indirect' if indirect else mode
            break
        indirect = True
        owner, field = target
        target = active.get((owner, field))
    return (), 'unresolved'


def decode(spec: bytes, *, audit=None) -> Graph:
    version, _ = compact_at(spec, 4)
    (start, stop, words), = tables(spec)
    need(start == 0 and len(set(words)) == len(words), 'catalogs')
    mark, = _OBJECTS.finditer(spec, 0, stop)
    entries, _ = section(spec, mark.start(), stop, words)
    rows = {r.serial: r for r in entries}
    need(entries and len(rows) == len(entries), 'ambiguous serials')
    state = synchro.State(spec, rows, words, retry_invalid=True)
    links = dict(state.links)
    recovered, opaque, trailers, ids = set(), set(state.opaque), {}, {}
    for i, fields in state.fields.items():
        try:
            ids[i] = _identifier(spec, rows[i], words)
        except _ERRORS:
            pass
        lists = {f.name for f in fields if f.marker & 0x20 and f.type in _REFERENCE_TYPES}
        if not lists:
            continue
        tails = {}
        try:
            result = recover(rows[i], words, fields, rows, trailers=tails)
        except _ERRORS:
            # A count must never become a scalar target on a failed list walk.
            if any(isinstance(links[i].get(name), int) for name in lists):
                links[i] = {}
                opaque.add(i)
            continue
        if i in opaque:
            recovered.add(i)
            opaque.remove(i)
        elif audit is not None and links[i] != result:
            audit['reinterpreted_rows'] += 1
        trailers[i] = tails
        links[i] = result

    if audit is not None:
        audit['old_opaque'] += len(state.opaque)
        audit['new_refusals'] += len(opaque - set(state.opaque))
    active = {(i, f.name): links[i].get(f.name) for i, fields in state.fields.items()
              for f in fields if not f.empty and f.type in _REFERENCE_TYPES}
    frequency = Counter(ids.values())
    nodes, refs = [], []
    budget = len(spec)
    for i, row in rows.items():
        stale = state.stale(i) if i in state.fields else None
        value = None
        if row.kind in ('LENGTH', 'ANGLE'):
            try:
                value = scalar(spec, row, words)
            except _ERRORS:
                if audit is not None:
                    audit['unread_scalar'] += 1
        nodes.append(Node(i, row.kind, row.role, _owner(spec, row, rows), row.offset, row.end,
                          stale, value, i in opaque, i in recovered))
        for f in state.fields.get(i, ()):
            if f.type not in _REFERENCE_TYPES:
                continue
            target = links[i].get(f.name)
            if f.empty and target is None:
                continue
            members, mode = _resolve(target, rows, active)
            if not members and target is None and not f.operand and i not in opaque:
                mode = 'zero_operand'
            elif target == []:
                mode = 'empty_list'
            budget -= len(members)
            need(budget >= 0, 'link expansion limit')
            conflict = False
            if members and f.marker & synchro.SYNCED and not f.empty:
                if mode == 'direct' and not f.marker & 0x20 and f.marker & synchro.INPUT:
                    ident = ids.get(members[0])
                    if (rows[members[0]].kind in ('LENGTH', 'ANGLE') and
                            ident not in (0, 0xffffffff, None) and frequency[ident] == 1):
                        conflict = f.operand != ident
                if mode == 'list' and f.name in trailers.get(i, {}):
                    for serial, stamp in zip(members, trailers[i][f.name], strict=True):
                        if stamp and serial in ids:
                            conflict |= ids[serial] != stamp
                            if audit is not None and i in recovered:
                                audit['recovered_trailers_checked'] += 1
                                audit['recovered_trailers_disagreed'] += ids[serial] != stamp
            if audit is not None and i in recovered:
                audit['recovered_stored_fields' if f.empty else 'recovered_active_fields'] += bool(members)
            refs.append(Reference(i, f.name, members, f.marker, f.type, f.offset, mode,
                                  stored_only=f.empty, conflict=conflict))
    return Graph('OSMX', version, tuple(nodes), tuple(refs))
