"""H-132. Keep only the geometry reachable from the surviving R21 history."""
from .archive import LE
from .cgm_pad import Journal
from .cgm_check import counted, decode_targets, objects
from .circle_check import circle
from .k1 import journal
from .properties import blob
from .results import compact
from .scope import allocations, count, need, read_graph


def _header(size, visible, length, footer_size):
    # Same R21 envelope as results.cgm_stream, now with no visible final solid.
    version = blob(b'2011Spring@3ds.com')
    return (version*2 + b'\xb5\x77' + compact(size) + compact(len(visible))
            + b''.join(map(compact, visible)) + bytes.fromhex('1700a8067a')
            + LE(footer_size-12) + LE(length))


def build(plate, original, history):
    """Filter the synthetic journal by reference closure, preserving allocation tags."""
    scopes = read_graph(history)[0].values()
    full = journal(plate)
    by_tag = {item.tag: item.name for item in full.items}
    records = {item.name: item for item in full.items}
    todo = [by_tag[s.body] for s in scopes]
    keep = set()
    while todo:
        name = todo.pop()
        if name not in keep:
            keep.add(name)
            todo.extend(records[name].refs)

    trimmed = Journal()
    last = 0
    for item in full.items:
        if item.name in keep:
            trimmed.add(item.name, item.kind, item.refs, item.data, counted=item.counted,
                        flags=item.flags, step=item.tag-last)
            last = item.tag

    frames = list(allocations(original))
    need(original[frames[0].start:frames[-1].end] == full.encode(), 'unexpected source geometry')
    # The all-off twin retains the previous allocation limit beyond the final live tag.
    footer = original[frames[-1].end:]
    need(footer.startswith(b'\x80'+compact(frames[-1].tag)), 'original allocation limit')
    visible = [s.body for s in scopes if s.flag]
    data = trimmed.encode()
    return b'\1' + blob(_header(len(trimmed.items), visible, len(data), len(footer)) + data + footer)


# Fixed or counted references in the retained plane, axis and sketch records only.
FIXED = {2: 0, 14: 0, 24: 1, 25: 1, 39: 0, 93: 1, 94: 4, 100: 2}
COUNTED = {5, 6, 36, 91, 92, 95, 97, 98}


def projection(cgm, history):
    """Decode independently of Journal. Compare by allocation order across different tags."""
    scopes, cells, _ = read_graph(history)
    book = objects(cgm)
    order = {tag: index for index, tag in enumerate(book)}
    frames = list(allocations(cgm))
    edges, normalized = {}, []
    for frame in frames:
        tag = frame.tag
        kind, data = book[tag]
        need(kind in FIXED or kind in COUNTED, 'unexpected solid or record class')
        refs, tail = (counted(tag, data) if kind in COUNTED
                      else decode_targets(tag, data, FIXED[kind]))
        need(all(t in book for t in refs), 'dangling geometry reference')
        edges[tag] = refs
        normalized.append((kind, cgm[frame.start+1], [order[t] for t in refs], tail))

    bodies = {s.body for s in scopes.values()}
    need(bodies == {tag for tag, (kind, _) in book.items() if kind == 91}, 'body roster')
    todo, reached = list(bodies), set()
    while todo:
        tag = todo.pop()
        if tag not in reached:
            reached.add(tag)
            todo.extend(edges[tag])
    need(reached == book.keys(), 'orphan geometry')
    for cell in cells.values():
        d = cell.details
        need(len(d) >= 9 and d[-9:-5] == b'\1\0\4\0' and d[-1] == 0, 'cell format')
        target = count(d, len(d)-5)
        need(target in book and book[target][0] in (93, 94, 95), 'cell geometry')
    arc, = [tag for tag, (kind, _) in book.items() if kind == 25]
    plane, x, y, radius = circle(book, arc)
    need(book[plane][0] == 39 and (x, y, radius) == (0, 0, 15), 'sketch circle')
    return normalized


def check(source, result, history, *, native=False):
    """Retained records must resolve to their source tags without payload changes."""
    before, after = objects(source), objects(result)
    need(all(before.get(t) == obj for t, obj in after.items()), 'changed allocation')
    frames = list(allocations(result))
    first, end = frames[0].start, frames[-1].end
    original = list(allocations(source))
    old, new = source[original[-1].end:], result[end:]
    need(len(new) == len(old) == 91 and new[:4] == old[:4] and new[8:] == old[8:]
         and (native or new == old), 'allocation limit or footer changed')
    visible = [s.body for s in read_graph(history)[0].values() if s.flag]
    need(result[5:first] == _header(len(frames), visible, end-first, len(new)), 'geometry envelope')
    projection(result, history)
    return dict(records=len(after), removed=len(before)-len(after),
                geometry_bodies=sum(kind == 91 for kind, _ in after.values()),
                solid_domains=sum(kind == 101 for kind, _ in after.values()))
