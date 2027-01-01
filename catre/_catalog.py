"""Container and split-stream primitives from H-098."""
import re


class Unreadable(ValueError):
    """A fixed reason code. The file is counted and skipped."""


def need(ok, code):
    if not ok:
        raise Unreadable(code)


def be(b):
    return int.from_bytes(b, 'big')


def entries(data, *, byte_budget=None):
    """Walk the catalog of one CATPart. Accepts gaps, split streams and zero padding at the end.

    Returns name, kind (1 directory, 2 stream), payload, sequence number and parent in catalog order.
    """
    need(data[:8] == b'V5_CFV2\0', 'signature')
    end = data.rfind(b'CB__END\0')
    need(end > 0 and not data[end+8:].strip(b'\0'), 'trailer')
    off = be(data[8:12])
    tail = data[off:end+8]
    need(64 <= off < end and tail[:16] == b'CATIA_V5 CB0001\0' and len(tail) > 160, 'tail')
    p = 64+be(tail[64:68])+87
    out = []
    parent = 1
    while True:
        need(p+2 <= len(tail) and len(out) < 4096, 'name position')
        size = int.from_bytes(tail[p:p+2], 'little')
        field = tail[p+2:p+2+size]
        need(len(field) == size and size >= 4 and size % 2 == 0 and field[-2:] == b'\0\0', 'name')
        text = field[:-2].decode('utf-16le', 'replace')
        p += size+2
        rec = memoryview(tail)[p:]
        need(len(rec) >= 85, 'record')
        count = rec[84]
        length = be(rec[:3])
        need(length == 86+20*count and len(rec) >= 85+20*count, 'extent count')
        kind = be(rec[7:9])
        need(kind in (1, 2), 'entry kind')
        parts = []
        for j in range(count):
            pos, size = be(rec[85+20*j:89+20*j]), be(rec[89+20*j:93+20*j])
            need(64 <= pos and pos+size <= off, 'extent bounds')
            if byte_budget is not None:
                byte_budget -= size
                need(byte_budget >= 0, 'extent budget')
            parts.append(data[pos:pos+size])
        out.append((text[1:] if text[:1] in '\x03\x05' else text, kind, b''.join(parts), be(rec[3:7]), parent))
        if p+length+11 == len(tail):
            return out
        parent = be(rec[85+20*count:89+20*count])
        p += length+78


def storage_type(payload):
    """The container type that a CATStorageProperty stream names."""
    hit = re.search(rb'CATUnicodeString.{0,24}?([A-Za-z][A-Za-z0-9_]{2,63})', payload, re.S)
    return hit.group(1).decode('ascii') if hit else None
