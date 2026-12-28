"""Rebuild the version-pair display from the v1 shell, cache and Pad edit."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
from math import hypot
from pathlib import Path
from struct import pack, pack_into, unpack_from

from catre.archive import Entry, LE, pack as archive
from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.display import WRAP
from catre.scope import count, need, read_graph, unpack
from tools.di54 import graph
from tools.revisions85 import PAIRS
from tools.shape88 import renew
from tools.transfer86 import THROUGH, predict as moving_rim

OLD, NEW = 25, 31


@dataclass(frozen=True)
class Save:
    epoch: int
    slot: int
    started: bytes
    finished: bytes


def save_from_outer(raw: bytes) -> Save:
    """Optional save context. Consult only the outer catalog for the resave."""
    outer = read_regions(raw)
    epoch, slot = unpack(bytes.fromhex(outer[2].name[-16:]), 0, 'II')
    stamps = outer[36].times
    lo, hi = unpack_from('>II', stamps, 8)
    ticks = lo + (hi << 32) + 10_000  # observed one millisecond delay
    return Save(epoch, slot + 1, pack('>II', ticks & 0xffffffff, ticks >> 32), stamps[:8])


def incidence(book, roster):
    """Incident face ranks in reverse shell traversal order."""
    need(len(roster) == len(set(roster)), 'duplicate face')
    rank = {f: i for i, f in enumerate(sorted(roster))}
    uses = defaultdict(list)
    vertices = set()
    for face in reversed(roster):
        for _, loop in face_cycles(book, face):
            for edge, a, b, _, _ in loop:
                uses[edge].append(rank[face])
                vertices.update((a, b))
    need(all(len(set(p)) == len(p) == 2 for p in uses.values()), 'edge incidence')
    return uses, sorted(vertices)


class _FaceRanks(set):
    """Keep triangle order when one smooth strip describes the whole face."""

    def __init__(self, indices, *, single_strip):
        super().__init__(indices)
        self.strip = bytes(indices) if single_strip else None


def _coordinates(scene, p, *, compact=False):
    """A two-bit code 1 reuses XYZ while retaining a distinct face rank."""
    def length(pos):
        need(pos < len(scene), 'missing count')
        if compact and scene[pos] != 255:
            return pos+1, scene[pos]
        need(scene[pos] == 255, 'expected wide count')
        return pos+5, count(scene, pos+1)

    need(p+11 <= len(scene) and scene[p:p+5] == b'\xff\xff\x02\x00\x01', 'coordinate list')
    n, m = scene[p+5:p+7]
    need(0 < m < n < 255, 'point counts')
    p += 11
    end = p + (n+3)//4
    codes = scene[p:end]
    p, words = length(end)
    stop = p+4*words
    need(words <= 3*n and stop < len(scene), 'position count')
    points, distinct, fields = [], [], []
    for i in range(n):
        code = (codes[i//4] >> (2*(i%4))) & 3
        size = (3, 0, 1, 2)[code]
        need(i or size == 3, 'missing initial position')
        fields.append((p, size))
        if size:
            xyz = (points[-1][:3-size] if i else ()) + unpack(scene, p, f'{size}f')
            p += 4*size
            distinct.append(xyz)
        else:
            xyz = points[-1]
        points.append(xyz)
    need(p == stop, 'coordinate extent')
    need(len(set(distinct)) == len(distinct), 'ambiguous position')
    begin, normals = length(p)
    need(normals == 2*len(set(points[:m])), 'normal count')
    end = begin+2*normals+(m+1)//2
    need(end <= len(scene), 'normal extent')
    return points, fields, end


def _points(scene, p):
    points, fields, end = _coordinates(scene, p)
    moving_rim([xyz for xyz, (_, size) in zip(points, fields) if size])
    for xyz, (at, size) in zip(points, fields):
        if size and xyz[2] == OLD:
            pack_into('<f', scene, at+4*(size-1), NEW)
    return points, end


def _facet_layout(scene, p, n):
    """Read rank sets and retain the spans of fan polygons within each face."""
    need(p+9 <= len(scene) and scene[p+4:p+8] == b'\x00\x04\x02\x0a', 'facet header')
    faces = []
    fans = []
    end = scene[p+8]
    p += 9
    for _ in range(end):
        need(p+6 <= len(scene), 'truncated facet')
        lead, kind = scene[p:p+2]
        need(lead == 1 and kind in (66, 74, 75, 76, 79), 'facet class')
        p += 2
        groups = {}
        for bit in (1, 2, 4):
            if kind & bit:
                groups[bit] = scene[p]
                p += 1
        need(scene[p] == 255, 'facet count')
        total = count(scene, p+1)
        normal = unpack(scene, p+5, '3f') if kind & 8 else None
        p += 5 + (12 if kind & 8 else 0)
        runs = groups.get(2, 0) + groups.get(4, 0)
        need(p+runs+total <= len(scene) and
             total == sum(scene[p:p+runs]) + 3*groups.get(1, 0), 'facet extent')
        # The rank block orders individual triangles, strips and finally fans.
        lengths = scene[p+groups.get(2, 0):p+runs]
        start = p+runs+total-sum(lengths)
        for size in lengths:
            fans.append((len(faces), normal, start, start+size))
            start += size
        p += runs
        ranks = _FaceRanks(scene[p:p+total], single_strip=kind == 66 and groups == {2: 1})
        need(ranks and max(ranks) < n, 'invalid face ranks')
        faces.append(ranks)
        p += total
    need(p+8*end <= len(scene), 'facet attributes')
    return faces, p+8*end, fans


def _facets(scene, p, n):
    return _facet_layout(scene, p, n)[:2]


def face_rank(points, ranks, sample):
    matches = [i for i in ranks if points[i] == points[sample]]
    need(len(matches) == 1, 'ambiguous seam rank')
    return matches[0]


def _faces(reps, roster, tags):
    p = 14
    for tag in sorted(roster):
        need(count(reps, p) == tag, 'face tag')
        pack_into('<I', reps, p, tags[tag])
        width, = unpack(reps, p+4, 'H')
        need(width in (2, 26), 'face chart')
        q = p+6+width
        _, _, z, dx, dy, dz, _, _, center, _ = unpack(reps, q, '10f')
        if z == dz == center == OLD/2:
            if width == 26:
                x, y, support, _, _, radius = unpack_from('>6f', reps, p+8)
                need((x, y, radius) == THROUGH, 'through chart')
                pack_into('>f', reps, p+16, support + (NEW-OLD)/2)
                span = radius
            else:
                span = hypot(dx, dy)
            for i in (8, 20, 32):
                pack_into('<f', reps, q+i, NEW/2)
            pack_into('<f', reps, q+36, hypot(span, NEW/2))
        elif z == center == OLD and dz == 0:
            for i in (8, 32):
                pack_into('<f', reps, q+i, NEW)
        p = q+41
    return p


def _edges(scene, p, reps, q, points, faces, uses, tags):
    seen = set()
    for group in (1, 2):
        need(scene[p:p+2] == bytes((1, group)), 'edge group')
        need(p+3 <= len(scene), 'edge count')
        p += 3
        for _ in range(scene[p-1]):
            need(q < len(reps) and p+2 <= len(scene) and
                 reps[q] == 96 and scene[p] == 2, 'edge header')
            tag, width = unpack(reps, q+1, 'IH')
            need(width in (2, 18) and q+9+width <= len(reps) and
                 tag in uses and tag not in seen, 'edge tag')
            seen.add(tag)
            pack_into('<I', reps, q+1, tags[tag])
            if width == 18 and unpack_from('>f', reps, q+17)[0] == OLD:
                pack_into('>f', reps, q+17, NEW)
            q += 9+width
            pair = uses[tag]
            previous = reps[q-2:q]
            need(sorted(pair) == sorted(previous), 'wrong edge neighbors')
            reps[q-2:q] = bytes(pair)
            end = p+2+scene[p+1]
            need(p+4 <= end <= len(scene), 'edge span')
            for i in range(p+2, end):
                need(scene[i] in faces[previous[0]], 'edge rank outside primary face')
                scene[i] = face_rank(points, faces[pair[0]], scene[i])
            p = end
        need(scene[p:p+8] == WRAP, 'edge trailer')
        p += 8
    need(seen == uses.keys(), 'missing edge')
    return p, q


def _empty_child():
    """Candidate for the extra scene group in the parameter-plus-Update trial."""
    link = pack('<HH', 1, 0x62)
    node = pack('<BHH5x5fI', 0, 0x414, 0xfffd, 1, 0, 0, 0, 0, 0)
    children = pack('<HHBBI', 0xffff, 1, 0, 255, 0)
    return link + node + children


def _scene(scene, reps, book, tags, body, sag):
    root = body
    for kind in (91, 101, 96):
        (root,), _ = counted(root, payload(book, root, kind))
    roster, _ = counted(root, payload(book, root, 97))
    uses, vertices = incidence(book, roster)
    need(scene[:2] == b'\xa3\xff' and count(scene, 2) == len(scene)-2 and
         count(scene, 47) == 4, 'root group')
    # Three axes precede the part, feature and body nodes.
    inner = scene.index(b'\x95\xff')
    need(inner > 92 and inner+41 < len(scene), 'body position')
    need(inner+2+count(scene, inner+2) == len(scene)-4, 'body frame')
    need(count(scene, inner+37) == body, 'display body')
    pack_into('<I', scene, inner+37, tags[body])

    def radius(height):
        return pack('<f', hypot(75+sag/2, 50+sag/2, (height+sag)/2))

    for p in (7, inner-92, inner-45, inner+7):
        need(scene[p+10:p+14] == radius(OLD) and unpack(scene, p+26, 'f')[0] == OLD/2,
             'scene bounds')
        scene[p+10:p+14] = radius(NEW)
        pack_into('<f', scene, p+26, NEW/2)
    points, start = _points(scene, inner+41)
    faces, p = _facets(scene, start, len(points))
    need(len(roster) == len(faces), 'face count')
    q = _faces(reps, roster, tags)
    p, q = _edges(scene, p, reps, q, points, faces, uses, tags)
    need(scene[p:p+3] == bytes((1, 6, len(vertices))), 'vertex pool')
    p += 3
    for tag in vertices:
        need(reps[q:q+7] == b'\x54' + LE(tag) + bytes(2), 'vertex tag')
        pack_into('<I', reps, q+1, tags[tag])
        q += 7
        xyz = unpack(scene, p+3, '3f')
        need(scene[p:p+3] == bytes((5, 8, 1)) and xyz in points, 'vertex sample')
        if xyz[2] == OLD:
            pack_into('<f', scene, p+11, NEW)
        p += 15
    need(q == len(reps) and scene[p:-4] == WRAP+bytes(1), 'scene trailer')
    scene[-4:-4] = _empty_child()
    pack_into('<I', scene, 2, len(scene)-2)
    pack_into('<I', scene, 47, 5)


def predict(source: bytes, *, save: Save | None = None) -> bytes:
    """Return region 36. With no save context keep the source clocks and ID."""
    outer = read_regions(source)
    rows = graph(outer[16].payload)[0]
    need(all(row.kind != 'ParameterSet' for row in rows.values()), 'existing parameter set')
    raw = outer[36].payload
    nested = read_regions(raw)
    need(nested[13].name == 'SurfacicReps' and nested[10].name == 'SceneGraph',
         'nested display')
    original = [Entry(e.name, e.parent, e.payload if e.kind == 2 else None, e.marker)
                for e in nested.values()]
    stamps = {i: e.times for i, e in nested.items()}
    need(archive(original, nested[2].name, 0, region_stamps=stamps, nested=True) == raw,
         'unknown display packing')
    header, scene, reps = (bytearray(nested[i].payload) for i in (9, 12, 13))
    need(len(reps) == count(reps, 1) and reps[0] == 255 and len(header) == 63,
         'nested extent')
    need(unpack(header, 27, '6f') == (-75, -50, 0, 75, 50, OLD), 'stock bounds')
    pack_into('<f', header, 47, NEW)
    visible = [s for s in read_graph(outer[23].payload)[0].values() if s.flag]
    need(visible, 'missing body')
    _scene(scene, reps, objects(outer[20].payload), renew(source), visible[-1].body,
           unpack(header, 11, 'f')[0])
    name = nested[2].name
    if save is not None:
        need(0 < save.epoch < 2**32 and 0 < save.slot < 2**32, 'save ID')
        need(len(save.started) == len(save.finished) == 8, 'save stamp')
        name = name[:-16] + (LE(save.epoch)+LE(save.slot)).hex()
        header[5:9] = LE(save.epoch)
        stamps = {i: save.finished + (bytes(16) if i == 2 else save.started*2)
                  for i in nested}
    changed = {9: header, 12: scene, 13: reps}
    entries = [Entry(name if i == 2 else e.name, e.parent,
                     changed.get(i, e.payload) if e.kind == 2 else None, e.marker)
               for i, e in nested.items()]
    return archive(entries, name, 0, region_stamps=stamps, nested=True)


def comparison(actual, target):
    need(len(actual) == len(target), 'display size')
    diffs = [i for i, (x, y) in enumerate(zip(actual, target)) if x != y]
    return dict(bytes=len(target), unequal=len(diffs), first=next(iter(diffs), None))


def audit(folder):
    from catpart.geometry.export import export_mesh_with_faces
    from catre.display_check import records

    def load(digest):
        raw = (folder/digest).read_bytes()
        need(sha256(raw).hexdigest() == digest, 'development digest')
        return raw

    source = load(PAIRS['version'][0])
    old_points, old_triangles = export_mesh_with_faces(source)[1:3]
    rebuilt = predict(source)
    # Give the independent reader the source envelope containing our new display.
    outer = read_regions(source)
    entries = [Entry(e.name, e.parent, (rebuilt if i == 36 else e.payload)
                     if e.kind == 2 else None, e.marker) for i, e in outer.items()]
    mixed = archive(entries, outer[2].name, 0, region_stamps={i: e.times for i, e in outer.items()})
    mesh = export_mesh_with_faces(mixed)[1:3]
    expected, _, _ = moving_rim(old_points)
    need(old_points != mesh[0] == expected and old_triangles == mesh[1], 'stale display')
    target = load(PAIRS['version'][1])
    need(mesh == export_mesh_with_faces(target)[1:3], 'independent mesh')
    raw = read_regions(target)[36].payload
    predicted, observed = read_regions(rebuilt), read_regions(raw)
    streams = {str(i): comparison(predicted[i].payload, row.payload)
               for i, row in observed.items() if row.kind == 2}
    context = predict(source, save=save_from_outer(target))
    original = read_regions(outer[36].payload)
    before, after = [records(d[13].payload) for d in (original, observed)]
    q = len(original[12].payload) - 4
    added = observed[12].payload[q:-4]
    need(added == _empty_child(), 'new group')
    changes = sum(x[2] != y[2] for x, y in zip(before[1], after[1], strict=True))
    return dict(pair=list(PAIRS['version']), release='V5R21SP0HF0', region=36,
                source_bytes=len(outer[36].payload), source_clock=comparison(rebuilt, raw),
                nested_payloads=streams, outer_save_context=comparison(context, raw),
                new_group=[q, q+len(added)], display_faces=len(after[0]),
                edge_pairs=len(after[1]), reversed_pairs=changes, display_vertices=len(after[2]),
                vertices=len(mesh[0]), triangles=len(mesh[1]),
                stale_vertex_mismatches=sum(x != y for x, y in zip(old_points, mesh[0], strict=True)),
                native_tested=False)


def cohort(folder):
    """Check the new child independently of full shell and representation support."""
    from catre.display_check import records
    from tools.audit83 import inputs

    counts = Counter()
    excluded = defaultdict(list)
    edge_files = {}
    for digest, _, raw in inputs(folder):
        counts['inputs'] += 1
        try:
            outer = read_regions(raw)
        except ValueError:
            excluded['archive'].append(digest)
            continue
        display, = [read_regions(e.payload) for e in outer.values()
                    if e.payload.startswith(b'V5_CFV2')]
        rows = graph(outer[16].payload)[0]
        kinds = Counter(r.kind for r in rows.values())
        groups = display[12].payload.count(_empty_child())
        counts['readable'] += 1
        counts['with_group'] += bool(groups)
        counts['parameter_set_count_matches'] += groups == kinds['ParameterSet']
        if groups != kinds['ParameterSet']:
            excluded['parameter_set_mismatch'].append(digest)
        if bool(groups) != bool(kinds['String']):
            excluded['string_presence_mismatch'].append(digest)
        try:
            faces, edges, _, _ = records(display[13].payload)
            book = objects(outer[20].payload)
            tags = {f for f, _, _ in faces}
            shell, = [roster for u, (kind, row) in book.items() if kind == 97
                      and set(roster := counted(u, row)[0]) == tags]
            uses, _ = incidence(book, shell)
            need([f for f, _, _ in faces] == sorted(tags) and
                 {edge for edge, _, _ in edges} == uses.keys(), 'display correspondence')
            matches = sum(list(pair) == uses[edge] for edge, _, pair in edges)
        except (ValueError, KeyError, IndexError):
            excluded['unsupported_edge_check'].append(digest)
            continue
        edge_files[digest] = [matches, len(edges)]
        counts['eligible_edge_files'] += 1
        counts['edges'] += len(edges)
        counts['reverse_order'] += matches
        counts['all_edges_match'] += matches == len(edges)
    return dict(counts=dict(counts), exceptions=dict(excluded), reverse_order_per_file=edge_files)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('directory', type=Path)
    folder = cli.parse_args().directory
    print(json.dumps(dict(version=audit(folder), cohort=cohort(folder)), indent=2))
