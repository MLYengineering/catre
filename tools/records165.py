"""H-165. Locate flags and populated references from bounded OSMX records.

Read the nested frames and work back from a typed field and its trailer.
Shares the frame, dictionary and compact number primitives with the
ordinary field reader. Positions refer to the owning logical stream.
"""
from dataclasses import dataclass

from catre.graph import compact_at, word
from catre.sections import end_of


@dataclass(frozen=True)
class Reference:
    name: str
    operand: int
    marker: int
    offset: int
    type: int


def _header(data, row):
    if row.end > len(data) or end_of(data, row.offset, row.end, 5) != row.end:
        raise ValueError('object extent')
    tag = row.offset + 6
    if tag >= row.end or data[tag] == 3:
        raise ValueError('no ordinary header')
    first = tag + 1
    stop = end_of(data, first, row.end, 6)
    payload = first + 6
    if payload + 2 > stop:
        raise ValueError('short header')
    return payload, stop


def flag(data, row):
    """The state byte follows the first byte inside the header frame."""
    start, _ = _header(data, row)
    return start + 1


def _prefix(body, state, words):
    # The operand ends at E8. FE inside a number is not a separator.
    bad_key = found = False
    for width in (5, 2, 1):
        operand = state - width
        if operand <= 0 or not 0x80 <= body[operand] <= 0xe4:
            continue
        value, end = compact_at(body, operand)
        if end != state:
            continue
        for size in (5, 1):
            start = operand - size
            if start < 0 or (start and body[start-1] != 0xfe):
                continue
            if size == 5 and body[start] != 0x32:
                continue
            if size == 1 and not 0x34 <= body[start] <= 0xfd:
                continue
            # An earlier FE 32 may be the previous field and its payload,
            # even when the immediately preceding key is valid.
            try:
                key, _ = word(body, start, words)
            except ValueError:
                bad_key = True
                continue
            found = True
            yield key, value
    if bad_key and not found:
        raise ValueError('unknown reference key')


def references(data, row, words):
    """Populated 7C07 references, including relation arguments of type 0B."""
    _, head_end = _header(data, row)
    stop = end_of(data, head_end, row.end, 7)
    base = head_end + 6
    body = data[base:stop]
    result = []
    pos = 0
    while (state := body.find(b'\xe8', pos)) != -1:
        pos = state + 1
        if state + 3 > len(body) or body[pos] < 0xc0 or body[pos+1] not in (0x17, 0x1a, 0x0b):
            continue
        options = list(_prefix(body, state, words))
        if not options:
            continue
        if len(options) != 1:
            raise ValueError('ambiguous reference prefix')
        name, value = options[0]
        trailer = pos + 2
        if trailer >= len(body) or (body[trailer] == 0x32 and trailer + 5 > len(body)):
            raise ValueError('missing reference class')
        if body[trailer] != 0x32 and not 0x34 <= body[trailer] <= 0xfd:
            raise ValueError('reference class')
        _, end = word(body, trailer, words)
        if end >= len(body) or body[end] != 0xfe:
            raise ValueError('reference trailer')
        result.append(Reference(name, value, body[pos], base + pos, body[pos+1]))
        pos = end + 1
    return tuple(result)
