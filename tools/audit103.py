"""Compare a K24 edit with CATIA's own edited, not updated save. Writes no CAD file."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from catre.check_document import read_regions
from catre.graph import uint, word
from catre.scope import need
from catre.spec_stream import parse
from catre.synchro import FIELD, SYNCED, State, ordinary, parts
from tools import k24
from tools.audit83 import inputs
from tools.mixed55 import Experiment, UNSUPPORTED
from tools.renewal87 import PAIRS

UPDATED, STALE = PAIRS['plate']


def content(e, i, state):
    """Record without the order of its fields or the numbering of the dictionary."""
    row, data = e.rows[i], e.s
    links = state.links[i] if i in state.links and i not in state.opaque else row.data
    if not ordinary(data, row) or row.kind=='CATCatalogManager':
        return data[row.offset:row.end], links
    head, body, end = parts(data, row)
    kind, p = word(data, head+2, e.w)
    role, p = word(data, p, e.w)
    header = data[head:head+2], kind, role, data[p:body-6]
    value = data[body:end]
    need(value.endswith(b'\xfe'), 'value terminator')
    value = value[:-1]
    starts, names = [], []
    for m in FIELD.finditer(value):
        try:
            name, _ = word(m['key'], 0, e.w)
        except ValueError:
            continue
        starts.append((m.start(), m.end('key')))
        names.append(name)
    items = [value[:starts[0][0]] if starts else value]
    for k, (name, (_, a)) in enumerate(zip(names, starts)):
        stop = starts[k+1][0] if k+1<len(starts) else len(value)
        piece = value[a:stop]
        if name=='MainTool':
            # The operand is followed by a class name from the dictionary.
            target, q = word(piece, 4, e.w)
            piece = piece[:4], target, piece[q:]
        items.append((name, piece))
    # The link prefix holds the type index and the owners.
    prefix = data[row.link+6:row.link_end-len(row.data)-7]
    return header, sorted(items[1:], key=repr), items[0], data[end:row.end], prefix, links


def compare(first, second):
    a, b = Experiment(first), Experiment(second)
    x, y = (State(e.s, e.rows, e.w) for e in (a, b))
    need(a.rows.keys()==b.rows.keys(), 'other records')
    return [i for i in a.rows if content(a, i, x)!=content(b, i, y)]


def modified(raw, pad):
    """The modification second stored with the length identifier."""
    e = Experiment(raw)
    _, body, _ = parts(e.s, e.rows[pad.length])
    return uint(e.s, body-6-7)


def controls(raw, native, pad, epoch):
    """Three incomplete edits, in memory only. Each must differ from the native save."""
    part = k24.Part(raw)
    cleared, stale = part.plan(pad)
    edits, _, _ = k24.revise(part, pad, 27., epoch)
    good = edits[k24.SPEC]
    base = {i: r.payload for i, r in part.regions.items()}
    result = {}

    def test(label, payload):
        wrong = compare(k24.assemble(part.regions, {k24.PRODUCT: edits[k24.PRODUCT], k24.SPEC: payload}), native)
        need(wrong, 'control passed: '+label)
        result[label] = len(wrong)

    markers = bytearray(good)
    for f in cleared.values():
        markers[f.offset] |= SYNCED
    test('markers left synchronized', bytes(markers))
    flags = bytearray(good)
    for i in stale:
        flags[part.e.rows[i].offset+14] &= ~4
    test('header flags left clear', bytes(flags))
    one = bytearray(good)
    f = next(iter(cleared.values()))
    one[f.offset] |= SYNCED
    test('one marker left synchronized', bytes(one))
    test('source unchanged', base[k24.SPEC])
    return result


def plate(folder):
    raw, native = ((folder/d).read_bytes() for d in (UPDATED, STALE))
    need([sha256(x).hexdigest() for x in (raw, native)]==[UPDATED, STALE], 'development input')
    pad = k24.Part(raw).pad()
    # One value of save context comes from the native file, the second of the edit.
    epoch = modified(native, pad)
    data, report = k24.edit(raw, 27, epoch=epoch)
    wrong = compare(data, native)
    need(not wrong, 'record content differs at '+str(wrong))
    a, b, c = (read_regions(x) for x in (raw, data, native))
    s, t = parse(b[k24.SPEC].payload), parse(c[k24.SPEC].payload)
    need(s.types==t.types and s.kinds==t.kinds and sorted(s.words)==sorted(t.words), 'types or words')
    same = [i for i in b if b[i].payload==c[i].payload]
    product = [k for k, (x, y) in enumerate(zip(b[k24.PRODUCT].payload, c[k24.PRODUCT].payload)) if x!=y]
    return dict(sha256=[UPDATED, STALE], edit=report, records_equal=len(s.rows),
                supplied_from_native=dict(modification_second=epoch),
                regions_equal_to_native=same, regions_different=[i for i in b if i not in same],
                product_bytes_different=product,
                file_bytes_changed=sum(x!=y for x, y in zip(raw, data)),
                incomplete_edits=controls(raw, native, pad, epoch))


def cohort(folder):
    """Edit every accepted Pad in memory. Record the reason for each refusal."""
    accepted, refused = {}, {}
    for digest, name, raw in inputs(folder):
        try:
            pads = k24.Part(raw).pads()
        except UNSUPPORTED as exc:
            refused[digest] = [name, str(exc)]
            continue
        for pad in pads:
            try:
                _, r = k24.edit(raw, pad.mm+6, epoch=2000000000, name=pad.name if len(pads)>1 else None)
            except UNSUPPORTED as exc:
                refused[digest] = [name, str(exc)]
                break
            accepted.setdefault(digest, [name]).append(
                [r['pad'], r['old_mm'], r['new_mm'], r['bytes'][1]-r['bytes'][0], r['cleared_markers'],
                 r['stale_objects'], len(r['stale_features'])])
    return dict(columns=['pad', 'old_mm', 'new_mm', 'added_bytes', 'cleared_markers', 'stale_objects',
                         'stale_features'], accepted=accepted, refused=refused)


def audit(folder):
    return dict(source='https://github.com/huanhuan233/CAAclean at 1df402e', plate=plate(folder),
                cohort=cohort(folder))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path, help='local development files named by SHA-256')
    print(json.dumps(audit(cli.parse_args().directory), indent=1))
