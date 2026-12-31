"""Independent fixed-width scalar checks for H-165. All positions are stream-relative."""
from math import isfinite
import re
from struct import pack, unpack_from

from catre.graph import COMPACT, compact_at, header_id, uint, word
from catre.scope import need
from catre.sections import end_of


# Match the entire 06 body, including the class trailer. Some public
# headers carry a short stamp, an edit ordinal or a 46-byte descriptor.
_NUMBER = rb'(?:' + COMPACT + rb')'
_KEY = rb'(?:\x32....|[\x34-\xfd])'
_HEADER = re.compile(
    rb'[\x00\x08](?:[\x00\x04]|(?P<ordinal>[\x08\x0c]))'
    + _KEY + _KEY + rb'\xea....'
    + rb'(?:\xfe\xf6.{16}|' + _NUMBER + rb'.)'
    + rb'(?(ordinal)' + _NUMBER + rb')'
    + rb'(?P<ident>' + _NUMBER + rb')(?P<clock>' + _NUMBER + rb')' + _NUMBER
    + rb'[\x00-\x03](?:\x82' + _KEY + rb')?(?:\xfd|\xe5\x2e\0\0\0.{46})?' + _NUMBER,
    re.S)


def _header(spec, row):
    start = row.offset + 7
    end = end_of(spec, start, row.end, 6)
    match = _HEADER.fullmatch(spec, start + 6, end)
    need(match, 'unrecognized identifier record')
    return match


def identifiers(spec, rows, words):
    """IDs in ordinary records, excluding the catalogue manager and type 3."""
    return {i: compact_at(_header(spec, row)['ident'], 0)[0]
            for i, row in rows.items()
            if row.kind != 'CATCatalogManager' and spec[row.offset+6] != 3}


def _real_tag(spec, row, end, words):
    """Find the tag in a typed suffix, independently of the SDK reader."""
    pos = end_of(spec, end, row.end, 7)
    _, pos = compact_at(spec, pos)
    need(pos < row.end and spec[pos] == 0x96, 'scalar suffix')
    _, pos = compact_at(spec, pos+1)
    kind, pos = word(spec, pos, words)
    need(kind == row.kind and pos < row.end, 'scalar magnitude')
    return pos


def _value_at(spec, row, end, words):
    """Decode the typed suffix forward, so E6 inside a double cannot move the slot."""
    pos = _real_tag(spec, row, end, words)
    need(spec[pos] == 0xe6 and row.end-pos in (9, 11), 'set scalar suffix')
    return pos + 1


def check_scalar(spec, made_spec, row, words, value, reserved):
    """Check ID freshness, one clock tick and requested value. Return the three byte spans."""
    need(len(spec) == len(made_spec) and row.kind in ('LENGTH', 'ANGLE'), 'scalar layout')
    before, after = _header(spec, row), _header(made_spec, row)
    for group in ('ident', 'clock'):
        need(before.span(group) == after.span(group), 'scalar field moved')
    old, new = (compact_at(h['ident'], 0)[0] for h in (before, after))
    need(new not in (0, 0xffffffff, old) and new not in reserved, 'identifier reused')
    try:
        seen = header_id(before[0], words, extended=True)
    except ValueError:
        # The general reader accepts only a subset of class trailers.
        pass
    else:
        need(seen == old and header_id(after[0], words, extended=True) == new,
             'general reader disagrees on identifier')
    need(before['clock'][0] == 0x80 and after['clock'][0] == 0x80
         and uint(after['clock'], 1) == uint(before['clock'], 1) + 1, 'scalar clock')
    site = _value_at(spec, row, before.end(), words)
    prior = unpack_from('<d', spec, site)[0]
    need(isfinite(value) and isfinite(prior) and prior != value
         and made_spec[site:site+8] == pack('<d', value), 'scalar value')
    return {p: made_spec[p] for lo, hi in (before.span('ident'), before.span('clock'), (site, site+8))
            for p in range(lo, hi)}
