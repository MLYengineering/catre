"""Read-only R21 sketch geometry and solver links in the local sketch frame."""
from collections import Counter
from math import dist, tau

from catre.centering import attrs, local_point
from catre.cgm_check import counted, face_cycles, objects, payload
from catre.check_document import read_regions
from catre.foundation import compact
from catre.graph import word
from catre.lineage import confirmed, serial_fields
from catre.radius import numbers
from catre.scope import count, need, read_graph
from catre.sections import compact_at
from catre.spec_stream import ref
from tools import solver77
from tools.mixed55 import UNSUPPORTED


def _closed(lines, circles, pairs):
    """Cycle test on endpoint handles. Equal XY coordinates never merge vertices."""
    if not lines:
        return bool(circles)
    parent = {}

    def representative(i):
        while i in parent:
            i = parent[i]
        return i

    for a, b in pairs:
        i, j = representative(a), representative(b)
        if i != j:
            parent[j] = i
    degree = Counter()
    for line in lines:
        i = representative(line['start'])
        j = representative(line['end'])
        need(i != j, 'collapsed line')
        degree.update((i, j))
    return all(n == 2 for n in degree.values())


class _Sketches(solver77.Sketches):
    def __init__(self, regions):
        spec = regions[16]
        super().__init__(spec.payload, spec.offset)
        self.regions = regions

    def support_axes(self, sketch, axis):
        """The extra FeatureFSUR child supplies a face, never a fourth solver axis."""
        members = self.groups[axis]
        support = serial_fields(self.rows[axis], self.w)
        face = support.get('GenerElts')
        if face not in self.rows or self.rows[face].kind != 'FeatureFSUR':
            return super().support_axes(sketch, axis)
        axes = members[1:]
        need(len(members) == 4 and members[0] == face and
             support['_FtrList'] == [*axes, face] and
             self.nodes[axis].refs.get('GenerElts') == self.oid(face, 'FeatureFSUR'),
             'contextual support owner')
        link = serial_fields(self.rows[face], self.w)
        pad, label = link['Support'], link['Label']
        need(self.groups[face] == [label] and
             self.nodes[face].refs.get('Support') == self.oid(pad, 'Pad') and
             self.owners[sketch] == self.owners[pad], 'contextual Pad support')
        label_id = self.oid(label, 'BrpRsur')
        data = attrs(self.data, self.rows[face])
        token = ref(self.w, 'Label')+compact(label_id)+bytes.fromhex('e8d41a37fefe')
        need(data.count(token) == 1, 'contextual label ID')
        location = serial_fields(self.rows[label], self.w)['_Support']
        need(self.groups[label] == [location] and self.oid(location, 'ShortBrpLocation') > 0,
             'contextual location')
        raw = self.rows[location].data
        name, pos = word(raw, 0, self.w)
        pairs, end = solver77.vector(raw, pos)
        need(name == '_SpecList' and pairs == [(pad, 0)] and end == len(raw),
             'contextual location target')
        self.face_scope(sketch, pad, face)
        return axes

    def face_scope(self, sketch, pad, face):
        """Join the shared Pad face and the four local edges to the CGM support shell."""
        graph = self.regions[23].payload
        first, cut = confirmed(self.data, graph)
        need(first.operation == pad and cut.kind == 'Pocket' and cut.sketch == sketch,
             'contextual sketch chain')
        scopes, cells, _ = read_graph(graph)
        parent, = [s for s in scopes.values() if s.feature == pad]
        context, = [s for s in scopes.values() if s.feature == face]
        shared, *edges = context.nodes
        need(not context.inputs and len(edges) == 4 and shared in parent.nodes
             and cells[shared].owner == parent.serial and
             all(cells[k].owner == context.serial for k in edges), 'contextual face ancestry')

        def tag(i):
            data = cells[i].details
            need(data[-9:-5] == b'\1\0\4\0' and data[-1] == 0, 'contextual cell')
            return count(data, len(data)-5)

        book = objects(self.regions[20].payload)
        (shell,), _ = counted(context.body, payload(book, context.body, 91))
        faces, _ = counted(shell, payload(book, shell, 97))
        need(faces == [tag(shared)], 'contextual face tag')
        (_, cycle), = face_cycles(book, faces[0])
        need([edge for edge, *_ in cycle] == list(map(tag, edges)), 'contextual edge order')

    def roster(self, key):
        """Check the second operand of local lists ignored by serial_fields."""
        data, pos = self.rows[key].data, 0
        while pos < len(data):
            name, pos = word(data, pos, self.w)
            if name in ('_FtrList', 'bloc_children'):
                pairs, pos = solver77.vector(data, pos)
                need(all(oid == 0 for _, oid in pairs), 'local roster separator')
            elif data[pos] == 253:
                _, pos = compact_at(data, pos+1)
                _, pos = word(data, pos, self.w)
            else:
                _, pos = compact_at(data, pos)

    def geometry(self, i, *, bound_circle=False):
        raw = attrs(self.data, self.rows[i])
        # R21 also wrote 3E on edited, radius-bound circles in the first
        # native run. A shorter prefix can also occur inside a binary64.
        prefix = ref(self.w, 'DataBloc') + b'\xd5'
        forms = [prefix + bytes([tag]) + bytes.fromhex('e8e407378881') for tag in (0x3d, 0x3e)]
        need(sum(raw.count(m) for m in forms) == 1, 'geometry block')
        marker = forms[0] if forms[0] in raw else forms[1]
        need(bound_circle or marker == forms[0], 'geometry block')
        at = raw.index(marker)
        need(at == 0 or raw[at-1] == 254, 'geometry boundary')
        values, end = numbers(raw, at+len(marker), 7)
        need(raw[end:end+1] == b'\xfe' and values[6] == 1, 'geometry extent')
        return values[:6]

    def line(self, i, points):
        links = serial_fields(self.rows[i], self.w)
        need(set(links) == {'StartPoint', 'EndPoint'}, 'line endpoint links')
        a, b = links['StartPoint'], links['EndPoint']
        need(a != b and a in points and b in points, 'line endpoint ownership')
        # C0 descriptor operands repeat across different point pairs. Only
        # the serial links identify these endpoints in this layout.
        self.packet(i, 'StartPoint', bytes.fromhex('d543e8c01737fefe'))
        self.packet(i, 'EndPoint', bytes.fromhex('d545e8c01737fefe'))
        values = self.geometry(i)
        return dict(ea=i, start=a, end=b, a=points[a], b=points[b], coefficients=values)

    def circle(self, i, points, origin, bound):
        links = serial_fields(self.rows[i], self.w)
        need(set(links) <= {'Center'}, 'unsupported trimmed circle')
        x, y, angle, radius, lo, hi = self.geometry(i, bound_circle=bound)
        need(angle == 0 and radius > 0 and lo == 0 and hi == tau, 'full circle extent')
        center = links.get('Center')
        descriptor = bytes.fromhex('d547e8c01737fefe')
        if center is None:
            need(descriptor not in attrs(self.data, self.rows[i]), 'missing center link')
        else:
            self.packet(i, 'Center', descriptor)
            need(center == origin or center in points, 'circle center ownership')
            need(dist(local_point(self.data, self.rows[center]), (x, y)) < 1e-8,
                 'circle center disagreement')
        return dict(ea=i, center=center, xy=[x, y], radius=radius)

    def extract(self, ea):
        need(ea in self.rows and self.rows[ea].kind == 'PRTSketch', 'unknown sketch')
        info = self.inspect(ea)
        axis, solver, axes = info['support'], info['solver'], info['axes']
        self.roster(ea)
        self.roster(axis)
        members = self.groups[ea]
        for i in [ea, *members, *axes]:
            need(self.oid(i, self.rows[i].kind) > 0, 'missing object ID')
        allowed = {'SketchSupport', 'SolveManager', '2DLine', '2DCircle', '2DPoint', 'ConstraintDYS'}
        need(all(self.rows[i].kind in allowed for i in members), 'unsupported sketch member')
        need([i for i in members if self.rows[i].kind in ('SketchSupport', 'SolveManager')] ==
             [solver, axis], 'solver roster')
        points = {}
        for i in members:
            if self.rows[i].kind == '2DPoint':
                need(not self.rows[i].data, 'unexpected point links')
                points[i] = list(local_point(self.data, self.rows[i]))
        lines = [self.line(i, points) for i in members if self.rows[i].kind == '2DLine']
        bound = {d['targets'][0] for d in info['dimensions'] if d['type'] == 44}
        circles = [self.circle(i, points, axes[0], i in bound)
                   for i in members if self.rows[i].kind == '2DCircle']
        need(points or lines or circles, 'empty sketch')
        constraints, pairs = [], []
        for i in info['constraints']:
            fields = solver77.constraint(self.rows[i].data, self.w)
            targets = [k for k, _ in fields['elts']]
            code = fields['ftype']
            constraints.append(dict(ea=i, type=code, targets=targets))
            if code == 34 and all(k in points for k in targets):
                need(len(set(targets)) == 2, 'repeated coincidence target')
                pairs.append(targets)
        dimensions = []
        for d in info['dimensions']:
            item = {k: d[k] for k in ('constraint', 'type', 'targets', 'length', 'mm')}
            item['kind'] = {33: 'distance', 37: 'length', 44: 'radius'}[d['type']]
            if 'formula' in d:
                item['formula'] = d['formula']
            dimensions.append(item)
        return dict(ea=ea, alias=self.nodes[ea].alias, solver=solver, axis=axis, axes=axes,
                    roster=members, children=info['children'], indexed=info['indexed'],
                    output=[solver, 'OutputGeoms'],
                    lines=lines, circles=circles,
                    points=[dict(ea=i, xy=xy) for i, xy in points.items()],
                    constraints=constraints, coincidences=pairs, dimensions=dimensions,
                    closed=_closed(lines, circles, pairs))


def _doc(raw):
    regions = read_regions(raw)
    need(regions[16].payload[83:88] == b'V5R21', 'unsupported specification')
    return _Sketches(regions)


def _reason(exc):
    return str(exc) if isinstance(exc, ValueError) and str(exc) else 'unsupported record layout'


def extract_one(raw: bytes, ea: int) -> dict:
    try:
        return _doc(raw).extract(ea)
    except UNSUPPORTED as exc:
        raise ValueError(_reason(exc)) from exc


def scan(raw: bytes) -> dict:
    """A missing document layout has ea=None. Never silently omit a rejected sketch."""
    report = dict(sketches=[], unsupported=[])
    try:
        book = _doc(raw)
    except UNSUPPORTED as exc:
        report['unsupported'].append(dict(ea=None, reason=_reason(exc)))
        return report
    for i, row in book.rows.items():
        if row.kind == 'PRTSketch':
            try:
                report['sketches'].append(book.extract(i))
            except UNSUPPORTED as exc:
                report['unsupported'].append(dict(ea=i, reason=_reason(exc)))
    return report


def extract(raw: bytes) -> list[dict]:
    """Return supported sketches. Use scan for explicit exclusions."""
    return scan(raw)['sketches']


def wire_support(raw, sketch):
    """Compare CGM plane identities through both edge incidences and MFBRP tags.

    Keep this independent of XY validity. K5.1 has coincident planes with
    different identities. A sketch-only comparison cannot distinguish them.
    """
    from catre.cgm_check import decode_targets
    from catre.circle_check import circle

    regions = read_regions(raw)
    scopes, cells, _ = read_graph(regions[23].payload)
    by = {s.feature: s for s in scopes.values()}
    need(len(scopes) == len(by), 'ambiguous sketch scope')
    book = objects(regions[20].payload)

    def targets(k, kind):
        return counted(k, payload(book, k, kind))[0]

    def single(k, kind):
        target, = targets(k, kind)
        return target

    axis, body = by[sketch['axis']], by[sketch['ea']]
    plane = targets(single(single(axis.body, 91), 97), 95)[0]
    payload(book, plane, 39)
    edges = [e for wire in targets(body.body, 91) for e in targets(wire, 92)]
    tags = []
    for key in body.nodes:
        data = cells[key].details
        need(data[-9:-5] == b'\1\0\4\0' and data[-1] == 0, 'sketch edge cell')
        tags.append(count(data, len(data)-5))
    need(len(set(edges)) == len(edges) and sorted(edges) == sorted(tags), 'sketch edge roster')
    curves, planes, rounds = [], [], []
    need(bool(sketch['circles']) != bool(sketch['lines']), 'expected lines or full circles')
    for edge in edges:
        (_, _, a, b), _ = decode_targets(edge, payload(book, edge, 94), 4)
        _, curve = targets(a, 6)
        _, other = targets(b, 6)
        need(curve == other, 'edge incidence disagreement')
        if sketch['circles']:
            local, x, y, radius = circle(book, curve)
            rounds.append((x, y, radius))
        else:
            (local,), _ = decode_targets(curve, payload(book, curve, 24), 1)
        payload(book, local, 39)
        curves.append(curve)
        planes.append(local)
    if rounds:
        expected = [(*c['xy'], c['radius']) for c in sketch['circles'] for _ in range(2)]
        need(len(rounds) == len(expected) and all(dist(a, b) < 1e-8 for a, b in zip(rounds, expected)),
             'circle wire geometry')
        need(curves[::2] == curves[1::2] and len(set(curves)) == len(sketch['circles']),
             'circle wire identity')
    else:
        need(len(set(curves)) == len(curves) == len(sketch['lines']), 'line wire identity')
    return dict(support=plane, curves=curves, curve_planes=planes, matched=set(planes) == {plane})
