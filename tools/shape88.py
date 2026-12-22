"""H-088, bounded R21 CGM reconstruction for the version save pair."""
from struct import pack, pack_into

from catre.cgm_check import counted, decode_targets, face_cycles, objects, payload
from catre.cgm_pad import Journal
from catre.check_document import read_regions
from catre.scope import allocations, need, unpack


def _runs(frames, book):
    """Split at sketch planes and at the gap after each sketch wire."""
    wires = [i for i, f in enumerate(frames)
             if f.kind == 91 and book[f.tag][1].endswith(b'\xff\xff')]
    need(len(wires) == 5, 'expected five bounded sketch wires')
    planes = [i for i, f in enumerate(frames[:-1])
              if f.kind == 39 and frames[i+1].kind == 91 and
              frames[i+1].tag == f.tag+1]
    starts = [max(i for i in planes if i < w) for w in wires]
    need(len(set(starts)) == len(wires), 'sketch planes')
    for w, stop in zip(wires, starts[1:]+[len(frames)]):
        i = w+1
        while i < stop and frames[i].tag - frames[i-1].tag <= 2:
            i += 1
        need(i < stop and i > w+1, 'operation gap')
        run = frames[i:stop]
        need(sum(f.kind == 91 for f in run) == 2, 'two bodies per operation')
        yield frames[i-1].tag, run


def _renew(frames, book):
    # The first surviving Pad allocation follows seven unobserved slots.
    # This one-pair gap is an assumption, not a general allocator rule.
    out = {f.tag: f.tag for f in frames}
    previous = frames[-1].tag
    for index, (last_wire, run) in enumerate(_runs(frames, book)):
        gap = run[0].tag-last_wire if index else 8
        delta = previous+gap-run[0].tag
        for f in run:
            out[f.tag] += delta
        previous = out[run[-1].tag]
    need(len(set(out.values())) == len(frames), 'reused allocation')
    return out


def renew(source: bytes) -> dict[int, int]:
    """Original allocation tags to predicted tags, including unchanged wires."""
    raw = read_regions(source)[20].payload
    return _renew(list(allocations(raw)), objects(raw))


def _journal(raw, frames, book, tags):
    """Expand links in old tag space, resolve them in new tag order."""
    journal = Journal()
    last = 0
    fixed = {2: 0, 14: 0, 24: 1, 25: 1, 39: 0, 40: 0, 93: 1, 94: 4, 100: 2}
    for f in sorted(frames, key=lambda a: tags[a.tag]):
        data = payload(book, f.tag, f.kind)
        if f.kind in fixed:
            refs, tail = decode_targets(f.tag, data, fixed[f.kind])
        else:
            need(f.kind in (5, 6, 35, 36, 91, 92, 95, 96, 97, 98, 101), 'unsupported CGM class')
            refs, tail = counted(f.tag, data)
        journal.add(f.tag, f.kind, refs, tail, counted=f.kind not in fixed,
                    flags=raw[f.start+1], step=tags[f.tag]-last)
        last = tags[f.tag]
    return journal.encode()


def _faces(book, body):
    for kind in (91, 101, 96):
        (body,), _ = counted(body, payload(book, body, kind))
    faces, _ = counted(body, payload(book, body, 97))
    return {f: counted(f, payload(book, f, 95))[0][0] for f in faces}


def _edited(book, bodies, height):
    """Follow Pad edges, paired wall cycles and their vertical seam maps."""
    from math import isfinite
    need(isfinite(height) and 25 < height < 1000, 'expected increased stock height')
    before = 25.0
    pad = _faces(book, bodies[0])
    final = _faces(book, bodies[-1])
    sides = {f: t for f, t in pad.items() if len(payload(book, t, 39)) == 73}
    need(len(pad) == 6 and len(sides) == 4, 'expected four Pad sides')
    top, = [t for t in pad.values() if unpack(book[t][1], 16, 'd')[0] == before]
    face, = [f for f, t in final.items() if t == top]
    border, hole = face_cycles(book, face)
    need(len(border[1]) == 4 and len(hole[1]) == 2, 'one through opening')
    outer = {e[0] for e in border[1]}
    inner = {e[0] for e in hole[1]}
    walls = {}
    for f, t in final.items():
        if book[t][0] == 40:
            (_, cycle), = face_cycles(book, f)
            if any(e[0] in inner for e in cycle):
                walls[f] = t
    need(len(walls) == 2 and len(set(walls.values())) == 1, 'two through half-faces')
    cylinder = next(iter(walls.values()))
    through, = [i for i in range(1, len(bodies)) if
                cylinder in _faces(book, bodies[i]).values() and
                cylinder not in _faces(book, bodies[i-1]).values()]

    out = book.copy()

    def change(tag, kind, offset, old, new):
        data = payload(out, tag, kind)
        pos = offset if offset >= 0 else len(data)+offset
        need(pos >= 0 and data[pos:pos+8] == pack('<d', old), 'inconsistent CGM field')
        out[tag] = kind, data[:pos]+pack('<d', new)+data[pos+8:]

    change(top, 39, 16, before, height)
    for plane in sides.values():
        change(plane, 39, -8, before, height)
    # The Up To Last support overhangs its trim. Its center shift has a
    # small residual, fitted on this one pair. This is not a tolerance rule.
    middle, = unpack(payload(book, cylinder, 40), 16, 'd')
    need(before/2 < middle < before, 'through chart does not overhang stock')
    shifted = middle+(height-before)/2*(1+1e-11)
    for offset, sign in ((16, 1), (65, -1), (73, 1)):
        change(cylinder, 40, offset, sign*middle, sign*shifted)

    def move_walls(faces, rim, bore):
        low, low2 = (-middle, -shifted) if bore else (0., 0.)
        high, high2 = before+low, height+low2
        end, end2 = (middle, shifted) if bore else (before, height)
        seams, levels, seen = {}, set(), set()
        for f, t in faces.items():
            (_, cycle), = face_cycles(book, f)
            for edge, _, _, curve, _ in cycle:
                (target,), line = decode_targets(curve, payload(book, curve, 24), 1)
                need(target == t and len(line) == 26, 'wrong trim support')
                mode, = unpack(line, 0, 'H')
                if mode == 1:
                    seams.setdefault(edge, set()).add(curve)
                else:
                    need(mode == 2, 'expected horizontal trim')
                    if edge in rim:
                        seen.add(edge)
                    if curve not in levels:
                        levels.add(curve)
                        if edge in rim:
                            change(curve, 24, -24, high, high2)
                        elif bore:
                            change(curve, 24, -24, low, low2)
                        else:
                            need(unpack(line, 2, 'd')[0] == low, 'bottom trim')
        need(seen == rim and len(seams) == len(rim), 'incomplete vertical chart')
        for edge, curves in seams.items():
            for curve in curves:
                if bore:
                    change(curve, 24, -16, low, low2)
                change(curve, 24, -8, end, end2)
            (_, _, start, stop), _ = decode_targets(edge, payload(book, edge, 94), 4)
            maps = set()
            for point, old, new in ((start, low, low2), (stop, high, high2)):
                (mapper, curve), rest = counted(point, payload(book, point, 6))
                need(curve in curves and rest == pack('<dI', old, 1)*2, 'vertical endpoint')
                maps.add(mapper)
                if old != new:
                    for offset in (-24, -12):
                        change(point, 6, offset, old, new)
            mapper, = maps
            links, rest = counted(mapper, payload(book, mapper, 36))
            need(set(links) == curves, 'seam curve disagreement')
            if bore:
                need(len(rest) == (17 if len(links) == 1 else 51), 'cylinder map')
                pos = -16 if len(links) == 1 else -24
                change(mapper, 36, pos, low, low2)
                change(mapper, 36, pos+8, end, end2)
            else:
                need(len(links) == 2 and len(rest) == 43, 'plane map')
                change(mapper, 36, -8, end, end2)

    move_walls(sides, outer, False)
    move_walls(walls, inner, True)
    # Only the operand of Up To Last and the final result retain bounds.
    for index, tag in enumerate(bodies):
        data = payload(book, tag, 91)
        _, tail = counted(tag, data)
        need(len(tail) == 31 and tail[4] == 1 and tail[-6:-2] == pack('<f', before+.1),
             'expected stock bounds')
        if index in (through-1, len(bodies)-1):
            out[tag] = 91, data[:-6]+pack('<f', height+.1)+data[-2:]
        else:
            out[tag] = 91, data[:-27]+bytes(1)+data[-2:]
    return out


def predict(source: bytes, *, elapsed: int = 0, height: float = 31.) -> bytes:
    """Return region 20. The default retains the source save timestamp."""
    raw = read_regions(source)[20].payload
    frames, book = list(allocations(raw)), objects(raw)
    need(frames and frames[0].start == 74 and len(raw)-frames[-1].end == 91,
         'unsupported CGM envelope')
    head = bytearray(raw[:frames[0].start])
    tail = bytearray(raw[frames[-1].end:])
    old = raw[len(head):-len(tail)]
    tags = _renew(frames, book)
    bodies = []
    for _, run in _runs(frames, book):
        body, = [f.tag for f in run if f.kind == 91 and len(book[f.tag][1]) > 25]
        bodies.append(body)
    need(unpack(head, 59, 'H')[0] == bodies[-1] and unpack(head, 70, 'I')[0] == len(old)
         and unpack(tail, 2, 'H')[0] == frames[-1].tag, 'allocation envelope')
    need(_journal(raw, frames, book, {k: k for k in book}) == old, 'lossy source journal')
    moved = _edited(book, bodies, height)
    contents = _journal(raw, frames, moved, tags)
    stamp = unpack(tail, 4, 'I')[0]
    need(type(elapsed) is int and 0 <= elapsed < 2**32-stamp, 'elapsed seconds')
    need(max(tags.values()) < 2**16, 'large tag')
    pack_into('<H', head, 59, tags[bodies[-1]])
    pack_into('<I', head, 70, len(contents))
    pack_into('<HI', tail, 2, max(tags.values()), stamp+elapsed)
    pack_into('<I', head, 1, len(head)+len(contents)+len(tail)-5)
    result = bytes(head)+contents+bytes(tail)
    need(objects(result).keys() == set(tags.values()), 'regenerated tag set')
    return result


def _trims(cgm, height):
    """Offer H-056 just the predicted payload in an in-memory test envelope."""
    from catre.archive import Entry, pack as envelope
    from tools.transfer86 import walls
    entries = [Entry('root', 1), Entry('product', 2)]
    entries.extend(Entry(str(i), 3, bytes(1)) for i in range(4, 20))
    entries.append(Entry('CGM', 2, cgm))
    return {name: row['trim'] for name, row in walls(envelope(entries, 'root', 0), height).items()}


def audit(folder):
    from hashlib import sha256
    from tools.revisions85 import PAIRS

    def load(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'development digest')
        return raw

    first, second = PAIRS['version']
    source = load(first)
    old = read_regions(source)[20].payload
    tags = renew(source)
    proposal = predict(source)
    limits = _trims(proposal, 31)
    expected = read_regions(load(second))[20].payload
    stamp = len(proposal)-91+4
    elapsed = unpack(expected, stamp, 'I')[0]-unpack(old, len(old)-91+4, 'I')[0]
    timed = predict(source, elapsed=elapsed)
    differences = [i for i, (p, q) in enumerate(zip(proposal, expected, strict=True)) if p != q]
    reference = objects(expected)
    actual = objects(proposal)
    return dict(pair=[first, second], release='V5R21SP0HF0', region=20,
                source_bytes=len(old), predicted_bytes=len(proposal), target_bytes=len(expected),
                retained_tags=sum(k == v for k, v in tags.items()),
                renewed_tags=sum(k != v for k, v in tags.items()),
                allocations=len(actual), matching=sum(reference.get(k) == v for k, v in actual.items()),
                trim_mm=limits, actual_seconds=elapsed, timestamp=[stamp, stamp+4],
                source_only_differences=differences,
                source_only_sha256=sha256(proposal).hexdigest(),
                with_elapsed_sha256=sha256(timed).hexdigest(),
                target_sha256=sha256(expected).hexdigest(),
                with_elapsed_equal=timed == expected, native_edit_tested=False)


def cohort(folder):
    """Separate no-op control. Never infer edited geometry for other designs."""
    from collections import Counter
    from tools.audit83 import inputs
    counts = Counter()
    for _, _, source in inputs(folder):
        counts['documents'] += 1
        try:
            raw = read_regions(source)[20].payload
            frames, book = list(allocations(raw)), objects(raw)
            if not frames or len(raw)-frames[-1].end != 91:
                counts['unsupported_trailer'] += 1
                continue
            replay = _journal(raw, frames, book, {k: k for k in book})
        except ValueError as exc:
            counts[str(exc)] += 1
            continue
        need(replay == raw[frames[0].start:frames[-1].end], 'journal differs')
        counts['replayed'] += 1
        counts['allocations'] += len(frames)
    return dict(counts)


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    cli.add_argument('--cohort', type=Path)
    args = cli.parse_args()
    report = dict(version=audit(args.directory))
    if args.cohort:
        report['noop'] = cohort(args.cohort)
    print(json.dumps(report, indent=2))
