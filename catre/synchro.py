"""Experimental R21 synchronization state of specification objects. See formats/h102.md.

A reference field stores the identifier its owner last saw on the target. The
marker behind it combines a role (0x04 input, 0x08 output) with 0x10 for a
synchronized value. Header flag 0x04 marks an object that is not up to date.
All positions are relative to the CATPrtCont payload.
"""
from dataclasses import dataclass
import re

from .assembly import indexed
from .graph import COMPACT, compact_at, uint, word
from .scope import need
from .sections import end_of

INPUT, OUTPUT, SYNCED, STALE = 0x04, 0x08, 0x10, 0x04
# key, operand, E8 or E9 for an empty value, marker, type. FE delimits fields.
FIELD = re.compile(rb'(?:^|(?<=\xfe))(?P<key>\x32....|[\x34-\xfd])(?P<value>'+COMPACT+
                   rb')(?P<state>[\xe8\xe9])(?P<marker>[\xc0-\xff])(?P<type>[\x01-\x1f])', re.S)
REFERENCE_TYPES = (0x17, 0x1a)
LISTS = ('_FtrList', 'elts', 'blocs', 'bloc_children', 'Components', '_ReferencePlanes',
         'ListSpec', 'RibbonList', 'FaceList')


@dataclass(frozen=True)
class Field:
    name: str
    operand: int
    marker: int
    type: int
    empty: bool
    offset: int

    @property
    def reference(self):
        return self.type in REFERENCE_TYPES and not self.empty


def ordinary(data, row):
    """Type 3 records have no nested header."""
    return data[row.offset+6]!=3


def parts(data, row):
    """Start of the header content, of the value body and its end."""
    head = end_of(data, row.offset+7, row.end, 6)
    return row.offset+13, head+6, end_of(data, head, row.end, 7)


def flag_at(row):
    return row.offset+14


def fields(data, row, words, *, retry_invalid=False):
    _, start, stop = parts(data, row)
    result = []
    body = data[start:stop]
    pos = 0
    while m := FIELD.search(body, pos):
        pos = m.end()
        try:
            name, _ = word(m['key'], 0, words)
        except ValueError:
            # H-170. A false 32 + uint32 key can straddle the FE
            # separator and hide the next valid compact key.
            if retry_invalid:
                pos = m.start()+1
            continue
        result.append(Field(name, compact_at(m['value'], 0)[0], m['marker'][0], m['type'][0],
                            m['state'][0]==0xe9, start+m.start('marker')))
    return result


def links(row, words):
    """Serial targets by field name. An indirect target is a pair of serial and field."""
    raw, pos, result = row.data, 0, {}
    while pos<len(raw):
        name, p = word(raw, pos, words)
        need(name not in result, 'duplicate link')
        if name=='ftype':
            pos = p+52
            need(pos<=len(raw), 'type descriptor')
            continue
        if raw[p]==253:
            serial, p = compact_at(raw, p+1)
            via, pos = word(raw, p, words)
            result[name] = serial, via
            continue
        try:
            items, rest = indexed(raw[pos:], words, name)
        except (ValueError, IndexError):
            items = None
        if items:
            result[name] = [serial for serial, _ in items]
            pos = len(raw)-len(rest)
            continue
        value, p = compact_at(raw, p)
        if name in LISTS:
            need(p<len(raw) and raw[p]==129, 'member count')
            p += 1
            members = []
            for _ in range(value):
                serial, p = compact_at(raw, p)
                _, p = compact_at(raw, p)
                members.append(serial)
            value = members
        result[name], pos = value, p
    return result


class State:
    """Fields and links of every ordinary object. Unreadable links stay visible in `opaque`."""

    def __init__(self, data, rows, words, *, retry_invalid=False):
        self.data, self.rows = data, rows
        self.fields, self.links, self.opaque = {}, {}, {}
        for i, row in rows.items():
            if not ordinary(data, row) or row.kind=='CATCatalogManager':
                continue
            self.fields[i] = fields(data, row, words, retry_invalid=retry_invalid)
            try:
                self.links[i] = links(row, words)
            except (ValueError, IndexError) as exc:
                self.links[i], self.opaque[i] = {}, str(exc)

    def stale(self, i):
        return bool(self.data[flag_at(self.rows[i])] & STALE)

    def role(self, i):
        """Classify an object by its inputs: none, synced or open."""
        inputs = [f for f in self.fields[i] if f.marker & INPUT]
        if not inputs:
            return 'none'
        return 'synced' if all(f.marker & SYNCED for f in inputs) else 'open'

    def targets(self, target, depth=0):
        """Follow indirect results to serials."""
        need(depth<=len(self.rows), 'cyclic result')
        if isinstance(target, tuple):
            owner, name = target
            need(name in self.links.get(owner, {}), 'missing indirect result')
            return self.targets(self.links[owner][name], depth+1)
        if isinstance(target, list):
            return set().union(*(self.targets(t, depth+1) for t in target))
        return {target}

    def spread(self, start):
        """Cleared fields, stale objects and all changed objects once `start` has changed."""
        changed, cleared, stale = {start}, {}, set()
        pending = True
        while pending:
            pending = False
            for i, items in self.fields.items():
                for f in items:
                    key = i, f.name
                    if not f.reference or not f.marker & SYNCED or key in cleared:
                        continue
                    if not f.marker & (INPUT|OUTPUT) or f.name not in self.links[i]:
                        continue
                    target = self.targets(self.links[i][f.name])
                    if f.marker & INPUT:
                        if not target & changed:
                            continue
                        stale.add(i)
                        changed.add(i)
                    elif i in stale:
                        changed |= target
                    else:
                        continue
                    cleared[key] = f
                    pending = True
        return cleared, stale, changed


def next_identifier(headers, product):
    """The product node uses the identifier behind the part. The next one is free."""
    top = max(headers)
    need(product==top+1, 'unexpected product identifier')
    return product+1
