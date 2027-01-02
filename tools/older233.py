"""H-233. The object streams before R21, A8/B5 and E5, written again in the compact form that tools.brep206 reads.

    python3 -S -m tools.older233 PART          one line per volume
    python3 -S -m tools.older233 survey DEV MANIFEST.csv

The older streams hold the same things, E5 under other class numbers. They name records by object ID where the compact form counts
back, and write each sign as plus or minus one where the compact form has a bit. So every record is
translated, and the graph, the checks and the integrals of H-206 run on it unchanged. Nothing is
decided here: a record of another form keeps its bytes, and the reader refuses it.

The journal layout is that of H-210 (tools.journal210), the payloads follow cadmpeg
docs/formats/catia.md, section 6.7. Standard library only.
"""
import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from multiprocessing import Pool
from pathlib import Path
from struct import error as StructError, pack, unpack_from

from tools import brep206 as b
from tools.brep206 import Open, need

ENVELOPE = b'\xa8\x06\x7a'
ENVELOPE_E5 = bytes.fromhex('e50d060100')
# Class of the E5 streams: class of the compact form.
E5 = {0x1f4: 0x5b, 0x20d: 0x65, 0x201: 0x60, 0x208: 0x61, 0x200: 0x5f, 0x209: 0x62, 0x1ff: 0x5e, 0x1fe: 0x5d, 0x0d: 0x05, 0x0e: 0x06,
      0x96: 0x18, 0x97: 0x19, 0x98: 0x1a, 0x9b: 0x1d, 0xa0: 0x20, 0xaa: 0x21, 0xbf: 0x23, 0xc0: 0x24, 0xc1: 0x25,
      0xc8: 0x27, 0xc9: 0x28, 0xca: 0x29, 0xcb: 0x2a, 0xcc: 0x2b, 0xd2: 0x2c, 0xd3: 0x2d, 0xd4: 0x2e, 0xd6: 0x30, 0xd7: 0x31,
      0xd8: 0x32, 0xe7: 0x34, 0xf1: 0x37, 0xf4: 0x37, 0xf3: 0x39, 0xfb: 0x3b,
      0x82: 0x16, 0x1f6: 0x5c, 0x20c: 0x64}                       # a curve in space, a wire and a single point (H-260)
WIDTH = {0xb5: 8, 0xa8: 11, 0xb7: 10}
COUNTED = (b.SOLID, b.REGION, 0x5b, 0x5c, 0x64, 0x05, 0x37, 0x3b, 0x40)        # references with a count in both forms
SINGLE = (0x2e, 0x5d, 0x31, 0x18)                                  # the compact form writes no count, the rest is the same


# The journal ----------------------------------------------------------------------------------

def preface(stream, p):
    """Number of records, listed groups, E5 or not, and the place behind. The oldest files list no groups."""
    count, p = b.counter(stream, p)
    shown = []
    if stream[p:p+1] != b'\x17':
        listed, p = b.counter(stream, p)
        need(listed <= len(stream)-p, 'preface')
        for _ in range(listed):
            tag, p = b.counter(stream, p)
            shown.append(tag)
    need(count and stream[p:p+2] in (b'\x17\0', b'\x17\1'), 'preface')
    for head, e5, size in ((ENVELOPE_E5, True, 15), (ENVELOPE, False, 13)):
        if stream[p+2:p+2+len(head)] == head:
            return count, tuple(shown), e5, p+size
    raise Open('preface')


def journal(stream):
    """Object ID: (class of the compact form, start, payload start, end), the listed groups, and if it is E5.

    Every record is counted, nothing is searched. An E5 class without a counterpart gets 1000 hex added."""
    need(len(stream) > 9 and stream[0] == 1 and unpack_from('<I', stream, 1)[0] == len(stream)-5, 'not an object stream')
    first = 9+unpack_from('<I', stream, 5)[0]
    need(first+4 <= len(stream), 'preface')
    found = []
    # One text or two, then a mark of two bytes. Before R18 there is one text and no mark.
    for p in (first, first+4+unpack_from('<I', stream, first)[0]):
        for mark in (2, 0):
            if 0 < p < len(stream)-16 and (not mark or stream[p:p+2] in (b'\x0b\0', b'\x01\0', b'\x03\0')):
                try:
                    found.append(preface(stream, p+mark))
                except Open:
                    pass
    need(len(found) == 1, 'preface')
    count, shown, e5, p = found[0]
    need(p <= len(stream), 'journal size')
    end, out = p+unpack_from('<I', stream, p-4)[0], {}
    need(end <= len(stream), 'journal size')
    for _ in range(count):
        need(p+13 <= end or not e5 and p+8 <= end, 'journal size')
        lead, flags, kind = stream[p:p+3]
        if e5:
            need(lead == 0xe5 and (flags, kind & 15) in ((13, 3), (15, 11)), 'journal record')
            body = p+flags
            kind, size, tag = unpack_from('<HII', stream, p+3)
            kind = E5.get(kind, 0x1000+kind)
        else:
            need(lead in WIDTH and flags in ((11,) if lead == 0xb7 else (3, 19, 131, 147)), 'journal record')
            body = p+WIDTH[lead]
            need(body <= end, 'journal size')
            size = unpack_from('<I', stream, p+3)[0] if lead == 0xa8 else stream[p+3]
            tag = unpack_from('<I', stream, p+(7 if lead == 0xa8 else 4))[0]
        need(body+size <= end and tag not in out, 'journal record')
        out[tag] = kind, p, body, body+size
        p = body+size
    need(p == end, 'journal size')
    return out, shown, e5


# One record -----------------------------------------------------------------------------------

def number(data, i):
    """A compact integer: 4n+1 in one byte, else 4, 8, 12 or 16 and that many quarters of bytes."""
    need(i < len(data), 'number outside record')
    lead = data[i]
    if lead & 3 == 1:
        return lead >> 2, i+1
    width = lead >> 2
    need(lead & 3 == 0 and 1 <= width <= 4 and i+1+width <= len(data), 'number')
    return int.from_bytes(data[i+1:i+1+width], 'little'), i+1+width


def names(data, i=0):
    n, i = b.counter(data, i)
    out = []
    for _ in range(n):
        tag, i = b.counter(data, i)
        out.append(tag)
    return out, i


def back(tag, target):
    """The reference of the compact form from one record to another."""
    step = tag-target if target <= tag else target-tag-1
    need(step < 1 << 24, 'reference')
    width = max(1, (step.bit_length()+7)//8)
    return bytes([width << 2 | 2*(target > tag)])+step.to_bytes(width, 'little')


def count(n):
    if n < 128:
        return bytes([128+n])
    low = n.to_bytes(3, 'little')
    return bytes([sum(8 << k for k in range(3) if low[k])])+bytes(x for x in low if x)


def signs(data, i, n):
    need(i+2*n <= len(data), 'signs')
    out = unpack_from(f'<{n}h', data, i)
    need(all(x in (1, -1) for x in out), 'signs')
    return out, i+2*n


def axis(data, i, mode=False):
    """Degree, knots, multiplicities, knots before the first arc. Integers compact, or in four bytes."""
    if data[i+1:i+4] == b'\0\0\0':
        degree, a, c, n, lead = unpack_from('<5I', data, i)
        need(a == 0 and c in (0, 1), 'axis')
        i += 20
        knots = unpack_from(f'<{n}d', data, i) if n < 4096 else need(False, 'axis')
        i += 8*n
        many = unpack_from(f'<{n}I', data, i)
        return degree, knots, many, lead, i+4*n, True
    degree, i = number(data, i)
    need(data[i:i+2] == b'\1\1', 'axis')
    n, i = number(data, i+2)
    lead, i = number(data, i)
    need(2 <= n < 4096 and i+8*n <= len(data), 'axis')
    knots = unpack_from(f'<{n}d', data, i)
    i += 8*n
    many = []
    for _ in range(n):
        m, i = number(data, i)
        many.append(m)
    return degree, knots, many, lead, i, False


def loop(tag, d, owner=None):
    links, i = names(d)
    n, i = b.counter(d, i)
    if len(links) == 2*n and owner is not None:      # in R6 only the face names the surface
        links.append(owner)
    (turn, i), head = b.sign(d, i), i
    place, i = b.sign(d, i)
    third, i = b.sign(d, i)
    need(len(links) == 2*n+1 and third == -1, 'loop form')
    flags, i = signs(d, i, 3*n)
    word = sum(1 << k for k, x in enumerate(flags) if x > 0)
    control = (0x41 if place > 0 else 0x50) | (0x80 if turn < 0 else 0)
    return b''.join([count(len(links)), *(back(tag, t) for t in links), count(n), bytes([control]),
                     word.to_bytes((3*n+7)//8, 'little'), d[i:]])


def shell_word(d, i, n):
    """The bits of brep206 for what stands in front of the sides and for the sides of n faces, and the end."""
    # An open shell, the result of a surface feature, has the number 3 in all forms (H-260): a byte 4*3+1 or an i16.
    wide = 1 if d[i:i+1] == b'\x0d' else 2 if d[i:i+2] == b'\3\0' and len(d)-i >= 2+2*n else 0
    lead, i = (3, i+wide) if wide else b.sign(d, i)
    flags, i = signs(d, i, n)
    # Here the number of a face is relative to that of its shell. Minus one in front marks a cavity.
    return (lead if lead > 0 else 8) | sum(16 << k for k, x in enumerate(flags) if x*lead > 0), i


def shell(tag, d):
    faces, i = names(d)
    n, i = b.counter(d, i)
    need(n == len(faces), 'shell form')
    word, i = shell_word(d, i, n)
    return b''.join([count(n), *(back(tag, t) for t in faces), word.to_bytes((n+11)//8, 'little'), d[i:]])


def station(tag, d):
    curves, i = names(d)
    if d[i:i+4] == pack('<I', len(curves)) and len(d) == i+4+12*len(curves):
        n, i = len(curves), i+4                      # before R11 the count takes four bytes
    else:
        n, i = b.counter(d, i)
    need(n == len(curves), 'station form')
    wide = len(d) == i+12*n
    rows = []
    for _ in range(n):
        value = d[i:i+8]
        arc, i = (unpack_from('<i', d, i+8)[0], i+12) if wide else number(d, i+8)
        rows.append(value+pack('<i', arc))
    need(i == len(d), 'station form')
    return b''.join([count(n), *(back(tag, t) for t in curves), *rows])


def circle(d):
    if d[16:18] == b'\5\5' and len(d) == 58:
        return d[:16]+d[18:42]+b'\0'+d[42:]
    need(len(d) == 64 and d[16:24] == b'\1\0\0\0\1\0\0\0', 'circle form')
    return d[:16]+d[24:48]+b'\0'+d[48:]


def jet(d):
    degree, knots, many, lead, i, wide = axis(d, 0)
    n = len(knots)
    need(degree == 5, 'jet form')
    if wide:
        again, first = unpack_from('<2H', d, i)
        need(first == lead, 'jet form')
        i += 4
    else:
        again, i = number(d, i)
    need(again == n, 'jet form')
    return n, knots, lead, i, wide


def spline(tag, d):
    """Class 20 in the wide compact form. Before the second lanes stands the number 1, in short records 0 before the first."""
    n, knots, lead, i, wide = jet(d)
    step = 2 if wide else 1
    if not wide:
        need(d[i:i+1] == b'\1', 'jet form')
        i += 1
    first = d[i:i+32*n]
    i += 32*n
    need(d[i:i+step] == (b'\1\0' if wide else b'\5'), 'jet form')
    second = d[i+step:i+step+16*n]
    i += step+16*n
    need(len(d) >= i+16, 'jet size')
    return (pack('<2I', 5, n)+b'\0'+pack('<I', lead)+pack(f'<{n}d', *knots)+b'\1'+pack('<I', n)[:4]
            + first+b'\1\0'+second+d[i:i+16]+b'\xfe\xff')


def rows(d, width, tail):
    """Classes 32 and 39: the count, one axis, three blocks of rows."""
    if d[1:4] == b'\0\0\0':
        n, i = unpack_from('<I', d)[0], 4
    else:
        n, i = number(d, 0)
    degree, knots, many, lead, i, wide = axis(d, i)
    need(degree == 5 and len(knots) == n and len(d) >= i+24*width*n+tail, 'rows')
    return (pack('<3I', n, 5, n)+b'\4'+pack(f'<{n}d', *knots)+b'\1'+d[i:i+24*width*n]), d[i+24*width*n:]


def patch(d):
    out, i = b'', 0
    sizes = []
    for _ in range(2):
        degree, knots, many, lead, i, wide = axis(d, i)
        n = len(knots)
        out += pack('<2I', degree, n)+b'\0'+pack('<I', lead)+pack(f'<{n}d', *knots)+b'\0'+pack(f'<{n}I', *many)
        sizes.append(sum(many)-degree-1)
    if wide:
        mode, i = unpack_from('<H', d, i)[0], i+2
    else:
        mode, i = {1: 0, 5: 1}.get(d[i], 9), i+1
    poles = 24*sizes[0]*sizes[1]
    need(mode in (0, 1) and min(sizes) > 0 and len(d) >= i+poles*(4 if mode else 3)//3, 'patch form')
    return out+pack('<H', mode)+d[i:i+poles*(4 if mode else 3)//3]+bytes(152)


def rail(d):
    """Class 16, a curve in space: the axis of a patch, its poles, and between which knots it is used."""
    need(d[:1] == b'\x80', 'form of a curve in space')
    degree, knots, many, lead, i, wide = axis(d, 1)
    n, size = len(knots), 24*(sum(many)-degree-1)
    need(size > 0 and len(d) == i+size+(39 if wide else 37) and (d[i:i+2] == b'\0\0' if wide else d[i] == 1), 'form of a curve in space')
    i += 1+wide
    poles, tail = d[i:i+size], d[i+size:]
    first, last = unpack_from('<2H', tail) if wide else (tail[0] >> 2, tail[1] >> 2)
    return (pack('<2I', degree, n)+b'\0'+pack('<I', lead)+pack(f'<{n}d', *knots)+b'\0'+pack(f'<{n}I', *many)+b'\0\0'+poles
            + pack('<2H', first, last)+tail[2+2*wide:34+2*wide])


def relation(tag, d):
    """Classes 23 to 25. The form stands behind one byte that is 81, its numbers are those of the compact form."""
    links, i = names(d)
    head = count(len(links))+b''.join(back(tag, t) for t in links)
    if len(links) != 2 or d[i:i+1] != b'\x81':
        return head+d[i:]
    if d[i+1:i+3] in (b'\1\0', b'\2\0', b'\3\0', b'\5\0') and len(d)-i in (55, 71, 87):
        form, body = d[i+1], d[i+3:]
        size = {1: 48, 2: 64, 3: 80}.get(form, 0)
        need(len(body) == size+4, 'relation form')
        return head+bytes([10, form, 0])+body[:size]
    if d[i+1:i+3] == b'\5\0' and len(d) > i+44 and len(d)-i not in (51, 55, 71, 87):
        form, i = 5, i+3
    else:
        form, i = number(d, i+1)
    size = {1: 48, 2: 64, 3: 80}.get(form)
    if size:
        need(len(d) == i+size+1, 'relation form')
        return head+bytes([10, form, 0])+d[i:i+size]
    need(form == 5 and len(d) > i+41, 'relation form')
    n, at = b.counter(d, i+40)
    need(len(d) >= at+16*n+24, 'relation size')
    return head+b'\x0a\5\0'+d[i:i+40]+count(n)+d[at:at+16*n+24]


def e5(kind, d):
    """What an E5 record leaves out or writes wider than an A8/B5 one of the same class."""
    if kind == b.PLANE and len(d) == 121:            # before R18 every number is written
        need(unpack_from('<2d', d, 73) == (1., 1.), 'plane form')
        return d[1:25]+b'\x40'+d[25:73]+d[89:]
    if kind == b.PLANE:
        origin, mask = d[1:25], d[25]
        at = 26+8*(6-bin(mask & 63).count('1'))
        need(d[:1] == b'\x80' and mask < 64 and len(d) == at+48 and unpack_from('<2d', d, at) == (1., 1.), 'plane form')
        return origin+bytes([mask | 0x40])+d[26:at]+d[at+16:]
    return d


def payload(tag, kind, d, wide=False, owner=None):
    if wide and kind == b.PLANE:
        return e5(kind, d)
    if kind in COUNTED:
        links, i = names(d)
        return count(len(links))+b''.join(back(tag, t) for t in links)+d[i:]
    if kind == b.LOOP:
        return loop(tag, d, owner)
    if kind == b.SHELL:
        return shell(tag, d)
    if kind == b.FACE:
        links, i = names(d)
        if wide and len(d) == i+3 and d[-1] == 0:    # a zero byte more in R6
            d = d[:-1]
        return count(len(links))+b''.join(back(tag, t) for t in links)+d[i:]
    if kind == 0x16:
        return rail(d)
    if kind == b.STATION:
        return station(tag, d)
    if kind in b.WRAPPER:
        return relation(tag, d)
    if kind in (b.EDGE, 0x30, *SINGLE, b.CIRCLE, b.JET, 0x1a, 0x1d, 0x21, 0x2c, 0x2d):
        links, i = names(d)
        need(len(links) in {b.EDGE: (4, 5), 0x30: (2,)}.get(kind, (1,)), 'references')
        head, rest = b''.join(back(tag, t) for t in links), d[i:]
        if kind == b.EDGE and wide and len(rest) == 3 and rest[2] == 0x80 and rest[:2] in (b'\1\0', b'\xff\xff'):
            rest = b'\x21'                           # R6 and R7: a sign and an empty list, neither is used
        elif kind == b.CIRCLE:
            rest = circle(rest+bytes(8*(wide and len(rest) == 56)))       # the place of the full turn is missing, it is not used
        elif kind == b.JET:
            rest = spline(tag, rest)
        elif kind == b.LINE and wide:
            if len(rest) == 64:                      # before R18: point, a field without meaning, direction, limits, one
                need(unpack_from('<d', rest, 56)[0] == 1., 'line form')
                rest = rest[:16]+rest[24:56]
            need(len(rest) == 48, 'line form')
            rest = b'\0\0'+rest
        elif kind == 0x1a and wide:
            rest += bytes(8*(len(rest) == 72))
            need(len(rest) == 80 and rest[16:24] == b'\1\0\0\0\1\0\0\0', 'ellipse form')
            rest = rest[:16]+b'\5\5'+rest[24:]
        elif kind == 0x1d and wide:
            need(len(rest) == 101 and rest[32:35] == b'\1\0\x81' and rest[59:61] == b'\7\0', 'great circle form')
            rest = rest[:32]+b'\x41\1\0\x81'+rest[35:59]+b'\x41\7\0'+rest[61:]
        elif kind == 0x21 and wide:
            need(rest[:2] == b'\0\0', 'spline form')
            degree, knots, many, lead, i, _ = axis(rest, 2)
            n = len(knots)
            rest = (b'\0\0'+pack('<2I', degree, n)+b'\0'+pack('<I', lead)+pack(f'<{n}d', *knots)+b'\0'+pack(f'<{n}I', *many)
                    + rest[i:]+b'\xfe\xff')
        elif kind == 0x1d:
            need(len(rest) == 99 and rest[32:34] == b'\5\x81' and rest[58:59] == b'\x1d', 'great circle form')
            rest = rest[:32]+b'\x41\1\0\x81'+rest[34:58]+b'\x41\7\0'+rest[59:]
        elif kind == 0x2c and not wide:
            a, j = number(rest, 72)
            c, j = number(rest, j)
            need(j == len(rest), 'extrusion form')
            rest = rest[:72]+pack('<2I', a, c)
        return head+rest
    if kind in (b.PLANE, b.CYLINDER, b.CONE, b.SPHERE, b.TORUS, 0x32, 0x34, 0x39):
        need(d[:1] == b'\x80', 'carrier form')
        d = d[1:]
        if kind == b.PLANE:
            need(len(d) == 120 and unpack_from('<2d', d, 72) == (1., 1.), 'plane form')
            return d[:24]+b'\x40'+d[24:72]+d[88:]
        if kind == b.CYLINDER:
            d += bytes(8*(wide and len(d) == 128))
            need(len(d) == 136 and unpack_from('<d', d, 120)[0] == 1., 'cylinder form')
            return d[:24]+b'\0'+d[24:112]+b'\6'+d[112:120]
        if kind == b.SPHERE and wide and len(d) == 144:
            return d+bytes(8)                        # the start of the full turn is missing, it is not used
        if kind == 0x32:
            head, tail = rows(d, 10, 40)
            return head+tail[:40]+bytes(23)
        if kind == 0x39:
            head, tail = rows(d, 6, 48)
            return head+tail
        if kind == 0x34:
            return patch(d)
        return d
    return d


def book(stream):
    """The whole stream as a Book of tools.brep206, and the groups its preface lists.

    A record that does not translate keeps its class and gets an empty payload. Whoever needs it is refused."""
    found, shown, wide = journal(stream)
    out, why, owner = {}, {}, {}
    if wide:
        for kind, _, body, end in found.values():
            if kind == b.FACE:
                carrier, *loops = names(stream[body:end])[0] or [None]
                owner.update((t, carrier) for t in loops)
    for tag, (kind, start, body, end) in found.items():
        try:
            data = payload(tag, kind, stream[body:end], wide, owner.get(tag))
        except (Open, StructError, IndexError) as error:
            data, why[tag] = b'', f'class {kind:02x}: {error}'
        out[tag] = b.Record(tag, kind, 3, start, body, end, data)
    new = b.Book(out, min((r.start for r in out.values()), default=0), max((r.end for r in out.values()), default=0), len(stream), shown)
    return new, shown, why


# Development parts ----------------------------------------------------------------------------

def one(job):
    path, count = Path(job), Counter()
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != path.name:
        return Counter({('file', 'digest differs'): 1})
    try:
        stream, _, _ = b.extents(raw)
        new, listed, why = book(stream)
        family = 'E5' if journal(stream)[2] else 'A8/B5'
    except Open as error:
        return Counter({('file', str(error)): 1})
    count['file', 'journal'] += 1
    try:
        final = set(b.visible(new))
    except Open:
        final = set()
        count['files whose preface lists no group'] += 1
    memo = {}
    count['files that show a volume'] += bool(final)
    for text in why.values():
        count['record not translated', text] += 1
    for tag in b.solids(new):
        count['volumes'] += 1
        mine = ('shown',) if tag in final else ()
        for m in mine:
            count[m, 'volumes'] += 1
        try:
            s = b.solid(new, tag)
        except Open as error:
            count['graph open', str(error)] += 1
            continue
        count['graphs'] += 1
        runs = {}
        for shell, faces in s.shells.items():
            for f in faces:
                for q in f.loops:
                    count['loops'] += 1
                    for u in q.uses:
                        runs.setdefault((shell, u.edge), []).append((1 if u.forward else -1, f.member, f.sign, -1 if q.turned else 1))
        for k in range(8):
            good = all(len(v) == 2 and sum(x[0]*(x[1] if k & 1 else 1)*(x[2] if k & 2 else 1)*(x[3] if k & 4 else 1) for x in v) == 0
                       for v in runs.values())
            name = ' x '.join(['sense', *(n for i, n in enumerate(('shell number', 'face sign', 'loop sign')) if k >> i & 1)])
            count['each way once with', name, good] += 1
        count['as often one way as the other', all(sum(x[0]*x[1]*x[2] for x in v) == 0 for v in runs.values())] += 1
        try:
            h = b.shape(new, s, memo=memo)
        except Open as error:
            count['place open', str(error)] += 1
            continue
        count['placed'] += 1
        bad = b.check(h, new)
        count['without finding', not bad] += 1
        for kind in {''.join(c for c in text if c.isalpha() or c == ' ').strip()[:40] for text in bad}:
            count['finding', kind] += 1
        size = h.integrate()
        # A body thinner than 0.001 mm everywhere is a scrap. Its volume has no sign that means anything.
        count['volume positive', 'scrap' if abs(size['volume']) <= .001*size['area'] else size['volume'] > 0] += 1
        count['with a cavity'] += bool(s.inner)
        worst = max(h.gap, h.slack)
        count['corners apart', 'below 0.001 mm' if worst <= .001 else 'below 0.01 mm' if worst <= .01 else 'below 0.1 mm' if worst <= .1 else 'more'] += 1
        for m in mine:
            count[m, 'placed'] += 1
            count[m, 'without finding'] += not bad
        for f in (f for faces in s.shells.values() for f in faces):
            count['face', b.NAMES[h.surfaces[f.tag].kind]] += 1
        for e in s.edges.values():
            same = b.leading(new, e)
            if same is not None:
                count['parameter in space is that of the first chart curve', same] += 1
    return Counter({(family, *(k if isinstance(k, tuple) else (k,))): n for k, n in count.items()})


def survey(folder, manifest, workers=4):
    with open(manifest, newline='') as file:
        listed = sorted({r['sha256'] for r in csv.DictReader(file) if r['split'] == 'dev'})
    jobs = sorted((p for p in (Path(folder)/x for x in listed) if p.exists()), key=lambda p: -p.stat().st_size)
    with Pool(workers) as pool:
        total = sum(pool.imap_unordered(one, [str(p) for p in jobs], chunksize=1), Counter())
    tree = {}
    for key, n in sorted(total.items(), key=str):
        at = tree
        key = key if isinstance(key, tuple) else (key,)
        for part in key[:-1]:
            at = at.setdefault(str(part), {})
        at[str(key[-1])] = n
    return dict(hypothesis='H-233', opened=len(jobs), counts=tree)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('what', nargs='+')
    args = parser.parse_args()
    if args.what[0] == 'survey':
        need(len(args.what) == 3, 'survey DEV MANIFEST')
        print(json.dumps(survey(*args.what[1:]), indent=1))
        return
    stream, _, _ = b.extents(Path(args.what[0]).read_bytes())
    new, listed, _ = book(stream)
    try:
        final = b.visible(new)
    except Open as error:
        final = []
        print(error)
    for tag in b.solids(new):
        try:
            h = b.shape(new, b.solid(new, tag))
            print(tag, 'shown' if tag in final else '', round(h.integrate()['volume'], 6), 'mm3', b.check(h, new) or 'no finding')
        except Open as error:
            print(tag, 'shown' if tag in final else '', 'open:', error)


if __name__ == '__main__':
    main()
