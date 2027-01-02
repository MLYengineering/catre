"""H-245. Follow CGM references from a patch to recorded results and their owners."""
from collections import defaultdict, deque

from tools import owners239 as o
from tools.faces215 import need

# Observed A8/B5 and compact subset. Unknown classes must not look like leaves.
LEAVES = {2, 0x0e, 0x13, 0x15, 0x16, 0x27, 0x28, 0x29, 0x2a, 0x2b, 0x32, 0x34, 0x39}
ONE = {4, 0x18, 0x19, 0x1d, 0x20, 0x2c, 0x2d, 0x2e, 0x5d, 0x64}
COUNTED = {5, 6, 0x23, 0x24, 0x25, 0x37, 0x3b, 0x5b, 0x5c, 0x5f, 0x60, 0x61, 0x62, 0x65}
SURFACE = {0x27, 0x28, 0x29, 0x2a, 0x2b, 0x2c, 0x2d, 0x2e, 0x32, 0x34, 0x37, 0x39, 0x3b}
ROUTES = ('direct', 'construction', 'contact')
OBJECTS = {0x5f: 'faces', 0x65: 'volumes', 0x5b: 'groups'}


def links(x, tag):
    """Read the leading references of one original record. Never search for tag bytes."""
    rec = x.records[tag]
    k = rec.kind
    need(k in LEAVES | ONE | COUNTED | {0x5e}, 'class')
    if x.family == 'AB' or k in COUNTED:
        ids = o.children(x, tag)
    elif k in LEAVES:
        ids = []
    else:
        data = x.cgm[rec.payload:rec.end]
        ids, tail = o.f.cgm_check.decode_targets(tag, data, 4 if k == 0x5e else 1)
        if k == 0x5e:
            if len(tail) > 1:
                extra, tail = o.f.cgm_check.decode_targets(tag, tail, 1)
                ids.extend(extra)
            need(len(tail) == 1, 'edge_tail')
        elif k == 0x64:
            need(tail == b'\x03\0', 'point_tail')
    if k in LEAVES:
        need(not ids, 'leaf')
    if k in ONE:
        need(len(ids) == 1, 'single')
    need(all(t in x.records for t in ids), 'dangling')
    kinds = [x.records[t].kind for t in ids]
    if k == 0x5e:
        need(len(ids) in (4, 5) and kinds[-4:] == [0x5d, 0x5d, 6, 6], 'edge')
    if k in (0x37, 0x3b):
        need(len(ids) == 5 and all(c in SURFACE for c in kinds[:3]), 'construction')
    if k == 0x5f:
        need(len(ids) >= 2 and kinds[0] in SURFACE and set(kinds[1:]) == {0x62}, 'face')
    if k == 0x62:
        need(len(ids) >= 3 and len(ids) % 2 and kinds[-1] in SURFACE
             and set(kinds[1::2]) == {0x5e}, 'loop')
    if k in (0x65, 0x60, 0x61, 0x5c, 0x64, 0x5d, 0x2e):
        expected = {0x65: 0x60, 0x60: 0x61, 0x61: 0x5f, 0x5c: 0x5e,
                    0x64: 0x5d, 0x5d: 5, 0x2e: 0x34}
        need(set(kinds) == {expected[k]}, 'type')
    return tuple(ids)


def allowed(kind, children, route):
    """Edges for three nested questions. Contact includes station and point rosters."""
    if route == 'contact':
        return children
    if kind == 0x5f:
        return children[:1]
    if kind in (0x5b, 0x65, 0x60, 0x61, 0x2e):
        return children
    if route == 'construction' and kind in (4, 0x18, 0x19, 0x1d, 0x20, 0x23, 0x24,
                                            0x25, 0x2c, 0x2d, 0x37, 0x3b):
        return children
    return ()


def paths(reverse, patch):
    """Shortest witness to the patch for each reachable consumer."""
    toward = {patch: None}
    queue = deque([patch])
    while queue:
        child = queue.popleft()
        for parent in reverse.get(child, ()):
            if parent not in toward:
                toward[parent] = child
                queue.append(parent)
    return toward


def witness(toward, tag):
    out = []
    while tag is not None:
        out.append(tag)
        tag = toward[tag]
    return out


class Index:
    def __init__(self, x):
        need(x.family in ('AB', 'compact'), 'family')
        self.kind = {t: rec.kind for t, rec in x.records.items()}
        self.forward = {t: links(x, t) for t in self.kind}
        self.reverse = {route: defaultdict(list) for route in ROUTES}
        for t, children in self.forward.items():
            for route in ROUTES:
                for child in allowed(self.kind[t], children, route):
                    self.reverse[route][child].append(t)
            if self.kind[t] == 0x5f:
                need(all(self.forward[q][-1] == children[0] for q in children[1:]), 'loop_carrier')
        self.results = defaultdict(list)
        for key, row in x.past['results'].items():
            for offset, tag in x.tags[key]:
                if self.kind.get(tag) == 0x5b:
                    serial = row['entity']
                    self.results[tag].append(dict(result=key, offset=offset, serial=serial,
                                                   owners=o.chain(x.part, serial)))

    def trace(self, patch):
        need(self.kind.get(patch) == 0x34, 'patch')
        return {route: paths(rev, patch) for route, rev in self.reverse.items()}

    def isolated(self, patch):
        """Refuse a construction or a destination outside the direct solid path."""
        trace = self.trace(patch)
        direct, contact = trace['direct'], trace['contact']
        need(not any(self.kind[t] in (0x37, 0x3b, 0x2c, 0x2d) for t in contact), 'derived')
        need(not any(self.kind[t] in (0x65, 0x5b) for t in contact.keys()-direct.keys()), 'contact')
        return direct, contact

    def report(self, patch):
        """One witness per destination, preferring surface evidence over contact."""
        seen = set()
        rows = []
        for route, toward in self.trace(patch).items():
            for t in sorted(toward.keys()-seen):
                if self.kind[t] not in OBJECTS:
                    continue
                path = witness(toward, t)
                row = dict(tag=t, kind=OBJECTS[self.kind[t]], route=route, path=path,
                           classes=[f'{self.kind[i]:02x}' for i in path])
                if self.kind[t] == 0x5b:
                    row['results'] = self.results.get(t, [])
                rows.append(row)
            seen.update(toward)
        return rows
