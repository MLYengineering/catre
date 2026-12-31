"""Read typed local link rows missed by the synchronization reader (H-170).

The field metadata selects the grammar. Never look for a plausible serial
by scanning ahead, substituting the header ID or guessing a field name.
"""
from .graph import compact_at, word
from .scope import need


def recover(row, words, fields, serials, *, trailers=None):
    """Decode one complete 7C0A payload or reject it as a unit.

    Return the same serial / list / (serial, field) forms as synchro.links.
    Optional trailers receives the per-member numbers for separate audits.
    """
    raw = row.data
    typed = {field.name: field for field in fields}
    need(len(typed) == len(fields), 'duplicate reference metadata')
    pos = 0

    def key():
        nonlocal pos
        need(pos < len(raw) and (0x34 <= raw[pos] <= 0xfd or
                                 (raw[pos] == 0x32 and pos+5 <= len(raw))), 'invalid link key')
        name, pos = word(raw, pos, words)
        return name

    def number():
        nonlocal pos
        value, pos = compact_at(raw, pos)
        return value

    def serial():
        value = number()
        need(value in serials and value not in (0, 0xffffffff), 'absent serial')
        return value

    result, tails = {}, {}
    while pos < len(raw):
        name = key()
        need(name in typed and name not in result, 'untyped or repeated link')
        field = typed[name]
        need(field.type in (0x17, 0x1a, 0x0b), 'not a reference field')
        if raw[pos:pos+1] == b'\xfd':
            pos += 1
            result[name] = serial(), key()
        elif field.marker & 0x20:
            # The list bit also covers E9 records with stored serials.
            # A zero count has no following position byte.
            count = number()
            if count:
                need(raw[pos:pos+1] == b'\x81', 'list start')
                pos += 1
            labelled = field.type == 0x0b
            need(count <= (len(raw)-pos)//(3 if labelled else 2), 'list size')
            members, numbers = [], []
            for _ in range(count):
                if labelled:
                    need(raw[pos:pos+1] == b'\x05', 'argument tag')
                    pos += 1
                members.append(serial())
                # 81 ends many valid members. A zero here is not an ID.
                trailer = number()
                need(trailer != 0xffffffff, 'invalid member trailer')
                numbers.append(trailer)
            result[name] = members
            tails[name] = tuple(numbers)
        else:
            result[name] = serial()
    need(tails, 'no typed list')
    if trailers is not None:
        trailers.update(tails)
    return result
